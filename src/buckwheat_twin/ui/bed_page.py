"""3D scenario bed (Scenario Lab): the plant bed drawn inside the application.

The bed comes from pre-exported plant libraries (see viewer.library). It is a
hypothetical simulation and the page says so beside the view. Beside it, the
live greenhouse readings are shown separately and labelled as observed: they
do not drive the 3D bed.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QVBoxLayout,
                               QWidget)

from ..simulation.scenario import stress_text
from ..viewer.library import PlantLibrary, find_libraries
from . import icons, theme
from .session import Session
from .widgets import (Badge, PageHeader, Segmented, Spinner, card, card_title, chip, clear_layout,
                      label, motion_enabled, page_layout, set_status, status_chip)

# key: (label, text used inside a sentence, unit, measured by the rig)
ENVIRONMENT_LABELS = {
    "AIR_TEMPERATURE": ("Air temperature", "air temperature", "°C", True),
    "SOIL_TEMPERATURE": ("Soil temperature", "soil temperature", "°C", True),
    "AIR_HUMIDITY": ("Relative humidity", "relative humidity", "% RH", True),
    "SOIL_MOISTURE": ("Soil moisture", "soil moisture", "%", True),
    "LIGHT_INTENSITY": ("Light (PAR)", "light", "µmol/m²/s", True),
    "SOIL_PH": ("Soil pH", "soil pH", "", False),
    "SOIL_EC": ("Soil EC", "soil EC", "dS/m", False),
}
ENVIRONMENT_BADGES = {"AIR_TEMPERATURE": ("thermo", "teal"), "SOIL_TEMPERATURE": ("thermo", "emerald"),
                      "AIR_HUMIDITY": ("drop", "blue"), "SOIL_MOISTURE": ("drop", "blue2"),
                      "LIGHT_INTENSITY": ("sun", "amber"), "SOIL_PH": ("flask", "violet"),
                      "SOIL_EC": ("activity", "cyan")}
HEALTH_TEXT = {"HEALTHY": "Healthy", "MILD_STRESS": "Mild stress",
               "MODERATE_STRESS": "Moderate stress", "SEVERE_STRESS": "Severe stress",
               "CRITICAL": "Critical", "DEAD": "Dead"}
EXPORT_HINT = ("No plant library was found in assets\\exported. Create one with:\n"
               "blender --background --factory-startup --python "
               "scripts\\export_plant_states.py -- --scenario OPTIMAL")
LIVE_ROWS = (("airTemperature", "Air", "°C"), ("humidity", "RH", "%"),
             ("co2", "CO₂", "ppm"), ("par", "Light", "µmol/m²/s"))
VIEWS = [("home", "Perspective", "persp"), ("front", "Front", "front"), ("side", "Side", "side"),
         ("top", "Top", "topv")]
FACTS = ("Stage", "Simulated day", "Tallest plant", "Plants", "Bed health", "Main stress")


def with_unit(value: float, unit: str) -> str:
    if not unit:
        return f"{value:g}"
    return f"{value:g}{unit}" if unit.startswith("%") and len(unit) == 1 else f"{value:g} {unit}"


def describe_scenario(library: PlantLibrary) -> str:
    if not library.scenario_changes:
        return "Conditions stay at the generator's optimum for the whole life of the bed."
    changes = []
    for key, value in library.scenario_changes.items():
        _, phrase, unit, _ = ENVIRONMENT_LABELS.get(key, (key, key, "", True))
        changes.append(f"{phrase} {with_unit(value, unit)}")
    return (f"Optimal conditions until simulated day {library.stress_onset_day}, "
            f"then {', '.join(changes)}.")


class TwinPage(QWidget):
    def __init__(self, session: Session, bridge_factory: Callable | None = None, live_feed=None):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.live_feed = live_feed
        self.libraries, self.problems = find_libraries(session.settings.plant_library)
        self.library: PlantLibrary | None = None
        self._ready = False

        outer = page_layout(self)
        outer.addWidget(PageHeader(
            "3D scenario bed",
            "The buckwheat bed drawn from a rule-based plant generator with assumed growth and "
            "stress responses. It shows what the rules produce, not what the camera saw.",
            ("Simulated",)))

        if not self.libraries:
            empty = label(EXPORT_HINT + ("\n\n" + "\n".join(self.problems) if self.problems else ""),
                          "emptyState", wrap=True)
            empty.setTextInteractionFlags(Qt.TextSelectableByMouse)
            outer.addWidget(empty)
            outer.addStretch(1)
            self.bridge = None
            return

        outer.addWidget(self._build_controls())
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        banner_row = QHBoxLayout(self.banner)
        banner_row.setContentsMargins(16, 10, 12, 10)
        self.match_note = label("", "", wrap=True)
        banner_row.addWidget(self.match_note, 1)
        self.replay_button = QPushButton("Replay")
        self.replay_button.clicked.connect(self._replay)
        self.replay_button.setVisible(False)
        banner_row.addWidget(self.replay_button)
        self.banner.setVisible(False)
        outer.addWidget(self.banner)
        self._showing_match = False
        self._frames: list = []
        self._frame_index = 0
        self._frame_timer = QTimer(self)
        self._frame_timer.setInterval(650)
        self._frame_timer.timeout.connect(self._next_frame)

        self.body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.body.setSpacing(16)
        view_card, view_layout = card((0, 0, 0, 0), 0, shadow=False)
        view_layout.addWidget(self._build_view_bar())
        if bridge_factory is None:
            from ..viewer.bridge import WebBridge
            bridge_factory = WebBridge
        self.bridge = bridge_factory(session.settings.plant_library, self)
        self.bridge.message.connect(self._on_message)
        self.bridge.widget.setMinimumHeight(260)
        view_layout.addWidget(self.bridge.widget, 1)
        status_row = QHBoxLayout()
        status_row.setContentsMargins(18, 8, 18, 8)
        status_row.setSpacing(8)
        self.spinner = Spinner(14)
        self.spinner.start()
        status_row.addWidget(self.spinner)
        self.status = label("Starting the 3D view", "faint", wrap=True)
        status_row.addWidget(self.status, 1)
        status_row.addWidget(label("Drag to turn · scroll to zoom · right-drag to move", "faint"))
        view_layout.addLayout(status_row)
        view_layout.addWidget(self._build_states())
        self.body.addWidget(view_card, 1)
        self.facts_column = self._build_facts()
        self.body.addWidget(self.facts_column)
        outer.addLayout(self.body, 1)

        self._play = QTimer(self)
        self._play.setInterval(700)
        self._play.timeout.connect(self._play_step)
        self.scenario_box.setCurrentIndex(0)
        self._scenario_changed()
        theme.notifier().changed.connect(self._theme_changed)
        if live_feed is not None:
            live_feed.changed.connect(self._show_live)
            live_feed.ticked.connect(self._show_live)
        self._paint_icons()
        self._show_live()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if getattr(self, "bridge", None) is None:
            return
        wide = event.size().width() >= 1500
        self.body.setDirection(QBoxLayout.Direction.LeftToRight if wide
                               else QBoxLayout.Direction.TopToBottom)
        if wide:
            self.facts_column.setFixedWidth(400)
        else:
            self.facts_column.setMinimumWidth(0)
            self.facts_column.setMaximumWidth(16777215)

    # ---- construction -------------------------------------------------------

    def _build_controls(self) -> QWidget:
        frame, row = card((18, 12, 18, 12), 12, horizontal=True)
        row.addWidget(label("Scenario", "muted"))
        self.scenario_box = QComboBox()
        self.scenario_box.setMinimumWidth(240)
        for library in self.libraries:
            self.scenario_box.addItem(library.title)
        self.scenario_box.currentIndexChanged.connect(self._scenario_changed)
        row.addWidget(self.scenario_box)
        separator = QFrame()
        separator.setObjectName("inset")
        separator.setFixedSize(1, 28)
        row.addWidget(separator)
        row.addWidget(label("Growth state", "muted"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setPageStep(1)
        self.slider.valueChanged.connect(self._state_changed)
        row.addWidget(self.slider, 1)
        self.state_label = label("", "strong")
        self.state_label.setMinimumWidth(170)
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.state_label)
        self.play_button = QPushButton("  Play growth")
        self.play_button.setObjectName("primary")
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self._toggle_play)
        row.addWidget(self.play_button)
        return frame

    def _build_view_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("viewBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(10)
        row.addWidget(label("View", "muted"))
        self.view_switch = Segmented([(key, text, icon_name) for key, text, icon_name in VIEWS], "home")
        self.view_switch.chosen.connect(self._set_view)
        row.addWidget(self.view_switch)
        self.reset_button = QPushButton("  Reset")
        self.reset_button.setToolTip("Back to the starting view")
        self.reset_button.clicked.connect(self._reset)
        row.addWidget(self.reset_button)
        row.addStretch(1)
        self.rotate_button = QPushButton("  Auto-rotate")
        self.rotate_button.setCheckable(True)
        self.rotate_button.toggled.connect(self._rotate)
        row.addWidget(self.rotate_button)
        return bar

    def _build_states(self) -> QWidget:
        holder = QFrame()
        holder.setObjectName("statesStrip")
        column = QVBoxLayout(holder)
        column.setContentsMargins(16, 10, 16, 14)
        column.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label("Growth states", "strong"))
        top.addStretch(1)
        self.states_note = label("", "faint")
        top.addWidget(self.states_note)
        column.addLayout(top)
        self.states_area = QScrollArea()
        self.states_area.setWidgetResizable(True)
        self.states_area.setFrameShape(QFrame.Shape.NoFrame)
        self.states_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.states_area.setFixedHeight(62)
        self.states_holder = QWidget()
        self.states_row = QHBoxLayout(self.states_holder)
        self.states_row.setContentsMargins(0, 0, 0, 4)
        self.states_row.setSpacing(8)
        self.states_area.setWidget(self.states_holder)
        column.addWidget(self.states_area)
        self.state_buttons: list[QPushButton] = []
        self._state_group = QButtonGroup(self)
        self._state_group.setExclusive(True)
        return holder

    def _fill_states(self) -> None:
        for button in self.state_buttons:
            self._state_group.removeButton(button)
        self.state_buttons = []
        clear_layout(self.states_row)
        p = theme.current()
        for index, state in enumerate(self.library.states):
            button = QPushButton(f"d{state.simulated_day:.0f}")
            button.setObjectName("frameChip")
            button.setCheckable(True)
            button.setIcon(icons.icon("sprout", p.mu, p.active_tx, 13))
            button.setToolTip(f"State {index + 1}: {state.stage}, simulated day {state.simulated_day:.1f}")
            button.clicked.connect(lambda _=False, i=index: self.slider.setValue(i))
            self._state_group.addButton(button)
            self.states_row.addWidget(button)
            self.state_buttons.append(button)
        self.states_row.addStretch(1)
        self.states_note.setText(f"{len(self.library.states)} pre-built frames · {self.library.title}")

    def _build_facts(self) -> QWidget:
        # The column keeps every card at its natural height (wrapped text included).
        # If the window is ever too short for all three cards, the column scrolls on
        # its own instead of squeezing the text into overlapping lines.
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFixedWidth(400)
        holder = QWidget()
        area.setWidget(holder)
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(16)

        frame, layout = card((18, 16, 18, 16), 10)
        layout.addLayout(card_title("Simulated plant state", ("sprout", "green"),
                                    right=[chip("Simulated")]))
        # What the scenario assumes: shown when hovering over this card.
        self.scenario_note = label("", "muted", wrap=True)
        self.scenario_note.setVisible(False)
        layout.addWidget(self.scenario_note)
        self.state_card = frame
        grid = QGridLayout()
        grid.setSpacing(8)
        self.fact_values: dict[str, QLabel] = {}
        for index, name in enumerate(FACTS):
            tile = QFrame()
            tile.setObjectName("inset")
            box = QVBoxLayout(tile)
            box.setContentsMargins(12, 8, 12, 8)
            box.setSpacing(0)
            box.addWidget(label(name, "tileName"))
            value = label("", "tileValue")
            box.addWidget(value)
            grid.addWidget(tile, index // 2, index % 2)
            self.fact_values[name] = value
        layout.addLayout(grid)
        column.addWidget(frame)

        frame, layout = card((18, 14, 18, 14), 4)
        layout.addLayout(card_title("Conditions the rules assumed"))
        self.environment_values: dict[str, QLabel] = {}
        for key, (name, _, unit, _) in ENVIRONMENT_LABELS.items():
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(Badge(*ENVIRONMENT_BADGES[key], size=20))
            row.addWidget(label(name, ""), 1)
            value = label("", "strong")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(value)
            layout.addLayout(row)
            self.environment_values[key] = value
        unmeasured = " or ".join(name.removeprefix("Soil ") if i else name
                                 for i, (name, _, _, measured) in
                                 enumerate(v for v in ENVIRONMENT_LABELS.values() if not v[3]))
        layout.addWidget(label(f"No sensor for {unmeasured}: fixed defaults. Soil moisture here is "
                               "a percentage; the rig records uncalibrated counts.", "faint", wrap=True))
        column.addWidget(frame)

        frame, layout = card((18, 16, 18, 16), 10)
        self.live_chip = status_chip("", "neutral")
        frame.setToolTip("Live readings, shown for comparison only: the simulated bed does not use them.")
        layout.addLayout(card_title("Greenhouse now", right=[self.live_chip]))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.live_values: dict[str, QLabel] = {}
        for index, (source, name, unit) in enumerate(LIVE_ROWS):
            value = label("", "", rich=True)
            grid.addWidget(value, index // 2, index % 2)
            self.live_values[source] = value
        layout.addLayout(grid)

        column.addWidget(frame)
        column.addStretch(1)
        return area

    def _paint_icons(self) -> None:
        p = theme.current()
        self.reset_button.setIcon(icons.icon("reset", p.tx2, size=15))
        self.rotate_button.setIcon(icons.icon("rotate", p.tx2, p.active_tx, 15))
        self.play_button.setIcon(icons.icon("pause" if self.play_button.isChecked() else "play",
                                            p.on_accent, size=13))
        for button in self.state_buttons:
            button.setIcon(icons.icon("sprout", p.mu, p.active_tx, 13))

    # ---- the view -----------------------------------------------------------

    def _set_view(self, name: str) -> None:
        if name == "home":
            self.bridge.reset_view()
        elif hasattr(self.bridge, "set_view"):
            self.bridge.set_view(name)

    def _reset(self) -> None:
        self.view_switch.set_current("home")
        self.bridge.reset_view()

    def _rotate(self, on: bool) -> None:
        if hasattr(self.bridge, "set_auto_rotate"):
            self.bridge.set_auto_rotate(on)

    def _send_theme(self) -> None:
        if self.bridge is not None and hasattr(self.bridge, "set_theme"):
            p = theme.current()
            colours = {"center": p.scene_center, "edge": p.scene_edge, "ink": p.tx, "muted": p.mu,
                       "card": p.card, "line": p.line2, "orange": p.orange, "hover": p.hover}
            self.bridge.set_theme(colours, motion_enabled())

    def _theme_changed(self) -> None:
        self._paint_icons()
        self._send_theme()
        self._state_changed()
        self._show_live()

    # ---- live readings (observed, shown apart from the simulation) ----------

    def _show_live(self) -> None:
        if not hasattr(self, "live_values"):
            return
        from .live_feed import LIVE, received_text

        feed = self.live_feed
        snapshot = feed.last_snapshot if feed is not None else None
        p = theme.current()
        for source, name, unit in LIVE_ROWS:
            value_label = self.live_values[source]
            text = "–"
            if snapshot is not None:
                item = snapshot.by_source(source)
                value = item.value
                if isinstance(value, (int, float)) and not isinstance(value, bool) and item.state == "ok":
                    text = f"{value:,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"
                else:
                    text = "no value"
            value_label.setText(f"<span style='color:{p.tx2}'>{name}</span> <b>{text} {unit}</b>")
        if feed is None or snapshot is None:
            set_status(self.live_chip, "No reading yet", "neutral")
            return
        when = received_text(snapshot.received)
        if feed.state == LIVE and not feed.stale:
            set_status(self.live_chip, f"Live · {when}", "good")
        else:
            set_status(self.live_chip, f"Offline · {when}", "warning")

    # ---- behaviour ----------------------------------------------------------

    def show_match(self, library_key: str, state_index: int, note: str) -> None:
        """Show the pre-built state chosen for a simulated day, with its explanation."""
        self._frame_timer.stop()
        self._frames = []
        self.replay_button.setVisible(False)
        self._show_with_note(library_key, state_index, note)

    def _show_with_note(self, library_key: str, state_index: int, note: str) -> bool:
        keys = [library.key for library in self.libraries]
        if library_key not in keys:
            return False
        self._showing_match = True
        self.scenario_box.setCurrentIndex(keys.index(library_key))
        self.slider.setValue(state_index)
        self._showing_match = False
        self.match_note.setText(note)
        self.banner.setVisible(True)
        return True

    def play_frames(self, frames: list) -> None:
        """Play a sequence of frames (objects with library_key, state_index, note)."""
        self._frame_timer.stop()
        self.play_button.setChecked(False)
        self._frames = list(frames)
        self._frame_index = -1
        self.replay_button.setVisible(False)
        if self._frames:
            self._next_frame()
            self._frame_timer.start()

    def _next_frame(self) -> None:
        self._frame_index += 1
        if self._frame_index >= len(self._frames):
            self._frame_timer.stop()
            self.replay_button.setVisible(bool(self._frames))
            return
        frame = self._frames[self._frame_index]
        position = f"Frame {self._frame_index + 1} of {len(self._frames)}. "
        if not self._show_with_note(frame.library_key, frame.state_index, position + frame.note):
            self._frame_timer.stop()

    def _replay(self) -> None:
        self.play_frames(self._frames)

    def _stop_sequence(self) -> None:
        """The user took over the controls: stop any animation and its note."""
        self._frame_timer.stop()
        self._frames = []
        self.banner.setVisible(False)

    def reload_libraries(self) -> None:
        """Pick up libraries created since the page opened (a new custom build)."""
        if self.bridge is None:
            return
        current = self.library.key if self.library else None
        self.libraries, self.problems = find_libraries(self.session.settings.plant_library)
        if not self.libraries:
            return
        keys = [library.key for library in self.libraries]
        self._showing_match = True
        self.scenario_box.blockSignals(True)
        self.scenario_box.clear()
        self.scenario_box.addItems([library.title for library in self.libraries])
        self.scenario_box.setCurrentIndex(keys.index(current) if current in keys else 0)
        self.scenario_box.blockSignals(False)
        self._scenario_changed()
        self._showing_match = False

    def _scenario_changed(self) -> None:
        if not self._showing_match:
            self._stop_sequence()
        self.library = self.libraries[self.scenario_box.currentIndex()]
        self.scenario_note.setText(self.library.description or describe_scenario(self.library))
        self.state_card.setToolTip(self.scenario_note.text())
        last = len(self.library.states) - 1
        self.slider.blockSignals(True)
        self.slider.setRange(0, last)
        self.slider.setValue(min(self.slider.value(), last))
        self.slider.blockSignals(False)
        self._fill_states()
        self._state_changed()

    def _state_changed(self) -> None:
        if self.library is None:
            return
        if not self._showing_match:
            self._stop_sequence()
        library = self.library
        state = library.states[self.slider.value()]
        self.state_label.setText(f"{state.index + 1} of {len(library.states)} · "
                                 f"day {state.simulated_day:.0f} of {library.days_to_maturity:.0f}")
        if 0 <= self.slider.value() < len(self.state_buttons):
            self.state_buttons[self.slider.value()].setChecked(True)
            self.states_area.ensureWidgetVisible(self.state_buttons[self.slider.value()])
        facts = self.fact_values
        facts["Stage"].setText(state.stage)
        facts["Simulated day"].setText(f"{state.simulated_day:.1f}")
        facts["Tallest plant"].setText(f"{state.tallest_plant_m * 100:.1f} cm")
        dead = f", {state.dead_plants} dead" if state.dead_plants else ""
        facts["Plants"].setText(f"{state.plants}{dead}")
        p = theme.current()
        if state.health_mean is None:
            facts["Bed health"].setText("not simulated")
            facts["Bed health"].setStyleSheet("")
        else:
            facts["Bed health"].setText(f"{HEALTH_TEXT.get(state.health_state, state.health_state)} · "
                                        f"{state.health_mean:.2f}")
            colour = p.green if state.health_state == "HEALTHY" else \
                p.amber if state.health_state in ("MILD_STRESS", "MODERATE_STRESS") else p.red
            facts["Bed health"].setStyleSheet(f"color: {colour};")
        facts["Main stress"].setText(stress_text(state.dominant_stress))
        for key, value_label in self.environment_values.items():
            value = state.environment.get(key)
            unit = ENVIRONMENT_LABELS[key][2]
            value_label.setText("" if value is None else with_unit(value, unit))
        self._send_state()

    def _send_state(self) -> None:
        if not self._ready or self.library is None:
            return
        states = self.library.states
        index = self.slider.value()
        following = states[index + 1].file if index + 1 < len(states) else None
        self.bridge.show_state(self.library.key, self.library.soil_file,
                               states[index].file, following)

    def _on_message(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "ready":
            self._ready = True
            self.status.setText("3D view ready")
            self._send_theme()
            self._send_state()
        elif kind == "shown":
            self.spinner.stop()
            self.status.setText(f"Drawn in {message.get('milliseconds', 0)} ms, "
                                f"{message.get('triangles', 0):,} triangles")
        elif kind == "error":
            self.spinner.stop()
            text = f"3D view problem: {message.get('message', 'unknown')}."
            if not self._ready:
                text += (" To find settings that work on this computer, run the 3D check "
                         "(see the user guide, section 9).")
            self.status.setText(text)

    def _toggle_play(self, playing: bool) -> None:
        self.play_button.setText("  Pause" if playing else "  Play growth")
        self._paint_icons()
        if playing:
            self._stop_sequence()
            if self.slider.value() == self.slider.maximum():
                self.slider.setValue(0)
            self._play.start()
        else:
            self._play.stop()

    def _play_step(self) -> None:
        if self.slider.value() < self.slider.maximum():
            self.slider.setValue(self.slider.value() + 1)
        else:
            self.play_button.setChecked(False)

    def shut_down(self) -> None:
        if getattr(self, "bridge", None) is not None and hasattr(self.bridge, "shut_down"):
            self.bridge.shut_down()
