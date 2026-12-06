"""What the menu sets, and the file that keeps it between runs.

The settings are saved as JSON in the user's settings folder. A value the file
doesn't have, or one the app no longer knows, falls back to its default, so an
old or broken file never stops the app from starting.
"""
import json
import os
import sys
from pathlib import Path

import chart_common
import fretted_drawer
import guitar_drawer
import piano_drawer

# The kinds of chord, each with an example of how it is written
CHORD_KINDS = {"Major": "", "Minor": "-", "Augmented": "+", "Diminished": "°", "Seventh": "7"}
# The kinds of seventh chord, picked under Seventh. Dominant is the one Seventh alone used to mean.
SEVENTH_KINDS = {"Dominant": "7", "Major": "M7", "Minor": "-7", "Half-diminished": "ø7", "Diminished": "°7"}
ROOTS = ["c", "c#", "d", "d#", "e", "f", "f#", "g", "g#", "a", "a#", "b"]

# The module that draws the chords of each instrument, in the order of the menu
DRAWERS = {"Piano": piano_drawer, "Guitar": guitar_drawer,
           **{name: fretted_drawer for name in fretted_drawer.INSTRUMENTS}}
FRETBOARD_DRAWERS = (guitar_drawer, fretted_drawer)  # These take a depth

DEPTH_LABELS = {"All": "All", "Low (1–5)": "Low 1–5", "Mid (6–10)": "Mid 6–10", "High (11+)": "High 11+"}
MIN_INTERVAL, MAX_INTERVAL = 1, 30  # Seconds between chords

# When the next chord comes, with a MIDI keyboard: after the interval, once the
# chord is played, or whichever comes first. Without one it always comes after the interval.
ADVANCE_MODES = {"either": "Played or timer", "played": "When played", "timer": "Timer only"}
MAX_ROLL_WINDOW = 500  # Milliseconds
APP_FOLDER = "ChordSwitcher"


def settings_path():
    """Where the settings are saved: the usual settings folder of each system."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / APP_FOLDER / "settings.json"


class Settings:
    """What the menu sets. It outlives the views, so going back keeps it."""

    def __init__(self, path=None):
        self.path = path
        self.instrument = "Piano"
        self.tunings = {}  # Instrument -> the name of its picked tuning, when it has several
        self.depth = ("All",)  # "All", or one or two parts of the neck
        self.inversions = {0}
        self.interval = 3
        self.show_help = True
        self.kinds = {"Major"}
        self.sevenths = {"Dominant"}  # The kinds of seventh, when Seventh is picked
        # MIDI, for the piano
        self.midi_device = None  # The name of the picked input, or None for no MIDI
        self.strict = False  # Strict: each note once, in the shown inversion
        self.sustain = False  # Whether notes held by the sustain pedal count
        self.advance = "either"
        self.roll_window = 80  # Milliseconds in which a rolled chord still counts as one

    @property
    def drawer(self):
        return DRAWERS[self.instrument]

    def tunings_of(self):
        """The tunings to choose from for the instrument; empty when it has one or none."""
        tunings = fretted_drawer.INSTRUMENTS.get(self.instrument, ())
        return tunings if len(tunings) > 1 else ()

    @property
    def tuning(self):
        tunings = fretted_drawer.INSTRUMENTS.get(self.instrument)
        return self.tunings.get(self.instrument, tunings[0].name) if tunings else None

    @property
    def uses_midi(self):
        """Whether MIDI applies: it is for the piano, and only with an input picked."""
        return self.drawer is piano_drawer and self.midi_device is not None

    def qualities(self):
        """The qualities of the picked kinds of chord, with the picked sevenths in place of Seventh."""
        qualities = []
        for kind in CHORD_KINDS:
            if kind not in self.kinds:
                continue
            if kind == "Seventh":
                qualities += [SEVENTH_KINDS[name] for name in SEVENTH_KINDS if name in self.sevenths]
            else:
                qualities.append(CHORD_KINDS[kind])
        return qualities

    def chords(self):
        return [root + quality for quality in self.qualities() for root in ROOTS]

    def caption(self):
        """The instrument and its options, shown at the top of the practice view."""
        parts = [self.instrument]
        if self.tunings_of():
            parts.append(self.tuning)
        if self.drawer in FRETBOARD_DRAWERS and self.depth != ("All",):
            parts.append(" + ".join(DEPTH_LABELS[name] for name in self.depth))
        return "  ·  ".join(parts)

    # Saving

    def to_dict(self):
        return {
            "instrument": self.instrument,
            "tunings": dict(self.tunings),
            "depth": list(self.depth),
            "inversions": sorted(self.inversions),
            "interval": self.interval,
            "show_help": self.show_help,
            "kinds": [kind for kind in CHORD_KINDS if kind in self.kinds],
            "sevenths": [name for name in SEVENTH_KINDS if name in self.sevenths],
            "midi_device": self.midi_device,
            "strict": self.strict,
            "sustain": self.sustain,
            "advance": self.advance,
            "roll_window": self.roll_window,
        }

    def update(self, data):
        """Take the values from saved data that are valid, and keep the others."""
        if not isinstance(data, dict):
            return
        value = data.get("instrument")
        if value in DRAWERS:
            self.instrument = value
        tunings = data.get("tunings")
        if isinstance(tunings, dict):
            for instrument, name in tunings.items():
                if name in [t.name for t in fretted_drawer.INSTRUMENTS.get(instrument, ())]:
                    self.tunings[instrument] = name
        depth = data.get("depth")
        if isinstance(depth, list) and depth and all(name in chart_common.DEPTHS for name in depth):
            depth = tuple(name for name in chart_common.DEPTHS if name in depth)
            if depth == ("All",) or ("All" not in depth and len(depth) <= 2):
                self.depth = depth
        inversions = data.get("inversions")
        if isinstance(inversions, list) and inversions and all(n in range(4) for n in inversions):
            self.inversions = set(inversions)
        value = data.get("interval")
        if isinstance(value, int) and not isinstance(value, bool) and MIN_INTERVAL <= value <= MAX_INTERVAL:
            self.interval = value
        kinds = data.get("kinds")
        if isinstance(kinds, list) and all(kind in CHORD_KINDS for kind in kinds):
            self.kinds = set(kinds)
        sevenths = data.get("sevenths")
        if isinstance(sevenths, list) and all(name in SEVENTH_KINDS for name in sevenths):
            self.sevenths = set(sevenths)
        for name in ("show_help", "strict", "sustain"):
            if isinstance(data.get(name), bool):
                setattr(self, name, data[name])
        value = data.get("midi_device")
        if value is None or (isinstance(value, str) and value):
            self.midi_device = value
        if data.get("advance") in ADVANCE_MODES:
            self.advance = data["advance"]
        value = data.get("roll_window")
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_ROLL_WINDOW:
            self.roll_window = value

    @classmethod
    def load(cls, path=None):
        """The saved settings, or the defaults when there are none or they can't be read."""
        settings = cls(path or settings_path())
        try:
            settings.update(json.loads(settings.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        return settings

    def save(self):
        """Save the settings. Failing to is no reason to stop practising, so it stays quiet."""
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
