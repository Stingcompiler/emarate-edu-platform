"""Years and terms added by mistake can be removed (owner, 2026-12-25); one with anything on it,
or the current one, stays."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from academic.models import AcademicYear, CourseOffering, Term
from academic.services import _ON_A_TERM, _ON_A_YEAR
from accounts.rbac import Role
from admissions.models import AdmissionCycle
from audit.models import AuditLog
from results.models import TermResultRelease
from students.models import PromotionRun

pytestmark = pytest.mark.django_db


@pytest.fixture
def year(term):
    return AcademicYear.objects.create(
        name="2027/2028", starts_on=date(2027, 9, 1), ends_on=date(2028, 7, 31)
    )


@pytest.fixture
def spare(year):
    return Term.objects.create(
        academic_year=year,
        order=1,
        name_ar="فصل بالخطأ",
        starts_on=date(2027, 9, 1),
        ends_on=date(2028, 1, 31),
    )


@pytest.fixture
def admin(api, make_user):
    return api(make_user(Role.SYSTEM_ADMIN))


def term_url(term):
    return f"/api/v1/terms/{term.pk}"


def year_url(year):
    return f"/api/v1/academic-years/{year.pk}"


def refused(response, code, text):
    assert response.status_code == 409, response.data
    assert response.data["code"] == code and text in str(response.data)


def test_an_empty_term_goes_then_its_year(admin, year, spare):
    TermResultRelease.objects.create(term=spare, is_visible=False)
    refused(admin.delete(year_url(year)), "in_use", "الفصول (1)")
    assert admin.delete(term_url(spare)).status_code == 204
    assert admin.delete(year_url(year)).status_code == 204
    assert not AcademicYear.objects.filter(pk=year.pk).exists()
    logged = AuditLog.objects.filter(action__in=["term.delete", "academic_year.delete"])
    assert logged.count() == 2


def test_the_current_ones_stay(admin, term):
    refused(admin.delete(term_url(term)), "is_current", "الفصل الحالي")
    refused(admin.delete(year_url(term.academic_year)), "is_current", "العام الحالي")


def test_a_term_with_courses_stays(admin, spare, it_course):
    CourseOffering.objects.create(course=it_course, term=spare)
    refused(admin.delete(term_url(spare)), "in_use", "المواد المطروحة (1)")


def test_what_the_database_would_drop_silently_keeps_the_term(
    admin, spare, it_program, make_student
):
    student = make_student(it_program, "26-IT-0001")
    run = PromotionRun.objects.create(term=spare)
    refused(admin.delete(term_url(spare)), "in_use", "عمليات الترفيع (1)")
    run.delete()
    type(student).objects.filter(pk=student.pk).update(admitted_term=spare)
    refused(admin.delete(term_url(spare)), "in_use", "سجلات الطلاب (1)")


def test_a_year_with_an_admission_cycle_stays(admin, year):
    now = timezone.now()
    AdmissionCycle.objects.create(
        academic_year=year, name="دورة", opens_at=now, closes_at=now + timedelta(days=30)
    )
    refused(admin.delete(year_url(year)), "in_use", "دورات القبول (1)")


@pytest.mark.parametrize("role", [Role.SYSTEM_SUPERVISOR, Role.HEAD_REGISTRAR])
def test_only_the_system_admin_removes_them(api, make_user, year, spare, role):
    client = api(make_user(role))
    assert client.delete(term_url(spare)).status_code == 403
    assert client.delete(year_url(year)).status_code == 403


@pytest.mark.parametrize(("model", "labels"), [(Term, _ON_A_TERM), (AcademicYear, _ON_A_YEAR)])
def test_everything_that_points_at_them_has_a_name(db, model, labels):
    """A new model with a term is named here, or the refusal shows its technical name."""
    pointing = {
        r.related_model._meta.label
        for r in model._meta.get_fields(include_hidden=True)
        if r.auto_created and (r.one_to_many or r.one_to_one)
    }
    assert pointing - {"results.TermResultRelease"} == set(labels)
