import math

import pytest

from smart_trainer.core.control import Mode
from smart_trainer.core.engine import Engine
from smart_trainer.core.speed import VirtualSpeed
from smart_trainer.core.state import Reading, Role

T0 = 1_700_000_000


def _bike(kg: float = 75.0, cda: float = 0.32) -> VirtualSpeed:
    return VirtualSpeed(rider_kg=lambda: kg, cda_m2=lambda: cda)


def _settle(bike: VirtualSpeed, power: float, grade: float = 0.0, seconds: int = 600) -> float:
    for _ in range(seconds):
        bike.update(power, grade, 1.0)
    return bike.speed_mps


def _needed_power(speed: float, grade: float, kg: float, cda: float) -> float:
    """Reference model: the power that holds a speed, with the numbers written out."""
    angle = math.atan(grade / 100)
    weight = (kg + 9.0) * 9.81
    road = weight * (0.004 * math.cos(angle) + math.sin(angle))
    return (road + 0.5 * 1.225 * cda * speed**2) * speed


@pytest.mark.parametrize("power", [100, 200, 300])
@pytest.mark.parametrize("grade", [-2.0, 0.0, 5.0])
@pytest.mark.parametrize(("kg", "cda"), [(60.0, 0.25), (86.2, 0.40)])
def test_steady_speed_matches_the_reference_model(power, grade, kg, cda):
    speed = _settle(_bike(kg, cda), power, grade)
    assert _needed_power(speed, grade, kg, cda) == pytest.approx(power, rel=0.005)


def test_200_w_on_the_flat_is_a_realistic_speed():
    assert 33 <= _settle(_bike(86.2), 200) * 3.6 <= 35


def test_a_lower_cda_is_faster_on_the_flat():
    assert _settle(_bike(cda=0.25), 200) > _settle(_bike(cda=0.40), 200)


def test_a_lighter_rider_climbs_faster():
    assert _settle(_bike(kg=60), 250, 6.0) > _settle(_bike(kg=85), 250, 6.0)


def test_the_speed_builds_up_and_dies_down_gradually():
    bike = _bike()
    first = bike.update(200, 0.0, 1.0)
    cruising = _settle(bike, 200) * 3.6
    assert 0 < first < cruising / 2
    coasting = bike.update(0, 0.0, 1.0)
    assert 0.9 * cruising < coasting < cruising
    assert _settle(bike, 0) == 0


@pytest.mark.parametrize("power", [None, 0, -20])
@pytest.mark.parametrize("grade", [0.0, -8.0, 8.0])
def test_without_power_a_standing_bike_stays_put(power, grade):
    assert _bike().update(power, grade, 1.0) == 0


def test_unknown_power_coasts():
    bike, other = _bike(), _bike()
    bike.update(200, 0.0, 5.0)
    other.update(200, 0.0, 5.0)
    assert bike.update(None, 0.0, 1.0) == other.update(0, 0.0, 1.0)


def test_no_time_changes_nothing():
    bike = _bike()
    before = bike.update(200, 0.0, 5.0)
    assert bike.update(200, 0.0, 0.0) == before


@pytest.fixture
async def engine(settings, tmp_path):
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    settings.role_assignment = {Role.TRAINER: "t"}
    async with engine:
        yield engine


async def _ride(engine: Engine, seconds: int, start: int = 0, power: float = 200) -> None:
    for second in range(start, start + seconds):
        engine.selector.on_reading(Reading("t", power=power, cadence=90, speed_kmh=12.0))
        await engine.tick(now_wall=T0 + second, now_mono=float(second))


async def test_the_engine_publishes_both_speeds_and_records_the_virtual_one(engine):
    engine.ride.start(None)
    await _ride(engine, 60)
    assert engine.snapshot.measured_speed_kmh == 12.0
    assert engine.snapshot.speed_kmh > 25
    rows = list(engine.ride.recorder.samples())
    assert rows[-1]["speed_kmh"] == engine.snapshot.speed_kmh
    steps = sum(row["speed_kmh"] / 3.6 for row in rows[1:])  # one second each
    assert rows[-1]["distance_m"] == pytest.approx(steps)


async def test_the_slope_slows_the_rider_down(engine):
    await _ride(engine, 60)
    flat = engine.snapshot.speed_kmh
    engine.controller.set_target(Mode.SLOPE, 6.0)
    await _ride(engine, 60, start=60)
    assert engine.snapshot.speed_kmh < flat / 2


async def test_a_manual_pause_stops_the_bike(engine):
    engine.ride.start(None)
    await _ride(engine, 30)
    distance = engine.ride.recorder.distance_m
    engine.ride.toggle_pause()
    await _ride(engine, 2, start=30)
    assert engine.snapshot.speed_kmh == 0
    assert engine.ride.recorder.distance_m == distance
    engine.ride.toggle_pause()
    await _ride(engine, 2, start=32)
    assert engine.snapshot.speed_kmh > 0


async def test_a_cda_change_applies_right_away(engine):
    await _ride(engine, 120)
    before = engine.snapshot.speed_kmh
    engine.settings.update(cda_m2=0.5)
    await _ride(engine, 60, start=120)
    assert engine.snapshot.speed_kmh < before


@pytest.mark.parametrize("cda", [0, -0.3, 1.5])
def test_an_impossible_cda_is_refused(settings, cda):
    with pytest.raises(ValueError):
        settings.update(cda_m2=cda)
    assert settings.cda_m2 == 0.32
