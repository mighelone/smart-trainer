"""Workout profile chart and the live power / heart-rate chart."""

from __future__ import annotations

import json

from nicegui import ui

from smart_trainer.config import DEFAULT_POWER_ZONES
from smart_trainer.core.history import History, HistoryPoint
from smart_trainer.core.workout import Step, Workout, WorkoutRunner
from smart_trainer.ui.widgets.tiles import ZONE_COLORS, zone_index

MUTED = "#8c877d"  # axis labels and text: a grey that reads on light and dark pages
GRID = "rgba(128, 122, 112, 0.14)"  # grid lines, faint on both
AXIS = "rgba(128, 122, 112, 0.3)"  # axis lines
AXIS_LABEL = {"color": MUTED, "fontSize": 11}
FREE_RIDE_COLOR = "rgba(128, 122, 112, 0.35)"  # a step without a target: no zone
# The power line contrasts with the page: dark on light pages, light on dark ones. The chart is
# a canvas that CSS can't reach, so the browser picks the colour when it draws (see _APPEND_JS).
POWER_COLOR_JS = "document.body.classList.contains('body--dark') ? '#f3efe7' : '#1c1a17'"


def workout_chart(
    workout: Workout | None,
    ftp: int,
    zones: list[int] | None = None,
    height: str = "h-64",
    live: bool = True,
):
    """Create an ECharts chart of the workout target, optionally with live series.

    The target is filled with the colour of its power zone.

    Args:
        workout (Workout | None): Workout whose target profile is drawn.
        ftp (int): Rider's FTP in watts, used to convert targets to watts.
        zones (list[int] | None): Power zone upper bounds as % of FTP; ``None`` uses the
            default zones.
        height (str): Tailwind height class for the chart.
        live (bool): Include the live power and heart-rate series.

    Returns:
        ui.echart: The chart element.
    """
    series = _series(workout, ftp)
    opts = {
        "animation": False,
        "backgroundColor": "transparent",
        "textStyle": {"color": MUTED},
        "grid": {"left": 42, "right": 42, "top": 22, "bottom": 24},
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": "#2e2b27",  # dark on both pages, like a macOS tooltip
            "borderColor": "rgba(255,255,255,0.08)",
            "textStyle": {"color": "#f3efe7"},
        },
        "xAxis": _time_axis(workout.duration_s if workout else 600),
        "yAxis": _value_axes(),
        "series": series if live else series[:1],
    }
    if workout and workout.steps:
        opts["visualMap"] = _zone_colors(workout, ftp, zones or list(DEFAULT_POWER_ZONES))
    if not live:
        _make_compact(opts)
    return ui.echart(opts).classes(f"w-full {height}")


def _series(workout: Workout | None, ftp: int) -> list[dict]:
    """Chart series: the workout target (filled), then live power and heart rate (empty).

    Args:
        workout (Workout | None): Workout whose target profile fills the first series.
        ftp (int): Rider's FTP in watts.

    Returns:
        list[dict]: The ECharts series.
    """
    # No colour of its own: the visual map colours it by zone
    target = {
        "type": "line",
        "name": "Target",
        "data": [],
        "showSymbol": False,
        "z": 1,
        "lineStyle": {"width": 1, "opacity": 0.9},
        "areaStyle": {"opacity": 0.8},
    }
    if workout:
        target["data"] = [[t, round(w)] for t, w in WorkoutRunner(workout, ftp).profile()]
    # lttb: drawn downsampled in the browser, keeping the peaks
    power = _line("Power", "", 1.5, sampling="lttb", z=3)
    power["lineStyle"] = {"width": 1.5, ":color": POWER_COLOR_JS}
    hr = _line("HR", "#f43f5e", 1.5, yAxisIndex=1, sampling="lttb", z=2)
    return [target, power, hr]


def _zone_colors(workout: Workout, ftp: int, zones: list[int]) -> dict:
    """An ECharts visual map that colours the target series by zone along the time axis.

    Args:
        workout (Workout): The workout drawn.
        ftp (int): Rider's FTP in watts.
        zones (list[int]): Power zone upper bounds as % of FTP.

    Returns:
        dict: The visual map: one piece per stretch of time with one colour.
    """
    pieces = []
    for start, step in zip(workout.step_starts(), workout.steps, strict=True):
        for begin, end, color in zone_stretches(step, start, ftp, zones):
            pieces.append({"gte": begin, "lt": end, "color": color})
    return {
        "type": "piecewise",
        "show": False,
        "dimension": 0,  # time: each stretch of the workout gets its own colour
        "seriesIndex": 0,
        "pieces": pieces,
        "outOfRange": {"color": FREE_RIDE_COLOR},
    }


def zone_stretches(
    step: Step, start: float, ftp: int, zones: list[int]
) -> list[tuple[float, float, str]]:
    """Split a step into stretches of one zone colour.

    A steady step is one stretch. A ramp is cut where its target crosses a zone limit.

    Args:
        step (Step): The step.
        start (float): When the step starts, in seconds from the workout start.
        ftp (int): Rider's FTP in watts.
        zones (list[int]): Power zone upper bounds as % of FTP.

    Returns:
        list[tuple[float, float, str]]: ``(begin, end, colour)`` in seconds, in order.
    """
    end = start + step.duration_s
    first, last = step.target_w(0, ftp), step.target_w(1, ftp)
    if first is None or last is None or ftp <= 0:
        return [(start, end, FREE_RIDE_COLOR)]
    cuts = [start, end]
    if first != last:
        for bound in zones:
            watts = bound * ftp / 100
            if min(first, last) < watts < max(first, last):
                cuts.append(start + (watts - first) / (last - first) * step.duration_s)
    cuts.sort()
    stretches = []
    for begin, finish in zip(cuts, cuts[1:], strict=False):
        middle = first + (last - first) * ((begin + finish) / 2 - start) / step.duration_s
        color = ZONE_COLORS[min(zone_index(middle / ftp * 100, zones), len(ZONE_COLORS) - 1)]
        stretches.append((begin, finish, color))
    return stretches


def _line(name: str, color: str, width: float, **extra: object) -> dict:
    """An empty line series without point symbols.

    Args:
        name (str): Series name (legend and tooltip).
        color (str): Line colour.
        width (float): Line width in pixels.
        **extra (object): More ECharts series options.

    Returns:
        dict: The ECharts series.
    """
    return {
        "type": "line",
        "name": name,
        "data": [],
        "showSymbol": False,
        "lineStyle": {"width": width, "color": color},
        **extra,
    }


def _time_axis(total_s: int) -> dict:
    """X axis: elapsed time, labelled in minutes.

    Args:
        total_s (int): Axis length in seconds.

    Returns:
        dict: The ECharts axis.
    """
    return {
        "type": "value",
        "min": 0,
        "max": total_s,
        "axisLabel": {**AXIS_LABEL, ":formatter": 'v => Math.floor(v / 60) + "\'"'},
        "axisLine": {"lineStyle": {"color": AXIS}},
        "axisTick": {"show": False},
        "splitLine": {"show": False},
    }


def _value_axes() -> list[dict]:
    """Y axes: power in watts (left) and heart rate in bpm (right).

    Returns:
        list[dict]: The ECharts axes.
    """
    return [
        {
            "type": "value",
            "name": "W",
            "min": 0,
            "nameTextStyle": AXIS_LABEL,
            "axisLabel": AXIS_LABEL,
            "splitLine": {"lineStyle": {"color": GRID}},
        },
        {
            "type": "value",
            "name": "bpm",
            "min": 60,
            "max": 200,
            "nameTextStyle": AXIS_LABEL,
            "axisLabel": AXIS_LABEL,
            "splitLine": {"show": False},
        },
    ]


def _make_compact(opts: dict) -> None:
    """Turn the options into a card preview: the shape alone, no axes, labels or tooltip.

    Args:
        opts (dict): Chart options, changed in place.
    """
    opts["yAxis"] = opts["yAxis"][:1]
    opts["yAxis"][0].update(show=False)
    opts["xAxis"].update(show=False)
    opts["grid"] = {"left": 0, "right": 0, "top": 2, "bottom": 0}
    opts["tooltip"] = {"show": False}


FREE_RIDE_WINDOW_S = 1200  # a free ride shows the last 20 minutes
FREE_RIDE_MIN_AXIS_S = 600

# Appends the new points to the chart's own copy of its options (so a later redraw from
# them is complete), trims them like the ride history, and redraws only the live series.
_APPEND_JS = """
(() => {
  const el = getElement(%(id)d);
  if (!el || !el.options) return;
  const d = %(data)s;
  const series = el.options.series;
  for (const [i, pts] of [[1, d.power], [2, d.hr]]) {
    const data = series[i].data;
    data.push(...pts);
    if (data.length > d.max) data.splice(0, data.length - d.max);
  }
  if (d.axis) Object.assign(el.options.xAxis, d.axis);
  if (!el.chart) return;  // not drawn yet: it will draw from el.options when mounted
  // the page may have switched between light and dark since the last points
  series[1].lineStyle = {...series[1].lineStyle, color: %(power_color)s};
  el.chart.setOption({
    series: [{}, {data: series[1].data, lineStyle: series[1].lineStyle}, {data: series[2].data}],
    ...(d.axis ? {xAxis: d.axis} : {}),
  });
})()
"""


def _power_hr(points: list[HistoryPoint]) -> tuple[list[list[float]], list[list[float]]]:
    """Split history points into the power and heart-rate series.

    Args:
        points (list[HistoryPoint]): Points, oldest first.

    Returns:
        tuple[list[list[float]], list[list[float]]]: ``[x, watts]`` and ``[x, bpm]`` pairs,
        leaving out missing values.
    """
    power: list[list[float]] = [[round(p.elapsed), p.power] for p in points if p.power is not None]
    hr: list[list[float]] = [[round(p.elapsed), p.hr] for p in points if p.hr]
    return power, hr


class LiveChart:
    """Keeps the live power and heart-rate series of a workout chart in sync with a history.

    The full history is sent once (when the chart is created or the history restarts);
    after that each :meth:`sync` sends only the new points, so the traffic per refresh
    doesn't grow with the length of the ride.

    Attributes:
        chart (ui.echart): A chart made by :func:`workout_chart` with ``live=True``.
        history (History): The ride history drawn.
        free_ride (bool): Whether the chart follows a free ride (sliding time window).
    """

    def __init__(self, chart: ui.echart, history: History, free_ride: bool) -> None:
        """Wrap a chart.

        Args:
            chart (ui.echart): The chart to keep in sync.
            history (History): The ride history to draw.
            free_ride (bool): Whether the chart follows a free ride.
        """
        self.chart = chart
        self.history = history
        self.free_ride = free_ride
        self._gen: int | None = None
        self._seen = 0

    def sync(self) -> None:
        """Bring the chart up to date with the history."""
        history = self.history
        new = None if self._gen is None else history.since(self._gen, self._seen)
        self._gen, self._seen = history.gen, history.total
        if new is None:
            self._redraw(list(history))
        elif new:
            self._append(new)

    def _axis(self, last: HistoryPoint | None) -> dict | None:
        """The x-axis range of a free ride: the last ``FREE_RIDE_WINDOW_S`` seconds.

        Args:
            last (HistoryPoint | None): The latest point.

        Returns:
            dict | None: ``{"min", "max"}``, or ``None`` when following a workout.
        """
        if not self.free_ride:
            return None
        end = max(FREE_RIDE_MIN_AXIS_S, last.elapsed if last else 0)
        return {"min": max(0, end - FREE_RIDE_WINDOW_S), "max": end}

    def _redraw(self, points: list[HistoryPoint]) -> None:
        """Send the whole history.

        Args:
            points (list[HistoryPoint]): Every point to draw, oldest first.
        """
        opts = self.chart.options
        opts["series"][1]["data"], opts["series"][2]["data"] = _power_hr(points)
        if axis := self._axis(points[-1] if points else None):
            opts["xAxis"].update(axis)
            opts["series"][0]["data"] = []
        self.chart.update()

    def _append(self, points: list[HistoryPoint]) -> None:
        """Send only the new points (the server keeps its copy of the options in step).

        Args:
            points (list[HistoryPoint]): The new points, oldest first.
        """
        power, hr = _power_hr(points)
        opts = self.chart.options
        axis = self._axis(points[-1])
        # The options are observed: without suspending, every change below would send
        # the whole chart to the browser again, which is what this method avoids.
        with self.chart.props.suspend_updates():
            for series, pts in ((1, power), (2, hr)):
                data = opts["series"][series]["data"]
                data += pts
                del data[: max(0, len(data) - self.history.maxlen)]
            if axis:
                opts["xAxis"].update(axis)
        payload = {"power": power, "hr": hr, "max": self.history.maxlen, "axis": axis}
        self.chart.client.run_javascript(
            _APPEND_JS
            % {"id": self.chart.id, "data": json.dumps(payload), "power_color": POWER_COLOR_JS}
        )
