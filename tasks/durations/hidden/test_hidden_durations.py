import pytest
from durations import parse_duration

def test_order_free():
    assert parse_duration("30m1h") == 5400

def test_unseen():
    assert parse_duration("1d 1h 1m 1s") == 90061
    assert parse_duration("0s") == 0

@pytest.mark.parametrize("bad", ["", "5", "h", "1x", "1h30", "--1h"])
def test_more_invalid(bad):
    with pytest.raises(ValueError):
        parse_duration(bad)
