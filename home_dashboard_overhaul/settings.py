"""Professional staged settings editor integrated into the Caleb M. menu."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from functools import lru_cache
import html as html_module
import json
from pathlib import Path
import re
import time
from typing import Any, Callable, Dict, List, Mapping, MutableMapping, Optional

from .shared_addon_menu import install_shared_menu_footer
from aqt import mw
from aqt.qt import (
    QAction,
    QAbstractListModel,
    QAbstractItemView,
    QAbstractSpinBox,
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QBrush,
    QCheckBox,
    QComboBox,
    QColor,
    QColorDialog,
    QDate,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDesktopServices,
    QEventLoop,
    QFileDialog,
    QFrame,
    QFontDatabase,
    QFontMetrics,
    QLinearGradient,
    QPainterPath,
    QRectF,
    QFont,
    QFontComboBox,
    QFormLayout,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QIntValidator,
    QIcon,
    QKeySequence,
    QLabel,
    QLayout,
    QLineEdit,
    QLocale,
    QListWidget,
    QListWidgetItem,
    QListView,
    QMenu,
    QMessageBox,
    QPainter,
    QPlainTextEdit,
    QPoint,
    QPen,
    QPixmap,
    QPushButton,
    QEvent,
    QRect,
    QScrollArea,
    QSettings,
    QSize,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStackedLayout,
    QStyle,
    QStyledItemDelegate,
    QTabBar,
    QTimer,
    QToolButton,
    QUrl,
    QVBoxLayout,
    QWidget,
    QTreeWidget,
    QTreeWidgetItem,
    Qt,
    QModelIndex,
    pyqtSignal,
)

from .settings_model import (
    SECTION_LABELS,
    SETTINGS_DEFAULT_SIZE,
    SETTINGS_MINIMUM_SIZE,
    SETTINGS_GEOMETRY_VERSION,
    SETTINGS_PREVIOUS_GEOMETRY_VERSION,
    SettingsDraft,
    clamp_window_geometry,
    font_family_value,
    history_range_choice,
    history_range_values,
    import_quotes,
    migrate_saved_window_geometry,
    resolve_section_target,
    saved_window_geometry_is_valid,
    settings_screen_uses_compact_fallback,
)
from .themes import (
    DEFAULT_CUSTOM_BIBLE_COLOR,
    DEFAULT_HEATMAP_PRESETS,
    HEATMAP_PRESETS,
    PRESETS,
    SETTINGS_COLOR_TOKENS,
)
from .ui_primitives import (
    FOCUS_RING_OFFSET_PX,
    FOCUS_RING_PX,
    INTERACTION_TARGET_MIN_PX,
    SETTINGS_PRIMITIVES,
    VISUAL_CHROME_PX,
)
from .verse import (
    MAX_VERSE_BYTES,
    MAX_VERSE_CHARS,
    serialize_quote_reference,
    split_quote_reference,
    verse_within_limit,
)


CALEB_MENU_TITLE = "Caleb M. Add-ons Settings"
CALEB_MENU_OBJECT_NAME = "caleb_m_addons_menu"
ACTION_TEXT = "Home Screen Dashboard settings"
PROJECT_URL = "https://github.com/caleblee789/Homescreen-Dashboard"
ISSUES_URL = "https://github.com/caleblee789/Homescreen-Dashboard/issues"
PACKAGE_ROOT = Path(__file__).resolve().parent
DONATE_URL = "https://www.buymeacoffee.com/caleblee78f"
DONATE_TOOLTIP = "Donate to support the creator"
DONATE_IMAGE_PATH = Path(__file__).resolve().parent / "assets" / "buy_me_a_coffee.png"
MAX_VERSE_IMPORT_BYTES = 16 * 1024 * 1024

SETTINGS_ROW_PRIMITIVE_ROLE = Qt.ItemDataRole.UserRole + 1
SETTINGS_ROW_TARGET_ROLE = Qt.ItemDataRole.UserRole + 2
SETTINGS_ROW_FOCUS_RING_ROLE = Qt.ItemDataRole.UserRole + 3
SETTINGS_ROW_FOCUS_OFFSET_ROLE = Qt.ItemDataRole.UserRole + 4
DECK_PATH_ROLE = Qt.ItemDataRole.UserRole + 10
DECK_FILTER_MATCH_ROLE = Qt.ItemDataRole.UserRole + 11
DECK_UNAVAILABLE_ROLE = Qt.ItemDataRole.UserRole + 12
EVENT_DATE_ROLE = Qt.ItemDataRole.UserRole + 20
EVENT_NAME_ROLE = Qt.ItemDataRole.UserRole + 21
EVENT_STATUS_ROLE = Qt.ItemDataRole.UserRole + 22
VERSE_SOURCE_INDEX_ROLE = Qt.ItemDataRole.UserRole + 30
VERSE_REFERENCE_ROLE = Qt.ItemDataRole.UserRole + 31
VERSE_EXCERPT_ROLE = Qt.ItemDataRole.UserRole + 32
VERSE_CURRENT_ROLE = Qt.ItemDataRole.UserRole + 33
VERSE_PENDING_ROLE = Qt.ItemDataRole.UserRole + 34

SETTINGS_GEOMETRY_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v4"
SETTINGS_GEOMETRY_SCREEN_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v4_screen"
SETTINGS_GEOMETRY_AVAILABLE_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v4_available"
SETTINGS_GEOMETRY_DPR_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v4_dpr"
SETTINGS_PREVIOUS_GEOMETRY_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v3"
SETTINGS_PREVIOUS_GEOMETRY_SCREEN_KEY = "home_dashboard_overhaul/settings_dialog_geometry/v3_screen"
SETTINGS_SHELL_MAX_WIDTH = 1264
SETTINGS_PAGE_MAX_WIDTH = 1080
SETTINGS_ABOUT_MAX_WIDTH = 1080
SETTINGS_SIDEBAR_WIDTH = 224
# Keep the sidebar throughout the supported sizes. Constrained screens use a
# labelled section selector rather than squeezing six destinations into tabs.
SETTINGS_COMPACT_BODY_WIDTH = 860
SETTINGS_HEADER_HEIGHT = 104
SETTINGS_FOOTER_MIN_HEIGHT = 72
SETTINGS_SPACING = {
    "tight": 4,
    "control": 8,
    "related": 12,
    "card": 16,
    "compact_page": 20,
    "page": 32,
    "section": 32,
}


def _read_verse_import_text(path: str) -> str:
    """Read one UTF-8 verse import without materializing an oversized file."""
    selected = Path(path)
    if selected.stat().st_size > MAX_VERSE_IMPORT_BYTES:
        raise ValueError(
            "The selected verse file is larger than the {} MB import limit.".format(
                MAX_VERSE_IMPORT_BYTES // (1024 * 1024)
            )
        )
    with selected.open("rb") as source:
        encoded = source.read(MAX_VERSE_IMPORT_BYTES + 1)
    if len(encoded) > MAX_VERSE_IMPORT_BYTES:
        raise ValueError(
            "The selected verse file is larger than the {} MB import limit.".format(
                MAX_VERSE_IMPORT_BYTES // (1024 * 1024)
            )
        )
    try:
        return encoded.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "Verse imports must be UTF-8 encoded JSON or TXT files."
        ) from exc


def _settings_primitive(name: str) -> str:
    if name not in SETTINGS_PRIMITIVES:
        raise ValueError("unknown Settings primitive: {}".format(name))
    return name


def _settings_palette_source(dark: bool) -> Dict[str, str]:
    """Return the release Settings palette while retaining shared accents."""
    return dict(SETTINGS_COLOR_TOKENS["dark" if dark else "light"])


def _palette_tokens() -> Dict[str, str]:
    """Resolve the fixed Settings palette from Anki's application appearance."""
    application = QApplication.instance()
    palette = application.palette() if application is not None else mw.palette()
    window = getattr(palette, "window")().color()
    return _theme_tokens(anki_dark=window.lightness() < 128)


def _theme_tokens(
    config: Optional[Mapping[str, Any]] = None,
    anki_dark: Optional[bool] = None,
) -> Dict[str, str]:
    """Return Settings tokens; staged dashboard themes never recolor Qt."""
    del config
    if anki_dark is None:
        return _palette_tokens()
    source = _settings_palette_source(bool(anki_dark))
    return {
        "window": source["ui_bg"],
        "well": source["ui_well"],
        "segment": source["ui_segment"],
        "sidebar": source["ui_sidebar"],
        "base": source["ui_surface"],
        "verse_card": source["ui_surface"],
        "alternate": source["ui_surface_raised"],
        "accent_soft": source["ui_accent_soft"],
        "hover": source["ui_surface_hover"],
        "text": source["ui_text_primary"],
        "secondary": source["ui_text_secondary"],
        "muted": source["ui_text_muted"],
        "button": source["ui_surface_raised"],
        "button_text": source["ui_text_primary"],
        "border": source["ui_border"],
        "border_strong": source["ui_border_strong"],
        "highlight": source["ui_accent"],
        "highlight_hover": source["ui_accent_hover"],
        "highlight_pressed": source["ui_accent_pressed"],
        "highlight_text": source["ui_accent_ink"],
        "focus": source["ui_accent_hover"],
        "disabled": source["ui_text_muted"],
        "success": source["ui_success"],
        "warning": source["ui_warning"],
        "danger": source["ui_danger"],
        "danger_bg": source["ui_surface_hover"],
        "overlay": source["ui_overlay"],
    }


def _color_contrast(left: str, right: str) -> float:
    def luminance(value: str) -> float:
        raw = value.lstrip("#")
        channels = [int(raw[index:index + 2], 16) / 255 for index in (0, 2, 4)]
        linear = [
            channel / 12.92 if channel <= .04045 else ((channel + .055) / 1.055) ** 2.4
            for channel in channels
        ]
        return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]

    try:
        high, low = sorted((luminance(left), luminance(right)), reverse=True)
    except (ValueError, IndexError):
        return 1.0
    return (high + .05) / (low + .05)


def _settings_style(
    config: Optional[Mapping[str, Any]] = None,
    anki_dark: Optional[bool] = None,
) -> str:
    values = _theme_tokens(config, anki_dark)
    values.update(
        visual_chrome=str(VISUAL_CHROME_PX),
        focus_ring=str(FOCUS_RING_PX),
        focus_offset=str(FOCUS_RING_OFFSET_PX),
    )
    return """
QDialog#HomeDashboardSettings {{ background: {window}; border: 1px solid {border}; border-radius: 12px; color: {text}; }}
QWidget#HomeDashboardSettings QLabel,
QWidget#HomeDashboardSettings QCheckBox {{ color: {text}; }}
QWidget#HomeDashboardSettings QWidget#SettingsSidebarPanel {{ background: {sidebar}; border: 0; border-right: 1px solid {border}; }}
QWidget#HomeDashboardSettings QListWidget#SettingsNav {{ background: transparent; border: 0; color: {text}; padding: 0; font-weight: 600; }}
QWidget#HomeDashboardSettings QListWidget#SettingsNav::item {{ border: 1px solid transparent; border-left: 1px solid transparent; border-radius: 6px; color: {secondary}; margin: 2px 0; min-height: 44px; padding: 0 8px; }}
QWidget#HomeDashboardSettings QListWidget#SettingsNav::item:hover:!selected {{ background: {hover}; color: {text}; }}
QWidget#HomeDashboardSettings QListWidget#SettingsNav::item:selected {{ background: {accent_soft}; border-color: {highlight}; color: {highlight}; font-weight: 650; }}
QWidget#HomeDashboardSettings QListWidget#SettingsNav::item:focus {{ border: {focus_ring}px solid {focus}; }}
QWidget#HomeDashboardSettings QTabBar#CompactSettingsNav {{ background: {sidebar}; border: 1px solid {border}; border-radius: 8px; }}
QWidget#HomeDashboardSettings QTabBar#CompactSettingsNav::tab {{ background: transparent; border: 1px solid transparent; border-bottom: 3px solid transparent; color: {secondary}; min-height: 38px; padding: 0 12px; }}
QWidget#HomeDashboardSettings QTabBar#CompactSettingsNav::tab:hover:!selected {{ background: {hover}; color: {text}; }}
QWidget#HomeDashboardSettings QTabBar#CompactSettingsNav::tab:selected {{ background: {accent_soft}; border-color: {border_strong}; border-bottom-color: {highlight}; color: {text}; font-weight: 650; }}
QWidget#HomeDashboardSettings QScrollArea {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QWidget#SettingsPage {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QWidget#VersionPanel {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {accent_soft},stop:1 {base}); border: 1px solid {border_strong}; border-radius: 12px; }}
QWidget#HomeDashboardSettings QPushButton#SupportLink {{ min-height: 68px; background: transparent; border: 1px solid transparent; padding: 0; text-align: left; }}
QWidget#HomeDashboardSettings QPushButton#SupportLink:hover {{ background: {hover}; }}
QWidget#HomeDashboardSettings QPushButton#SupportLink:focus {{ border-color: {focus}; }}
QWidget#HomeDashboardSettings QWidget#SettingsCard {{ background: {base}; border: 1px solid {border}; border-radius: 12px; }}
QWidget#HomeDashboardSettings QWidget#SettingsSubsection {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QWidget#SettingsHeader {{ background: {window}; border: 0; }}
QWidget#HomeDashboardSettings QLabel#BrandSubtitle {{ color: {secondary}; }}
QWidget#HomeDashboardSettings QFrame#InsetDivider {{ background: {border}; border: 0; }}
QWidget#HomeDashboardSettings QLineEdit#SettingsSearch {{ background: {well}; border: 1px solid {border_strong}; padding: 0 8px; }}
QWidget#HomeDashboardSettings QLineEdit#SettingsSearch:focus {{ border-color: {highlight}; }}
QWidget#HomeDashboardSettings QPushButton#HeaderClose {{ background: {base}; border: 1px solid {border}; margin: 0; padding: 0; min-height: 30px; }}
QWidget#HomeDashboardSettings QPushButton#HeaderClose:hover {{ background: {hover}; border-color: {highlight}; }}
QWidget#HomeDashboardSettings QPushButton#AboutLink {{ background: transparent; color: {secondary}; border: 1px solid transparent; text-align: left; padding: 0 12px; font-weight: 500; }}
QWidget#HomeDashboardSettings QPushButton#AboutLink:checked {{ background: {accent_soft}; color: {highlight}; }}
QWidget#HomeDashboardSettings QPushButton#AboutLink:hover {{ background: {hover}; }}
QWidget#HomeDashboardSettings QPushButton#AboutLink:focus {{ border-color: {focus}; }}
QWidget#HomeDashboardSettings QPushButton#StepButton {{ background: transparent; border: 0; padding: 0; min-height: 28px; }}
QWidget#HomeDashboardSettings QPushButton#StepButton:hover {{ background: {hover}; }}
QWidget#HomeDashboardSettings QPushButton#StepButton:focus {{ border: 1px solid {focus}; }}
QWidget#HomeDashboardSettings QLabel#GlobalTitle {{ font-weight: 650; color: {text}; }}
QWidget#HomeDashboardSettings QLabel#SidebarVersion {{ color: {muted}; }}
QWidget#HomeDashboardSettings QLabel#PageTitle {{ font-weight: 600; color: {text}; }}
QWidget#HomeDashboardSettings QLabel#CardTitle {{ font-weight: 600; color: {text}; }}
QWidget#HomeDashboardSettings QLabel#SectionTitle {{ color: {text}; font-weight: 600; padding-top: 10px; }}
QWidget#HomeDashboardSettings QLabel#PageHelp,
QWidget#HomeDashboardSettings QLabel#FieldHelp {{ color: {muted}; }}
QWidget#HomeDashboardSettings QWidget#SettingsRow {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QWidget#AboutDefinitionList {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QFrame#AboutDivider {{ color: {border}; }}
QWidget#HomeDashboardSettings QWidget#ActionBar {{ background: {window}; border-top: 1px solid {border}; border-radius: 0; }}
QWidget#HomeDashboardSettings QWidget#UndoToast {{ background: {alternate}; border: 1px solid {highlight}; border-radius: 8px; }}
QWidget#HomeDashboardSettings QWidget#ContextualActionGroup {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QLabel#FooterStatus {{ color: {muted}; font-weight: 600; }}
QWidget#HomeDashboardSettings QLabel#FooterStatus[state="dirty"] {{ color: {warning}; }}
QWidget#HomeDashboardSettings QLabel#FooterStatus[state="saved"] {{ color: {success}; }}
QWidget#HomeDashboardSettings QLabel#FooterStatus[state="saving"] {{ color: {secondary}; }}
QWidget#HomeDashboardSettings QLabel#FooterStatus[state="error"] {{ color: {danger}; }}
QWidget#HomeDashboardSettings QPushButton#FooterStatusAction {{ background: transparent; border: 1px solid transparent; border-radius: 6px; color: {danger}; font-weight: 600; margin: 0; min-height: 28px; padding: 0 4px; text-align: left; }}
QWidget#HomeDashboardSettings QPushButton#FooterStatusAction:hover {{ background: {hover}; border-color: {border}; }}
QWidget#HomeDashboardSettings QPushButton#FooterStatusAction:focus {{ border: {focus_ring}px solid {focus}; }}
QWidget#HomeDashboardSettings QWidget#SaveErrorPanel {{ background: {base}; border: 1px solid {danger}; border-radius: 8px; margin: 0; padding: 0; }}
QWidget#HomeDashboardSettings QLabel#InlineSaveError {{ color: {danger}; }}
QWidget#HomeDashboardSettings QLabel#WarningText {{ color: {warning}; }}
QWidget#HomeDashboardSettings QLabel#WarningText[state="error"] {{ color: {danger}; }}
QWidget#HomeDashboardSettings QPushButton#ChoiceCardButton {{ background: transparent; border: 0; padding: 0; margin: 0; }}
QWidget#HomeDashboardSettings QWidget#SegmentedControl {{ background: {well}; border: 0; border-radius: 9px; }}
QWidget#HomeDashboardSettings QPushButton#SegmentButton {{ background: transparent; color: {secondary}; border: 1px solid transparent; border-radius: 6px; margin: 0; min-height: 26px; padding: 0 8px; }}
QWidget#HomeDashboardSettings QPushButton#SegmentButton:hover:!checked {{ background: {hover}; }}
QWidget#HomeDashboardSettings QPushButton#SegmentButton:checked {{ background: {segment}; color: {text}; font-weight: 600; }}
QWidget#HomeDashboardSettings QPushButton#SegmentButton:focus {{ border-color: {focus}; }}
QWidget#HomeDashboardSettings QPushButton#SettingsSwitch {{ background: transparent; border: 0; margin: 0; min-height: 34px; min-width: 44px; max-height: 34px; max-width: 44px; padding: 0; }}
QWidget#HomeDashboardSettings QPushButton#LinkButton {{ background: transparent; border: 1px solid transparent; color: {secondary}; min-height: 30px; padding: 0 2px; }}
QWidget#HomeDashboardSettings QPushButton#LinkButton:hover {{ background: {hover}; color: {highlight}; }}
QWidget#HomeDashboardSettings QPushButton#LinkButton:focus {{ border-color: {focus}; }}
QWidget#HomeDashboardSettings QPushButton#LinkButton:disabled {{ color: {muted}; background: transparent; border: 1px solid transparent; }}
QWidget#HomeDashboardSettings QLineEdit,
QWidget#HomeDashboardSettings QComboBox,
QWidget#HomeDashboardSettings QSpinBox,
QWidget#HomeDashboardSettings QDoubleSpinBox,
QWidget#HomeDashboardSettings QDateEdit {{
  background: {alternate}; border: 1px solid {border_strong}; border-radius: 7px; color: {text}; min-height: 32px; margin: 0; padding: 0 12px;
}}
QWidget#HomeDashboardSettings QPlainTextEdit,
QWidget#HomeDashboardSettings QListWidget#ManagerList,
QWidget#HomeDashboardSettings QTreeWidget#ManagerTree {{
  background: {base}; border: 1px solid {border}; border-radius: 8px; color: {text}; padding: 3px;
}}
QWidget#HomeDashboardSettings QLineEdit:focus,
QWidget#HomeDashboardSettings QComboBox:focus,
QWidget#HomeDashboardSettings QSpinBox:focus,
QWidget#HomeDashboardSettings QDoubleSpinBox:focus,
QWidget#HomeDashboardSettings QDateEdit:focus,
QWidget#HomeDashboardSettings QPlainTextEdit:focus,
QWidget#HomeDashboardSettings QListWidget#ManagerList:focus,
QWidget#HomeDashboardSettings QTreeWidget#ManagerTree:focus {{ border: {focus_ring}px solid {focus}; }}
QWidget#HomeDashboardSettings QLineEdit[invalid="true"] {{ border: 2px solid {danger}; }}
QWidget#HomeDashboardSettings QWidget#SuffixNumberField {{ background: {alternate}; border: 1px solid {border_strong}; border-radius: 7px; }}
QWidget#HomeDashboardSettings QLineEdit#SuffixNumberEditor {{ background: transparent; border: 0; margin: 0; min-height: 26px; padding: 0; font-weight: 600; }}
QWidget#HomeDashboardSettings QLineEdit#SuffixNumberEditor:focus {{ border: 1px solid {focus}; }}
QWidget#HomeDashboardSettings QLineEdit#SuffixNumberEditor[invalid="true"] {{ border: 1px solid {danger}; }}
QWidget#HomeDashboardSettings QLabel#NumberSuffix {{ color: {text}; padding: 0 0 0 1px; font-weight: 600; }}
QWidget#HomeDashboardSettings QSpinBox#ValueBadge {{ background: {alternate}; border: 1px solid {border_strong}; color: {text}; padding: 0 3px; min-height: 30px; font-weight: 600; }}
QWidget#HomeDashboardSettings QComboBox QAbstractItemView,
QWidget#HomeDashboardSettings QTreeWidget#ManagerTree::item {{ background: {base}; border-bottom: 1px solid {alternate}; color: {text}; padding: 4px 5px; }}
QWidget#HomeDashboardSettings QTreeWidget#ManagerTree QHeaderView::section {{ background: {alternate}; border: 0; border-bottom: 1px solid {border}; color: {text}; font-weight: 700; padding: 4px 6px; }}
QWidget#HomeDashboardSettings QComboBox QAbstractItemView {{ selection-background-color: {highlight}; selection-color: {highlight_text}; }}
QWidget#HomeDashboardSettings QComboBox::drop-down {{ border: 0; width: 24px; }}
QWidget#HomeDashboardSettings QComboBox::down-arrow {{ image: none; height: 0; width: 0; }}
QWidget#HomeDashboardSettings QSpinBox::up-button,
QWidget#HomeDashboardSettings QSpinBox::down-button {{ width: 30px; }}
QWidget#HomeDashboardSettings QTreeWidget#ManagerTree::item:selected {{ background: transparent; color: {text}; }}
QWidget#HomeDashboardSettings QWidget#EventRow {{ background: {base}; border: 0; border-radius: 7px; }}
QWidget#HomeDashboardSettings QWidget#EventRow:hover {{ background: {hover}; }}
QWidget#HomeDashboardSettings QLabel#EventRowTitle {{ color: {text}; }}
QWidget#HomeDashboardSettings QLabel#EventRowMeta {{ color: {secondary}; }}
QWidget#HomeDashboardSettings QPushButton#EventOverflowButton {{ background: transparent; border: 0; min-height: 32px; max-height: 32px; min-width: 32px; max-width: 32px; padding: 0; }}
QWidget#HomeDashboardSettings QPushButton#IconButton {{ background: transparent; border: 0; min-height: 32px; max-height: 32px; min-width: 32px; max-width: 32px; padding: 0; }}
QWidget#HomeDashboardSettings QListView#VerseLibraryView {{ background: {base}; border: 0; border-radius: 0; color: {text}; }}
QWidget#HomeDashboardSettings QListView#VerseLibraryView::item {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QCheckBox {{ min-height: {visual_chrome}px; margin: {focus_offset}px 0; }}
QWidget#HomeDashboardSettings QCheckBox:focus {{ border: {focus_ring}px solid {focus}; border-radius: 6px; }}
QWidget#HomeDashboardSettings QSlider:focus {{ border: {focus_ring}px solid {focus}; border-radius: 6px; }}
QWidget#HomeDashboardSettings QSlider::groove:horizontal {{ background: {border_strong}; border: 0; border-radius: 3px; height: 6px; }}
QWidget#HomeDashboardSettings QSlider::sub-page:horizontal {{ background: {highlight}; border-radius: 3px; }}
QWidget#HomeDashboardSettings QSlider::sub-page:horizontal:disabled {{ background: {border_strong}; }}
QWidget#HomeDashboardSettings QSlider::handle:horizontal {{ background: {text}; border: 0; border-radius: 7px; height: 14px; margin: -4px 0; width: 14px; }}
QWidget#HomeDashboardSettings QPushButton {{ background: {button}; border: 1px solid {border_strong}; border-radius: 8px; color: {button_text}; min-height: 32px; margin: 0; padding: 0 12px; font-weight: 600; }}
QWidget#HomeDashboardSettings QPushButton:hover {{ border-color: {highlight}; background: {hover}; }}
QWidget#HomeDashboardSettings QPushButton:pressed {{ background: {highlight_pressed}; border-color: {highlight_pressed}; color: {highlight_text}; }}
QWidget#HomeDashboardSettings QPushButton:focus {{ border: {focus_ring}px solid {focus}; }}
QWidget#HomeDashboardSettings QPushButton#PrimaryButton {{ background: {highlight}; border-color: {highlight}; color: {highlight_text}; font-weight: 600; }}
QWidget#HomeDashboardSettings QPushButton#PrimaryButton:hover {{ background: {highlight_hover}; border-color: {highlight_hover}; }}
QWidget#HomeDashboardSettings QPushButton#PrimaryButton:disabled {{ background: {alternate}; border-color: {border}; color: {disabled}; }}
QWidget#HomeDashboardSettings QPushButton#DangerButton {{ background: {danger_bg}; border-color: {danger}; color: {danger}; font-weight: 650; }}
QWidget#HomeDashboardSettings QPushButton#DangerButton:disabled {{ background: {alternate}; border-color: {border}; color: {disabled}; }}
QWidget#HomeDashboardSettings QWidget#EmptyState {{ background: transparent; border: 0; }}
QWidget#HomeDashboardSettings QLabel#EmptyStateTitle {{ color: {text}; font-weight: 650; }}
QWidget#HomeDashboardSettings QLabel#EmptyStateCopy {{ color: {muted}; }}
QWidget#HomeDashboardSettings QLabel#EmptyState {{ background: {alternate}; border: 1px solid {border}; border-radius: 7px; color: {text}; padding: 8px 10px; }}
QWidget#HomeDashboardSettings QLabel#InfoBanner {{ background: {accent_soft}; border: 1px solid {border_strong}; border-radius: 7px; color: {text}; padding: 10px 12px; }}
QWidget#HomeDashboardSettings QLabel#SelectedVerseCard {{ background: {base}; border: 1px solid {border}; border-radius: 9px; color: {text}; padding: 11px 12px; }}
QWidget#HomeDashboardSettings QLabel#BiblePreviewReference {{ color: {secondary}; }}
QWidget#HomeDashboardSettings QPushButton#DisclosureButton {{ background: transparent; border: 0; border-top: 1px solid {border}; border-radius: 0; color: {text}; font-weight: 650; min-height: 40px; padding: 0 4px; text-align: left; }}
QWidget#HomeDashboardSettings QPushButton#DisclosureButton:hover {{ background: {hover}; border-top-color: {border}; }}
QWidget#HomeDashboardSettings QPushButton#DisclosureButton:pressed {{ background: {accent_soft}; border-top-color: {border_strong}; color: {text}; }}
QWidget#HomeDashboardSettings QTabBar#ViewTabs {{ background: {well}; border: 0; border-radius: 9px; }}
QWidget#HomeDashboardSettings QTabBar#ViewTabs::tab {{ background: transparent; border: 1px solid transparent; border-radius: 6px; color: {secondary}; height: 28px; min-width: 42px; margin: 3px; padding: 0 16px; font-weight: 600; }}
QWidget#HomeDashboardSettings QTabBar#ViewTabs::tab:selected {{ background: {segment}; color: {text}; }}
QWidget#HomeDashboardSettings QTabBar#ViewTabs::tab:hover:!selected {{ background: {hover}; color: {text}; }}
QWidget#HomeDashboardSettings QTabBar#ViewTabs::tab:selected:focus {{ border-color: {focus}; }}
QWidget#HomeDashboardSettings QTreeWidget#EventTree {{ background: {base}; border: 1px solid transparent; color: {text}; padding: 0; }}
QWidget#HomeDashboardSettings QTreeWidget#EventTree:focus {{ border-color: {highlight}; }}
QWidget#HomeDashboardSettings QTreeWidget#EventTree::item {{ background: {base}; padding: 0; border: 0; }}
QWidget#HomeDashboardSettings QWidget#EventTile {{ background: {accent_soft}; border-radius: 10px; }}
QWidget#HomeDashboardSettings QLabel#PeriodLabel, QWidget#HomeDashboardSettings QLabel#Weekday {{ color: {highlight}; }}
QWidget#HomeDashboardSettings QWidget:disabled {{ color: {disabled}; }}
QWidget#HomeDashboardSettings QPushButton:disabled {{ background: {alternate}; color: {disabled}; border-color: {border}; }}
""".format(**values)


def _editor_style(tokens: Optional[Mapping[str, str]] = None) -> str:
    values = dict(tokens) if isinstance(tokens, Mapping) else _palette_tokens()
    values.update(
        visual_chrome=str(VISUAL_CHROME_PX),
        focus_ring=str(FOCUS_RING_PX),
        focus_offset=str(FOCUS_RING_OFFSET_PX),
    )
    return """
QDialog#HomeDashboardEditor {{ background: {base}; border: 1px solid {border_strong}; border-radius: 12px; color: {text}; }}
QDialog#HomeDashboardEditor QLabel {{ color: {text}; }}
QDialog#HomeDashboardEditor QLabel#EditorHelp {{ color: {secondary}; }}
QDialog#HomeDashboardEditor QLabel#EditorError {{ color: {danger}; }}
QDialog#HomeDashboardEditor QLabel#EventDiamond {{ color: {warning}; }}
QDialog#HomeDashboardEditor QWidget#EditorHeader {{ background: {base}; border: 0; }}
QDialog#HomeDashboardEditor QScrollArea#EditorScroll {{ background: transparent; border: 0; }}
QDialog#HomeDashboardEditor QWidget#EditorBody {{ background: {base}; border: 0; }}
QDialog#HomeDashboardEditor QWidget#EditorFooter {{ background: {base}; border: 0; border-top: 1px solid {border}; }}
QDialog#HomeDashboardEditor QLineEdit,
QDialog#HomeDashboardEditor QDateEdit {{ background: {window}; border: 1px solid {border_strong}; border-radius: 8px; color: {text}; min-height: 38px; margin: 0; padding: 0 11px; }}
QDialog#HomeDashboardEditor QDateEdit::drop-down {{ border: 0; width: 34px; }}
QDialog#HomeDashboardEditor QDateEdit::down-arrow {{ image: none; width: 0; height: 0; }}
QDialog#HomeDashboardEditor QPlainTextEdit {{ background: {window}; border: 1px solid {border}; border-radius: 8px; color: {text}; padding: 5px 7px; }}
QDialog#HomeDashboardEditor QLineEdit:focus,
QDialog#HomeDashboardEditor QDateEdit:focus,
QDialog#HomeDashboardEditor QPlainTextEdit:focus {{ border: {focus_ring}px solid {focus}; }}
QDialog#HomeDashboardEditor QPushButton {{ background: {button}; border: 1px solid {border}; border-radius: 8px; color: {button_text}; min-height: 32px; margin: 0; padding: 0 16px; }}
QDialog#HomeDashboardEditor QPushButton#IconButton {{ background: transparent; border: 1px solid transparent; padding: 0; min-height: 28px; }}
QDialog#HomeDashboardEditor QPushButton:hover {{ background: {hover}; border-color: {highlight}; }}
QDialog#HomeDashboardEditor QPushButton:pressed {{ background: {highlight_pressed}; border-color: {highlight_pressed}; color: {highlight_text}; }}
QDialog#HomeDashboardEditor QPushButton:focus {{ border: {focus_ring}px solid {focus}; }}
QDialog#HomeDashboardEditor QPushButton#PrimaryButton {{ background: {highlight}; border-color: {highlight}; color: {highlight_text}; font-weight: 600; }}
QDialog#HomeDashboardEditor QPushButton#LinkButton {{ background: transparent; border-color: transparent; color: {highlight}; }}
QDialog#HomeDashboardEditor QPushButton:disabled {{ background: {alternate}; color: {disabled}; }}
""".format(**values)


def _is_palette_change(event: Any) -> bool:
    event_type = event.type()
    names = ("PaletteChange", "ApplicationPaletteChange", "ThemeChange")
    return any(event_type == getattr(QEvent.Type, name, None) for name in names)


def _reapply_palette_style(widget: QWidget, factory: Callable[[], str]) -> bool:
    """Apply a changed application-palette stylesheet without event recursion."""
    if getattr(widget, "_hdo_palette_style_active", False):
        return False
    stylesheet = factory()
    if widget.styleSheet() == stylesheet:
        return False
    widget._hdo_palette_style_active = True
    try:
        widget.setStyleSheet(stylesheet)
    finally:
        widget._hdo_palette_style_active = False
    return True


def _queue_palette_style(
    widget: QWidget,
    factory: Callable[[], str],
    after_change: Optional[Callable[[], None]] = None,
) -> None:
    """Refresh after Qt finishes applying the new application palette."""
    if getattr(widget, "_hdo_palette_style_pending", False):
        return
    widget._hdo_palette_style_pending = True

    def apply() -> None:
        try:
            changed = _reapply_palette_style(widget, factory)
            if changed and after_change is not None:
                after_change()
        except RuntimeError:
            # A queued palette event can outlive a dialog that has just closed.
            return
        finally:
            try:
                widget._hdo_palette_style_pending = False
            except RuntimeError:
                pass

    QTimer.singleShot(0, apply)


def _install_palette_watcher(
    widget: QWidget,
    factory: Callable[[], str],
    after_change: Optional[Callable[[], None]] = None,
) -> None:
    """Track Anki application-palette changes while a dialog remains open."""
    timer = QTimer(widget)
    timer.setInterval(250)

    last_key = QApplication.palette().cacheKey()

    def poll() -> None:
        nonlocal last_key
        try:
            key = QApplication.palette().cacheKey()
            if key == last_key:
                return
            last_key = key
            if _reapply_palette_style(widget, factory) and after_change is not None:
                after_change()
        except RuntimeError:
            return

    timer.timeout.connect(poll)
    timer.start()
    widget._hdo_palette_watcher = timer


def _apply_role_fonts(root: QWidget) -> None:
    """Scale semantic Settings roles from Anki's live application font."""

    roles = {
        "GlobalTitle": (15, QFont.Weight.DemiBold, -.25),
        "BrandTitle": (17, QFont.Weight.DemiBold, -.3),
        "BrandSubtitle": (14, QFont.Weight.Medium, -.2),
        "SidebarVersion": (11, QFont.Weight.DemiBold, 1),
        "PageTitle": (24, QFont.Weight.DemiBold, -.8),
        "CardTitle": (15, QFont.Weight.DemiBold, -.25),
        "SectionTitle": (15, QFont.Weight.DemiBold, -.25),
        "EmptyStateTitle": (17, QFont.Weight.DemiBold, -.4),
        "SettingsPromptTitle": (22, QFont.Weight.DemiBold, -.6),
        "SettingsPromptMessage": (13,),
        "PageHelp": (13, QFont.Weight.Normal),
        "FieldHelp": (12,),
        "FieldTitle": (13, QFont.Weight.Medium, -.15),
        "EditorTitle": (22, QFont.Weight.DemiBold, -.6),
        "EditorHelp": (12,),
        "EditorError": (13,),
        "Weekday": (10, QFont.Weight.DemiBold, .65),
        "MonthDay": (22, QFont.Weight.DemiBold, -.55),
        "PeriodLabel": (11, QFont.Weight.DemiBold, 1),
        "EventRowTitle": (15, QFont.Weight.DemiBold, -.25),
        "EventRowMeta": (13, QFont.Weight.Normal),
        "FooterStatus": (12,),
        "FooterStatusAction": (13,),
        "LinkButton": (12, QFont.Weight.DemiBold),
        "SegmentButton": (12, QFont.Weight.DemiBold),
    }
    fonts = {key: _ui_font(*spec) for key, spec in roles.items()}
    for widget in root.findChildren(QWidget):
        font = fonts.get(widget.objectName())
        if font is not None and widget.font() != font:
            widget.setFont(font)


class DisclosureChevron(QWidget):
    """Font-independent disclosure indicator owned by a parented header."""

    def __init__(self, header: "DisclosureHeader") -> None:
        super().__init__(header)
        self.header = header
        self.setFixedSize(18, 18)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event: Any) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor(_palette_tokens()["secondary"]))
        pen.setWidthF(1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        if self.header.isChecked():
            painter.drawLine(4, 11, 9, 6)
            painter.drawLine(9, 6, 14, 11)
        else:
            painter.drawLine(6, 4, 11, 9)
            painter.drawLine(11, 9, 6, 14)


class DisclosureHeader(QPushButton):
    """Reusable full-row disclosure with a painted, rotating chevron."""

    def __init__(
        self,
        title: str,
        content: Optional[QWidget] = None,
        description: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__("", parent)
        self.setObjectName("DisclosureButton")
        self.setCheckable(True)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)
        self._content: Optional[QWidget] = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 6, 0)
        layout.setSpacing(8)
        self.label = QLabel(title, self)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.label, 1)
        self.chevron = DisclosureChevron(self)
        layout.addWidget(self.chevron)
        self.toggled.connect(self._expanded_changed)
        if content is not None:
            self.set_content(content)

    def set_content(self, content: QWidget) -> None:
        self._content = content
        content.setVisible(self.isChecked())

    def _expanded_changed(self, expanded: bool) -> None:
        if self._content is not None:
            self._content.setVisible(expanded)
        self.chevron.update()


@lru_cache(maxsize=1)
def _load_settings_fonts() -> str:
    """Register packaged fonts in the current application, without changing Anki's font."""
    families = []
    for filename in ("InterVariable.woff2", "SourceSerif4-Regular.woff2"):
        try:
            font_id = QFontDatabase.addApplicationFontFromData((PACKAGE_ROOT / "web" / filename).read_bytes())
            families.append(QFontDatabase.applicationFontFamilies(font_id))
        except OSError:
            families.append([])
    return families[0][0] if families[0] else QApplication.font().family()


def _ui_font(pixels: int, weight: QFont.Weight = QFont.Weight.Medium, spacing: float = -.1) -> QFont:
    base = QApplication.font()
    default_size = base.pixelSize() if base.pixelSize() > 0 else base.pointSizeF()
    scale = max(1.0, default_size / 13)
    font = QFont(_load_settings_fonts())
    font.setPixelSize(round(pixels * scale))
    font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return font


@lru_cache(maxsize=192)
def _asset_icon(name: str, size: int, color: str = "") -> QIcon:
    """Retain the SVG's shape at device resolution and adapt its ink for light mode."""
    directory = "web" if name in {"book", "calendar", "clock"} else "assets/icons"
    icon = QIcon(str(PACKAGE_ROOT / directory / (name + ".svg")))
    if not color:
        return icon
    image = icon.pixmap(QSize(size * 2, size * 2))
    if image.isNull():
        return icon
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor(color))
    painter.end()
    image.setDevicePixelRatio(2)
    return QIcon(image)


def _button_icon(button: QPushButton, name: str, role: str = "secondary", size: int = 16) -> None:
    button.setProperty("artwork", name)
    button.setProperty("ink", role)
    button.setIconSize(QSize(size, size))
    button.setIcon(_asset_icon(name, size, _palette_tokens()[role]))


def _search_field(placeholder: str, name: str) -> QLineEdit:
    field = QLineEdit()
    field.setObjectName("SettingsSearch")
    field.setPlaceholderText(placeholder)
    field.setAccessibleName(name)
    field.addAction(_asset_icon("search", 16, _palette_tokens()["secondary"]), QLineEdit.ActionPosition.LeadingPosition)
    field.setClearButtonEnabled(True)
    field.setMinimumWidth(80)
    return field


def _external_link_icon() -> QIcon:
    return _asset_icon("arrow-up-right", 16, _palette_tokens()["highlight"])


def _settings_vector_icon(kind: str, size: int = 16) -> QIcon:
    """Return a small palette-aware icon without fonts or remote assets."""

    if kind in {"copy", "calendar", "info", "clear", "close", "edit", "archive", "close-editor"}:
        return _asset_icon("close" if kind == "clear" else kind, size, _palette_tokens()["secondary"])
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    tokens = _palette_tokens()
    color_key = "danger" if kind == "error" else "warning" if kind == "warning" else "success" if kind == "success" else "secondary"
    pen = QPen(QColor(tokens[color_key]), max(1.5, size / 9))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    center = size / 2
    if kind == "ellipsis":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(tokens["secondary"]))
        radius = max(1.2, size / 11)
        for offset in (-size * .27, 0, size * .27):
            painter.drawEllipse(QPoint(int(center + offset), int(center)), int(radius), int(radius))
    elif kind == "success":
        painter.drawLine(int(size * .20), int(size * .52), int(size * .43), int(size * .73))
        painter.drawLine(int(size * .43), int(size * .73), int(size * .82), int(size * .27))
    elif kind in {"warning", "error", "info"}:
        painter.drawEllipse(QRect(int(size * .15), int(size * .15), int(size * .70), int(size * .70)))
        if kind == "info":
            painter.drawPoint(int(center), int(size * .34))
            painter.drawLine(int(center), int(size * .48), int(center), int(size * .70))
        else:
            painter.drawLine(int(center), int(size * .30), int(center), int(size * .58))
            painter.drawPoint(int(center), int(size * .72))
    painter.end()
    return QIcon(pixmap)


def _icon_button(kind: str, accessible_name: str, parent: Optional[QWidget] = None) -> QPushButton:
    button = QPushButton("", parent)
    button.setObjectName("IconButton")
    button.setIcon(_settings_vector_icon(kind))
    button.setIconSize(QSize(16, 16))
    button.setFixedSize(32, 32)
    button.setAccessibleName(accessible_name)
    button.setToolTip(accessible_name)
    return button


def _page(title: str, help_text: str) -> tuple[QWidget, QVBoxLayout]:
    page = QWidget()
    page.setObjectName("SettingsPage")
    page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    page.setMinimumWidth(0)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(32, 0, 32, 18)
    layout.setSpacing(20)
    layout.setAlignment(Qt.AlignmentFlag.AlignTop)
    header = QWidget()
    header.setObjectName("SettingsPageHeader")
    header_outer = QHBoxLayout(header)
    header_outer.setContentsMargins(32, 22, 32, 14)
    header_outer.setSpacing(8)
    header_copy = QVBoxLayout()
    header_copy.setContentsMargins(0, 0, 0, 0)
    header_copy.setSpacing(4)
    header_copy.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    heading = QLabel(title)
    heading.setObjectName("PageTitle")
    heading.setMinimumHeight(32)
    header_copy.addWidget(heading)
    help_label = QLabel(help_text)
    help_label.setObjectName("PageHelp")
    help_label.setMinimumHeight(20)
    help_label.setWordWrap(True)
    header_copy.addWidget(help_label)
    header_outer.addLayout(header_copy, 1)
    header_actions_host = QWidget(header)
    header_actions_host.setObjectName("SettingsPageHeaderActions")
    header_actions_host.setSizePolicy(
        QSizePolicy.Policy.Maximum,
        QSizePolicy.Policy.Preferred,
    )
    header_actions = QHBoxLayout(header_actions_host)
    header_actions.setContentsMargins(0, 0, 0, 0)
    header_actions.setSpacing(18)
    header_outer.addWidget(
        header_actions_host,
        0,
        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
    )
    page._hdo_header_actions = header_actions
    page._hdo_header_actions_host = header_actions_host
    page._hdo_page_header = header
    return page, layout


def _paired_slider(
    minimum: int,
    maximum: int,
    value: int,
    suffix: str,
    *,
    editable: bool = False,
) -> tuple[QWidget, QSlider, QSpinBox]:
    wrap = QWidget()
    wrap.setMinimumWidth(0)
    layout = QHBoxLayout(wrap)
    layout.setContentsMargins(0, 0, 0, 0)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(minimum, maximum)
    slider.setValue(value)
    spin = QSpinBox()
    spin.setRange(minimum, maximum)
    spin.setSuffix(suffix.strip() if "%" in suffix else suffix)
    spin.setValue(value)
    spin.setObjectName("ValueBadge")
    spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
    spin.setKeyboardTracking(False)
    spin.setReadOnly(not editable)
    if not editable:
        spin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    spin.setFixedWidth(64)
    layout.setSpacing(18)
    wrap.setFixedWidth(320)
    wrap.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    slider.valueChanged.connect(spin.setValue)
    spin.valueChanged.connect(slider.setValue)
    layout.addWidget(slider, 1)
    layout.addWidget(spin)
    return wrap, slider, spin


@lru_cache(maxsize=1)
def _reading_landscape() -> QPixmap:
    return QPixmap(str(PACKAGE_ROOT / "web" / "twilight.png"))


def _plain_verse(quote: str) -> tuple[str, str]:
    def plain(value: str) -> str:
        value = re.sub(r"<br\s*/?>", " ", value, flags=re.I)
        return " ".join(html_module.unescape(re.sub(r"<[^>]+>", "", value)).split())

    body, reference = split_quote_reference(quote)
    return plain(body), plain(reference)


class BibleAppearancePreview(QWidget):
    """Render selected library text with staged colors, typography and artwork."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("BibleAppearancePreview")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(172)
        self.setAccessibleName("Dashboard preview")
        self._sample = None

    def set_preview(
        self, family: str, pixel_size: int, color: str, theme: Mapping[str, str], text: str, heading: str
    ) -> None:
        sample = (family, pixel_size, color, theme, text, heading)
        if self._sample == sample:
            return
        self._sample = sample
        self.body, self.reference = _plain_verse(text)
        self.setAccessibleDescription(f"{self.body} {self.reference}")
        self.setToolTip(html_module.escape(self.accessibleDescription()))
        self._layout_text()
        self.update()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._sample and event.size().width() != event.oldSize().width():
            self._layout_text()

    def _layout_text(self) -> None:
        family, size, _, theme, _, _ = self._sample
        card_width = max(90, self.width() - 44)
        self._long = len(self.body) > 180
        self._narrow = card_width < 548
        if theme["theme_name"] == "High Contrast":
            self._text_width = card_width - 48
        else:
            fraction = .76 if self._long or self._narrow else .58
            self._text_width = int(card_width * fraction) - 24
        self._verse_font = QFont(family)
        self._verse_font.setPixelSize(size)
        self._verse_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -.01555 * size)
        metrics = QFontMetrics(self._verse_font)
        self._line_height = max(metrics.height(), round(1.333 * size))
        limit = max(2, min(5, 150 // self._line_height))
        self._lines = _wrapped_excerpt(self.body, metrics, self._text_width, limit).split("\n")
        self._text_height = 24 + self._line_height * len(self._lines) + (23 if self.reference else 0)
        # Match the dashboard's card height but keep very large passages bounded.
        target = max(172, 28 + 40 + self._text_height)
        if self.height() != target:
            self.setFixedHeight(target)

    def paintEvent(self, event: Any) -> None:
        if not self._sample:
            return
        _, _, color, theme, _, heading = self._sample
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(_palette_tokens()["well"]))
        painter.drawRoundedRect(self.rect(), 12, 12)
        card = QRectF(self.rect()).adjusted(22, 14, -22, -14)
        mask = QPainterPath()
        mask.addRoundedRect(card, 16, 16)
        painter.setClipPath(mask)
        contrast = theme["theme_name"] == "High Contrast"
        surface = QColor(theme["ui_surface_1" if contrast else "ui_reading"])
        painter.fillRect(card, surface)
        if not contrast:
            image = _reading_landscape()
            if not image.isNull():
                scale = max(card.width() / image.width(), card.height() / image.height())
                width, height = image.width() * scale, image.height() * scale
                target = QRectF(card.x() + (card.width() - width) / 2,
                                card.y() + (card.height() - height) * .356, width, height)
                painter.drawPixmap(target, image, QRectF(image.rect()))
                gradient = QLinearGradient(card.left(), 0, card.right(), 0)
                for position, alpha in ((0, 1), (.38, .97), (.6, .62), (.85, 0)):
                    shade = QColor(surface)
                    floor = .78 if self._long else .5 if self._narrow else 0
                    shade.setAlphaF(floor + alpha * (1 - floor))
                    gradient.setColorAt(position, shade)
                painter.fillRect(card, gradient)
        painter.setClipping(False)
        painter.setPen(QColor(theme["ui_border_default"]))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(mask)
        accent = theme["ui_accent"]
        x = int(card.x() + 24)
        width = self._text_width
        line_height = self._line_height
        metrics = QFontMetrics(self._verse_font)
        y = round(card.center().y() - self._text_height / 2)
        _asset_icon("book", 16, accent).paint(painter, x, y, 16, 16)
        painter.setPen(QColor(accent))
        painter.setFont(_ui_font(11, QFont.Weight.DemiBold, 1))
        painter.drawText(x + 24, y + 12, heading.upper())
        y += 23
        painter.setFont(self._verse_font)
        painter.setPen(QColor(color))
        for line in self._lines:
            painter.drawText(QRect(x, y, width, line_height), int(Qt.AlignmentFlag.AlignVCenter),
                             metrics.elidedText(line, Qt.TextElideMode.ElideRight, width))
            y += line_height
        if self.reference:
            painter.setFont(_ui_font(12))
            painter.setPen(QColor(theme["ui_text_secondary"]))
            reference = re.sub(r"\s*\(([A-Z0-9]{2,10})\)$", r"  ·  \1", self.reference)
            painter.drawText(x, y + 18, painter.fontMetrics().elidedText(reference, Qt.TextElideMode.ElideRight, width))
        painter.end()


class SelectChevron(QWidget):
    """Font-independent vector chevron overlaid on a native combo box."""

    def __init__(self, combo: QComboBox) -> None:
        super().__init__(combo)
        self.combo = combo
        self.setObjectName("SelectChevron")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        combo.installEventFilter(self)
        self._place()
        self.show()

    def _place(self) -> None:
        size = 16
        right = 10
        self.setGeometry(
            max(0, self.combo.width() - right - size),
            max(0, (self.combo.height() - size) // 2),
            size,
            size,
        )

    def eventFilter(self, watched: object, event: Any) -> bool:
        if watched is self.combo and event.type() in {
            getattr(QEvent.Type, "Resize", None),
            getattr(QEvent.Type, "Show", None),
            getattr(QEvent.Type, "FontChange", None),
            getattr(QEvent.Type, "PaletteChange", None),
            getattr(QEvent.Type, "StyleChange", None),
        }:
            self._place()
            self.update()
        return False

    def paintEvent(self, event: Any) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        _asset_icon("chevron-down", 16, _palette_tokens()["secondary"]).paint(painter, self.rect())


def _install_select_chevron(combo: QComboBox) -> None:
    if getattr(combo, "_hdo_select_chevron", None) is None:
        combo._hdo_select_chevron = SelectChevron(combo)


class SegmentButton(QPushButton):
    """One segment with radio-style arrow-key navigation."""

    def __init__(self, label: str, owner: "SegmentedControl") -> None:
        super().__init__(label, owner)
        self.owner = owner

    def keyPressEvent(self, event: Any) -> None:
        key = event.key()
        if key in {
            Qt.Key.Key_Left,
            Qt.Key.Key_Up,
            Qt.Key.Key_Right,
            Qt.Key.Key_Down,
        }:
            offset = -1 if key in {Qt.Key.Key_Left, Qt.Key.Key_Up} else 1
            self.owner.move_selection(self, offset)
            event.accept()
            return
        super().keyPressEvent(event)


class SegmentedControl(QWidget):
    """Native, keyboard-operable mutually exclusive choice group."""

    def __init__(
        self,
        options: List[tuple[str, str]],
        current: str,
        accessible_name: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.setAccessibleName(accessible_name)
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self._buttons: Dict[str, QPushButton] = {}
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setMaximumWidth(380)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(0)
        for option_index, (label, value) in enumerate(options):
            button = SegmentButton(label, self)
            button.setObjectName("SegmentButton")
            button.setCheckable(True)
            button.setProperty("hdoValue", value)
            button.setProperty("last", option_index == len(options) - 1)
            button.setAccessibleName("{}: {}".format(accessible_name, label))
            self.button_group.addButton(button)
            self._buttons[value] = button
            button.setMinimumHeight(28)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            layout.addWidget(button, 1)
        self.setValue(current)

    def set_option_width(self, width: int) -> None:
        for button in self._buttons.values():
            button.setMinimumWidth(max(1, int(width)))
        self.setMinimumWidth(
            min(300, (max(1, int(width)) * len(self._buttons)) + 2)
        )

    def value(self, fallback: str = "") -> str:
        checked = self.button_group.checkedButton()
        value = checked.property("hdoValue") if checked is not None else fallback
        return value if isinstance(value, str) else fallback

    def setValue(self, value: object) -> None:
        button = self._buttons.get(str(value))
        if button is None and self._buttons:
            button = next(iter(self._buttons.values()))
        if button is not None:
            button.setChecked(True)

    def connect_changed(self, callback: Callable[..., None]) -> None:
        self.button_group.buttonClicked.connect(callback)

    def move_selection(self, current: QPushButton, offset: int) -> None:
        buttons = list(self._buttons.values())
        if current not in buttons or not buttons:
            return
        index = buttons.index(current)
        for step in range(1, len(buttons) + 1):
            candidate = buttons[(index + (offset * step)) % len(buttons)]
            if candidate.isEnabled() and candidate.isVisible():
                candidate.setFocus(Qt.FocusReason.TabFocusReason)
                candidate.click()
                return


class ChoiceCardButton(SegmentButton):
    """A native checkable choice with a data-driven surface or palette sample."""

    def __init__(self, label: str, owner: "ChoiceCardGroup") -> None:
        super().__init__(label, owner)
        self.setObjectName("ChoiceCardButton")
        self.setProperty("palette", owner.palette_cards)
        self.colors: List[str] = []
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        height = 72 if self.owner.palette_cards else 110
        return QSize(max(134, self.fontMetrics().horizontalAdvance(self.text()) + 48), height)

    def minimumSizeHint(self) -> QSize:
        return QSize(122, self.sizeHint().height())

    def paintEvent(self, event: Any) -> None:
        tokens = _palette_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = self.isChecked()
        focus = self.hasFocus()
        background = "accent_soft" if selected else "hover" if self.underMouse() else "base"
        outline = "focus" if focus else "highlight" if selected or self.underMouse() else "border"
        painter.setBrush(QColor(tokens[background]))
        painter.setPen(QPen(QColor(tokens[outline]), 2 if selected or focus else 1))
        painter.drawRoundedRect(QRectF(.75, .75, self.width() - 1.5, self.height() - 1.5), 11, 11)
        palette = self.owner.palette_cards
        center_y = self.height() - 23 if not palette else 22
        painter.setFont(_ui_font(12 if palette else 13, QFont.Weight.DemiBold))
        painter.setPen(QColor(tokens["text"]))
        painter.drawText(QRect(13, center_y - 11, self.width() - 46, 22),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
        circle = QRect(self.width() - 26, center_y - 8, 15, 15)
        painter.setPen(QPen(QColor(tokens["highlight" if selected else "border_strong"]), 1))
        painter.setBrush(QColor(tokens["highlight" if selected else "base"]))
        painter.drawEllipse(circle)
        if selected:
            _asset_icon("check", 12, tokens["highlight_text"]).paint(painter, circle.adjusted(1, 1, -1, -1))
        painter.setPen(Qt.PenStyle.NoPen)
        if palette:
            count = len(self.colors)
            width = (self.width() - 26 - 3 * (count - 1)) / max(1, count)
            for i, color in enumerate(self.colors):
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(QRectF(13 + i * (width + 3), 43, width, 16), 3, 3)
        elif self.colors:
            background, *colors = self.colors
            painter.setBrush(QColor(background))
            painter.drawRoundedRect(13, 13, self.width() - 24, 56, 7, 7)
            icon_name = {"Sapphire Glass": "sapphire", "Graphite": "graphite", "Emerald": "emerald", "High Contrast": "contrast"}
            _asset_icon(icon_name[self.text()], 30).paint(painter, QRect(self.width() - 56, 26, 30, 30))
            painter.setBrush(QColor(colors[-1]))
            painter.drawRoundedRect(28, 26, 36, 3, 1, 1)
            count = max(3, min(12, (self.width() - 92) // 8))
            for row in range(3):
                for col in range(count):
                    level = (5, 4, 5, 4, 5, 1, 4, 3, 3, 1, 2, 5)[(col + (row * 3)) % 12]
                    painter.setBrush(QColor(colors[level]))
                    painter.drawRoundedRect(28 + col * 8, 32 + row * 9, 6, 6, 1, 1)


class ChoiceCardGroup(SegmentedControl):
    """One exclusive choice state, shared by mouse, keyboard, hydration and QA."""

    currentIndexChanged = pyqtSignal(int)

    def __init__(self, options: List[tuple[str, str]], current: str,
                 accessible_name: str, *, palette_cards: bool = False) -> None:
        QWidget.__init__(self)
        self.setObjectName("ChoiceCardGroup")
        self.setAccessibleName(accessible_name)
        self.palette_cards = palette_cards
        self.button_group = QButtonGroup(self)
        self.button_group.setExclusive(True)
        self._buttons: Dict[str, QPushButton] = {}
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.button_group.buttonClicked.connect(lambda _button: self.currentIndexChanged.emit(self.currentIndex()))
        for label, value in options:
            self.addItem(label, value)
        self.setValue(current)

    def clear(self) -> None:
        for button in self._buttons.values():
            self._grid.removeWidget(button)
            self.button_group.removeButton(button)
            button.hide()
            button.deleteLater()
        self._buttons.clear()
        self._layout_signature = None

    def addItem(self, label: str, value: str) -> None:
        button = ChoiceCardButton(label, self)
        button.setCheckable(True)
        button.setProperty("hdoValue", value)
        button.setAccessibleName("{}: {}".format(self.accessibleName(), label))
        self.button_group.addButton(button)
        self._buttons[value] = button
        self._reflow()

    def currentData(self) -> str:
        return self.value()

    def currentIndex(self) -> int:
        return self.findData(self.value())

    def findData(self, value: object) -> int:
        return list(self._buttons).index(str(value)) if str(value) in self._buttons else -1

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= index < len(self._buttons):
            self.setValue(list(self._buttons)[index])

    def setValue(self, value: object) -> None:
        previous = self.value()
        super().setValue(value)
        if self.value() != previous:
            self.currentIndexChanged.emit(self.currentIndex())

    def connect_changed(self, callback: Callable[..., None]) -> None:
        self.currentIndexChanged.connect(callback)

    def set_samples(self, samples: Mapping[str, List[str]]) -> None:
        for value, button in self._buttons.items():
            button.colors = list(samples.get(value, ()))
            button.update()
        self._reflow()

    def _reflow(self) -> None:
        buttons = list(self._buttons.values())
        minimum = max((button.sizeHint().width() for button in buttons), default=140)
        columns = 4 if self.width() >= minimum * 4 + 36 else 2 if self.width() >= minimum * 2 + 12 else 1
        signature = (columns, len(buttons))
        if getattr(self, "_layout_signature", None) == signature:
            return
        self._layout_signature = signature
        while self._grid.count():
            self._grid.takeAt(0)
        for index, button in enumerate(buttons):
            self._grid.addWidget(button, index // columns, index % columns)
        for column in range(4):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        self.updateGeometry()

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._reflow()


class SettingsSwitch(QPushButton):
    """Compact accessible switch with a visible positional knob."""

    def __init__(self, checked: bool, parent: Optional[QWidget] = None) -> None:
        super().__init__("", parent)
        self.setObjectName("SettingsSwitch")
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(lambda _state: self.update())

    def paintEvent(self, event: Any) -> None:
        del event
        tokens = _palette_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            track = QColor(tokens["alternate"])
            border = QColor(tokens["border"])
            knob = QColor(tokens["disabled"])
        else:
            track = QColor(tokens["highlight"] if self.isChecked() else tokens["border_strong"])
            border = track
            knob = QColor(tokens["highlight_text"] if self.isChecked() else tokens["text"])
        painter.setPen(QPen(border, 1.2))
        painter.setBrush(QBrush(track))
        painter.drawRoundedRect(4, 7, 35, 20, 10, 10)
        painter.setPen(QPen(Qt.PenStyle.NoPen))
        painter.setBrush(QBrush(knob))
        knob_x = 21 if self.isChecked() else 7
        painter.drawEllipse(knob_x, 10, 15, 15)
        if self.hasFocus():
            focus_pen = QPen(QColor(tokens["focus"]), FOCUS_RING_PX)
            painter.setPen(focus_pen)
            painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            painter.drawRoundedRect(2, 2, 40, 32, 7, 7)


class SettingsCard(QWidget):
    """A plain inset surface for event rows or the verse library."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("SettingsCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.setMinimumWidth(0)
        self.outer = QVBoxLayout(self)

    def add_widget(self, widget: QWidget) -> None:
        self.outer.addWidget(widget)


def _form_control(widget: QWidget) -> QWidget:
    """Mark a native field as the shared compact-control primitive."""
    widget.setProperty("hdoPrimitive", _settings_primitive("form-control"))
    widget.setProperty("hdoFocusRingWidth", FOCUS_RING_PX)
    widget.setProperty("hdoFocusRingOffset", FOCUS_RING_OFFSET_PX)
    if isinstance(widget, QComboBox):
        _install_select_chevron(widget)
    if isinstance(widget, (SettingsSwitch, SegmentButton)) or widget.objectName() in {
        "IconButton", "StepButton", "SuffixNumberEditor", "HeaderClose", "qt_spinbox_lineedit"
    }:
        return widget
    target = max(INTERACTION_TARGET_MIN_PX, widget.fontMetrics().lineSpacing() + 10)
    widget.setMinimumHeight(min(widget.maximumHeight(), target))
    return widget


def _row_target_height(view: QAbstractItemView) -> int:
    return max(INTERACTION_TARGET_MIN_PX, view.fontMetrics().lineSpacing() + 12)


class SettingsRowDelegate(QStyledItemDelegate):
    """Give managed rows a usable target and a deterministic focus ring."""

    def __init__(self, parent: QAbstractItemView) -> None:
        super().__init__(parent)
        self.setProperty("hdoRowTargetMin", INTERACTION_TARGET_MIN_PX)
        self.setProperty("hdoFocusRingWidth", FOCUS_RING_PX)
        self.setProperty("hdoFocusRingOffset", FOCUS_RING_OFFSET_PX)
        self.setProperty("hdoLastFocusPaintRow", -1)
        self.setProperty("hdoLastFocusPaintColumn", -1)

    def sizeHint(self, option: Any, index: Any) -> QSize:
        hint = super().sizeHint(option, index)
        target = max(
            INTERACTION_TARGET_MIN_PX,
            option.fontMetrics.lineSpacing() + 12,
        )
        return QSize(max(0, hint.width()), max(target, hint.height()))

    def paint(self, painter: Any, option: Any, index: Any) -> None:
        super().paint(painter, option, index)
        option_has_focus = bool(option.state & QStyle.StateFlag.State_HasFocus)
        view = self.parent()
        current_index = (
            view.currentIndex() if isinstance(view, QAbstractItemView) else None
        )
        # QListWidget may omit State_HasFocus from the delegate option even
        # while its view owns focus.  Match the complete model index so the
        # fallback never decorates another row or column.
        view_has_current_focus = bool(
            isinstance(view, QAbstractItemView)
            and view.hasFocus()
            and index.isValid()
            and current_index is not None
            and current_index.isValid()
            and index == current_index
        )
        if not (option_has_focus or view_has_current_focus):
            return
        self.setProperty("hdoLastFocusPaintRow", int(index.row()))
        self.setProperty("hdoLastFocusPaintColumn", int(index.column()))
        painter.save()
        focus_color = _editor_tokens(view)["focus"]
        pen = QPen(QColor(focus_color))
        pen.setWidth(FOCUS_RING_PX)
        painter.setPen(pen)
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        inset = FOCUS_RING_OFFSET_PX + ((FOCUS_RING_PX + 1) // 2)
        focus_rect = option.rect.adjusted(inset, inset, -inset, -inset)
        if focus_rect.isValid():
            painter.drawRoundedRect(focus_rect, 4.0, 4.0)
        painter.restore()


def _install_settings_row_delegate(view: QAbstractItemView) -> None:
    delegate = SettingsRowDelegate(view)
    view.setItemDelegate(delegate)
    view.setProperty("hdoRowTargetMin", INTERACTION_TARGET_MIN_PX)
    view.setProperty("hdoFocusRingWidth", FOCUS_RING_PX)
    view.setProperty("hdoFocusRingOffset", FOCUS_RING_OFFSET_PX)
    view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    if isinstance(view, QTreeWidget):
        view.setUniformRowHeights(True)


def _event_row_target_height(
    view: QAbstractItemView,
    row_widget: Optional[QWidget] = None,
) -> int:
    """Keep both event-row text lines visible as the application font grows."""

    title = (
        row_widget.findChild(QLabel, "EventRowTitle")
        if row_widget is not None
        else None
    )
    metadata = (
        row_widget.findChild(QLabel, "EventRowMeta")
        if row_widget is not None
        else None
    )
    title_height = (
        title.fontMetrics().lineSpacing()
        if title is not None
        else view.fontMetrics().lineSpacing()
    )
    metadata_height = (
        metadata.fontMetrics().lineSpacing()
        if metadata is not None
        else view.fontMetrics().lineSpacing()
    )
    return max(80, 2 * title_height + metadata_height + 22)


def _apply_view_row_targets(view: QAbstractItemView) -> None:
    if not isinstance(view.itemDelegate(), SettingsRowDelegate):
        return
    target = _row_target_height(view)
    view.setProperty("hdoRowTargetHeight", target)
    if isinstance(view, QListWidget):
        for row in range(view.count()):
            item = view.item(row)
            if item.data(SETTINGS_ROW_PRIMITIVE_ROLE) != "list-or-table-row":
                continue
            item.setData(SETTINGS_ROW_TARGET_ROLE, target)
            width = (
                view.fontMetrics().horizontalAdvance(item.text())
                + (2 * view.fontMetrics().lineSpacing())
            )
            row_widget = view.itemWidget(item)
            item_target = (
                max(56, (2 * view.fontMetrics().lineSpacing()) + 20)
                if row_widget is not None and row_widget.objectName() == "VerseRow"
                else target
            )
            item.setSizeHint(QSize(max(1, width), item_target))
    elif isinstance(view, QTreeWidget):
        pending = [
            view.topLevelItem(row)
            for row in range(view.topLevelItemCount())
        ]
        while pending:
            item = pending.pop()
            if item.data(0, SETTINGS_ROW_PRIMITIVE_ROLE) == "list-or-table-row":
                item.setData(0, SETTINGS_ROW_TARGET_ROLE, target)
                row_widget = view.itemWidget(item, 0)
                item_target = (
                    _event_row_target_height(view, row_widget)
                    if row_widget is not None and row_widget.objectName() == "EventRow"
                    else target
                )
                if row_widget is not None and row_widget.objectName() == "EventRow":
                    row_widget.setFixedHeight(item_target)
                for column in range(view.columnCount()):
                    width = (
                        view.fontMetrics().horizontalAdvance(item.text(column))
                        + (2 * view.fontMetrics().lineSpacing())
                    )
                    item.setSizeHint(column, QSize(max(1, width), item_target))
            pending.extend(
                item.child(row) for row in range(item.childCount())
            )
    view.doItemsLayout()


def _apply_item_row_targets(root: QWidget) -> None:
    """Refresh explicit item hints after a live application-font change."""

    for view in root.findChildren(QAbstractItemView):
        _apply_view_row_targets(view)


def _apply_control_targets(root: QWidget) -> None:
    """Recompute usable targets after application-font or theme changes."""
    control_types = (QPushButton, QCheckBox, QLineEdit, QComboBox, QSpinBox, QDateEdit, QSlider)
    for widget in root.findChildren(QWidget):
        if isinstance(widget, control_types):
            _form_control(widget)
    _apply_item_row_targets(root)


def _set_accessibility(widget: QWidget, name: str, description: str = "") -> None:
    _form_control(widget)
    widget.setAccessibleName(name)
    if description:
        widget.setAccessibleDescription(description)


class DashboardMark(QWidget):
    """The dashboard identity uses the same six steps as the calendar."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(32, 32)

    def paintEvent(self, _event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        scale = PRESETS["Sapphire Glass"]["dark"]
        for index, level in enumerate((2, 4, 5, 3, 5, 2, 1, 3, 4)):
            painter.setBrush(QColor(scale[f"heat_complete_{level}"]))
            painter.drawRoundedRect((index % 3) * 12, (index // 3) * 12, 8, 8, 2, 2)


def _row_label(text: str, role: str = "FieldTitle") -> QLabel:
    label = QLabel(text)
    label.setObjectName(role)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setMinimumWidth(0)
    return label


def _rule() -> QFrame:
    divider = QFrame()
    divider.setObjectName("InsetDivider")
    divider.setFixedHeight(1)
    return divider


def _field_row(title: str, control: QWidget, help_text: str = "", height: int = 60) -> QWidget:
    row = QWidget()
    row.setObjectName("SettingsRow")
    row.setMinimumHeight(height)
    row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 7, 0, 7)
    layout.setSpacing(12)
    copy = QVBoxLayout()
    copy.setAlignment(Qt.AlignmentFlag.AlignVCenter)
    copy.setSpacing(3)
    label = _row_label(title)
    label.setBuddy(control)
    copy.addWidget(label)
    row.title = label
    if help_text:
        row.help_label = _row_label(help_text, "FieldHelp")
        copy.addWidget(row.help_label)
    layout.addLayout(copy, 1)
    layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    if not control.accessibleName():
        control.setAccessibleName(title)
    if help_text and not control.accessibleDescription():
        control.setAccessibleDescription(help_text)
    return row


class PreferenceGroup(QWidget):
    """Keep related controls in one inset panel with a single external heading."""

    def __init__(self, title: str = "") -> None:
        super().__init__()
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.outer.setSpacing(10)
        if title:
            self.heading = _row_label(title, "CardTitle")
            self.heading.setMinimumHeight(22)
            self.outer.addWidget(self.heading)
        self.panel = QWidget()
        self.panel.setObjectName("SettingsCard")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.body = QVBoxLayout(self.panel)
        self.body.setContentsMargins(19, 1, 17, 1)
        self.body.setSpacing(0)
        self.outer.addWidget(self.panel)

    def add_widget(self, widget: QWidget, *, divider: bool = True) -> None:
        if self.body.count() and divider:
            widget.divider = _rule()
            self.body.addWidget(widget.divider)
        self.body.addWidget(widget)

    def field(self, title: str, control: QWidget, help_text: str = "", height: int = 60) -> QWidget:
        row = _field_row(title, control, help_text, height)
        self.add_widget(row)
        return row


def _titled(title: str, widget: QWidget) -> QWidget:
    group = QWidget()
    group.setMinimumWidth(0)
    group.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
    layout = QVBoxLayout(group)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(10)
    heading = _row_label(title, "CardTitle")
    heading.setMinimumHeight(22)
    layout.addWidget(heading)
    layout.addWidget(widget)
    return group


def _step_button(name: str, action: Callable[[], None]) -> QPushButton:
    button = QPushButton()
    button.setObjectName("StepButton")
    button.setFixedSize(30, 30)
    button.setAutoRepeat(True)
    button.setAutoDefault(False)
    button.setAccessibleName("Increase" if name == "plus" else "Decrease")
    _button_icon(button, name)
    button.clicked.connect(action)
    return button


class SectionDelegate(QStyledItemDelegate):
    _icons = {
        "dashboard": "dashboard", "appearance": "palette", "calendar": "calendar-nav",
        "events": "calendar-clock", "bible_verse": "book-nav", "about_support": "info",
    }

    def paint(self, painter: QPainter, option: Any, index: Any) -> None:
        tokens = _palette_tokens()
        active = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focus = bool(option.state & QStyle.StateFlag.State_HasFocus)
        rect = option.rect.adjusted(0, 2, 0, -3)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(tokens["accent_soft" if active else "hover"]) if active or hovered else Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(tokens["focus"]), 1) if focus and self.parent().hasFocus() else Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect.adjusted(1, 0, -1, 0), 8, 8)
        name = self._icons[index.data(Qt.ItemDataRole.UserRole)]
        ink = tokens["highlight" if active else "secondary"]
        _asset_icon(name + ("-active" if active else ""), 18, ink).paint(
            painter, QRect(rect.x() + 12, rect.y() + (rect.height() - 18) // 2, 18, 18)
        )
        painter.setFont(_ui_font(13, QFont.Weight.DemiBold if active else QFont.Weight.Medium))
        painter.setPen(QColor(ink))
        painter.drawText(rect.adjusted(41, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         index.data(Qt.ItemDataRole.DisplayRole))
        painter.restore()


class CalendarSample(QWidget):
    """Preview one actual week, respecting week start, theme and indicator visibility."""

    def __init__(self, owner: Any) -> None:
        super().__init__()
        self.owner = owner
        self.setMinimumHeight(120)
        self.setAccessibleName("Calendar preview")

    def paintEvent(self, _event: Any) -> None:
        tokens = _palette_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.rect().adjusted(1, 1, -1, -1)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0, QColor(tokens["accent_soft"]))
        gradient.setColorAt(1, QColor(tokens["base"]))
        painter.setPen(QPen(QColor(tokens["border_strong"]), 1))
        painter.setBrush(gradient)
        painter.drawRoundedRect(area, 12, 12)
        forecast = self.owner.forecast_days.value()
        snapshot = getattr(self.owner.controller, "snapshot", None)
        facts = snapshot.facts if snapshot is not None else None
        today = QDate.fromString(facts.scheduling_date, "yyyy-MM-dd") if facts else QDate()
        if not today.isValid():
            today = QDate.currentDate()

        def due_on(day: QDate) -> Optional[int]:
            if not facts or not 0 <= today.daysTo(day) < forecast:
                return None
            entry = facts.days.get(day.toString("yyyy-MM-dd"))
            if entry is None or not entry.reviews_due.is_available:
                return None
            return entry.reviews_due.value

        sample = today.addDays(min(17, max(0, forecast - 1)))
        due = due_on(sample)
        caption = "Due counts on hover" if forecast else "Forecast off"
        if due is not None:
            caption = f"{due:,} review{'s' if due != 1 else ''} due"
        start_day = int(self.owner.week_start.value("0")) + 1
        start = sample.addDays(-((sample.dayOfWeek() - start_day) % 7))
        selected = sample.dayOfWeek() - start_day
        x = 22
        painter.setPen(QColor(tokens["highlight"]))
        painter.setFont(_ui_font(11, QFont.Weight.DemiBold, 1))
        painter.drawText(x, 37, sample.toString("MMMM yyyy").upper())
        painter.setPen(QColor(tokens["text"]))
        painter.setFont(_ui_font(17, QFont.Weight.DemiBold, -.4))
        painter.drawText(x, 64, sample.toString("dddd, MMM d"))
        painter.setPen(QColor(tokens["secondary"]))
        painter.setFont(_ui_font(13))
        painter.drawText(x, 89, caption)
        gap = min(64, (self.width() - 215) / 7)
        if gap < 31:
            return
        for i in range(7):
            day = start.addDays(i)
            cx = round(self.width() - 12 - gap * (6.5 - i))
            box = QRect(cx - min(20, int(gap * .43)), 51, min(40, int(gap * .43) * 2), 38)
            active = i == selected % 7
            painter.setPen(QColor(tokens["secondary"]))
            painter.setFont(_ui_font(11))
            painter.drawText(QRect(cx - 22, 21, 44, 20), Qt.AlignmentFlag.AlignCenter, day.toString("ddd"))
            painter.setPen(QPen(QColor(tokens["highlight"])) if active else Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["accent_soft" if active else "window"]))
            painter.drawRoundedRect(box, 8, 8)
            painter.setPen(QColor(tokens["highlight" if active else "text" if day.month() == sample.month() else "secondary"]))
            painter.setFont(_ui_font(13, QFont.Weight.DemiBold))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, day.toString("d"))
            if self.owner.show_forecast.isChecked() and day > today and due_on(day):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(tokens["highlight"]))
                painter.drawRoundedRect(QRect(cx - 7, 81, 14, 3), 1, 1)


class SettingsSidebar(QListWidget):
    """Stable desktop rail; compact navigation takes over before wrapping."""

    _ITEM_HORIZONTAL_INSET = 24
    _ITEM_VERTICAL_INSET = 12

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("hdoPrimitive", _settings_primitive("settings-sidebar"))
        self.setObjectName("SettingsNav")
        self.setItemDelegate(SectionDelegate(self))
        self.setMouseTracking(True)
        self.setAccessibleName("Settings sections")
        self.setAccessibleDescription("Choose a Home Screen Dashboard settings section")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrap(False)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.setUniformItemSizes(False)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def refresh_item_sizes(self) -> None:
        """Keep one consistent row height without wrapping or elision."""
        metrics = self.fontMetrics()
        for row in range(self.count()):
            item = self.item(row)
            if item is None:
                continue
            item.setSizeHint(
                QSize(0, max(45, metrics.lineSpacing() + self._ITEM_VERTICAL_INSET))
            )

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.refresh_item_sizes()

    def measured_width(self) -> int:
        return SETTINGS_SIDEBAR_WIDTH

    def labels_fit(self) -> bool:
        available = max(1, self.width() - self._ITEM_HORIZONTAL_INSET)
        metrics = self.fontMetrics()
        return all(
            metrics.horizontalAdvance(self.item(row).text()) <= available
            for row in range(self.count())
            if self.item(row) is not None
        )


def _view_tabs(name: str, *labels: str) -> QTabBar:
    tabs = QTabBar()
    tabs.setObjectName("ViewTabs")
    tabs.setAccessibleName(name)
    tabs.setDrawBase(False)
    tabs.setUsesScrollButtons(False)
    tabs.setElideMode(Qt.TextElideMode.ElideNone)
    tabs.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    for label in labels:
        tabs.addTab(label)
    return tabs


class EventMonthSample(QWidget):
    """Small decorative calendar for the empty events view."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(168, 110)
        self.setAccessibleName("Calendar event marker")

    def paintEvent(self, event: Any) -> None:
        tokens = _palette_tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(tokens["border_strong"]))
        painter.setBrush(QColor(tokens["window"]))
        painter.drawRoundedRect(QRectF(.5, .5, 167, 109), 11, 11)
        painter.setFont(_ui_font(11, QFont.Weight.DemiBold, 1))
        painter.setPen(QColor(tokens["highlight"]))
        painter.drawText(16, 27, QDate.currentDate().toString("MMM yyyy").upper())
        _asset_icon("event-month", 16, tokens["highlight"]).paint(painter, 136, 15, 16, 16)
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(21):
            painter.setBrush(QColor(tokens["accent_soft"] if index == 11 else tokens["segment"]))
            painter.drawRoundedRect(17 + 20 * (index % 7), 44 + 19 * (index // 7), 14, 14, 3, 3)
        painter.translate(104, 70)
        painter.rotate(45)
        painter.fillRect(-3, -3, 6, 6, QColor(tokens["warning"]))
        painter.end()


def _order_dialog_buttons(buttons: QDialogButtonBox) -> None:
    layout = buttons.layout()
    layout.setSpacing(10)
    save = buttons.button(QDialogButtonBox.StandardButton.Save)
    cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
    if save and cancel and layout.indexOf(save) < layout.indexOf(cancel):
        layout.setDirection(QBoxLayout.Direction.RightToLeft)


class SettingsStatusIndicator(QWidget):
    """Small animated saving spinner and vector state indicator."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self._state = ""
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._advance)

    def set_state(self, state: str) -> None:
        self._state = str(state)
        if self._state == "saving":
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _advance(self) -> None:
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, event: Any) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self._state == "saving":
            pen = QPen(QColor(_palette_tokens()["highlight"]))
            pen.setWidthF(2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            painter.drawArc(
                self.rect().adjusted(3, 3, -3, -3),
                self._angle * 16,
                270 * 16,
            )
            return
        icon_kind = {
            "dirty": "warning",
            "validation-error": "error",
            "saved": "success",
            "discarded": "success",
        }.get(self._state, "")
        if icon_kind:
            _settings_vector_icon(icon_kind).paint(painter, self.rect())


def _open_donation_page() -> None:
    QDesktopServices.openUrl(QUrl(DONATE_URL))


class SettingsFooter(QWidget):
    """Sticky action-local feedback footer; it never overlays page content."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("hdoPrimitive", _settings_primitive("settings-footer"))
        self.setObjectName("ActionBar")
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(32, 16, 32, 16)
        self.outer.setSpacing(8)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.error_panel = QWidget(self)
        self.error_panel.setObjectName("SaveErrorPanel")
        error_layout = QGridLayout(self.error_panel)
        error_layout.setContentsMargins(16, 12, 16, 12)
        error_layout.setHorizontalSpacing(8)
        error_layout.setVerticalSpacing(4)
        self.error_label = QLabel("")
        self.error_label.setObjectName("InlineSaveError")
        self.error_label.setWordWrap(True)
        self.error_label.setProperty("hdoLiveRegion", "assertive")
        self.details_button = QPushButton("View details")
        self.details_button.setObjectName("LinkButton")
        self.copy_error_button = QPushButton("Copy error")
        self.copy_error_button.setObjectName("LinkButton")
        self.copy_error_button.setIcon(_settings_vector_icon("copy"))
        self.details_text = QLabel("")
        self.details_text.setObjectName("FieldHelp")
        self.details_text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.details_text.setWordWrap(True)
        self.details_text.hide()
        self._details_callback: Optional[Callable[[], None]] = None
        self.details_button.clicked.connect(self._show_details)
        self.copy_error_button.clicked.connect(self._copy_error)
        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.timeout.connect(self._reset_copy_error_label)
        error_layout.addWidget(self.error_label, 0, 0, 1, 3)
        error_layout.addWidget(self.details_button, 1, 0, Qt.AlignmentFlag.AlignLeft)
        error_layout.addWidget(self.copy_error_button, 1, 1, Qt.AlignmentFlag.AlignLeft)
        error_layout.setColumnStretch(0, 1)
        self.error_panel.hide()
        self.grid = QGridLayout()
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(6)
        self.status_label = QLabel("")
        self.status_label.setObjectName("FooterStatus")
        self.status_label.setAccessibleName("Settings save status")
        self.status_label.setProperty("hdoLiveRegion", "polite")
        self.status_action = QPushButton("")
        self.status_action.setObjectName("FooterStatusAction")
        self.status_action.setAccessibleName("Go to first invalid setting")
        self.status_action.setAccessibleDescription(
            "Activate to move to the first setting that must be corrected."
        )
        self.status_action.setProperty("hdoLiveRegion", "polite")
        self.status_action.hide()
        self._validation_callback: Optional[Callable[[], None]] = None
        self.status_action.clicked.connect(self._activate_validation_status)
        self.status_icon = SettingsStatusIndicator(self)
        self.status_container = QWidget(self)
        status_layout = QHBoxLayout(self.status_container)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setSpacing(6)
        status_layout.addWidget(self.status_icon)
        status_layout.addWidget(self.status_label)
        status_layout.addWidget(self.status_action)
        self.status_container.hide()
        self.left_actions = QHBoxLayout()
        self.left_actions.setContentsMargins(0, 0, 0, 0)
        self.left_actions.setSpacing(8)
        self.left_container = QWidget(self)
        self.left_container.setLayout(self.left_actions)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.grid.addWidget(self.left_container, 0, 0)
        self.grid.addWidget(self.status_container, 0, 1, Qt.AlignmentFlag.AlignLeft)
        self.grid.addWidget(self.buttons, 0, 2, Qt.AlignmentFlag.AlignRight)
        self.grid.setColumnStretch(1, 1)
        _order_dialog_buttons(self.buttons)
        self.outer.addLayout(self.grid)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(SETTINGS_FOOTER_MIN_HEIGHT)
        self._compact = False

    def inline_width_hint(self) -> int:
        margins = self.grid.contentsMargins()
        return margins.left() + margins.right() + self.buttons.sizeHint().width()

    def add_left_widget(self, widget: QWidget, stretch: int = 0) -> None:
        self.left_actions.addWidget(widget, stretch)

    def set_compact(self, compact: bool) -> None:
        compact = bool(compact)
        if self._compact == compact:
            return
        self._compact = compact
        # The supported 860 px minimum fits the stable single-row action bar.
        # Compact navigation must not make footer geometry jump to two rows.

    def set_details_callback(self, callback: Callable[[], None]) -> None:
        self._details_callback = callback

    def set_validation_callback(self, callback: Callable[[], None]) -> None:
        self._validation_callback = callback

    def _activate_validation_status(self) -> None:
        if self._validation_callback is not None:
            self._validation_callback()

    def _show_details(self) -> None:
        if self._details_callback is not None:
            self._details_callback()

    def _copy_error(self) -> None:
        details = self.details_text.text().strip()
        if details:
            QApplication.clipboard().setText(details)
            self.copy_error_button.setText("Copied")
            self._copy_reset_timer.start(2000)

    def _reset_copy_error_label(self) -> None:
        self.copy_error_button.setText("Copy error")

    def set_error(self, message: str = "", details: str = "") -> None:
        self.error_label.setText(message)
        self.details_text.setText(details)
        self.details_button.setVisible(bool(details))
        self.copy_error_button.setVisible(bool(details))
        self.error_panel.setVisible(bool(message))
        self.status_container.setVisible(
            bool(self.status_label.text()) and not bool(message)
        )

    def set_status(self, state: str, text: str) -> None:
        self.status_icon.set_state(state)
        self.status_label.setText(text)
        validation_action = bool(
            text and state == "validation-error" and self._validation_callback
        )
        self.status_label.setVisible(bool(text) and not validation_action)
        self.status_action.setText(text)
        self.status_action.setVisible(validation_action)
        self.status_container.setVisible(bool(text) and self.error_panel.isHidden())


class SettingsFooterShell(QWidget):
    """Report final footer-shell geometry without installing dialog filters."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._geometry_callback: Optional[Callable[[], None]] = None

    def set_geometry_callback(self, callback: Callable[[], None]) -> None:
        self._geometry_callback = callback

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._geometry_callback is not None:
            self._geometry_callback()


class SettingsTableRow(QTreeWidgetItem):
    """Shared safe-text table row with a stable, non-visible identity."""

    def __init__(
        self,
        values: List[str],
        identity: object = None,
        tooltips: Optional[List[str]] = None,
    ) -> None:
        super().__init__([str(value) for value in values])
        application = QApplication.instance()
        metrics = QFontMetrics(application.font()) if application is not None else None
        target = max(
            INTERACTION_TARGET_MIN_PX,
            metrics.lineSpacing() + 12 if metrics is not None else 0,
        )
        self.setData(0, SETTINGS_ROW_PRIMITIVE_ROLE, _settings_primitive("list-or-table-row"))
        self.setData(0, SETTINGS_ROW_TARGET_ROLE, target)
        self.setData(0, SETTINGS_ROW_FOCUS_RING_ROLE, FOCUS_RING_PX)
        self.setData(0, SETTINGS_ROW_FOCUS_OFFSET_ROLE, FOCUS_RING_OFFSET_PX)
        for column, value in enumerate(values):
            width = (
                metrics.horizontalAdvance(str(value)) + (2 * metrics.lineSpacing())
                if metrics is not None
                else 1
            )
            self.setSizeHint(column, QSize(max(1, width), target))
        if identity is not None:
            self.setData(0, Qt.ItemDataRole.UserRole, identity)
        for column, tooltip in enumerate(tooltips or []):
            if tooltip:
                self.setToolTip(column, tooltip)


class EventRowWidget(QWidget):
    """Readable date tile and direct edit and archive actions."""

    def __init__(
        self,
        tree: QTreeWidget,
        item: QTreeWidgetItem,
        event: Mapping[str, Any],
        status: str,
        action: Callable[[str], None],
    ) -> None:
        super().__init__(tree)
        self.setObjectName("EventRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        date = QDate.fromString(event["date"], "yyyy-MM-dd")
        title = str(event["name"])
        archived = bool(event.get("archived"))
        self.setAccessibleName(title)
        self._tree = tree
        self._item = item
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(14)
        tile = QWidget()
        tile.setObjectName("EventTile")
        tile.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        tile.setMinimumSize(54, 58)
        tile_layout = QVBoxLayout(tile)
        tile_layout.setContentsMargins(6, 5, 6, 5)
        tile_layout.setSpacing(0)
        tile_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label in (_row_label(date.toString("ddd").upper(), "Weekday"), _row_label(date.toString("d"), "MonthDay")):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(False)
            tile_layout.addWidget(label)
        layout.addWidget(tile, 0, Qt.AlignmentFlag.AlignVCenter)

        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(4)
        copy.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.title = _row_label(title, "EventRowTitle")
        self.title.setToolTip(html_module.escape(title))
        self.title.setMaximumHeight(2 * _ui_font(15).pixelSize() + 12)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        metadata = QLocale.system().toString(date, "dddd, MMMM d, yyyy")
        if status:
            metadata += "  ·  " + status
        self.metadata = _row_label(metadata, "EventRowMeta")
        self.metadata.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        copy.addWidget(self.title)
        copy.addWidget(self.metadata)
        layout.addLayout(copy, 1)
        self.primary = QPushButton("Restore" if archived else "Edit event")
        _button_icon(self.primary, "discard" if archived else "edit", "text")
        self.primary.setAccessibleName(f"{self.primary.text()} {title}")
        self.primary.clicked.connect(lambda: action("archive" if archived else "edit"))
        layout.addWidget(self.primary)
        if archived:
            self.secondary = QPushButton("Delete")
            self.secondary.setAccessibleName(f"Delete {title} permanently")
            self.secondary.clicked.connect(lambda: action("delete"))
        else:
            self.secondary = _icon_button("archive", f"Archive {title}")
            self.secondary.setObjectName("HeaderClose")
            self.secondary.clicked.connect(lambda: action("archive"))
            # Keep direct deletion available from the row's context menu.
            delete = QAction("Delete event", self)
            delete.triggered.connect(lambda: action("delete"))
            self.addAction(delete)
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        layout.addWidget(self.secondary)
        _apply_role_fonts(self)

    def mousePressEvent(self, event: Any) -> None:
        self._tree.setCurrentItem(self._item)
        super().mousePressEvent(event)


class VerseLibraryModel(QAbstractListModel):
    """Complete filtered verse model; rendering never truncates the library."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._quotes: List[str] = []
        self._rows: List[tuple[int, str, str]] = []
        self._entries: List[tuple[int, str, str, str]] = []
        self._filter = ""
        self._current_source_index: Optional[int] = None
        self._pending_source_index: Optional[int] = None

    def set_source(
        self,
        quotes: List[str],
        filter_text: str = "",
        current: str = "",
        pending: str = "",
        pending_source_index: Optional[int] = None,
    ) -> None:
        self.beginResetModel()
        if self._quotes != quotes:
            self._quotes = list(quotes)
            self._entries.clear()
            for position, quote in enumerate(quotes):
                excerpt, reference = _plain_verse(quote)
                reference = reference or "Custom verse"
                self._entries.append((position, reference, excerpt, f"{reference} {excerpt}".casefold()))
        self._filter = str(filter_text or "").strip().casefold()
        self._current_source_index = next(
            (
                source_index
                for source_index, quote in enumerate(self._quotes)
                if quote == current
            ),
            None,
        )
        self._pending_source_index = None
        if pending:
            if (
                pending_source_index is not None
                and 0 <= pending_source_index < len(self._quotes)
                and self._quotes[pending_source_index] == pending
            ):
                self._pending_source_index = pending_source_index
            else:
                self._pending_source_index = next(
                    (
                        source_index
                        for source_index, quote in enumerate(self._quotes)
                        if quote == pending
                    ),
                    None,
                )
        self._rows = [
            (number, reference, excerpt)
            for number, reference, excerpt, searchable in self._entries
            if not self._filter or self._filter in searchable
        ]
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def data(self, index: QModelIndex, role: int = int(Qt.ItemDataRole.DisplayRole)) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        source_index, reference, excerpt = self._rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return "{} — {}".format(reference, excerpt)
        if role == Qt.ItemDataRole.ToolTipRole:
            return html_module.escape("{}\n{}".format(reference, excerpt))
        if role == VERSE_SOURCE_INDEX_ROLE:
            return source_index
        if role == VERSE_REFERENCE_ROLE:
            return reference
        if role == VERSE_EXCERPT_ROLE:
            return excerpt
        if role == VERSE_CURRENT_ROLE:
            return (
                self._pending_source_index is None
                and source_index == self._current_source_index
            )
        if role == VERSE_PENDING_ROLE:
            return source_index == self._pending_source_index
        return None

    def source_index(self, index: QModelIndex) -> Optional[int]:
        value = self.data(index, VERSE_SOURCE_INDEX_ROLE)
        return int(value) if isinstance(value, int) else None

    def model_index_for_source(self, source_index: object) -> QModelIndex:
        try:
            target = int(source_index)
        except (TypeError, ValueError):
            return QModelIndex()
        for row, (candidate, _reference, _excerpt) in enumerate(self._rows):
            if candidate == target:
                return self.index(row, 0)
        return QModelIndex()

    @property
    def matching_count(self) -> int:
        return len(self._rows)


def _wrapped_excerpt(text: str, metrics: QFontMetrics, width: int, limit: int = 2) -> str:
    """Wrap plain text and elide only the final visible line."""

    words = str(text or "").split()
    if not words:
        return ""
    lines: List[str] = []
    remaining = words
    for _line in range(limit):
        current: List[str] = []
        while remaining:
            candidate = " ".join(current + [remaining[0]])
            if current and metrics.horizontalAdvance(candidate) > width:
                break
            current.append(remaining.pop(0))
        lines.append(" ".join(current))
        if not remaining:
            break
    if remaining and lines:
        lines[-1] = metrics.elidedText(
            "{} {}".format(lines[-1], " ".join(remaining)).strip(),
            Qt.TextElideMode.ElideRight,
            max(1, width),
        )
    return "\n".join(lines)


class VerseLibraryDelegate(QStyledItemDelegate):
    """Draw just the visible verses, with a larger reading view for one result."""

    def sizeHint(self, option: Any, index: QModelIndex) -> QSize:
        single = index.model().rowCount() == 1
        return QSize(1, max(125 if single else 81, option.fontMetrics.lineSpacing() * 3 + 29))

    def paint(self, painter: QPainter, option: Any, index: QModelIndex) -> None:
        painter.save()
        view = self.parent()
        tokens = getattr(view.window(), "_hdo_theme_tokens", _palette_tokens())
        rect = option.rect
        single = index.model().rowCount() == 1
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        painter.fillRect(rect, QColor(tokens["accent_soft"] if selected and not single else tokens["base"]))
        if selected and view.hasFocus():
            painter.fillRect(rect.left(), rect.top(), 3, rect.height(), QColor(tokens["highlight"]))
        if not single:
            painter.setPen(QPen(QColor(tokens["border"]), 1))
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())

        label = str(index.data(VERSE_REFERENCE_ROLE) or "Custom verse")
        pending = index.data(VERSE_PENDING_ROLE)
        badge = "Pending save" if pending else ("Current" if index.data(VERSE_CURRENT_ROLE) else "")
        x, y = rect.left() + 16, rect.top() + (17 if single else 9)
        width = max(1, rect.width() - 68)
        font = _ui_font(17 if single else 14, QFont.Weight.DemiBold, -.25)
        painter.setFont(font)
        heading_height = max(20, painter.fontMetrics().height())
        _asset_icon("book-library", 18, tokens["highlight"]).paint(painter, x, y + (heading_height - 18) // 2, 18, 18)
        badge_font = _ui_font(11, QFont.Weight.DemiBold)
        badge_width = QFontMetrics(badge_font).horizontalAdvance(badge) + 18 if badge else 0
        label = painter.fontMetrics().elidedText(label, Qt.TextElideMode.ElideRight, max(1, width - badge_width - 44))
        painter.setPen(QColor(tokens["text"]))
        painter.drawText(QRect(x + 28, y, width - 28, heading_height), int(Qt.AlignmentFlag.AlignVCenter), label)
        if badge:
            pill = QRect(x + 40 + painter.fontMetrics().horizontalAdvance(label), y, badge_width, heading_height)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tokens["segment"] if selected and not single else tokens["accent_soft"]))
            painter.drawRoundedRect(pill, 6, 6)
            painter.setPen(QColor(tokens["highlight"]))
            painter.setFont(badge_font)
            painter.drawText(pill, int(Qt.AlignmentFlag.AlignCenter), badge)
        y += heading_height + (12 if single else 5)
        excerpt = str(index.data(VERSE_EXCERPT_ROLE) or "")
        if single:
            font = QFont("Source Serif 4")
            font.setPixelSize(20)
        else:
            font = _ui_font(13, QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(tokens["text"] if single else tokens["secondary"]))
        painter.drawText(QRect(x, y, width, rect.bottom() - y - 2),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop),
                         _wrapped_excerpt(excerpt, painter.fontMetrics(), width))
        icon = _settings_vector_icon("ellipsis")
        icon.paint(painter, rect.right() - 31, rect.center().y() - 8, 16, 16)
        painter.restore()


class VerseLibraryView(QListView):
    """Virtualized list with a real 32 px trailing action target per row."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("VerseLibraryView")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setItemDelegate(VerseLibraryDelegate(self))
        self.setUniformItemSizes(True)
        self.setMinimumHeight(68)
        self.setMaximumHeight(16777215)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._menu_callback: Optional[Callable[[QModelIndex, QPoint], None]] = None

    def sizeHint(self) -> QSize:
        # QScrollArea uses height-for-width hints as a minimum. QListView's
        # default 192 px hint would push the Library actions below the viewport.
        return QSize(super().sizeHint().width(), self.minimumHeight())

    def set_menu_callback(
        self,
        callback: Callable[[QModelIndex, QPoint], None],
    ) -> None:
        self._menu_callback = callback

    def mousePressEvent(self, event: Any) -> None:
        point = event.position().toPoint() if hasattr(event, "position") else event.pos()
        index = self.indexAt(point)
        if index.isValid() and point.x() >= self.viewport().width() - 44:
            self.setCurrentIndex(index)
            if self._menu_callback is not None:
                self._menu_callback(index, self.viewport().mapToGlobal(point))
            event.accept()
            return
        super().mousePressEvent(event)


class ContextualActionGroup(QWidget):
    """Reusable content-sized action row in the canonical Settings tree."""

    def __init__(
        self,
        direction: QBoxLayout.Direction = QBoxLayout.Direction.LeftToRight,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ContextualActionGroup")
        self.setMinimumWidth(0)
        self.setProperty(
            "hdoPrimitive",
            _settings_primitive("contextual-action-group"),
        )
        self.box = QBoxLayout(direction, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)

    def add_widget(self, widget: QWidget, stretch: int = 0) -> None:
        self.box.addWidget(widget, stretch)

    def add_stretch(self) -> None:
        self.box.addStretch()

class SettingsEditorDialog(QDialog):
    """Shared themed, contained editor shell for Settings-owned modals."""

    def __init__(self, parent: QWidget, window_title: str, heading: str) -> None:
        super().__init__(parent)
        self.setObjectName("HomeDashboardEditor")
        self.setFont(_ui_font(13))
        self.setProperty("hdoPrimitive", _settings_primitive("editor-dialog"))
        self._style_factory = lambda: _editor_style(_editor_tokens(parent))
        self.setStyleSheet(self._style_factory())
        _install_palette_watcher(self, self._style_factory)
        self.setWindowTitle(window_title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setSizeGripEnabled(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.header = QWidget(self)
        self.header.setObjectName("EditorHeader")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(24, 20, 20, 8)
        title = QLabel(heading or window_title, self.header)
        title.setObjectName("EditorTitle")
        title.setWordWrap(True)
        header_layout.addWidget(title, 1)
        close = _icon_button("close-editor", f"Cancel {window_title.lower()}", self.header)
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        header_layout.addWidget(close)
        root.addWidget(self.header)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("EditorScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = QWidget(self.scroll)
        self.body.setObjectName("EditorBody")
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.body_layout.setContentsMargins(24, 12, 24, 20)
        self.body_layout.setSpacing(12)
        self.scroll.setWidget(self.body)
        root.addWidget(self.scroll, 1)

        self.footer = QWidget(self)
        self.footer.setObjectName("EditorFooter")
        self.footer.setFixedHeight(SETTINGS_FOOTER_MIN_HEIGHT)
        self.footer_layout = QHBoxLayout(self.footer)
        self.footer_layout.setContentsMargins(24, 8, 24, 8)
        self.footer_layout.setSpacing(8)
        self.footer_layout.addStretch()
        root.addWidget(self.footer)
        _apply_role_fonts(self)

    def set_footer_buttons(self, buttons: QDialogButtonBox) -> None:
        _order_dialog_buttons(buttons)
        self.footer_layout.addWidget(buttons)

    def add_footer_action(self, button: QPushButton) -> None:
        self.footer_layout.insertWidget(0, button)

    def exec_window_modal(self) -> QDialog.DialogCode:
        """Synchronously wait for a true parent-scoped window-modal editor."""

        self.setWindowModality(Qt.WindowModality.WindowModal)
        loop = QEventLoop(self)
        self.finished.connect(loop.quit)
        self.destroyed.connect(loop.quit)
        self.open()
        if self.isVisible():
            loop.exec()
        result = QDialog.DialogCode(self.result())
        # The caller reads the fields synchronously before returning to Qt.
        # Release this one-use editor even if Settings stays open for hours.
        self.deleteLater()
        return result

    def _fit_editor(
        self,
        preferred_columns: int,
        minimum_columns: int,
        preferred_lines: int,
        minimum_lines: int,
    ) -> None:
        _apply_role_fonts(self)
        _apply_control_targets(self)
        metrics = self.fontMetrics()
        column_width = max(1, metrics.averageCharWidth())
        line_height = max(1, metrics.lineSpacing())
        parent = self.parentWidget()
        parent_width = parent.width() if parent is not None else preferred_columns * column_width
        content_host = getattr(parent, "body_shell", parent)
        parent_height = content_host.height() if content_host is not None else preferred_lines * line_height
        screen = self.screen()
        screen_geometry = screen.availableGeometry() if screen is not None else None
        available_width = max(
            INTERACTION_TARGET_MIN_PX * 10,
            min(parent_width, screen_geometry.width() if screen_geometry is not None else parent_width)
            - (3 * line_height),
        )
        available_height = max(
            INTERACTION_TARGET_MIN_PX * 6,
            min(parent_height, screen_geometry.height() if screen_geometry is not None else parent_height)
            - (3 * line_height),
        )
        preferred_width = max(476, min(540, (preferred_columns * column_width) + (4 * line_height)))
        minimum_width = max(476, min(540, (minimum_columns * column_width) + (4 * line_height)))
        self.body_layout.activate()
        preferred_height = max(
            preferred_lines * line_height,
            self.header.sizeHint().height() + self.footer.height() + self.body.sizeHint().height(),
        )
        minimum_height = minimum_lines * line_height
        width = min(available_width, max(minimum_width, preferred_width))
        maximum_body_height = max(
            SETTINGS_FOOTER_MIN_HEIGHT + (6 * line_height),
            int(parent_height * 0.8),
        )
        height = min(available_height, maximum_body_height, max(minimum_height, preferred_height))
        self.setMinimumSize(min(width, 476), min(height, minimum_height))
        self.setMaximumWidth(min(540, available_width))
        self.setMaximumHeight(min(available_height, maximum_body_height))
        self.resize(width, height)

    def _center_over_settings_body(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        host = getattr(parent, "body_shell", parent)
        top_left = host.mapToGlobal(QPoint(0, 0))
        region = QRect(top_left, host.size()).adjusted(12, 12, -12, -12)
        maximum_height = max(1, int(region.height() * 0.8))
        if self.height() > maximum_height:
            self.resize(self.width(), maximum_height)
        x = region.left() + max(0, (region.width() - self.width()) // 2)
        y = region.top() + max(0, (region.height() - self.height()) // 2)
        self.move(x, y)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        self._center_over_settings_body()

    def changeEvent(self, event: Any) -> None:
        if _is_palette_change(event):
            _queue_palette_style(self, self._style_factory)
        if event.type() in {
            getattr(QEvent.Type, "FontChange", None),
            getattr(QEvent.Type, "ApplicationFontChange", None),
        }:
            _apply_role_fonts(self)
            _apply_control_targets(self)
        super().changeEvent(event)


def _manifest_metadata() -> Dict[str, Any]:
    try:
        parsed = json.loads((Path(__file__).resolve().parent / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _anki_version_label(point_version: object) -> str:
    try:
        point = int(point_version)
    except (TypeError, ValueError):
        return "Unknown"
    if point <= 0:
        return "Unknown"
    major = point // 10000
    minor = (point % 10000) // 100
    patch = point % 100
    return "{}.{}.{}".format(major, minor, patch) if patch else "{}.{}".format(major, minor)


def _manifest_compatibility(manifest: Mapping[str, Any]) -> str:
    minimum = _anki_version_label(manifest.get("min_point_version"))
    maximum = _anki_version_label(manifest.get("max_point_version"))
    if minimum == "Unknown":
        return "Anki Desktop compatibility unknown"
    if maximum == minimum:
        return "Supports Anki Desktop {}".format(minimum)
    if maximum != "Unknown":
        return "Supports Anki Desktop {}–{}".format(minimum, maximum)
    return "Requires Anki {} or later".format(minimum)


def _editor_tokens(parent: QWidget) -> Dict[str, str]:
    # Native Settings dialogs follow Anki even while a dashboard preset is
    # staged. Preset colors are confined to dashboard and swatch surfaces.
    return _palette_tokens()


def _display_date(value: str) -> str:
    parsed = QDate.fromString(str(value), "yyyy-MM-dd")
    if not parsed.isValid():
        return str(value)
    return QLocale.system().toString(parsed, "MMM d, yyyy")


def _combo(items: List[tuple[str, str]], current: str) -> QComboBox:
    combo = QComboBox()
    for label, value in items:
        combo.addItem(label, value)
    index = combo.findData(current)
    combo.setCurrentIndex(max(0, index))
    return combo


def _combo_value(combo: QWidget, default: str) -> str:
    if isinstance(combo, SegmentedControl):
        return combo.value(default)
    value = combo.currentData()
    return value if isinstance(value, str) else default


class HistoryRangeCombo(QComboBox):
    """Human range choices with a small compatibility surface for QA probes."""

    def value(self) -> int:
        value = self.currentData()
        return int(value) if isinstance(value, str) and value.isdecimal() else 0

    def setValue(self, value: object) -> None:
        choice = history_range_choice(value, "")
        self.set_choice(choice)

    def set_choice(self, choice: str) -> None:
        if choice.isdecimal() and self.findData(choice) < 0:
            self.insertItem(1, f"Last {choice} days", choice)
        self.setCurrentIndex(max(0, self.findData(choice)))


class SuffixNumberField(QWidget):
    """Validated integer field with a stable textual unit and no spin chrome."""

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        suffix: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SuffixNumberField")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._minimum = int(minimum)
        self._maximum = int(maximum)
        self._last_valid = max(self._minimum, min(self._maximum, int(value)))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.editor = QLineEdit(str(self._last_valid), self)
        self.editor.setObjectName("SuffixNumberEditor")
        self.editor.setValidator(QIntValidator(self._minimum, self._maximum, self.editor))
        self.editor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedSize(140, 34)
        layout.setContentsMargins(2, 1, 2, 1)
        self.editor.setFixedWidth(33 if suffix == "%" else 30)
        self.minus = _step_button("minus", lambda: self.setValue(self.value() - 1))
        self.plus = _step_button("plus", lambda: self.setValue(self.value() + 1))
        self.suffix_label = QLabel(suffix, self)
        self.suffix_label.setObjectName("NumberSuffix")
        layout.addWidget(self.minus)
        layout.addStretch()
        layout.addWidget(self.editor)
        layout.addWidget(self.suffix_label)
        layout.addStretch()
        layout.addWidget(self.plus)
        self.editor.editingFinished.connect(self._commit)
        self.editor.textChanged.connect(self._refresh_validation_state)
        self._refresh_validation_state()

    def value(self) -> int:
        try:
            value = int(self.editor.text())
        except (TypeError, ValueError):
            return self._last_valid
        return max(self._minimum, min(self._maximum, value))

    def setValue(self, value: object) -> None:
        try:
            candidate = int(value)
        except (TypeError, ValueError, OverflowError):
            candidate = self._last_valid
        self._last_valid = max(self._minimum, min(self._maximum, candidate))
        self.editor.setText(str(self._last_valid))

    def is_valid(self) -> bool:
        text = self.editor.text().strip()
        if not text:
            return False
        try:
            value = int(text)
        except ValueError:
            return False
        return self._minimum <= value <= self._maximum

    def connect_changed(self, callback: Callable[..., None]) -> None:
        self.editor.textChanged.connect(callback)

    def setAccessibleName(self, name: str) -> None:
        super().setAccessibleName(name)
        self.editor.setAccessibleName(name)
        self.minus.setAccessibleName(f"Decrease {name}")
        self.plus.setAccessibleName(f"Increase {name}")

    def setAccessibleDescription(self, description: str) -> None:
        super().setAccessibleDescription(description)
        self.editor.setAccessibleDescription(description)

    def _commit(self) -> None:
        text = self.editor.text().strip()
        try:
            candidate = int(text)
        except (TypeError, ValueError):
            candidate = self._last_valid
        self._last_valid = max(self._minimum, min(self._maximum, candidate))
        self.editor.setText(str(self._last_valid))

    def _refresh_validation_state(self, *_args: object) -> None:
        invalid = not self.is_valid()
        self.minus.setEnabled(self.value() > self._minimum)
        self.plus.setEnabled(self.value() < self._maximum)
        if self.editor.property("invalid") == invalid:
            return
        self.editor.setProperty("invalid", invalid)
        self.editor.setToolTip(
            "Enter a value from {} to {}.".format(self._minimum, self._maximum)
            if invalid
            else ""
        )
        style = self.editor.style()
        style.unpolish(self.editor)
        style.polish(self.editor)


class TextEditDialog(SettingsEditorDialog):
    def __init__(self, title: str, value: str, parent: QWidget) -> None:
        super().__init__(parent, title, "")
        self._reference_required = title.startswith("Add")
        body_value, reference_value = split_quote_reference(value)
        label = QLabel(
            "Basic bold and italic formatting is supported. Changes are applied when you save settings."
        )
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setObjectName("EditorHelp")
        label.setWordWrap(True)
        self.body_layout.addWidget(label)
        self.editor = QPlainTextEdit(body_value)
        _set_accessibility(
            self.editor,
            "Bible verse text",
            "Enter the Bible verse body. Basic bold and italic formatting is supported.",
        )
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.editor.setMinimumHeight(96)
        self.reference = QLineEdit(reference_value)
        _set_accessibility(
            self.reference,
            "Bible verse reference",
            (
                "Required for new entries. For example, Romans 4:5 (NLT)."
                if self._reference_required
                else "For example, Romans 4:5 (NLT). Legacy entries may leave this blank."
            ),
        )
        form.addRow("Reference", self.reference)
        form.addRow("Body", self.editor)
        self.body_layout.addLayout(form, 1)
        self.editor_count = QLabel("")
        self.editor_count.setObjectName("EditorHelp")
        self.editor_count.setAccessibleName("Verse entry size")
        self.body_layout.addWidget(self.editor_count)
        self.validation_label = QLabel("")
        self.validation_label.setObjectName("EditorError")
        self.validation_label.setWordWrap(True)
        self.body_layout.addWidget(self.validation_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.apply_button = save_button
        if save_button is not None:
            save_button.setObjectName("PrimaryButton")
            save_button.setText("Add verse" if title.startswith("Add") else "Update verse")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        self.set_footer_buttons(buttons)
        self.editor.textChanged.connect(self._update_count)
        self.reference.textChanged.connect(self._update_count)
        self._update_count()
        self._fit_editor(72, 52, 22, 16)

    def value(self) -> str:
        return serialize_quote_reference(
            self.editor.toPlainText(),
            self.reference.text(),
        )

    def _update_count(self) -> None:
        value = self.value()
        encoded_size = len(value.encode("utf-8"))
        self.editor_count.setText(
            "{} / {} characters · {} / {} UTF-8 bytes".format(
                len(value), MAX_VERSE_CHARS, encoded_size, MAX_VERSE_BYTES
            )
        )
        self.editor_count.setVisible(
            encoded_size >= int(MAX_VERSE_BYTES * 0.8)
            or len(value) >= int(MAX_VERSE_CHARS * 0.8)
            or not verse_within_limit(value)
        )
        has_body = bool(self.editor.toPlainText().strip())
        has_reference = bool(self.reference.text().strip())
        within_limit = verse_within_limit(value)
        if not has_body:
            message = "Enter a Bible verse body."
        elif self._reference_required and not has_reference:
            message = "Enter the verse reference."
        elif not within_limit:
            message = "Shorten this entry to at most 4,000 characters and 16,000 UTF-8 bytes."
        else:
            message = ""
        self.validation_label.setText(message)
        if self.apply_button is not None:
            self.apply_button.setEnabled(not bool(message))

    def _accept_if_valid(self) -> None:
        value = self.value()
        if not self.editor.toPlainText().strip():
            self.validation_label.setText("Enter a Bible verse body.")
            self.editor.setFocus()
            return
        if self._reference_required and not self.reference.text().strip():
            self.validation_label.setText("Enter the verse reference.")
            self.reference.setFocus()
            return
        if not verse_within_limit(value):
            self.validation_label.setText(
                "Shorten this entry to at most 4,000 characters and 16,000 UTF-8 bytes."
            )
            return
        self.accept()


class EventEditDialog(SettingsEditorDialog):
    def __init__(
        self,
        parent: QWidget,
        item: Optional[Mapping[str, Any]] = None,
        initial_date: str = "",
    ) -> None:
        super().__init__(
            parent,
            "Edit event" if item else "Add event",
            "",
        )
        self.body_layout.setSpacing(9)
        self.name = QLineEdit(str(item.get("name", "")) if item else "")
        self.name.setMaxLength(160)
        self.name.setMinimumWidth(280)
        self.name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.name.setCursorPosition(0)
        _set_accessibility(self.name, "Event name", "Required. Up to 160 characters.")
        self.name_help = QLabel(
            "Select the marked date on the calendar to see the event name."
        )
        self.name_help.setObjectName("EditorHelp")
        self.name_help.setWordWrap(True)
        self.name_help.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.name_help.setAccessibleName("Event display behavior")
        self.name_count = QLabel()
        self.name_count.setObjectName("EditorHelp")
        self.name_count.setAccessibleName("Event name length")
        self.name.textChanged.connect(self._update_name_count)
        self.validation_label = QLabel("")
        self.validation_label.setObjectName("EditorError")
        self.validation_label.setWordWrap(True)
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dddd, MMMM d, yyyy")
        _set_accessibility(self.date, "Event date", "Choose the civil-calendar date for this local event.")
        value = str(item.get("date", "")) if item else initial_date
        parsed = QDate.fromString(value, "yyyy-MM-dd") if value else QDate.currentDate()
        self.date.setDate(parsed if parsed.isValid() else QDate.currentDate())
        self.date._hdo_select_chevron = SelectChevron(self.date)
        date_input = self.date.findChild(QLineEdit)
        if date_input is not None:
            date_input.addAction(_asset_icon("event-day", 16, _palette_tokens()["secondary"]), QLineEdit.ActionPosition.LeadingPosition)
        name_label = _row_label("Event name")
        name_label.setBuddy(self.name)
        name_row = QHBoxLayout()
        name_row.addWidget(name_label, 1)
        name_row.addWidget(self.name_count)
        self.body_layout.addLayout(name_row)
        self.body_layout.addWidget(self.name)
        self.body_layout.addWidget(self.validation_label)
        self.body_layout.addSpacing(10)
        date_label = _row_label("Date")
        date_label.setBuddy(self.date)
        self.body_layout.addWidget(date_label)
        self.body_layout.addWidget(self.date)
        self.body_layout.addSpacing(12)
        help_row = QHBoxLayout()
        help_row.setSpacing(7)
        help_row.addWidget(_row_label("◆", "EventDiamond"))
        help_row.addWidget(self.name_help, 1)
        self.body_layout.addLayout(help_row)
        self.body_layout.addStretch(1)
        self._archive_requested = False
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        self.apply_button = save_button
        if save_button is not None:
            save_button.setObjectName("PrimaryButton")
            save_button.setText("Update event" if item else "Save event")
        buttons.accepted.connect(self._accept_if_valid)
        buttons.rejected.connect(self.reject)
        if item:
            archive_button = QPushButton("Archive event")
            archive_button.setObjectName("LinkButton")
            archive_button.clicked.connect(self._request_archive)
            self.add_footer_action(archive_button)
        self.set_footer_buttons(buttons)
        self._update_name_count(self.name.text())
        self._fit_editor(48, 42, 23, 15)
        self.name.setFocus()

    def _update_name_count(self, value: str) -> None:
        self.name_count.setText(f"{len(value)} / 160")
        valid = bool(value.strip())
        self.validation_label.setText("" if valid else "Enter an event name.")
        self.validation_label.setVisible(bool(value) and not valid)
        if self.apply_button is not None:
            self.apply_button.setEnabled(valid)

    def _accept_if_valid(self) -> None:
        if not self.name.text().strip():
            self.validation_label.setText("Enter an event name.")
            self.validation_label.show()
            self.name.setFocus()
            return
        self.accept()

    def _request_archive(self) -> None:
        if not self.name.text().strip():
            self.validation_label.setText("Enter an event name.")
            self.validation_label.show()
            self.name.setFocus()
            return
        self._archive_requested = True
        self.accept()

    def archive_requested(self) -> bool:
        return self._archive_requested

    def values(self) -> tuple[str, str]:
        return self.name.text().strip(), self.date.date().toString("yyyy-MM-dd")


class SettingsPromptPage(QWidget):
    """Layout-managed confirmation page that never creates or stacks a window."""

    def __init__(
        self,
        parent: QWidget,
        owner: "SettingsDialog",
        title: str,
        message: str,
        actions: List[tuple[str, str, Callable[[], None]]],
        dismiss: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self.owner = owner
        self.setObjectName("SettingsPromptPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._dismiss_callback = dismiss
        self._action_buttons: List[QPushButton] = []
        self._default_button: Optional[QPushButton] = None
        self.refresh_palette()

        layout = QGridLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        card = QFrame(self)
        card.setObjectName("SettingsPromptCard")
        card.setMinimumSize(380, 190)
        card.setMaximumWidth(420)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 20, 24, 20)
        card_layout.setSpacing(12)
        heading = QLabel(title)
        heading.setObjectName("SettingsPromptTitle")
        heading.setWordWrap(True)
        copy = QLabel(message)
        copy.setObjectName("SettingsPromptMessage")
        copy.setTextFormat(Qt.TextFormat.PlainText)
        copy.setWordWrap(True)
        card_layout.addWidget(heading)
        card_layout.addWidget(copy)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        for label, role, callback in actions:
            button = QPushButton(label)
            if role == "primary":
                button.setObjectName("PrimaryButton")
                self._default_button = button
            elif role == "danger":
                button.setObjectName("DangerButton")
            button.clicked.connect(
                lambda _checked=False, selected=callback: self._choose(selected)
            )
            self._action_buttons.append(button)
            buttons.addWidget(button)
        if self._default_button is None and self._action_buttons:
            self._default_button = self._action_buttons[0]
        card_layout.addLayout(buttons)
        layout.addWidget(card, 0, 0, Qt.AlignmentFlag.AlignCenter)
        self.escape_action = QAction("Dismiss confirmation", self)
        self.escape_action.setShortcut(QKeySequence("Esc"))
        self.escape_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape_action.triggered.connect(self.dismiss)
        self.addAction(self.escape_action)

    def refresh_palette(self) -> None:
        tokens = _palette_tokens()
        self.setStyleSheet(
            """
QWidget#SettingsPromptPage {{ background: {overlay}; }}
QFrame#SettingsPromptCard {{ background: {window}; border: 1px solid {border}; border-radius: 12px; }}
QLabel#SettingsPromptTitle {{ color: {text}; font-weight: 750; }}
QLabel#SettingsPromptMessage {{ color: {secondary}; }}
QPushButton {{ background: {button}; border: 1px solid {border}; border-radius: 7px; color: {button_text}; min-height: 32px; padding: 0 12px; font-weight: 600; }}
QPushButton#PrimaryButton {{ background: {highlight}; border-color: {highlight}; color: {highlight_text}; font-weight: 750; }}
QPushButton#DangerButton {{ background: {danger_bg}; border-color: {danger}; color: {danger}; font-weight: 650; }}
""".format(**tokens)
        )

    def focus_default_action(self) -> None:
        if self._default_button is not None:
            self._default_button.setFocus(Qt.FocusReason.OtherFocusReason)

    def focusNextPrevChild(self, next_child: bool) -> bool:
        if not self._action_buttons:
            return super().focusNextPrevChild(next_child)
        current = QApplication.focusWidget()
        try:
            index = self._action_buttons.index(current)
        except ValueError:
            index = -1 if next_child else 0
        offset = 1 if next_child else -1
        self._action_buttons[(index + offset) % len(self._action_buttons)].setFocus(
            Qt.FocusReason.TabFocusReason
        )
        return True

    def dismiss(self) -> None:
        self._finish(self._dismiss_callback)

    def dismiss_without_callback(self) -> None:
        self._finish(None)

    def _choose(self, callback: Callable[[], None]) -> None:
        self._finish(callback)

    def _finish(self, callback: Optional[Callable[[], None]]) -> None:
        self.owner._finish_prompt(self, callback)


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent: QWidget,
        controller: Any,
        initial_page: str = "",
        selected_event_date: str = "",
        selected_event_id: str = "",
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.draft = SettingsDraft(controller.config)
        self.staged = deepcopy(self.draft.values)
        self._heatmap_preset_preferences = deepcopy(
            self.staged.get("heatmap", {}).get("presets_by_theme", {})
        )
        self.quotes = list(self.staged["bible"]["quotes"])
        self._saved_current_quote = self._read_current_quote(self.staged)
        self.pending_manual_quote: Optional[str] = None
        self._pending_manual_quote_index: Optional[int] = None
        self._staged_deleted_quotes: List[str] = []
        self._font_family_touched = False
        self._font_color_invalid = False
        self.section_resets: Dict[str, QPushButton] = {}
        self.page_indices: Dict[str, int] = {}
        self.nav_rows: Dict[str, int] = {}
        self.selected_event_date = selected_event_date
        self.selected_event_id = selected_event_id
        self.current_section = "dashboard"
        self._requested_dashboard_anchor = ""
        self._building = True
        self._allow_close = False
        self._saving = False
        self._pending_close_after_save = False
        self._queued_save_state: Optional[
            tuple[Dict[str, Any], Dict[str, Any], Optional[str]]
        ] = None
        self._save_dispatch_timer = QTimer(self)
        self._save_dispatch_timer.setSingleShot(True)
        self._save_dispatch_timer.timeout.connect(self._continue_save)
        self._theme_palette_refresh_pending = False
        self._theme_palette_stage_timer = QTimer(self)
        self._theme_palette_stage_timer.setSingleShot(True)
        self._theme_palette_stage_timer.timeout.connect(
            self._flush_theme_palette_stage
        )
        self._mutation_enabled_states: Dict[QWidget, bool] = {}
        self._active_prompt: Optional[SettingsPromptPage] = None
        self._focus_before_prompt: Optional[QWidget] = None
        self._last_save_error = ""
        self._last_save_error_detail = ""
        self._last_export_error = ""
        self._export_copy_timer = QTimer(self)
        self._export_copy_timer.setSingleShot(True)
        self._export_copy_timer.timeout.connect(self._reset_export_copy_labels)
        self._export_feedback_timer = QTimer(self)
        self._export_feedback_timer.setSingleShot(True)
        self._export_feedback_timer.setInterval(4000)
        self._export_feedback_timer.timeout.connect(self._clear_export_feedback)
        self._undo_record: Optional[Dict[str, Any]] = None
        self._settings_scroll_base_margins: Dict[
            QScrollArea, tuple[int, int, int, int]
        ] = {}
        self._compact_layout = False
        self._screen_compact_fallback = False
        self._post_show_clamp_done = False
        self._syncing_navigation = False
        self._geometry_settings = QSettings()
        self.setObjectName("HomeDashboardSettings")
        self.setFont(_ui_font(13))
        self.setWindowTitle("Home Screen Dashboard Settings")
        self._apply_initial_window_geometry(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._hdo_theme_tokens = _theme_tokens(self.staged, self.controller.is_dark())
        self.setStyleSheet(_settings_style(self.staged, self.controller.is_dark()))
        dialog_layout = QHBoxLayout(self)
        dialog_layout.setContentsMargins(0, 0, 0, 0)
        self._dialog_layout = dialog_layout
        self._content_stack = QStackedWidget(self)
        self._content_stack.setObjectName("SettingsContentStack")
        self._content_stack.setMinimumWidth(0)
        stack_layout = self._content_stack.layout()
        if isinstance(stack_layout, QStackedLayout):
            stack_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        dialog_layout.addWidget(self._content_stack, 1)
        self.settings_shell = QWidget()
        self.settings_shell.setMaximumWidth(SETTINGS_SHELL_MAX_WIDTH)
        self.settings_shell.setMinimumWidth(0)
        self.settings_shell.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self._content_stack.addWidget(self.settings_shell)
        self._content_stack.setCurrentWidget(self.settings_shell)
        self._update_settings_shell_margins()
        outer = QGridLayout(self.settings_shell)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setHorizontalSpacing(0)
        outer.setVerticalSpacing(0)
        outer.setRowStretch(0, 0)
        outer.setRowStretch(1, 1)
        outer.setRowStretch(2, 0)
        outer.setRowStretch(3, 0)
        outer.setColumnStretch(0, 0)
        outer.setColumnStretch(1, 1)

        self.sidebar_panel = QWidget(self.settings_shell)
        self.sidebar_panel.setObjectName("SettingsSidebarPanel")
        self.sidebar_panel.setFixedWidth(SETTINGS_SIDEBAR_WIDTH)
        sidebar_layout = QVBoxLayout(self.sidebar_panel)
        sidebar_layout.setContentsMargins(16, 29, 16, 16)
        sidebar_layout.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(11, 0, 0, 0)
        brand.setSpacing(12)
        brand.addWidget(DashboardMark())
        words = QVBoxLayout()
        words.setSpacing(2)
        self.sidebar_title = _row_label("Home Screen", "GlobalTitle")
        self.sidebar_title.setAccessibleName("Home Screen Dashboard")
        words.addWidget(self.sidebar_title)
        words.addWidget(_row_label("Dashboard", "BrandSubtitle"))
        brand.addLayout(words, 1)
        sidebar_layout.addLayout(brand)
        sidebar_layout.addSpacing(39)
        self.sidebar_version = QLabel("SETTINGS")
        self.sidebar_version.setObjectName("SidebarVersion")
        self.sidebar_version.setContentsMargins(12, 0, 0, 0)
        sidebar_layout.addWidget(self.sidebar_version)
        sidebar_layout.addSpacing(10)
        self.nav = SettingsSidebar(self.sidebar_panel)
        sidebar_layout.addWidget(self.nav, 1)
        sidebar_layout.addWidget(_rule())
        sidebar_layout.addSpacing(12)
        self.about_link = QPushButton(SECTION_LABELS["about_support"].replace("&", "&&"))
        self.about_link.setAccessibleName(SECTION_LABELS["about_support"])
        self.about_link.setObjectName("AboutLink")
        self.about_link.setCheckable(True)
        self.about_link.setAutoDefault(False)
        self.about_link.setFixedHeight(40)
        _button_icon(self.about_link, "info", size=18)
        self.about_link.clicked.connect(lambda: self._show_section("about_support", "nav"))
        sidebar_layout.addWidget(self.about_link)
        outer.addWidget(self.sidebar_panel, 0, 0, 4, 1)

        self.header_shell = QWidget()
        self.header_shell.setObjectName("SettingsHeader")
        header_shell_layout = QVBoxLayout(self.header_shell)
        header_shell_layout.setContentsMargins(0, 0, 0, 0)
        header_shell_layout.setSpacing(0)
        self.header_stack = QStackedWidget(self.header_shell)
        self.header_stack.setMinimumHeight(SETTINGS_HEADER_HEIGHT)
        self.header_stack.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Minimum,
        )
        header_shell_layout.addWidget(self.header_stack)
        self.compact_nav = QComboBox(self.header_shell)
        self.compact_nav.setObjectName("CompactSettingsNav")
        self.compact_nav.setAccessibleName("Settings sections")
        self.compact_nav.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.compact_nav_label = QLabel("Section", self.header_shell)
        self.compact_nav_label.setBuddy(self.compact_nav)
        self.compact_nav_label.hide()
        self.compact_nav.hide()
        header_shell_layout.addWidget(self.compact_nav_label)
        header_shell_layout.addWidget(self.compact_nav)
        outer.addWidget(self.header_shell, 0, 1)

        self.body_shell = QWidget()
        body_layout = QVBoxLayout(self.body_shell)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(0)
        body_layout.addWidget(self.stack, 1)
        outer.addWidget(self.body_shell, 1, 1)

        self._build_dashboard_page()
        self._build_appearance_page()
        self._build_calendar_page()
        self._build_events_page()
        self._build_bible_page()
        self._build_about_page()
        self.nav.currentRowChanged.connect(self._nav_changed)
        self.compact_nav.currentIndexChanged.connect(self._compact_nav_changed)

        self.footer = SettingsFooter()
        self.footer.set_details_callback(self._show_save_error_details)
        self.footer.set_validation_callback(self._focus_first_invalid_control)
        self.revert_button = QPushButton("Discard changes")
        self.revert_button.setObjectName("LinkButton")
        self.revert_button.clicked.connect(self._request_revert_changes)
        _button_icon(self.revert_button, "discard", size=14)
        self.revert_button.setEnabled(False)
        self.footer.add_left_widget(self.revert_button)
        self.save_error = self.footer.error_label
        self.status_label = self.footer.status_label
        self.buttons = self.footer.buttons
        self.save_button = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        if self.save_button is not None:
            self.save_button.setText("Save changes")
            self.save_button.setObjectName("PrimaryButton")
            self.save_button.setMinimumWidth(134)
            self.save_button.setEnabled(False)
            _set_accessibility(
                self.save_button,
                "Save changes",
                "Apply all changes without closing Settings.",
            )
        self.close_button = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if self.close_button is not None:
            self.close_button.setText("Close")
            self.close_button.setMinimumWidth(84)
            _set_accessibility(self.close_button, "Close", "Close Settings, confirming before discarding unsaved changes.")
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.request_close)

        # Save failures have a dedicated row between the page scroller and
        # the fixed action footer, so neither can cover the other.
        self.footer.error_panel.setParent(self.settings_shell)
        error_region = QHBoxLayout()
        error_region.setContentsMargins(32, 0, 32, 0)
        error_region.addWidget(self.footer.error_panel)
        outer.addLayout(error_region, 2, 1)

        self.undo_toast = QWidget()
        self.undo_toast.setObjectName("UndoToast")
        undo_layout = QHBoxLayout(self.undo_toast)
        undo_layout.setContentsMargins(10, 6, 8, 6)
        self.undo_message = QLabel("")
        self.undo_message.setWordWrap(True)
        self.undo_message.setTextFormat(Qt.TextFormat.PlainText)
        self.undo_message.setMinimumWidth(0)
        self.undo_button = QPushButton("Undo")
        self.undo_button.setObjectName("LinkButton")
        self.undo_button.clicked.connect(self._undo_reset)
        undo_layout.addWidget(self.undo_message, 1)
        undo_layout.addWidget(self.undo_button)
        self.undo_toast.hide()
        self.saved_status_timer = QTimer(self)
        self.saved_status_timer.setSingleShot(True)
        self.saved_status_timer.setInterval(5000)
        self.saved_status_timer.timeout.connect(self._clear_saved_status)
        self.discarded_status_timer = QTimer(self)
        self.discarded_status_timer.setSingleShot(True)
        self.discarded_status_timer.setInterval(5000)
        self.discarded_status_timer.timeout.connect(self._clear_discarded_status)
        self.footer_shell = SettingsFooterShell()
        footer_shell_layout = QVBoxLayout(self.footer_shell)
        footer_shell_layout.setContentsMargins(0, 0, 0, 0)
        footer_shell_layout.setSpacing(4)
        footer_shell_layout.addWidget(self.undo_toast)
        footer_shell_layout.addWidget(self.footer)
        outer.addWidget(self.footer_shell, 3, 1)

        self.save_shortcut = QAction("Save changes", self)
        self.save_shortcut.setShortcut(QKeySequence.StandardKey.Save)
        self.save_shortcut.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.save_shortcut.triggered.connect(self._save)
        self.addAction(self.save_shortcut)
        self.close_shortcut = QAction("Close Settings", self)
        self.close_shortcut.setShortcut(QKeySequence.StandardKey.Close)
        self.close_shortcut.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.close_shortcut.triggered.connect(self.request_close)
        self.addAction(self.close_shortcut)
        self.escape_shortcut = QAction("Close Settings", self)
        self.escape_shortcut.setShortcut(QKeySequence("Esc"))
        self.escape_shortcut.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.escape_shortcut.triggered.connect(self.request_close)
        self.addAction(self.escape_shortcut)

        self._connect_change_signals()
        self._refresh_event_lists()
        self._refresh_quote_list()
        self._building = False
        self.open_page(initial_page, selected_event_date, selected_event_id)
        self._sync_draft()
        _apply_control_targets(self)
        _apply_role_fonts(self)
        self._apply_canonical_layout()
        if not self._requested_dashboard_anchor:
            self._settle_initial_scroll_top()
        _install_palette_watcher(
            self,
            self._current_stylesheet,
            self._host_palette_changed,
        )

    @staticmethod
    def _active_screen(parent: QWidget) -> Any:
        """Resolve the logical active screen without realizing a new window."""

        application = QApplication.instance()
        screen = None
        try:
            handle = parent.windowHandle()
            screen = handle.screen() if handle is not None else None
        except Exception:
            screen = None
        if screen is None and application is not None:
            try:
                screen = application.screenAt(parent.frameGeometry().center())
            except Exception:
                screen = None
        if screen is None and application is not None:
            screen = application.primaryScreen()
        return screen

    @staticmethod
    def _rect_tuple(rect: Any) -> Optional[tuple[int, int, int, int]]:
        if isinstance(rect, QRect):
            return rect.x(), rect.y(), rect.width(), rect.height()
        if isinstance(rect, (list, tuple)) and len(rect) >= 4:
            try:
                return tuple(int(rect[index]) for index in range(4))  # type: ignore[return-value]
            except (TypeError, ValueError):
                return None
        return None

    @staticmethod
    def _screen_name(screen: Any) -> str:
        try:
            return str(screen.name() or "")
        except Exception:
            return ""

    @classmethod
    def _connected_screens(
        cls,
    ) -> List[tuple[Any, str, tuple[int, int, int, int]]]:
        application = QApplication.instance()
        records: List[tuple[Any, str, tuple[int, int, int, int]]] = []
        if application is None:
            return records
        try:
            screens = application.screens()
        except Exception:
            screens = []
        for screen in screens:
            try:
                available = cls._rect_tuple(screen.availableGeometry())
            except Exception:
                available = None
            if available is not None:
                records.append((screen, cls._screen_name(screen), available))
        return records

    def _apply_initial_window_geometry(self, parent: QWidget) -> None:
        active_screen = self._active_screen(parent)
        available_rect = active_screen.availableGeometry() if active_screen is not None else QRect(
            0, 0, SETTINGS_DEFAULT_SIZE[0], SETTINGS_DEFAULT_SIZE[1]
        )
        active_available = self._rect_tuple(available_rect) or (
            0, 0, SETTINGS_DEFAULT_SIZE[0], SETTINGS_DEFAULT_SIZE[1]
        )
        connected = self._connected_screens()
        connected_geometries = [record[2] for record in connected] or [active_available]
        parent_rect = self._rect_tuple(parent.frameGeometry())
        saved = self._rect_tuple(self._geometry_settings.value(SETTINGS_GEOMETRY_KEY))
        saved_screen_name = str(self._geometry_settings.value(SETTINGS_GEOMETRY_SCREEN_KEY, "") or "")
        source_version = SETTINGS_GEOMETRY_VERSION
        if saved is None:
            saved = self._rect_tuple(
                self._geometry_settings.value(SETTINGS_PREVIOUS_GEOMETRY_KEY)
            )
            saved_screen_name = str(
                self._geometry_settings.value(SETTINGS_PREVIOUS_GEOMETRY_SCREEN_KEY, "") or ""
            )
            source_version = SETTINGS_PREVIOUS_GEOMETRY_VERSION
        saved_record = next(
            (record for record in connected if record[1] == saved_screen_name),
            None,
        )
        migrated = migrate_saved_window_geometry(
            saved,
            connected_geometries,
            source_version=source_version,
            saved_screen_exists=saved_record is not None,
        )
        saved_valid = migrated is not None
        target_available = saved_record[2] if saved_valid and saved_record is not None else active_available
        self._screen_compact_fallback = settings_screen_uses_compact_fallback(
            (target_available[2], target_available[3])
        )
        geometry = clamp_window_geometry(
            migrated if saved_valid else None,
            target_available,
            parent=parent_rect,
        )
        self.setMinimumSize(
            min(SETTINGS_MINIMUM_SIZE[0], geometry[2]),
            min(SETTINGS_MINIMUM_SIZE[1], geometry[3]),
        )
        self.setGeometry(QRect(*geometry))

    def _persist_window_geometry(self) -> None:
        if self.isMaximized() or self.isFullScreen():
            return
        rect = self.geometry()
        logical = self._rect_tuple(rect)
        connected = self._connected_screens()
        if logical is None or logical[2] < SETTINGS_MINIMUM_SIZE[0] or logical[3] < SETTINGS_MINIMUM_SIZE[1]:
            return
        if not saved_window_geometry_is_valid(
            logical,
            [record[2] for record in connected],
        ):
            return
        application = QApplication.instance()
        screen = None
        if application is not None:
            try:
                screen = application.screenAt(rect.center())
            except Exception:
                screen = None
        if screen is None:
            screen = self._active_screen(self.parentWidget())
        screen_name = self._screen_name(screen)
        if not screen_name:
            return
        self._geometry_settings.setValue(SETTINGS_GEOMETRY_KEY, QRect(rect))
        self._geometry_settings.setValue(SETTINGS_GEOMETRY_SCREEN_KEY, screen_name)
        try:
            available = screen.availableGeometry() if screen is not None else QRect()
            self._geometry_settings.setValue(SETTINGS_GEOMETRY_AVAILABLE_KEY, QRect(available))
            self._geometry_settings.setValue(
                SETTINGS_GEOMETRY_DPR_KEY,
                float(screen.devicePixelRatio()) if screen is not None else 1.0,
            )
        except Exception:
            pass
        self._geometry_settings.sync()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if not self._post_show_clamp_done:
            self._post_show_clamp_done = True
            QTimer.singleShot(0, self._correct_decorated_frame_if_needed)

    def _correct_decorated_frame_if_needed(self) -> None:
        """Correct only decoration-induced off-screen placement after show."""

        frame = self.frameGeometry()
        screen = self.screen() or self._active_screen(self.parentWidget())
        if screen is None:
            return
        available = screen.availableGeometry()
        if available.contains(frame):
            return
        dx = 0
        dy = 0
        if frame.left() < available.left():
            dx = available.left() - frame.left()
        elif frame.right() > available.right():
            dx = available.right() - frame.right()
        if frame.top() < available.top():
            dy = available.top() - frame.top()
        elif frame.bottom() > available.bottom():
            dy = available.bottom() - frame.bottom()
        if dx or dy:
            self.move(self.pos() + QPoint(dx, dy))

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_dialog_layout"):
            self._update_settings_shell_margins()
        if hasattr(self, "body_shell"):
            QTimer.singleShot(0, self._apply_responsive_layout)

    def _settle_initial_scroll_top(self) -> None:
        scroll = self.stack.currentWidget() if hasattr(self, "stack") else None
        if isinstance(scroll, QScrollArea):
            scroll.verticalScrollBar().setValue(0)

    def _update_settings_shell_margins(self) -> None:
        """Center the bounded shell without stretching forms across a monitor."""

        inset = max(0, (self.width() - SETTINGS_SHELL_MAX_WIDTH) // 2)
        self._dialog_layout.setContentsMargins(inset, 0, inset, 0)

    def changeEvent(self, event: Any) -> None:
        if _is_palette_change(event):
            _queue_palette_style(
                self,
                self._current_stylesheet,
                self._host_palette_changed,
            )
        if event.type() in {
            getattr(QEvent.Type, "FontChange", None),
            getattr(QEvent.Type, "ApplicationFontChange", None),
        }:
            _apply_role_fonts(self)
            _apply_control_targets(self)
            QTimer.singleShot(0, self._apply_canonical_layout)
        super().changeEvent(event)

    def _current_stylesheet(self) -> str:
        return _settings_style(self.draft.values, self.controller.is_dark())

    def _add_page(self, section_id: str, page: QWidget) -> None:
        name = SECTION_LABELS[section_id]
        item = QListWidgetItem(name)
        item.setData(Qt.ItemDataRole.UserRole, section_id)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, name)
        self.nav.addItem(item)
        if section_id == "about_support":
            item.setHidden(True)
        self.compact_nav.addItem(name, section_id)
        self.nav.refresh_item_sizes()
        self.nav_rows[section_id] = self.nav.count() - 1
        self.page_indices[section_id] = self.stack.count()
        page.setAccessibleName("{} settings".format(name))
        header = getattr(page, "_hdo_page_header", None)
        if isinstance(header, QWidget):
            header.setAccessibleName("{} settings header".format(name))
            actions = page._hdo_header_actions
            if section_id in {"dashboard", "calendar", "appearance", "bible_verse"}:
                reset = QPushButton("Reset section")
                reset.setObjectName("LinkButton")
                reset.setAutoDefault(False)
                reset.setAccessibleName(f"Reset {name} to defaults")
                reset.setToolTip("Restore this section’s preferences. Events and verses are kept.")
                _button_icon(reset, "reset", size=14)
                reset.clicked.connect(self._reset_current_section)
                self.section_resets[section_id] = reset
                actions.addWidget(reset)
            close = _icon_button("close", "Close settings")
            close.setAutoDefault(False)
            close.setObjectName("HeaderClose")
            close.clicked.connect(self.request_close)
            actions.addWidget(close)
            page._hdo_header_actions_host.show()
            self.header_stack.addWidget(header)
        scroll = QScrollArea()
        scroll.setObjectName("SettingsScrollBody")
        scroll.setAccessibleName("{} settings content".format(name))
        scroll.setWidgetResizable(True)
        scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        page_layout = page.layout()
        if page_layout is not None:
            margins = page_layout.contentsMargins()
            self._settings_scroll_base_margins[scroll] = (
                margins.left(),
                margins.top(),
                margins.right(),
                margins.bottom(),
            )
        self.stack.addWidget(scroll)

    def open_page(
        self,
        page: str = "",
        selected_event_date: str = "",
        selected_event_id: str = "",
    ) -> None:
        section_id, anchor = resolve_section_target(page)
        self._requested_dashboard_anchor = anchor if section_id == "dashboard" else ""
        row = self.nav_rows.get(section_id)
        if row is not None:
            self.nav.setCurrentRow(row)
        if section_id == "dashboard" and anchor:
            self._normalized_route = "dashboard#{}".format(anchor)
            self._schedule_dashboard_anchor(anchor)
        if section_id == "bible_verse":
            self._set_bible_view("display" if anchor == "display" else "library")
        if section_id == "events" and selected_event_date:
            self._select_event_date(selected_event_date)
        if section_id == "events" and anchor == "add":
            QTimer.singleShot(0, self._add_event)
        elif section_id == "events" and selected_event_id:
            # A dashboard event can disappear while the settings window opens.
            # Resolve its ID again before editing to avoid acting on another row.
            QTimer.singleShot(0, lambda: self._invoke_event_action(selected_event_id, False, "edit"))

    def _nav_changed(self, row: int) -> None:
        if self._syncing_navigation:
            return
        item = self.nav.item(row)
        section_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(section_id, str) or section_id not in self.page_indices:
            return
        self._show_section(section_id, source="nav")

    def _compact_nav_changed(self, row: int) -> None:
        if self._syncing_navigation or row < 0:
            return
        item = self.nav.item(row)
        section_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if isinstance(section_id, str) and section_id in self.page_indices:
            self._show_section(section_id, source="compact-nav")

    def _show_section(self, section_id: str, source: str = "") -> None:
        self.current_section = section_id
        if section_id == "bible_verse":
            self._update_bible_appearance_preview()
        about = section_id == "about_support"
        self.about_link.setChecked(about)
        _button_icon(self.about_link, "info-active" if about else "info", "highlight" if about else "secondary", 18)
        page_index = self.page_indices[section_id]
        self.stack.setCurrentIndex(page_index)
        self.header_stack.setCurrentIndex(page_index)
        row = self.nav_rows[section_id]
        self._syncing_navigation = True
        try:
            if self.nav.currentRow() != row:
                self.nav.setCurrentRow(row)
            if self.compact_nav.currentIndex() != row:
                self.compact_nav.setCurrentIndex(row)
        finally:
            self._syncing_navigation = False
        self._fit_header_height()
        if source in {"nav", "compact-nav"}:
            self._requested_dashboard_anchor = ""
            if hasattr(self, "dashboard_anchor_tail"):
                self.dashboard_anchor_tail.setVisible(False)
                self.dashboard_anchor_tail.setFixedHeight(0)
            self._settle_initial_scroll_top()

    def _schedule_dashboard_anchor(self, anchor: str) -> None:
        """Resolve a legacy anchor after the canonical page layout settles."""

        self._requested_dashboard_anchor = anchor
        if anchor == "calendar" and hasattr(self, "calendar_display_disclosure"):
            self.calendar_display_disclosure.setChecked(True)
        scroll = self.stack.currentWidget() if hasattr(self, "stack") else None
        if isinstance(scroll, QScrollArea):
            scroll.verticalScrollBar().setValue(0)
        QTimer.singleShot(0, lambda: self._settle_dashboard_anchor(anchor, -1, 0))

    def _settle_dashboard_anchor(
        self,
        anchor: str,
        previous_y: int,
        attempt: int,
    ) -> None:
        if self.current_section != "dashboard":
            return
        target = getattr(self, "dashboard_anchors", {}).get(anchor)
        scroll = self.stack.currentWidget()
        if target is None or not isinstance(scroll, QScrollArea):
            return
        page = scroll.widget()
        if page is None:
            return
        page_layout = page.layout()
        if page_layout is not None:
            page_layout.activate()
        target_y = target.mapTo(page, QPoint(0, 0)).y()
        if attempt < 4 and (target_y <= 0 or target_y != previous_y):
            QTimer.singleShot(
                40,
                lambda: self._settle_dashboard_anchor(anchor, target_y, attempt + 1),
            )
            return
        tail = getattr(self, "dashboard_anchor_tail", None)
        if isinstance(tail, QWidget):
            missing_scroll_range = max(
                0,
                target_y - 2 - scroll.verticalScrollBar().maximum(),
            )
            if missing_scroll_range and attempt < 8:
                tail.setFixedHeight(tail.height() + missing_scroll_range)
                tail.show()
                if page_layout is not None:
                    page_layout.activate()
                QTimer.singleShot(
                    40,
                    lambda: self._settle_dashboard_anchor(anchor, -1, attempt + 1),
                )
                return
        self._scroll_dashboard_anchor(anchor)

    def _scroll_dashboard_anchor(self, anchor: str) -> None:
        if self.current_section != "dashboard":
            return
        target = getattr(self, "dashboard_anchors", {}).get(anchor)
        scroll = self.stack.currentWidget()
        if target is None or not isinstance(scroll, QScrollArea):
            return
        page = scroll.widget()
        if page is None:
            return
        target_y = target.mapTo(page, QPoint(0, 0)).y()
        # Align the requested card cleanly with the viewport. Leaving a large
        # top offset exposes the bottom border of the preceding card and looks
        # like clipped content on a legacy Calendar route.
        value = max(0, target_y - 2)
        scroll.verticalScrollBar().setValue(value)
        target.setProperty("hdoScrollMarginTop", 16)

    def _apply_canonical_layout(self) -> None:
        """Apply size hints without changing the single Settings composition."""

        self._fit_header_height()
        self.sidebar_panel.setFixedWidth(SETTINGS_SIDEBAR_WIDTH)
        for index in range(self.stack.count()):
            scroll = self.stack.widget(index)
            if not isinstance(scroll, QScrollArea):
                continue
            page = scroll.widget()
            if page is not None:
                page.setMaximumWidth(
                    SETTINGS_ABOUT_MAX_WIDTH
                    if page is getattr(self, "about_page", None)
                    else SETTINGS_PAGE_MAX_WIDTH
                )
                page.setMinimumWidth(0)
            scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        for combo in self.findChildren(QComboBox):
            if combo is getattr(self, "event_sort", None):
                combo.setMaximumWidth(160)
            elif isinstance(combo, QFontComboBox):
                combo.setMaximumWidth(320)
            else:
                combo.setMaximumWidth(420)
        for spin in self.findChildren(QSpinBox):
            spin.setMaximumWidth(120)
        for form in self.findChildren(QFormLayout):
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        if hasattr(self, "active_events"):
            self._fit_event_tree(self.active_events)
            self._fit_event_tree(self.archived_events)
        if hasattr(self, "quote_list"):
            self._fit_quote_list()
        if hasattr(self, "deck_tree"):
            self._fit_deck_tree()
        self._apply_responsive_layout()
        if self.current_section == "dashboard" and self._requested_dashboard_anchor:
            anchor = self._requested_dashboard_anchor
            QTimer.singleShot(0, lambda: self._settle_dashboard_anchor(anchor, -1, 0))

    def _fit_header_height(self) -> None:
        """Allow additional height for long labels and larger application fonts."""

        if not hasattr(self, "header_stack"):
            return
        current = self.header_stack.currentWidget()
        natural = current.sizeHint().height() if current is not None else 0
        self.header_stack.setFixedHeight(max(SETTINGS_HEADER_HEIGHT, natural))

    def _apply_responsive_layout(self) -> None:
        if not hasattr(self, "body_shell"):
            return
        shell_width = max(0, self.settings_shell.width())
        compact = self._screen_compact_fallback or shell_width < SETTINGS_COMPACT_BODY_WIDTH
        self._compact_layout = compact
        self.sidebar_panel.setVisible(not compact)
        self.compact_nav.setVisible(compact)
        self.compact_nav_label.setVisible(compact)
        self.footer.set_compact(compact)
        page_padding = SETTINGS_SPACING["compact_page"] if compact else SETTINGS_SPACING["page"]
        for scroll, base in self._settings_scroll_base_margins.items():
            page = scroll.widget()
            page_layout = page.layout() if page is not None else None
            if page_layout is not None:
                page_layout.setContentsMargins(
                    page_padding,
                    base[1],
                    page_padding,
                    base[3],
                )
        if hasattr(self, "event_toolbar_grid"):
            self._reflow_event_toolbar()
        if hasattr(self, "quote_list"):
            self._fit_quote_list()
        if hasattr(self, "active_events"):
            self._fit_event_tree(self.active_events)
            self._fit_event_tree(self.archived_events)

    def _build_dashboard_page(self) -> None:
        page, layout = _page(
            "Dashboard", "Choose where the dashboard appears and how Anki counts your study activity."
        )
        self.home_screen_position = _combo(
            [("Above other add-on panels", "top"), ("Below other add-on panels", "bottom")],
            self.staged["home_screen"]["position"],
        )
        self.home_screen_position.setFixedWidth(246)
        self.placement_card = PreferenceGroup("Layout")
        self.placement_card.field("Panel position", self.home_screen_position,
                                  "Anki’s deck list always stays above add-on panels.", 66)
        layout.addWidget(self.placement_card)

        self.pace_unit = _combo(
            [("Seconds per card", "seconds_per_card"), ("Cards per minute", "cards_per_minute")],
            self.staged["study"]["pace_unit"],
        )
        self.pace_unit.setFixedWidth(202)
        self.retention_target = SuffixNumberField(50, 100, self.staged["study"]["retention_target"], "%")
        self.include_rescheduled = SettingsSwitch(self.staged["new_cards"]["include_rescheduled"])
        self.study_metrics_card = PreferenceGroup("Study preferences")
        self.study_metrics_card.field("Pace format", self.pace_unit, height=56)
        self.study_metrics_card.field("Retention goal", self.retention_target, "Highlight retention below this percentage.", 64)
        self.study_metrics_card.field("Count rescheduled cards as new", self.include_rescheduled,
                                      "Count the first answer after a manual reschedule.", 64)
        layout.addWidget(self.study_metrics_card)
        heatmap = self.staged["heatmap"]
        self.local_data_card = PreferenceGroup("Study data")
        self.exclude_reschedules = SettingsSwitch(heatmap["exclude_manual_reschedules"])
        self.exclude_deleted = SettingsSwitch(heatmap["exclude_deleted_cards"])
        switches = QWidget()
        pair = QHBoxLayout(switches)
        pair.setSpacing(24)
        pair.setContentsMargins(0, 0, 0, 0)
        for label, description, control in (
            ("Exclude manual changes", "Ignore manual reschedule and forget log entries.", self.exclude_reschedules),
            ("Exclude deleted cards", "Ignore review logs for cards that no longer exist.", self.exclude_deleted),
        ):
            row = _field_row(label, control, height=56)
            row.setToolTip(description)
            control.setAccessibleDescription(description)
            pair.addWidget(row, 1)
        self.local_data_card.add_widget(switches)
        self._build_deck_filter(heatmap)
        layout.addWidget(self.local_data_card)
        self.dashboard_anchors = {"study_metrics": self.study_metrics_card, "local_data": self.local_data_card}
        layout.addStretch()
        self._add_page("dashboard", page)

    def _build_deck_filter(self, heatmap: Mapping[str, Any]) -> None:
        self.deck_search = _search_field("Find a deck to exclude", "Filter decks")
        self.deck_search.setMaximumWidth(244)
        self.deck_search.setAccessibleDescription("Filter by full deck path without changing exclusions.")
        self.deck_toggle = QPushButton("Browse decks")
        self.deck_toggle.setCheckable(True)
        self.deck_toggle.setAutoDefault(False)
        self.deck_toggle.setMinimumWidth(117)
        self.deck_count = _row_label("", "FieldHelp")
        self.deck_count.setWordWrap(False)
        search = QWidget()
        search.setMinimumHeight(68)
        bar = QHBoxLayout(search)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(12)
        bar.addWidget(_row_label("Excluded decks"))
        bar.addWidget(self.deck_count)
        bar.addStretch(1)
        bar.addWidget(self.deck_search, 5)
        bar.addWidget(self.deck_toggle)
        self.local_data_card.add_widget(search)
        self.deck_tree = QTreeWidget()
        self.deck_tree.setObjectName("ManagerTree")
        self.deck_tree.setHeaderLabels(["Deck"])
        self.deck_tree.setHeaderHidden(True)
        self.deck_tree.setRootIsDecorated(True)
        self.deck_tree.setUniformRowHeights(True)
        self.deck_tree.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.deck_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.deck_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.deck_tree.setAccessibleName("Deck exclusions")
        self.deck_tree.setAccessibleDescription(
            "A collapsed hierarchical deck tree. Checked parents exclude their descendants; partially checked parents contain child-only exclusions."
        )
        _install_settings_row_delegate(self.deck_tree)
        self._updating_deck_tree = False
        self._deck_items_by_id: Dict[int, QTreeWidgetItem] = {}
        self._deck_unavailable_group: Optional[QTreeWidgetItem] = None
        self._populate_deck_tree(heatmap["excluded_deck_ids"])
        self.deck_exclusion_summary = QLabel()
        self.deck_exclusion_summary.setObjectName("PageHelp")
        self.deck_exclusion_summary.setAccessibleName("Deck exclusion count")
        self.deck_actions = ContextualActionGroup()
        exclude_shown = QPushButton("Exclude all filtered decks"); exclude_shown.clicked.connect(lambda: self._set_visible_decks(Qt.CheckState.Checked))
        include_shown = QPushButton("Include all filtered decks"); include_shown.clicked.connect(lambda: self._set_visible_decks(Qt.CheckState.Unchecked))
        self.remove_unavailable_decks = QPushButton("Remove unavailable")
        self.remove_unavailable_decks.clicked.connect(self._remove_unavailable_deck_exclusions)
        _set_accessibility(exclude_shown, "Exclude all filtered decks", "Exclude every deck currently visible in the filtered list.")
        _set_accessibility(include_shown, "Include all filtered decks", "Remove the exclusion from every deck currently visible in the filtered list.")
        _set_accessibility(
            self.remove_unavailable_decks,
            "Remove unavailable deck exclusions",
            "Remove every saved exclusion whose deck is unavailable in this collection.",
        )
        self.deck_actions.add_widget(exclude_shown); self.deck_actions.add_widget(include_shown); self.deck_actions.add_widget(self.remove_unavailable_decks); self.deck_actions.add_stretch()
        self.deck_panel = QWidget()
        deck_layout = QVBoxLayout(self.deck_panel)
        deck_layout.setContentsMargins(0, 4, 0, 16)
        deck_layout.setSpacing(10)
        deck_layout.addWidget(self.deck_exclusion_summary)
        deck_layout.addWidget(self.deck_tree)
        deck_layout.addWidget(self.deck_actions)
        self.local_data_card.add_widget(self.deck_panel, divider=False)
        self.deck_panel.hide()
        self.deck_toggle.toggled.connect(self._toggle_decks)
        self.deck_search.textChanged.connect(self._filter_decks)
        self.deck_tree.itemChanged.connect(self._deck_item_changed)
        self.deck_tree.itemExpanded.connect(lambda *_args: self._fit_deck_tree())
        self.deck_tree.itemCollapsed.connect(lambda *_args: self._fit_deck_tree())
        self._update_deck_exclusion_summary()

    def _toggle_decks(self, visible: bool) -> None:
        self.deck_toggle.setText("Hide decks" if visible else "Browse decks")
        self.deck_panel.setVisible(visible)
        if visible:
            self._fit_deck_tree()
            scroll = self.stack.widget(self.page_indices["dashboard"])
            QTimer.singleShot(0, lambda: scroll.ensureWidgetVisible(self.deck_tree, 0, 16))

    def _build_appearance_page(self) -> None:
        page, layout = _page("Appearance", "Customize the dashboard. This window always follows Anki’s theme.")
        appearance = self.staged["appearance"]
        self.preset = ChoiceCardGroup([(name, name) for name in PRESETS], appearance["preset"], "Dashboard theme")
        self.heatmap_preset = ChoiceCardGroup([], "", "Calendar colors", palette_cards=True)
        self.mode = SegmentedControl(
            [("Follow Anki", "auto"), ("Light", "light"), ("Dark", "dark")],
            appearance["mode"], "Dashboard color mode",
        )
        self.mode.setFixedWidth(247)
        self.mode.layout().setStretch(0, 3)
        self.mode.layout().setStretch(1, 2)
        self.mode.layout().setStretch(2, 2)
        self._refresh_heatmap_preset_options()
        self.heatmap_preset.currentIndexChanged.connect(self._heatmap_preset_changed)
        self.preset.currentIndexChanged.connect(self._dashboard_theme_changed)
        self.mode.connect_changed(self._refresh_heatmap_palette_preview)
        self.mode.connect_changed(self._update_color_swatch)
        layout.addWidget(_titled("Dashboard theme", self.preset))
        layout.addWidget(_titled("Calendar colors", self.heatmap_preset))
        self.appearance_card = PreferenceGroup("Display")
        self.appearance_card.field("Color mode", self.mode, height=54)
        for name, label, lower, upper, suffix in (
            ("text_scale", "Text size", 90, 150, "%"),
            ("opacity", "Card opacity", 94, 100, "%"),
            ("blur", "Background blur", 0, 16, " px"),
        ):
            field, slider, spin = _paired_slider(lower, upper, appearance[name], suffix, editable=True)
            setattr(self, name + "_slider", slider)
            setattr(self, name, spin)
            _set_accessibility(slider, label + " slider")
            _set_accessibility(spin, label + " value")
            glass = name != "text_scale"
            self.appearance_card.field(label, field, "Sapphire Glass only" if glass else "", 60 if glass else 54)
        self._update_glass_controls()
        layout.addWidget(self.appearance_card)
        layout.addStretch()
        self._add_page("appearance", page)

    def _build_calendar_page(self) -> None:
        page, layout = _page("Calendar", "Set your starting view and how far the calendar looks ahead.")
        heatmap = self.staged["heatmap"]
        self.calendar_display_card = PreferenceGroup("Calendar layout")
        self.calendar_view = SegmentedControl(
            [("Month", "month"), ("Year", "year")], heatmap["calendar_view"], "Default calendar view"
        )
        self._week_start_touched = False
        self._legacy_week_start_value = str(heatmap["week_start"])
        options = [("Sunday", "6"), ("Monday", "0")]
        if self._legacy_week_start_value not in {"0", "6"}:
            day = int(self._legacy_week_start_value)
            options.append((QDate(2026, 12, 7).addDays(day).toString("dddd"), str(day)))
        self.week_start = SegmentedControl(options, self._legacy_week_start_value, "First day of week")
        self.week_start.connect_changed(self._week_start_changed)
        self.calendar_view.setFixedWidth(168)
        self.week_start.setFixedWidth(168 if len(options) == 2 else 292)
        self.calendar_display_card.field("Default view", self.calendar_view)
        self.calendar_display_card.field("Week starts on", self.week_start)
        layout.addWidget(self.calendar_display_card)
        self.calendar_range_card = PreferenceGroup("Date range")
        self.history_range = HistoryRangeCombo()
        self.history_range.setFixedWidth(202)
        for label, value in (("All history", "all"), ("Last 90 days", "90"), ("Last 180 days", "180"),
                             ("Last 365 days", "365"), ("Custom start date", "custom")):
            self.history_range.addItem(label, value)
        initial = history_range_choice(heatmap["history_days"], heatmap["ignore_before"])
        self.history_range.set_choice(initial)
        self.calendar_range_card.field("Study history", self.history_range, "Choose how much history the calendar shows.", 66)
        self.ignore_before = QDateEdit()
        self.ignore_before.setCalendarPopup(True)
        self.ignore_before.setDisplayFormat("MMMM d, yyyy")
        self.ignore_before.setFixedWidth(202)
        parsed = QDate.fromString(heatmap["ignore_before"], "yyyy-MM-dd")
        self.ignore_before.setDate(parsed if parsed.isValid() else QDate.currentDate())
        self.history_start_label = self.calendar_range_card.field(
            "Custom start", self.ignore_before, "Also limits the historical statistics after saving."
        )
        self.history_range.currentIndexChanged.connect(self._update_history_range_visibility)
        self._update_history_range_visibility()
        self.forecast_days = SuffixNumberField(0, 730, int(heatmap["forecast_days"]), "days")
        self.forecast_range_label = self.calendar_range_card.field(
            "Future reviews", self.forecast_days, "How far ahead to show due counts. Set to 0 to turn off.", 66
        )
        self.show_forecast = SettingsSwitch(heatmap["show_due_forecast"])
        self.indicator_row = self.calendar_range_card.field(
            "Show future due indicators", self.show_forecast,
            "Hover over a date to see its due count even when indicators are hidden.", 66
        )
        layout.addWidget(self.calendar_range_card)
        self.calendar_preview = CalendarSample(self)
        self.week_start.connect_changed(lambda *_: self.calendar_preview.update())
        self.forecast_days.connect_changed(lambda *_: self.calendar_preview.update())
        self.show_forecast.toggled.connect(lambda *_: self.calendar_preview.update())
        layout.addWidget(self.calendar_preview)
        layout.addStretch()
        self._add_page("calendar", page)

    def _build_events_page(self) -> None:
        page, layout = _page("Events", "Keep important dates on your study calendar.")
        self.event_tabs = _view_tabs("Calendar events", "Active", "Archived")
        self.event_search = _search_field("Search events", "Search events by name or date")
        self.event_search.setMinimumWidth(180)
        self.event_search.setMaximumWidth(252)
        self.event_sort = _combo(
            [("Soonest first", "ascending"), ("Latest first", "descending"), ("Name", "name")],
            self.staged["events"].get("sort", "ascending"),
        )
        self.event_sort.setMinimumWidth(148)
        self.event_sort.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        _set_accessibility(self.event_sort, "Event order", "Sort events by date or name.")

        def add_button() -> QPushButton:
            button = QPushButton("Add event")
            button.setObjectName("PrimaryButton")
            button.setMinimumWidth(112)
            _button_icon(button, "add", "highlight_text")
            button.clicked.connect(self._add_event)
            return button

        self.event_toolbar_add = add_button()
        self.event_toolbar_wrap = QWidget()
        self.event_toolbar_grid = QGridLayout(self.event_toolbar_wrap)
        self.event_toolbar_grid.setContentsMargins(0, 0, 0, 0)
        self.event_toolbar_grid.setHorizontalSpacing(12)
        self.event_toolbar_grid.setVerticalSpacing(8)
        self._reflow_event_toolbar()
        layout.addWidget(self.event_toolbar_wrap)

        self.event_date_context = _row_label("", "PageHelp")
        self.event_date_context.setAccessibleName("Selected calendar date")
        self.event_date_context.hide()
        layout.addWidget(self.event_date_context)
        self.event_surface = SettingsCard()
        self.event_surface.outer.setContentsMargins(20, 18, 20, 12)
        self.event_surface.outer.setSpacing(6)
        self.event_summary = QWidget()
        summary = QHBoxLayout(self.event_summary)
        summary.setContentsMargins(0, 0, 0, 8)
        self.event_period = _row_label("", "PeriodLabel")
        self.event_result_summary = _row_label("", "PageHelp")
        summary.addWidget(self.event_period, 1)
        summary.addWidget(self.event_result_summary)
        self.event_surface.add_widget(self.event_summary)
        self.event_rule = _rule()
        self.event_surface.add_widget(self.event_rule)
        self.active_events = self._event_tree("Active calendar events")
        self.archived_events = self._event_tree("Archived calendar events")
        for tree in (self.active_events, self.archived_events):
            self.event_surface.add_widget(tree)
        self.event_empty_state = QWidget()
        self.event_empty_state.setMinimumHeight(378)
        empty_layout = QVBoxLayout(self.event_empty_state)
        empty_layout.setContentsMargins(10, 14, 10, 20)
        empty_layout.setSpacing(0)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        empty_layout.addWidget(EventMonthSample(), 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addSpacing(20)
        self.event_empty_title = _row_label("No upcoming events", "EmptyStateTitle")
        self.event_empty_copy = _row_label("Add a date to mark it on your study calendar.", "PageHelp")
        for label in (self.event_empty_title, self.event_empty_copy):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(label)
            empty_layout.addSpacing(8)
        empty_layout.addSpacing(12)
        self.event_empty_add = add_button()
        self.event_empty_clear = QPushButton("Clear search")
        self.event_empty_clear.clicked.connect(self.event_search.clear)
        for button in (self.event_empty_add, self.event_empty_clear):
            empty_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)
        self.event_surface.add_widget(self.event_empty_state)
        layout.addWidget(self.event_surface)

        self.event_action_feedback = _row_label("", "PageHelp")
        self.event_action_feedback.setAccessibleName("Event action confirmation")
        self.event_action_feedback.setProperty("hdoLiveRegion", "polite")
        self.event_action_feedback.hide()
        layout.addWidget(self.event_action_feedback)
        privacy = QHBoxLayout()
        privacy.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(_asset_icon("shield", 16, _palette_tokens()["secondary"]).pixmap(16, 16))
        privacy.addWidget(icon)
        privacy.addWidget(_row_label("Events are saved in Anki on this device.", "PageHelp"), 1)
        layout.addLayout(privacy)
        self.event_search.textChanged.connect(self._filter_event_lists)
        self.event_sort.currentIndexChanged.connect(self._refresh_event_lists)
        self.event_tabs.currentChanged.connect(self._update_event_actions)
        self._add_page("events", page)

    def _event_tree(self, accessible_name: str) -> QTreeWidget:
        tree = QTreeWidget()
        tree.setObjectName("EventTree")
        tree.setAccessibleName(accessible_name)
        tree.setColumnCount(1)
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(False)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        _install_settings_row_delegate(tree)
        tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree.itemActivated.connect(self._event_row_clicked)
        tree.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return tree

    def _fit_event_tree(self, tree: QTreeWidget) -> None:
        count = int(tree.property("matchingRows") or 0)
        if not count or not tree.topLevelItemCount():
            return
        row_widget = tree.itemWidget(tree.topLevelItem(0), 0)
        tree.setFixedHeight(min(5, count) * _event_row_target_height(tree, row_widget) + 4)

    def _event_row_clicked(self, item: QTreeWidgetItem, _column: int) -> None:
        if self.sender() is self.active_events:
            self.active_events.setCurrentItem(item)
            self._edit_event()

    def _build_bible_page(self) -> None:
        page, layout = _page(
            "Bible verse", "Manage your reading library and how verses appear on the dashboard."
        )
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self.bible_view_tabs = _view_tabs("Bible verse views", "Library", "Display && rotation")
        self.bible_view_tabs.setMinimumWidth(240)
        toolbar.addWidget(self.bible_view_tabs)
        toolbar.addStretch()
        self.quote_import = QPushButton("Import")
        self.quote_import.setToolTip("Import verses from a JSON file. Duplicates are skipped. Limit 500 verses.")
        self.quote_import.clicked.connect(self._import_quotes)
        _button_icon(self.quote_import, "download", "text")
        self.quote_add = QPushButton("Add verse")
        self.quote_add.setObjectName("PrimaryButton")
        self.quote_add.clicked.connect(self._add_quote)
        _button_icon(self.quote_add, "add", "highlight_text")
        toolbar.addWidget(self.quote_import)
        toolbar.addWidget(self.quote_add)
        layout.addLayout(toolbar)
        self.bible_library = QWidget()
        library = QVBoxLayout(self.bible_library)
        library.setContentsMargins(0, 0, 0, 0)
        library.setSpacing(18)
        search = QHBoxLayout()
        self.quote_search = _search_field("Search by verse or reference", "Search verse library")
        self.quote_search.setMaximumWidth(370)
        search.addWidget(self.quote_search, 1)
        self.quote_count = _row_label("", "PageHelp")
        self.quote_count.setWordWrap(False)
        search.addWidget(self.quote_count, 0, Qt.AlignmentFlag.AlignRight)
        library.addLayout(search)

        library_card = SettingsCard()
        library_card.outer.setContentsMargins(5, 6, 5, 8)
        library_card.outer.setSpacing(5)
        self.quote_model = VerseLibraryModel(self)
        self.quote_list = VerseLibraryView()
        self.quote_list.setModel(self.quote_model)
        self.quote_list.set_menu_callback(self._open_quote_menu_for_model)
        self.quote_list.activated.connect(lambda *_: self._edit_quote())
        _set_accessibility(self.quote_list, "Verse library", "Choose a verse to preview it. Use the row menu to edit, duplicate or delete.")
        library_card.add_widget(self.quote_list)
        self.no_quotes = _row_label("No verses found. Try a different word or reference.", "PageHelp")
        self.no_quotes.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_quotes.setMinimumHeight(125)
        self.no_quotes.hide()
        library_card.add_widget(self.no_quotes)
        library_card.add_widget(_rule())
        actions = QHBoxLayout()
        actions.setContentsMargins(13, 0, 10, 0)
        actions.setSpacing(10)
        self.rotation_link = QPushButton("Daily rotation")
        self.rotation_link.setObjectName("LinkButton")
        self.rotation_link.clicked.connect(lambda: self._set_bible_view("display"))
        _button_icon(self.rotation_link, "refresh", "secondary", 14)
        actions.addWidget(self.rotation_link)
        actions.addStretch()
        self.quote_use_current = QPushButton("Use this verse")
        self.quote_use_current.setObjectName("PrimaryButton")
        self.quote_use_current.clicked.connect(self._stage_selected_manual_quote)
        _set_accessibility(self.quote_use_current, "Use selected verse as current",
                           "Use this verse for manual rotation after saving.")
        self.quote_edit = QPushButton("Edit verse")
        _button_icon(self.quote_edit, "edit", "text")
        self.quote_edit.clicked.connect(self._edit_quote)
        actions.addWidget(self.quote_use_current)
        actions.addWidget(self.quote_edit)
        self.quote_more = _icon_button("ellipsis", "More verse actions")
        self.quote_more.clicked.connect(self._show_quote_actions)
        actions.addWidget(self.quote_more)
        library_card.outer.addLayout(actions)
        library.addWidget(library_card)
        feedback = QHBoxLayout()
        self.quote_current_feedback = _row_label("", "PageHelp")
        self.quote_current_feedback.setAccessibleName("Current verse selection status")
        feedback.addWidget(self.quote_current_feedback, 1)
        self.quote_export_error = QPushButton("Copy error")
        self.quote_export_error.setObjectName("LinkButton")
        _button_icon(self.quote_export_error, "copy")
        self.quote_export_error.clicked.connect(self._copy_export_error)
        self.quote_export_error.hide()
        feedback.addWidget(self.quote_export_error)
        library.addLayout(feedback)
        layout.addWidget(self.bible_library)
        self.bible_appearance_preview = BibleAppearancePreview()
        layout.addWidget(_titled("Dashboard preview", self.bible_appearance_preview))
        self._build_verse_format(layout)
        self.bible_view_tabs.currentChanged.connect(self._show_bible_view)
        self._add_page("bible_verse", page)
        self._show_bible_view(0)

    def _build_verse_format(self, layout: QVBoxLayout) -> None:
        bible = self.staged["bible"]
        self.bible_display_card = PreferenceGroup("Verse appearance")
        self.font_family = QFontComboBox()
        self.font_family.setFixedWidth(202)
        self._unavailable_font_label = ""
        family_name = str(bible["font_family"]).split(",", 1)[0].strip().strip('"\'')
        self._select_saved_font_family(family_name)
        self.font_size = SuffixNumberField(8, 96, int(str(bible["font_size"]).replace("px", "")), " px")
        self.theme_color = SegmentedControl(
            [("Theme", "theme"), ("Custom", "custom")],
            "theme" if bible["theme_aware_color"] else "custom", "Verse text color",
        )
        self.theme_color.setFixedWidth(168)
        _set_accessibility(self.font_family, "Verse font family", "Choose a typeface for the verse card.")
        _set_accessibility(self.font_size, "Verse font size", "Choose a size from 8 to 96 pixels.")
        self.bible_display_card.field("Typeface", self.font_family, height=54)
        self.bible_display_card.field("Text size", self.font_size, height=54)
        self.bible_display_card.field("Text color", self.theme_color, height=54)
        self.font_color_value = bible["font_color"]
        self.font_color = QLineEdit(self.font_color_value.upper())
        self.font_color.setMaxLength(7)
        self.font_color.setFixedWidth(118)
        self.font_color.setPlaceholderText(DEFAULT_CUSTOM_BIBLE_COLOR)
        self.font_color.textChanged.connect(self._font_color_text_changed)
        self.font_color.editingFinished.connect(self._font_color_edited)
        self.font_color_swatch = QPushButton("")
        self.font_color_swatch.setFixedSize(36, 36)
        self.font_color_swatch.clicked.connect(self._choose_font_color)
        self.font_color_swatch.setAccessibleName("Choose custom verse color")
        self.font_color.setAccessibleName("Custom verse color hex value")
        color_row = QWidget()
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.addWidget(self.font_color_swatch)
        color_layout.addWidget(self.font_color)
        self.custom_color_container = self.bible_display_card.field(
            "Custom color", color_row, f"Enter a six-digit hex color, such as {DEFAULT_CUSTOM_BIBLE_COLOR}."
        )
        self.font_color_warning = _row_label("", "WarningText")
        self.font_color_warning.setAccessibleName("Custom verse color contrast")
        self.bible_display_card.add_widget(self.font_color_warning, divider=False)
        layout.addWidget(self.bible_display_card)

        self.rotation = SegmentedControl(
            [("Daily", "daily"), ("On refresh", "every render"), ("Manual", "manual")],
            bible["rotation_mode"], "Verse rotation",
        )
        self.rotation.setFixedWidth(270)
        self.bible_rotation_card = PreferenceGroup()
        row = self.bible_rotation_card.field("Rotation", self.rotation, "Choose a new verse each day.", 62)
        self.rotation_help = row.help_label
        self.rotation.connect_changed(self._update_rotation_help)
        self._update_rotation_help()
        self._update_color_swatch()
        layout.addWidget(self.bible_rotation_card)

    def _show_bible_view(self, index: int) -> None:
        display = index == 1
        self.bible_library.setVisible(not display)
        self.quote_add.setVisible(not display)
        self.quote_import.setVisible(not display)
        self.section_resets["bible_verse"].setVisible(display)
        self.bible_display_card.setVisible(display)
        self.bible_rotation_card.setVisible(display)
        self.stack.widget(self.page_indices["bible_verse"]).verticalScrollBar().setValue(0)

    def _set_bible_view(self, view: str) -> None:
        self.bible_view_tabs.setCurrentIndex(1 if view == "display" else 0)

    def _donate_button_style(self) -> str:
        image_path = DONATE_IMAGE_PATH.as_posix()
        return f"""
            QToolButton#buyMeACoffeeButton {{
                border: none;
                border-image: url(\"{image_path}\") 0 0 0 0 stretch stretch;
                background: transparent;
                padding: 0px;
            }}
            QToolButton#buyMeACoffeeButton:hover {{
                border: none;
                border-image: url(\"{image_path}\") 0 0 0 0 stretch stretch;
                background: transparent;
            }}
        """

    def _build_donate_button(self) -> QToolButton:
        button = QToolButton()
        button.setObjectName("buyMeACoffeeButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setToolTip(DONATE_TOOLTIP)
        button.setAccessibleName("Buy Me a Coffee")
        button.setAccessibleDescription(DONATE_TOOLTIP)
        button.clicked.connect(_open_donation_page)
        button.setFixedSize(98, 28)
        button.setStyleSheet(self._donate_button_style())

        if DONATE_IMAGE_PATH.exists():
            button.setIcon(QIcon())
        else:
            button.setText("Buy me a coffee")

        return button

    def _build_about_page(self) -> None:
        page, layout = _page("About & support", "Find version details, support links, and backup options.")
        self.about_page = page
        layout.setSpacing(17)
        manifest = _manifest_metadata()
        product_name = str(manifest.get("name") or "Home Screen Dashboard")
        version = str(manifest.get("human_version") or "Unknown")
        compatibility = _manifest_compatibility(manifest)
        self.copy_diagnostics = QPushButton("Copy diagnostics")
        _button_icon(self.copy_diagnostics, "copy", "text")
        self.copy_diagnostics.setMinimumWidth(160)
        diagnostics = "{} {} | {} | schema {}".format(
            product_name, version, compatibility, self.staged.get("schema_version", "Unknown")
        )
        self.copy_diagnostics_timer = QTimer(self.copy_diagnostics)
        self.copy_diagnostics_timer.setSingleShot(True)
        self.copy_diagnostics_timer.setInterval(2000)
        self.copy_diagnostics_timer.timeout.connect(lambda: self.copy_diagnostics.setText("Copy diagnostics"))

        def copy_about_diagnostics() -> None:
            QApplication.clipboard().setText(diagnostics)
            self.copy_diagnostics.setText("Copied")
            self.copy_diagnostics_timer.start()

        self.copy_diagnostics.clicked.connect(copy_about_diagnostics)
        banner = QWidget()
        banner.setObjectName("VersionPanel")
        banner.setMinimumHeight(100)
        banner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        brand = QHBoxLayout(banner)
        brand.setContentsMargins(22, 12, 22, 12)
        brand.setSpacing(16)
        brand.addWidget(DashboardMark())
        copy = QVBoxLayout()
        copy.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        copy.setSpacing(6)
        copy.addWidget(_row_label(product_name, "BrandTitle"))
        copy.addWidget(_row_label(f"Version {version}   ·   {compatibility.removeprefix('Supports ')}", "PageHelp"))
        brand.addLayout(copy, 1)
        brand.addWidget(self.copy_diagnostics)
        layout.addWidget(banner)

        def link(title: str, description: str, asset: str, url: str) -> QPushButton:
            button = QPushButton()
            button.setObjectName("SupportLink")
            button.setMinimumHeight(68)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            _set_accessibility(button, title, description)
            button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            row = QHBoxLayout(button)
            row.setContentsMargins(0, 6, 0, 6)
            row.setSpacing(14)
            leading = QLabel()
            leading.setPixmap(_asset_icon(asset, 20, _palette_tokens()["highlight"]).pixmap(20, 20))
            row.addWidget(leading)
            words = QVBoxLayout()
            words.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            words.setSpacing(4)
            words.addWidget(_row_label(title))
            words.addWidget(_row_label(description, "FieldHelp"))
            row.addLayout(words, 1)
            arrow = QLabel()
            arrow.setPixmap(_external_link_icon().pixmap(18, 18))
            row.addWidget(arrow)
            for child in button.findChildren(QLabel):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            return button

        help_card = PreferenceGroup("Help & support")
        self.about_documentation = link(
            "Documentation", "Read the setup guide and learn about study statistics.", "file-text", PROJECT_URL
        )
        self.about_report_issue = link(
            "Report an issue", "Share a bug or suggest a feature on GitHub.", "bug", ISSUES_URL
        )
        help_card.add_widget(self.about_documentation)
        help_card.add_widget(self.about_report_issue)
        layout.addWidget(help_card)

        data = PreferenceGroup("Data & backups")
        privacy = QWidget()
        privacy.setMinimumHeight(78)
        privacy_row = QHBoxLayout(privacy)
        privacy_row.setContentsMargins(0, 8, 0, 8)
        privacy_row.setSpacing(14)
        shield = QLabel()
        shield.setPixmap(_asset_icon("shield-check", 20, _palette_tokens()["success"]).pixmap(20, 20))
        privacy_row.addWidget(shield)
        details = QVBoxLayout()
        details.setSpacing(4)
        details.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        details.addWidget(_row_label("Stored on this device"))
        details.addWidget(_row_label(
            "Anki stores your preferences, events and verse library locally. Your cards and review history stay unchanged.",
            "FieldHelp",
        ))
        privacy_row.addLayout(details, 1)
        data.add_widget(privacy)
        self.recovery_export = QPushButton("Export as JSON")
        _button_icon(self.recovery_export, "download", "text")
        self.recovery_export.setAccessibleName("Export verse library as JSON")
        self.recovery_export.clicked.connect(self._export_quotes)
        data.field("Verse library", self.recovery_export, "Export a copy before updating or reinstalling the add-on.", 74)
        self.export_feedback = _row_label("", "PageHelp")
        self.export_feedback.setProperty("hdoLiveRegion", "polite")
        self.export_feedback.hide()
        self.export_copy_error = QPushButton("Copy error")
        self.export_copy_error.setObjectName("LinkButton")
        _button_icon(self.export_copy_error, "copy")
        self.export_copy_error.hide()
        self.export_copy_error.clicked.connect(self._copy_export_error)
        data.add_widget(self.export_feedback, divider=False)
        data.add_widget(self.export_copy_error, divider=False)
        layout.addWidget(data)

        legal = QLabel()
        legal.setObjectName("FieldHelp")
        legal.setWordWrap(True)
        legal.setOpenExternalLinks(True)
        legal.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        notices_url = (PACKAGE_ROOT / "THIRD_PARTY_NOTICES.md").as_uri()
        legal.setText(
            "For a complete backup, close Anki and copy the add-on data folder. "
            "It includes deck exclusions and verse rotation state.<br><br>"
            "GNU Affero General Public License, version 3 or later (AGPL-3.0-or-later).<br>"
            "Scripture quotations are taken from the Holy Bible, New Living Translation, "
            "copyright ©1996, 2004, 2015 by Tyndale House Foundation. "
            "Used by permission of Tyndale House Publishers. All rights reserved. "
            '<a href="{}">Third-party notices</a>'.format(html_module.escape(notices_url, quote=True))
        )
        bottom = QHBoxLayout()
        bottom.addWidget(DisclosureHeader("Backup details and licenses", legal), 1)
        bottom.addWidget(self._build_donate_button())
        layout.addLayout(bottom)
        layout.addWidget(legal)
        self._add_page("about_support", page)

    def _connect_change_signals(self) -> None:
        for combo in (
            self.home_screen_position,
            self.pace_unit,
            self.history_range,
        ):
            combo.currentIndexChanged.connect(self._settings_changed)
        for segmented in (
            self.mode,
            self.week_start,
            self.calendar_view,
            self.rotation,
            self.theme_color,
        ):
            segmented.connect_changed(self._settings_changed)
        for key in ("opacity", "blur", "text_scale"):
            spin = getattr(self, key)
            spin.valueChanged.connect(lambda value, name=key: self._stage_display_value(name, value))
        for field in (
            self.forecast_days,
            self.font_size,
            self.retention_target,
        ):
            field.connect_changed(self._settings_changed)
        checks = [
            self.include_rescheduled,
            self.exclude_reschedules,
            self.exclude_deleted,
            self.show_forecast,
        ]
        for check in checks:
            check.toggled.connect(self._settings_changed)
        self.ignore_before.dateChanged.connect(self._settings_changed)
        self.font_family.currentFontChanged.connect(self._font_family_changed)
        self.font_family.currentFontChanged.connect(
            self._update_bible_appearance_preview
        )
        self.font_size.connect_changed(self._update_bible_appearance_preview)
        self.theme_color.connect_changed(self._update_color_swatch)
        self.quote_search.textChanged.connect(self._quote_search_changed)
        self.quote_list.selectionModel().currentChanged.connect(self._update_quote_detail)
        self.rotation.connect_changed(self._update_quote_actions)

    def _stage_display_value(self, name: str, value: int) -> None:
        """A slider value is already bounded. Validate the full draft on Save."""
        if self._building:
            return
        self.draft.values["appearance"][name] = value
        self.staged["appearance"][name] = value
        self._update_dirty_state()

    def _reflow_event_toolbar(self) -> None:
        grid = self.event_toolbar_grid
        compact = self.body_shell.width() < 788 or self.fontMetrics().lineSpacing() >= 22
        if getattr(self, "_event_toolbar_compact", None) == compact:
            return
        self._event_toolbar_compact = compact
        for widget in (self.event_tabs, self.event_search, self.event_sort, self.event_toolbar_add):
            grid.removeWidget(widget)
        grid.addWidget(self.event_tabs, 0, 0, Qt.AlignmentFlag.AlignLeft)
        if compact:
            grid.addWidget(self.event_toolbar_add, 0, 1, Qt.AlignmentFlag.AlignRight)
            grid.addWidget(self.event_search, 1, 0)
            grid.addWidget(self.event_sort, 1, 1, Qt.AlignmentFlag.AlignRight)
        else:
            grid.addWidget(self.event_search, 0, 1)
            grid.addWidget(self.event_sort, 0, 2, Qt.AlignmentFlag.AlignRight)
            grid.addWidget(self.event_toolbar_add, 0, 3, Qt.AlignmentFlag.AlignRight)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 0 if compact else 1)

    def _dashboard_theme_changed(self, *_args: object) -> None:
        self._queue_theme_palette_stage(refresh_controls=True)

    def _queue_theme_palette_stage(self, refresh_controls: bool = False) -> None:
        """Coalesce native choice changes before updating dependent controls."""

        if self._building:
            return
        self._theme_palette_refresh_pending = (
            self._theme_palette_refresh_pending or refresh_controls
        )
        self._theme_palette_stage_timer.start(0)

    def _flush_theme_palette_stage(self) -> None:
        """Apply dependent choices and dirty feedback in one event turn."""

        refresh_controls = self._theme_palette_refresh_pending
        self._theme_palette_refresh_pending = False
        if refresh_controls:
            self._update_glass_controls()
            self._refresh_heatmap_preset_options()
        self._stage_theme_palette_choices()

    def _stage_theme_palette_choices(self) -> None:
        """Stage the linked color choices without gathering the whole dialog."""

        if self._building:
            return
        theme_name = _combo_value(self.preset, "Sapphire Glass")
        selected = _combo_value(
            self.heatmap_preset,
            DEFAULT_HEATMAP_PRESETS[theme_name],
        )
        if selected not in HEATMAP_PRESETS[theme_name]:
            selected = DEFAULT_HEATMAP_PRESETS[theme_name]
        self._heatmap_preset_preferences[theme_name] = selected
        preferences = deepcopy(self._heatmap_preset_preferences)
        self.draft.values["appearance"]["preset"] = theme_name
        self.draft.values["heatmap"]["presets_by_theme"] = preferences
        self.staged["appearance"]["preset"] = theme_name
        self.staged["heatmap"]["presets_by_theme"] = deepcopy(preferences)
        if hasattr(self, "font_color_swatch"):
            self._update_color_swatch()
        self._update_dirty_state()

    def _update_glass_controls(self) -> None:
        if not all(hasattr(self, name) for name in ("preset", "opacity_slider", "opacity", "blur_slider", "blur")):
            return
        enabled = _combo_value(self.preset, "Sapphire Glass") == "Sapphire Glass"
        for widget in (self.opacity_slider, self.opacity, self.blur_slider, self.blur):
            widget.setEnabled(enabled)

    def _heatmap_preset_changed(self, *_args: object) -> None:
        if not hasattr(self, "heatmap_preset"):
            return
        refresh_preview = getattr(self, "_refresh_heatmap_palette_preview", None)
        if callable(refresh_preview):
            refresh_preview()
        self._queue_theme_palette_stage()

    def _refresh_heatmap_preset_options(self, *_args: object) -> None:
        if not hasattr(self, "heatmap_preset"):
            return
        theme_name = _combo_value(self.preset, "Sapphire Glass")
        selected = self._heatmap_preset_preferences.get(
            theme_name,
            DEFAULT_HEATMAP_PRESETS[theme_name],
        )
        if selected not in HEATMAP_PRESETS[theme_name]:
            selected = DEFAULT_HEATMAP_PRESETS[theme_name]
            self._heatmap_preset_preferences[theme_name] = selected
        blocked = self.heatmap_preset.blockSignals(True)
        self.heatmap_preset.clear()
        for preset_name in HEATMAP_PRESETS[theme_name]:
            self.heatmap_preset.addItem(preset_name, preset_name)
        index = self.heatmap_preset.findData(selected)
        self.heatmap_preset.setCurrentIndex(max(0, index))
        self.heatmap_preset.blockSignals(blocked)
        refresh_preview = getattr(self, "_refresh_heatmap_palette_preview", None)
        if callable(refresh_preview):
            refresh_preview()

    def _refresh_heatmap_palette_preview(self, *_args: object) -> None:
        if not all(
            hasattr(self, name)
            for name in ("preset", "heatmap_preset")
        ):
            return
        theme_name = _combo_value(self.preset, "Sapphire Glass")
        mode = _combo_value(self.mode, "auto") if hasattr(self, "mode") else "auto"
        variant = (
            "dark" if self.controller.is_dark() else "light"
        ) if mode == "auto" else mode
        self.heatmap_preset.set_samples({
            name: [modes[variant]["heat_complete_{}".format(index)] for index in range(6)]
            for name, modes in HEATMAP_PRESETS[theme_name].items()
        })
        self.preset.set_samples({
            name: [modes[variant]["ui_canvas"]] + [
                modes[variant][f"heat_complete_{i}"] for i in range(6)
            ] for name, modes in PRESETS.items()
        })

    def _update_color_swatch(self, *_args: object) -> None:
        if not hasattr(self, "font_color_swatch"):
            return
        tokens = getattr(self, "_hdo_theme_tokens", _palette_tokens())
        custom_enabled = (
            hasattr(self, "theme_color")
            and self.theme_color.value("theme") == "custom"
        )
        invalid_custom = bool(self._font_color_invalid and custom_enabled)
        if (
            not self._font_color_invalid
            and self.font_color.text().strip().upper() != self.font_color_value.upper()
        ):
            self.font_color.setText(self.font_color_value.upper())
        self.font_color_swatch.setText("")
        self.font_color_swatch.setVisible(not invalid_custom)
        swatch_style = "background: {}; border: 2px solid {}; border-radius: 7px;".format(
            self.font_color_value, tokens["border"]
        )
        if self.font_color_swatch.styleSheet() != swatch_style:
            self.font_color_swatch.setStyleSheet(swatch_style)
        preset_name = _combo_value(self.preset, "Sapphire Glass") if hasattr(self, "preset") else "Sapphire Glass"
        dashboard_mode = _combo_value(self.mode, "auto") if hasattr(self, "mode") else "auto"
        variants = ("light", "dark") if dashboard_mode == "auto" else (dashboard_mode,)
        dashboard_contrast = {
            variant: _color_contrast(
                self.font_color_value,
                PRESETS[preset_name][variant]["ui_surface_1" if preset_name == "High Contrast" else "ui_reading"],
            )
            for variant in variants
        }
        ratio = min(dashboard_contrast.values()) if dashboard_contrast else 1.0
        if hasattr(self, "font_color_warning"):
            if self._font_color_invalid and custom_enabled:
                self.font_color_warning.setProperty("state", "error")
                self.font_color_warning.setVisible(True)
                self.font_color_warning.setText(
                    "Enter a valid #RRGGBB color."
                )
            else:
                self.font_color_warning.setProperty("state", "warning")
                low_modes = [
                    (variant.capitalize(), value)
                    for variant, value in dashboard_contrast.items()
                    if value < 4.5
                ]
                self.font_color_warning.setVisible(custom_enabled and bool(low_modes))
                self.font_color_warning.setText(
                    "This color is difficult to read on the current {} dashboard. "
                    "Choose a {} color or keep it anyway.".format(
                        low_modes[0][0].lower(),
                        "lighter" if low_modes[0][0].lower() == "dark" else "darker",
                    )
                    if custom_enabled and low_modes
                    else ""
                )
            style = self.font_color_warning.style()
            style.unpolish(self.font_color_warning)
            style.polish(self.font_color_warning)
            self.font_color_warning.update()
        self.font_color_swatch.setAccessibleDescription(
            "Current custom verse color {}. Lowest dashboard-background contrast is {:.1f} to 1.".format(
                self.font_color_value.upper(), ratio,
            )
        )
        self._update_bible_appearance_preview()

    def _update_bible_appearance_preview(self, *_args: object) -> None:
        if not hasattr(self, "bible_appearance_preview"):
            return
        family = self.font_family.currentFont().family()
        pixel_size = round(self.font_size.value() * self.text_scale.value() / 100)
        preset_name = _combo_value(self.preset, "Sapphire Glass")
        dashboard_mode = _combo_value(self.mode, "auto")
        variant = ("dark" if self.controller.is_dark() else "light") if dashboard_mode == "auto" else dashboard_mode
        if _combo_value(self.theme_color, "theme") == "custom":
            color = self.font_color_value
        else:
            color = PRESETS[preset_name][variant]["ui_text_primary"]
        selected = self._selected_quote_index() if hasattr(self, "quote_list") else None
        sample = self.quotes[selected] if selected is not None and 0 <= selected < len(self.quotes) else ""
        if not sample:
            sample = self.pending_manual_quote or self._saved_current_quote or next(iter(self.quotes), "")
        daily = _combo_value(self.rotation, "daily") == "daily"
        self.bible_appearance_preview.set_preview(
            family, pixel_size, color, PRESETS[preset_name][variant], sample,
            "Verse of the day" if daily else "Bible verse",
        )

    def _apply_theme(self) -> None:
        config = self.draft.values
        self._hdo_theme_tokens = _theme_tokens(config, self.controller.is_dark())
        stylesheet = _settings_style(config, self.controller.is_dark())
        if self.styleSheet() != stylesheet:
            self.setStyleSheet(stylesheet)
        _apply_role_fonts(self)
        self._update_color_swatch()
        self._refresh_heatmap_palette_preview()
        if self._active_prompt is not None:
            self._active_prompt.refresh_palette()

    def _host_palette_changed(self) -> None:
        """Refresh cached native-palette tokens without disturbing view state."""

        self._hdo_theme_tokens = _theme_tokens(
            self.draft.values,
            self.controller.is_dark(),
        )
        _apply_role_fonts(self)
        self._update_color_swatch()
        self._refresh_heatmap_palette_preview()
        if self._active_prompt is not None:
            self._active_prompt.refresh_palette()
        for button in self.findChildren(QPushButton):
            if button.property("artwork"):
                _button_icon(button, button.property("artwork"), button.property("ink"), button.iconSize().width())
        for view in self.findChildren(QAbstractItemView):
            view.viewport().update()

    def _update_forecast_range_visibility(self, *_args: object) -> None:
        """Keep the forecast range available for hover counts in either marker state."""

        self.forecast_days.setEnabled(True)
        self.forecast_days.setVisible(True)
        self.forecast_range_label.setVisible(True)
        self.show_forecast.setEnabled(self.forecast_days.value() > 0)
        self.indicator_row.help_label.setText(
            "Hover over a date to see its due count even when indicators are hidden."
            if self.forecast_days.value() else "Set a future review range to show indicators."
        )

    def _update_rotation_help(self, *_args: object) -> None:
        if not hasattr(self, "rotation_help"):
            return
        self.rotation_link.setText({
            "daily": "Daily rotation",
            "every render": "Rotate on refresh",
            "manual": "Manual rotation",
        }.get(_combo_value(self.rotation, "daily"), "Daily rotation"))
        self._update_bible_appearance_preview()
        self.rotation_help.setText(
            {
                "daily": "Choose a new verse each day.",
                "every render": "Selects another verse whenever the dashboard refreshes.",
                "manual": "Keeps the selected verse until you choose another.",
            }.get(_combo_value(self.rotation, "daily"), "Choose a new verse each day.")
        )

    def _update_history_range_visibility(self, *_args: object) -> None:
        """Reveal the custom date only for the explicit Custom range."""

        visible = _combo_value(self.history_range, "all") == "custom"
        self.ignore_before.setEnabled(visible)
        self.ignore_before.setVisible(visible)
        self.history_start_label.setVisible(visible)
        self.history_start_label.divider.setVisible(visible)

    def _update_dependencies(self) -> None:
        state = self.draft.dependency_state
        if not state["bible.font_color"]:
            self._font_color_invalid = False
        self._update_forecast_range_visibility()
        self.font_color.setEnabled(state["bible.font_color"])
        self.font_color_swatch.setEnabled(state["bible.font_color"])
        focus_policy = (
            Qt.FocusPolicy.StrongFocus
            if state["bible.font_color"]
            else Qt.FocusPolicy.NoFocus
        )
        self.font_color.setFocusPolicy(focus_policy)
        self.font_color_swatch.setFocusPolicy(focus_policy)
        if hasattr(self, "custom_color_container"):
            self.custom_color_container.setVisible(state["bible.font_color"])
            self.custom_color_container.divider.setVisible(state["bible.font_color"])

    def _sync_draft(self) -> None:
        if self._building:
            return
        values = self._gather()
        self.draft.replace_values(values)
        self.staged = deepcopy(self.draft.values)
        self._update_dependencies()
        self._update_dirty_state()

    def _update_dirty_state(self) -> None:
        changed_paths = self.draft.changed_paths
        manual_quote_dirty = (
            self.pending_manual_quote is not None
            and self.pending_manual_quote != self._saved_current_quote
        )
        number_invalid = not self._number_fields_are_valid()
        dirty = (
            bool(changed_paths)
            or manual_quote_dirty
            or self._font_color_invalid
            or number_invalid
        )
        if self._saving:
            return
        if self.save_button is not None:
            self.save_button.setEnabled(
                dirty and not self._font_color_invalid and not number_invalid
            )
            self.save_button.setText(
                "Retry" if self._last_save_error else "Save changes"
            )
        if hasattr(self, "save_shortcut"):
            self.save_shortcut.setEnabled(
                dirty and not self._font_color_invalid and not number_invalid
            )
        if hasattr(self, "revert_button"):
            self.revert_button.setEnabled(dirty)
        if self._last_save_error:
            self.footer.set_error(
                self._last_save_error,
                self._last_save_error_detail,
            )
        else:
            self.footer.set_error()
        if dirty:
            if self._font_color_invalid or number_invalid:
                count = max(1, len(changed_paths))
                error_count = int(self._font_color_invalid) + sum(
                    1
                    for field in self._number_fields()
                    if not field.is_valid()
                )
                self._set_status(
                    "validation-error",
                    "Fix {} error{} to save".format(
                        max(1, error_count),
                        "" if error_count == 1 else "s",
                    ),
                )
            else:
                count = len(changed_paths) + (1 if manual_quote_dirty else 0)
                self._set_status(
                    "dirty",
                    "{} unsaved change{}".format(count, "" if count == 1 else "s"),
                )
        else:
            self._set_status("clean", "")
        self._update_reset_visibility()

    def _number_fields(self) -> List[Any]:
        return [
            field
            for field in (
                getattr(self, "retention_target", None),
                getattr(self, "forecast_days", None),
                getattr(self, "font_size", None),
            )
            if isinstance(field, SuffixNumberField)
        ]

    def _number_fields_are_valid(self) -> bool:
        return all(field.is_valid() for field in self._number_fields())

    def _set_status(self, state: str, text: str) -> None:
        self.status_label.setProperty("state", state)
        self.footer.set_status(state, text)
        self.status_label.setAccessibleDescription(text)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def _clear_saved_status(self) -> None:
        """Clear transient save feedback while this dialog still owns the timer."""

        if self.status_label.property("state") == "saved":
            self._set_status("clean", "")

    def _clear_discarded_status(self) -> None:
        if self.status_label.property("state") == "discarded":
            self._set_status("clean", "")

    def _update_reset_visibility(self) -> None:
        for section, button in self.section_resets.items():
            button.setEnabled(
                self.draft.scope_differs_from_defaults(section)
                or self._scope_has_visual_error(section)
            )

    def _scope_has_visual_error(self, scope: str) -> bool:
        """Return whether a card owns an invalid value visible in its controls."""

        if scope in {"study_metrics", "dashboard"}:
            return not self.retention_target.is_valid()
        if scope in {"calendar_range", "calendar"}:
            return not self.forecast_days.is_valid()
        if scope in {"bible_appearance", "bible_verse"}:
            return self._font_color_invalid or not self.font_size.is_valid()
        return False

    def _request_revert_changes(self) -> None:
        if self._saving:
            return
        if not self._has_staged_destructive_deletions():
            self._revert_changes()
            return
        self._show_prompt(
            "Discard deleted items?",
            "Discarding will restore the events or verses deleted in this draft.",
            [
                ("Cancel", "secondary", lambda: None),
                ("Discard changes", "danger", self._revert_changes),
            ],
            lambda: None,
        )

    def _has_staged_destructive_deletions(self) -> bool:
        baseline_events = {
            str(item.get("id", ""))
            for item in self.draft.baseline.get("events", {}).get("items", [])
            if isinstance(item, Mapping)
        }
        staged_events = {
            str(item.get("id", ""))
            for item in self.staged.get("events", {}).get("items", [])
            if isinstance(item, Mapping)
        }
        if baseline_events - staged_events:
            return True
        return bool(self._staged_deleted_quotes)

    def _revert_changes(self) -> None:
        if self._saving:
            return
        view_state = self._capture_transient_view_state()
        quote_feedback = self.quote_current_feedback.text()
        retain_quote_export_feedback = bool(
            quote_feedback.startswith("Exported verse library edits to ")
            or quote_feedback.startswith("Could not export verse library edits.")
        )
        baseline = deepcopy(self.draft.baseline)
        self.pending_manual_quote = None
        self._pending_manual_quote_index = None
        self._font_color_invalid = False
        self._last_save_error = ""
        self._last_save_error_detail = ""
        self._staged_deleted_quotes.clear()
        self._clear_undo_state()
        self._clear_event_feedback()
        self.draft.replace_values(baseline)
        self.staged = deepcopy(self.draft.values)
        self.quotes = list(self.staged["bible"]["quotes"])
        self._saved_current_quote = self._read_current_quote(self.staged)
        self._apply_config_to_widgets(self.staged)
        if retain_quote_export_feedback:
            self.quote_current_feedback.setText(quote_feedback)
        self._restore_transient_view_state(view_state)
        self._sync_draft()
        self._set_status("discarded", "Changes discarded")
        self.discarded_status_timer.start()

    def _reset_current_section(self) -> None:
        self._reset_card(self.current_section, SECTION_LABELS.get(self.current_section, "Section"))

    def _reset_card(self, scope: str, label: str) -> None:
        self._sync_draft()
        view_state = self._capture_transient_view_state()
        snapshot = self.draft.scope_snapshot(scope)
        if not snapshot:
            return
        visual_state = self._capture_reset_visual_state(scope)
        if not self.draft.reset_card(scope):
            return
        self._clear_undo_state()
        self._undo_record = {
            "kind": "reset",
            "scope": scope,
            "snapshot": snapshot,
            "visual_state": visual_state,
        }
        self.staged = deepcopy(self.draft.values)
        self._apply_config_to_widgets(self.staged, scope=scope)
        self._sync_draft()
        self._restore_transient_view_state(view_state)
        self.undo_message.setText("{} reset to defaults.".format(label))
        self.undo_toast.show()

    def _undo_reset(self) -> None:
        if self._saving:
            return
        record = self._undo_record
        if record is None:
            return
        self._sync_draft()
        view_state = self._capture_transient_view_state()
        self._clear_undo_state()
        if record.get("kind") == "reset":
            scope = str(record.get("scope", ""))
            snapshot = record.get("snapshot")
            if not isinstance(snapshot, Mapping):
                return
            if not self.draft.restore_scope(scope, snapshot):
                return
            self.staged = deepcopy(self.draft.values)
            self._apply_config_to_widgets(self.staged, scope=scope)
            visual_state = record.get("visual_state")
            if isinstance(visual_state, Mapping):
                self._restore_reset_visual_state(scope, visual_state)
            if scope in {"bible_rotation", "bible_verse"}:
                self._refresh_quote_list()
            self._sync_draft()
            self._restore_transient_view_state(view_state)
            return
        if record.get("kind") == "event_delete":
            event = record["event"]
            items = self.staged["events"]["items"]
            if not any(item["id"] == event["id"] for item in items):
                items.insert(record["index"], event)
                self._clear_event_feedback()
                self._refresh_event_lists(
                    select_event_id=event["id"],
                    select_archived=bool(event["archived"]),
                )
            return
        if record.get("kind") != "event_archive":
            return
        event_id = str(record.get("event_id", ""))
        event = next(
            (
                item
                for item in self.staged["events"]["items"]
                if str(item.get("id", "")) == event_id
            ),
            None,
        )
        values = record.get("values")
        if event is None or not isinstance(values, Mapping):
            return
        self._clear_event_feedback()
        event["archived"] = bool(values.get("archived", False))
        event["archived_at"] = str(values.get("archived_at", ""))
        self._refresh_event_lists(
            select_event_id=event_id,
            select_archived=bool(event["archived"]),
        )

    def _clear_undo_state(self) -> None:
        self._undo_record = None
        if hasattr(self, "undo_toast"):
            self.undo_toast.hide()

    def _capture_reset_visual_state(self, scope: str) -> Dict[str, Any]:
        state: Dict[str, Any] = {}
        if scope in {"study_metrics", "dashboard", "home_screen_legacy"}:
            state["retention_text"] = self.retention_target.editor.text()
        if scope in {"calendar_range", "calendar"}:
            state["forecast_text"] = self.forecast_days.editor.text()
        if scope in {"calendar_display", "calendar"}:
            state["week_start_touched"] = self._week_start_touched
        if scope in {"bible_appearance", "bible_verse"}:
            state.update(
                font_size_value=self.font_size.value(),
                font_color_text=self.font_color.text(),
                font_color_invalid=self._font_color_invalid,
                font_family_touched=self._font_family_touched,
            )
        if scope in {"bible_rotation", "bible_verse"}:
            state.update(
                pending_manual_quote=self.pending_manual_quote,
                pending_manual_quote_index=self._pending_manual_quote_index,
            )
        return state

    def _restore_reset_visual_state(
        self,
        scope: str,
        state: Mapping[str, Any],
    ) -> None:
        previous_building = self._building
        self._building = True
        try:
            if "retention_text" in state:
                self.retention_target.editor.setText(str(state["retention_text"]))
            if "forecast_text" in state:
                self.forecast_days.editor.setText(str(state["forecast_text"]))
            if "week_start_touched" in state:
                self._week_start_touched = bool(state["week_start_touched"])
            if scope in {"bible_appearance", "bible_verse"}:
                if "font_size_value" in state:
                    self.font_size.setValue(int(state["font_size_value"]))
                if "font_color_text" in state:
                    self.font_color.setText(str(state["font_color_text"]))
                self._font_color_invalid = bool(
                    state.get("font_color_invalid", False)
                )
                self._font_family_touched = bool(
                    state.get("font_family_touched", False)
                )
            if scope in {"bible_rotation", "bible_verse"}:
                pending = state.get("pending_manual_quote")
                self.pending_manual_quote = (
                    str(pending) if isinstance(pending, str) else None
                )
                pending_index = state.get("pending_manual_quote_index")
                self._pending_manual_quote_index = (
                    int(pending_index) if isinstance(pending_index, int) else None
                )
        finally:
            self._building = previous_building
        if scope in {"bible_appearance", "bible_verse"}:
            self._update_color_swatch()

    def _read_current_quote(self, config: Mapping[str, Any]) -> str:
        bible = config.get("bible", {})
        if not isinstance(bible, Mapping):
            return ""
        quotes = bible.get("quotes", [])
        if not isinstance(quotes, list):
            return ""
        accessor = getattr(getattr(self.controller, "rotator", None), "current_quote", None)
        if not callable(accessor):
            return ""
        try:
            return str(accessor(list(quotes), str(bible.get("rotation_mode", "daily"))))
        except Exception:
            return ""

    def _week_start_changed(self, *_args: object) -> None:
        if not self._building:
            self._week_start_touched = True

    @staticmethod
    def _set_combo_data(combo: QWidget, value: object) -> None:
        if isinstance(combo, SegmentedControl):
            combo.setValue(value)
            return
        if isinstance(combo, HistoryRangeCombo):
            combo.set_choice(str(value))
            return
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _apply_config_to_widgets(
        self,
        config: Mapping[str, Any],
        scope: str = "",
    ) -> None:
        """Hydrate all controls, or only the controls owned by one Reset card."""

        full = not scope
        appearance_scopes = {"appearance"}
        study_scopes = {"study_metrics", "dashboard", "home_screen_legacy"}
        calendar_display_scopes = {"calendar_display", "calendar"}
        calendar_range_scopes = {"calendar_range", "calendar"}
        local_data_scopes = {"local_data", "dashboard"}
        bible_appearance_scopes = {"bible_appearance", "bible_verse"}
        bible_rotation_scopes = {"bible_rotation", "bible_verse"}
        previous_building = self._building
        self._building = True
        try:
            heatmap = config["heatmap"]
            bible = config["bible"]
            if full or scope in appearance_scopes:
                appearance = config["appearance"]
                self._set_combo_data(self.preset, appearance["preset"])
                self._set_combo_data(self.mode, appearance["mode"])
                self.opacity.setValue(int(appearance["opacity"]))
                self.blur.setValue(int(appearance.get("blur", 12)))
                self.text_scale.setValue(int(appearance["text_scale"]))
                self._heatmap_preset_preferences = deepcopy(
                    heatmap.get("presets_by_theme", {})
                )
                self._update_glass_controls()
                self._refresh_heatmap_preset_options()
            if full or scope in {"dashboard", "panel_placement", "home_screen_legacy"}:
                self._set_combo_data(
                    self.home_screen_position,
                    config["home_screen"]["position"],
                )
            if full or scope in study_scopes:
                self._set_combo_data(self.pace_unit, config["study"]["pace_unit"])
                self.retention_target.setValue(
                    int(config["study"].get("retention_target", 80))
                )
                self.include_rescheduled.setChecked(
                    bool(config["new_cards"]["include_rescheduled"])
                )
            if full or scope in calendar_display_scopes:
                self._set_combo_data(self.calendar_view, heatmap["calendar_view"])
                self._legacy_week_start_value = str(heatmap["week_start"])
                self._week_start_touched = False
                self._set_combo_data(self.week_start, self._legacy_week_start_value)
            if full or scope in calendar_range_scopes:
                history_choice = history_range_choice(
                    heatmap.get("history_days", 0),
                    heatmap.get("ignore_before", ""),
                )
                self._set_combo_data(self.history_range, history_choice)
                self.forecast_days.setValue(int(heatmap["forecast_days"]))
                self.show_forecast.setChecked(bool(heatmap["show_due_forecast"]))
                parsed = QDate.fromString(
                    str(heatmap["ignore_before"]),
                    "yyyy-MM-dd",
                )
                self.ignore_before.setDate(
                    parsed if parsed.isValid() else QDate.currentDate()
                )
                self._update_forecast_range_visibility()
                self._update_history_range_visibility()
            if full or scope in local_data_scopes:
                self.exclude_reschedules.setChecked(
                    bool(heatmap["exclude_manual_reschedules"])
                )
                self.exclude_deleted.setChecked(
                    bool(heatmap["exclude_deleted_cards"])
                )
                self._apply_deck_exclusions(heatmap["excluded_deck_ids"])
                self._update_deck_exclusion_summary()
            if full:
                self._set_combo_data(self.event_sort, config["events"]["sort"])
            if full or scope in bible_appearance_scopes:
                family_name = (
                    str(bible["font_family"])
                    .split(",", 1)[0]
                    .strip()
                    .strip('"\'')
                )
                self._select_saved_font_family(family_name)
                self.font_size.setValue(
                    int(str(bible["font_size"]).replace("px", ""))
                )
                self.font_color_value = str(bible["font_color"])
                self._font_color_invalid = False
                self.font_color.setText(self.font_color_value.upper())
                self.theme_color.setValue(
                    "theme" if bible["theme_aware_color"] else "custom"
                )
                self._font_family_touched = False
            if full or scope in bible_rotation_scopes:
                self._set_combo_data(self.rotation, bible["rotation_mode"])
                self._update_rotation_help()
                self._update_quote_actions()
            if full:
                self.quotes = list(bible["quotes"])
                self.pending_manual_quote = None
                self._pending_manual_quote_index = None
                self._refresh_event_lists()
                self._refresh_quote_list()
        finally:
            self._building = previous_building
        if full or scope in appearance_scopes or scope in bible_appearance_scopes:
            self._update_color_swatch()

    def _walk_deck_items(self) -> List[QTreeWidgetItem]:
        items: List[QTreeWidgetItem] = []
        pending = [
            self.deck_tree.topLevelItem(row)
            for row in range(self.deck_tree.topLevelItemCount() - 1, -1, -1)
        ]
        while pending:
            item = pending.pop()
            items.append(item)
            pending.extend(
                item.child(row) for row in range(item.childCount() - 1, -1, -1)
            )
        return items

    @staticmethod
    def _deck_item_is_checkable(item: QTreeWidgetItem) -> bool:
        return bool(item.flags() & Qt.ItemFlag.ItemIsUserCheckable)

    def _new_deck_item(
        self,
        parent: Optional[QTreeWidgetItem],
        label: str,
        path: str,
    ) -> QTreeWidgetItem:
        item = QTreeWidgetItem(parent if parent is not None else self.deck_tree, [label])
        item.setFlags(
            item.flags()
            | Qt.ItemFlag.ItemIsUserCheckable
            | Qt.ItemFlag.ItemIsEnabled
            | Qt.ItemFlag.ItemIsSelectable
        )
        item.setCheckState(0, Qt.CheckState.Unchecked)
        item.setData(0, DECK_PATH_ROLE, path)
        item.setData(0, DECK_FILTER_MATCH_ROLE, True)
        accessible_path = path.replace("::", " › ")
        item.setData(0, Qt.ItemDataRole.AccessibleTextRole, accessible_path)
        item.setData(
            0,
            Qt.ItemDataRole.AccessibleDescriptionRole,
            "Full deck path: {}".format(accessible_path),
        )
        item.setData(0, SETTINGS_ROW_PRIMITIVE_ROLE, _settings_primitive("list-or-table-row"))
        item.setData(0, SETTINGS_ROW_FOCUS_RING_ROLE, FOCUS_RING_PX)
        item.setData(0, SETTINGS_ROW_FOCUS_OFFSET_ROLE, FOCUS_RING_OFFSET_PX)
        item.setToolTip(0, path)
        return item

    def _populate_deck_tree(self, excluded_ids: object) -> None:
        self.deck_tree.clear()
        self._deck_items_by_id.clear()
        self._deck_unavailable_group = None
        by_path: Dict[str, QTreeWidgetItem] = {}
        try:
            decks = mw.col.decks.all_names_and_ids() if mw.col else []
        except Exception:
            decks = []
        for deck in sorted(
            decks,
            key=lambda value: str(getattr(value, "name", "")).casefold(),
        ):
            full_name = str(getattr(deck, "name", "")).strip()
            try:
                deck_id = int(getattr(deck, "id", 0))
            except (TypeError, ValueError, OverflowError):
                continue
            if not full_name or deck_id <= 0:
                continue
            parent: Optional[QTreeWidgetItem] = None
            path_parts: List[str] = []
            for part in full_name.split("::"):
                path_parts.append(part)
                path = "::".join(path_parts)
                item = by_path.get(path)
                if item is None:
                    item = self._new_deck_item(parent, part, path)
                    by_path[path] = item
                parent = item
            if parent is not None:
                parent.setData(0, Qt.ItemDataRole.UserRole, deck_id)
                self._deck_items_by_id[deck_id] = parent
        self._apply_deck_exclusions(excluded_ids)
        self.deck_tree.collapseAll()
        _apply_view_row_targets(self.deck_tree)
        self._fit_deck_tree()

    def _fit_deck_tree(self) -> None:
        visible_rows = 0

        def visit(item: QTreeWidgetItem, parent_expanded: bool) -> None:
            nonlocal visible_rows
            if item.isHidden() or not parent_expanded:
                return
            visible_rows += 1
            expanded = item.isExpanded()
            for row in range(item.childCount()):
                visit(item.child(row), expanded)

        for row in range(self.deck_tree.topLevelItemCount()):
            visit(self.deck_tree.topLevelItem(row), True)
        row_height = _row_target_height(self.deck_tree)
        self.deck_tree.setFixedHeight(max(row_height + 8, min(7, visible_rows) * row_height + 8))

    def _set_deck_subtree_state(
        self,
        item: QTreeWidgetItem,
        state: Qt.CheckState,
    ) -> None:
        if self._deck_item_is_checkable(item):
            item.setCheckState(0, state)
        for row in range(item.childCount()):
            self._set_deck_subtree_state(item.child(row), state)

    def _recalculate_deck_item(self, item: QTreeWidgetItem) -> Qt.CheckState:
        child_states = [
            self._recalculate_deck_item(item.child(row))
            for row in range(item.childCount())
            if self._deck_item_is_checkable(item.child(row))
        ]
        if child_states and self._deck_item_is_checkable(item):
            if all(state == Qt.CheckState.Checked for state in child_states):
                item.setCheckState(0, Qt.CheckState.Checked)
            elif all(state == Qt.CheckState.Unchecked for state in child_states):
                item.setCheckState(0, Qt.CheckState.Unchecked)
            else:
                item.setCheckState(0, Qt.CheckState.PartiallyChecked)
        return item.checkState(0) if self._deck_item_is_checkable(item) else Qt.CheckState.Unchecked

    def _recalculate_deck_tree(self) -> None:
        for row in range(self.deck_tree.topLevelItemCount()):
            self._recalculate_deck_item(self.deck_tree.topLevelItem(row))

    def _ensure_unavailable_decks(self, deck_ids: List[int]) -> None:
        if self._deck_unavailable_group is not None:
            index = self.deck_tree.indexOfTopLevelItem(self._deck_unavailable_group)
            if index >= 0:
                self.deck_tree.takeTopLevelItem(index)
            self._deck_unavailable_group = None
        if not deck_ids:
            return
        group = QTreeWidgetItem(self.deck_tree, ["Unavailable"])
        group.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        group.setData(0, DECK_PATH_ROLE, "Unavailable")
        group.setData(0, DECK_FILTER_MATCH_ROLE, True)
        group.setData(0, Qt.ItemDataRole.AccessibleTextRole, "Unavailable decks")
        group.setData(
            0,
            Qt.ItemDataRole.AccessibleDescriptionRole,
            "Saved deck exclusions that are unavailable in this collection.",
        )
        group.setData(0, SETTINGS_ROW_PRIMITIVE_ROLE, _settings_primitive("list-or-table-row"))
        group.setData(0, SETTINGS_ROW_FOCUS_RING_ROLE, FOCUS_RING_PX)
        group.setData(0, SETTINGS_ROW_FOCUS_OFFSET_ROLE, FOCUS_RING_OFFSET_PX)
        group.setToolTip(0, "Stored deck identifiers that are not available in this collection")
        for position, deck_id in enumerate(sorted(deck_ids), start=1):
            item = self._new_deck_item(
                group,
                "Unavailable deck {}".format(position),
                "Unavailable deck {}".format(position),
            )
            item.setData(0, Qt.ItemDataRole.UserRole, deck_id)
            item.setData(0, DECK_UNAVAILABLE_ROLE, True)
            item.setCheckState(0, Qt.CheckState.Checked)
        self._deck_unavailable_group = group

    def _apply_deck_exclusions(self, excluded_ids: object) -> None:
        parsed: List[int] = []
        if isinstance(excluded_ids, list):
            for value in excluded_ids:
                try:
                    deck_id = int(value)
                except (TypeError, ValueError, OverflowError):
                    continue
                if deck_id > 0 and deck_id not in parsed:
                    parsed.append(deck_id)
        self._updating_deck_tree = True
        try:
            self._ensure_unavailable_decks(
                [deck_id for deck_id in parsed if deck_id not in self._deck_items_by_id]
            )
            for item in self._walk_deck_items():
                if self._deck_item_is_checkable(item):
                    item.setCheckState(0, Qt.CheckState.Unchecked)
            for deck_id in parsed:
                item = self._deck_items_by_id.get(deck_id)
                if item is None and self._deck_unavailable_group is not None:
                    for row in range(self._deck_unavailable_group.childCount()):
                        candidate = self._deck_unavailable_group.child(row)
                        if int(candidate.data(0, Qt.ItemDataRole.UserRole)) == deck_id:
                            item = candidate
                            break
                if item is not None:
                    self._set_deck_subtree_state(item, Qt.CheckState.Checked)
            self._recalculate_deck_tree()
        finally:
            self._updating_deck_tree = False
        _apply_view_row_targets(self.deck_tree)

    def _deck_item_changed(self, item: QTreeWidgetItem, _column: int) -> None:
        if self._updating_deck_tree or not self._deck_item_is_checkable(item):
            return
        state = item.checkState(0)
        if state == Qt.CheckState.PartiallyChecked:
            return
        self._updating_deck_tree = True
        try:
            self._set_deck_subtree_state(item, state)
            parent = item.parent()
            while parent is not None:
                self._recalculate_deck_item(parent)
                parent = parent.parent()
        finally:
            self._updating_deck_tree = False
        self._update_deck_exclusion_summary()

    def _minimal_excluded_deck_ids(self) -> List[int]:
        selected: List[int] = []
        for item in self._walk_deck_items():
            deck_id = item.data(0, Qt.ItemDataRole.UserRole)
            if not isinstance(deck_id, int) or item.checkState(0) != Qt.CheckState.Checked:
                continue
            parent = item.parent()
            covered = False
            while parent is not None:
                parent_id = parent.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(parent_id, int) and parent.checkState(0) == Qt.CheckState.Checked:
                    covered = True
                    break
                parent = parent.parent()
            if not covered:
                selected.append(deck_id)
        return selected

    def _set_visible_decks(self, state: Qt.CheckState) -> None:
        self._updating_deck_tree = True
        try:
            for item in self._walk_deck_items():
                if (
                    self._deck_item_is_checkable(item)
                    and not item.isHidden()
                    and bool(item.data(0, DECK_FILTER_MATCH_ROLE))
                ):
                    self._set_deck_subtree_state(item, state)
            self._recalculate_deck_tree()
        finally:
            self._updating_deck_tree = False
        self._update_deck_exclusion_summary()

    def _remove_unavailable_deck_exclusions(self) -> None:
        group = self._deck_unavailable_group
        if group is None:
            return
        self._updating_deck_tree = True
        try:
            for row in range(group.childCount()):
                child = group.child(row)
                if self._deck_item_is_checkable(child):
                    child.setCheckState(0, Qt.CheckState.Unchecked)
        finally:
            self._updating_deck_tree = False
        index = self.deck_tree.indexOfTopLevelItem(group)
        if index >= 0:
            self.deck_tree.takeTopLevelItem(index)
        self._deck_unavailable_group = None
        self._update_deck_exclusion_summary()

    def _update_deck_exclusion_summary(self, *_args: object) -> None:
        excluded_ids = self._minimal_excluded_deck_ids()
        self._excluded_deck_ids = excluded_ids
        shown = 0
        shown_excluded = 0
        for item in self._walk_deck_items():
            deck_id = item.data(0, Qt.ItemDataRole.UserRole)
            if (
                isinstance(deck_id, int)
                and not item.isHidden()
                and bool(item.data(0, DECK_FILTER_MATCH_ROLE))
            ):
                shown += 1
                if item.checkState(0) == Qt.CheckState.Checked:
                    shown_excluded += 1
        self.deck_count.setText(f"{len(excluded_ids)} selected")
        self.deck_exclusion_summary.setText(
            "{} deck exclusion{} · {} of {} filtered decks excluded".format(
                len(excluded_ids),
                "" if len(excluded_ids) == 1 else "s",
                shown_excluded,
                shown,
            )
        )
        self.deck_exclusion_summary.setAccessibleDescription(
            self.deck_exclusion_summary.text()
        )
        if hasattr(self, "remove_unavailable_decks"):
            self.remove_unavailable_decks.setVisible(
                self._deck_unavailable_group is not None
                and self._deck_unavailable_group.childCount() > 0
            )
        if hasattr(self, "deck_tree"):
            self._fit_deck_tree()
        self._settings_changed()

    def _filter_decks(self, value: str) -> None:
        needle = value.strip().casefold()
        if needle:
            self.deck_toggle.setChecked(True)

        def visit(item: QTreeWidgetItem) -> bool:
            path = str(item.data(0, DECK_PATH_ROLE) or item.text(0))
            own_match = not needle or needle in path.casefold()
            child_match = False
            for row in range(item.childCount()):
                child_match = visit(item.child(row)) or child_match
            visible = own_match or child_match
            item.setHidden(not visible)
            item.setData(0, DECK_FILTER_MATCH_ROLE, own_match)
            if needle and child_match:
                item.setExpanded(True)
            return visible

        for row in range(self.deck_tree.topLevelItemCount()):
            visit(self.deck_tree.topLevelItem(row))
        if not needle:
            self.deck_tree.collapseAll()
        self._fit_deck_tree()
        self._update_deck_exclusion_summary()

    def _choose_font_color(self) -> None:
        selected = QColorDialog.getColor(parent=self, title="Choose Bible verse color")
        if not selected.isValid():
            return
        self._font_color_invalid = False
        self.font_color_value = selected.name().upper()
        self.font_color.setText(self.font_color_value.upper())
        self._update_color_swatch()
        self._settings_changed()

    def _font_color_edited(self) -> None:
        candidate = self.font_color.text().strip()
        if re.fullmatch(r"#[0-9A-Fa-f]{6}", candidate):
            self._font_color_invalid = False
            self.font_color_value = candidate.upper()
            self.font_color.setText(candidate.upper())
            self._update_color_swatch()
            self._settings_changed()
        else:
            self._font_color_invalid = True
            self._update_color_swatch()
            self._update_dirty_state()

    def _font_color_text_changed(self, value: str) -> None:
        if self._building:
            return
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value.strip()):
            self._font_color_invalid = self.theme_color.value("theme") == "custom"
            self._update_color_swatch()
            self._update_dirty_state()
            return
        self._font_color_invalid = False
        candidate = value.strip().upper()
        if candidate == self.font_color_value.upper():
            return
        self.font_color_value = candidate
        self._update_color_swatch()
        self._settings_changed()

    def _font_family_changed(self, *_args: object) -> None:
        if self._building:
            return
        self._font_family_touched = True
        self._settings_changed()

    def _select_saved_font_family(self, family_name: str) -> None:
        previous = getattr(self, "_unavailable_font_label", "")
        if previous:
            previous_index = self.font_family.findText(previous)
            if previous_index >= 0:
                self.font_family.removeItem(previous_index)
        self._unavailable_font_label = ""
        index = self.font_family.findText(family_name, Qt.MatchFlag.MatchFixedString)
        if index >= 0:
            self.font_family.setCurrentIndex(index)
            self.font_family.setToolTip(
                "Applies only to verse body and reference text."
            )
            return
        label = "{} — Unavailable on this device".format(family_name or "Saved font")
        try:
            self.font_family.insertItem(0, label)
            self.font_family.setCurrentIndex(0)
            self._unavailable_font_label = label
        except Exception:
            pass
        self.font_family.setToolTip(
            "{}; the dashboard uses its safe Georgia/serif fallback until you choose an installed font.".format(
                label
            )
        )
        self.font_family.setAccessibleDescription(self.font_family.toolTip())

    def _settings_changed(self, *_args: object) -> None:
        """Synchronize native control changes without timers or secondary UI."""

        if self._building:
            return
        self._sync_draft()

    def _gather(self) -> Dict[str, Any]:
        # replace_values owns normalization and deep copying. Keep the large
        # verse/event collections read-only until then.
        config = {key: dict(value) if isinstance(value, dict) else value for key, value in self.staged.items()}
        config["appearance"].update(
            preset=_combo_value(self.preset, "Sapphire Glass"),
            mode=_combo_value(self.mode, "auto"),
            opacity=self.opacity.value(),
            blur=self.blur.value(),
            text_scale=self.text_scale.value(),
        )
        config["home_screen"]["position"] = _combo_value(
            self.home_screen_position,
            "top",
        )
        config["study"].update(
            pace_unit=_combo_value(self.pace_unit, "seconds_per_card"),
            retention_target=self.retention_target.value(),
        )
        config["new_cards"].update(include_rescheduled=self.include_rescheduled.isChecked())
        excluded = self._excluded_deck_ids
        history_days, ignore_before = history_range_values(
            _combo_value(self.history_range, "all"),
            self.ignore_before.date().toString("yyyy-MM-dd"),
        )
        # Older configurations can combine both limits. Preserve that pair
        # when the user edits an unrelated preference.
        if ignore_before and ignore_before == config["heatmap"].get("ignore_before"):
            history_days = config["heatmap"].get("history_days", 0)
        config["heatmap"].update(
            calendar_view=_combo_value(self.calendar_view, "year"),
            week_start=int(
                _combo_value(self.week_start, "0")
                if self._week_start_touched
                else self._legacy_week_start_value
            ),
            history_days=history_days,
            forecast_days=self.forecast_days.value(),
            ignore_before=ignore_before,
            exclude_manual_reschedules=self.exclude_reschedules.isChecked(),
            exclude_deleted_cards=self.exclude_deleted.isChecked(),
            excluded_deck_ids=excluded,
            show_due_forecast=self.show_forecast.isChecked(),
            presets_by_theme=deepcopy(self._heatmap_preset_preferences),
        )
        config["events"]["sort"] = _combo_value(self.event_sort, "ascending")
        selected_family = self.font_family.currentFont().family()
        staged_family = str(config["bible"].get("font_family", selected_family))
        font_family = font_family_value(
            staged_family,
            selected_family,
            self._font_family_touched,
        )
        config["bible"].update(
            quotes=list(self.quotes),
            font_family=font_family,
            font_size="{}px".format(self.font_size.value()),
            font_color=self.font_color_value,
            theme_aware_color=self.theme_color.value("theme") == "theme",
            rotation_mode=_combo_value(self.rotation, "daily"),
        )
        return config

    def _selected_event(self) -> Optional[MutableMapping[str, Any]]:
        widget = self.active_events if self.event_tabs.currentIndex() == 0 else self.archived_events
        item = widget.currentItem()
        event_id = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        for event in self.staged["events"]["items"]:
            if str(event.get("id")) == str(event_id): return event
        return None

    def _refresh_event_lists(
        self,
        *_args: object,
        select_event_id: Optional[str] = None,
        select_archived: Optional[bool] = None,
    ) -> None:
        previously_selected = self._selected_event() if hasattr(self, "event_tabs") else None
        if select_event_id is None and previously_selected is not None:
            select_event_id = str(previously_selected.get("id"))
            select_archived = bool(previously_selected.get("archived"))
        self.active_events.clear()
        self.archived_events.clear()
        baseline_items = {str(item["id"]): item for item in self.draft.baseline["events"]["items"]}
        sort_value = _combo_value(self.event_sort, "ascending") if hasattr(self, "event_sort") else "ascending"
        if sort_value == "name":
            events = sorted(
                self.staged["events"]["items"],
                key=lambda item: (
                    str(item.get("name", "")).casefold(),
                    str(item.get("date", "")),
                    str(item.get("id", "")),
                ),
            )
        else:
            events = sorted(
                self.staged["events"]["items"],
                key=lambda item: (
                    str(item.get("date", "")),
                    str(item.get("name", "")).casefold(),
                    str(item.get("id", "")),
                ),
                reverse=sort_value == "descending",
            )
        for event in events:
            event_id = str(event["id"])
            status = self._event_stage_status(event, baseline_items)
            item = SettingsTableRow([""], event["id"], [event["name"]])
            item.setData(0, EVENT_DATE_ROLE, event["date"])
            item.setData(0, EVENT_NAME_ROLE, event["name"])
            item.setData(0, EVENT_STATUS_ROLE, status)
            tree = self.archived_events if event.get("archived") else self.active_events
            tree.addTopLevelItem(item)
            archived = bool(event.get("archived"))
            row_widget = EventRowWidget(
                tree, item, event, status,
                lambda action, key=event_id, was_archived=archived: self._invoke_event_action(key, was_archived, action),
            )
            row_height = _event_row_target_height(tree, row_widget)
            row_widget.setFixedHeight(row_height)
            item.setSizeHint(0, QSize(1, row_height))
            tree.setItemWidget(item, 0, row_widget)
        self._settings_changed()
        self._reconcile_event_feedback()
        if select_event_id is not None:
            self._select_event_id(select_event_id, bool(select_archived))
        self._filter_event_lists()

    def _filter_event_lists(self, *_args: object) -> None:
        # Searching changes only visibility. Rebuilding or normalizing events
        # here would also lose the selection and keyboard focus on every key.
        needle = self.event_search.text().strip().casefold()
        for tree in (self.active_events, self.archived_events):
            count = 0
            months = set()
            for row in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(row)
                date = item.data(0, EVENT_DATE_ROLE)
                matched = (
                    not needle or needle in item.data(0, EVENT_NAME_ROLE).casefold()
                    or needle in date or needle in _display_date(date).casefold()
                )
                item.setHidden(not matched)
                if matched:
                    count += 1
                    months.add(date[:7])
            tree.setProperty("matchingRows", count)
            label = ""
            if len(months) == 1:
                date = QDate.fromString(next(iter(months)) + "-01", "yyyy-MM-dd")
                label = QLocale.system().toString(date, "MMMM yyyy").upper()
            tree.setProperty("period", label)
            self._fit_event_tree(tree)
        self._update_event_actions()

    def _baseline_event(self, event_id: str) -> Optional[Mapping[str, Any]]:
        return next((event for event in self.draft.baseline["events"]["items"]
                     if str(event["id"]) == event_id), None)

    def _event_stage_status(
        self, event: Mapping[str, Any], baseline_items: Optional[Mapping[str, Mapping[str, Any]]] = None
    ) -> str:
        key = str(event.get("id", ""))
        baseline = baseline_items.get(key) if baseline_items is not None else self._baseline_event(key)
        if baseline is None:
            return "New"
        if any(
            str(event.get(key, "")) != str(baseline.get(key, ""))
            for key in ("name", "date")
        ):
            return "Edited"
        if bool(event.get("archived")) != bool(baseline.get("archived")):
            return "Archived" if event.get("archived") else "Restored"
        return ""

    def _event_items_differ_from_baseline(self) -> bool:
        return (
            self.staged.get("events", {}).get("items", [])
            != self.draft.baseline.get("events", {}).get("items", [])
        )

    def _reconcile_event_feedback(self) -> None:
        if (
            hasattr(self, "event_action_feedback")
            and not self._event_items_differ_from_baseline()
            and "Save to keep" in self.event_action_feedback.text()
        ):
            self._clear_event_feedback()

    def _invoke_event_action(self, event_id: str, archived: bool, action: str) -> None:
        if self._saving:
            return
        if not self._select_event_id(event_id, archived):
            return
        if action == "edit":
            self._edit_event()
        elif action == "archive":
            self._toggle_event_archive()
        elif action == "delete":
            self._delete_event()

    def _select_event_id(self, event_id: str, archived: bool) -> bool:
        self.event_tabs.setCurrentIndex(1 if archived else 0)
        widget = self.archived_events if archived else self.active_events
        for row in range(widget.topLevelItemCount()):
            item = widget.topLevelItem(row)
            if str(item.data(0, Qt.ItemDataRole.UserRole)) == str(event_id):
                widget.setCurrentItem(item)
                widget.scrollToItem(item)
                return True
        return False

    def _update_event_actions(self, *_args: object) -> None:
        archived = self.event_tabs.currentIndex() == 1
        tree = self.archived_events if archived else self.active_events
        count = int(tree.property("matchingRows") or 0)
        self.active_events.setVisible(count > 0 and not archived)
        self.archived_events.setVisible(count > 0 and archived)
        self.event_summary.setVisible(count > 0)
        self.event_rule.setVisible(count > 0)
        self.event_empty_state.setVisible(count == 0)
        query = bool(self.event_search.text().strip())
        if count:
            category = "ARCHIVED" if archived else "UPCOMING"
            self.event_period.setText(tree.property("period") or category)
            self.event_result_summary.setText(
                f"{count} {'matching ' if query else ''}event{'s' if count != 1 else ''}"
            )
        elif query:
            self.event_empty_title.setText("No matching events")
            self.event_empty_copy.setText("Try another name or date.")
        elif archived:
            self.event_empty_title.setText("No archived events")
            self.event_empty_copy.setText("Past events and dates you archive will appear here.")
        else:
            self.event_empty_title.setText("No upcoming events")
            self.event_empty_copy.setText("Add a date to mark it on your study calendar.")
        self.event_empty_clear.setVisible(query)
        self.event_empty_add.setVisible(not query and not archived)
        self.event_toolbar_add.setVisible(bool(count or archived or query))

    def _select_event_date(self, selected_date: str) -> None:
        self.selected_event_date = selected_date
        self.event_search.clear()
        display_date = _display_date(selected_date)
        self.event_date_context.setText("Selected date · {}".format(display_date))
        self.event_date_context.show()
        self.event_empty_add.setAccessibleName(
            "Add event for {}".format(display_date)
        )
        matching_id = None
        archived = False
        for event in self.staged["events"]["items"]:
            if event.get("date") == selected_date:
                matching_id = str(event.get("id"))
                archived = bool(event.get("archived"))
                break
        if matching_id is None:
            self.event_tabs.setCurrentIndex(0)
            widget = self.active_events
            widget.clearSelection()
            return
        self._select_event_id(matching_id, archived)

    def _add_event(self) -> None:
        if self._saving:
            return
        dialog = EventEditDialog(self, initial_date=self.selected_event_date)
        if dialog.exec_window_modal() != QDialog.DialogCode.Accepted: return
        name, event_date = dialog.values()
        self.selected_event_date = event_date
        self.event_search.clear()
        event_id = "event-{}".format(time.time_ns())
        self.staged["events"]["items"].append({"id": event_id, "name": name, "date": event_date, "archived": False, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "archived_at": ""})
        self._refresh_event_lists(select_event_id=event_id, select_archived=False)
        self._set_event_feedback("Added ‘{}’ for {}. Save to keep this change.".format(name, _display_date(event_date)))

    def _edit_event(self) -> None:
        if self._saving:
            return
        event = self._selected_event()
        if event is None: return
        dialog = EventEditDialog(self, event)
        if dialog.exec_window_modal() != QDialog.DialogCode.Accepted: return
        event_id = str(event["id"])
        event["name"], event["date"] = dialog.values()
        if dialog.archive_requested():
            self._refresh_event_lists(
                select_event_id=event_id,
                select_archived=False,
            )
            self._toggle_event_archive()
            return
        self._refresh_event_lists(select_event_id=event_id, select_archived=bool(event.get("archived")))
        status = self._event_stage_status(event)
        self._set_event_feedback(
            "Updated ‘{}’. Save to keep this change.".format(event["name"]),
            change_active=status in {"New", "Edited"},
        )

    def _toggle_event_archive(self) -> None:
        if self._saving:
            return
        event = self._selected_event()
        if event is None: return
        event_id = str(event["id"])
        self._clear_undo_state()
        self._undo_record = {
            "kind": "event_archive",
            "event_id": event_id,
            "values": {
                "archived": bool(event.get("archived")),
                "archived_at": str(event.get("archived_at", "")),
            },
        }
        event["archived"] = not bool(event.get("archived"))
        baseline = self._baseline_event(event_id)
        if baseline is not None and bool(event["archived"]) == bool(
            baseline.get("archived")
        ):
            event["archived_at"] = str(baseline.get("archived_at", ""))
        else:
            event["archived_at"] = (
                datetime.now().astimezone().isoformat(timespec="seconds")
                if event["archived"]
                else ""
            )
        self._refresh_event_lists(
            select_event_id=event_id,
            select_archived=bool(event["archived"]),
        )
        action = "Archived" if event["archived"] else "Restored"
        self._clear_event_feedback()
        self.undo_message.setText("{} ‘{}’.".format(action, event["name"]))
        self.undo_toast.show()

    def _delete_event(self) -> None:
        if self._saving:
            return
        event = self._selected_event()
        if event is None: return
        permanent = bool(event.get("archived"))
        event_id = str(event.get("id", ""))
        name = str(event.get("name", ""))
        self._show_prompt(
            "Delete event permanently?" if permanent else "Delete event?",
            (
                "Permanently remove ‘{}’? This change is applied when you save settings."
                if permanent
                else "Delete ‘{}’? This change is applied when you save settings."
            ).format(name),
            [
                ("Cancel", "secondary", lambda: None),
                (
                    "Delete permanently" if permanent else "Delete",
                    "danger",
                    lambda: self._stage_event_deletion(event_id, name),
                ),
            ],
            lambda: None,
        )

    def _stage_event_deletion(self, event_id: str, name: str) -> None:
        if self._saving:
            return
        target = next(
            (
                item
                for item in self.staged["events"]["items"]
                if str(item.get("id", "")) == event_id
            ),
            None,
        )
        if target is None:
            return
        items = self.staged["events"]["items"]
        index = items.index(target)
        self._clear_undo_state()
        self._clear_event_feedback()
        # Keep only this event. Restoring the entire draft would also undo
        # subsequent edits elsewhere in the settings window.
        self._undo_record = {"kind": "event_delete", "event": items.pop(index), "index": index}
        self._refresh_event_lists()
        self.undo_message.setText("Deleted ‘{}’.".format(name))
        self.undo_toast.show()

    def _set_event_feedback(
        self,
        message: str,
        *,
        change_active: bool = True,
    ) -> None:
        if not change_active or not self._event_items_differ_from_baseline():
            self._clear_event_feedback()
            return
        self.event_action_feedback.setText(message)
        self.event_action_feedback.show()
        self.event_action_feedback.setAccessibleName(message)
        self.event_action_feedback.setAccessibleDescription(message)

    def _clear_event_feedback(self) -> None:
        if not hasattr(self, "event_action_feedback"):
            return
        self.event_action_feedback.hide()
        self.event_action_feedback.clear()
        self.event_action_feedback.setAccessibleName("Event action confirmation")
        self.event_action_feedback.setAccessibleDescription("")

    def _selected_quote_index(self) -> Optional[int]:
        value = self.quote_model.source_index(self.quote_list.currentIndex())
        return value if value is not None and 0 <= value < len(self.quotes) else None

    def _update_quote_detail(self, *_args: object) -> None:
        self.quote_list.viewport().update()
        self._update_bible_appearance_preview()
        self._update_quote_actions()

    def _quote_search_changed(self, *_args: object) -> None:
        self._refresh_quote_list(filter_only=True)

    def _refresh_quote_list(self, *_args: object, filter_only: bool = False) -> None:
        pending_index = self._pending_manual_quote_index
        pending_is_valid = bool(
            self.pending_manual_quote is not None
            and pending_index is not None
            and 0 <= pending_index < len(self.quotes)
            and self.quotes[pending_index] == self.pending_manual_quote
        )
        if self.pending_manual_quote is not None and not pending_is_valid:
            self.pending_manual_quote = None
            self._pending_manual_quote_index = None
            if not self._building:
                self._update_dirty_state()
        selected = self._selected_quote_index()
        needle = self.quote_search.text().strip() if hasattr(self, "quote_search") else ""
        self.quote_model.set_source(
            self.quotes,
            needle,
            self._saved_current_quote,
            self.pending_manual_quote or "",
            self._pending_manual_quote_index,
        )
        if selected is None and self._saved_current_quote in self.quotes:
            selected = self.quotes.index(self._saved_current_quote)
        target = self.quote_model.model_index_for_source(selected)
        if not target.isValid() and self.quote_model.rowCount() > 0:
            target = self.quote_model.index(0, 0)
        self.quote_list.setCurrentIndex(target)
        total = self.quote_model.matching_count
        self.quote_count.setText(
            "{} of {} verses".format(total, len(self.quotes))
            if needle
            else "{} {}".format(len(self.quotes), "verse" if len(self.quotes) == 1 else "verses")
        )
        self.quote_list.setVisible(total > 0)
        self.no_quotes.setVisible(total == 0)
        self._fit_quote_list()
        self._update_quote_detail()
        if not filter_only:
            self._settings_changed()

    def _fit_quote_list(self) -> None:
        count = self.quote_model.rowCount()
        if count:
            self.quote_list.setFixedHeight(max(1, self.quote_list.sizeHintForRow(0)) * min(2, count) + 2)

    def _show_quote_actions(self) -> None:
        point = self.quote_more.mapToGlobal(QPoint(0, self.quote_more.height()))
        self._open_quote_menu_for_model(self.quote_list.currentIndex(), point)

    def _open_quote_menu_for_model(self, index: QModelIndex, global_point: QPoint) -> None:
        if self._saving:
            return
        self.quote_list.setCurrentIndex(index)
        selected = self._selected_quote_index() is not None
        menu = QMenu(self.quote_list)
        menu.setAccessibleName("Verse actions")
        if _combo_value(self.rotation, "daily") == "manual":
            menu.addAction("Use as current", self._stage_selected_manual_quote).setEnabled(selected)
        menu.addAction("Edit verse", self._edit_quote).setEnabled(selected)
        menu.addAction("Duplicate", self._duplicate_quote).setEnabled(selected and len(self.quotes) < 500)
        menu.addAction("Delete", self._delete_quote).setEnabled(selected and len(self.quotes) > 1)
        menu.addSeparator()
        menu.addAction("Export library as JSON", self._export_quotes).setEnabled(bool(self.quotes))
        menu.exec(global_point)
        menu.deleteLater()

    def _update_quote_actions(self) -> None:
        selected = self._selected_quote_index() is not None
        under_limit = len(self.quotes) < 500
        self.quote_add.setEnabled(under_limit)
        self.quote_edit.setEnabled(selected)
        manual = _combo_value(self.rotation, "daily") == "manual"
        if not manual and self.pending_manual_quote is not None:
            selected_index = self._selected_quote_index()
            self.pending_manual_quote = None
            self._pending_manual_quote_index = None
            self.quote_model.set_source(
                self.quotes,
                self.quote_search.text().strip(),
                self._saved_current_quote,
                "",
                None,
            )
            self.quote_list.setCurrentIndex(
                self.quote_model.model_index_for_source(selected_index)
            )
            if not self._building:
                self._update_dirty_state()
        self.quote_use_current.setVisible(manual)
        self.quote_use_current.setEnabled(selected and manual)
        self.quote_current_feedback.setVisible(manual)
        if self.pending_manual_quote is not None:
            self.quote_current_feedback.setText("Selected verse will become current when you Save changes.")
        elif not manual:
            self.quote_current_feedback.setText("Choose manual rotation to set a specific current verse.")
        elif selected:
            self.quote_current_feedback.setText("Use the selected library verse as the current manual verse.")
        else:
            self.quote_current_feedback.setText("Select a verse to make it current.")

    def _stage_selected_manual_quote(self) -> None:
        if self._saving:
            return
        index = self._selected_quote_index()
        if index is None or _combo_value(self.rotation, "daily") != "manual":
            return
        selected_quote = self.quotes[index]
        if selected_quote == self._saved_current_quote:
            self.pending_manual_quote = None
            self._pending_manual_quote_index = None
        else:
            self.pending_manual_quote = selected_quote
            self._pending_manual_quote_index = index
        self._refresh_quote_list()

    def _add_quote(self) -> None:
        if self._saving:
            return
        dialog = TextEditDialog("Add verse", "", self)
        if dialog.exec_window_modal() != QDialog.DialogCode.Accepted or not dialog.value(): return
        if len(self.quotes) >= 500:
            QMessageBox.warning(self, "Verse limit", "The library is limited to 500 entries.")
            return
        self.quote_search.clear()
        self.quotes.append(dialog.value())
        self._refresh_quote_list()
        self.quote_list.setCurrentIndex(self.quote_model.model_index_for_source(len(self.quotes) - 1))

    def _edit_quote(self) -> None:
        if self._saving:
            return
        index = self._selected_quote_index()
        if index is None: return
        dialog = TextEditDialog("Edit verse", self.quotes[index], self)
        if dialog.exec_window_modal() == QDialog.DialogCode.Accepted and dialog.value():
            previous = self.quotes[index]
            self.quotes[index] = dialog.value()
            editing_current = (
                self.pending_manual_quote is None
                and previous == self._saved_current_quote
                and self.quotes[index] != previous
                and _combo_value(self.rotation, "daily") == "manual"
            )
            if self._pending_manual_quote_index == index or editing_current:
                self.pending_manual_quote = self.quotes[index]
                self._pending_manual_quote_index = index
            self._refresh_quote_list()

    def _duplicate_quote(self) -> None:
        if self._saving:
            return
        index = self._selected_quote_index()
        if index is None: return
        if len(self.quotes) >= 500: QMessageBox.warning(self, "Verse limit", "The library is limited to 500 quoted verses."); return
        self.quotes.insert(index + 1, self.quotes[index])
        if (
            self._pending_manual_quote_index is not None
            and self._pending_manual_quote_index > index
        ):
            self._pending_manual_quote_index += 1
        self._refresh_quote_list()

    def _delete_quote(self) -> None:
        if self._saving:
            return
        index = self._selected_quote_index()
        if index is None: return
        if len(self.quotes) <= 1: QMessageBox.warning(self, "Verse required", "Keep at least one Bible verse in the library."); return
        quote = self.quotes[index]
        _body, reference = split_quote_reference(quote)
        self._show_prompt(
            "Delete verse?",
            "Remove {}? This change is applied when you save settings.".format(
                reference or "the selected custom verse"
            ),
            [
                ("Cancel", "secondary", lambda: None),
                ("Delete", "danger", lambda: self._stage_quote_deletion(index)),
            ],
            lambda: None,
        )

    def _stage_quote_deletion(self, index: int) -> None:
        if self._saving:
            return
        if not 0 <= index < len(self.quotes):
            return
        quote = self.quotes.pop(index)
        self._staged_deleted_quotes.append(quote)
        if self._pending_manual_quote_index == index:
            self.pending_manual_quote = None
            self._pending_manual_quote_index = None
        elif (
            self._pending_manual_quote_index is not None
            and self._pending_manual_quote_index > index
        ):
            self._pending_manual_quote_index -= 1
        self._refresh_quote_list()

    def _import_quotes(self) -> None:
        if self._saving:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import Bible verses", "", "Verse files (*.json *.txt);;All files (*)")
        if not path: return
        try:
            text = _read_verse_import_text(path)
            if path.lower().endswith(".json"):
                parsed = json.loads(text); parsed = parsed.get("quotes", parsed.get("quote", [])) if isinstance(parsed, dict) else parsed
                values = list(parsed) if isinstance(parsed, list) else []
            else:
                values = text.split("\n\n")
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.critical(self, "Import failed", str(exc)); return
        self.quotes, summary = import_quotes(self.quotes, values, limit=500)
        self._refresh_quote_list()
        QMessageBox.information(
            self,
            "Verse import complete",
            "Imported {}. Skipped {} exact duplicate{}, {} empty entr{}, {} oversized entr{}, and {} at the 500-verse limit.".format(
                summary.imported,
                summary.duplicates,
                "" if summary.duplicates == 1 else "s",
                summary.empty,
                "y" if summary.empty == 1 else "ies",
                summary.oversized,
                "y" if summary.oversized == 1 else "ies",
                summary.limited,
            ),
        )

    def _export_quotes(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export Bible verses", "bible-verses.json", "JSON (*.json)")
        if not path: return
        self._export_feedback_timer.stop()
        try:
            Path(path).write_text(
                json.dumps({"quotes": self.quotes}, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            self._last_export_error = str(exc).strip() or "The export file could not be written."
            self.export_feedback.show()
            self.export_feedback.setText(
                "Could not export verse library edits. Your settings changes were not affected."
            )
            self.export_feedback.setProperty("state", "error")
            self.export_copy_error.show()
            self.quote_current_feedback.show()
            self.quote_current_feedback.setText(
                "Could not export verse library edits. Your settings changes were not affected."
            )
            self.quote_export_error.show()
            self._export_feedback_timer.start()
            return
        self._last_export_error = ""
        self.export_feedback.show()
        self.export_feedback.setProperty("state", "success")
        self.export_feedback.setText(
            "Verse library edits exported to {}.".format(path)
        )
        self.export_copy_error.hide()
        self.quote_export_error.hide()
        self.quote_current_feedback.show()
        self.quote_current_feedback.setText(
            "Exported verse library edits to {}.".format(path)
        )
        self._export_feedback_timer.start()

    def _copy_export_error(self) -> None:
        if not self._last_export_error:
            return
        QApplication.clipboard().setText(self._last_export_error)
        for button in (self.export_copy_error, self.quote_export_error):
            button.setText("Copied")
        self._export_copy_timer.start(2000)

    def _reset_export_copy_labels(self) -> None:
        for name in ("export_copy_error", "quote_export_error"):
            button = getattr(self, name, None)
            if isinstance(button, QPushButton):
                button.setText("Copy error")

    def _clear_export_feedback(self) -> None:
        self.export_feedback.clear()
        self.export_feedback.hide()
        self.export_feedback.setProperty("state", "")
        self.export_copy_error.hide()
        self.quote_export_error.hide()
        self._last_export_error = ""
        self._reset_export_copy_labels()
        quote_feedback = self.quote_current_feedback.text()
        if (
            quote_feedback.startswith("Exported verse library edits to ")
            or quote_feedback.startswith("Could not export verse library edits.")
        ):
            self._update_quote_actions()

    def _latest_stored_config(self) -> Mapping[str, Any]:
        try:
            raw = mw.addonManager.getConfig(self.controller.package)
        except Exception:
            raw = self.controller.config
        return raw if isinstance(raw, Mapping) else self.controller.config

    def _capture_transient_view_state(self) -> Dict[str, Any]:
        page_scrolls: List[int] = []
        for index in range(self.stack.count()):
            scroll = self.stack.widget(index)
            page_scrolls.append(
                scroll.verticalScrollBar().value()
                if isinstance(scroll, QScrollArea)
                else 0
            )
        event = self._selected_event() if hasattr(self, "event_tabs") else None
        deck_items = self._walk_deck_items() if hasattr(self, "deck_tree") else []
        current_deck = self.deck_tree.currentItem() if hasattr(self, "deck_tree") else None

        def deck_key(item: Optional[QTreeWidgetItem]) -> tuple[str, object]:
            if item is None:
                return "", None
            return (
                str(item.data(0, DECK_PATH_ROLE) or item.text(0)),
                item.data(0, Qt.ItemDataRole.UserRole),
            )

        return {
            "section": self.current_section,
            "page_scrolls": page_scrolls,
            "event_search": self.event_search.text(),
            "deck_search": self.deck_search.text(),
            "quote_search": self.quote_search.text(),
            "bible_view": self.bible_view_tabs.currentIndex(),
            "event_tab": self.event_tabs.currentIndex(),
            "event_id": str(event.get("id", "")) if event is not None else "",
            "event_archived": bool(event.get("archived")) if event is not None else False,
            "event_scrolls": (
                self.active_events.verticalScrollBar().value(),
                self.archived_events.verticalScrollBar().value(),
            ),
            "quote_source": self._selected_quote_index(),
            "quote_scroll": self.quote_list.verticalScrollBar().value(),
            "deck_current": deck_key(current_deck),
            "deck_expanded": [
                deck_key(item) for item in deck_items if item.isExpanded()
            ],
            "deck_scroll": self.deck_tree.verticalScrollBar().value(),
        }

    def _restore_transient_view_state(self, state: Mapping[str, Any]) -> None:
        for name, key in (
            ("event_search", "event_search"),
            ("deck_search", "deck_search"),
            ("quote_search", "quote_search"),
        ):
            value = state.get(key)
            widget = getattr(self, name, None)
            if isinstance(widget, QLineEdit) and isinstance(value, str):
                widget.setText(value)
        self.bible_view_tabs.setCurrentIndex(int(state.get("bible_view", 0)))
        section = str(state.get("section", self.current_section))
        if section in self.page_indices:
            self._show_section(section)
        event_tab = int(state.get("event_tab", 0))
        self.event_tabs.setCurrentIndex(max(0, min(1, event_tab)))
        event_id = str(state.get("event_id", ""))
        if event_id:
            self._select_event_id(
                event_id,
                bool(state.get("event_archived", False)),
            )
        quote_source = state.get("quote_source")
        quote_index = self.quote_model.model_index_for_source(quote_source)
        if quote_index.isValid():
            self.quote_list.setCurrentIndex(quote_index)
        expanded_values = state.get("deck_expanded", [])
        expanded = {
            tuple(value)
            for value in expanded_values
            if isinstance(value, (tuple, list)) and len(value) == 2
        }
        current_value = state.get("deck_current", ("", None))
        current_key = (
            tuple(current_value)
            if isinstance(current_value, (tuple, list)) and len(current_value) == 2
            else ("", None)
        )
        current_deck = None
        for item in self._walk_deck_items():
            key = (
                str(item.data(0, DECK_PATH_ROLE) or item.text(0)),
                item.data(0, Qt.ItemDataRole.UserRole),
            )
            item.setExpanded(key in expanded)
            if key == current_key:
                current_deck = item
        if current_deck is not None:
            self.deck_tree.setCurrentItem(current_deck)
        for index, value in enumerate(state.get("page_scrolls", [])):
            scroll = self.stack.widget(index) if index < self.stack.count() else None
            if isinstance(scroll, QScrollArea):
                scroll.verticalScrollBar().setValue(int(value))
        event_scrolls = state.get("event_scrolls", (0, 0))
        if isinstance(event_scrolls, (tuple, list)) and len(event_scrolls) == 2:
            self.active_events.verticalScrollBar().setValue(int(event_scrolls[0]))
            self.archived_events.verticalScrollBar().setValue(int(event_scrolls[1]))
        self.quote_list.verticalScrollBar().setValue(int(state.get("quote_scroll", 0)))
        self.deck_tree.verticalScrollBar().setValue(int(state.get("deck_scroll", 0)))

    def _focus_first_invalid_control(self) -> None:
        candidates = (
            (
                "dashboard",
                self.retention_target.editor,
                not self.retention_target.is_valid(),
            ),
            (
                "calendar",
                self.forecast_days.editor,
                not self.forecast_days.is_valid(),
            ),
            (
                "bible_verse",
                self.font_size,
                not self.font_size.is_valid(),
            ),
            (
                "bible_verse",
                self.font_color,
                self._font_color_invalid,
            ),
        )
        for section, control, invalid in candidates:
            if not invalid:
                continue
            self._show_section(section)
            if section == "bible_verse":
                self._set_bible_view("display")
            page_index = self.page_indices.get(section)
            scroll = self.stack.widget(page_index) if page_index is not None else None

            def reveal(
                target: QWidget = control,
                owner: Optional[QScrollArea] = scroll if isinstance(scroll, QScrollArea) else None,
            ) -> None:
                if owner is not None:
                    owner.ensureWidgetVisible(target, 24, 24)
                target.setFocus(Qt.FocusReason.OtherFocusReason)

            QTimer.singleShot(0, reveal)
            return

    def _save(self) -> None:
        if self._saving or self._active_prompt is not None:
            return
        self._sync_draft()
        if self._font_color_invalid or not self._number_fields_are_valid():
            self._update_dirty_state()
            self._focus_first_invalid_control()
            return
        manual_quote_dirty = (
            self.pending_manual_quote is not None
            and self.pending_manual_quote != self._saved_current_quote
        )
        if not self.draft.dirty and not manual_quote_dirty:
            if self._pending_close_after_save:
                self._pending_close_after_save = False
                self._close_dialog()
            return
        self._last_save_error = ""
        self._last_save_error_detail = ""
        self.footer.set_error()
        self._saving = True
        self._set_status("saving", "Saving changes…")
        if self.save_button is not None:
            self.save_button.setText("Save changes")
            self.save_button.setEnabled(False)
        if self.close_button is not None:
            self.close_button.setEnabled(False)
        self.save_shortcut.setEnabled(False)
        self.close_shortcut.setEnabled(False)
        self.escape_shortcut.setEnabled(False)
        self._set_mutation_controls_enabled(False)
        original_baseline = deepcopy(self.draft.baseline)
        original_values = deepcopy(self.draft.values)
        self._queued_save_state = (
            original_baseline,
            original_values,
            self.pending_manual_quote,
        )
        # Give Qt one event turn to paint the spinner and stable disabled
        # actions before the synchronous configuration transaction begins.
        self.footer.repaint()
        self._save_dispatch_timer.start(0)

    def _continue_save(self) -> None:
        queued = self._queued_save_state
        self._queued_save_state = None
        if not self._saving or queued is None:
            return
        original_baseline, original_values, preferred_verse = queued
        latest = self._latest_stored_config()
        conflicts = self.draft.rebase(latest)
        if conflicts:
            names = "\n".join("• {}".format(conflict.label) for conflict in conflicts[:6])
            if len(conflicts) > 6:
                names += "\n• …and {} more".format(len(conflicts) - 6)
            self._show_prompt(
                "Settings changed elsewhere",
                "Some settings changed here and outside this editor. Choose which value to use for these conflicts:\n\n{}\n\nUntouched external changes were merged automatically.".format(names),
                [
                    (
                        "Reload latest",
                        "secondary",
                        lambda: self._reload_after_conflict(latest),
                    ),
                    (
                        "Keep my changes",
                        "primary",
                        lambda: self._commit_save(
                            preferred_verse,
                            original_baseline,
                            original_values,
                        ),
                    ),
                    (
                        "Cancel",
                        "secondary",
                        lambda: self._cancel_conflict(original_baseline, original_values),
                    ),
                ],
                lambda: self._cancel_conflict(original_baseline, original_values),
            )
            return
        self._commit_save(
            preferred_verse,
            original_baseline,
            original_values,
        )

    def _reload_after_conflict(self, latest: Mapping[str, Any]) -> None:
        self._pending_close_after_save = False
        view_state = self._capture_transient_view_state()
        self.draft.replace_all(latest)
        self.staged = deepcopy(self.draft.values)
        self.quotes = list(self.staged["bible"]["quotes"])
        self._staged_deleted_quotes.clear()
        self._clear_undo_state()
        self._clear_event_feedback()
        self._saved_current_quote = self._read_current_quote(self.staged)
        self._apply_config_to_widgets(self.staged)
        self._update_dependencies()
        self._apply_theme()
        self._restore_transient_view_state(view_state)
        self._finish_saving()

    def _cancel_conflict(
        self,
        original_baseline: Mapping[str, Any],
        original_values: Mapping[str, Any],
    ) -> None:
        self._pending_close_after_save = False
        self.draft.baseline = deepcopy(dict(original_baseline))
        self.draft.values = deepcopy(dict(original_values))
        self.staged = deepcopy(self.draft.values)
        self._finish_saving()

    def _finish_saving(self) -> None:
        self._save_dispatch_timer.stop()
        self._queued_save_state = None
        self._saving = False
        self._set_mutation_controls_enabled(True)
        self._update_dependencies()
        self._update_quote_actions()
        self._update_event_actions()
        if self.save_button is not None:
            self.save_button.setText("Save changes")
        if self.close_button is not None:
            self.close_button.setEnabled(True)
        self.save_shortcut.setEnabled(True)
        self.close_shortcut.setEnabled(True)
        self.escape_shortcut.setEnabled(True)
        self._update_dirty_state()

    def _set_mutation_controls_enabled(self, enabled: bool) -> None:
        control_types = (
            QPushButton,
            QLineEdit,
            QComboBox,
            QDateEdit,
            QSlider,
            QCheckBox,
            QPlainTextEdit,
            QListView,
            QTreeWidget,
        )
        if not enabled:
            self._mutation_enabled_states.clear()
            mutation_controls: List[QWidget] = []
            for widget in self.settings_shell.findChildren(QWidget):
                if not isinstance(widget, control_types):
                    continue
                if widget in {
                    self.nav,
                    self.active_events,
                    self.archived_events,
                    self.quote_list,
                }:
                    continue
                mutation_controls.append(widget)
            verse_size = getattr(self, "font_size", None)
            if (
                isinstance(verse_size, QWidget)
                and verse_size not in mutation_controls
            ):
                mutation_controls.append(verse_size)
            # Capture every effective state before disabling any parent. Qt
            # combo boxes own popup list views beneath the combo itself; a
            # one-pass snapshot observes those views as disabled immediately
            # after their parent is locked and leaves the popup unusable when
            # saving finishes.
            self._mutation_enabled_states.update(
                (widget, widget.isEnabled()) for widget in mutation_controls
            )
            for widget in mutation_controls:
                widget.setEnabled(False)
            return
        for widget, was_enabled in list(self._mutation_enabled_states.items()):
            try:
                widget.setEnabled(was_enabled)
            except RuntimeError:
                pass
        self._mutation_enabled_states.clear()

    def _commit_save(
        self,
        preferred_verse: Optional[str],
        failure_baseline: Optional[Mapping[str, Any]] = None,
        failure_values: Optional[Mapping[str, Any]] = None,
    ) -> None:
        try:
            self.controller.save_config(
                self.draft.values,
                preferred_verse=preferred_verse,
            )
        except Exception as exc:
            if failure_baseline is not None and failure_values is not None:
                self.draft.baseline = deepcopy(dict(failure_baseline))
                self.draft.values = deepcopy(dict(failure_values))
                self.staged = deepcopy(self.draft.values)
                self.quotes = list(self.staged["bible"]["quotes"])
            detail = str(exc).strip() or "The configuration could not be written."
            self._last_save_error = (
                "Could not save changes. Your draft is still available."
            )
            self._last_save_error_detail = detail
            self._pending_close_after_save = False
            self._finish_saving()
            return
        self.pending_manual_quote = None
        self._pending_manual_quote_index = None
        self._last_save_error = ""
        self._last_save_error_detail = ""
        view_state = self._capture_transient_view_state()
        latest_saved = getattr(self.controller, "config", self.draft.values)
        self.draft.replace_all(latest_saved)
        self.staged = deepcopy(self.draft.values)
        self._staged_deleted_quotes.clear()
        self._clear_undo_state()
        self._saved_current_quote = self._read_current_quote(self.staged)
        self._apply_config_to_widgets(self.staged)
        self._update_dependencies()
        self._apply_theme()
        self._restore_transient_view_state(view_state)
        close_after_save = self._pending_close_after_save
        self._pending_close_after_save = False
        self._finish_saving()
        self.footer.set_error()
        if close_after_save:
            self._close_dialog()
            return
        self._set_status("saved", "Saved")
        self.saved_status_timer.start()

    def _has_unsaved_changes(self) -> bool:
        self._sync_draft()
        return bool(
            self.draft.dirty
            or (
                self.pending_manual_quote is not None
                and self.pending_manual_quote != self._saved_current_quote
            )
            or self._font_color_invalid
            or not self._number_fields_are_valid()
        )

    def _show_prompt(
        self,
        title: str,
        message: str,
        actions: List[tuple[str, str, Callable[[], None]]],
        dismiss: Callable[[], None],
    ) -> None:
        if self._active_prompt is not None:
            return
        focus = QApplication.focusWidget()
        self._focus_before_prompt = focus if isinstance(focus, QWidget) else None
        self.save_shortcut.setEnabled(False)
        self.close_shortcut.setEnabled(False)
        self.escape_shortcut.setEnabled(False)
        prompt = SettingsPromptPage(
            self._content_stack,
            self,
            title,
            message,
            actions,
            dismiss,
        )
        _apply_role_fonts(prompt)
        _apply_control_targets(prompt)
        self._active_prompt = prompt
        self._content_stack.addWidget(prompt)
        self._content_stack.setCurrentWidget(prompt)
        prompt.focus_default_action()

    def _show_save_error_details(self) -> None:
        details = self.footer.details_text.text().strip()
        if not details:
            return
        self._show_prompt(
            "Save error details",
            details,
            [("Close", "primary", lambda: None)],
            lambda: None,
        )

    def _finish_prompt(
        self,
        prompt: SettingsPromptPage,
        callback: Optional[Callable[[], None]],
    ) -> None:
        if self._active_prompt is not prompt:
            return
        self._active_prompt = None
        self._content_stack.setCurrentWidget(self.settings_shell)
        self._content_stack.removeWidget(prompt)
        prompt.deleteLater()
        self.close_shortcut.setEnabled(not self._saving)
        self.escape_shortcut.setEnabled(not self._saving)
        previous_focus = self._focus_before_prompt
        self._focus_before_prompt = None
        if previous_focus is not None:
            try:
                if previous_focus.isVisible() and previous_focus.isEnabled():
                    previous_focus.setFocus(Qt.FocusReason.OtherFocusReason)
            except RuntimeError:
                pass
        if not self._saving:
            self._update_dirty_state()
        if callback is not None:
            callback()

    def request_close(self) -> None:
        if self._saving or self._active_prompt is not None:
            return
        if not self._has_unsaved_changes():
            self._close_dialog()
            return
        self._show_prompt(
            "Unsaved changes",
            "Save your changes before closing?",
            [
                ("Cancel", "secondary", lambda: None),
                ("Discard changes", "danger", self._close_dialog),
                ("Save and close", "primary", self._save_and_close),
            ],
            lambda: None,
        )

    def _save_and_close(self) -> None:
        if self._saving:
            return
        self._sync_draft()
        if self._font_color_invalid or not self._number_fields_are_valid():
            self._pending_close_after_save = False
            self._update_dirty_state()
            self._focus_first_invalid_control()
            return
        manual_quote_dirty = (
            self.pending_manual_quote is not None
            and self.pending_manual_quote != self._saved_current_quote
        )
        if not self.draft.dirty and not manual_quote_dirty:
            self._pending_close_after_save = False
            self._close_dialog()
            return
        self._pending_close_after_save = True
        self._save()

    def _close_dialog(self) -> None:
        self._persist_window_geometry()
        self._allow_close = True
        super().reject()

    def reject(self) -> None:
        if self._allow_close:
            super().reject()
            return
        self.request_close()

    def closeEvent(self, event: Any) -> None:
        if self._allow_close:
            self._persist_window_geometry()
            super().closeEvent(event)
            return
        event.ignore()
        self.request_close()

    def force_close(self) -> None:
        if self._active_prompt is not None:
            self._active_prompt.dismiss_without_callback()
            self._active_prompt = None
        self._saving = False
        self._close_dialog()


def _object_name(menu: Any) -> str:
    getter = getattr(menu, "objectName", None)
    try: return str(getter() if callable(getter) else getter or "")
    except Exception: return ""


def _title(menu: Any) -> str:
    getter = getattr(menu, "title", None)
    try: return str(getter() if callable(getter) else getter or "")
    except Exception: return ""


def _actions(menu: Any) -> List[Any]:
    getter = getattr(menu, "actions", None)
    try: return list(getter() if callable(getter) else getter or [])
    except Exception: return []


def _submenus(menu: Any):
    for action in _actions(menu):
        getter = getattr(action, "menu", None)
        try: submenu = getter() if callable(getter) else None
        except Exception: submenu = None
        if submenu is not None: yield submenu


def _caleb_menu(menu_bar: Any) -> Any:
    cached = getattr(mw, "_caleb_m_addons_menu", None)
    if cached is not None: return cached
    for submenu in _submenus(menu_bar):
        if _object_name(submenu) == CALEB_MENU_OBJECT_NAME or _title(submenu) == CALEB_MENU_TITLE:
            submenu.setObjectName(CALEB_MENU_OBJECT_NAME); mw._caleb_m_addons_menu = submenu; return submenu
    submenu = menu_bar.addMenu(CALEB_MENU_TITLE); submenu.setObjectName(CALEB_MENU_OBJECT_NAME); mw._caleb_m_addons_menu = submenu; return submenu


def install_settings_menu(controller: Any) -> None:
    menu_bar = getattr(getattr(mw, "form", None), "menubar", None)
    if menu_bar is None:
        getter = getattr(mw, "menuBar", None); menu_bar = getter() if callable(getter) else None
    if menu_bar is None: return
    submenu = _caleb_menu(menu_bar)
    install_shared_menu_footer(submenu, mw, "808247776")
    existing = getattr(mw, "_home_dashboard_overhaul_settings_action", None)
    if existing is not None: return
    for action in _actions(submenu):
        text = action.text() if callable(getattr(action, "text", None)) else ""
        if text == ACTION_TEXT:
            mw._home_dashboard_overhaul_settings_action = action
            return
    action = QAction(ACTION_TEXT, mw)
    action.triggered.connect(controller.open_settings)
    submenu.addAction(action)
    mw._home_dashboard_overhaul_settings_action = action
