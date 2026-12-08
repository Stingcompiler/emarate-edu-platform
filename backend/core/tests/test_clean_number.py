import pytest

from core.text import clean_number


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("32220219", "32220219"),
        ("٣٢٢٢٠٢١٩", "32220219"),
        ("۳۲۲۲۰۲۱۹", "32220219"),
        ("３２２２０２１９", "32220219"),  # full-width, from some phone keyboards
        (" 3222 0219\t", "32220219"),
        ("⁦32220219⁩", "32220219"),
        ("‎32220219﻿", "32220219"),
        ("26-IT-0001", "26-IT-0001"),  # letters and dashes are the number's own
        ("٢٦-it-٠٠٠١", "26-it-0001"),
        ("", ""),
    ],
)
def test_a_number_is_cleaned_to_what_is_stored(typed, stored):
    assert clean_number(typed) == stored
