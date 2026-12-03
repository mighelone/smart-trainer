"""Average power of the current workout interval, compared with its target."""

from __future__ import annotations

from dataclasses import dataclass

# The difference from the target isn't judged before this many seconds of the interval:
# power is still moving from the previous target to this one.
INTERVAL_SETTLE_S = 10.0


@dataclass(frozen=True, slots=True)
class IntervalAverage:
    """Time-weighted average power and target of the interval being ridden.

    The power is compared with the average target over the same seconds, not with the
    current target, so ramps and intensity changes are judged fairly.

    Attributes:
        step (int | None): Index of the workout step, ``None`` outside an interval.
        seconds (float): Seconds counted so far.
        work_j (float): Work done in the counted seconds, in joules.
        target_j (float | None): Work at the target over the same seconds, in joules;
            ``None`` without a target to compare with.
    """

    step: int | None = None
    seconds: float = 0.0
    work_j: float = 0.0
    target_j: float | None = 0.0

    def update(
        self, step: int | None, power: float | None, target: float | None, paused: bool, dt: float
    ) -> IntervalAverage:
        """The average after one more tick; a new step starts a new average.

        Args:
            step (int | None): Index of the current step, ``None`` outside an interval.
            power (float | None): Mean power of the tick in watts; unknown power isn't counted.
            target (float | None): Target power in watts, ``None`` without a target.
            paused (bool): Whether the ride is paused (the tick isn't counted).
            dt (float): Seconds since the previous tick.

        Returns:
            IntervalAverage: The new average; this one is unchanged.
        """
        last = self if step == self.step else IntervalAverage(step)
        if step is None or paused or power is None:
            return last
        target_j = None
        if target is not None and last.target_j is not None:
            target_j = last.target_j + target * dt
        return IntervalAverage(
            step=step,
            seconds=last.seconds + dt,
            work_j=last.work_j + power * dt,
            target_j=target_j,
        )

    @property
    def power(self) -> float | None:
        """Average power of the interval so far.

        Returns:
            float | None: Watts, or ``None`` when nothing was counted yet.
        """
        return self.work_j / self.seconds if self.seconds else None

    @property
    def deviation(self) -> float | None:
        """How far the average power is from the average target.

        Returns:
            float | None: Fraction of the target (``-0.03``: 3 % below), or ``None``
            without a target or before ``INTERVAL_SETTLE_S``.
        """
        if not self.target_j or self.seconds < INTERVAL_SETTLE_S:
            return None
        return self.work_j / self.target_j - 1
