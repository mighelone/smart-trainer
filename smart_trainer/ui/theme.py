"""Visual theme shared by all pages: light and dark palettes, fonts and component styles."""

from __future__ import annotations

from pathlib import Path

from nicegui import app, ui

from smart_trainer.config import Appearance

FONTS_DIR = Path(__file__).parent / "static" / "fonts"
FONTS_URL = "/fonts"
# ui.dark_mode value for each appearance: None follows the device (prefers-color-scheme).
DARK_MODE: dict[Appearance, bool | None] = {"system": None, "light": False, "dark": True}

# The colours of both modes are CSS variables: Quasar puts `body--light` or `body--dark` on the
# body, so one stylesheet serves both and switching mode needs no page reload. Quasar's own
# colours (`--q-primary`, ...) are set here too, which makes `color=primary` follow the mode;
# they are `!important` because NiceGUI's ui.colors also sets them, inline on the page.
CSS = """
@font-face {
  font-family: "Inter Variable"; font-style: normal; font-weight: 100 900; font-display: swap;
  src: url("/fonts/inter-latin-wght-normal.woff2") format("woff2");
}
@font-face {
  font-family: "Barlow Condensed"; font-style: normal; font-weight: 500; font-display: swap;
  src: url("/fonts/barlow-condensed-latin-500-normal.woff2") format("woff2");
}
@font-face {
  font-family: "Barlow Condensed"; font-style: normal; font-weight: 600; font-display: swap;
  src: url("/fonts/barlow-condensed-latin-600-normal.woff2") format("woff2");
}
@font-face {
  font-family: "Barlow Condensed"; font-style: normal; font-weight: 700; font-display: swap;
  src: url("/fonts/barlow-condensed-latin-700-normal.woff2") format("woff2");
}

:root, .body--light {
  --bg: #f6f3ec;
  --surface: #fbf9f4;
  --surface-2: #ece6da;
  --border: rgba(28, 26, 23, 0.08);
  --text: #1c1a17;
  --muted: #6b6860;
  --faint: #a29d92;
  --accent: #d9825f;
  --on-accent: #1c1a17;
  --q-primary: #d9825f !important;
  --q-secondary: #ece6da !important;
  --q-positive: #3f9b6e !important;
  --q-negative: #c8463e !important;
  --q-warning: #c98a1c !important;
}
.body--dark {
  --bg: #181715;
  --surface: #23211e;
  --surface-2: #2e2b27;
  --border: rgba(255, 255, 255, 0.06);
  --text: #f3efe7;
  --muted: #a39e94;
  --faint: #6f6a62;
  --accent: #e8875a;
  --on-accent: #1c1a17;
  --q-primary: #e8875a !important;
  --q-secondary: #2e2b27 !important;
  --q-positive: #4fb383 !important;
  --q-negative: #e0524a !important;
  --q-warning: #e3a33a !important;
  --q-dark: #23211e !important;
  --q-dark-page: #181715 !important;
}
:root {
  --radius: 16px;
  --font-body: "Inter Variable", Inter, -apple-system, "Segoe UI", Roboto, sans-serif;
  --font-display: "Barlow Condensed", "Arial Narrow", "Roboto Condensed", sans-serif;
}
body, .q-page, .nicegui-content {
  background: var(--bg) !important;
  color: var(--text);
  font-family: var(--font-body);
  -webkit-font-smoothing: antialiased;
}
.nicegui-content { padding: 0; }

/* ---------------------------------------------------------------- header */
.app-header {
  background: color-mix(in srgb, var(--bg) 85%, transparent) !important;
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
  box-shadow: none !important;
  color: var(--text) !important;
}
.brand-icon { color: var(--accent); }
.brand { font-family: var(--font-display); font-weight: 600; font-size: 1.5rem; }
.app-header .nav-btn { font-weight: 500; border-radius: 999px; color: var(--muted) !important; }
.app-header .nav-btn.active { background: var(--surface-2); color: var(--text) !important; }
.dev-chip {
  display: flex; align-items: center; gap: 6px;
  padding: 5px 11px; border-radius: 999px;
  background: var(--surface-2);
  font-size: 12px; color: var(--muted);
}
.dev-dot { width: 7px; height: 7px; border-radius: 50%; }

/* ---------------------------------------------------------------- layout */
.page { width: 100%; max-width: 1400px; margin: 0 auto; padding: 24px 28px 36px; gap: 18px; }
.page-narrow { max-width: 760px; }
/* The ride page fills the window and its chart takes the height left, so the page fits a
   short window without scrolling. Quasar gives .q-page the window height minus the header. */
.q-page:has(.ride-page) { display: flex; flex-direction: column; }
.q-page:has(.ride-page) > .nicegui-content { flex: 1 1 auto; }
.ride-page { flex: 1 1 auto; }
.ride-chart { flex: 1 1 0; min-height: 160px; }  /* px: below this the chart is unreadable */
.ride-chart .nicegui-echart { flex: 1 1 0; min-height: 0; height: auto; }
/* A short window (e.g. a laptop with the Dock shown) gets tighter spacing instead of a scroll */
@media (max-height: 900px) { .ride-page { padding-top: 16px; padding-bottom: 16px; gap: 12px; } }
.section-title {
  font-family: var(--font-display); font-size: 1.45rem; font-weight: 600;
  letter-spacing: 0; color: var(--text);
}
.hint { color: var(--muted); font-size: 0.875rem; }
.q-card {
  background: var(--surface) !important;
  color: var(--text);
  border: none;
  border-radius: var(--radius) !important;
  box-shadow: none !important;
}
.panel { padding: 18px 20px; }
.q-btn { border-radius: 999px; font-weight: 600; letter-spacing: 0; }
/* Quasar's `text-white` / `text-secondary` on a button are !important in an earlier CSS layer,
   which outranks ours: colour the button's content instead, which doesn't inherit then. */
.q-btn.bg-primary .q-btn__content { color: var(--on-accent); }
.q-btn.bg-secondary .q-btn__content, .q-btn.text-secondary .q-btn__content { color: var(--text); }
.q-btn-group, .q-btn-toggle { border-radius: 999px !important; box-shadow: none !important; }
.q-btn-toggle { background: var(--surface-2); padding: 3px; gap: 2px; }
.q-btn-toggle .q-btn { border-radius: 999px !important; }
.q-btn-toggle .q-btn:not(.bg-primary) { color: var(--muted) !important; }
.q-separator { background: var(--border) !important; }

/* --------------------------------------------------------- metric tiles */
.metric-grid {
  display: grid; width: 100%; gap: 12px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
@media (max-width: 860px) { .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
.metric {
  --tile-accent: var(--faint);
  position: relative; overflow: hidden;
  display: flex; flex-direction: column; justify-content: space-between;
  background: var(--surface);
  border-radius: var(--radius); padding: 14px 18px 12px;
}
.metric::before {
  content: ""; position: absolute; left: 0; top: 0; right: 0; height: 4px;
  background: var(--tile-accent); transition: background 0.3s;
}
.metric-head { display: flex; align-items: center; justify-content: space-between; height: 22px; }
.metric-label {
  display: flex; align-items: center; gap: 6px;
  font-size: 0.72rem; font-weight: 600; text-transform: uppercase;
  letter-spacing: 0.1em; color: var(--muted);
}
.metric-icon { font-size: 15px; color: var(--tile-accent); transition: color 0.3s; }
.metric-badge {
  font-size: 0.72rem; font-weight: 700; padding: 1px 8px; border-radius: 999px;
  background: var(--tile-accent); color: #1c1a17; font-variant-numeric: tabular-nums;
}
.metric-body { display: flex; align-items: baseline; gap: 6px; margin-top: 6px; }
.metric-value {
  font-family: var(--font-display); font-weight: 600; line-height: 1;
  font-variant-numeric: tabular-nums; color: var(--text); white-space: nowrap;
}
.metric-unit { font-size: 0.95rem; color: var(--muted); font-weight: 500; }
.metric-sub {
  min-height: 1.25rem; margin-top: 6px; font-size: 0.8rem; color: var(--muted);
  font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis;
}
.metric-note {
  margin-top: 6px; font-size: 1.15rem; font-weight: 600; white-space: nowrap;
  font-variant-numeric: tabular-nums; overflow: hidden; text-overflow: ellipsis;
}
/* values line up in a row even when one tile has a note: the spare room goes below them */
.metric-lg { min-height: 148px; justify-content: flex-start; }
.metric-lg .metric-sub { margin-top: auto; padding-top: 6px; }
.metric-lg .metric-value { font-size: clamp(3.6rem, 6.2vw, 5.6rem); }
.metric-md { min-height: 112px; }
.metric-md .metric-value { font-size: clamp(2.4rem, 3.8vw, 3.1rem); }
.metric-sm { padding: 8px 12px 6px; }
.metric-sm .metric-head { height: 18px; }
.metric-sm .metric-label { font-size: 0.62rem; letter-spacing: 0.08em; }
.metric-sm .metric-body { margin-top: 2px; }
.metric-sm .metric-value { font-size: 2.5rem; }
.metric-sm .metric-sub { min-height: 1rem; margin-top: 2px; font-size: 0.7rem; }
.metric-sm .metric-note { min-height: 1rem; margin-top: 2px; font-size: 0.75rem; }

/* ------------------------------------------------------------ mini overlay */
.mini-page { width: 100%; padding: 8px 10px; gap: 6px; }
.mini-grid { gap: 8px; grid-template-columns: repeat(5, minmax(0, 1fr)); }
.mini-step {
  font-size: 0.8rem; color: var(--muted); white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; max-width: 60%;
}
.mini-step.mini-warn { color: var(--q-warning); font-weight: 600; }
/* the interval bar keeps some room next to the level gauge; the step text gives way first */
.mini-step-bar { min-width: 120px; }
.mini-level-box { flex: 0 1 280px; }
.mini-level {
  font-size: 0.8rem; font-weight: 600; white-space: nowrap; font-variant-numeric: tabular-nums;
}
/* one segment per level: the dividers are a repeating gradient over the fill, in the page
   colour, so the gauge is built once and only the fill width and --segments change */
.level-gauge {
  --segments: 1;
  position: relative; height: 8px; border-radius: 999px; overflow: hidden;
  background: var(--surface-2);
}
.level-gauge::after {
  content: ""; position: absolute; inset: 0;
  background: repeating-linear-gradient(to right,
    transparent 0 calc(100% / var(--segments) - 2px),
    var(--bg) calc(100% / var(--segments) - 2px) calc(100% / var(--segments)));
}
.level-fill { height: 100%; background: var(--q-primary); transition: width 0.2s; }

/* -------------------------------------------------------------- ride page */
.status-bar {
  width: 100%; padding: 10px 16px; border-radius: 12px;
  background: color-mix(in srgb, var(--q-warning) 14%, transparent);
  color: var(--q-warning); font-weight: 600;
}
.step-title {
  font-family: var(--font-display); font-size: 1.6rem; font-weight: 600; line-height: 1.1;
}
.step-next { color: var(--muted); font-size: 0.9rem; }
.step-progress .q-linear-progress__track { opacity: 0.15; }
.level-value {
  font-family: var(--font-display); font-size: clamp(2.8rem, 4.6vw, 3.9rem); font-weight: 600;
  line-height: 1; font-variant-numeric: tabular-nums; min-width: 5ch; text-align: center;
}
.control-value {
  min-width: 3.5rem; text-align: center; font-variant-numeric: tabular-nums;
  font-weight: 600; font-size: 1.05rem;
}
.field-label { color: var(--muted); font-size: 0.85rem; font-weight: 500; }
/* ---------------------------------------------------------- workout cards */
.workout-grid {
  display: grid; width: 100%; gap: 12px;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
}
.workout-grid:empty { display: none; }
.q-card.workout-card {
  cursor: pointer; padding: 14px 16px 12px; min-width: 0;  /* lets long text end in "…" */
  transition: transform 0.15s, box-shadow 0.15s;
}
.q-card.workout-card:hover, .q-card.workout-card:focus-visible {
  transform: translateY(-2px); box-shadow: 0 8px 20px rgba(0, 0, 0, 0.14) !important;
  outline: none;
}
.q-card.workout-card.selected { box-shadow: inset 0 0 0 2px var(--accent) !important; }
.card-title {
  width: 100%; font-family: var(--font-display); font-weight: 600; font-size: 1.3rem;
  line-height: 1.15;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.card-sub {
  width: 100%; color: var(--muted); font-size: 0.85rem; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis;
}
.section-count { color: var(--muted); font-size: 0.95rem; font-variant-numeric: tabular-nums; }
/* ---------------------------------------------------------- narrow header */
/* Below 900 px the menu shows its icons alone (the name is in the tooltip), so the header
   keeps to one line on an iPad in portrait or a small window. */
.nav-link .q-icon { font-size: 1.15rem; }
@media (min-width: 901px) { .nav-link .q-icon { display: none; } }
@media (max-width: 900px) {
  /* Quasar's `.block` is display:block !important, so the label is squeezed to nothing */
  .nav-link .q-btn__content > .block { max-width: 0; overflow: hidden; }
  .nav-link .q-btn__content { flex-wrap: nowrap; }
  .nav-link .q-icon.on-left { margin-right: 0; }
  .brand-name { display: none; }
  .app-header { padding-left: 12px !important; padding-right: 12px !important; }
}

/* ------------------------------------------------------- pills and titles */
.pill {
  display: inline-block; padding: 1px 9px; border-radius: 999px;
  background: var(--surface-2); color: var(--muted);
  font-size: 0.75rem; font-weight: 600; line-height: 1.5;
}
.pill-warn {
  background: color-mix(in srgb, var(--q-warning) 18%, transparent); color: var(--q-warning);
}
.month-title {
  font-family: var(--font-display); font-weight: 600; font-size: 1.2rem; color: var(--muted);
  margin-top: 10px;
}
.dialog-title { font-family: var(--font-display); font-weight: 600; font-size: 1.6rem; }
.q-dialog .q-card { padding: 20px 22px; gap: 10px; }

/* ----------------------------------------------------------------- fields */
/* Filled fields with rounded corners, without the line under them until focused */
.q-field--filled .q-field__control {
  border-radius: 12px; background: var(--surface-2);
}
.q-field--filled .q-field__control:before { border: none; }
.q-field--filled .q-field__control:hover:before { background: transparent; }
.list-title { font-family: var(--font-display); font-weight: 600; font-size: 1.25rem; }
.list-sub { color: var(--muted); font-size: 0.85rem; }
"""


def serve_fonts() -> None:
    """Serve the bundled fonts, so the app looks the same offline."""
    app.add_static_files(FONTS_URL, FONTS_DIR)


def apply_theme(appearance: Appearance) -> ui.dark_mode:
    """Install the palette, fonts and global CSS on the current page.

    Args:
        appearance (Appearance): Light, dark, or ``"system"`` to follow the device.

    Returns:
        ui.dark_mode: The page's dark mode, to switch it without a reload.
    """
    # The shades that differ by mode are CSS variables (see CSS); these are the defaults
    # Quasar needs before the stylesheet applies.
    ui.colors(primary="#e8875a", secondary="#2e2b27", dark="#23211e", dark_page="#181715")
    ui.add_css(CSS)
    return ui.dark_mode(DARK_MODE[appearance])


# Component defaults: flat, modern buttons without all-caps labels; filled fields.
ui.button.default_props("unelevated no-caps")
ui.number.default_props("filled")
ui.input.default_props("filled")
ui.toggle.default_props("unelevated no-caps toggle-color=primary")
