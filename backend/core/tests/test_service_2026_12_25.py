"""What keeps the platform going: lists that do not slow with their length, a closed platform
that stays closed, a hook asked again, tokens cleared (2026-12-25)."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from academic.models import Course, CourseOffering, Enrollment
from accounts.rbac import Role
from conftest import PASSWORD
from core import maintenance


def _courses(program, term, record, start, n):
    for i in range(start, start + n):
        course = Course.objects.create(
            department=program.department, program=program, code=f"Q{i}", name_ar=f"مادة {i}"
        )
        offering = CourseOffering.objects.create(course=course, term=term)
        Enrollment.objects.create(offering=offering, student_record=record)


@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/offerings?page_size=100",
        "/api/v1/enrollments?page_size=100",
        "/api/v1/notifications/sent/audiences",
    ],
)
def test_a_longer_list_asks_no_more_queries(
    url, count_queries, make_user, make_student, it_program, it_dept, term
):
    manager = make_user(Role.DEPARTMENT_MANAGER, department=it_dept)
    record = make_student(it_program, "26-IT-0001", user=make_user(Role.STUDENT))
    _courses(it_program, term, record, 0, 2)
    few = count_queries(manager, url)
    _courses(it_program, term, record, 2, 12)
    assert count_queries(manager, url) == few


def test_a_platform_left_closed_stays_closed_without_its_cache(settings, tmp_path, db):
    settings.MEDIA_ROOT = tmp_path
    maintenance.stay_closed("restore")
    cache.clear()
    assert maintenance.state()["reason"] == "restore" and maintenance.check()
    maintenance.end()
    assert maintenance.state() is None and not maintenance.check()


def test_signing_in_brings_the_csrf_cookie(make_user):
    make_user(Role.STUDENT, email="one@ecst.test")
    browser = APIClient(enforce_csrf_checks=False)
    body = {"identifier": "one@ecst.test", "password": PASSWORD}
    assert "csrftoken" in browser.post("/api/v1/auth/login", body).cookies


def test_a_hook_that_does_not_answer_is_asked_again(settings, monkeypatch):
    from celery.exceptions import Retry

    from content import services
    from content.tasks import trigger_site_rebuild

    settings.SITE_REBUILD_HOOK_URL = "https://site.example/hook"
    settings.CELERY_TASK_ALWAYS_EAGER = False
    monkeypatch.setattr(services, "call_rebuild_hook", lambda: False)
    waits = []

    def retry(countdown):
        waits.append(countdown)
        return Retry()

    monkeypatch.setattr(trigger_site_rebuild, "retry", retry)
    with pytest.raises(Retry):
        trigger_site_rebuild.run()
    assert waits == [60]


def test_expired_tokens_are_cleared(make_user):
    from datetime import timedelta

    from django.utils import timezone
    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

    from accounts import services
    from core.tasks import purge_expired_tokens

    services.issue_tokens(make_user(Role.STUDENT))
    services.issue_tokens(make_user(Role.STUDENT))
    old = OutstandingToken.objects.first()
    OutstandingToken.objects.filter(pk=old.pk).update(expires_at=timezone.now() - timedelta(days=1))
    purge_expired_tokens()
    assert OutstandingToken.objects.count() == 1


@pytest.mark.parametrize(
    ("path", "size", "refused"),
    [
        ("/api/visitor/applications", 13, True),
        ("/api/visitor/applications", 11, False),
        ("/api/v1/files", 111, True),
        ("/api/v1/files", 100, False),
        ("/api/v1/videos/0e6f7f0e-1111-4c1b-9f7c-cff7e6dc4c9d/upload", 2000, False),
        ("/api/v1/videos/0e6f7f0e-1111-4c1b-9f7c-cff7e6dc4c9d/upload", 5000, True),
    ],
)
def test_a_body_too_large_is_refused_before_it_is_read(path, size, refused, db):
    response = APIClient().post(path, CONTENT_LENGTH=str(size * 1024 * 1024))
    assert (response.status_code == 413) is refused
