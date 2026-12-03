"""Average power of the current workout interval."""

import pytest

from smart_trainer.config import Settings
from smart_trainer.core.engine import Engine
from smart_trainer.core.interval import IntervalAverage
from smart_trainer.core.recorder import list_sessions
from smart_trainer.core.state import Snapshot
from smart_trainer.core.workout import Step, Workout
from smart_trainer.ui.widgets.tiles import interval_display

T0 = 1_700_000_000
WORKOUT = Workout("I", [Step(30, 1.0), Step(30, 0.5), Step(30, 0.0, free_ride=True)])


@pytest.fixture
def ride(tmp_path):
    """An idle ride (FTP 200 W)."""
    engine = Engine.from_settings(Settings(ftp=200, auto_upload=False), sessions=tmp_path)
    yield engine.ride
    engine.ride.close()


def _ride(ride, seconds: int, power: float, start: int = 0) -> None:
    """Ride 1 s ticks at a power."""
    for second in range(start, start + seconds):
        ride.tick(Snapshot(power=power, cadence=90), T0 + second, 1.0)


def test_average_is_time_weighted_and_skips_unknown_power():
    avg = IntervalAverage()
    assert avg.power is None
    avg = avg.update(0, 100, 100, False, 1.0)
    avg = avg.update(0, None, 100, False, 5.0)
    avg = avg.update(0, 200, 100, False, 3.0)
    assert avg.power == 175


def test_update_leaves_the_original_unchanged():
    before = IntervalAverage()
    after = before.update(0, 100, 100, False, 1.0)
    assert (before.power, after.power) == (None, 100)
    assert before == IntervalAverage()


def test_deviation_waits_for_power_to_settle():
    avg = IntervalAverage()
    avg = avg.update(0, 90, 100, False, 9.0)
    assert avg.deviation is None
    avg = avg.update(0, 90, 100, False, 1.0)
    assert avg.deviation == pytest.approx(-0.1)


def test_each_interval_has_its_own_average(ride):
    ride.start(WORKOUT)
    _ride(ride, 29, 180)
    assert ride.interval.power == 180
    assert ride.interval.deviation == pytest.approx(-0.1)
    _ride(ride, 5, 110, start=29)
    assert ride.interval.power == 110
    assert ride.interval.deviation is None


def test_skip_restarts_and_lap_doesnt(ride):
    ride.start(WORKOUT)
    _ride(ride, 10, 200)
    ride.lap()
    _ride(ride, 10, 100, start=10)
    assert ride.interval.power == 150
    ride.skip_step()
    _ride(ride, 1, 90, start=20)
    assert ride.interval.power == 90


def test_pause_doesnt_count(ride):
    ride.start(WORKOUT)
    _ride(ride, 10, 200)
    ride.toggle_pause()
    _ride(ride, 10, 50, start=10)
    assert ride.interval.power == 200


def test_ramp_is_compared_with_the_target_so_far(ride):
    ride.start(Workout("R", [Step(100, 0.5, end=1.5)]))
    for second in range(50):
        power = 100 + 2 * (second + 1)  # exactly on the ramp
        ride.tick(Snapshot(power=power, cadence=90), T0 + second, 1.0)
    assert ride.interval.deviation == pytest.approx(0)


def test_intensity_change_is_compared_with_the_target_ridden(ride):
    ride.start(WORKOUT)
    _ride(ride, 10, 200)
    ride.change_intensity(0.1)
    _ride(ride, 10, 220, start=10)
    assert ride.interval.deviation == pytest.approx(0)


def test_no_target_shows_the_average_alone(ride):
    ride.start(WORKOUT)
    ride.skip_step()
    ride.skip_step()
    _ride(ride, 15, 150)
    assert (ride.interval.power, ride.interval.deviation) == (150, None)


@pytest.mark.parametrize("workout", [None, Workout("Short", [Step(5, 1.0)])])
def test_no_average_outside_an_interval(ride, workout):
    ride.start(workout)
    _ride(ride, 10, 150)  # a free ride, or riding on after the workout
    assert ride.interval.power is None


async def test_finishing_clears_the_average(ride):
    ride.start(WORKOUT)
    _ride(ride, 10, 150)
    await ride.finish(upload=False)
    assert ride.interval.power is None


def test_resume_restores_the_interval_average(ride, tmp_path):
    ride.start(WORKOUT)
    _ride(ride, 30, 200)
    _ride(ride, 12, 90, start=30)
    ride.close()
    again = Engine.from_settings(Settings(ftp=200, auto_upload=False), sessions=tmp_path).ride
    again.resume(list_sessions(tmp_path)[0])
    assert again.interval.power == pytest.approx(ride.interval.power)
    assert again.interval.deviation == pytest.approx(ride.interval.deviation)
    again.close()


GREEN, AMBER, RED = "#22c55e", "#f59e0b", "#ef4444"


@pytest.mark.parametrize(
    ("power", "deviation", "shown"),
    [
        (None, None, ("", None)),
        (194.4, None, ("avg 194 W", None)),
        (200, 0.001, ("avg 200 W · 0 %", GREEN)),
        (190, -0.05, ("avg 190 W · −5 %", GREEN)),
        (212, 0.06, ("avg 212 W · +6 %", AMBER)),
        (180, -0.10, ("avg 180 W · −10 %", AMBER)),
        (222, 0.11, ("avg 222 W · +11 %", RED)),
    ],
)
def test_interval_display(power, deviation, shown):
    assert interval_display(power, deviation) == shown
