"""Migration 0015: the events manager is folded into the site manager (owner, 2026-12-16)."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("accounts", "0014_student_picks_semester")]
AFTER = [("accounts", "0015_fold_events_manager_into_site_manager")]


def _migrate(target):
    """Accounts at ``target``; every other app stays where the database has it (its head)."""
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    loader = MigrationExecutor(connection).loader
    others = [node for node in loader.graph.leaf_nodes() if node[0] != "accounts"]
    return loader.project_state(target + others).apps


@pytest.mark.django_db(transaction=True)
def test_events_managers_become_site_managers_once():
    apps = _migrate(BEFORE)
    User = apps.get_model("accounts", "User")
    Assignment = apps.get_model("accounts", "RoleAssignment")
    only = User.objects.create(email="events@ecst.test", full_name_ar="مدير فعاليات")
    both = User.objects.create(email="both@ecst.test", full_name_ar="مدير الموقع والفعاليات")
    Assignment.objects.create(user=only, role="events_manager")
    Assignment.objects.create(user=both, role="events_manager")
    Assignment.objects.create(user=both, role="site_manager")
    try:
        apps = _migrate(AFTER)
        Assignment = apps.get_model("accounts", "RoleAssignment")
        held = sorted(Assignment.objects.values_list("user__email", "role"))
        assert held == [("both@ecst.test", "site_manager"), ("events@ecst.test", "site_manager")]
    finally:
        Assignment.objects.all().delete()
        apps.get_model("accounts", "User").objects.filter(email__endswith="@ecst.test").delete()
