"""Works out which chord is played on a MIDI keyboard, and whether it is the one asked for.

This is plain Python with no MIDI library, so it can be tested on its own:
HeldNotes turns MIDI messages into the notes that sound now, and check compares
those notes with a chord. Notes are MIDI numbers, and a pitch class is a note
without its octave, from 0 (C) to 11 (B).
"""
from dataclasses import dataclass

import chart_common
import piano_drawer
from settings import ROOTS

NOTE_OFF, NOTE_ON, CONTROL_CHANGE = 0x80, 0x90, 0xB0
SUSTAIN_PEDAL = 64  # The controller number of the sustain pedal, down from a value of 64
SHARP_NAMES = ("C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B")

# What check finds
SILENT = "silent"  # Nothing played
INCOMPLETE = "incomplete"  # Only notes of the chord, but not all of them
WRONG = "wrong"  # A note outside the chord, or, when strict, a doubled note or another inversion
CORRECT = "correct"
PENDING = "pending"  # Looks wrong, but the notes are still changing, as in a rolled chord


class HeldNotes:
    """The notes that sound, from the Note On, Note Off and sustain pedal messages.

    A released note still counts for the roll window, so a chord played as a quick
    roll, letting go of the first notes early, counts as one. With sustain on, notes
    released while the sustain pedal is down count until the pedal comes up.
    Times are in seconds, from any clock that only goes forward.
    """

    def __init__(self, window=0.08, sustain=False):
        self.window = window
        self.sustain = sustain
        self.down = set()  # Keys held
        self.pedalled = set()  # Released keys the pedal holds
        self.released = {}  # Released keys still in the roll window -> when they were released
        self.pedal = False
        self.changed = None  # When the notes last changed

    def handle(self, message, now):
        """Take one MIDI message, as a sequence of bytes. Others than the ones above are ignored."""
        if len(message) < 3:
            return
        kind, data, value = message[0] & 0xF0, message[1], message[2]
        if kind == NOTE_ON and value > 0:
            self.press(data, now)
        elif kind == NOTE_OFF or kind == NOTE_ON:  # A Note On with velocity 0 is a Note Off
            self.release(data, now)
        elif kind == CONTROL_CHANGE and data == SUSTAIN_PEDAL:
            self.set_pedal(value >= 64, now)

    def press(self, note, now):
        self.down.add(note)
        self.pedalled.discard(note)
        self.released.pop(note, None)
        self.changed = now

    def release(self, note, now):
        if note not in self.down:
            return
        self.down.discard(note)
        if self.pedal and self.sustain:
            self.pedalled.add(note)
        else:
            self.released[note] = now
        self.changed = now

    def set_pedal(self, down, now):
        if self.pedal and not down and self.pedalled:
            for note in self.pedalled:
                self.released[note] = now
            self.pedalled.clear()
            self.changed = now
        self.pedal = down

    def notes(self, now):
        """The notes that count now, lowest first."""
        for note, when in list(self.released.items()):
            if now - when >= self.window:
                del self.released[note]
        return sorted(self.down | self.pedalled | set(self.released))

    def settled(self, now):
        """Whether the notes have stayed the same for the roll window."""
        return self.changed is None or now - self.changed >= self.window

    def clear(self):
        self.__init__(self.window, self.sustain)


@dataclass(frozen=True)
class Match:
    status: str
    missing: tuple = ()  # Pitch classes of the chord not played
    extra: tuple = ()  # Pitch classes played that are not in the chord
    doubled: bool = False  # Strict only: a pitch class played more than once
    inversion: bool = False  # Strict only: another note in the bass than the shown inversion has


def pitch_classes(chord):
    return {pitch % 12 for pitch in piano_drawer.chord_pitches(chord)}


def bass_of(chord, inversion):
    """The pitch class of the lowest note in an inversion of a chord."""
    return piano_drawer.chord_pitches(chord, inversion)[0] % 12


def check(notes, chord, inversion=None, strict=False):
    """Compare played notes with a chord name such as "c#-".

    Lenient, any octave, inversion or doubling of the chord's notes counts. Strict,
    each note must be played once, and with an inversion given, its lowest note in
    the bass.
    """
    if not notes:
        return Match(SILENT)
    target = pitch_classes(chord)
    played = {note % 12 for note in notes}
    missing = tuple(sorted(target - played))
    extra = tuple(sorted(played - target))
    if extra:
        return Match(WRONG, missing, extra)
    if missing:
        return Match(INCOMPLETE, missing)
    if strict:
        doubled = len(notes) != len(played)
        wrong_bass = inversion is not None and min(notes) % 12 != bass_of(chord, inversion)
        if doubled or wrong_bass:
            return Match(WRONG, doubled=doubled, inversion=wrong_bass)
    return Match(CORRECT)


def judge(held, now, chord, inversion=None, strict=False):
    """check on what is held now, but not wrong while the notes are still changing."""
    match = check(held.notes(now), chord, inversion, strict)
    if match.status == WRONG and not held.settled(now):
        return Match(PENDING, match.missing, match.extra, match.doubled, match.inversion)
    return match


def name_chord(notes):
    """The chord the notes make, as (name, inversion), or None when they make none the app knows.

    The name is like the app's, such as "c#-". An augmented chord has the same notes
    from three roots, so the one with the lowest note as its root wins.
    """
    if not notes:
        return None
    played = {note % 12 for note in notes}
    bass = min(notes) % 12
    found = []
    for root in range(12):
        for quality, intervals in chart_common.QUALITIES.items():
            tones = [root] + [(root + semitones) % 12 for semitones in intervals]
            if set(tones) == played and len(tones) == len(played):
                found.append((root != bass, root, quality, tones.index(bass)))
    if not found:
        return None
    _, root, quality, inversion = min(found)
    return ROOTS[root] + quality, inversion


def note_name(note, chord=None):
    """The name of a note without its octave, spelled for the chord when it belongs to it."""
    if chord and note % 12 in chart_common.spell_chord(chord):
        return piano_drawer.key_label(chord, note)
    return SHARP_NAMES[note % 12]
