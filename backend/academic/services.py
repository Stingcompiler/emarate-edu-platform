"""Teaching staff, instructor assignments and enrollment workflows."""

from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils.translation import gettext
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts import rbac
from accounts.models import User
from accounts.rbac import Role
from accounts.staff_profile import site_changed
from audit.services import RequestMeta, record
from core.errors import Conflict
from notifications import events
from organization.models import Department, Program
from students.models import StudentRecord

from .models import (
    AcademicYear,
    CourseOffering,
    DepartmentMembership,
    Enrollment,
    OfferingInstructor,
    Term,
)

_KIND_ROLE = {"teacher": Role.TEACHER, "ta": Role.TA}


def _lacks_role(kind: str) -> ValidationError:
    """In Arabic, naming the role and who grants it (review 2026-11-12: the message showed
    «teacher» and sent the department to academic affairs, who cannot grant it to themselves)."""
    return ValidationError(
        {
            "user": [
                gettext(
                    "This person does not hold the «%(role)s» role: the system admin or academic "
                    "affairs grants it from Users."
                )
                % {"role": Role(_KIND_ROLE[kind]).label}
            ]
        }
    )


def _require(
    meta: RequestMeta, capability: str, department_id: int, program_id: int | None = None
) -> None:
    """``program_id``: the programme the thing lives in — a programme head acts there."""
    if not rbac.can(meta.actor, capability, department_id, program_id):
        raise PermissionDenied(gettext("Outside your department scope."))


# ─── Removing a year or a term ────────────────────────────────────────────

# What stands on a term, by the model that points at it. Some would go with it, or lose their
# term, without a word from the database (promotions, a student's term of admission), so all of
# them are counted before it is deleted. A «hide these results» mark means nothing alone.
_ON_A_TERM = {
    "academic.CourseOffering": "المواد المطروحة",
    "results.AcademicResult": "النتائج",
    "results.ResultImportBatch": "ملفات النتائج",
    "students.StudentRecord": "سجلات الطلاب",
    "students.PromotionRun": "عمليات الترفيع",
    "notifications.HRNotice": "تنبيهات الأساتذة",
    "reports.ReportSnapshot": "التقارير المحفوظة",
}
_ON_A_YEAR = {"academic.Term": "الفصول", "admissions.AdmissionCycle": "دورات القبول"}


def _standing_on(row, labels: dict[str, str]) -> str:
    """«النتائج (12)، المواد المطروحة (3)»: what points at ``row``; empty when nothing does."""
    counts: dict[str, int] = {}
    for relation in row._meta.get_fields(include_hidden=True):
        if not (relation.auto_created and (relation.one_to_many or relation.one_to_one)):
            continue
        model = relation.related_model
        if model._meta.label == "results.TermResultRelease":
            continue
        label = labels.get(model._meta.label, str(model._meta.verbose_name_plural))
        found = model._base_manager.filter(**{relation.field.name: row}).count()
        if found:
            counts[label] = max(counts.get(label, 0), found)
    return "، ".join(f"{label} ({n})" for label, n in counts.items())


def refuse_removing(row: Term | AcademicYear) -> None:
    """A year or a term added by mistake can go; the current one, or one with anything on it,
    stays (owner, 2026-12-25)."""
    term = isinstance(row, Term)
    if row.is_current:
        raise Conflict(
            gettext("This is the current term. Make another term current first.")
            if term
            else gettext("This is the current year. Make a term of another year current first."),
            code="is_current",
        )
    if held := _standing_on(row, _ON_A_TERM if term else _ON_A_YEAR):
        raise Conflict(
            (
                gettext("This term is in use and stays: %(held)s.")
                if term
                else gettext("This year is in use. Delete what is in it first: %(held)s.")
            )
            % {"held": held},
            code="in_use",
        )


# ─── Department membership ────────────────────────────────────────────────


def _member_program(department: Department, program: Program | None) -> Program | None:
    """The programme a new member joins: staff are linked to programmes, in any department
    (owner, 2026-11-13). A department with one programme means that one; with none yet, the
    person joins the department itself."""
    if program is not None:
        if program.department_id != department.pk:
            raise ValidationError(
                {"program": [gettext("The program belongs to another department.")]}
            )
        return program
    own = list(department.programs.all()[:2])
    if len(own) > 1:
        raise ValidationError({"program": [gettext("Choose the programme this person joins.")]})
    return own[0] if own else None


def add_member(
    meta: RequestMeta, department: Department, user, kind: str, program: Program | None = None
) -> DepartmentMembership:
    program = _member_program(department, program)
    _require(meta, "membership.manage", department.pk, program.pk if program else None)
    if _KIND_ROLE[kind] not in rbac.roles_of(user):
        raise _lacks_role(kind)
    try:
        with transaction.atomic():
            membership = DepartmentMembership.objects.create(
                department=department, program=program, user=user, kind=kind, added_by=meta.actor
            )
            record(
                meta,
                "membership.add",
                user,
                new={
                    "department_id": department.pk,
                    "program_id": program.pk if program else None,
                    "kind": kind,
                },
                department_id=department.pk,
                program_id=program.pk if program else None,
            )
    except IntegrityError:
        raise Conflict(
            gettext("Already a member of this programme."), code="already_member"
        ) from None
    # Department pages on the site list their members (review 2026-11-12).
    site_changed()
    return membership


def remove_member(meta: RequestMeta, membership: DepartmentMembership) -> None:
    _require(meta, "membership.remove", membership.department_id, membership.program_id)
    with transaction.atomic():
        # Locked first: an assignment being made from it waits, and is removed with the rest.
        DepartmentMembership.objects.select_for_update().filter(pk=membership.pk).first()
        # Removing someone from a programme also removes their teaching assignments in that
        # programme's open offerings (a membership with no programme: the department's).
        if membership.program_id:
            theirs = Q(offering__course__program=membership.program)
        else:
            # Not the programmes the person still belongs to through a membership of their own
            # (review 2026-11-15, R101): those assignments stand on that one.
            kept = DepartmentMembership.objects.filter(
                department=membership.department, user=membership.user, program__isnull=False
            ).values("program_id")
            theirs = Q(offering__course__department=membership.department) & ~Q(
                offering__course__program__in=kept
            )
        OfferingInstructor.objects.filter(theirs, user=membership.user).exclude(
            offering__status=CourseOffering.Status.CLOSED
        ).delete()
        record(
            meta,
            "membership.remove",
            membership.user,
            old={
                "department_id": membership.department_id,
                "program_id": membership.program_id,
                "kind": membership.kind,
            },
            department_id=membership.department_id,
            program_id=membership.program_id,
        )
        membership.delete()
        site_changed()


# ─── Instructors on an offering ───────────────────────────────────────────


def _staff_links(course):
    """The memberships that let someone teach ``course``: its programme's, and those of the
    department itself, from before programmes. A course with no programme: any in the department."""
    linked = Q(program__isnull=True) | Q(program_id=course.program_id)
    return DepartmentMembership.objects.filter(
        Q() if course.program_id is None else linked, department_id=course.department_id
    )


def instructor_candidates(meta: RequestMeta, offering: CourseOffering, role: str):
    """Who may be put on ``offering`` as its teacher or TA: every active account that holds the
    role and is not on the course yet, the programme's own staff first (``member``)."""
    course = offering.course
    _require(meta, "courses.manage", course.department_id, course.program_id)
    return (
        User.objects.filter(is_active=True, role_assignments__role=_KIND_ROLE[role])
        .exclude(pk__in=offering.instructors.values("user_id"))
        .annotate(member=Exists(_staff_links(course).filter(user=OuterRef("pk"))))
        .distinct()
        .order_by("-member", "full_name_ar", "pk")
    )


def add_instructor(
    meta: RequestMeta, offering: CourseOffering, user, role: str, *, join: bool = False
) -> OfferingInstructor:
    """``join``: someone from outside the course's programme becomes one of its staff in the
    same step (the caller must be allowed to add members); without it they are refused."""
    department_id = offering.course.department_id
    _require(meta, "courses.manage", department_id, offering.course.program_id)
    if _KIND_ROLE[role] not in rbac.roles_of(user):
        raise _lacks_role(role)
    # Nobody gives themself a course they may only read: academic affairs who also teach are put
    # on a course by its department (owner, 2026-11-12).
    if user.pk == meta.actor.pk and not rbac.can_for(
        meta.actor, "learning.manage", offering.course
    ):
        raise PermissionDenied(gettext("The department assigns you to its courses."))
    # Department roles assign the members of the course's programme (those who joined the
    # department itself, before programmes, too); academic affairs / admin assign anyone.
    college_wide = rbac.scope_for(meta.actor, "courses.manage").everything
    course = offering.course
    try:
        with transaction.atomic():
            # The membership is locked while the assignment is made: removing it at the same
            # moment (remove_member, which locks it too) waits, then takes this assignment
            # with it — or this one waits, and finds it gone (review 2026-11-15, R98).
            member = list(
                _staff_links(course)
                .select_for_update()
                .filter(user=user)
                .values_list("pk", flat=True)[:1]
            )
            if join and not member and course.program_id:
                member = [add_member(meta, course.department, user, role, course.program).pk]
            if not college_wide and not member:
                raise ValidationError(
                    {"user": [gettext("Add this person to the programme first.")]}
                )
            instructor = OfferingInstructor.objects.create(offering=offering, user=user, role=role)
            events.instructor_assigned(instructor)
            record(
                meta,
                "offering.instructor_add",
                offering,
                new={"user_id": user.pk, "role": role},
                department_id=department_id,
            )
    except IntegrityError:
        raise Conflict(
            gettext("Already assigned to this course."), code="already_assigned"
        ) from None
    return instructor


def remove_instructor(meta: RequestMeta, instructor: OfferingInstructor) -> None:
    department_id = instructor.offering.course.department_id
    _require(meta, "courses.unassign", department_id, instructor.offering.course.program_id)
    with transaction.atomic():
        record(
            meta,
            "offering.instructor_remove",
            instructor.offering,
            old={"user_id": instructor.user_id, "role": instructor.role},
            department_id=department_id,
        )
        instructor.delete()


def set_ta_grading(meta: RequestMeta, offering: CourseOffering, allowed: bool) -> CourseOffering:
    """Whether the course's TAs may grade in it (docs/03 §1, ``ta_can_grade``)."""
    return _set_ta_permission(meta, offering, "ta_can_grade", allowed, "offering.ta_grading")


def set_ta_announcing(meta: RequestMeta, offering: CourseOffering, allowed: bool) -> CourseOffering:
    """Whether the course's TAs may announce to its students and notify them (docs/03 §1,
    ``ta_can_notify``): given by whoever gives the grading (owner, 2026-12-23)."""
    return _set_ta_permission(meta, offering, "ta_can_notify", allowed, "offering.ta_announcing")


def _set_ta_permission(
    meta: RequestMeta, offering: CourseOffering, field: str, allowed: bool, action: str
) -> CourseOffering:
    """The course's teacher decides, or whoever runs its department or programme."""
    course = offering.course
    teaches = rbac.teaching(meta.actor).filter(offering=offering, role="teacher").exists()
    if not teaches:
        _require(meta, "courses.manage", course.department_id, course.program_id)
    if getattr(offering, field) == allowed:
        return offering
    with transaction.atomic():
        setattr(offering, field, allowed)
        offering.save(update_fields=[field, "updated_at"])
        record(
            meta,
            action,
            offering,
            old={field: not allowed},
            new={field: allowed},
            department_id=course.department_id,
        )
    return offering


# ─── Enrollment ───────────────────────────────────────────────────────────


def _require_own_student(meta: RequestMeta, student: StudentRecord) -> None:
    """The student is one the actor may enrol, by the same capability that opens the course: a
    role that only reads every student does not lend its reach to one that enrols."""
    if not rbac.can_for(meta.actor, "enrollment.manage", student):
        raise PermissionDenied(gettext("This student belongs to another department."))


def _require_open_term(actor, term: Term, field: str) -> None:
    """A closed term takes no new enrolment; the system admin corrects it (owner, 2026-12-25)."""
    if term.is_closed and not rbac.has_role(actor, Role.SYSTEM_ADMIN):
        raise ValidationError(
            {field: [gettext("This term is closed: no student is enrolled in it.")]}
        )


def enroll(meta: RequestMeta, offering: CourseOffering, student: StudentRecord) -> Enrollment:
    department_id = offering.course.department_id
    _require(meta, "enrollment.manage", department_id, offering.course.program_id)
    # A department role enrolls its own department's students, a programme head their
    # programme's; another department's student (a service course) goes through the head
    # registrar (owner 2026-09-29: a department sees nothing of the others).
    _require_own_student(meta, student)
    if student.status != StudentRecord.Status.ACTIVE:
        raise ValidationError(
            {"student_record": [gettext("Only active students can be enrolled.")]}
        )
    if offering.status == CourseOffering.Status.CLOSED:
        raise ValidationError({"offering": [gettext("This offering is closed.")]})
    _require_open_term(meta.actor, offering.term, "offering")
    with transaction.atomic():
        enrollment, created = Enrollment.objects.get_or_create(
            offering=offering, student_record=student, defaults={"source": Enrollment.Source.MANUAL}
        )
        if not created:
            if enrollment.status == Enrollment.Status.ACTIVE:
                raise Conflict(gettext("Already enrolled."), code="already_enrolled")
            enrollment.status = Enrollment.Status.ACTIVE
            enrollment.save(update_fields=["status", "updated_at"])
        record(
            meta,
            "enrollment.add",
            student,
            new={"offering_id": offering.pk},
            department_id=department_id,
        )
    return enrollment


def drop(meta: RequestMeta, enrollment: Enrollment) -> Enrollment:
    department_id = enrollment.offering.course.department_id
    _require(meta, "enrollment.manage", department_id, enrollment.offering.course.program_id)
    # As enroll(): the student must be one this role manages. Another department's student in
    # this department's course (enrolled by the head registrar) is seen in the list, not
    # dropped from here (review 2026-11-15, R99; owner's decision 1).
    _require_own_student(meta, enrollment.student_record)
    if enrollment.status != Enrollment.Status.ACTIVE:
        raise Conflict(gettext("This enrollment is not active."), code="not_active")
    with transaction.atomic():
        enrollment.status = Enrollment.Status.DROPPED
        enrollment.save(update_fields=["status", "updated_at"])
        record(
            meta,
            "enrollment.drop",
            enrollment.student_record,
            old={"offering_id": enrollment.offering_id, "status": "active"},
            department_id=department_id,
        )
    return enrollment


def bulk_enroll(meta: RequestMeta, term: Term, program: Program, level: int) -> dict:
    """Enroll every active student of (program, level) in that level's offerings this term.

    Only the courses of the term's semester (``default_term_order == term.order``) and the
    students in that semester: a level has two semesters, and the second's courses are not
    taken in the first (owner, 2026-11-05). Promote the students before enrolling them.

    Idempotent: existing enrollments are left untouched, so running it again
    only picks up students or offerings added since.
    """
    _require(meta, "enrollment.manage", program.department_id, program.pk)
    _require_open_term(meta.actor, term, "term")
    # A course from before programmes (none) belongs to the whole department: its manager
    # enrolls in it, a programme's head does not — they neither see it nor could drop anyone
    # from it (review 2026-11-15, R102; owner's decision 2).
    mine = Q(course__program=program)
    if rbac.scope_for(meta.actor, "enrollment.manage").allows(program.department_id):
        mine |= Q(course__program__isnull=True, course__department=program.department)
    offerings = list(
        CourseOffering.objects.filter(
            term=term,
            course__default_level=level,
            course__default_term_order=term.order,
            status=CourseOffering.Status.ACTIVE,
        )
        .filter(mine)
        .prefetch_related("course__tracks")
    )
    # A track's course is its students' alone; the rest are everyone's (owner, 2026-12-23).
    tracks = {o.pk: {t.pk for t in o.course.tracks.all()} for o in offerings}
    students = list(
        StudentRecord.objects.filter(
            program=program,
            level=level,
            semester=term.order,
            status=StudentRecord.Status.ACTIVE,
        )
    )
    existing = set(
        Enrollment.objects.filter(offering__in=offerings, student_record__in=students).values_list(
            "offering_id", "student_record_id"
        )
    )
    to_create = [
        Enrollment(offering=o, student_record=s, source=Enrollment.Source.BULK)
        for o in offerings
        for s in students
        if (o.pk, s.pk) not in existing and (not tracks[o.pk] or s.track_id in tracks[o.pk])
    ]
    with transaction.atomic():
        Enrollment.objects.bulk_create(to_create, ignore_conflicts=True)
        summary = {
            "offerings": len(offerings),
            "students": len(students),
            "created": len(to_create),
            "already_enrolled": len(existing),
        }
        record(
            meta,
            "enrollment.bulk",
            program,
            new={"term_id": term.pk, "level": level, **summary},
            department_id=program.department_id,
        )
    return summary
