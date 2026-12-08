"""Numbers stored with an invisible mark, a space or Arabic digits become what a student types.

Production, 2026-12-08: one of the 1,515 imported records began with a direction mark (U+2066)
copied out of the college's PDF, so its student could never match it. The import and the forms
clean the number now (core.text.clean_number); this cleans the ones already stored. A number
that would then equal another record's is left as it is.
"""

import unicodedata

from django.db import migrations


def _clean(value: str) -> str:
    out = []
    for char in unicodedata.normalize("NFKC", value or ""):
        if char.isspace() or unicodedata.category(char) in ("Cf", "Cc"):
            continue
        digit = unicodedata.digit(char, None)
        out.append(char if digit is None or char.isascii() else str(digit))
    return "".join(out)


def clean(apps, schema_editor):
    StudentRecord = apps.get_model("students", "StudentRecord")
    taken = set(StudentRecord.objects.values_list("university_number", flat=True))
    for pk, number in StudentRecord.objects.values_list("pk", "university_number"):
        cleaned = _clean(number).upper()
        if cleaned == number or not cleaned or cleaned in taken:
            continue
        StudentRecord.objects.filter(pk=pk).update(university_number=cleaned)
        taken.add(cleaned)


class Migration(migrations.Migration):
    dependencies = [("students", "0007_student_picks_semester")]

    operations = [migrations.RunPython(clean, migrations.RunPython.noop)]
