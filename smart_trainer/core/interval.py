"""Average power of the current workout interval, compared with its target."""

from __future__ import annotations

from dataclasses import dataclass, field

# The difference from the target isn't judged before this many seconds of the interval:
# power is still moving from the previous target to this one.
INTERVAL_SETTLE_S = 10.0


@dataclass
class IntervalAverage:
    """Time-weighted average power and target of the interval being ridden.

    The power is compared with the average target over the same seconds, not with the
    current target, so ramps and intensity changes are judged fairly.
    """

    _step: int | None = field(default=None, repr=False)
    _seconds: float = field(default=0.0, repr=False)
    _work_j: float = field(default=0.0, repr=False)
    _target_j: float | None = field(default=0.0, repr=False)  # None: no target to compare with

    def reset(self) -> None:
        """Forget the interval."""
        self._step = None
        self._seconds = self._work_j = self._target_j = 0.0

    def update(
        self, step: int | None, power: float | None, target: float | None, paused: bool, dt: float
    ) -> None:
        """Add one tick; a new step starts a new average.

        Args:
            step (int | None): Index of the current step, ``None`` outside an interval.
            power (float | None): Mean power of the tick in watts; unknown power isn't counted.
            target (float | None): Target power in watts, ``None`` without a target.
            paused (bool): Whether the ride is paused (the tick isn't counted).
            dt (float): Seconds since the previous tick.
        """
        if step != self._step:
            self.reset()
            self._step = step
        if step is None or paused or power is None:
            return
        self._seconds += dt
        self._work_j += power * dt
        if target is None or self._target_j is None:
            self._target_j = None
        else:
            self._target_j += target * dt

    @property
    def power(self) -> float | None:
        """Average power of the interval so far.

        Returns:
            float | None: Watts, or ``None`` when nothing was counted yet.
        """
        return self._work_j / self._seconds if self._seconds else None

    @property
    def deviation(self) -> float | None:
        """How far the average power is from the average target.

        Returns:
            float | None: Fraction of the target (``-0.03``: 3 % below), or ``None``
            without a target or before ``INTERVAL_SETTLE_S``.
        """
        if not self._target_j or self._seconds < INTERVAL_SETTLE_S:
            return None
        return self._work_j / self._target_j - 1
