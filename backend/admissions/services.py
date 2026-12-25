"""Application lifecycle (docs/01 K.4–K.6, docs/02 §4.11, docs/05 §8.3).

One transition table decides who may move an application where. Every move
writes an append-only history row and an audit entry.
"""

from __future__ import annotations

import re
import secrets
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from academic.models import Term
from accounts import rbac
from accounts.rbac import Role
from audit.services import SYSTEM, RequestMeta, record
from core.errors import Conflict, Invalid
from core.text import clean_number
from files import trash, validation
from notifications.models import Category, Outbox
from notifications.services import notify
from organization.models import SystemSettings
from students.models import StudentRecord
from students.services import issue_university_number

from .models import (
    Application,
    ApplicationAssignment,
    ApplicationDocument,
    ApplicationFormTemplate,
    ApplicationMessage,
    ApplicationStatusHistory,
    ProgramIntake,
)

S = Application.Status
OPEN_FOR_APPLICANT = {S.DRAFT, S.MISSING_DOCUMENTS}
BEFORE_ACCEPTED = {
    S.DRAFT,
    S.SUBMITTED,
    S.UNDER_REVIEW,
    S.MISSING_DOCUMENTS,
    S.ELIGIBLE,
    S.WAITLISTED,
}
FINISHED = {S.REJECTED, S.WITHDRAWN, S.EXPIRED}

# (from, to) -> who may do it: applicant | reviewer | decider | system
TRANSITIONS: dict[tuple[str, str], str] = {
    (S.DRAFT, S.SUBMITTED): "applicant",
    (S.SUBMITTED, S.UNDER_REVIEW): "reviewer",
    (S.UNDER_REVIEW, S.MISSING_DOCUMENTS): "reviewer",
    (S.MISSING_DOCUMENTS, S.UNDER_REVIEW): "applicant",
    (S.UNDER_REVIEW, S.ELIGIBLE): "reviewer",
    (S.UNDER_REVIEW, S.REJECTED): "decider",
    (S.ELIGIBLE, S.ACCEPTED): "decider",
    (S.ELIGIBLE, S.REJECTED): "decider",
    (S.ELIGIBLE, S.WAITLISTED): "decider",
    (S.WAITLISTED, S.ACCEPTED): "decider",
    (S.WAITLISTED, S.REJECTED): "decider",
    (S.ACCEPTED, S.REGISTERED): "system",  # register_applicant
    (S.REGISTERED, S.ACTIVATED): "system",
    (S.SUBMITTED, S.EXPIRED): "system",
    (S.UNDER_REVIEW, S.EXPIRED): "system",
}
for _status in BEFORE_ACCEPTED:
    TRANSITIONS[(_status, S.WITHDRAWN)] = "applicant"


# ─── Who is who ───────────────────────────────────────────────────────────


def can_review(user, application: Application) -> bool:
    return rbac.can(user, "admissions.review", application.department_id)


def can_decide(user, application: Application, delegated: bool | None = None) -> bool:
    if rbac.can(user, "admissions.manage"):
        return True
    if delegated is None:
        delegated = SystemSettings.load().delegate_decisions_to_registrars
    return delegated and can_review(user, application)


def allowed_transitions(user, application: Application, delegated: bool | None = None) -> list[str]:
    """`delegated` (the delegation switch) may be read once by a caller listing many rows."""
    out = []
    for (source, target), who in TRANSITIONS.items():
        if source != application.status:
            continue
        if (who == "reviewer" and can_review(user, application)) or (
            who == "decider" and can_decide(user, application, delegated)
        ):
            out.append(target)
    return sorted(out)


def seats_taken() -> Coalesce:
    """How many hold a seat of the application's intake: accepted, and the students they became."""
    taken = (
        Application.objects.filter(
            intake=OuterRef("intake"), status__in=[S.ACCEPTED, S.REGISTERED, S.ACTIVATED]
        )
        .order_by()
        .values("intake")
        .annotate(n=Count("pk"))
        .values("n")
    )
    return Coalesce(Subquery(taken, output_field=IntegerField()), 0)


def staff_q(user) -> Q:
    # A department reads the applications to its programmes; a programme head to theirs.
    return rbac.scope_for(user, "admissions.view").q(
        "intake__program__department", "intake__program"
    )


def _record_move(
    application: Application, source: str, target: str, by=None, note: str = ""
) -> None:
    ApplicationStatusHistory.objects.create(
        application=application,
        from_status=source,
        to_status=target,
        changed_by=by,
        note=note[:500],
    )


def _email(application: Application, subject: str, body: str) -> None:
    if not application.email:
        return
    Outbox.objects.create(
        to=application.email,
        subject=f"{subject} — {application.reference_no}",
        body=(
            f"{body}\n\nرقم الطلب: {application.reference_no}\n"
            "تابع طلبك من صفحة «متابعة طلبي» في موقع الكلية."
        ),
    )
    from notifications.services import deliver_outbox_after_commit

    deliver_outbox_after_commit()


# ─── Form templates ───────────────────────────────────────────────────────

FIELD_TYPES = {
    "text",
    "textarea",
    "number",
    "email",
    "phone",
    "date",
    "select",
    "multiselect",
    "boolean",
    "file",
    "note",
    # The college's admission form (owner, 2026-11-01): a year, an amount, an agreement box.
    "year",
    "money",
    "consent",
}

# Who fills a field and who sees it (owner, 2026-11-01). «applicant»: the public form.
# «release»: staff fill it; the applicant sees it only once staff release it (never on the form).
# «staff»: staff only, never shown to the applicant or in the public guide.
AUDIENCES = {"applicant", "release", "staff"}
WIDTHS = {"full", "half"}


def audience(field: dict) -> str:
    return field.get("audience") or "applicant"


def applicant_fields(schema: dict) -> list[dict]:
    return [f for f in schema_fields(schema) if audience(f) == "applicant"]


def public_schema(schema: dict) -> dict:
    """The form as the applicant (and the public guide) may see it: applicant fields only."""
    if not isinstance(schema, dict):
        return {}
    steps = []
    for step in schema.get("steps", []):
        sections = []
        for section in step.get("sections", []):
            fields = [f for f in section.get("fields", []) if audience(f) == "applicant"]
            if fields:
                sections.append({**section, "fields": fields})
        if sections:
            steps.append({**step, "sections": sections})
    return {**schema, "steps": steps}


def _items(container, key: str) -> list[dict]:
    items = container.get(key) if isinstance(container, dict) else None
    return [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []


def schema_fields(schema: dict) -> list[dict]:
    # Anything that is not a step, section or field object is skipped here and reported by
    # check_schema (review 2026-11: a stray string was an AttributeError, a 500).
    return [
        field
        for step in _items(schema, "steps")
        for section in _items(step, "sections")
        for field in _items(section, "fields")
    ]


def _shape_problems(schema: dict) -> list[str]:
    problems = []
    for step in schema["steps"]:
        if not isinstance(step, dict) or not isinstance(step.get("sections", []), list):
            problems.append(gettext("Each step must be an object with a list of sections."))
            continue
        for section in step.get("sections", []):
            if not isinstance(section, dict) or not isinstance(section.get("fields", []), list):
                problems.append(gettext("Each section must be an object with a list of fields."))
                continue
            if any(not isinstance(f, dict) for f in section.get("fields", [])):
                problems.append(gettext("Each field must be an object."))
    return problems


def check_schema(schema: dict) -> list[str]:
    keys, seen = set(), []
    if not isinstance(schema, dict) or not isinstance(schema.get("steps"), list):
        return [gettext("The schema needs a list of steps.")]
    problems = _shape_problems(schema)
    for field in schema_fields(schema):
        key = field.get("key")
        # The head registrar reads the field's label, not its key (review 2026-11: «school: …»).
        name = f"«{field.get('label') or key}»"
        if not key or not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", str(key)):
            problems.append(
                gettext("Field key %(key)s must be lowercase letters, digits or _.")
                % {"key": repr(key)}
            )
        elif key in keys:
            problems.append(gettext("Field key %(key)s is used twice.") % {"key": repr(key)})
        keys.add(key)
        kind = field.get("type")
        if not isinstance(kind, str) or kind not in FIELD_TYPES:
            problems.append(
                gettext("%(field)s: unknown type %(type)s.") % {"field": name, "type": repr(kind)}
            )
        if field.get("type") in ("select", "multiselect") and not field.get("options"):
            problems.append(gettext("%(field)s: add the options.") % {"field": name})
        if field.get("pattern") is not None:
            try:
                re.compile(str(field["pattern"]))
            except re.error:
                problems.append(
                    gettext("%(field)s: the pattern is not a valid regular expression.")
                    % {"field": name}
                )
        if not isinstance(audience(field), str) or audience(field) not in AUDIENCES:
            problems.append(gettext("%(field)s: choose who fills this field.") % {"field": name})
        elif key == "university_number" and audience(field) == "applicant":
            # The registration staff type it (docs/03 §5); an applicant's copy would be ignored.
            problems.append(
                gettext("%(field)s: the university number is filled by the college.")
                % {"field": name}
            )
        if field.get("width") is not None and field.get("width") not in WIDTHS:
            problems.append(gettext("%(field)s: width must be full or half.") % {"field": name})
        condition = field.get("show_if")
        if condition and not isinstance(condition, dict):
            problems.append(gettext("%(field)s: the condition is not valid.") % {"field": name})
        elif condition:
            # Only on a field the applicant fills, above it: no loops, and nobody is held to a
            # field they cannot see (spec §4.3, §5.1; docs/03 §5 — college fields too).
            target = next((f for f in seen if f.get("key") == condition.get("key")), None)
            if target is None:
                problems.append(
                    gettext("%(field)s: the condition must name a field above it.")
                    % {"field": name}
                )
            elif ("in" not in condition and "equals" not in condition) or (
                "in" in condition and not (isinstance(condition["in"], list) and condition["in"])
            ):
                problems.append(
                    gettext("%(field)s: choose the answers that show this field.") % {"field": name}
                )
            elif audience(target) != "applicant":
                problems.append(
                    gettext("%(field)s: the condition must name a field the applicant fills.")
                    % {"field": name}
                )
        seen.append(field)
        accept = field.get("accept")
        if accept is not None and not (
            isinstance(accept, list)
            and accept
            and all(isinstance(a, str) for a in accept)
            and set(accept) <= UPLOAD_TYPES
        ):
            problems.append(
                gettext("%(field)s: accepted files must be some of %(types)s.")
                % {"field": name, "types": ", ".join(sorted(UPLOAD_TYPES))}
            )
    return problems


def _visible(field: dict, answers: dict) -> bool:
    condition = field.get("show_if")
    if not condition:
        return True
    value = answers.get(condition.get("key"))
    if "in" in condition:
        return isinstance(condition["in"], list) and value in condition["in"]
    return value == condition.get("equals")


TEXT_KINDS = {"text", "textarea", "phone", "email", "select"}


def _type_problem(kind: str, value) -> str | None:
    """The value's type, checked before any rule (review 2026-10-25 R20: a regex was skipped for
    a value that was not text, and dates, booleans and phones were not checked at all)."""
    if kind in TEXT_KINDS and not isinstance(value, str):
        return gettext("Must be text.")
    if kind in ("boolean", "consent") and type(value) is not bool:
        return gettext("Must be true or false.")
    if kind == "date":
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return gettext("Must be a date (YYYY-MM-DD).")
        try:
            date.fromisoformat(value)
        except ValueError:
            return gettext("Must be a date (YYYY-MM-DD).")
    if kind == "phone":
        from inquiries.services import normalize_phone

        try:
            if normalize_phone(value) is None:
                return gettext("Invalid phone number.")
        except ValidationError:
            return gettext("Invalid phone number.")
    if kind == "year" and not (type(value) is int and 1900 <= value <= timezone.now().year + 10):
        return gettext("Must be a year.")
    if kind == "multiselect" and not (
        isinstance(value, list) and all(isinstance(v, str) for v in value)
    ):
        return gettext("Choose from the options.")
    return None


def validate_answers(
    schema: dict, answers: dict, documents: set[str], *, who: str = "applicant"
) -> dict[str, str]:
    """The answers of one audience's fields: the applicant's at submission (staff fields are
    never theirs to fill, so never required of them)."""
    errors: dict[str, str] = {}
    for field in schema_fields(schema):
        if (who == "applicant") != (audience(field) == "applicant"):
            continue
        key, kind = field.get("key"), field.get("type")
        if kind == "note" or not _visible(field, answers):
            continue
        value = answers.get(key)
        empty = value in (None, "", [])
        if kind == "file":
            if field.get("required") and key not in documents:
                errors[key] = gettext("Upload this document.")
            continue
        if kind == "consent" and field.get("required") and value is not True:
            errors[key] = gettext("Required.")
            continue
        if empty:
            if field.get("required"):
                errors[key] = gettext("Required.")
            continue
        problem = _type_problem(kind, value)
        if problem:
            errors[key] = problem
            continue
        if kind == "money":
            try:
                amount = Decimal(str(value)) if not isinstance(value, bool) else None
            except InvalidOperation:
                amount = None
            if (
                amount is None
                or not amount.is_finite()
                or amount < 0
                or amount.as_tuple().exponent < -2
            ):
                errors[key] = gettext("Must be an amount.")
            continue
        if kind == "number":
            if isinstance(value, bool):
                errors[key] = gettext("Must be a number.")
                continue
            try:
                number = Decimal(str(value))
            except InvalidOperation:
                errors[key] = gettext("Must be a number.")
                continue
            if not number.is_finite():
                errors[key] = gettext("Must be a number.")
                continue
            if ("min" in field and number < Decimal(str(field["min"]))) or (
                "max" in field and number > Decimal(str(field["max"]))
            ):
                errors[key] = gettext("Out of range.")
        elif kind == "email":
            try:
                validate_email(str(value))
            except DjangoValidationError:
                errors[key] = gettext("Invalid email.")
        elif kind == "select" and value not in field.get("options", []):
            errors[key] = gettext("Choose one of the options.")
        elif kind == "multiselect" and not (
            isinstance(value, list) and set(value) <= set(field.get("options", []))
        ):
            errors[key] = gettext("Choose from the options.")
        if (
            field.get("pattern")
            and isinstance(value, str)
            and not re.fullmatch(field["pattern"], value)
        ):
            errors[key] = gettext("Invalid format.")
    return errors


def template_for(intake: ProgramIntake) -> ApplicationFormTemplate | None:
    """The published version of the intake's form (or of "default"). Never a draft, which may
    still change under its version number; a newer published version replaces a retired one.
    The application keeps the version it started with (review 2026-10-25 R19)."""
    published = ApplicationFormTemplate.objects.filter(
        status=ApplicationFormTemplate.Status.PUBLISHED
    ).order_by("-version")
    name = intake.form_template.name if intake.form_template_id else "default"
    # A programme linked to a copy not yet published keeps the college's default meanwhile.
    return published.filter(name=name).first() or published.filter(name="default").first()


def publish_template(
    meta: RequestMeta, template: ApplicationFormTemplate
) -> ApplicationFormTemplate:
    if template.status != ApplicationFormTemplate.Status.DRAFT:
        raise Conflict(gettext("Only a draft can be published."), code="not_draft")
    problems = check_schema(template.schema)
    if problems:
        raise Invalid({"schema": problems}, code="bad_schema")
    with transaction.atomic():
        ApplicationFormTemplate.objects.filter(
            name=template.name, status=ApplicationFormTemplate.Status.PUBLISHED
        ).update(status=ApplicationFormTemplate.Status.RETIRED)
        template.status = ApplicationFormTemplate.Status.PUBLISHED
        template.save(update_fields=["status", "updated_at"])
        record(meta, "admissions.template_publish", template)
    return template


def new_template_version(
    meta: RequestMeta, template: ApplicationFormTemplate
) -> ApplicationFormTemplate:
    latest = ApplicationFormTemplate.objects.filter(name=template.name).order_by("-version").first()
    draft = ApplicationFormTemplate.objects.create(
        name=template.name,
        version=latest.version + 1,
        schema=template.schema,
        created_by=meta.actor,
    )
    record(meta, "admissions.template_version", draft)
    return draft


# ─── Applicant side ───────────────────────────────────────────────────────


def _reference() -> str:
    # The college's year (Khartoum), not UTC's (review 2026-12-16 L3-002).
    return f"APP-{timezone.localtime():%Y}-{secrets.randbelow(10**6):06d}"


def start(contact, intake: ProgramIntake) -> Application:
    if not intake.accepting():
        raise Invalid(
            {"intake": [gettext("This program is not accepting applications now.")]}, code="closed"
        )
    with transaction.atomic():
        # One applicant's requests wait for each other here: two at once (a double click, a
        # retry) would both pass the checks below and open two applications, or one past the
        # limit (review 2026-12-16 L1-007).
        type(contact).objects.select_for_update().filter(pk=contact.pk).first()
        mine = Application.objects.filter(contact=contact, intake__cycle=intake.cycle).exclude(
            status__in=FINISHED
        )
        if mine.filter(intake__program=intake.program_id).exists():
            raise Conflict(
                gettext("You already have an application for this program."), code="duplicate"
            )
        limit = SystemSettings.load().max_applications_per_cycle
        if mine.count() >= limit:
            raise Conflict(
                gettext("At most %(limit)s applications per admission cycle.") % {"limit": limit},
                code="limit",
            )
        template = template_for(intake)
        for _ in range(5):
            try:
                with transaction.atomic():
                    application = Application.objects.create(
                        reference_no=_reference(),
                        contact=contact,
                        intake=intake,
                        form_template=template,
                        # Not a name borrowed from the email, nor a number nobody checked.
                        full_name="" if contact.name_from_email else contact.name,
                        email=contact.email or "",
                        phone_e164=(contact.phone_e164 or "") if contact.phone_verified_at else "",
                    )
                    _record_move(application, "", S.DRAFT)
                    record(
                        SYSTEM,
                        "admissions.start",
                        application,
                        department_id=application.department_id,
                    )
                return application
            except IntegrityError:
                continue
        raise Conflict(gettext("Please try again."), code="retry")


def own(contact, public_id) -> Application:
    application = (
        Application.objects.select_related(
            "intake__program__department", "intake__cycle__academic_year", "form_template"
        )
        .filter(public_id=public_id, contact=contact)
        .first()
    )
    if application is None:
        raise NotFound()
    return application


def _locked(application: Application) -> Application:
    """Locks the application row for this transaction and re-reads it into the same object: a
    save that arrives after a submission (an autosave in flight) sees the new status, never
    the state it was handed (review 2026-10-08, R01). Callers keep using their object."""
    list(Application.objects.select_for_update().filter(pk=application.pk).values_list("pk"))
    application.refresh_from_db()
    return application


def update(
    contact, application: Application, *, full_name=None, phone_e164=None, answers=None
) -> Application:
    if answers is not None and not isinstance(answers, dict):
        raise ValidationError({"answers": [gettext("Send an object of answers.")]})
    with transaction.atomic():
        application = _locked(application)
        if application.status not in OPEN_FOR_APPLICANT:
            raise Conflict(
                gettext(
                    "The application can only change while it is a draft or missing documents."
                ),
                code="locked",
            )
        changed = ["updated_at"]
        if full_name is not None:
            application.full_name = full_name.strip()[:200]
            changed.append("full_name")
            if application.full_name and contact.name_from_email:
                contact.name, contact.name_from_email = application.full_name, False
                contact.save(update_fields=["name", "name_from_email", "updated_at"])
        if phone_e164 is not None:
            from inquiries.services import normalize_phone

            application.phone_e164 = normalize_phone(phone_e164) or ""
            changed.append("phone_e164")
        if answers is not None:
            schema = application.form_template.schema if application.form_template_id else {}
            closed = {f["key"] for f in schema_fields(schema) if audience(f) != "applicant"} & set(
                answers
            )
            if closed:
                # Staff fields are never the applicant's to write, even sent by hand (spec §3).
                raise ValidationError(
                    {"answers": [gettext("These fields are filled by the college.")]}
                )
            own = {f["key"] for f in applicant_fields(schema)}
            if own:
                # Keys the form does not ask are not kept (an old draft may still carry some):
                # they would otherwise reach the student record at registration (review 2026-11).
                answers = {k: v for k, v in answers.items() if k in own}
            application.answers = {**application.answers, **answers}
            changed.append("answers")
        # Only what the applicant edits: never status or submitted_at.
        application.save(update_fields=changed)
    return application


UPLOAD_TYPES = {"pdf", "jpg", "jpeg", "png"}
UPLOAD_MAX_MB = 10


def _upload_rules(application: Application, doc_type: str) -> dict:
    """The platform's file rules, narrowed by the form's own field when it sets any (``accept``,
    ``max_mb``; review 2026-10-25 R20). A field never widens them."""
    allowed, max_mb = set(UPLOAD_TYPES), UPLOAD_MAX_MB
    template = application.form_template
    for field in schema_fields(template.schema) if template else []:
        if field.get("key") == doc_type and field.get("type") == "file":
            if isinstance(field.get("accept"), list):
                allowed &= {str(a).lower() for a in field["accept"]}
            if isinstance(field.get("max_mb"), (int, float)) and field["max_mb"] > 0:
                max_mb = min(max_mb, field["max_mb"])
    return {"allowed": allowed or set(UPLOAD_TYPES), "max_mb": max_mb}


def add_document(contact, application: Application, doc_type: str, upload) -> ApplicationDocument:
    if application.status not in OPEN_FOR_APPLICANT:
        raise Conflict(
            gettext("Documents can be added while the application is open."), code="locked"
        )
    try:
        kind = validation.check(upload, **_upload_rules(application, doc_type))
    except validation.UploadError as error:
        raise ValidationError({"file": [str(error)]}) from None
    document = None
    try:
        with transaction.atomic():
            _locked(application)
            if application.status not in OPEN_FOR_APPLICANT:
                raise Conflict(
                    gettext("Documents can be added while the application is open."),
                    code="locked",
                )
            # One file per document type: a new upload replaces the old one. The new file is
            # stored first and the old one leaves the disk only once the database change has
            # committed, so a failure on the way never loses the applicant's original
            # (review 2026-10-08, R08).
            replaced = list(application.documents.filter(doc_type=doc_type))
            document = ApplicationDocument.objects.create(
                application=application,
                doc_type=doc_type[:50],
                file=upload,
                name=upload.name[:255],
                size=upload.size,
                mime=kind.mime,
            )
            ApplicationDocument.objects.filter(pk__in=[d.pk for d in replaced]).delete()
            old_files = [d.file.name for d in replaced if d.file]
            transaction.on_commit(lambda: trash.discard(old_files))
    except BaseException:
        if document is not None and document.file:
            document.file.storage.delete(document.file.name)  # not kept: no row points at it
        raise
    return document


def submit(contact, application: Application) -> Application:
    """Idempotent: an already-submitted application is returned unchanged."""
    with transaction.atomic():
        return _submit(_locked(application))


def _registrars(application: Application):
    """Who hears of an application nobody has taken: its department's registrars."""
    User = get_user_model()
    handlers = User.objects.filter(
        is_active=True,
        role_assignments__role=Role.REGISTRAR,
        role_assignments__department=application.department_id,
    ).distinct()
    # A department with no registrar: the head registrar hears of it when the switch is on
    # (docs/03 §2 applications_fallback_to_head_registrar; it was always on before).
    if not handlers.exists() and SystemSettings.load().applications_fallback_to_head_registrar:
        handlers = User.objects.filter(is_active=True, role_assignments__role=Role.HEAD_REGISTRAR)
    return handlers


def _submit(application: Application) -> Application:
    if application.status not in OPEN_FOR_APPLICANT:
        return application
    errors = {}
    if not application.full_name:
        errors["full_name"] = gettext("Required.")
    if not application.email and not application.phone_e164:
        errors["email"] = gettext("Give an email or a phone number.")
    documents = set(application.documents.values_list("doc_type", flat=True))
    template = application.form_template
    if template is not None:
        errors.update(validate_answers(template.schema, application.answers, documents))
    for required in application.intake.required_documents:
        if required.get("required") and required.get("key") not in documents:
            errors[required.get("key", "document")] = gettext("Upload this document.")
    if errors:
        raise Invalid({k: [v] for k, v in errors.items()}, code="incomplete")
    if application.status == S.DRAFT and not application.intake.accepting():
        raise Invalid({"intake": [gettext("The admission window has closed.")]}, code="closed")
    with transaction.atomic():
        source = application.status
        target = S.SUBMITTED if source == S.DRAFT else S.UNDER_REVIEW
        application.status = target
        if source == S.DRAFT:
            application.submitted_at = timezone.now()
        application.save()
        _record_move(application, source, target)
        record(
            SYSTEM,
            "admissions.submit",
            application,
            new={"status": target},
            department_id=application.department_id,
        )
        notify(
            _registrars(application),
            category=Category.COLLEGE,
            title=(
                f"طلب تقديم {'جديد' if source == S.DRAFT else 'استُكمل'}: "
                f"{application.intake.program.name_ar}"
            ),
            body=f"{application.full_name} · {application.reference_no}",
            action_url=f"/applications/{application.public_id}",
        )
        _email(application, "استلمنا طلبك", "شكرًا لتقديمك. سنراجع الطلب ونبلغك بأي تحديث.")
    return application


def withdraw(contact, application: Application) -> Application:
    with transaction.atomic():
        # Read under the same lock as every other move (review 2026-10-25 R17): a withdrawal
        # that loaded the application before it was accepted must not undo the acceptance.
        application = _locked(application)
        if (application.status, S.WITHDRAWN) not in TRANSITIONS:
            raise Conflict(gettext("This application can no longer be withdrawn."), code="locked")
        source = application.status
        application.status = S.WITHDRAWN
        application.save(update_fields=["status", "updated_at"])
        _record_move(application, source, S.WITHDRAWN, note="بطلب المتقدم")
        record(SYSTEM, "admissions.withdraw", application, department_id=application.department_id)
    return application


def applicant_message(contact, application: Application, body: str) -> ApplicationMessage:
    if application.status in FINISHED:
        raise Conflict(gettext("This application is closed."), code="closed")
    message = ApplicationMessage.objects.create(
        application=application, channel=ApplicationMessage.Channel.PORTAL, body=body
    )
    own = application.assigned_registrar
    notify(
        # Whoever holds it, while they may still review it; otherwise those who can act.
        [own] if own is not None and can_review(own, application) else _registrars(application),
        category=Category.COLLEGE,
        title=f"رد من المتقدم {application.full_name}",
        action_url=f"/applications/{application.public_id}",
    )
    return message


def release(meta: RequestMeta, user) -> None:
    """``user`` lost a registrar's role: the open applications they may no longer review go back
    to «غير موزعة»."""
    for application in Application.objects.filter(assigned_registrar=user).exclude(
        status__in=FINISHED
    ):
        if not can_review(user, application):
            _assign(meta, application, None)


# ─── Staff side ───────────────────────────────────────────────────────────


def require_review(user, application: Application) -> None:
    if not can_review(user, application):
        raise PermissionDenied(gettext("This application belongs to another department."))


def claim(meta: RequestMeta, application: Application) -> Application:
    require_review(meta.actor, application)
    return _assign(meta, application, meta.actor)


def assign(meta: RequestMeta, application: Application, registrar) -> Application:
    if not rbac.can(meta.actor, "admissions.manage"):
        raise PermissionDenied()
    if registrar is not None and not rbac.can(
        registrar, "admissions.review", application.department_id
    ):
        raise ValidationError(
            {"registrar": [gettext("This person does not register for this department.")]}
        )
    return _assign(meta, application, registrar)


def _assign(meta, application, registrar) -> Application:
    with transaction.atomic():
        application.assigned_registrar = registrar
        application.save(update_fields=["assigned_registrar", "updated_at"])
        if registrar is not None:
            ApplicationAssignment.objects.create(
                application=application, registrar=registrar, assigned_by=meta.actor
            )
            if registrar != meta.actor:
                notify(
                    [registrar],
                    category=Category.COLLEGE,
                    title=f"أُسند إليك طلب {application.reference_no}",
                    action_url=f"/applications/{application.public_id}",
                )
        record(
            meta,
            "admissions.assign",
            application,
            new={"registrar": getattr(registrar, "pk", None)},
            department_id=application.department_id,
        )
    return application


def transition(
    meta: RequestMeta, application: Application, *, to: str, note: str = ""
) -> Application:
    require_review(meta.actor, application)
    if to not in allowed_transitions(meta.actor, application):
        raise Conflict(
            gettext("You cannot move this application from %(status)s to %(to)s.")
            % {"status": application.status, "to": to},
            code="bad_transition",
        )
    if to == S.MISSING_DOCUMENTS and not note.strip():
        raise ValidationError({"note": [gettext("Tell the applicant what is missing.")]})
    with transaction.atomic():
        # Re-read under a lock: a move made meanwhile (say, accepted) wins and this request
        # gets 409 instead of overwriting a final decision (review 2026-10-04, C3).
        current = Application.objects.select_for_update().get(pk=application.pk)
        if current.status != application.status or to not in allowed_transitions(
            meta.actor, current
        ):
            raise Conflict(
                gettext("This application changed meanwhile; reload it and decide again."),
                code="stale",
            )
        application = current
        source = application.status
        application.status = to
        if to in (S.ACCEPTED, S.REJECTED, S.WAITLISTED):
            application.decided_by = meta.actor
            application.decided_at = timezone.now()
            application.decision_note = note
        if (
            application.assigned_registrar_id is None
            and to == S.UNDER_REVIEW
            and rbac.has_role(meta.actor, Role.REGISTRAR)
        ):
            application.assigned_registrar = meta.actor
        application.save()
        _record_move(application, source, to, by=meta.actor, note=note)
        record(
            meta,
            "admissions.transition",
            application,
            old={"status": source},
            new={"status": to},
            department_id=application.department_id,
        )
        messages = {
            S.MISSING_DOCUMENTS: ("مستندات مطلوبة لطلبك", f"نحتاج منك: {note}"),
            S.ELIGIBLE: ("طلبك مؤهل", "اجتاز طلبك المراجعة الأولية، والقرار النهائي قريبًا."),
            S.ACCEPTED: (
                "تهانينا، قُبلت",
                "قُبل طلبك. ستصلك رسالة برقم النظام وطريقة تفعيل الحساب.",
            ),
            S.REJECTED: ("قرار طلبك", f"نأسف، لم يُقبل الطلب.{f' السبب: {note}' if note else ''}"),
            S.WAITLISTED: ("طلبك في قائمة الانتظار", "سنبلغك فور توفر مقعد."),
        }
        if to in messages:
            _email(application, *messages[to])
    return application


def staff_message(
    meta: RequestMeta, application: Application, *, body: str, channel: str
) -> ApplicationMessage:
    require_review(meta.actor, application)
    if channel not in ("email", "internal"):
        raise ValidationError(
            {"channel": [gettext("Email the applicant or add an internal note.")]}
        )
    with transaction.atomic():
        message = ApplicationMessage.objects.create(
            application=application, author=meta.actor, channel=channel, body=body
        )
        if channel == "email":
            _email(application, "رسالة بخصوص طلبك", body)
        record(meta, f"admissions.{channel}", application, department_id=application.department_id)
    return message


def review_document(
    meta: RequestMeta, document: ApplicationDocument, *, status: str, note: str = ""
) -> ApplicationDocument:
    require_review(meta.actor, document.application)
    document.status = status
    document.note = note[:300]
    document.save(update_fields=["status", "note", "updated_at"])
    record(
        meta,
        "admissions.document_review",
        document.application,
        new={"doc": document.doc_type, "status": status},
        department_id=document.application.department_id,
    )
    return document


def _university_number(program) -> str:
    return issue_university_number(program)


def staff_fields(application: Application) -> list[dict]:
    schema = application.form_template.schema if application.form_template_id else {}
    return [f for f in schema_fields(schema) if audience(f) != "applicant"]


def set_staff_answers(
    meta: RequestMeta, application: Application, *, answers: dict, released: list | None = None
) -> Application:
    """The college's own fields on an application (owner, 2026-11-01): reviewers fill them;
    a release field reaches the applicant only once released, and never alone — only with a
    value. An empty value clears the field."""
    require_review(meta.actor, application)
    if not isinstance(answers, dict):
        raise ValidationError({"answers": [gettext("Send an object of answers.")]})
    fields = {f["key"]: f for f in staff_fields(application)}
    unknown = set(answers) - set(fields)
    if unknown:
        raise ValidationError(
            {
                "answers": [
                    gettext("Not a staff field of this form: %(keys)s")
                    % {"keys": ", ".join(sorted(unknown))}
                ]
            }
        )
    given = {k: v for k, v in answers.items() if v not in (None, "", [])}
    sub = {"steps": [{"sections": [{"fields": [fields[k] for k in given]}]}]}
    # A condition names an applicant field: judge it on the applicant's answers, or a college
    # field with a condition counted as hidden and skipped every check (review 2026-11).
    context = {**application.answers, **application.staff_answers, **given}
    errors = {
        k: v for k, v in validate_answers(sub, context, set(), who="staff").items() if k in given
    }
    if errors:
        raise Invalid({k: [v] for k, v in errors.items()}, code="invalid")
    if application.student_record_id and "university_number" in answers:
        # Registered: the record holds the number; a new one here would show the applicant a
        # number that is not theirs (review 2026-11). Correct it on the student's record.
        current = application.student_record.university_number
        if clean_number(str(answers["university_number"] or "")).upper() != current.upper():
            raise Conflict(
                gettext("The student is registered: change the number on the student record."),
                code="registered",
            )
    # One number in one case: «26-it-5000» is «26-IT-5000» (R78; R90 at admission).
    number = clean_number(str(given.get("university_number", ""))).upper()
    if number:
        given["university_number"] = number
        limit = StudentRecord._meta.get_field("university_number").max_length
        if len(number) > limit:
            raise ValidationError(
                {
                    "university_number": [
                        gettext("At most %(n)s characters.") % {"n": limit},
                    ]
                }
            )
        taken = StudentRecord.objects.filter(university_number__iexact=number)
        if application.student_record_id:
            taken = taken.exclude(pk=application.student_record_id)
        held = Application.objects.filter(staff_answers__university_number=number).exclude(
            pk=application.pk
        )
        if taken.exists() or held.exists():
            raise ValidationError(
                {"university_number": [gettext("This university number is already in use.")]}
            )
    releasable = {k for k, f in fields.items() if audience(f) == "release"}
    if released is not None and not (isinstance(released, list) and set(released) <= releasable):
        raise ValidationError(
            {"released": [gettext("Only fields marked for release can be released.")]}
        )
    with transaction.atomic():
        locked = _locked(application)
        old = {"keys": sorted(locked.staff_answers), "released": list(locked.released_fields)}
        merged = {**locked.staff_answers, **given}
        for key in set(answers) - set(given):
            merged.pop(key, None)
        locked.staff_answers = merged
        if released is not None:
            locked.released_fields = sorted(set(released))
        locked.save(update_fields=["staff_answers", "released_fields", "updated_at"])
        # Keys and releases only: the values (fees, national numbers) stay out of the log.
        record(
            meta,
            "admissions.staff_answers",
            locked,
            old=old,
            new={"keys": sorted(merged), "released": list(locked.released_fields)},
            department_id=locked.department_id,
        )
    return locked


def released_answers(application: Application) -> list[dict]:
    """What the applicant may see of the college's fields: released, and with a value."""
    out = []
    for field in staff_fields(application):
        key = field["key"]
        value = application.staff_answers.get(key)
        if (
            audience(field) == "release"
            and key in application.released_fields
            and value not in (None, "", [])
        ):
            out.append({"key": key, "label": field.get("label", key), "value": value})
    return out


def _registration_details(locked: Application, program) -> dict:
    """What the form adds to the student record: the typed university number when the form
    has that field (owner: the registration staff enter it), the English name, gender,
    nationality, the national number (hashed), the admitted level by its option's place."""
    keys = {f["key"]: f for f in staff_fields(locked)}
    details: dict = {}
    if "university_number" in keys:
        number = str(locked.staff_answers.get("university_number", "")).strip().upper()
        if not number:
            raise ValidationError(
                {"university_number": [gettext("Enter the university number first.")]}
            )
        if StudentRecord.objects.filter(university_number__iexact=number).exists():
            raise ValidationError(
                {"university_number": [gettext("This university number is already in use.")]}
            )
        details["university_number"] = number
    schema = locked.form_template.schema if locked.form_template_id else {}
    fields = applicant_fields(schema)
    # A field its condition hides is not answered: a national number typed before choosing the
    # passport stays in the draft and is not the student's.
    own = {f["key"] for f in fields if _visible(f, locked.answers)}
    answers = {k: v for k, v in locked.answers.items() if not fields or k in own}
    if isinstance(answers.get("full_name_en"), str):
        details["full_name_en"] = answers["full_name_en"].strip()[:200]
    gender = {"ذكر": "male", "أنثى": "female"}.get(answers.get("gender"))
    if gender:
        details["gender"] = gender
    if isinstance(answers.get("nationality"), str):
        details["nationality"] = answers["nationality"][:60]
    if isinstance(answers.get("national_id"), str) and answers["national_id"].strip():
        from students.importer import _hash_national_id

        details["national_id_hash"] = _hash_national_id(answers["national_id"])
    level_field = keys.get("admitted_level")
    level = locked.staff_answers.get("admitted_level")
    if level_field and level in level_field.get("options", []):
        place = level_field["options"].index(level) + 1
        if place <= program.levels_count:
            details["level"] = place
    return details


def register_applicant(
    meta: RequestMeta, application: Application, semester: int = 1
) -> StudentRecord:
    """Accepted applicant → StudentRecord with a university number (docs/01 K.5). Atomic.

    ``semester`` is where the student starts in the level, 1 or 2: the registrar picks it, for
    one admitted in the middle of the year (owner, 2026-11-05).
    """
    if semester not in (1, 2):
        raise ValidationError({"semester": [gettext("The semester is 1 or 2.")]})
    if not rbac.can(meta.actor, "admissions.manage"):
        raise PermissionDenied(gettext("Only the head registrar registers applicants."))
    with transaction.atomic():
        locked = Application.objects.select_for_update().get(pk=application.pk)
        if locked.status != S.ACCEPTED or locked.student_record_id:
            raise Conflict(
                gettext("Only an accepted, not yet registered applicant can be registered."),
                code="bad_state",
            )
        program = locked.intake.program
        details = _registration_details(locked, program)
        # The number the registration staff typed, else the next in the department's series.
        number = details.pop("university_number", None) or _university_number(program)
        record_ = StudentRecord.objects.create(
            **{"level": 1, **details},
            semester=semester,
            university_number=number,
            full_name_ar=locked.full_name,
            program=program,
            email=locked.email,
            phone_e164=locked.phone_e164,
            admitted_term=Term.current(),
            # The registration staff chose the level and semester: the student is not asked.
            semester_chosen_at=timezone.now(),
        )
        locked.student_record = record_
        locked.status = S.REGISTERED
        locked.save(update_fields=["student_record", "status", "updated_at"])
        _record_move(locked, S.ACCEPTED, S.REGISTERED, by=meta.actor)
        record(
            meta,
            "admissions.register",
            locked,
            new={"university_number": record_.university_number},
            department_id=program.department_id,
        )
        from django.conf import settings

        _email(
            locked,
            "رقم النظام وتفعيل الحساب",
            f"رقم النظام: {record_.university_number}\n"
            f"فعّل حسابك من {settings.PORTAL_BASE_URL.rstrip('/')}/register"
            " برقم النظام واسمك وبريدك هذا.",
        )
    return record_


def mark_activated(student_record) -> None:
    """Called when the registered student creates their account (Phase 1 registration)."""
    application = Application.objects.filter(
        student_record=student_record, status=S.REGISTERED
    ).first()
    if application is None:
        return
    application.status = S.ACTIVATED
    application.save(update_fields=["status", "updated_at"])
    _record_move(application, S.REGISTERED, S.ACTIVATED)


EXPIRING = (S.SUBMITTED, S.UNDER_REVIEW)


def expire_closed() -> int:
    """Beat: submitted / under-review applications of a cycle closed for 30 days expire."""
    cutoff = timezone.now() - timedelta(days=30)
    candidates = list(
        Application.objects.filter(
            status__in=EXPIRING, intake__cycle__closes_at__lt=cutoff
        ).values_list("pk", flat=True)
    )
    return sum(_expire_one(pk, cutoff) for pk in candidates)


def _expire_one(pk: int, cutoff) -> bool:
    """One application, locked and checked again (review 2026-10-25 R17): one decided after the
    job picked it keeps the decision."""
    with transaction.atomic():
        list(Application.objects.select_for_update().filter(pk=pk).values_list("pk"))
        application = Application.objects.filter(
            pk=pk, status__in=EXPIRING, intake__cycle__closes_at__lt=cutoff
        ).first()
        if application is None:
            return False
        source = application.status
        application.status = S.EXPIRED
        application.save(update_fields=["status", "updated_at"])
        _record_move(application, source, S.EXPIRED, note="انتهت الدورة")
        record(SYSTEM, "admissions.expire", application, department_id=application.department_id)
    return True


# ─── Documents ────────────────────────────────────────────────────────────


def resolve_document(public_id):
    document = ApplicationDocument.objects.filter(public_id=public_id).first()
    if document is None:
        return None
    return document.file, document.name, document.mime, False


def document_link(document: ApplicationDocument):
    from files.services import sign

    return sign(document.file.name, "a", document.public_id)
