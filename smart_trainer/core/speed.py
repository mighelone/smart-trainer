"""Virtual speed: how fast the rider would go on a real road with the same power.

The trainer's own speed is its flywheel's, so it depends on the gear more than on the effort.
Here the rider's power works against the forces of the road (SI units, grade as a fraction)::

    m·dv/dt = P/v − m·g·(crr·cos + sin) − 0.5·ρ·CdA·v²

with cos and sin of the road's angle. The mass makes the speed build up and die down gradually.

Left out: drivetrain losses, wind and braking.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from smart_trainer.ble.parsers.ftms import SIM_CRR
from smart_trainer.core.shifting import BIKE_KG, GRAVITY

AIR_DENSITY = 1.225  # kg/m³, at sea level and 15 °C
STEP_S = 0.1  # longest integration step, in s: the force changes fast at low speed
MIN_DRIVE_MPS = 1.0  # m/s; P/v is computed at least at this speed (it's infinite at 0)


@dataclass
class VirtualSpeed:
    """The speed on a virtual road, advanced by the rider's power.

    Attributes:
        rider_kg (Callable[[], float]): Returns the rider's weight in kg.
        cda_m2 (Callable[[], float]): Returns the rider's drag area CdA in m². Both are read
            on every update, so a change in the settings applies right away.
        speed_mps (float): Current speed in m/s.
    """

    rider_kg: Callable[[], float]
    cda_m2: Callable[[], float]
    speed_mps: float = field(default=0.0, init=False)

    @property
    def speed_kmh(self) -> float:
        """Current speed.

        Returns:
            float: Speed in km/h.
        """
        return self.speed_mps * 3.6

    def stop(self) -> None:
        """Come to a standstill."""
        self.speed_mps = 0.0

    def update(self, power_w: float | None, grade_pct: float, dt: float) -> float:
        """Advance the speed.

        From a standstill the rider has to pedal to get going, even downhill: a parked bike
        doesn't roll away.

        Args:
            power_w (float | None): Rider's power in watts; ``None`` (unknown) coasts.
            grade_pct (float): Grade of the road, in %.
            dt (float): Seconds since the previous update.

        Returns:
            float: The new speed in km/h.
        """
        power = max(power_w or 0.0, 0.0)
        if power == 0 and self.speed_mps == 0:
            return 0.0
        mass = self.rider_kg() + BIKE_KG
        angle = math.atan(grade_pct / 100)
        road = mass * GRAVITY * (SIM_CRR * math.cos(angle) + math.sin(angle))  # N
        drag = 0.5 * AIR_DENSITY * self.cda_m2()  # kg/m
        steps = math.ceil(dt / STEP_S)
        for _ in range(steps):
            drive = power / max(self.speed_mps, MIN_DRIVE_MPS)
            force = drive - road - drag * self.speed_mps**2
            self.speed_mps = max(0.0, self.speed_mps + force / mass * dt / steps)
        return self.speed_kmh
