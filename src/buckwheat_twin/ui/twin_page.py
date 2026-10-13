"""The 3D twin: the plant bed drawn inside the application.

The bed comes from pre-exported plant libraries (see viewer.library). It is
a hypothetical simulation and the page says so beside the view.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout, QWidget)

from ..simulation.scenario import stress_text
from ..viewer.library import PlantLibrary, find_libraries
from .session import Session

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
HEALTH_TEXT = {"HEALTHY": "Healthy", "MILD_STRESS": "Mild stress",
               "MODERATE_STRESS": "Moderate stress", "SEVERE_STRESS": "Severe stress",
               "CRITICAL": "Critical", "DEAD": "Dead"}
EXPORT_HINT = ("No plant library was found in assets\\exported. Create one with:\n"
               "blender --background --factory-startup --python "
               "scripts\\export_plant_states.py -- --scenario OPTIMAL")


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
    def __init__(self, session: Session, bridge_factory: Callable | None = None):
        super().__init__()
        self.setObjectName("page")
        self.session = session
        self.libraries, self.problems = find_libraries(session.settings.plant_library)
        self.library: PlantLibrary | None = None
        self._ready = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(10)
        heading = QHBoxLayout()
        title = QLabel("3D twin")
        title.setObjectName("pageTitle")
        heading.addWidget(title)
        simulated = QLabel("Simulated")
        simulated.setObjectName("chipSimulated")
        simulated.setToolTip("Drawn from rules with assumed parameters. "
                             "Not a photograph, a measurement or a prediction.")
        heading.addWidget(simulated)
        heading.addStretch(1)
        outer.addLayout(heading)
        note = QLabel("This bed is drawn by a rule-based generator using assumed growth and "
                      "stress responses. It shows what the rules produce, not what was measured.")
        note.setObjectName("pageNote")
        note.setWordWrap(True)
        outer.addWidget(note)

        if not self.libraries:
            empty = QLabel(EXPORT_HINT + ("\n\n" + "\n".join(self.problems) if self.problems else ""))
            empty.setObjectName("card")
            empty.setContentsMargins(16, 14, 16, 14)
            empty.setTextInteractionFlags(Qt.TextSelectableByMouse)
            outer.addWidget(empty)
            outer.addStretch(1)
            self.bridge = None
            return

        outer.addLayout(self._build_controls())
        self.banner = QFrame()
        self.banner.setObjectName("card")
        banner_row = QHBoxLayout(self.banner)
        banner_row.setContentsMargins(12, 6, 8, 6)
        self.match_note = QLabel()
        self.match_note.setWordWrap(True)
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
        body = QHBoxLayout()
        body.setSpacing(12)
        view_card = QFrame()
        view_card.setObjectName("card")
        view_layout = QVBoxLayout(view_card)
        view_layout.setContentsMargins(1, 1, 1, 6)
        view_layout.setSpacing(4)
        if bridge_factory is None:
            from ..viewer.bridge import WebBridge
            bridge_factory = WebBridge
        self.bridge = bridge_factory(session.settings.plant_library, self)
        self.bridge.message.connect(self._on_message)
        view_layout.addWidget(self.bridge.widget, 1)
        self.status = QLabel("Starting the 3D view")
        self.status.setObjectName("caption")
        self.status.setContentsMargins(10, 0, 10, 0)
        view_layout.addWidget(self.status)
        body.addWidget(view_card, 1)
        body.addWidget(self._build_facts())
        outer.addLayout(body, 1)

        self._play = QTimer(self)
        self._play.setInterval(700)
        self._play.timeout.connect(self._play_step)
        self.scenario_box.setCurrentIndex(0)
        self._scenario_changed()

    # ---- construction -------------------------------------------------------

    def _build_controls(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Scenario"))
        self.scenario_box = QComboBox()
        self.scenario_box.setMinimumWidth(190)
        for library in self.libraries:
            self.scenario_box.addItem(library.title)
        self.scenario_box.currentIndexChanged.connect(self._scenario_changed)
        row.addWidget(self.scenario_box)
        row.addSpacing(10)
        row.addWidget(QLabel("Growth state"))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setPageStep(1)
        self.slider.valueChanged.connect(self._state_changed)
        row.addWidget(self.slider, 1)
        self.state_label = QLabel()
        self.state_label.setMinimumWidth(190)
        row.addWidget(self.state_label)
        self.play_button = QPushButton("Play growth")
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self._toggle_play)
        row.addWidget(self.play_button)
        self.reset_button = QPushButton("Reset view")
        self.reset_button.clicked.connect(lambda: self.bridge.reset_view())
        row.addWidget(self.reset_button)
        return row

    def _build_facts(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(300)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        self.scenario_note = QLabel()
        self.scenario_note.setWordWrap(True)
        layout.addWidget(self.scenario_note)

        self.fact_grid = QGridLayout()
        self.fact_grid.setHorizontalSpacing(10)
        self.fact_grid.setVerticalSpacing(4)
        self.fact_values: dict[str, QLabel] = {}
        for row, name in enumerate(("Stage", "Simulated day", "Tallest plant", "Plants",
                                    "Bed health", "Main stress")):
            caption = QLabel(name)
            caption.setObjectName("caption")
            value = QLabel()
            value.setObjectName("readoutValue")
            value.setWordWrap(True)
            self.fact_grid.addWidget(caption, row, 0, Qt.AlignTop)
            self.fact_grid.addWidget(value, row, 1)
            self.fact_values[name] = value
        self.fact_grid.setColumnStretch(1, 1)
        layout.addLayout(self.fact_grid)

        heading = QLabel("Conditions the rules assumed")
        heading.setObjectName("chartTitle")
        layout.addWidget(heading)
        self.environment_grid = QGridLayout()
        self.environment_grid.setHorizontalSpacing(10)
        self.environment_grid.setVerticalSpacing(3)
        self.environment_values: dict[str, QLabel] = {}
        for row, (key, (label, _, unit, _)) in enumerate(ENVIRONMENT_LABELS.items()):
            caption = QLabel(label)
            caption.setObjectName("caption")
            value = QLabel()
            value.setObjectName("readoutValue")
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            unit_label = QLabel(unit)
            unit_label.setObjectName("caption")
            self.environment_grid.addWidget(caption, row, 0)
            self.environment_grid.addWidget(value, row, 1)
            self.environment_grid.addWidget(unit_label, row, 2)
            self.environment_values[key] = value
        self.environment_grid.setColumnStretch(0, 1)
        layout.addLayout(self.environment_grid)
        unmeasured = ", ".join(label for label, _, _, measured in ENVIRONMENT_LABELS.values()
                               if not measured)
        missing = QLabel(f"The rig has no sensor for: {unmeasured}. Those values are fixed "
                         "defaults. Soil moisture here is a percentage, while the rig records "
                         "uncalibrated counts.")
        missing.setObjectName("caption")
        missing.setWordWrap(True)
        layout.addWidget(missing)

        hint = QLabel("Drag to turn the bed, scroll to zoom, right-drag to move.")
        hint.setObjectName("caption")
        hint.setWordWrap(True)
        layout.addStretch(1)
        layout.addWidget(hint)
        return card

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
        last = len(self.library.states) - 1
        self.slider.blockSignals(True)
        self.slider.setRange(0, last)
        self.slider.setValue(min(self.slider.value(), last))
        self.slider.blockSignals(False)
        self._state_changed()

    def _state_changed(self) -> None:
        if not self._showing_match:
            self._stop_sequence()
        library = self.library
        state = library.states[self.slider.value()]
        self.state_label.setText(f"{state.index + 1} of {len(library.states)}, "
                                 f"day {state.simulated_day:.0f} of {library.days_to_maturity:.0f}")
        facts = self.fact_values
        facts["Stage"].setText(state.stage)
        facts["Simulated day"].setText(f"{state.simulated_day:.1f}")
        facts["Tallest plant"].setText(f"{state.tallest_plant_m * 100:.1f} cm")
        dead = f", {state.dead_plants} dead" if state.dead_plants else ""
        facts["Plants"].setText(f"{state.plants}{dead}")
        if state.health_mean is None:
            facts["Bed health"].setText("not simulated")
        else:
            facts["Bed health"].setText(f"{HEALTH_TEXT.get(state.health_state, state.health_state)}, "
                                        f"{state.health_mean:.2f} of 1")
        facts["Main stress"].setText(stress_text(state.dominant_stress))
        for key, label in self.environment_values.items():
            value = state.environment.get(key)
            label.setText("" if value is None else f"{value:g}")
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
            self._send_state()
        elif kind == "shown":
            self.status.setText(f"Drawn in {message.get('milliseconds', 0)} ms, "
                                f"{message.get('triangles', 0):,} triangles")
        elif kind == "error":
            text = f"3D view problem: {message.get('message', 'unknown')}."
            if not self._ready:
                text += (" To find settings that work on this computer, run the 3D check "
                         "(see the user guide, section 9).")
            self.status.setText(text)
            self.status.setWordWrap(True)

    def _toggle_play(self, playing: bool) -> None:
        self.play_button.setText("Pause" if playing else "Play growth")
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
