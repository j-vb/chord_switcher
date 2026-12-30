"""The results of practising on a MIDI keyboard, kept between runs, and what they add up to.

Every chord asked for is one line of JSON in a file next to the settings, added as soon as the
next chord comes, so closing the window halfway a session loses nothing. A line that can't be
read is skipped, so a damaged file never stops the app from starting.
"""
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from settings import CHORD_KINDS, ROOTS, SEVENTH_KINDS

FILE = "practice.jsonl"
KNOWN = {root + quality for root in ROOTS for quality in (*CHORD_KINDS.values(), *SEVENTH_KINDS.values())}
ENOUGH = 3  # Results a pair of chords needs before its average says something


@dataclass(frozen=True)
class Result:
    """One chord asked for."""
    time: datetime
    instrument: str
    chord: str
    previous: str | None  # The chord before it in the session, or None for the first
    seconds: float | None  # From showing it to playing it right, or None when it wasn't played

    def to_dict(self):
        return {"time": self.time.isoformat(timespec="seconds"), "instrument": self.instrument, "chord": self.chord,
                "previous": self.previous, "seconds": self.seconds}

    @classmethod
    def from_dict(cls, data):
        """Raises ValueError, TypeError or KeyError when it isn't a result."""
        seconds, previous = data["seconds"], data["previous"]
        if seconds is not None:
            seconds = float(seconds)
            if not (math.isfinite(seconds) and seconds >= 0):
                raise ValueError("seconds")
        if data["chord"] not in KNOWN or previous is not None and previous not in KNOWN:
            raise ValueError("chord")
        return cls(datetime.fromisoformat(data["time"]).replace(tzinfo=None), str(data["instrument"]), data["chord"], previous, seconds)


@dataclass(frozen=True)
class Summary:
    """What a group of results adds up to."""
    count: int
    played: int
    average: float | None  # Seconds, of those played

    @property
    def accuracy(self):
        return self.played / self.count if self.count else 0

    @classmethod
    def of(cls, results):
        times = [r.seconds for r in results if r.seconds is not None]
        return cls(len(results), len(times), sum(times) / len(times) if times else None)


class Stats:
    def __init__(self, path=None):
        self.path = path  # None keeps them in memory only
        self.results = []
        self.saved = True  # False when the last result couldn't be written
        if path is None:
            return
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        for line in lines:
            try:
                self.results.append(Result.from_dict(json.loads(line)))
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                continue

    def add(self, result):
        self.results.append(result)
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as file:
                file.write(json.dumps(result.to_dict(), ensure_ascii=False) + "\n")
            self.saved = True
        except OSError:  # No reason to stop practising
            self.saved = False

    def reset(self):
        """Delete all results. Raises OSError when the file can't be deleted, and then keeps them."""
        if self.path is not None:
            self.path.unlink(missing_ok=True)
        self.results = []

    def total(self):
        return Summary.of(self.results)

    def _by(self, key):
        groups = defaultdict(list)
        for result in self.results:
            groups[key(result)].append(result)
        return {name: Summary.of(results) for name, results in groups.items() if name is not None}

    def chords(self):
        """(chord, Summary) for each chord, the hardest first."""
        return sorted(self._by(lambda r: r.chord).items(), key=lambda item: _hardest(item[1]))

    def pairs(self):
        """((from, to), Summary) for each change of chord, the hardest first and those with few results last."""
        pairs = self._by(lambda r: (r.previous, r.chord) if r.previous else None)
        return sorted(pairs.items(), key=lambda item: (item[1].count < ENOUGH, *_hardest(item[1])))

    def days(self, most=14):
        """(date, Summary) for the last days with practice, the oldest first."""
        return sorted(self._by(lambda r: r.time.date()).items())[-most:]


def _hardest(summary):
    """Sorts the slowest first, and before those the ones never played."""
    return -(summary.average if summary.average is not None else math.inf), summary.accuracy
