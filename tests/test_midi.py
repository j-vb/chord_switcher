"""Checks the MIDI chord detection, the connection to a keyboard, and the saved settings.

The connection is tested with a fake MIDI input, so no keyboard or MIDI library is needed.
"""
import json

import pytest

import chord_detect
import midi_input
import piano_drawer
from chord_detect import CORRECT, INCOMPLETE, PENDING, SILENT, WRONG, HeldNotes, check, judge, name_chord
from settings import CHORD_KINDS, ROOTS, SEVENTH_KINDS, Settings

CHORDS = [root + quality for root in ROOTS for quality in CHORD_KINDS.values()]
C, E, G, B_FLAT = 60, 64, 67, 70


def on(note, velocity=90):
    return (0x90, note, velocity)


def off(note):
    return (0x80, note, 0)


def pedal(down):
    return (0xB0, 64, 127 if down else 0)


# Checking a chord

@pytest.mark.parametrize("chord", CHORDS)
def test_every_inversion_in_any_octave_is_correct(chord):
    count = len(piano_drawer.chord_pitches(chord))
    for inversion in range(count):
        for octave in (-24, 0, 12):
            notes = [pitch + octave for pitch in piano_drawer.chord_pitches(chord, inversion)]
            assert check(notes, chord).status == CORRECT
            assert check(notes, chord, inversion, strict=True).status == CORRECT


@pytest.mark.parametrize("chord", CHORDS)
def test_chords_are_named_from_their_notes(chord):
    for inversion in range(len(piano_drawer.chord_pitches(chord))):
        name, found = name_chord(piano_drawer.chord_pitches(chord, inversion))
        assert chord_detect.pitch_classes(name) == chord_detect.pitch_classes(chord)
        if not chord.endswith("+"):  # Augmented chords share their notes with two others
            assert (name, found) == (chord, inversion)


def test_an_augmented_chord_is_named_after_its_bass():
    assert name_chord([E, 68, 72]) == ("e+", 0)
    assert name_chord([68, 72, 76]) == ("g#+", 0)


def test_unknown_notes_have_no_name():
    assert name_chord([]) is None
    assert name_chord([C, 61, 62]) is None


def test_missing_and_extra_notes():
    assert check([], "c").status == SILENT
    assert check([C, E], "c") == chord_detect.Match(INCOMPLETE, missing=(7,))
    assert check([C, E, G, 66], "c") == chord_detect.Match(WRONG, extra=(6,))
    assert check([C, E, G], "c7").missing == (10,)


def test_lenient_allows_doubles_and_any_bass():
    notes = [48, C, E, G, 72]
    assert check(notes, "c").status == CORRECT
    assert check([E, G, 72], "c", inversion=0).status == CORRECT


def test_strict_wants_each_note_once_in_the_shown_inversion():
    assert check([48, C, E, G], "c", 0, strict=True) == chord_detect.Match(WRONG, doubled=True)
    assert check([E, G, 72], "c", 0, strict=True) == chord_detect.Match(WRONG, inversion=True)
    assert check([E, G, 72], "c", 1, strict=True).status == CORRECT
    assert check([E, G, 72], "c", None, strict=True).status == CORRECT


# Following the keys

@pytest.mark.parametrize("chord", [root + quality for root in ROOTS for quality in SEVENTH_KINDS.values()])
@pytest.mark.parametrize("inversion", range(4))
def test_every_seventh_is_checked_in_each_inversion(chord, inversion):
    notes = piano_drawer.chord_pitches(chord, inversion)
    assert check(notes, chord, inversion, strict=True).status == CORRECT
    other = piano_drawer.chord_pitches(chord, (inversion + 1) % 4)
    match = check(other, chord, inversion, strict=True)
    assert match.status == WRONG and match.inversion


def test_a_diminished_seventh_is_named_after_its_bass():
    # Its notes are the same from four roots, like an augmented chord's from three
    assert name_chord([63, 66, 69, 72]) == ("d#°7", 0)
    assert name_chord([60, 63, 66, 69]) == ("c°7", 0)


def test_note_on_with_velocity_zero_is_a_note_off():
    held = HeldNotes(window=0)
    for message in (on(C), on(E), on(E, 0)):
        held.handle(message, 0.0)
    assert held.notes(1.0) == [C]


def test_any_channel_counts_and_other_messages_are_ignored():
    held = HeldNotes(window=0)
    held.handle((0x93, C, 80), 0.0)
    held.handle((0xE0, 0, 64), 0.0)  # Pitch bend
    held.handle((0xB0, 1, 127), 0.0)  # Modulation
    held.handle((0xFE,), 0.0)  # Active sensing
    assert held.notes(1.0) == [C]


def test_a_quick_roll_counts_as_one_chord():
    held = HeldNotes(window=0.08)
    held.handle(on(C), 0.00)
    held.handle(off(C), 0.03)
    held.handle(on(E), 0.04)
    held.handle(on(G), 0.07)
    assert held.notes(0.08) == [C, E, G]
    assert judge(held, 0.08, "c").status == CORRECT
    assert held.notes(0.12) == [E, G]


def test_wrong_waits_for_the_notes_to_settle():
    held = HeldNotes(window=0.08)
    held.handle(on(C), 0.0)
    held.handle(on(61), 0.0)
    assert judge(held, 0.05, "c").status == PENDING
    assert judge(held, 0.10, "c").status == WRONG


def test_the_pedal_holds_notes_only_when_sustain_counts():
    for sustain, expected in ((True, [C, E, G]), (False, [])):
        held = HeldNotes(window=0, sustain=sustain)
        held.handle(pedal(True), 0.0)
        for note in (C, E, G):
            held.handle(on(note), 0.0)
            held.handle(off(note), 0.1)
        assert held.notes(0.2) == expected
        held.handle(pedal(False), 0.3)
        assert held.notes(0.4) == []


def test_a_key_played_again_under_the_pedal_is_held_once():
    held = HeldNotes(window=0, sustain=True)
    held.handle(pedal(True), 0.0)
    held.handle(on(C), 0.0)
    held.handle(off(C), 0.1)
    held.handle(on(C), 0.2)
    held.handle(pedal(False), 0.3)
    assert held.notes(0.4) == [C]


def test_note_names_follow_the_chord():
    assert chord_detect.note_name(63, "c-") == "E♭"
    assert chord_detect.note_name(63, "e") == "D♯"
    assert chord_detect.note_name(B_FLAT) == "A♯"


# The connection

class FakeInput:
    """Stands in for rtmidi2.MidiIn."""

    def __init__(self, ports=()):
        self.ports = list(ports)
        self.open = None
        self.callback = None

    def open_port(self, index):
        self.open = self.ports[index]

    def close_port(self):
        self.open = None


def connection(*ports):
    fake = FakeInput(ports)
    clock = iter(range(1000)).__next__
    return fake, midi_input.MidiInput(HeldNotes(window=0), make_input=lambda: fake, clock=clock)


def test_it_connects_to_the_picked_input():
    fake, midi = connection("Other 0", "Kawai ES120 1")
    assert midi.status() == midi_input.OFF
    midi.want("Kawai ES120 1")
    midi.refresh()
    assert midi.status() == midi_input.CONNECTED and fake.open == "Kawai ES120 1"
    for message in (on(C), on(E), on(G)):
        fake.callback(message, 0.0)
    notes, match = midi.judge("c")
    assert notes == [C, E, G] and match.status == CORRECT


def test_unplugging_and_plugging_in_again():
    fake, midi = connection("Kawai ES120 1")
    midi.want("Kawai ES120 1")
    midi.refresh()
    fake.callback(on(C), 0.0)
    fake.ports = []
    midi.refresh()
    assert midi.status() == midi_input.WAITING and fake.open is None
    assert midi.notes() == []  # The key held when it went doesn't stay down
    fake.ports = ["Kawai ES120 2"]  # Windows may number it differently now
    midi.refresh()
    assert midi.status() == midi_input.CONNECTED and fake.open == "Kawai ES120 2"


def test_picking_another_input_or_none():
    fake, midi = connection("A 0", "B 1")
    midi.want("A 0")
    midi.refresh()
    midi.want("B 1")
    midi.refresh()
    assert fake.open == "B 1"
    midi.want(None)
    midi.refresh()
    assert midi.status() == midi_input.OFF and fake.open is None


def test_without_midi_it_is_unavailable():
    def broken():
        raise RuntimeError("MidiInAlsa::initialize: error creating ALSA sequencer client object.\nmore")

    midi = midi_input.MidiInput(HeldNotes(), make_input=broken)
    midi.want("Kawai ES120")
    midi.refresh()
    midi.start()
    assert midi.status() == midi_input.UNAVAILABLE
    assert midi.error == "MidiInAlsa::initialize: error creating ALSA sequencer client object."


def test_bluetooth_inputs_are_added_to_the_list_once():
    usb = FakeInput(["Casio USB-MIDI 0"])
    winrt = FakeInput(["Casio USB-MIDI", "ES120 (Bluetooth MIDI IN)"])  # WinRT also sees the USB one
    combined = midi_input.CombinedInput([usb, winrt])
    assert combined.ports == ["Casio USB-MIDI 0", "ES120 (Bluetooth MIDI IN)"]


def test_a_combined_input_opens_and_listens_on_the_right_one():
    usb, winrt = FakeInput(["USB 0"]), FakeInput(["ES120 (Bluetooth MIDI IN)"])
    combined = midi_input.CombinedInput([usb, winrt])
    midi = midi_input.MidiInput(HeldNotes(window=0), make_input=lambda: combined,
                                clock=iter(range(1000)).__next__)
    midi.want("ES120 (Bluetooth MIDI IN)")
    midi.refresh()
    assert winrt.open == "ES120 (Bluetooth MIDI IN)" and usb.open is None
    for message in (on(C), on(E), on(G)):
        winrt.callback(message, 0.0)
    assert midi.notes() == [C, E, G]
    midi.want("USB 0")
    midi.refresh()
    assert usb.open == "USB 0" and winrt.open is None and winrt.callback is None


def test_a_combined_input_skips_one_that_fails_to_list():
    class Broken(FakeInput):
        @property
        def ports(self):
            raise OSError("gone")

        @ports.setter
        def ports(self, value):
            pass

    combined = midi_input.CombinedInput([Broken(), FakeInput(["A 0"])])
    assert combined.ports == ["A 0"]


def test_winrt_messages_become_bytes():
    midi_types = pytest.importorskip("winrt.windows.devices.midi")
    winrt = midi_input.WinRTInput()
    got = []
    winrt.callback = lambda message, _timestamp: got.append(message)

    class Args:
        message = midi_types.MidiNoteOnMessage(0, C, 90)

    winrt._on_message(None, Args)
    assert got == [list(on(C))]


def test_base_names():
    assert midi_input.base_name("Kawai ES120:Kawai ES120 MIDI 1 24:0") == "Kawai ES120:Kawai ES120 MIDI"
    assert midi_input.find_port("Kawai ES120 0", ["USB 0", "Kawai ES120 3"]) == 1
    assert midi_input.find_port("Kawai ES120 0", ["USB 0"]) is None


# Saved settings

def test_settings_survive_a_restart(tmp_path):
    path = tmp_path / "ChordSwitcher" / "settings.json"
    settings = Settings.load(path)
    settings.instrument = "Banjo"
    settings.tunings = {"Banjo": "Double C"}
    settings.depth = ("Low (1–5)", "High (11+)")
    settings.inversions = {1, 2}
    settings.interval = 7
    settings.show_help = False
    settings.kinds = {"Minor", "Seventh"}
    settings.sevenths = {"Major", "Half-diminished"}
    settings.midi_device = "Kawai ES120 1"
    settings.strict = settings.sustain = True
    settings.advance = "played"
    settings.roll_window = 120
    settings.save()
    assert Settings.load(path).to_dict() == settings.to_dict()


def test_bad_saved_settings_fall_back_to_the_defaults(tmp_path):
    path = tmp_path / "settings.json"
    defaults = Settings(path).to_dict()
    path.write_text("not json", encoding="utf-8")
    assert Settings.load(path).to_dict() == defaults
    path.write_text(json.dumps({"instrument": "Kazoo", "interval": 99, "depth": ["All", "Low (1–5)"],
                                "inversions": [], "kinds": ["Sus"], "sevenths": ["Sixth"], "advance": "never", "strict": "yes",
                                "midi_device": 3, "tunings": {"Guitar": "Drop D"}, "roll_window": -1}),
                    encoding="utf-8")
    assert Settings.load(path).to_dict() == defaults


def test_missing_settings_folder_is_made(tmp_path):
    path = tmp_path / "deeper" / "settings.json"
    Settings(path).save()
    assert json.loads(path.read_text(encoding="utf-8"))["instrument"] == "Piano"


def test_seventh_picks_the_kinds_of_seventh():
    settings = Settings()
    settings.kinds = {"Major", "Seventh"}
    assert settings.qualities() == ["", "7"]  # Dominant, as Seventh alone always meant
    settings.sevenths = {"Diminished", "Minor"}
    assert settings.qualities() == ["", "-7", "°7"]
    assert len(settings.chords()) == 3 * len(ROOTS)
    settings.sevenths = set()
    assert settings.qualities() == [""]
    settings.kinds = {"Minor"}
    settings.sevenths = {"Major"}
    assert settings.qualities() == ["-"]


def test_old_settings_without_sevenths_keep_the_dominant(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"kinds": ["Seventh"]}), encoding="utf-8")
    assert Settings.load(path).chords() == [root + "7" for root in ROOTS]
