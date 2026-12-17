"""The ride in progress: lifecycle, pauses, workout progress, recording and chart history."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from smart_trainer.config import Settings
from smart_trainer.core.cadence import CadenceCheck
from smart_trainer.core.control import Mode, TrainerController
from smart_trainer.core.history import History, HistoryPoint
from smart_trainer.core.interval import IntervalAverage
from smart_trainer.core.recorder import Recorder, SessionInfo
from smart_trainer.core.sessions import SessionStore
from smart_trainer.core.state import Snapshot
from smart_trainer.core.workout import Step, Workout, WorkoutRunner

AUTO_PAUSE_CADENCE = 20
AUTO_PAUSE_POWER = 25
INTENSITY_RANGE = (0.5, 1.5)
CUE_LEAD_S = 5.0  # a step change is announced this many seconds before it happens
MAX_TICK_DT_S = 5.0  # a longer gap between ticks (stall, sleep, crash) counts as this much
FREE_RIDE_ERG_MIN_W = 50  # W, the lowest target when ERG is turned on in a free ride
FREE_RIDE_ERG_STEP_W = 5  # W, that target is rounded to this, the step of the ERG slider


class RideState(StrEnum):
    """Lifecycle state of a ride."""

    IDLE = "idle"
    RIDING = "riding"
    FINISHING = "finishing"


@dataclass(frozen=True)
class StepCue:
    """Announcement that the workout moves to the next step shortly.

    Attributes:
        seq (int): Increases with every cue of the ride, so a viewer can tell new
            cues from one it has already played.
        step_index (int): Index of the step that is ending.
        next_step (Step): The step that follows.
        in_s (float): Seconds left before the change when announced.
    """

    seq: int
    step_index: int
    next_step: Step
    in_s: float


def _no_blocker() -> str | None:
    """Default ride blocker: nothing prevents a ride from starting.

    Returns:
        str | None: Always ``None``.
    """
    return None


@dataclass(eq=False)
class Ride:
    """The current ride (free ride or workout) from start to finish.

    Built idle; :meth:`start` or :meth:`resume` begins a ride.

    Attributes:
        settings (Settings): User settings; FTP is read when a ride starts.
        controller (TrainerController): Trainer control, switched ERG/resistance.
        store (SessionStore): Creates and finalizes session files.
        messages (deque[str]): User-facing status messages.
        tick_s (float): Seconds per :meth:`tick`.
        blocker (Callable[[], str | None]): Returns why a ride can't start now
            (e.g. a calibration is running), or ``None``.
        state (RideState): Current ride state.
        runner (WorkoutRunner | None): Workout runner, if riding a workout.
        next_workout (Workout | None): Workout selected for the next ride (``None``: free
            ride); shared by every client and cleared when a ride finishes.
        recorder (Recorder | None): Session recorder while riding.
        manual_pause (bool): Whether the rider paused manually.
        auto_paused (bool): Whether the ride is auto-paused (not pedalling).
        erg_enabled (bool): Whether workout targets drive ERG mode.
        seconds (float): Recorded seconds, excluding pauses.
        history (History): Points for the live chart.
        cue (StepCue | None): The latest step change announcement, if any.
        steps_started (int): How many times the workout has moved to a new step during
            the ride (a skip too; not the first step at start or on resume), so a viewer
            can tell when the next one begins.
        cadence_check (CadenceCheck): Alert when the rider is off the step's cadence target.
        interval (IntervalAverage): Average power of the current workout interval.
    """

    settings: Settings = field(repr=False)
    controller: TrainerController = field(repr=False)
    store: SessionStore = field(repr=False)
    messages: deque[str] = field(repr=False)
    tick_s: float
    blocker: Callable[[], str | None] = field(default=_no_blocker, repr=False)
    state: RideState = field(default=RideState.IDLE, init=False)
    runner: WorkoutRunner | None = field(default=None, init=False)
    next_workout: Workout | None = field(default=None, init=False)
    recorder: Recorder | None = field(default=None, init=False)
    manual_pause: bool = field(default=False, init=False)
    auto_paused: bool = field(default=False, init=False)
    erg_enabled: bool = field(default=True, init=False)
    seconds: float = field(default=0.0, init=False)
    history: History = field(default_factory=History, init=False, repr=False)
    cue: StepCue | None = field(default=None, init=False)
    steps_started: int = field(default=0, init=False)
    cadence_check: CadenceCheck = field(default_factory=CadenceCheck, init=False, repr=False)
    interval: IntervalAverage = field(default=IntervalAverage(), init=False, repr=False)
    _cued_step: int | None = field(default=None, init=False, repr=False)
    _last_step: int | None = field(default=None, init=False, repr=False)
    _completed_announced: bool = field(default=False, init=False, repr=False)
    _last_snapshot: Snapshot = field(default_factory=Snapshot, init=False, repr=False)

    @property
    def active(self) -> bool:
        """Whether a ride is in progress (riding or finishing).

        Returns:
            bool: ``True`` unless idle.
        """
        return self.state != RideState.IDLE

    # ---------------------------------------------------------------- lifecycle
    def select(self, workout: Workout | None) -> None:
        """Choose the workout for the next ride; a ride in progress is not affected.

        Args:
            workout (Workout | None): The workout, or ``None`` for a free ride.
        """
        self.next_workout = workout

    def start(self, workout: Workout | None) -> None:
        """Start recording a new ride.

        Args:
            workout (Workout | None): Workout to ride, or ``None`` for a free ride.

        Raises:
            RuntimeError: If a ride can't start now (e.g. a calibration is running).
        """
        self._check_can_start()
        name = workout.name if workout else f"Free ride {datetime.now():%d %b}"
        ftp = self.settings.ftp  # read once: the recorder and the runner must agree
        self.recorder = self.store.create(name, workout, ftp)
        self.runner = WorkoutRunner(workout, ftp) if workout and workout.steps else None
        self.seconds = 0.0
        self.history.restart()
        self.interval = IntervalAverage()
        self._begin("Ride started")

    def resume(self, info: SessionInfo) -> None:
        """Continue a crashed session: same file, workout resumes at the saved elapsed time.

        Args:
            info (SessionInfo): The unfinished session to resume.

        Raises:
            RuntimeError: If a ride can't start now (e.g. a calibration is running).
        """
        self._check_can_start()
        self.recorder = self.store.open(info)
        self.runner = (
            WorkoutRunner(info.workout, info.ftp, info.elapsed_s)
            if info.workout and info.workout.steps
            else None
        )
        self._restore(self.recorder)
        self._begin("Session resumed")

    def _restore(self, recorder: Recorder) -> None:
        """Rebuild the active time, the chart and the interval average from a recording.

        Args:
            recorder (Recorder): The recording of the resumed session.
        """
        self.history.restart()
        self.interval = IntervalAverage()
        active, prev_t = 0.0, None
        for row in recorder.samples():
            gap = self.tick_s if prev_t is None else row["t"] - prev_t
            dt = min(max(gap, 0.0), MAX_TICK_DT_S)  # as the live ticks; crash gaps don't count
            if not row["paused"]:
                active += dt
            prev_t = row["t"]
            step = self.runner.interval_at(row["elapsed"] or 0.0) if self.runner else None
            self.interval = self.interval.update(
                step, row["power"], row["target"], bool(row["paused"]), dt
            )
            self.history.add(
                HistoryPoint(
                    row["elapsed"] or 0.0, row["power"], row["hr"], row["cadence"], row["target"]
                )
            )
        self.seconds = active

    def _check_can_start(self) -> None:
        """Refuse to start when the blocker gives a reason.

        Raises:
            RuntimeError: With the blocker's reason.
        """
        if reason := self.blocker():
            raise RuntimeError(reason)

    def _begin(self, message: str) -> None:
        """Enter the riding state.

        Args:
            message (str): Status message to post.
        """
        self.state = RideState.RIDING
        self.manual_pause = False
        self.erg_enabled = True  # the switch is only shown in a workout: don't inherit an "off"
        self._last_snapshot = Snapshot()
        self._completed_announced = False
        self._cued_step = None
        self.cadence_check.reset()
        self._last_step = self.runner.step_index() if self.runner else None
        if self.runner is None:
            self.controller.set_mode(Mode.RESISTANCE)
        self.messages.append(message)

    async def finish(self, upload: bool | None = None) -> Path | None:
        """Stop recording, export FIT, and optionally upload.

        Args:
            upload (bool | None): Whether to upload; defaults to the
                ``auto_upload`` setting.

        Returns:
            Path | None: The FIT file path, or ``None`` if nothing was recorded.
        """
        self.next_workout = None  # the selection was for this ride
        if not self.recorder:
            return None
        self.state = RideState.FINISHING
        rec = self.recorder
        try:
            return await self.store.finalize(rec, upload)
        finally:  # even if finalizing fails, don't leave the ride stuck in FINISHING
            rec.close()
            self.recorder, self.runner = None, None
            self.interval = IntervalAverage()
            self.manual_pause = False
            self.state = RideState.IDLE
            self.controller.set_mode(Mode.RESISTANCE)

    def close(self) -> None:
        """Close the recorder without finishing: the session stays recoverable."""
        if self.recorder:
            self.recorder.close()

    def recoverable_sessions(self) -> list[SessionInfo]:
        """List crashed sessions, excluding the one currently recording.

        Returns:
            list[SessionInfo]: Sessions still marked ``active``.
        """
        return self.store.unfinished(exclude=self.recorder.path if self.recorder else None)

    # --------------------------------------------------------------------- tick
    def tick(self, snap: Snapshot, now_wall: float, dt: float | None = None) -> None:
        """Advance the ride by one tick: pauses, workout, control mode, recording, chart.

        Does nothing unless riding.

        Args:
            snap (Snapshot): Latest effective metrics.
            now_wall (float): Current unix time.
            dt (float | None): Seconds since the previous tick; defaults to ``tick_s``.
        """
        if self.state != RideState.RIDING:
            return
        self._last_snapshot = snap
        dt = self.tick_s if dt is None else dt
        pedaling = (snap.cadence or 0) >= AUTO_PAUSE_CADENCE or (
            snap.power or 0
        ) >= AUTO_PAUSE_POWER
        self.auto_paused = not pedaling
        paused = self.manual_pause or self.auto_paused
        target = self._advance_workout(paused, dt)
        step = self.runner.step_index() if self.runner else None
        self.cadence_check.update(self.cadence_target, snap.cadence, step, paused, dt)
        interval = self.runner.interval_at(self.runner.elapsed) if self.runner else None
        self.interval = self.interval.update(interval, snap.power_mean, target, paused, dt)
        self._update_control_mode(target)
        if not paused:
            self.seconds += dt
        if self.recorder:
            self.recorder.record(
                snap,
                self.runner.elapsed if self.runner else self.seconds,
                target,
                paused,
                self.controller.mode.value,
                now_wall,
            )
        elapsed = self.runner.elapsed if self.runner else self.seconds
        self.history.add(HistoryPoint(elapsed, snap.power_mean, snap.hr, snap.cadence, target))

    def _advance_workout(self, paused: bool, dt: float) -> float | None:
        """Advance the workout; each new step starts a lap and counts in :attr:`steps_started`.

        Args:
            paused (bool): Whether the ride is paused (the workout clock stops).
            dt (float): Seconds to advance the workout by.

        Returns:
            float | None: The current target in watts, or ``None``.
        """
        if self.runner is None:
            return None
        self.runner.paused = paused
        self.runner.advance(dt)
        target = self.runner.target_w()
        idx = self.runner.step_index()
        if self._last_step is not None and idx != self._last_step:
            self.steps_started += 1
            if self.recorder:
                self.recorder.new_lap()
        self._last_step = idx
        self._announce_step_change(paused)
        if self.runner.finished and target is None and not self._completed_announced:
            self._completed_announced = True
            self.messages.append("Workout complete! Keep riding or press Finish.")
        return target

    def _announce_step_change(self, paused: bool) -> None:
        """Raise a :class:`StepCue` once per step, ``CUE_LEAD_S`` before the next one.

        Args:
            paused (bool): Whether the ride is paused (nothing is announced then).
        """
        runner = self.runner
        if runner is None or paused or runner.finished:
            return
        index, _, _, left = runner.current()
        nxt = runner.next_step()
        if nxt is None or left > CUE_LEAD_S or self._cued_step == index:
            return
        self._cued_step = index
        seq = self.cue.seq + 1 if self.cue else 1
        self.cue = StepCue(seq, index, nxt, left)

    @property
    def cadence_target(self) -> int | None:
        """Cadence target of the current workout step.

        Returns:
            int | None: Target in rpm, or ``None`` without a workout, once it's
            finished, or when the step has no cadence target.
        """
        runner = self.runner
        if runner is None or runner.finished or not runner.workout.steps:
            return None
        return runner.current()[1].cadence

    @property
    def cadence_alert(self) -> Literal["low", "high"] | None:
        """Cadence alert of the current step.

        Returns:
            str | None: ``"low"`` or ``"high"`` while the rider has been off the step's
            cadence target for a while, ``None`` otherwise.
        """
        return self.cadence_check.alert

    def _update_control_mode(self, target: float | None) -> None:
        """Switch between ERG and resistance mode according to the workout target.

        Args:
            target (float | None): Current workout target in watts, if any.
        """
        if self.runner is None:
            return
        if target is not None and self.erg_enabled:
            self.controller.set_target(Mode.ERG, target)
        elif self.controller.mode == Mode.ERG:
            self.controller.set_mode(Mode.RESISTANCE)

    # ----------------------------------------------------------------- controls
    def current_target(self) -> float | None:
        """Current workout target power.

        Returns:
            float | None: Target in watts, or ``None`` if no workout target.
        """
        return self.runner.target_w() if self.runner else None

    def toggle_pause(self) -> None:
        """Toggle the manual pause; does nothing when not riding."""
        if self.state != RideState.RIDING:
            return
        self.manual_pause = not self.manual_pause

    def skip_step(self) -> None:
        """Skip to the next workout step."""
        if self.runner:
            self.runner.skip()

    def lap(self) -> None:
        """Start a new lap in the recording."""
        if self.recorder:
            self.recorder.new_lap()

    def change_intensity(self, delta: float) -> None:
        """Adjust the workout intensity multiplier (clamped to 0.5-1.5).

        Args:
            delta (float): Amount to add to the intensity (e.g. ``0.05``).
        """
        if self.runner:
            lo, hi = INTENSITY_RANGE
            self.runner.intensity = max(lo, min(hi, round(self.runner.intensity + delta, 2)))

    def set_erg(self, enabled: bool) -> None:
        """Enable or disable ERG mode for workout targets.

        Disabling it returns to the mode used before ERG (resistance or slope).

        Args:
            enabled (bool): Whether workout targets should drive ERG mode.
        """
        self.erg_enabled = enabled
        if not enabled:
            self.controller.leave_erg()
        elif (target := self.current_target()) is not None:
            self.controller.set_target(Mode.ERG, target)

    def toggle_erg(self) -> None:
        """Toggle ERG mode on or off; does nothing when not riding.

        In a workout it switches the workout's ERG. In a free ride it holds the power the
        rider is at: the last ERG target may come from a much harder workout.
        """
        if self.state != RideState.RIDING:
            return
        if self.runner is not None:
            self.set_erg(not self.erg_enabled)
        elif self.controller.mode == Mode.ERG:
            self.controller.leave_erg()
        else:
            self.controller.set_target(Mode.ERG, self._current_power_target())

    def _current_power_target(self) -> float:
        """The rider's average power as an ERG target.

        Returns:
            float: Watts, rounded to :data:`FREE_RIDE_ERG_STEP_W` and at least
            :data:`FREE_RIDE_ERG_MIN_W` (also without a power reading).
        """
        power = self._last_snapshot.power_avg or 0
        rounded = round(power / FREE_RIDE_ERG_STEP_W) * FREE_RIDE_ERG_STEP_W
        return max(FREE_RIDE_ERG_MIN_W, rounded)
