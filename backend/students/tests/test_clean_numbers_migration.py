"""Migration 0008 over records that exist: stored numbers become what a student types."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("students", "0007_student_picks_semester")]
AFTER = [("students", "0008_clean_university_numbers")]


def _migrate(target):
    """Students at ``target``; every other app stays where the database has it (its head)."""
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    loader = MigrationExecutor(connection).loader
    others = [node for node in loader.graph.leaf_nodes() if node[0] != "students"]
    return loader.project_state(target + others).apps


@pytest.mark.django_db(transaction=True)
def test_stored_numbers_are_cleaned_and_a_clash_is_left():
    apps = _migrate(BEFORE)
    college = apps.get_model("organization", "College").objects.create(code="C", name_ar="ك")
    department = apps.get_model("organization", "Department").objects.create(
        college=college, code="IT", name_ar="تقنية المعلومات"
    )
    program = apps.get_model("organization", "Program").objects.create(
        department=department,
        code="BIT",
        name_ar="تقانة المعلومات",
        degree="bachelor",
        levels_count=4,
        duration_terms=8,
    )
    Record = apps.get_model("students", "StudentRecord")
    facts = {"program": program, "department": department, "level": 1}
    numbers = ["⁦32220219", "٣٢٢٢٠٢٢٠", "32220221", "‏32220221", "26-it-0001"]
    for index, number in enumerate(numbers):
        Record.objects.create(university_number=number, full_name_ar=f"طالب {index}", **facts)
    try:
        apps = _migrate(AFTER)
        Record = apps.get_model("students", "StudentRecord")
        assert sorted(Record.objects.values_list("university_number", flat=True)) == sorted(
            # The fourth would equal the third: left as it is, for the staff to settle.
            ["32220219", "32220220", "32220221", "‏32220221", "26-IT-0001"]
        )
    finally:
        Record.objects.all().delete()
        apps.get_model("organization", "Program").objects.all().delete()
        apps.get_model("organization", "Department").objects.all().delete()
        apps.get_model("organization", "College").objects.all().delete()
        # Back where the suite expects the schema: later migrations add columns (0010).
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
