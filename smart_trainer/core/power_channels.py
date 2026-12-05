"""Which power device a recorded ride used as main power, and which one is the second."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Protocol

# Sample columns with each device's own reading (see the recorder's samples table)
PEDAL_COLUMN = "pedal_power"
TRAINER_COLUMN = "trainer_power"


class Sample(Protocol):
    """A recorded sample read by column name: a ``sqlite3.Row``, or a dict in tests."""

    def __getitem__(self, column: str, /) -> Any:
        """Read one column.

        Args:
            column (str): Column name.

        Returns:
            Any: The value, ``None`` when the sample has none.
        """
        ...


@dataclass(frozen=True, slots=True)
class PowerChannels:
    """The two power devices of a ride: the main one and the second one.

    Attributes:
        main (str): Device whose power the ride used: ``"pedals"`` or ``"trainer"``.
        second (str): The other device.
        second_column (str): Sample column with the second device's readings.
    """

    main: str
    second: str
    second_column: str

    @property
    def description(self) -> str:
        """Line for the activity description saying which device is which.

        Returns:
            str: E.g. ``"Power: pedals · Power2: trainer"``.
        """
        return f"Power: {self.main} · Power2: {self.second}"


PEDALS_MAIN = PowerChannels("pedals", "trainer", TRAINER_COLUMN)
TRAINER_MAIN = PowerChannels("trainer", "pedals", PEDAL_COLUMN)


def power_channels(rows: Iterable[Sample]) -> PowerChannels | None:
    """Find the main power device of a ride from its samples.

    The recording keeps the power the ride used and each device's own reading, but not
    which device was used. Each second the used power is closest to the main device's
    reading, so the device that is closest in most seconds is the main one.

    Args:
        rows (Iterable[Sample]): Recorded samples with ``power``, ``pedal_power`` and
            ``trainer_power`` (watts or ``None``).

    Returns:
        PowerChannels | None: The two devices, or ``None`` when no second has a reading
        from both devices.
    """
    pedal_votes = trainer_votes = 0
    for row in rows:
        power, pedals, trainer = row["power"], row[PEDAL_COLUMN], row[TRAINER_COLUMN]
        if power is None or pedals is None or trainer is None:
            continue
        # A tie counts for the pedals: they are the default power source
        if abs(power - pedals) <= abs(power - trainer):
            pedal_votes += 1
        else:
            trainer_votes += 1
    if not pedal_votes and not trainer_votes:
        return None
    return PEDALS_MAIN if pedal_votes >= trainer_votes else TRAINER_MAIN
