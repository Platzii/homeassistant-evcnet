"""Pure helper tests for sensor parsing."""
import pytest

from custom_components.evcnet.sensor import (
    convert_energy_to_kwh,
    convert_time_to_decimal_hours,
    get_total_energy_usage_kwh,
    parse_locale_number,
)


@pytest.mark.parametrize("value,expected", [
    ("2:30", 2.5), ("0:00", 0.0), ("1d03:09", 27.15), ("12d00:30", 288.5),
    ("", 0.0), (None, 0.0), ("garbage", 0.0),
])
def test_convert_time_to_decimal_hours(value, expected):
    assert convert_time_to_decimal_hours(value) == pytest.approx(expected)


@pytest.mark.parametrize("value,expected", [
    ("1,888", 1.888), ("1.888", 1.888), (" 7 ", 7.0), (3, 3.0), (2.5, 2.5),
    (None, 0.0), ("", 0.0), ("n/a", 0.0),
])
def test_parse_locale_number(value, expected):
    assert parse_locale_number(value) == pytest.approx(expected)


@pytest.mark.parametrize("value,unit,expected", [
    (1500, "Wh", 1.5), (2, "kWh", 2.0), (1.5, "MWh", 1500.0), (1, "gwh", 1_000_000.0), (4, "?", 4.0),
])
def test_convert_energy_to_kwh(value, unit, expected):
    assert convert_energy_to_kwh(value, unit) == pytest.approx(expected)


@pytest.mark.parametrize("data,expected", [
    ({"total_energy_usage": [{"number": "1,5", "unit": "MWh"}]}, 1500.0),
    ({"total_energy_usage": [{"number": 250, "unit": "kWh"}]}, 250.0),
    ({"total_energy_usage": []}, 0.0),
    ({}, 0.0),
])
def test_get_total_energy_usage_kwh(data, expected):
    assert get_total_energy_usage_kwh(data) == pytest.approx(expected)
