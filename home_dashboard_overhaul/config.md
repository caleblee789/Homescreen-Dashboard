# Home Screen Dashboard settings

Open **Caleb M. Add-ons Settings → Home Screen Dashboard settings**.
The gear on the dashboard opens Calendar. Bible verse opens the Library.
Display & rotation controls typography, color, and when the verse changes.
Changes stay in the draft until you choose **Save changes**.

Schema 8 keeps the `study_calendar`, `summary_metrics`, and `bible_verse` layout
roles. Normalization removes the retired selected-date, due-deck, and card
preview roles while preserving unrelated unknown keys.

## Appearance and layout

`appearance.preset` accepts `Sapphire Glass`, `Graphite`, `Emerald`, or `High
Contrast`. `appearance.mode` accepts `auto`, `light`, or `dark`.
`appearance.opacity` accepts 94–100 and defaults to 96. `appearance.blur`
accepts 0–16 px and defaults to 12 px. Both controls apply to Sapphire Glass.
Other themes disable them and preserve their saved values.
`appearance.text_scale` accepts 90–150.

`home_screen.position` sets the dashboard above (`top`) or below (`bottom`)
other add-on panels. Anki’s deck list remains above the dashboard. The root
has a transparent background and a maximum width of 1,200 px. The wide layout
uses a 748 px calendar, a 16 px gap, and a 436 px statistics column.
Below 1,030 px of available dashboard width, statistics move under the calendar.
Month always shows six weeks. Year keeps square day cells and scrolls within
the calendar when necessary. The rest of the dashboard fits the window.

## Completion palettes

`heatmap.presets_by_theme` stores an independent completion ramp for every
dashboard theme. Each theme has four stable choices.

- **Sapphire Glass** · Sapphire, Amethyst, Glacier, Sea Glass
- **Graphite** · Slate, Steel, Plum, Mint
- **Emerald** · Emerald, Jade, Moss, Lagoon
- **High Contrast** · Cyan, Gold, Magenta, Monochrome

Every ID has separately authored light and dark ladders. An unknown or legacy
value resets only that theme to its first preset. Switching themes restores the
last valid ramp saved for that theme. Study semantics share one baseline across
themes except the audited Sapphire Glass dark override, where Learning is red
and Review is green.

## Calendar, study, and events

`heatmap.calendar_view` accepts `month` or `year`. `week_start` accepts 0–6.
History, forecast, manual-reschedule, deleted-card, and deck-exclusion options
form one scope shared by calendar counts and exact Browser targets.
`heatmap.show_due_forecast` controls future due indicators and the Due cards
legend, and defaults to `false`. Due counts remain available on hover and in
date actions with indicators either on or off, within `forecast_days`.
The Future range setting remains editable in both states. `forecast_days: 0`
retains Today's due value but omits unsupported future due rows and actions.

`events.sort` accepts `ascending`, `descending`, or `name`. The first two keep
their date meanings. `name` sorts case-insensitively by event name, then date,
then stable ID.

`study.retention_target` accepts 50–100 and defaults to 80. It affects only the
semantic presentation of available retention values. ETA remains permanent.
Schema 8 drops retired `study.show_eta`, `study.show_estimate`, and
`visibility.buried` keys while retaining unrelated unknown keys.

The compact calendar footer always belongs to the calendar card. Due and event
legend groups and event summaries are conditional on their feature settings.
Date selection, tooltip, exact Browser routing, event edit/add, and Most Missed
behavior retain their existing semantics.

## Statistics calculations

Today is the exact scheduler period `[next rollover − 86,400 seconds, next
rollover)`. Cards studied counts rated answer events in that period after the
configured analytics scope. Time spent sums their recorded review time.
`study.pace_unit` displays seconds per answer (`seconds_per_card`) or answers
per minute (`cards_per_minute`). New cards studied counts distinct qualifying
introductions, with `new_cards.include_rescheduled` controlling whether a
reset/reintroduced card may count again.

The scope is collection-wide minus configured excluded decks and every
descendant. Both current deck IDs and filtered-deck original IDs are checked.
Suspending or burying a card removes it from current actionable workload, and
suspension also removes it from future forecasts. Neither state retroactively
erases rated historical answers, matching Anki.

New, Learning, and Reviews remaining come from Anki's limited due tree. Each
included top-level head is capped independently after scoped raw candidates are
classified by scheduler queue: queue `0` is New, queues `1`, `3`, and `4` are
Learning, and queue `2` is Review regardless of card type. Suspended `-1` and
buried `-2`/`-3` queues are excluded. The selected deck is not consulted, and
Total is always the exact sum of the three categories. Cards buried reports
scoped cards currently in queues `-2` or `-3` that are New or currently
due/overdue, plus the selected deck's siblings hidden by Anki's study queue
(the overview's grey +counts), matching Progressbar. Future Learning and Review
cards are excluded. With dashboard deck exclusions, the buried count uses only
scoped persisted cards because Anki's study queue does not apply those filters.
The progress ring shows the percentage of completed work. Its denominator is
the sum of answers today and the remaining queue. The same panel shows the
queue by type, the estimated finish time, time spent, pace, new cards, and
buried cards.

Last 7 Days spans the seven fixed scheduler periods ending at the next
rollover, and Time spent sums recorded review time from those same scoped
rows. All Time spans the complete configured analytics scope. Retention
matches Anki 26.8.1 true-retention eligibility: `ease > 0`, excluding
`type = 3 AND factor = 0`, and requiring `type = 1` or a prior interval of at
least one day. Again fails and Hard, Good, and Easy pass. Raw pass and eligible
counts are aggregated before Retention is rounded half-up to the existing whole
percentage once. Again remains an internal retention-parity calculation but is
not displayed. Last 7 Days Avg cards/day divides its answer total by all seven
fixed scheduler periods, including zero-activity days, and rounds half-up to a
whole card. All time’s Per active day divides answer events by active scheduler
days, and streaks count consecutive active scheduler days.

Calendar history and selected-day details use the same rollover-relative
records. Forecasting follows Anki's non-new, non-suspended future-due logic,
uses filtered-deck original due dates, includes future buried cards, and
excludes buried backlog/work due in the active scheduler day.

## Settings

Settings is a resizable native `QDialog(mw)` with a default size of 1080×760
logical pixels and a normal minimum of 860×640. The local
`settings_dialog_geometry/v4` record preserves window geometry and screen
information. Invalid, disconnected, undersized, maximized, or full-screen
records are rejected before the dialog opens.

The standard window has a 224 px sidebar, a 104 px header, a scrollable page,
and a footer at least 72 px high. A dropdown replaces the sidebar on smaller
screens. Settings follows Anki's light or dark appearance. The calendar and
verse previews use the staged draft. **Reset section** restores defaults for
one section. **Discard changes** restores the complete saved baseline.

Saving validates all staged state, prepares both config and manual-verse
writes, replaces atomically where supported, and rolls back best-effort on a
partial failure before reporting a specific inline error.

When `bible.theme_aware_color` is enabled, stored `bible.font_color` is
preserved while its input and swatch are disabled. Rotation accepts existing
supported values and invalid/missing rotation normalizes to `daily`. Stored
verse text is parsed for display. In manual mode, editing a different entry
keeps the current selection.

The add-on performs a one-time source migration and remains paused while any
legacy source add-on is enabled. Direct JSON editing remains available for
recovery. Values are normalized on load and save.
