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


def names_match(typed: str, official: str) -> bool:
    """The same name, however its words are spaced: the college's lists write «عبدالله» and
    «محمدعلي» where a student types «عبد الله» and «محمد علي» (owner, 2026-12-06)."""
    return normalize_name(typed).replace(" ", "") == normalize_name(official).replace(" ", "")
