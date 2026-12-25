"""The lowest band of a scale is the fail (owner, 2026-12-25)."""

from decimal import Decimal

import pytest

from results.models import GradingScale


@pytest.mark.parametrize(
    "ranges",
    [
        [{"min": "50", "letter": "C", "points": "2"}, {"min": "0", "letter": "D", "points": "0"}],
        [{"min": "0", "letter": "F", "points": "0"}, {"min": "0", "letter": "D", "points": "1"}],
        [{"min": "50", "letter": "C", "points": "2"}],
    ],
)
def test_a_scale_that_would_pass_a_fail_is_refused(ranges):
    from results.models import scale_problem

    assert scale_problem(ranges)


def test_a_scale_saved_before_still_fails_its_lowest_band():
    old = [
        {"min": "50", "letter": "C", "points": "2"},
        {"min": "0", "letter": "D", "points": "0"},
    ]
    letter, _ = GradingScale.grade(old, Decimal(30))
    assert letter == "D" and GradingScale.fails(old, letter)
    assert not GradingScale.fails(old, "C")
