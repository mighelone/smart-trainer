"""Workout charts coloured by power zone."""

import pytest

from smart_trainer.core.workout import Step, Workout
from smart_trainer.ui.widgets.charts import FREE_RIDE_COLOR, _zone_colors, zone_stretches
from smart_trainer.ui.widgets.tiles import ZONE_COLORS

ZONES = [55, 75, 90, 105, 120, 150, 999]  # % of FTP
Z1, Z2, Z3, Z4, Z5, Z6, Z7 = ZONE_COLORS


@pytest.mark.parametrize(
    ("ftp_fraction", "color"),
    [(0.5, Z1), (0.65, Z2), (0.85, Z3), (1.0, Z4), (1.1, Z5), (1.3, Z6), (2.0, Z7)],
)
def test_a_steady_step_has_the_colour_of_its_zone(ftp_fraction, color):
    assert zone_stretches(Step(60, ftp_fraction), 100, 200, ZONES) == [(100, 160, color)]


def test_a_ramp_changes_colour_where_it_crosses_a_zone_limit():
    # 100 → 200 W at FTP 200: Z1 up to 110 W, Z2 to 150 W, Z3 to 180 W, then Z4
    stretches = zone_stretches(Step(100, 0.5, end=1.0), 0, 200, ZONES)
    assert stretches == [
        (0, pytest.approx(10), Z1),
        (pytest.approx(10), pytest.approx(50), Z2),
        (pytest.approx(50), pytest.approx(80), Z3),
        (pytest.approx(80), 100, Z4),
    ]


def test_a_falling_ramp_too():
    stretches = zone_stretches(Step(100, 1.0, end=0.5), 0, 200, ZONES)
    assert [color for _, _, color in stretches] == [Z4, Z3, Z2, Z1]


def test_a_free_ride_step_is_grey():
    assert zone_stretches(Step(60, 0, free_ride=True), 0, 200, ZONES) == [(0, 60, FREE_RIDE_COLOR)]


def test_the_rider_zones_decide_the_colour():
    # 160 W at FTP 200 is 80 %: Z3 with the default zones, Z2 if Z2 ends at 85 %
    step = Step(60, 160, unit="watts")
    assert zone_stretches(step, 0, 200, ZONES)[0][2] == Z3
    assert zone_stretches(step, 0, 200, [55, 85, 95, 105, 120, 150, 999])[0][2] == Z2


def test_watt_targets_are_coloured_by_zone_too():
    assert zone_stretches(Step(60, 300, unit="watts"), 0, 200, ZONES)[0][2] == Z7


def test_the_visual_map_follows_the_steps_in_time():
    workout = Workout("W", [Step(60, 0.5), Step(30, 1.0), Step(30, 0, free_ride=True)])
    vmap = _zone_colors(workout, 200, ZONES)
    assert vmap["dimension"] == 0 and vmap["seriesIndex"] == 0
    assert vmap["pieces"] == [
        {"gte": 0, "lt": 60, "color": Z1},
        {"gte": 60, "lt": 90, "color": Z4},
        {"gte": 90, "lt": 120, "color": FREE_RIDE_COLOR},
    ]
