import asyncio
from contextlib import asynccontextmanager

import pytest

from smart_trainer.ble import fake
from smart_trainer.config import Settings
from smart_trainer.core.control import SPIRAL_RELEASE_SLOPE, Mode, SpiralGuard
from smart_trainer.core.devices import DeviceHub
from smart_trainer.core.engine import Engine
from smart_trainer.core.recorder import find_unfinished
from smart_trainer.core.ride import FREE_RIDE_ERG_MIN_W, MAX_TICK_DT_S, RideState
from smart_trainer.core.shifting import NEUTRAL_GEAR
from smart_trainer.core.state import ConnState, Role, Snapshot
from smart_trainer.core.workout import Step, Workout
from smart_trainer.obc.protocol import ObcButton
from smart_trainer.ui.context import LiveRide
from smart_trainer.ui.pages.live import ride_status


@asynccontextmanager
async def _engine(tmp_path, power_source="pedals"):
    world = fake.FakeWorld(trainer_bias=1.05, tick_s=0.01)
    settings = Settings(ftp=200, power_source=power_source, auto_upload=False)
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    trainer = fake.FakeTrainer(world=world)
    engine.devices.add(trainer, [Role.TRAINER])
    engine.devices.add(fake.FakePowerMeter(world=world), [Role.POWER, Role.CADENCE])
    engine.devices.add(fake.FakeHeartRate(world=world), [Role.HR])
    await asyncio.sleep(0.4)
    async with engine:
        yield engine, trainer, world


async def _ride(engine, seconds, t0):
    for second in range(seconds):
        await asyncio.sleep(0.02)  # let fake devices react
        await engine.tick(now_wall=t0 + second, now_mono=t0 + second)  # simulated 1 s ticks


async def _finish_and_delete(engine, sessions):
    """Finish the ride and delete it: files are named by the second, so the next would clash."""
    await engine.ride.finish()
    for path in sessions.iterdir():
        path.unlink()


async def test_erg_workout_with_pedal_power_matching(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        wo = Workout("Test", [Step(200, 1.0), Step(60, 1.25)])
        engine.ride.start(wo)
        await _ride(engine, 150, 1_700_000_000)
        assert engine.controller.mode == Mode.ERG and trainer.mode == "erg"
        assert abs(world.true_power - 200) < 6, world.true_power  # pedals hit the target
        assert trainer.value > 205  # trainer was asked for more to compensate its over-reading
        fit = (await engine.ride.finish()).fit
        assert fit and fit.exists() and engine.ride.state == RideState.IDLE
        assert find_unfinished(tmp_path) == []


async def test_trainer_power_source_no_matching(tmp_path):
    async with _engine(tmp_path, power_source="trainer") as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(300, 1.0)]))
        await _ride(engine, 40, 1_700_000_000)
        assert trainer.value == 200
        assert abs(world.true_power * 1.05 - 200) < 6


async def test_choosing_trainer_power_stops_matching_on_the_next_tick(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(300, 1.0)]))
        await _ride(engine, 60, 1_700_000_000)
        assert trainer.value != 200  # matching the pedals
        engine.devices.set_power_source("trainer")
        await _ride(engine, 1, 1_700_000_060)
        assert trainer.value == 200


async def test_a_disconnected_trainer_gets_the_target_when_it_is_back(tmp_path):
    async with _engine(tmp_path, power_source="trainer") as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(300, 1.0)]))
        await _ride(engine, 2, 1_700_000_000)
        trainer.state = ConnState.DISCONNECTED
        engine.ride.set_erg(False)
        await _ride(engine, 2, 1_700_000_002)
        assert trainer.mode == "erg"  # nothing sent while away
        trainer.state = ConnState.CONNECTED
        await _ride(engine, 1, 1_700_000_004)
        assert trainer.mode == "resistance"


async def test_pedal_dropout_falls_back_to_trainer(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(None)
        await _ride(engine, 5, 1_700_000_000)
        assert engine.snapshot.power_source == "fake-pedals"
        world.pedals_alive = False
        await asyncio.sleep(3.2)
        await _ride(engine, 2, 1_700_000_010)
        assert engine.snapshot.power_source == "fake-trainer"
        assert engine.snapshot.warnings


async def test_erg_off_switches_to_resistance_and_resume(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(600, 0.8)]))
        await _ride(engine, 10, 1_700_000_000)
        engine.ride.set_erg(False)
        await _ride(engine, 2, 1_700_000_010)
        assert trainer.mode == "resistance"
    # leaving the block without finishing is crash-like: the session stays active

    s2 = Settings(ftp=200, auto_upload=False)
    async with Engine.from_settings(s2, sessions=tmp_path, run_loop=False) as e2:
        [info] = e2.ride.recoverable_sessions()
        e2.ride.resume(info)
        assert e2.ride.runner and 9 <= e2.ride.runner.elapsed <= 12


async def test_context_manager_runs_and_stops_the_loop(tmp_path):
    engine = Engine.from_settings(Settings(auto_upload=False), sessions=tmp_path, tick_s=0.01)
    calls = 0
    real_tick = engine.tick

    async def counting_tick(now_wall=None, now_mono=None):
        nonlocal calls
        calls += 1
        await real_tick(now_wall, now_mono)

    engine.tick = counting_tick
    async with engine as entered:
        assert entered is engine
        await asyncio.sleep(0.05)
        task = engine._task
        assert task is not None and not task.done()
    assert calls >= 3
    assert task.cancelled() and engine._task is None


@pytest.mark.parametrize(
    ("workout", "seconds", "complete"),
    [
        (Workout("T", [Step(3, 1.0)]), 2, False),  # still running
        (Workout("T", [Step(3, 1.0)]), 8, True),  # past its end, still riding
        (None, 8, False),  # a free ride never completes
    ],
)
async def test_workout_complete(tmp_path, workout, seconds, complete):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(workout)
        await _ride(engine, seconds, 1_700_000_000)
        assert engine.ride.workout_complete is complete


@pytest.fixture
def ride(tmp_path, settings):
    """The ride of an engine without devices (nothing is sent to a trainer).

    Closed afterwards, like the engine does on exit, so its session file is released.
    """
    ride = Engine.from_settings(settings, sessions=tmp_path, run_loop=False).ride
    yield ride
    ride.close()


async def test_selected_workout_is_kept_until_the_ride_finishes(ride):
    workout = Workout("Next", [Step(60, 1.0)])
    ride.select(workout)
    ride.start(ride.next_workout)
    assert ride.runner and ride.runner.workout is workout
    assert ride.next_workout is workout
    await ride.finish()
    assert ride.next_workout is None


async def test_finish_returns_the_fit_and_the_upload_report(ride):
    ride.start(None)
    ride.tick(Snapshot(power=200, cadence=90), now_wall=1_700_000_000)
    result = await ride.finish(upload=True)
    assert result.fit and result.fit.exists()
    assert result.upload and result.upload.messages == [
        "No connection to upload to: saved locally only"
    ]


async def test_finishing_an_idle_ride_records_nothing(ride):
    result = await ride.finish()
    assert result.fit is None and result.upload is None


async def test_selecting_during_a_ride_leaves_it_alone(ride):
    riding, nxt = Workout("Now", [Step(60, 1.0)]), Workout("Later", [Step(60, 0.5)])
    ride.start(riding)
    ride.select(nxt)
    assert ride.runner and ride.runner.workout is riding
    assert ride.next_workout is nxt


def test_selecting_none_means_a_free_ride(ride):
    ride.select(Workout("W", [Step(60, 1.0)]))
    ride.select(None)
    ride.start(ride.next_workout)
    assert ride.runner is None and ride.state == RideState.RIDING


async def test_finish_resets_ride_when_finalize_fails(tmp_path, monkeypatch):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(60, 1.0)]))
        await _ride(engine, 2, 1_700_000_000)

        async def boom(rec, upload=None):
            raise OSError("disk full")

        monkeypatch.setattr(engine.store, "finalize", boom)
        try:
            await engine.ride.finish()
        except OSError:
            pass
        else:
            raise AssertionError("finish() should propagate the failure")
        assert engine.ride.state == RideState.IDLE
        assert engine.ride.recorder is None and engine.ride.runner is None
        assert engine.controller.mode == Mode.RESISTANCE


async def test_controller_timing_uses_monotonic_clock(tmp_path):
    """A wall-clock jump (NTP, sleep/wake) must not change trainer command timing."""
    async with _engine(tmp_path) as (engine, trainer, world):
        sent = []

        async def spy(watts):
            sent.append(watts)

        trainer.set_erg = spy
        engine.ride.start(Workout("T", [Step(600, 1.0)]))
        await engine.tick(now_wall=1_700_000_000, now_mono=100.0)
        await engine.tick(now_wall=1_700_000_001, now_mono=101.0)
        assert len(sent) == 1  # unchanged command: no resend within RESEND_S
        # the wall clock jumps an hour ahead, monotonic time only 1 s
        await engine.tick(now_wall=1_700_003_600, now_mono=102.0)
        assert len(sent) == 1
        await engine.tick(now_wall=1_700_003_610, now_mono=102.0 + engine.controller.RESEND_S)
        assert len(sent) == 2  # resend is due on the monotonic clock


async def test_late_tick_advances_the_workout_by_the_real_time(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(600, 1.0)]))
        await engine.tick(now_wall=1_700_000_000, now_mono=100.0)
        await engine.tick(now_wall=1_700_000_001, now_mono=101.0)
        await engine.tick(now_wall=1_700_000_003.5, now_mono=103.5)  # 2.5 s late
        runner = engine.ride.runner
        assert runner is not None
        assert runner.elapsed == 1.0 + 1.0 + 2.5
        assert engine.ride.seconds == 4.5


async def test_long_stall_is_clamped(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(600, 1.0)]))
        await engine.tick(now_wall=1_700_000_000, now_mono=100.0)
        await engine.tick(now_wall=1_700_000_060, now_mono=160.0)  # a minute without ticks
        assert engine.ride.seconds == 1.0 + MAX_TICK_DT_S


async def test_resume_restores_active_time_without_crash_gap(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(None)
        for second in (0, 1, 2, 600, 601):  # the app was down for ~10 min after t=2
            await engine.tick(now_wall=1_700_000_000 + second, now_mono=100.0 + second)
        live = engine.ride.seconds
    async with Engine.from_settings(
        Settings(ftp=200, auto_upload=False), sessions=tmp_path, run_loop=False
    ) as e2:
        [info] = e2.ride.recoverable_sessions()
        e2.ride.resume(info)
        assert e2.ride.seconds == live == 1 + 1 + 1 + MAX_TICK_DT_S + 1


async def test_spiral_guard_releases_and_resumes_erg(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.ride.start(Workout("T", [Step(600, 1.0)]))
        await _ride(engine, 5, 1_700_000_000)
        assert trainer.mode == "erg"
        world.cadence_base = 35  # grinding to a halt
        await _ride(engine, 6, 1_700_000_005)
        assert engine.controller.erg_released
        assert (trainer.mode, trainer.value) == ("slope", SPIRAL_RELEASE_SLOPE)
        assert engine.controller.mode == Mode.ERG and engine.ride.current_target() == 200
        world.cadence_base = 85  # spun back up
        await _ride(engine, 4, 1_700_000_011)
        assert not engine.controller.erg_released
        assert trainer.mode == "erg" and trainer.value > 195


@pytest.mark.parametrize("on", [True, False])
def test_set_spiral_guard_saves_and_applies(tmp_path, on):
    settings = Settings(auto_upload=False, erg_spiral_guard=not on)
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    engine.set_spiral_guard(on)
    assert settings.erg_spiral_guard is on
    assert isinstance(engine.controller.guard, SpiralGuard) is on


@pytest.mark.parametrize("on", [True, False])
def test_spiral_guard_follows_the_setting(tmp_path, on):
    settings = Settings(auto_upload=False, erg_spiral_guard=on)
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    assert isinstance(engine.controller.guard, SpiralGuard) is on
    assert not engine.controller.erg_released


@pytest.mark.parametrize("on", [True, False])
def test_virtual_shifting_follows_the_setting(tmp_path, on):
    settings = Settings(auto_upload=False, virtual_shifting=on)
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    assert (engine.controller.gearbox is not None) is on


@pytest.mark.parametrize("on", [True, False])
def test_set_virtual_shifting_saves_and_applies(tmp_path, on):
    settings = Settings(auto_upload=False, virtual_shifting=not on)
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    engine.set_virtual_shifting(on)
    assert Settings.load().virtual_shifting is on
    gearbox = engine.controller.gearbox
    assert (gearbox is not None) is on
    assert gearbox is None or gearbox.gear == NEUTRAL_GEAR


async def test_gears_change_what_the_fake_trainer_gets(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        engine.set_virtual_shifting(True)
        engine.ride.start(None)
        engine.controller.set_target(Mode.SLOPE, 1.0)
        await _ride(engine, 3, 1_700_000_000)
        assert (trainer.mode, trainer.value) == ("slope", 1.0)
        engine.controller.shift(3)
        await _ride(engine, 3, 1_700_000_003)
        assert trainer.mode == "slope" and trainer.value > 1.0


async def test_shifter_presses_shift_the_virtual_gears(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])
        engine.set_virtual_shifting(True)
        engine.ride.start(None)
        engine.controller.set_target(Mode.SLOPE, 1.0)
        await _ride(engine, 2, 1_700_000_000)
        assert (trainer.mode, trainer.value) == ("slope", 1.0)
        for button in (ObcButton.SHIFT_UP, ObcButton.SHIFT_UP, ObcButton.SHIFT_DOWN):
            shifter.press(button)
        shifter.hold(ObcButton.SHIFT_UP, repeats=30)  # held: one more gear, not 30
        gearbox = engine.controller.gearbox
        assert gearbox is not None and gearbox.gear == NEUTRAL_GEAR + 2
        await _ride(engine, 2, 1_700_000_002)
        assert trainer.mode == "slope" and trainer.value > 1.0


async def test_shifter_presses_do_nothing_in_erg_mode(tmp_path):
    engine = Engine.from_settings(
        Settings(auto_upload=False, virtual_shifting=True), sessions=tmp_path, run_loop=False
    )
    shifter = fake.FakeShifter()
    engine.devices.add(shifter, [Role.SHIFTER])
    engine.controller.set_target(Mode.ERG, 200.0)
    shifter.press(ObcButton.SHIFT_UP)
    gearbox = engine.controller.gearbox
    assert gearbox is not None and gearbox.gear == NEUTRAL_GEAR
    assert engine.controller.target_for(Mode.ERG) == 200.0
    await engine.devices.stop_all()


async def test_shifter_presses_step_the_resistance(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])
        engine.ride.start(None)
        engine.controller.set_target(Mode.RESISTANCE, 24.0)
        await _ride(engine, 2, 1_700_000_000)
        assert (trainer.mode, trainer.value) == ("resistance", 24.0)
        for button in (ObcButton.SHIFT_UP, ObcButton.SHIFT_UP, ObcButton.SHIFT_DOWN):
            shifter.press(button)
        shifter.hold(ObcButton.SHIFT_UP, repeats=30)  # held: one more step, not 30
        await _ride(engine, 2, 1_700_000_002)
        assert (trainer.mode, trainer.value) == ("resistance", 30.0)  # 24-27-30-27-30


async def test_only_the_assigned_shifter_shifts():
    shifts: list[int] = []
    actions: list = []
    settings = Settings(auto_upload=False)
    hub = DeviceHub(
        settings,
        on_reading=lambda reading: None,
        on_shift=shifts.append,
        on_action=actions.append,
    )
    assigned, other = fake.FakeShifter("shifter-a"), fake.FakeShifter("shifter-b")
    hub.add(assigned, [Role.SHIFTER])
    hub.add(other)
    assigned.press(ObcButton.SHIFT_UP)
    assigned.press(ObcButton.PAUSE)
    other.press(ObcButton.SHIFT_UP)  # another relay of the same controller
    other.press(ObcButton.SHIFT_DOWN)
    other.press(ObcButton.PAUSE)
    other.press(ObcButton.CHANGE_MODE)
    assert shifts == [1]
    assert len(actions) == 1
    await hub.stop_all()


async def test_shifter_toggles_pause_on_an_active_ride(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])

        # Outside a ride, pressing pause does nothing.
        shifter.press(ObcButton.PAUSE)
        assert not engine.ride.manual_pause

        engine.ride.start(None)
        shifter.press(ObcButton.PAUSE)
        assert engine.ride.manual_pause

        shifter.press(ObcButton.PAUSE)
        assert not engine.ride.manual_pause


async def test_shifter_toggles_erg_in_a_workout(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])
        engine.ride.start(Workout("T", [Step(600, 0.8)]))
        await _ride(engine, 2, 1_700_000_000)
        assert engine.ride.erg_enabled
        assert trainer.mode == "erg"

        shifter.press(ObcButton.CHANGE_MODE)
        assert not engine.ride.erg_enabled
        await _ride(engine, 2, 1_700_000_002)
        assert trainer.mode == "resistance"

        shifter.press(ObcButton.CHANGE_MODE)
        assert engine.ride.erg_enabled
        await _ride(engine, 2, 1_700_000_004)
        assert trainer.mode == "erg"


async def test_shifter_toggles_erg_in_a_free_ride(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])
        engine.ride.start(None)
        await _ride(engine, 2, 1_700_000_000)
        assert trainer.mode == "resistance"

        shifter.press(ObcButton.CHANGE_MODE)
        await _ride(engine, 2, 1_700_000_002)
        assert engine.controller.mode == Mode.ERG
        assert trainer.mode == "erg"

        shifter.press(ObcButton.CHANGE_MODE)
        await _ride(engine, 2, 1_700_000_004)
        assert engine.controller.mode == Mode.RESISTANCE
        assert trainer.mode == "resistance"


async def test_change_mode_does_nothing_without_a_ride(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, world):
        shifter = fake.FakeShifter(world=world)
        engine.devices.add(shifter, [Role.SHIFTER])
        engine.ride.select(Workout("T", [Step(600, 0.8)]))
        shifter.press(ObcButton.CHANGE_MODE)
        await _ride(engine, 1, 1_700_000_000)
        assert engine.controller.mode == Mode.RESISTANCE
        assert trainer.mode == "resistance"


@pytest.mark.parametrize(
    ("power", "target"),
    [(183.0, 185), (None, FREE_RIDE_ERG_MIN_W), (0.0, FREE_RIDE_ERG_MIN_W)],
)
async def test_free_ride_erg_holds_the_current_power(tmp_path, power, target):
    async with _engine(tmp_path) as (engine, _, _):
        engine.controller.set_target(Mode.ERG, 320)  # left by an earlier workout
        engine.ride.start(None)
        engine.ride.tick(Snapshot(power=power, power_avg=power, cadence=90), 1_700_000_000)
        engine.ride.toggle_erg()
        assert engine.controller.mode == Mode.ERG
        assert engine.controller.erg_target == target


async def test_free_ride_erg_ignores_the_power_of_the_previous_ride(tmp_path):
    async with _engine(tmp_path) as (engine, _, _):
        engine.ride.start(None)
        engine.ride.tick(Snapshot(power=300, power_avg=300, cadence=90), 1_700_000_000)
        await _finish_and_delete(engine, tmp_path)
        engine.ride.start(None)
        engine.ride.toggle_erg()  # before the first tick of the new ride
        assert engine.controller.erg_target == FREE_RIDE_ERG_MIN_W


@pytest.mark.parametrize("workout", [None, Workout("T", [Step(600, 0.8)])])
async def test_turning_erg_off_returns_to_the_slope(tmp_path, workout):
    async with _engine(tmp_path) as (engine, _, _):
        ride, controller = engine.ride, engine.controller
        ride.start(workout)
        if workout:
            ride.toggle_erg()  # off: the rider controls the trainer
        controller.set_target(Mode.SLOPE, 4.0)
        ride.toggle_erg()
        assert controller.mode == Mode.ERG
        ride.toggle_erg()
        assert controller.mode == Mode.SLOPE
        assert controller.slope_pct == 4.0


async def test_every_ride_starts_with_erg_on(tmp_path):
    async with _engine(tmp_path) as (engine, trainer, _):
        workout = Workout("T", [Step(600, 0.8)])
        engine.ride.start(workout)
        engine.ride.skip_step()  # to the end of the workout
        engine.ride.toggle_erg()
        await _finish_and_delete(engine, tmp_path)
        engine.ride.start(workout)
        await _ride(engine, 2, 1_700_000_000)
        assert engine.ride.erg_enabled
        assert trainer.mode == "erg"


async def test_finishing_a_paused_ride_clears_the_pause(tmp_path):
    async with _engine(tmp_path) as (engine, _, _):
        engine.ride.start(None)
        engine.ride.toggle_pause()
        await engine.ride.finish()
        assert not engine.ride.manual_pause
        assert "PAUSED" not in ride_status(LiveRide.of(engine))


async def test_failing_shifter_action_callback_does_not_crash():
    shifter = fake.FakeShifter()

    def broken(_action):
        raise RuntimeError("boom")

    shifter.subscribe_actions(broken)
    shifter.press(ObcButton.PAUSE)  # logged, not raised


@pytest.fixture
def hanging_erg():
    """A trainer ``set_erg`` that hangs until released, like a trainer dropping mid-write."""

    class HangingErg:
        def __init__(self) -> None:
            self.sent: list[float] = []
            self.release = asyncio.Event()

        async def __call__(self, watts: float) -> None:
            self.sent.append(watts)
            await self.release.wait()

    return HangingErg()


async def test_a_hanging_trainer_command_doesnt_stall_the_ride(tmp_path, hanging_erg):
    async with _engine(tmp_path) as (engine, trainer, world):
        trainer.set_erg = hanging_erg
        engine.control_wait_s = 0.01
        engine.ride.start(None)
        engine.controller.set_target(Mode.ERG, 150.0)
        loop = asyncio.get_running_loop()
        started = loop.time()
        for second, watts in enumerate((150.0, 180.0, 210.0)):
            engine.controller.set_target(Mode.ERG, watts)
            await engine.tick(now_wall=1_700_000_000 + second, now_mono=100.0 + second)
        assert loop.time() - started < 0.5  # three ticks, none waiting for the trainer
        assert engine.ride.seconds == 3
        assert hanging_erg.sent == [150.0]  # one command in flight, none queued behind it
        hanging_erg.release.set()
        await asyncio.sleep(0)
        await engine.tick(now_wall=1_700_000_003, now_mono=103.0)
        assert hanging_erg.sent == [150.0, 210.0]  # then the current target, not the stale ones


async def test_closing_the_engine_cancels_a_command_in_flight(tmp_path, hanging_erg):
    async def ride_and_close() -> None:
        async with _engine(tmp_path) as (engine, trainer, world):
            trainer.set_erg = hanging_erg
            engine.control_wait_s = 0.01
            engine.controller.set_target(Mode.ERG, 150.0)
            await engine.tick(now_wall=1_700_000_000, now_mono=100.0)
            assert hanging_erg.sent == [150.0]

    await asyncio.wait_for(ride_and_close(), 2.0)
