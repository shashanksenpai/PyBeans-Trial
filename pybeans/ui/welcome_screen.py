"""
Welcome/Home screen shown when no project is open (UC-001 precondition:
"The user is on the Home Screen or has selected File -> New Project").

Phase 8 scope extension, second revision -- the first cyberpunk pass
(a two-column bordered-panel layout with a soft ambient glow
background) was judged not good enough; this is a full redesign:

- A single centered, minimal vertical layout (icon + wordmark, two
  primary actions, recent projects, a quiet row of feature chips)
  instead of two side-by-side bordered panels -- professional
  launcher-screen convention (VS Code/JetBrains/Xcode all use this
  centered-column shape), and reads as "minimalistic" the way a busy
  two-panel layout with visible borders everywhere did not.
- A hexagonal grid background where a diagonal wavefront of hexagons
  lights up in sequence, colored yellow through blue -- distinct from
  (and replacing) the first pass's two soft glow blobs, which read as
  more "lava lamp" than "circuit board."
- Recent projects show only the project name (never the raw
  filesystem path inline) -- the full path is still one hover away via
  tooltip, and a name that collides with another recent entry gets its
  immediate parent folder name appended, not the full path, just
  enough to disambiguate.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QTimer, Signal, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QGraphicsDropShadowEffect,
)

from ..core.app_database import RecentProjectEntry
from .. import __version__
from . import app_icon

_NEON_YELLOW = QColor("#FFE600")
_NEON_BLUE = QColor("#00AEEF")
_BASE_BACKGROUND = QColor("#08080f")  # near-black -- neon needs a dark base to actually read as glowing
_GLOW_TICK_MS = 50    # ~20fps -- smooth enough for a slow ambient animation, cheap on CPU
_GLOW_STEP = 0.0035   # phase advance per tick; one full breathing cycle every ~14s -- "soothing" pacing

_HEX_SIZE = 34.0  # center-to-vertex radius, in pixels
# Baseline (unlit) hexes alternate a faint gold/blue tint rather than
# one flat grey-blue -- "slightly visible... golden and blue hexagons"
# even at rest, not just where the wave currently is.
_HEX_BASELINE_GOLD = QColor(255, 230, 0, 45)
_HEX_BASELINE_BLUE = QColor(0, 174, 239, 45)
# Deliberately broad, for a soft ambient wash rather than a scanning
# line -- most of the grid has *some* glow at any given moment. Kept
# safe from the muddy-olive problem (found via screenshot at an
# earlier, narrower attempt at width 0.10 with direct yellow<->blue
# RGB interpolation) not by narrowing the band, but by never
# RGB-blending the two colors at all: see _paint_glow_hex's additive
# compositing below -- overlapping yellow+blue light brightens toward
# white/cyan, the way real light actually mixes, rather than muddying
# toward brown/olive the way paint pigments do.
_HEX_WAVE_WIDTH = 0.34
_HEX_GLOW_PEAK_ALPHA = 150

# Cycled through by the typewriter subtitle (replaces both the old
# static "AI-Powered Low-Code Python GUI Builder" tagline and the
# feature-chip row that used to sit at the bottom of the page).
_TYPEWRITER_PHRASES: tuple[str, ...] = (
    "AI-Powered Low-Code Python GUI Builder",
    "Visual Designer",
    "AI Assistant",
    "Code Generation",
    "Database Integration",
    "Live Preview",
    "Export & Package",
)
_TYPEWRITER_TYPE_TICK_MS = 40    # ms per character typed -- speed of the type-in
_TYPEWRITER_HOLD_TICK_MS = 100   # countdown granularity while a phrase sits fully typed
_TYPEWRITER_HOLD_SECONDS = 2.0   # a fully-typed phrase stays visible this long before deleting
_TYPEWRITER_HOLD_TICKS = round(_TYPEWRITER_HOLD_SECONDS * 1000 / _TYPEWRITER_HOLD_TICK_MS)
_TYPEWRITER_DELETE_SECONDS = 1.0  # a phrase is fully backspaced in this long, regardless of its length
_WORDMARK_FONT_FAMILY = "Rostex"
# Vipnagorgialla (round-e ask) has been swapped for a genuinely
# futuristic/sci-fi display face per direct feedback ("the typewriter
# text font needs to look futuristic") -- Orbitron is a widely-known
# geometric HUD-style font that fits the page's existing cyberpunk
# hex-glow aesthetic. Degrades to the platform default like every
# other named font here if it isn't installed.
_TYPEWRITER_FONT_FAMILY = "Orbitron"
_TYPEWRITER_CURSOR_CHAR = "█"  # full block -- a thick terminal-style cursor
_TYPEWRITER_CURSOR_BLINK_MS = 500


@dataclass(frozen=True)
class TypewriterState:
    """Pure state for the rotating subtitle -- no Qt/widget references,
    so the typing/deleting/hold state machine is testable without a
    display. `phrase_index` selects from a phrases list the caller
    supplies (not stored here, so this dataclass doesn't need to know
    about _TYPEWRITER_PHRASES specifically)."""
    phrase_index: int = 0
    char_count: int = 0
    deleting: bool = False
    holding_ticks: int = 0


def typewriter_text(state: TypewriterState, phrases: tuple[str, ...]) -> str:
    """The substring currently "typed" for the active phrase."""
    phrase = phrases[state.phrase_index % len(phrases)]
    return phrase[: state.char_count]


def typewriter_advance(
    state: TypewriterState, phrases: tuple[str, ...], hold_ticks: int = _TYPEWRITER_HOLD_TICKS,
) -> TypewriterState:
    """One tick forward: types a phrase in one character at a time,
    holds it fully typed for `hold_ticks` ticks, deletes it one
    character at a time, then moves to the next phrase (looping) and
    repeats. Pure -- no timers, no widgets -- so every transition is
    directly assertable in a test."""
    phrase = phrases[state.phrase_index % len(phrases)]

    if state.holding_ticks > 0:
        return replace(state, holding_ticks=state.holding_ticks - 1)

    if not state.deleting:
        if state.char_count < len(phrase):
            return replace(state, char_count=state.char_count + 1)
        return replace(state, deleting=True, holding_ticks=hold_ticks)

    if state.char_count > 0:
        return replace(state, char_count=state.char_count - 1)

    next_index = (state.phrase_index + 1) % len(phrases)
    return TypewriterState(phrase_index=next_index)


def lerp_color(a: QColor, b: QColor, t: float) -> QColor:
    t = max(0.0, min(1.0, t))
    return QColor(
        int(a.red() + (b.red() - a.red()) * t),
        int(a.green() + (b.green() - a.green()) * t),
        int(a.blue() + (b.blue() - a.blue()) * t),
    )


def hex_centers(width: float, height: float, size: float) -> list[tuple[float, float, int]]:
    """Flat-top hexagon grid centers (x, y, column_index) covering a
    width x height rect, with a one-hex overscan on every edge so
    border hexes render as partial shapes instead of clipping abruptly
    at the widget edge. column_index is exposed so callers can derive
    a deterministic, position-based alternating pattern (e.g. baseline
    gold/blue tinting) without re-deriving it from floating-point x/y."""
    if size <= 0:
        return []
    col_spacing = 1.5 * size
    row_spacing = math.sqrt(3) * size
    centers: list[tuple[float, float, int]] = []
    x = -size
    col = 0
    while x < width + size:
        y_offset = (row_spacing / 2) if col % 2 else 0.0
        y = -size + y_offset
        while y < height + size:
            centers.append((x, y, col))
            y += row_spacing
        x += col_spacing
        col += 1
    return centers


def hex_corners(cx: float, cy: float, size: float) -> list[QPointF]:
    """The 6 corner points of a flat-top hexagon centered at (cx, cy)."""
    return [
        QPointF(cx + size * math.cos(math.radians(angle)), cy + size * math.sin(math.radians(angle)))
        for angle in range(0, 360, 60)
    ]


def hex_wave_intensity(diagonal: float, wave_pos: float, wave_width: float = _HEX_WAVE_WIDTH) -> float:
    """0..1 how "lit" a hex at normalized diagonal position `diagonal`
    is, given the wavefront's current position `wave_pos` (both 0..1,
    same units as the animation phase). Wraps around so the wave loops
    seamlessly rather than snapping at the end of each cycle. Linear
    (not squared) falloff, and a wide default band -- a soft, broad,
    "soothing" wash across most of the grid at any given moment,
    rather than a narrow scanning line."""
    dist = abs(diagonal - wave_pos)
    dist = min(dist, 1.0 - dist)
    if dist >= wave_width:
        return 0.0
    return 1.0 - dist / wave_width


def glow_weights(phase: float) -> tuple[float, float]:
    """(yellow_weight, blue_weight), each 0..1 and summing to 1 -- a
    full cosine cycle so the wave's overall color identity crossfades
    smoothly between the two rather than jumping. Used to weight two
    *separately* additively-composited color passes per hex (see
    WelcomeScreen._paint_glow_hex) instead of pre-blending a single
    interpolated RGB color, which is what produced the muddy-olive
    look at any non-trivial coverage width."""
    angle = phase * 2 * math.pi
    return (0.5 + 0.5 * math.cos(angle)), (0.5 - 0.5 * math.cos(angle))


def recent_display_entries(entries: list[RecentProjectEntry]) -> list[tuple[str, str]]:
    """(display_name, project_path) per entry -- display_name is just
    the project name, UNLESS it collides with another entry's name in
    this same list, in which case the immediate parent folder name
    (not the full path) is appended to disambiguate. Pure/pathlib-only
    so it's testable without Qt or the filesystem."""
    name_counts = Counter(e.project_name for e in entries)
    result: list[tuple[str, str]] = []
    for e in entries:
        if name_counts[e.project_name] > 1:
            parent_name = Path(e.project_path).parent.name
            display = f"{e.project_name}  ·  {parent_name}"
        else:
            display = e.project_name
        result.append((display, e.project_path))
    return result


class WelcomeScreen(QWidget):
    new_project_requested = Signal()
    open_project_requested = Signal()
    recent_project_selected = Signal(str)  # project_path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._glow_phase = 0.0
        self._glow_timer = QTimer(self)
        self._glow_timer.setInterval(_GLOW_TICK_MS)
        self._glow_timer.timeout.connect(self._advance_glow)

        self._typewriter_state = TypewriterState()
        self._typewriter_timer = QTimer(self)
        self._typewriter_timer.setInterval(_TYPEWRITER_TYPE_TICK_MS)
        self._typewriter_timer.timeout.connect(self._advance_typewriter)

        self._cursor_visible = True
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(_TYPEWRITER_CURSOR_BLINK_MS)
        self._cursor_timer.timeout.connect(self._advance_cursor_blink)

        # -- Header: icon + two-tone wordmark + typewriter subtitle --------
        header_col = QVBoxLayout()
        header_col.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        icon_pixmap = app_icon.load_pixmap(56)
        if icon_pixmap is not None:
            icon_label = QLabel()
            icon_label.setPixmap(icon_pixmap)
            icon_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            icon_label.setStyleSheet("background: transparent;")
            header_col.addWidget(icon_label)

        self._wordmark = QLabel()
        self._wordmark.setTextFormat(Qt.TextFormat.RichText)
        self._wordmark.setText(self._wordmark_html(0.0))
        self._wordmark.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._wordmark.setStyleSheet("background: transparent;")
        wordmark_font = QFont(_WORDMARK_FONT_FAMILY)
        wordmark_font.setPointSize(30)
        wordmark_font.setWeight(QFont.Weight.Black)
        wordmark_font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 104)
        self._wordmark.setFont(wordmark_font)
        # A true drop shadow (dark, offset) rather than the earlier
        # zero-offset colored glow -- a QLabel can only carry one
        # QGraphicsEffect at a time, so this is one-or-the-other, and
        # "shadow effect" was the explicit ask.
        wordmark_shadow = QGraphicsDropShadowEffect(self._wordmark)
        wordmark_shadow.setColor(QColor(0, 0, 0, 200))
        wordmark_shadow.setBlurRadius(10)
        wordmark_shadow.setOffset(3, 3)
        self._wordmark.setGraphicsEffect(wordmark_shadow)
        header_col.addWidget(self._wordmark)

        self._typewriter_label = QLabel()
        self._typewriter_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._typewriter_label.setMinimumHeight(20)  # reserves space so the layout doesn't jump as text grows/shrinks
        self._typewriter_label.setStyleSheet("color: #9fb4c4; background: transparent;")
        typewriter_font = QFont(_TYPEWRITER_FONT_FAMILY)
        typewriter_font.setPointSize(13)
        typewriter_font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
        self._typewriter_label.setFont(typewriter_font)
        self._refresh_typewriter_label()
        header_col.addWidget(self._typewriter_label)

        # -- Primary actions ----------------------------------------------
        new_btn = QPushButton("+  New Project")
        open_btn = QPushButton("Open Project")
        for btn in (new_btn, open_btn):
            btn.setMinimumHeight(38)
            btn.setMinimumWidth(160)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #12233a;
                    color: #ffffff;
                    border: 1px solid #00AEEF;
                    border-radius: 19px;
                    padding: 4px 18px;
                    font-size: 13px;
                }
            """)
        new_btn.clicked.connect(self.new_project_requested)
        open_btn.clicked.connect(self.open_project_requested)

        actions_row = QHBoxLayout()
        actions_row.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        actions_row.setSpacing(16)
        actions_row.addWidget(new_btn)
        actions_row.addWidget(open_btn)

        # -- Recent projects: real QPushButton rows, not QListWidget
        # items -- a QListWidgetItem is not a QWidget, so it can't get
        # the same real QGraphicsDropShadowEffect glow every other
        # button on this screen gets for free from the app-wide
        # HoverGlowFilter (see hover_glow.py); a QPushButton can, with
        # zero extra plumbing. Each row also gets a solid (not
        # transparent) panel background so it reads clearly at rest
        # against the animated hex background behind it, not just on
        # hover -- low resting contrast against a busy background was
        # the whole complaint the first version of this list drew.
        # Boosted from 10px/#8fa8b8 -- "not visible enough" per direct
        # feedback on a real screenshot.
        recent_label = QLabel("RECENT PROJECTS")
        recent_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        recent_label.setStyleSheet("""
            color: #d8e6ee; font-size: 13px; font-weight: 700;
            letter-spacing: 1px; background: transparent;
        """)

        self._recent_container = QWidget()
        self._recent_layout = QVBoxLayout(self._recent_container)
        self._recent_layout.setContentsMargins(0, 0, 0, 0)
        self._recent_layout.setSpacing(6)
        self._recent_container.setStyleSheet("background: transparent;")

        self._recent_scroll = QScrollArea()
        self._recent_scroll.setWidget(self._recent_container)
        self._recent_scroll.setWidgetResizable(True)
        self._recent_scroll.setFixedWidth(380)
        # Raised from 190 -- freed up by moving the header up and
        # dropping the feature-chip row below, specifically so more
        # than 2 recent projects are visible without scrolling.
        self._recent_scroll.setMaximumHeight(320)
        self._recent_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._recent_scroll.setStyleSheet("background: transparent; border: none;")
        self._recent_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        recent_col = QVBoxLayout()
        recent_col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        recent_col.setSpacing(8)
        recent_col.addWidget(recent_label)
        recent_col.addWidget(self._recent_scroll)

        version_label = QLabel(f"v{__version__}")
        version_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        version_label.setStyleSheet("color: #445560; font-size: 10px; background: transparent;")

        # -- Overall centered vertical composition -------------------------
        # Header pulled up (stretch 3 -> 1) and the old feature-chip
        # row removed entirely (its content now lives in the
        # typewriter subtitle instead) -- both specifically to give
        # Recent Projects more headroom before scrolling kicks in.
        main_col = QVBoxLayout(self)
        main_col.setContentsMargins(40, 24, 40, 20)
        main_col.addStretch(1)
        main_col.addLayout(header_col)
        main_col.addSpacing(20)
        main_col.addLayout(actions_row)
        main_col.addSpacing(24)
        main_col.addLayout(recent_col)
        main_col.addStretch(2)
        main_col.addWidget(version_label)

    @staticmethod
    def _wordmark_html(phase: float) -> str:
        py_color = lerp_color(_NEON_BLUE, _NEON_YELLOW, phase * 0.3)  # stays close to blue, subtle life
        beans_color = lerp_color(_NEON_YELLOW, _NEON_BLUE, phase * 0.3)  # stays close to yellow
        return (
            f'<span style="color:{py_color.name()};">Py</span>'
            f'<span style="color:{beans_color.name()};">Beans</span>'
        )

    # ------------------------------------------------------------------
    # Animated cyberpunk background: a hexagonal grid, always at least
    # faintly visible (alternating gold/blue baseline tint), with a
    # broad, soft wave of brightness washing across it -- see
    # hex_centers/hex_corners/hex_wave_intensity/glow_weights above for
    # the (pure, unit-tested) geometry and transition math this only
    # paints.
    # ------------------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        painter.fillRect(rect, _BASE_BACKGROUND)

        width, height = rect.width(), rect.height()
        diagonal_span = width + height
        if diagonal_span <= 0:
            super().paintEvent(event)
            return

        yellow_weight, blue_weight = glow_weights(self._glow_phase)

        for cx, cy, col in hex_centers(width, height, _HEX_SIZE):
            diagonal = (cx + cy) / diagonal_span
            intensity = hex_wave_intensity(diagonal, self._glow_phase)
            polygon = QPolygonF(hex_corners(cx, cy, _HEX_SIZE * 0.94))  # slight gap between hexes

            # Baseline: always at least faintly visible, alternating
            # gold/blue by column so the resting grid has some life of
            # its own rather than reading as empty space.
            baseline = _HEX_BASELINE_GOLD if col % 2 == 0 else _HEX_BASELINE_BLUE
            painter.setPen(QPen(baseline, 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(polygon)

            if intensity > 0.02:
                self._paint_glow_hex(painter, polygon, intensity, yellow_weight, blue_weight)

        super().paintEvent(event)

    @staticmethod
    def _paint_glow_hex(painter: QPainter, polygon: QPolygonF, intensity: float, yellow_weight: float, blue_weight: float) -> None:
        """Draws the same hex twice, once per color, with additive
        compositing -- physically-correct light mixing (overlapping
        yellow + blue brightens toward white/cyan) rather than a
        pre-blended RGB color (which would brighten toward muddy
        olive-green instead, the way pigments -- not light -- mix)."""
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for color, weight in ((_NEON_YELLOW, yellow_weight), (_NEON_BLUE, blue_weight)):
            alpha = int(_HEX_GLOW_PEAK_ALPHA * intensity * weight)
            if alpha <= 0:
                continue
            fill = QColor(color)
            fill.setAlpha(alpha)
            border = QColor(color)
            border.setAlpha(min(255, alpha * 2))
            painter.setPen(QPen(border, 1.2))
            painter.setBrush(fill)
            painter.drawPolygon(polygon)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    def _advance_glow(self) -> None:
        self._glow_phase = (self._glow_phase + _GLOW_STEP) % 1.0
        self._wordmark.setText(self._wordmark_html(self._glow_phase))
        self.update()

    def _advance_typewriter(self) -> None:
        self._typewriter_state = typewriter_advance(self._typewriter_state, _TYPEWRITER_PHRASES)
        self._typewriter_timer.setInterval(self._typewriter_tick_interval())
        self._refresh_typewriter_label()

    def _typewriter_tick_interval(self) -> int:
        """How long until the next tick, given the state _advance_typewriter
        just produced. Mirrors typewriter_advance()'s own precedence
        (holding_ticks checked before deleting) so the interval always
        matches what the state machine is actually about to do next.
        Deleting uses a per-phrase interval (_TYPEWRITER_DELETE_SECONDS /
        len(phrase)) rather than the fixed typing interval, so every
        phrase -- regardless of length -- is backspaced in the same
        ~1 second instead of longer phrases taking longer to erase."""
        state = self._typewriter_state
        if state.holding_ticks > 0:
            return _TYPEWRITER_HOLD_TICK_MS
        if state.deleting:
            phrase = _TYPEWRITER_PHRASES[state.phrase_index % len(_TYPEWRITER_PHRASES)]
            return max(1, round(_TYPEWRITER_DELETE_SECONDS * 1000 / max(len(phrase), 1)))
        return _TYPEWRITER_TYPE_TICK_MS

    def _advance_cursor_blink(self) -> None:
        self._cursor_visible = not self._cursor_visible
        self._refresh_typewriter_label()

    def _refresh_typewriter_label(self) -> None:
        text = typewriter_text(self._typewriter_state, _TYPEWRITER_PHRASES)
        cursor = _TYPEWRITER_CURSOR_CHAR if self._cursor_visible else " "
        self._typewriter_label.setText(text + cursor)

    def showEvent(self, event) -> None:
        # Only animate while actually visible (e.g. not once a project
        # is open and central_stack has switched to the design canvas)
        # -- no point repainting a hidden widget forever.
        super().showEvent(event)
        self._glow_timer.start()
        self._typewriter_timer.start()
        self._cursor_timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._glow_timer.stop()
        self._typewriter_timer.stop()
        self._cursor_timer.stop()

    # ------------------------------------------------------------------
    def set_recent_projects(self, entries: list[RecentProjectEntry]) -> None:
        while self._recent_layout.count():
            child = self._recent_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not entries:
            placeholder = QLabel("No recent projects yet.")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            placeholder.setStyleSheet("color: #6b8494; font-size: 12px; background: transparent;")
            self._recent_layout.addWidget(placeholder)
            return

        for display_name, project_path in recent_display_entries(entries):
            row = QPushButton(display_name)
            row.setToolTip(project_path)  # full path stays one hover away, never shown inline
            row.setCursor(Qt.CursorShape.PointingHandCursor)
            row.setStyleSheet("""
                QPushButton {
                    text-align: left;
                    background-color: rgba(15, 18, 28, 235);
                    color: #e8f2f8;
                    border: 1px solid rgba(0, 174, 239, 130);
                    border-radius: 6px;
                    padding: 8px 14px;
                    font-size: 13px;
                }
                QPushButton:hover {
                    background-color: rgba(22, 48, 73, 245);
                    border: 1px solid #FFE600;
                    color: #ffffff;
                }
            """)
            row.clicked.connect(lambda checked=False, p=project_path: self.recent_project_selected.emit(p))
            self._recent_layout.addWidget(row)
        self._recent_layout.addStretch()
