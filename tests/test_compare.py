from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from evals.compare import same_result

ROCK = [("Rock", 835), ("Latin", 386)]


@pytest.mark.parametrize(
    ("expected", "actual", "ordered"),
    [
        (ROCK, [("Latin", 386), ("Rock", 835)], False),
        (ROCK, [(835, "Rock"), (386, "Latin")], False),
        (ROCK, [(1, "Rock", 835), (9, "Latin", 386)], False),
        (ROCK, ROCK, True),
        ([(Decimal("5.65"),)], [(5.6519,)], False),
        ([(2021,)], [(Decimal(2021),)], False),
        ([(datetime(2021, 1, 1),)], [(date(2021, 1, 1),)], False),
        ([(None,)], [(None,)], False),
        ([(13,)], [(timedelta(days=13),)], False),
        ([], [], False),
        # Two expected columns with the same values need two actual ones.
        ([(1, 1), (2, 2)], [(1, 1), (2, 2)], False),
    ],
)
def test_same(expected, actual, ordered):
    assert same_result(expected, actual, ordered)


@pytest.mark.parametrize(
    ("expected", "actual", "ordered"),
    [
        (ROCK, [("Latin", 386), ("Rock", 835)], True),
        (ROCK, [("Rock", 835)], False),
        (ROCK, [*ROCK, ("Metal", 264)], False),
        # Every column has the right values, but paired with the wrong rows.
        (ROCK, [("Rock", 386), ("Latin", 835)], False),
        # Duplicates count.
        ([("a",), ("a",), ("b",)], [("a",), ("b",), ("b",)], False),
        (ROCK, [("Rock",), ("Latin",)], False),
        ([(1, 1), (2, 2)], [(1,), (2,)], False),
        ([(5.65,)], [(5.66,)], False),
        ([(None,)], [(0,)], False),
        ([(13,)], [(timedelta(hours=13),)], False),
        ([("1",)], [(1,)], False),
        ([], [(1,)], False),
        ([(1,)], [], False),
    ],
)
def test_different(expected, actual, ordered):
    assert not same_result(expected, actual, ordered)
