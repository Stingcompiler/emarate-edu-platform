"""Text normalisation for matching people's names typed in different ways."""

import re
import unicodedata

from django.utils.translation import gettext_lazy

# Shown where an author's account was deleted: what it made stays (owner, 2026-12-02).
DELETED_ACCOUNT = gettext_lazy("Deleted account")

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ]")
_TATWEEL = "ـ"
_FOLD = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ئ": "ي",
        "ؤ": "و",
        "ة": "ه",
    }
)


def normalize_name(value: str) -> str:
    """Fold spelling variants so «أحمد  محمّد» matches «احمد محمد».

    Removes diacritics and tatweel, unifies alef/ya/ta-marbuta forms, lower-cases
    Latin letters and collapses whitespace. Used only for comparison — the
    official spelling stored on the record is never changed.
    """
    text = unicodedata.normalize("NFKC", value or "")
    text = _DIACRITICS.sub("", text).replace(_TATWEEL, "")
    text = text.translate(_FOLD).casefold()
    return " ".join(text.split())


def clean_number(value: str) -> str:
    """A university number as it is stored, however it was typed or pasted: Western digits for
    Arabic and Persian ones (a phone's Arabic keyboard writes «٢٢٢١٠٠١٥» for 22210015), and no
    spaces or invisible marks (a list copied out of a PDF carried a direction mark before one
    number: its student could never match it). Production, 2026-12-08: every student who tried
    to register heard «رقم النظام ليس في سجلات الكلية»."""
    out = []
    for char in unicodedata.normalize("NFKC", value or ""):
        if char.isspace() or unicodedata.category(char) in ("Cf", "Cc"):
            continue
        digit = unicodedata.digit(char, None)
        out.append(char if digit is None or char.isascii() else str(digit))
    return "".join(out)


def names_match(typed: str, official: str) -> bool:
    """The same name, however its words are spaced: the college's lists write «عبدالله» and
    «محمدعلي» where a student types «عبد الله» and «محمد علي» (owner, 2026-12-06)."""
    return normalize_name(typed).replace(" ", "") == normalize_name(official).replace(" ", "")
