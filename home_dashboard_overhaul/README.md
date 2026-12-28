# Home Screen Dashboard 1.10.2

Home Screen Dashboard adds a calendar, study progress, local events, and a
verse library to Anki Desktop 26.8+. It leaves Anki’s deck list in place.
See the [changelog](CHANGELOG.md) for earlier versions.

## Dashboard

- The calendar and statistics share a 1,200 px desktop layout. The statistics
  move below the calendar on narrower screens. Large text, long numbers, and
  verse text wrap as needed. All months fit without scrolling inside the calendar.
- **Today’s progress** combines the session with a progress ring, remaining
  queue counts, and estimated finish time. The weekly average includes days
  without reviews. The lifetime average counts active days only.
- In Year view, Left and Right move a week. Up and Down move a day. Hover or
  focus a date to inspect it. Select a date to browse cards or manage events.
- Review history is grouped by Anki’s scheduler rollover. Indexed day ranges
  feed the calendar and statistics together. Browser actions look up matching
  cards on demand. See [config.md](config.md) for scope and calculations.

## Settings

Open **Caleb M. Add-ons Settings → Home Screen Dashboard settings** or use the
calendar gear. Settings follows Anki’s appearance. Each of the four dashboard
themes remembers its own calendar palette. The native dialog starts at
1080×760 logical pixels, resizes down to 860×640 on normal screens, and uses
compact navigation on smaller displays. Geometry stays in local Qt settings.

**Save changes** validates the complete draft and writes the settings and manual
verse selection together. **Reset section** affects the current section.
**Discard changes** returns every page to the last successful save. Back up
custom verses using **About & support** before reinstalling.

The controller opens one parented `QDialog(mw)` with a local `exec()`.
Requests from WebEngine are deferred until the bridge callback returns.
Editors are window-modal. Settings uses native previews and keeps the main
window and deck browser intact. External calendar sources remain deferred.

## Install

Choose **Tools → Add-ons → Install from file**, select
`dist/home-dashboard-overhaul-1.10.2.ankiaddon`, and restart Anki. Keep a
single copy of the add-on. Disable any conflicting legacy source add-ons
named on the dashboard to activate it.

## Build and validation

Run the following from the repository root with Python 3.10+, Pillow, and Node.js.

```sh
python3 -m unittest home_dashboard_overhaul.tests.test_controller_insights home_dashboard_overhaul.tests.test_settings_release_contract -v
python3 -m unittest discover -s home_dashboard_overhaul/tests -v
node home_dashboard_overhaul/tests/calendar_model_test.js
python3 home_dashboard_overhaul/qa/capture_plan.py --json
python3 home_dashboard_overhaul/qa/validate_revised_ui_contract.py
python3 home_dashboard_overhaul/qa/validate_settings_window_contract_1_8_7.py
python3 home_dashboard_overhaul/tools/build_ankiaddon.py
```

The builder checks the manifest, release contracts, archive paths, and every
packaged byte against the source allowlist. It writes the add-on and its
SHA-256 checksum to `dist/`.

The release capture plan covers 116 native frames, including 63 for settings
at 100% application font and two controlled-restart states. Publish only after
the macOS Retina review and full-screen checks. Both the menu and calendar gear
must keep the active Anki Space through navigation, editing, saving, reopening,
and a controlled restart. The workflow records Space retention separately from
the screenshots. See the [capture workflow](docs/qa/capture-workflow.md).

Copyright 2026. Licensed under AGPL-3.0-or-later. See
`THIRD_PARTY_NOTICES.md` for Scripture and upstream notices.
