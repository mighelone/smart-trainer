"""UI tests with NiceGUI's simulated user (no browser): pages and the mini overlay."""

import asyncio
import sys

import pytest
from nicegui import app, ui
from nicegui.testing import User

from smart_trainer.ble import fake
from smart_trainer.core.control import Mode
from smart_trainer.core.engine import Engine
from smart_trainer.core.ride import RideState
from smart_trainer.core.state import ConnState, Role
from smart_trainer.ui.context import AppContext, LiveRide
from smart_trainer.ui.pages.history import HistoryPage
from smart_trainer.ui.pages.live import ride_status
from smart_trainer.ui.strava_auth import StravaAuthorization
from smart_trainer.ui.theme import CSS as THEME_CSS
from smart_trainer.ui.window import MINI_SIZE

pytestmark = pytest.mark.nicegui_main_file("tests/ui_main.py")


class FakeWindow:
    """Records the calls the app makes on the native window."""

    def __init__(self) -> None:
        self.on_top = False
        self.size = (1400, 900)
        self.position = (50, 60)

    async def get_size(self) -> tuple[int, int]:
        return self.size

    async def get_position(self) -> tuple[int, int]:
        return self.position

    def set_always_on_top(self, on_top: bool) -> None:
        self.on_top = on_top

    def resize(self, width: int, height: int) -> None:
        self.size = (width, height)

    def move(self, left: int, top: int) -> None:
        self.position = (left, top)


@pytest.fixture
def pages(user: User):
    """The pages module imported for this test's simulation (fresh in every test)."""
    return sys.modules["smart_trainer.ui.pages"]


@pytest.fixture
async def context(pages, tmp_path, settings):
    """App context with simulated devices and no connections; its pages are registered."""
    engine = Engine.from_settings(settings, sessions=tmp_path)
    engine.devices.add(fake.FakeTrainer(), [Role.TRAINER, Role.SPEED])
    engine.devices.add(fake.FakePowerMeter(), [Role.POWER, Role.CADENCE])
    engine.devices.add(fake.FakeHeartRate(), [Role.HR])
    strava = StravaAuthorization(settings, 8080, open_url=lambda url: None)
    ctx = AppContext(engine=engine, settings=settings, strava=strava, fake=True)
    pages.register_pages(ctx)
    async with engine:
        await asyncio.sleep(0.4)  # let the fake devices connect
        yield ctx


@pytest.fixture
def engine(context):
    """The engine of the app context."""
    return context.engine


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("/", "Start"),
        ("/workouts", "Workouts"),
        ("/devices", "Scan"),
        ("/history", "History"),
        ("/settings", "Settings"),
    ],
)
async def test_pages_render(user: User, engine, path, text):
    await user.open(path)
    await user.should_see(text)


async def test_mini_toggle_in_browser(user: User, engine):
    await user.open("/")
    user.find(marker="mini").click()
    await user.should_see(marker="mini-expand", retries=20)
    await user.should_see("Free ride: press start", retries=20)
    user.find(marker="mini-expand").click()
    await user.should_see("Elapsed", retries=20)  # back on the full ride page


async def test_mini_start_and_pause(user: User, engine):
    await user.open("/mini")
    user.find(marker="mini-start").click()
    assert engine.ride.state == RideState.RIDING
    await user.should_see("Free ride ·", retries=20)
    user.find(marker="mini-pause").click()
    assert engine.ride.manual_pause
    await user.should_see("PAUSED", retries=20)


async def test_mini_native_window(user: User, engine, pages, monkeypatch):
    window = FakeWindow()
    monkeypatch.setattr(app.native, "main_window", window)  # the app of this simulation
    await user.open("/")
    user.find(marker="mini").click()
    await user.should_see(marker="mini-expand", retries=20)
    assert window.on_top and window.size == MINI_SIZE
    user.find(marker="mini-expand").click()
    await user.should_see("Elapsed", retries=20)
    assert not window.on_top and window.size == (1400, 900) and window.position == (50, 60)


async def test_start_in_mini(user: User, context):
    context.window.start_mini = True
    await user.open("/")
    await user.should_see(marker="mini-expand", retries=20)
    assert not context.window.start_mini


async def test_history_lists_sessions_and_loads_more(user: User, engine, pages, monkeypatch):
    from smart_trainer.core.recorder import Recorder
    from smart_trainer.core.state import Snapshot

    monkeypatch.setattr(HistoryPage, "PAGE_SIZE", 2)
    for index in range(3):
        now = 1_700_000_000 + index * 3600
        rec = Recorder.create(engine.store.directory, f"Ride {index}", 200, None, now=now)
        rec.record(Snapshot(power=200, cadence=90), 0, None, False, "erg", now=now)
        rec.set_status("finished")
        rec.close()
    await user.open("/history")
    await user.should_see("Ride 2", retries=20)
    await user.should_see("Ride 1")
    await user.should_not_see("Ride 0")
    user.find(marker="history-more").click()
    await user.should_see("Ride 0", retries=20)


async def test_ride_chart_gets_live_points(user: User, engine, pages):
    await user.open("/")
    user.find("Start").click()
    assert engine.ride.state == RideState.RIDING
    for _ in range(40):  # the engine ticks at 1 Hz, the chart refreshes every second
        await asyncio.sleep(0.1)
        assert user.client is not None
        charts = [el for el in user.client.elements.values() if isinstance(el, ui.echart)]
        if charts and len(charts[0].options["series"][1]["data"]) >= 2:  # redraw + append
            break
    else:
        raise AssertionError("the chart never got live power points")


class _OutboxCounter:
    """Counts the element updates and deletions a client sends."""

    def __init__(self, client) -> None:
        self.updated: list[str] = []
        self.deleted = 0
        outbox = client.outbox
        real_update, real_delete = outbox.enqueue_update, outbox.enqueue_delete

        def update(el):
            self.updated.append(type(el).__name__)
            real_update(el)

        def delete(el):
            self.deleted += 1
            real_delete(el)

        outbox.enqueue_update, outbox.enqueue_delete = update, delete


async def test_riding_sends_only_what_changed(user: User, engine):
    """Chips aren't rebuilt and the chart isn't resent: only changed tile values go out."""
    # A zone change recolours the power tile: hold 132 W, the middle of zone 2 (110-150 W)
    engine.controller.set_target(Mode.RESISTANCE, 30.0)
    await user.open("/")
    user.find("Start").click()
    for _ in range(100):  # the fake rider builds up from the lower default resistance
        if (engine.snapshot.power_avg or 0) > 125:
            break
        await asyncio.sleep(0.1)
    else:
        raise AssertionError("the power never settled")
    await asyncio.sleep(1.5)  # first chart draw and first chip refresh
    assert user.client is not None
    sent = _OutboxCounter(user.client)
    await asyncio.sleep(4.5)  # a few engine ticks, chart syncs and chip refreshes
    assert sent.deleted == 0
    assert "EChart" not in sent.updated  # new points go as a script, not the whole chart
    assert set(sent.updated) <= {"Label", "LinearProgress"}  # tile values and step progress


async def test_device_chip_follows_the_device_state(user: User, engine):
    await user.open("/")
    trainer = engine.devices.device_for(Role.TRAINER)
    assert trainer is not None
    await user.should_see(f"trainer: {trainer.name} (connected)", retries=20)
    trainer.state = ConnState.DISCONNECTED
    await user.should_see(f"trainer: {trainer.name} (disconnected)", retries=40)


def _record_scripts(user: User, monkeypatch) -> list[str]:
    assert user.client is not None
    scripts: list[str] = []
    real = user.client.run_javascript

    def run_javascript(code, **kwargs):
        scripts.append(code)
        return real(code, **kwargs)

    monkeypatch.setattr(user.client, "run_javascript", run_javascript)
    return scripts


@pytest.mark.parametrize("enabled", [True, False])
async def test_interval_cue_beeps_and_shows_the_next_step(
    user: User, engine, pages, monkeypatch, enabled
):
    from smart_trainer.core.workout import Step, Workout

    engine.settings.interval_cues = enabled
    engine.ride.select(Workout("Cue", [Step(6, 0.75), Step(6, 1.0, text="Push")]))
    await user.open("/")
    scripts = _record_scripts(user, monkeypatch)
    user.find("Start").click()
    for _ in range(40):  # the first tick leaves 5 s in the first step: the cue
        await asyncio.sleep(0.1)
        if engine.ride.cue:
            break
    assert engine.ride.cue is not None
    await asyncio.sleep(0.6)  # the page refreshes twice a second
    beeps = [s for s in scripts if "smartTrainerBeep" in s]
    if enabled:
        assert beeps == ["window.smartTrainerBeep?.(2)"]
        await user.should_see("Push · 200 W for 00:06")
    else:
        assert beeps == []
        assert not user.notify.contains("Push")


async def test_opening_a_page_does_not_replay_an_old_cue(user: User, engine, pages, monkeypatch):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.start(Workout("Cue", [Step(6, 0.75), Step(6, 1.0)]))
    for _ in range(40):
        await asyncio.sleep(0.1)
        if engine.ride.cue:
            break
    assert engine.ride.cue is not None
    await user.open("/mini")
    scripts = _record_scripts(user, monkeypatch)
    await asyncio.sleep(1.0)
    assert not [s for s in scripts if "smartTrainerBeep" in s]


async def _wait_for_step_start(engine) -> None:
    """Wait for the next tick to move to the skipped-to step, then for a page refresh."""
    for _ in range(40):
        await asyncio.sleep(0.1)
        if engine.ride.steps_started:
            break
    assert engine.ride.steps_started == 1
    await asyncio.sleep(0.6)  # the page refreshes twice a second


@pytest.mark.parametrize(
    ("steps", "enabled", "expected"),
    [
        ([30, 30], True, ["window.smartTrainerBeep?.(1)"]),  # one beep as the step starts
        ([30, 30], False, []),
        # a 3 s step is warned as it starts: the warning only, not both at once
        ([30, 3, 30], True, ["window.smartTrainerBeep?.(2)"]),
    ],
)
async def test_a_new_step_starts_with_one_beep(
    user: User, engine, pages, monkeypatch, steps, enabled, expected
):
    from smart_trainer.core.workout import Step, Workout

    engine.settings.interval_cues = enabled
    engine.ride.select(Workout("Starts", [Step(seconds, 0.75) for seconds in steps]))
    await user.open("/")
    scripts = _record_scripts(user, monkeypatch)
    user.find("Start").click()
    engine.ride.skip_step()
    await _wait_for_step_start(engine)
    assert [s for s in scripts if "smartTrainerBeep" in s] == expected


async def test_opening_a_page_does_not_replay_a_step_start(user: User, engine, pages, monkeypatch):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.start(Workout("Starts", [Step(30, 0.75), Step(30, 1.0)]))
    engine.ride.skip_step()
    await _wait_for_step_start(engine)
    await user.open("/mini")
    scripts = _record_scripts(user, monkeypatch)
    await asyncio.sleep(1.0)
    assert not [s for s in scripts if "smartTrainerBeep" in s]


async def test_settings_switch_turns_cues_off(user: User, engine, pages):
    engine.settings.interval_cues = True
    await user.open("/settings")
    user.find(marker="interval-cues").click()
    assert engine.settings.model_dump()["interval_cues"] is False


def _cadence_workout():
    import json
    from pathlib import Path

    from smart_trainer.core.workout import parse_intervals_doc

    doc = json.loads((Path(__file__).parent / "data" / "cadence_endurance_doc.json").read_text())
    return parse_intervals_doc(doc, name="Cadence", ftp=200)


async def test_ride_page_shows_cadence_targets(user: User, engine, pages):
    engine.ride.select(_cadence_workout())  # warmup 85 rpm, then 100 / 70 rpm intervals
    await user.open("/")
    user.find("Start").click()
    await user.should_see("Warmup · 85 rpm", retries=20)  # step card
    await user.should_see("target 85 rpm", retries=20)  # cadence tile
    await user.should_see("@ 100 rpm")  # next line
    engine.ride.skip_step()
    await user.should_see("High Cadence · 100 rpm", retries=20)


async def test_cadence_alert_on_ride_and_mini(user: User, engine, pages):
    engine.ride.select(_cadence_workout())
    await user.open("/")
    user.find("Start").click()
    engine.ride.skip_step()
    engine.ride.skip_step()  # "Low Cadence" at 70 rpm; the fake devices ride ~90 rpm
    await user.should_see("Low Cadence · 70 rpm", retries=20)
    for _ in range(80):  # the alert needs 5 s off target
        await asyncio.sleep(0.1)
        if engine.ride.cadence_alert:
            break
    assert engine.ride.cadence_alert == "high"
    await user.should_see("target 70 rpm · ease off", retries=20)
    await user.should_see("HIGH")
    await user.should_see("Cadence high:", retries=20)
    await user.open("/mini")
    await user.should_see("Cadence high:", retries=20)  # replaces the step line


async def test_ride_status_says_when_bikecontrol_has_no_controller(user: User, engine, pages):
    from smart_trainer.obc.device import NO_CONTROLLER
    from smart_trainer.obc.protocol import ObcButton

    shifter = fake.FakeShifter()
    engine.devices.add(shifter, [Role.SHIFTER])
    shifter.lose_controller()
    assert NO_CONTROLLER in ride_status(LiveRide.of(engine))
    await user.open("/")
    await user.should_see(NO_CONTROLLER, retries=20)
    shifter.press(ObcButton.SHIFT_UP)
    assert NO_CONTROLLER not in ride_status(LiveRide.of(engine))


async def test_ride_page_follows_bikecontrol_erg_and_pause_buttons(user: User, engine, pages):
    from smart_trainer.core.workout import Step, Workout
    from smart_trainer.obc.protocol import ObcButton

    shifter = fake.FakeShifter()
    engine.devices.add(shifter, [Role.SHIFTER])
    engine.ride.start(Workout("T", [Step(600, 0.8)]))
    await user.open("/")
    await user.should_see("Pause", retries=20)
    switch = user.find(kind=ui.switch, marker="erg").elements.pop()
    assert switch.value is True

    shifter.press(ObcButton.CHANGE_MODE)
    assert engine.ride.erg_enabled is False
    await user.should_see("15/38", retries=20)
    assert switch.value is False

    shifter.press(ObcButton.PAUSE)
    await user.should_see("PAUSED", retries=20)
    await user.should_see("Resume", retries=20)

    shifter.press(ObcButton.PAUSE)
    await user.should_not_see("PAUSED", retries=20)
    await user.should_see("Pause", retries=20)


async def test_ride_status_shows_erg_released(user: User, engine, pages, monkeypatch):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.select(Workout("ERG", [Step(600, 1.0)]))
    await user.open("/")
    user.find("Start").click()
    await asyncio.sleep(0.2)
    monkeypatch.setattr(type(engine.controller), "erg_released", property(lambda self: True))
    monkeypatch.setattr(engine.ride, "auto_paused", False)
    assert "ERG released: spin up to 70 rpm" in ride_status(LiveRide.of(engine))
    await user.should_see("ERG released: spin up to 70 rpm", retries=20)


async def test_ride_status_shows_workout_complete(user: User, engine, pages):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.select(Workout("Short", [Step(60, 1.0)]))
    await user.open("/")
    user.find("Start").click()
    assert engine.ride.runner is not None
    assert not any("Workout complete" in line for line in ride_status(LiveRide.of(engine)))
    engine.ride.runner.advance(61)
    await user.should_see("Workout complete: keep riding or press Finish", retries=20)
    await user.open("/mini")
    await user.should_see("Workout complete: keep riding or press Finish", retries=20)


async def test_settings_switch_turns_the_spiral_guard_off(user: User, engine, pages):
    from smart_trainer.core.control import SpiralGuard

    engine.settings.erg_spiral_guard = True
    engine.controller.guard = SpiralGuard()
    await user.open("/settings")
    user.find(marker="erg-spiral-guard").click()
    assert engine.settings.model_dump()["erg_spiral_guard"] is False
    assert engine.controller.guard is None
    user.find(marker="erg-spiral-guard").click()  # and back on
    assert isinstance(engine.controller.guard, SpiralGuard)


async def test_ride_controls_come_before_the_chart(user: User, engine):
    # NiceGUI shows a column's elements in the order they were created, and element ids grow
    # in that order: the controls must not be pushed below the chart
    await user.open("/")
    start = user.find("Start").elements.pop()
    slider = user.find(marker="manual-slider").elements.pop()
    chart = user.find(marker="ride-chart").elements.pop()
    assert start.id < slider.id < chart.id


async def test_the_ride_chart_takes_the_height_left(user: User, engine):
    # The theme's .ride-page / .ride-chart rules size the chart to the window, so the ride page
    # fits a short window (e.g. the Mac app) without scrolling
    await user.open("/")
    chart = user.find(marker="ride-chart").elements.pop()
    assert "ride-chart" in chart.classes
    page = chart.parent_slot.parent if chart.parent_slot else None
    assert page is not None and "ride-page" in page.classes
    assert ".ride-chart .nicegui-echart" in THEME_CSS


async def test_manual_control_sets_the_trainer_target(user: User, engine):
    await user.open("/")
    mode = user.find(marker="manual-mode").elements.pop()
    slider = user.find(marker="manual-slider").elements.pop()
    assert isinstance(mode, ui.toggle) and isinstance(slider, ui.slider)
    mode.value = "slope"
    slider.value = 4.5
    assert engine.controller.mode == Mode.SLOPE
    assert engine.controller.target_for(Mode.SLOPE) == 4.5


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (Mode.ERG, {"min": 50, "max": 600, "step": 5}),
        (Mode.SLOPE, {"min": -10, "max": 20, "step": 0.5}),
        (Mode.RESISTANCE, {"min": 0, "max": 100, "step": 0.5}),
    ],
)
async def test_manual_slider_range_is_numeric_for_each_mode(user: User, engine, mode, expected):
    # Quasar computes `min + ratio * (max - min)` while dragging: a string min turns that
    # into string concatenation and the slider throws, freezing the page mid-drag
    await user.open("/")
    toggle = user.find(marker="manual-mode").elements.pop()
    slider = user.find(marker="manual-slider").elements.pop()
    assert isinstance(toggle, ui.toggle) and isinstance(slider, ui.slider)
    toggle.value = "slope" if mode == Mode.RESISTANCE else mode.value  # force a real change
    toggle.value = mode.value
    assert {key: slider.props[key] for key in expected} == expected
    assert all(isinstance(slider.props[key], (int, float)) for key in expected)


async def test_manual_slider_opens_with_the_range_of_the_current_mode(user: User, engine):
    engine.controller.set_target(Mode.ERG, 200)
    await user.open("/")
    slider = user.find(marker="manual-slider").elements.pop()
    assert isinstance(slider, ui.slider)
    assert (slider.props["min"], slider.props["max"], slider.value) == (50, 600, 200)


async def test_settings_save_updates_profile_and_power_matching(user: User, engine, pages):
    settings = engine.settings
    settings.sync_profile = False
    power_match = engine.controller.matcher.cfg
    await user.open("/settings")
    for marker, value in (("ftp", 265), ("max-offset", 45), ("cda", 0.28)):
        field = user.find(marker=marker).elements.pop()
        assert isinstance(field, ui.number)
        field.value = value
    user.find(marker="save-settings").click()
    await user.should_see("Settings saved")
    assert settings.ftp == 265 and settings.cda_m2 == 0.28
    assert power_match.max_offset_w == 45  # the controller sees the change right away


async def test_cda_is_saved_while_the_profile_is_synced(user: User, engine):
    engine.settings.sync_profile = True
    await user.open("/settings")
    cda = user.find(marker="cda").elements.pop()
    assert isinstance(cda, ui.number)
    cda.value = 0.4
    user.find(marker="save-settings").click()
    await user.should_see("Settings saved")
    assert engine.settings.cda_m2 == 0.4


async def test_start_rides_the_selected_workout(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    workout = Workout("Picked", [Step(600, 0.6)])
    engine.ride.select(workout)
    await user.open("/workouts")
    await user.should_see("Picked")
    await user.open("/")
    await user.should_see("Picked")
    user.find("Start").click()
    await user.should_see("Started: Picked")
    assert engine.ride.runner and engine.ride.runner.workout is workout


async def test_live_ride_reads_the_latest_snapshot(tmp_path, settings):
    engine = Engine.from_settings(settings, sessions=tmp_path, run_loop=False)
    live = LiveRide.of(engine)
    before = live.snapshot()
    await engine.tick(now_wall=1_700_000_000, now_mono=1.0)  # publishes a new snapshot
    assert live.snapshot() is engine.snapshot and live.snapshot() is not before


async def test_mini_shows_the_workout_step_and_changes_intensity(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.start(Workout("Mini", [Step(600, 0.6), Step(300, 1.0)]))
    await user.open("/mini")
    await user.should_see("1/2 · 100%", retries=20)  # interval tile
    await user.should_see("of 15:00")  # step line: elapsed of the workout duration
    user.find(marker="mini-plus").click()
    assert engine.ride.runner and engine.ride.runner.intensity == pytest.approx(1.05)
    await user.should_see("1/2 · 105%", retries=20)


async def test_mini_hides_intensity_in_a_free_ride(user: User, engine):
    await user.open("/mini")
    user.find(marker="mini-start").click()
    await user.should_see("free ride", retries=20)
    await user.should_not_see(marker="mini-plus")


async def test_ride_tiles_show_source_command_and_heart_rate(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    engine.settings.update(max_hr=200)
    engine.ride.select(Workout("Tiles", [Step(600, 1.0)]))
    await user.open("/")
    user.find("Start").click()
    await user.should_see("from pedals", retries=30)  # power tile
    await user.should_see("trainer command 200 W", retries=30)  # target tile
    await user.should_see("of max", retries=30)  # heart-rate tile


def _unfinished_session(directory) -> None:
    """Leave a session still marked active, as after a crash."""
    from smart_trainer.core.recorder import Recorder
    from smart_trainer.core.state import Snapshot

    rec = Recorder.create(directory, "Crashed", 200, None, now=1_700_000_000)
    rec.record(Snapshot(power=200, cadence=90), 0, None, False, "erg", now=1_700_000_000)
    rec.close()


async def test_recovery_dialog_resumes_an_unfinished_session(user: User, engine):
    _unfinished_session(engine.store.directory)
    await user.open("/")
    await user.should_see("Unfinished session found", retries=20)
    user.find("Resume").click()
    await user.should_see("Session resumed: start pedalling", retries=20)
    assert engine.ride.state == RideState.RIDING


async def test_recovery_dialog_discards_an_unfinished_session(user: User, engine):
    _unfinished_session(engine.store.directory)
    await user.open("/")
    await user.should_see("Unfinished session found", retries=20)
    user.find("Discard").click()
    await user.should_see("Session moved to sessions/discarded", retries=20)
    assert not engine.ride.recoverable_sessions()
    assert list((engine.store.directory / "discarded").iterdir())


async def test_recovery_dialog_finishes_an_unfinished_session(user: User, engine):
    _unfinished_session(engine.store.directory)
    await user.open("/")
    await user.should_see("Unfinished session found", retries=20)
    user.find("Finish & save").click()
    await user.should_see("Saved session-", retries=20)
    assert not engine.ride.recoverable_sessions()


def _charts(user: User) -> list[ui.echart]:
    assert user.client is not None
    return [el for el in user.client.elements.values() if isinstance(el, ui.echart)]


async def test_workout_chart_draws_the_target_profile(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.select(Workout("Profile", [Step(300, 0.5), Step(120, 1.0)]))
    await user.open("/")
    await user.should_see("Profile", retries=20)
    [chart] = _charts(user)
    opts = chart.options
    assert opts["xAxis"]["max"] == 420
    assert [s["name"] for s in opts["series"]] == ["Target", "Power", "HR"]
    assert opts["series"][0]["data"][0] == [0, 100]  # 50 % of a 200 W FTP
    assert len(opts["yAxis"]) == 2
    assert [piece["lt"] for piece in opts["visualMap"]["pieces"]] == [300, 420]  # by zone


async def test_a_free_ride_chart_has_no_zone_colours(user: User, engine):
    await user.open("/")
    await user.should_see(marker="ride-chart")
    for _ in range(20):  # the page's first refresh builds the chart
        if _charts(user):
            break
        await asyncio.sleep(0.05)
    [chart] = _charts(user)
    assert "visualMap" not in chart.options


async def test_start_uses_the_main_colour(user: User, engine):
    await user.open("/")
    start = user.find(kind=ui.button, content="Start").elements.pop()
    assert start.props["color"] == "primary"


async def test_workout_preview_chart_is_compact(user: User, engine):
    await user.open("/workouts")
    await user.should_see("Workouts", retries=20)
    previews = _charts(user)
    assert previews
    for chart in previews:
        assert [s["name"] for s in chart.options["series"]] == ["Target"]
        assert chart.options["xAxis"]["show"] is False  # the shape alone, no axes
        assert all(axis["show"] is False for axis in chart.options["yAxis"])


async def test_gear_buttons_shift_in_slope_mode(user: User, engine):
    engine.set_virtual_shifting(True)
    engine.controller.set_target(Mode.SLOPE, 2.0)
    await user.open("/")
    await user.should_see(marker="gear", retries=20)
    await user.should_see("Gear 8/15", retries=20)
    user.find(marker="shift-up").click()
    user.find(marker="shift-up").click()
    assert engine.controller.gearbox is not None and engine.controller.gearbox.gear == 10
    await user.should_see("Gear 10/15", retries=20)
    user.find(marker="shift-down").click()
    await user.should_see("Gear 9/15", retries=20)


async def test_shift_buttons_are_hidden_in_erg_mode(user: User, engine):
    engine.set_virtual_shifting(True)
    engine.controller.set_target(Mode.ERG, 200.0)
    await user.open("/")
    await asyncio.sleep(0.6)  # let the refresh timer run
    await user.should_not_see(marker="shift-up")


@pytest.mark.parametrize("virtual_shifting", [False, True])
async def test_shift_buttons_step_the_resistance(user: User, engine, virtual_shifting):
    engine.set_virtual_shifting(virtual_shifting)
    engine.controller.set_target(Mode.RESISTANCE, 24.0)
    await user.open("/")
    await user.should_see(marker="shift-up", retries=20)
    await user.should_see("25/38", retries=20)
    user.find(marker="shift-up").click()
    await user.should_see("26/38", retries=20)
    await user.should_not_see("27%")
    engine.controller.shift(-2)  # as a Click press does, outside the page
    await user.should_see("24/38", retries=20)
    assert engine.controller.target_for(Mode.RESISTANCE) == 21.5
    await user.should_not_see(marker="gear")


async def test_the_slider_is_hidden_in_resistance_mode(user: User, engine):
    engine.controller.set_target(Mode.RESISTANCE, 24.0)
    await user.open("/")
    await user.should_see(marker="level", retries=20)
    await user.should_not_see(marker="manual-slider", retries=20)
    engine.controller.set_target(Mode.SLOPE, 2.0)
    await user.should_see(marker="manual-slider", retries=20)
    await user.should_not_see(marker="level", retries=20)


async def test_refresh_keeps_a_resistance_between_two_levels(user: User, engine):
    engine.controller.set_target(Mode.RESISTANCE, 25.0)  # e.g. set before the levels changed
    await user.open("/")
    await user.should_see("25/38", retries=20)  # nearest: 24 %
    await asyncio.sleep(0.6)  # let the refresh timer run
    assert engine.controller.target_for(Mode.RESISTANCE) == 25.0


@pytest.mark.parametrize(("keys", "gear"), [("+", 9), ("=", 9), ("-", 7), ("++-", 9), ("x", 8)])
async def test_keys_shift_gears(user: User, engine, keys, gear):
    engine.set_virtual_shifting(True)
    engine.controller.set_target(Mode.SLOPE, 2.0)
    await user.open("/")
    keyboard = user.find(ui.keyboard)
    for key in keys:
        for action in ("keydown", "keyup"):  # one press: only keydown shifts
            keyboard.trigger("key", _key_event(key, action))
    assert engine.controller.gearbox is not None and engine.controller.gearbox.gear == gear


def _key_event(key: str, action: str) -> dict:
    """The arguments ``ui.keyboard`` gets from the browser for a key event."""
    return {
        "action": action,
        "repeat": False,
        "key": key,
        "code": "",
        "location": 0,
        "altKey": False,
        "ctrlKey": False,
        "metaKey": False,
        "shiftKey": False,
    }


async def test_settings_switch_turns_virtual_shifting_on(user: User, engine, pages):
    await user.open("/settings")
    user.find(marker="virtual-shifting").click()
    assert engine.settings.model_dump()["virtual_shifting"] is True
    assert engine.controller.gearbox is not None
    user.find(marker="virtual-shifting").click()  # and back off
    assert engine.controller.gearbox is None


async def test_scan_lists_bikecontrol_on_the_network_next_to_bluetooth(
    user: User, engine, monkeypatch
):
    from smart_trainer.ble import scanner
    from smart_trainer.ble.device import DriverId
    from smart_trainer.obc import discovery

    async def scan(timeout: float) -> list[scanner.Discovered]:
        raise OSError("Bluetooth is off")

    async def browse(timeout: float) -> list[scanner.Discovered]:
        # the fake driver, so pairing doesn't reach for the network
        return [
            scanner.Discovered(
                "bc._openbikecontrol._tcp.local.", "BikeControl", None, [DriverId.FAKE_SHIFTER]
            )
        ]

    monkeypatch.setattr(scanner, "scan", scan)
    monkeypatch.setattr(discovery, "browse", browse)
    await user.open("/devices")
    user.find("Scan").click()
    await user.should_see("network", retries=20)  # found over the network, not Bluetooth
    await user.should_see("Shifter")  # its role, as a label
    user.find("Use as shifter").click()
    assert engine.devices.assignment.get(Role.SHIFTER) == "bc._openbikecontrol._tcp.local."


async def test_target_tile_shows_the_interval_average(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.select(Workout("Average", [Step(600, 1.0)]))
    await user.open("/")
    await user.should_not_see("avg ")
    user.find("Start").click()
    await user.should_see("avg ", retries=30)
    await user.should_see("trainer command", retries=30)
    await user.open("/mini")
    await user.should_see("avg ", retries=30)
    await user.should_not_see("trainer command")  # the average takes its line


@pytest.mark.parametrize(
    ("appearance", "dark"), [("system", None), ("light", False), ("dark", True)]
)
@pytest.mark.parametrize("path", ["/", "/mini", "/workouts", "/devices", "/history", "/settings"])
async def test_pages_follow_the_appearance(user: User, engine, path, appearance, dark):
    engine.settings.update(appearance=appearance)
    await user.open(path)
    assert user.find(kind=ui.dark_mode).elements.pop().value is dark


async def test_appearance_switch_applies_at_once_and_is_saved(user: User, engine):
    await user.open("/settings")
    user.find(kind=ui.toggle, marker="appearance").elements.pop().value = "light"
    assert engine.settings.appearance == "light"
    assert user.find(kind=ui.dark_mode).elements.pop().value is False


async def test_the_app_serves_its_fonts(user: User, engine):
    from smart_trainer.ui.theme import CSS, FONTS_DIR

    fonts = sorted(path.name for path in FONTS_DIR.glob("*.woff2"))
    assert fonts and all(f"/fonts/{name}" in CSS for name in fonts)
    for name in fonts:
        response = await user.http_client.get(f"/fonts/{name}")
        assert response.status_code == 200 and response.content[:4] == b"wOF2"


@pytest.mark.parametrize(("showing_dark", "switched_to"), [(True, "light"), (False, "dark")])
async def test_header_button_switches_light_and_dark(user: User, engine, showing_dark, switched_to):
    import re

    user.javascript_rules[re.compile(r".*body--dark.*")] = lambda match: showing_dark
    await user.open("/")  # following the device: only the page knows which mode it shows
    user.find(marker="light-dark").click()
    await user.should_see(marker="light-dark")  # let the click's handler run
    for _ in range(20):
        if engine.settings.appearance != "system":
            break
        await asyncio.sleep(0.05)
    assert engine.settings.appearance == switched_to
    assert user.find(kind=ui.dark_mode).elements.pop().value is (switched_to == "dark")


async def test_settings_toggle_follows_the_header_button(user: User, engine):
    await user.open("/settings")
    engine.settings.update(appearance="dark")  # as the header button does
    toggle = user.find(kind=ui.toggle, marker="appearance").elements.pop()
    for _ in range(20):
        if toggle.value == "dark":
            break
        await asyncio.sleep(0.05)
    assert toggle.value == "dark"


async def test_clicking_a_card_selects_the_workout(user: User, engine):
    await user.open("/workouts")
    user.find(marker="workout-vo2max-5x3").click()
    await user.should_see("Start", retries=20)  # back on the ride page
    assert engine.ride.next_workout and engine.ride.next_workout.name == "VO2max 5x3"


async def test_the_selected_workout_is_outlined(user: User, engine):
    from smart_trainer.core.library import builtin_workouts

    engine.ride.select(builtin_workouts()[0])
    await user.open("/workouts")
    [card] = user.find(marker="workout-sweet-spot-3x10").elements
    [other] = user.find(marker="workout-vo2max-5x3").elements
    assert "selected" in card.classes and "selected" not in other.classes


@pytest.fixture
async def planned_context(pages, tmp_path, settings):
    """App context with a connection that has two workouts planned."""
    from datetime import date, timedelta

    from smart_trainer.core.workout import Step, Workout
    from smart_trainer.sync.base import Capability, Connection, PlannedWorkout

    class Planner(Connection):
        id, name = "planner", "Planner"
        capabilities = frozenset({Capability.WORKOUTS})

        def is_configured(self) -> bool:
            return True

        async def test(self) -> str:
            return "me"

        async def list_workouts(self, oldest, newest, ftp, zones=None):
            def planned(day, name):
                workout = Workout(name, [Step(3900, 0.7)])
                return PlannedWorkout(name, day, name, workout, workout.duration_s)

            today = date.today()
            return [planned(today + timedelta(days=1), "Later"), planned(today, "Now")]

    engine = Engine.from_settings(
        settings, sessions=tmp_path, connections=lambda: [Planner(settings)]
    )
    strava = StravaAuthorization(settings, 8080, open_url=lambda url: None)
    pages.register_pages(AppContext(engine=engine, settings=settings, strava=strava, fake=True))
    async with engine:
        yield engine


async def test_planned_workouts_come_first_with_their_day(user: User, planned_context):
    await user.open("/workouts")
    await user.should_see("1 h 05 min · Today", retries=20)
    await user.should_see("2 cycling workouts planned")
    [now] = user.find(marker="workout-now").elements
    [built_in] = user.find(marker="workout-sweet-spot-3x10").elements
    assert now.parent_slot and built_in.parent_slot
    planned_grid, built_in_grid = now.parent_slot.parent, built_in.parent_slot.parent
    titles = [
        el.text
        for el in planned_grid.descendants()
        if isinstance(el, ui.label) and "card-title" in el.classes
    ]
    assert titles == ["Now", "Later"]  # by day
    assert planned_grid.id < built_in_grid.id  # the planned grid comes first on the page


async def test_an_imported_selection_is_shown_on_its_own(user: User, engine):
    from smart_trainer.core.workout import Step, Workout

    engine.ride.select(Workout("From a file", [Step(600, 0.6)]))
    await user.open("/workouts")
    await user.should_see("Selected")
    [card] = user.find(marker="workout-from-a-file").elements
    assert "selected" in card.classes


async def test_a_built_in_selection_isnt_shown_twice(user: User, engine):
    from smart_trainer.core.library import builtin_workouts

    engine.ride.select(builtin_workouts()[1])  # a copy: the page builds its own list
    await user.open("/workouts")
    cards = user.find(marker="workout-vo2max-5x3").elements
    assert all("selected" in card.classes for card in cards)
    await user.should_not_see("Selected")


async def test_history_groups_rides_by_month(user: User, engine):
    from datetime import datetime

    from smart_trainer.core.recorder import Recorder
    from smart_trainer.core.state import Snapshot

    rides = [
        ("Old", datetime(2026, 11, 20, 18), "finished"),
        ("Crashed", datetime(2026, 12, 1, 18), "active"),
        ("New", datetime(2026, 12, 3, 18), "finished"),
    ]
    for name, when, status in rides:
        now = when.timestamp()
        rec = Recorder.create(engine.store.directory, name, 200, None, now=now)
        rec.record(Snapshot(power=200, cadence=90), 0, None, False, "erg", now=now)
        rec.set_status(status)
        rec.close()
    await user.open("/history")
    await user.should_see("Old", retries=20)
    months = sorted(user.find(kind=ui.label, marker="history-month").elements, key=lambda el: el.id)
    assert [label.text for label in months] == ["December 2026", "November 2026"]  # newest first
    assert len(user.find(marker="unfinished").elements) == 1  # the crashed ride only


async def test_device_cards_show_their_roles(user: User, engine):
    await user.open("/devices")
    await user.should_see("Fake Trainer", retries=20)
    roles = sorted(label.text for label in user.find(kind=ui.label, marker="role").elements)
    assert roles == ["Cadence", "Heart rate", "Power", "Speed", "Trainer"]


async def test_menu_links_have_icons_for_narrow_windows(user: User, engine):
    await user.open("/")
    for name in ("ride", "workouts", "devices", "history", "settings"):
        [link] = user.find(marker=f"nav-{name}").elements
        assert link.props["icon"]


@pytest.fixture
async def mini_workout(user: User, engine):
    """A workout in progress, seen in the mini overlay."""
    from smart_trainer.core.workout import Step, Workout

    engine.ride.start(Workout("Mini", [Step(600, 0.6)]))
    await user.open("/mini")
    await user.should_see(marker="mini-erg", retries=20)
    return engine


async def test_mini_erg_switch_turns_erg_off_and_shows_the_level(user: User, mini_workout):
    engine = mini_workout
    await user.should_not_see(marker="mini-level", retries=20)  # ERG: no level to shift
    user.find(marker="mini-erg").click()
    assert not engine.ride.erg_enabled
    await user.should_see("Level 15/38", retries=20)
    await user.should_see(marker="mini-step-bar")  # the interval bar stays next to the level
    engine.controller.shift(1)  # as a controller press does, outside the page
    await user.should_see("Level 16/38", retries=20)
    user.find(marker="mini-erg").click()
    assert engine.ride.erg_enabled
    await user.should_not_see(marker="mini-level", retries=20)


async def test_mini_erg_switch_follows_the_ride(user: User, mini_workout):
    mini_workout.ride.set_erg(False)  # e.g. from the ride page or another client
    await user.should_see("Level 15/38", retries=20)
    switch = user.find(kind=ui.switch, marker="mini-erg").elements.pop()
    assert switch.value is False


async def test_mini_shows_the_gear_in_a_free_ride(user: User, engine):
    engine.set_virtual_shifting(True)
    engine.controller.set_target(Mode.SLOPE, 2.0)
    await user.open("/mini")
    user.find(marker="mini-start").click()
    await user.should_see("Gear 8/15", retries=20)
    await user.should_not_see(marker="mini-erg")
    await user.should_not_see(marker="mini-step-bar")  # no interval to count down
