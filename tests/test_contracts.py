import math

import pytest

from mcp_extensions_kit.contracts import CallInfo, arguments_digest


def call(arguments):
    return CallInfo("tool", arguments, "user")


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ({"n": 1}, {"n": 1.0}),
        ({"a": 1, "b": 2}, {"b": 2, "a": 1}),
        ({"n": [1, {"m": 2}]}, {"n": [1.0, {"m": 2.0}]}),
        ({"n": -0.0}, {"n": 0}),
    ],
)
def test_equal_json_values_bind_the_same(left, right):
    assert call(left).binding == call(right).binding


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ({"n": 1}, {"n": 1.5}),
        ({"n": 1}, {"n": "1"}),
        ({"n": 1}, {"n": True}),
        ({"n": []}, {"n": {}}),
    ],
)
def test_different_json_values_bind_differently(left, right):
    assert call(left).binding != call(right).binding


@pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan])
def test_non_finite_numbers_cannot_be_bound(bad):
    with pytest.raises(ValueError):
        arguments_digest({"n": bad})
