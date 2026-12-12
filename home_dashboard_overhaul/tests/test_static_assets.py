from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import unittest

from home_dashboard_overhaul.config_schema import normalize_config
from home_dashboard_overhaul.renderer import render_dashboard
from home_dashboard_overhaul.tests.fixtures import sample_snapshot


ROOT = Path(__file__).resolve().parents[1]


class CorrectedStaticAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.js = (ROOT / "web" / "dashboard.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "web" / "dashboard.css").read_text(encoding="utf-8")
        cls.renderer = (ROOT / "renderer.py").read_text(encoding="utf-8")
        cls.html = render_dashboard(
            sample_snapshot(date(2026, 8, 17)),
            normalize_config({}),
            anki_dark=True,
        )

    def test_dashboard_uses_one_shared_calendar_and_persistent_insight_rail(self) -> None:
        calendar = self.html.index("hdo-calendar-card")
        layout = self.html.index("hdo-dashboard-layout")
        rail = self.html.index("hdo-insight-rail")
        metrics = self.html.index("hdo-summary-metrics-grid")
        bible = self.html.index("hdo-bible-card")
        self.assertLess(layout, calendar)
        self.assertLess(calendar, metrics)
        self.assertLess(rail, metrics)
        self.assertLess(self.html.index("hdo-calendar-footer-content"), bible)
        self.assertLess(bible, rail)
        self.assertEqual(self.html.count("hdo-dashboard-layout"), 1)
        self.assertEqual(self.html.count("hdo-insight-rail"), 1)

    def test_removed_dashboard_surfaces_leave_no_markup_or_reserved_slots(self) -> None:
        compact_sources = "\n".join((self.renderer, self.js, self.css, self.html)).casefold()
        for forbidden in (
            "hdo-selected-date-panel",
            "hdo-date-details",
            "hdo-due-deck",
            "hdo-insight-preview",
            "card-answer-preview",
            "expand preview",
            "browse these cards",
            "manage date",
        ):
            self.assertNotIn(forbidden, compact_sources)
        self.assertEqual(self.html.casefold().count("most missed"), 1)

    def test_context_bar_follows_legend_inside_the_calendar_card(self) -> None:
        calendar = self.html.split("hdo-calendar-card", 1)[1]
        self.assertLess(calendar.index("hdo-calendar-legend"), calendar.index("hdo-calendar-context-bar"))
        self.assertIn('class="hdo-calendar-footer"', calendar)
        self.assertIn('data-hdo-date-state', calendar)
        self.assertIn('data-hdo-context-date', calendar)
        self.assertIn('data-hdo-event-rows', calendar)
        self.assertIn('hdo-calendar-date-group', calendar)
        self.assertIn('data-hdo-event-empty', calendar)
        self.assertIn('data-hdo-primary-action', calendar)
        self.assertIn('data-hdo-most-missed hidden', calendar)
        self.assertIn('link.dataset.hdoOpenEvents = ""', self.js)
        self.assertIn('edit.dataset.hdoEditEvent = ""', self.js)
        self.assertIn("items.slice(0, 2)", self.js)

    def test_compact_surfaces_omit_internal_boundary_copy_and_placeholders(self) -> None:
        sources = self.renderer + self.js
        for forbidden in (
            "Outside due forecast",
            "Outside study history",
            "Placeholder —",
        ):
            self.assertNotIn(forbidden, sources)

    def test_tooltip_is_conditional_locale_aware_focusable_and_collision_aware(self) -> None:
        for marker in (
            "buildCalendarTooltipRows",
            "tooltipPlacement",
            "Intl.NumberFormat",
            "Intl.PluralRules",
            'calendar.addEventListener("focusin"',
            "getBoundingClientRect()",
            "global.innerWidth",
            "global.innerHeight",
            "Math.max(0, cardBounds.left)",
            "Math.min(global.innerWidth, cardBounds.right)",
        ):
            self.assertIn(marker, self.js)
        tooltip_rule = self.css.split(".hdo-calendar-tooltip {", 1)[1].split("}", 1)[0]
        self.assertIn("pointer-events: none", tooltip_rule)

    def test_calendar_keyboard_and_roving_tabindex_contracts_are_present(self) -> None:
        for marker in (
            'role="grid"',
            "cell.tabIndex = dayIso === state.selected ? 0 : -1",
            'calendar.addEventListener("keydown"',
            'event.key === "Enter"',
            'event.key === " "',
            'aria-rowindex',
            'aria-colindex',
        ):
            self.assertIn(marker, self.renderer + self.js)

    def test_due_load_uses_one_robust_reference_and_fixed_three_level_band(self) -> None:
        for marker in (
            "getDueLoadScale",
            "Math.ceil(positive.length * 0.9) - 1",
            "Math.sqrt(Math.min(count, robustReference) / robustReference)",
            "Math.ceil(scaled * 3)",
            "due_load_reference",
        ):
            self.assertIn(marker, self.js + self.renderer)
        self.assertIn("getDueLoadLevel(due, state.dueReference)", self.js)
        self.assertNotIn("getDueOverlayHeight", self.js)
        self.assertNotIn("hdo-due-hatch", self.js + self.css)

    def test_calendar_distinguishes_selection_focus_forecast_and_events(self) -> None:
        for state in ("is-today", "is-selected", ":focus-visible", "is-out-of-month", "is-future"):
            self.assertIn(state, self.css)
        for token in ("--calendar-selected-ring", "--ui-focus", "--calendar-event-halo", "--status-event-fill"):
            self.assertIn(token, self.css)
        for level in range(1, 4):
            self.assertIn(f"var(--heat-due-mark-{level})", self.css)

    def test_dashboard_compacts_to_fit_the_host(self) -> None:
        self.assertIn("max-width: 1200px", self.css)
        self.assertIn("@container hdo-dashboard", self.css)
        self.assertIn("var(--hdo-bottom-clearance)", self.css)
        self.assertIn("data-hdo-enlarged-text", self.css)

    def test_live_canvas_is_transparent_while_cards_and_preview_remain_themed(self) -> None:
        root_rule = self.css.split("#hdo-dashboard {", 1)[1].split("}", 1)[0]
        preview_rule = self.css.split(
            "#hdo-dashboard.hdo-dashboard--preview {", 1
        )[1].split("}", 1)[0]
        apply_document_theme = self.js.split(
            "function applyDocumentTheme(root) {", 1
        )[1].split("function mount()", 1)[0]
        scroll_clearance = self.js.split(
            "function applyDocumentScrollClearance(", 1
        )[1].split("function mount()", 1)[0]

        self.assertIn("background: transparent", root_rule)
        self.assertNotIn("\n#hdo-dashboard::before", self.css)
        self.assertIn("background: var(--ui-canvas)", preview_rule)
        self.assertIn("background: var(--ui-card-background)", self.css)
        self.assertNotIn("--ui-canvas", apply_document_theme)
        self.assertNotIn("style.background", apply_document_theme)
        self.assertNotIn("backgroundImage", apply_document_theme)
        self.assertIn('root.dataset.hdoHostPreserved = "true"', apply_document_theme)
        self.assertIn("document.scrollingElement", scroll_clearance)
        self.assertIn("visibleBottomActionContainer(root)", scroll_clearance)
        self.assertIn("var measured = 60", scroll_clearance)
        self.assertIn("footerHeight + 24", scroll_clearance)
        self.assertIn('setProperty("padding-block-end", clearance + "px")', scroll_clearance)
        self.assertIn('setProperty("scroll-padding-block-end", clearance + "px")', scroll_clearance)
        self.assertIn("hdoFooterClearanceSource", scroll_clearance)
        self.assertIn("new global.ResizeObserver(update)", scroll_clearance)
        self.assertNotIn('setProperty("overflow-x"', scroll_clearance)

    def test_horizontal_scrolling_is_scoped_to_the_year_grid(self) -> None:
        self.assertEqual(self.css.count("overflow-x: auto"), 1)
        self.assertRegex(self.css, r'\[data-hdo-calendar-view="year"\] .hdo-calendar-grid-frame\s*\{\s*overflow-x: auto')
        self.assertIn("repeat(var(--hdo-year-weeks, 53)", self.css)
        self.assertIn("repeat(7,", self.css)

    def test_empty_footer_offers_an_event_shortcut(self) -> None:
        self.assertIn("data-hdo-add-event", self.html)
        self.assertIn("data-hdo-add-event", self.js)
        self.assertNotIn("line-clamp", self.css)

    def test_refresh_failure_is_one_timestamped_full_width_banner(self) -> None:
        self.assertEqual(
            self.js.count('warning.className = "hdo-data-warning hdo-refresh-warning"'),
            1,
        )
        self.assertIn('if (root.querySelector(".hdo-refresh-warning")) return;', self.js)
        self.assertIn("root.dataset.hdoLastUpdatedAt", self.js)
        self.assertIn("Refresh failed. Showing data last updated at", self.js)
        self.assertIn("last_updated_at", self.html)

    def test_no_component_specific_hex_colors_or_remote_dependencies(self) -> None:
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", self.css))
        self.assertNotIn("http://", self.css + self.js)
        self.assertNotIn("https://", self.css + self.js)
        self.assertTrue(all(
            selector.lstrip().startswith(("#hdo-dashboard", "@", "from", "to"))
            for selector in re.findall(r"(?:^|\n)([^{}]+)\{", re.sub(r"/\*.*?\*/", "", self.css, flags=re.DOTALL))
            if selector.strip()
        ))

    def test_loading_lifecycle_has_delayed_failure_retry_and_diagnostics_states(self) -> None:
        for marker in (
            "function mountLoadingState",
            'message.textContent = "Still loading your study data..."',
            "}, 2500)",
            "}, 12000)",
            'send("retry", {})',
            'send("diagnostics", {})',
            'root.setAttribute("aria-busy", "false")',
        ):
            self.assertIn(marker, self.js)
        for selector in (
            ".hdo-loading-layout",
            ".hdo-loading-calendar-grid",
            ".hdo-loading-region--metrics",
            ".hdo-loading-failure",
            ".hdo-loading-actions",
        ):
            self.assertIn(selector, self.css)


if __name__ == "__main__":
    unittest.main()
