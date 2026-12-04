"""Workouts page: planned workouts from the connections, built-ins and .zwo import."""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta

from nicegui import ui

from smart_trainer.config import Settings
from smart_trainer.core.library import builtin_workouts
from smart_trainer.core.ride import Ride
from smart_trainer.core.workout import Workout, parse_zwo
from smart_trainer.sync.base import Capability
from smart_trainer.sync.service import SyncService
from smart_trainer.ui.widgets.charts import workout_chart
from smart_trainer.ui.widgets.text import fmt_duration

log = logging.getLogger(__name__)


class WorkoutsPage:
    """Workouts page widgets: planned workouts, built-ins and .zwo import.

    Attributes:
        ride (Ride): The ride (the workout is selected for it).
        sync (SyncService): Connections that provide planned workouts.
        settings (Settings): User settings (FTP and zones for the workout targets).
    """

    def __init__(self, ride: Ride, sync: SyncService, settings: Settings) -> None:
        """Build the page and schedule loading the planned workouts.

        Args:
            ride (Ride): The ride.
            sync (SyncService): Connections that provide planned workouts.
            settings (Settings): User settings.
        """
        self.ride = ride
        self.sync = sync
        self.settings = settings
        builtins = builtin_workouts()
        with ui.column().classes("page"):
            self._build_selected(builtins)
            self._build_toolbar()
            self.status = ui.label("").classes("hint")
            self.listing = ui.element("div").classes("workout-grid")
            with ui.row().classes("items-baseline gap-2 mt-4"):
                ui.label("Built-in").classes("section-title")
                ui.label(str(len(builtins))).classes("section-count")
            with ui.element("div").classes("workout-grid"):
                for wo in builtins:
                    self.workout_card(wo, wo.description)
        ui.timer(0.1, self.load, once=True)

    def _build_selected(self, builtins: list[Workout]) -> None:
        """Show the selected workout on its own when no list below has it (e.g. a .zwo).

        Args:
            builtins (list[Workout]): The built-in workouts shown below.
        """
        selected = self.ride.next_workout
        with ui.column().classes("w-full gap-2") as self.selected_box:
            ui.label("Selected").classes("section-title")
            with ui.element("div").classes("workout-grid"):
                if selected is not None:
                    self.workout_card(selected, selected.description)
        self.selected_box.set_visibility(selected is not None and selected not in builtins)

    def _build_toolbar(self) -> None:
        """Build the title row with the refresh, free ride and import buttons."""
        with ui.row().classes("items-center gap-2 w-full"):
            sources = self.sync.with_capability(Capability.WORKOUTS)
            ui.label(
                "Planned on " + " & ".join(c.name for c in sources) if sources else "Planned"
            ).classes("section-title")
            self.planned_count = ui.label("").classes("section-count self-baseline")
            ui.space()
            ui.button("Refresh", icon="refresh", on_click=self.load).props("color=secondary")
            ui.button("Free ride", icon="all_inclusive", on_click=lambda: self.choose(None)).props(
                "color=primary"
            )
            uploader = (
                ui.upload(auto_upload=True, on_upload=self.import_zwo)
                .props("accept=.zwo")
                .classes("hidden")
            )
            ui.button(
                "Import .zwo", icon="upload_file", on_click=lambda: uploader.run_method("pickFiles")
            ).props("color=secondary")

    def workout_card(self, wo: Workout, subtitle: str) -> ui.card:
        """Render a workout card: its zone chart, name and one line; a click selects it.

        Args:
            wo (Workout): The workout to show.
            subtitle (str): Shown after the duration, e.g. the planned day. The duration
                comes first so a long subtitle never hides it.

        Returns:
            ui.card: The card.
        """
        # Equal, not the same object: the lists are rebuilt each time the page loads
        selected = wo == self.ride.next_workout
        card = (
            ui.card()
            .classes("workout-card gap-2" + (" selected" if selected else ""))
            .props("tabindex=0")  # reachable with the keyboard, chosen with Enter
            .mark(card_marker(wo))
        )
        with card:
            workout_chart(
                wo, self.settings.ftp, self.settings.power_zones, height="h-16", live=False
            )
            ui.label(wo.name).classes("card-title")
            ui.label(" · ".join(x for x in (fmt_duration(wo.duration_s), subtitle) if x)).classes(
                "card-sub"
            )
        card.on("click", lambda w=wo: self.choose(w))
        card.on("keydown.enter", lambda w=wo: self.choose(w))
        return card

    def choose(self, wo: Workout | None) -> None:
        """Select a workout for the next ride and go to the ride page.

        Args:
            wo (Workout | None): The workout, or ``None`` for a free ride.
        """
        self.ride.select(wo)
        ui.notify(f"Selected {wo.name}" if wo else "Free ride selected")
        ui.navigate.to("/")

    async def import_zwo(self, ev) -> None:
        """Parse an uploaded ``.zwo`` file and select it.

        Args:
            ev (UploadEventArguments): The upload event.
        """
        try:
            wo = parse_zwo(await ev.file.text())
        except Exception as exc:
            log.warning("invalid .zwo file %s: %s", ev.file.name, exc)
            ui.notify(f"Invalid .zwo file: {exc}", type="negative")
            return
        self.choose(wo)

    async def load(self) -> None:
        """Load planned workouts from the connected services into the listing."""
        self.listing.clear()
        self.planned_count.set_text("")
        sources = self.sync.connected(Capability.WORKOUTS)
        if not sources:
            names = " or ".join(c.name for c in self.sync.with_capability(Capability.WORKOUTS))
            self.status.set_text(
                f"Connect {names or 'a service'} in Settings to load planned workouts."
            )
            return
        self.status.set_text("Loading…")
        today = date.today()
        planned, errors = [], []
        for conn in sources:
            try:
                planned += await conn.list_workouts(
                    today - timedelta(days=2),
                    today + timedelta(days=7),
                    self.settings.ftp,
                    self.settings.power_zones,
                )
            except Exception as exc:
                log.warning("could not load workouts from %s: %s", conn.name, exc)
                errors.append(f"Could not load workouts from {conn.name}: {exc}")
        planned.sort(key=lambda planned_workout: planned_workout.day)
        text = (
            f"{len(planned)} cycling workouts planned"
            if planned
            else "No cycling workouts planned in the next 7 days."
        )
        self.status.set_text(" · ".join(errors) if errors and not planned else text)
        self.planned_count.set_text(str(len(planned)) if planned else "")
        if any(p.workout == self.ride.next_workout for p in planned):
            self.selected_box.set_visibility(False)  # outlined in the planned list instead
        with self.listing:
            for planned_workout in planned:
                label = (
                    "Today"
                    if planned_workout.day == date.today()
                    else planned_workout.day.strftime("%a %d %b")
                )
                self.workout_card(planned_workout.workout, label)


def card_marker(wo: Workout) -> str:
    """Test marker of a workout's card, from its name.

    Args:
        wo (Workout): The workout.

    Returns:
        str: E.g. ``"workout-sweet-spot-3x10"``.
    """
    return "workout-" + re.sub(r"[^a-z0-9]+", "-", wo.name.lower()).strip("-")
