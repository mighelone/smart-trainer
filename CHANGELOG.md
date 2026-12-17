# Changelog

All notable changes to Smart Trainer are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

**The package version comes from this file:** it is the first `## [X.Y.Z]` heading below
(`[Unreleased]` is skipped). On `develop` that heading is the next release: the first PR after a
release adds it and later PRs add their entries under it; merging `develop` into `main` releases
it. See [Releasing](README.md#releasing).

## [Unreleased]

## [0.10.1] - 2026-12-17

### Changed
- The command-line install now names the released branch:
  `uv tool install git+https://github.com/mighelone/smart-trainer@main`. If you installed it
  that way before, run that command again with `--force` so `uv tool upgrade` keeps following
  releases instead of the work in progress.

## [0.10.0] - 2026-12-17

### Added
- During a workout, a single beep marks the moment the next interval starts, after the two
  beeps 5 s before it. It follows the same **Settings → Ride** switch as the other cues.

### Fixed
- "Workout complete: keep riding or press Finish" now shows in the ride status (ride screen and
  mini overlay) once the last interval ends; before, the message was never displayed.
- Upload and profile-sync notifications show only the outcome of your own action: with the ride
  screen open on a Mac and an iPad, one no longer shows the other's messages.
- Finishing an unfinished session from the recovery dialog now reports the upload result.

## [0.9.0] - 2026-12-12

### Added
- BikeControl (OpenBikeControl) buttons can now pause/resume the session (`Pause` toggles
  pause/resume) and switch ERG mode on or off (`Change Mode`). In a free ride, switching ERG on
  holds your current power.
- When a ride has both a pedal power meter and a trainer, the exported file keeps both. The
  power the ride used stays the main **Power**, and the other device is saved as **Power2**,
  which intervals.icu shows as a second power line. The ride's description says which is
  which, e.g. "Power: pedals · Power2: trainer".
- The mini overlay has an **ERG** switch during a workout. With ERG off, and in a free ride,
  it shows the resistance level (e.g. "Level 16/38") or, in slope mode with virtual shifting,
  the gear (e.g. "Gear 8/15"), next to the interval's progress bar.

### Fixed
- A quick tap on a BikeControl button could leave it stuck, so the next press did nothing, or
  shift by itself.
- Switching ERG off returns to the mode you were in (slope or resistance), not always to
  resistance.
- A workout always starts with ERG on, even if you switched it off in the previous one.
- "PAUSED" no longer stays on screen after you finish a paused ride.

## [0.8.0] - 2026-12-04

### Added
- Workout charts (ride page and Workouts page) are coloured by power zone, from your own zones:
  Z1 grey, Z2 teal, Z3 yellow, Z4 orange, Z5 red, Z6 and Z7 purple. Ramps change colour where
  they cross a zone, and free-ride parts are grey.
- **Settings → Appearance:** light or dark pages, or **System** (the default) to follow your Mac
  or iPad.
- A button in the header switches between light and dark on any page. The choice is saved;
  choose **System** in Settings to follow your device again.

### Changed
- The **Workouts** page shows the workouts as a grid of cards: a small zone-coloured chart, the
  name, and the length with the planned day or description. Click a card to choose the workout;
  the chosen one has an orange outline. **Free ride** is orange.
- **Settings** has one card per section, with orange **Save** buttons and rounded fields.
  **History** groups rides by month and marks a crashed ride "Unfinished". **Devices** shows
  each device's jobs (Trainer, Power, …) as small labels. Pop-up windows match the new look.
- On a narrow window (an iPad upright, a small Mac window) the menu shows icons only, so the
  header stays on one line.
- A new look: warm colours, orange for the main buttons, rounded buttons and cards, and new
  fonts (Barlow Condensed for titles and the big numbers, Inter for the rest). The fonts come
  with the app, so it looks the same offline.
- Zone colours on the tiles and badges are the same as the chart's. The live power line is dark
  on light pages and light on dark ones, so it shows over every zone. **Start** is orange.

### Fixed
- The ride page fits the Mac app's window without scrolling: the chart takes the space left
  under the controls and grows when you make the window bigger.

## [0.7.0] - 2026-12-03

### Added
- During a workout, the **Target** tile shows the average power of the current interval and how
  far it is from the target, e.g. "avg 194 W · −3 %": green up to 5 %, amber up to 10 %, red
  beyond. The mini overlay shows it too.

## [0.6.0] - 2026-12-02

### Added
- `--debug` logs details such as each command sent to the trainer and how fast it answered, to
  investigate problems like a trainer that keeps disconnecting.
- **Settings → Rider profile → CdA** sets your air resistance, for the speed below (0.32 m² to
  start with: a rider on the hoods).

### Changed
- In **Resistance** mode the ride page shows the level in large type between the − and + buttons,
  e.g. **25/38**, instead of a slider and a percentage: level 1 is no resistance, level 38 the
  most. Change it with the buttons, the - and + keys or the shifter.
- **Resistance** mode has 38 levels instead of 16, spaced like a 12-speed road cassette: each
  shift is about 12 % harder than the last, so it feels alike at any effort. At the bottom the
  levels go up in 0.5 % steps (0 to 6.5 %), the finest the trainer takes, for fine-tuning an
  easy ride. Resistance starts at level 15 (7.5 %) instead of 25 %.
- **Speed and distance** are now what your power would give on a real road, from your weight,
  CdA and, in **Slope** mode, the slope (flat otherwise). Before, they came from the trainer and
  depended on the gear. They aren't comparable with earlier rides. Without a power reading you
  coast to a stop. The resistance is unchanged.

## [0.5.0] - 2026-12-01

### Added
- **Shift with a Zwift Click (or Ride, Play and others) through BikeControl:**
  [BikeControl](https://openbikecontrol.org/) connects to the controller and relays its buttons
  over the local network with OpenBikeControl. Connect BikeControl with OpenBikeControl over the
  network, scan on the **Devices** page, and choose **Use as shifter** on the device marked
  "network". Shift Up makes the trainer harder, Shift Down easier. If BikeControl has no
  controller connected, the ride screen says so. BikeControl can run on the same Mac or on
  another device on the same network.
- In **Slope** mode with virtual shifting on, the shifter's buttons shift the virtual gears.
- In **Resistance** mode (a free ride, or a workout with ERG off), the shifter's buttons make the
  trainer harder or easier, with or without virtual shifting. Each press moves to the next of
  0 · 2 · 4 · 6 · 8 · 10 · 13 · 16 · 20 · 25 · 30 · 40 · 50 · 65 · 80 · 100 %: small steps at
  low resistance to fine-tune the effort, bigger ones near the top. The − and + buttons on the
  ride page and the - and + keys do the same, and the slider follows.
- **Virtual shifting** for a bike with a single cog (such as a Zwift Cog): in **Slope** mode,
  shift 15 virtual gears with the − and + buttons on the ride page, or the - and + keys. Gear 8
  is the gear your chain is really in, and each gear is about 10 % harder or easier. The
  trainer resists like the road you're riding would in that gear: at the same cadence a harder
  gear means riding faster, so more air drag on the flat and more force on climbs. Turn it on in
  **Settings → Ride**. It needs a speed reading from the trainer or a speed sensor to work on
  the flat.

### Changed
- On the ride page, the ride controls and the manual control (mode, slider and − / + shift
  buttons) are right under the metric tiles, above the chart, so you can reach them while
  riding without scrolling. They share one compact card, with normal-size Start, Pause and
  Finish buttons.

### Fixed
- When the trainer drops the Bluetooth connection in the middle of a command (seen with a Zwift
  Hub), the ride no longer freezes for a few seconds: recording and the workout clock carry on,
  and the trainer gets the current target once it is back.
- Info messages now reach the log: devices connecting and disconnecting, profile sync. Until now only warnings were shown in the terminal, and the desktop
  app's log file (`logs/smart-trainer.log`) stayed empty.

## [0.4.1] - 2026-11-21

### Added
- The Mac app and its DMG have their own icon: a power dial in the ride screen's zone colours,
  instead of the generic Python one.

### Fixed
- Dragging the manual slider after switching to **Fixed ERG** or **Slope** no longer freezes the
  ride page. The slider also opens with the right range when the page loads while Fixed ERG or
  Slope is active.

## [0.4.0] - 2026-11-20

### Added
- **Interval cues:** 5 seconds before each workout step change, the app beeps twice and shows
  what comes next (e.g. "In 5 s · Sprint · 400 W for 00:30"), in the full app and in the mini
  overlay, so you can follow the workout while watching a video. Turn it off, or test the sound,
  in **Settings → Ride**. Browsers only play sound after you've clicked in the page (pressing
  **Start** is enough).
- **Cadence targets** from intervals.icu and `.zwo` workouts are shown in the step title
  ("High Cadence · 100 rpm"), the "Next" line and the interval cue ("… @ 100 rpm"). When you ride
  more than 10 rpm off the target for 5 seconds, the cadence tile turns amber with a LOW or HIGH
  badge and a "speed up"/"ease off" hint, and the status line (also on the mini overlay) shows
  "Cadence low: 78 / 100 rpm".
- **ERG spiral guard:** in ERG mode, when your cadence stays below 50 rpm for 3 seconds, the
  trainer is let go to a flat road instead of braking harder until you stall. The status line shows
  "ERG released: spin up to 70 rpm"; after 2 seconds at 70 rpm or more the workout target comes
  straight back. The workout clock, the recorded target and the FIT file are not affected. Turn it
  off in **Settings → Ride**.

### Changed
- The "Next" line of a workout shows the target with the current intensity applied.
- Rides record the **mean power of each second** instead of the last power reading in it. Power
  meters send 1–4 readings a second, so FIT files (and the live chart) are smoother and closer to
  the work actually done, which also makes NP more accurate.
- The live ride chart sends only the new points each second instead of the whole ride, so it
  stays light on long rides and over `--lan` (iPad, phone). Power and heart rate are drawn
  downsampled in the browser, keeping the peaks.
- The device chips in the header are no longer rebuilt every 2 seconds on every page: only a
  chip whose device changes state is updated.
- After **Skip**, the power trace stays where it was ridden instead of shifting to line up with
  the new workout time.
- **History** opens quickly however many rides you have: it shows the 30 most recent sessions
  with **Load more** for older ones, reads them in the background, and only re-reads sessions
  that changed since the last time.
- **Finish** no longer freezes the app while the FIT file of a long ride is written: the export
  runs in the background.

### Fixed
- Trainer command timing (the periodic resend and the pedal power matching's settle time) now
  uses a monotonic clock, so a system clock change or sleep/wake no longer disturbs it.
- The workout clock advances by the real time between engine ticks (capped at 5 s) instead of a
  fixed second, so a late tick no longer makes it drift. Resuming a crashed session restores the
  active time the same way.

## [0.3.0] - 2026-11-19

### Added
- In the desktop window (`--native`, and the packaged app) logs are saved to
  `logs/smart-trainer.log` in the app data folder, rotated at ~1 MB (the last five files are
  kept). In browser mode they are printed to the terminal as before.
- Mini overlay: a compact always-on-top window with the key ride metrics and controls, for riding
  while watching a video in another window. Toggle it from the header (and **Expand** back) during a
  ride, or start with `--mini`.
- Upload rides to **Strava**. You use your own Strava API application: enter its Client ID and
  Secret in **Settings → Strava**, then **Connect with Strava**. The secret and the token are kept
  in the macOS Keychain. Rides upload as indoor rides, and a ride Strava already has counts as
  uploaded.
- Modular connections: each service (intervals.icu, Strava, …) declares what it can do (upload
  rides, provide planned workouts, sync the profile). Adding one doesn't touch the engine or the pages.

### Changed
- Rides are uploaded to every connected service. Each service in **Settings → Connections** can be
  turned off or left out of the automatic upload.
- **History** shows the upload status per service, and **Upload** retries only where it's missing
  or failed.
- Settings are migrated automatically. Existing sessions keep their intervals.icu upload status.
- Split the app core (`Engine`) into focused components: `DeviceHub` (devices and roles),
  `Ride` (the ride in progress), `CalibrationService`, `SessionStore` (session files, FIT
  export, recovery) and `SyncService` (uploads and profile sync). `Engine` now only wires them
  together and runs the control loop. Its lifecycle is an async context manager
  (`async with engine:`) instead of `start()`/`shutdown()`.
- Sync goes through the connections, which are injected at startup
  (`Engine.from_settings(connections=...)`), so another platform can be added without touching
  the core.

## [0.2.0] - 2026-11-17

### Added
- Calibration from the **Devices** page, with step-by-step guidance, live progress and the result:
  - smart trainer spin-down over the FTMS Control Point (target speed, "stop pedalling" prompt,
    spin-down status);
  - power meter zero offset (Cycling Power "Start Offset Compensation", e.g. Favero Assioma),
    showing the offset the meter reports.
  Calibration is disabled during a ride, trainer control pauses during a spin-down, and `--fake`
  simulates both flows.
- Rider profile sync from intervals.icu: FTP (the Ride indoor FTP when set), weight, power and
  HR zones, LTHR and max HR. It runs at launch and from **Settings → Sync now**. Synced fields
  are read-only; turn the switch off to enter them by hand. Rides in progress are never changed.
- Zone targets in intervals.icu workouts use your own power zones.
- Power, target and heart-rate tiles on the ride screen show the current zone as a coloured
  accent and a `Z1`–`Z7` badge.

### Changed
- Redesigned UI: a consistent dark theme across all pages, and ride-screen metric tiles that
  share one layout (icon, label, value, unit, detail line) in an equal-width grid. Values stay
  white for readability; the current interval shows a progress bar and the next step.

## [0.1.0] - 2026-11-17

### Added
- Control FTMS smart trainers (Zwift Hub, KICKR, Neo, …) in ERG, resistance and slope mode.
- Read Bluetooth power meters (Favero Assioma, …) and heart-rate straps (Garmin HRM, …).
- Power matching: correct the trainer's ERG target so pedal power hits the target, with
  fallback to trainer power if the pedals drop out.
- Workouts from intervals.icu, built-in workouts, `.zwo` import and free ride, with auto-pause
  when you stop pedalling.
- Crash-safe recording to SQLite with Resume / Finish & save / Discard on the next launch.
- FIT export and upload to intervals.icu, with retry from History.
- Demo mode with simulated devices (`--fake`) and iPad/phone access over the LAN (`--lan`).
- Desktop window mode (`--native`, default in the Mac app).
- Mac app (Apple Silicon) as a DMG, built and attached to GitHub Releases by the release workflow.
- Installation guide ([INSTALL.md](INSTALL.md)).

[Unreleased]: https://github.com/mighelone/smart-trainer/compare/v0.10.1...HEAD
[0.1.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.1.0
[0.2.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.2.0
[0.3.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.3.0
[0.4.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.4.0
[0.4.1]: https://github.com/mighelone/smart-trainer/releases/tag/v0.4.1
[0.5.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.5.0
[0.6.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.6.0
[0.7.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.7.0
[0.8.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.8.0
[0.9.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.9.0
[0.10.0]: https://github.com/mighelone/smart-trainer/releases/tag/v0.10.0
[0.10.1]: https://github.com/mighelone/smart-trainer/releases/tag/v0.10.1
