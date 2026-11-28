import pytest
from durations import parse_duration

def test_basic():
    assert parse_duration("1h30m") == 5400
    assert parse_duration("45s") == 45

def test_days():
    assert parse_duration("2d") == 172800

def test_spaces_and_case():
    assert parse_duration("1H 2M 3S") == 3723

def test_invalid():
    with pytest.raises(ValueError):
        parse_duration("ten minutes")
