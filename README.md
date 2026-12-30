<img src="src/assets/logo.png" alt="" width="96" align="right">

# Chord Switcher

A desktop app for practising chords. Pick an instrument and the kinds of chord you want to work on, and it shows a random chord every few seconds, with every way to play it drawn on the instrument.

![Python 3.14](https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white)
![Flet 1.0](https://img.shields.io/badge/Flet-1.0-0175C2?logo=flutter&logoColor=white)
![Windows | macOS | Linux](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
[![Tests](https://github.com/j-vb/chord_switcher/actions/workflows/tests.yml/badge.svg)](https://github.com/j-vb/chord_switcher/actions/workflows/tests.yml)
[![Build on Windows](https://github.com/j-vb/chord_switcher/actions/workflows/build-windows.yml/badge.svg)](https://github.com/j-vb/chord_switcher/actions/workflows/build-windows.yml)
[![Build on macOS](https://github.com/j-vb/chord_switcher/actions/workflows/build-macos.yml/badge.svg)](https://github.com/j-vb/chord_switcher/actions/workflows/build-macos.yml)
[![Build on Linux](https://github.com/j-vb/chord_switcher/actions/workflows/build-ubuntu.yml/badge.svg)](https://github.com/j-vb/chord_switcher/actions/workflows/build-ubuntu.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

| Banjo, open G | Guitar, dark mode |
|---|---|
| ![Banjo chart for F with the F-, D- and A-shapes in colour](docs/screenshots/practice-banjo.png) | ![Guitar chart for Am with the five CAGED shapes in colour](docs/screenshots/practice-guitar-dark.png) |
| **Ukulele** | **Menu** |
| ![Ukulele chart for A sharp with its movable shapes](docs/screenshots/practice-ukulele.png) | ![The menu with instrument, tuning, depth, interval and chord kinds](docs/screenshots/menu.png) |

## Download

Get the app for your system from the [latest release](https://github.com/j-vb/chord_switcher/releases/latest). It needs no Python or other installs.

| System | File |
|---|---|
| Windows | `chord_switcher-windows.zip` |
| macOS, Apple Silicon (M1 and later) | `chord_switcher-macos-apple-silicon.zip` |
| macOS, Intel | `chord_switcher-macos-intel.zip` |
| Linux | `chord_switcher-linux.tar.gz` |

Unzip it and start `ChordSwitcher`. The app isn't signed, so your system warns you the first time you open it:

- **Windows**: SmartScreen says "Windows protected your PC". Click **More info**, then **Run anyway**.
- **macOS**: the Mac says it can't check the app for malicious software. Close the message, go to **System Settings → Privacy & Security**, and click **Open Anyway** next to ChordSwitcher.
- **Linux**: if it doesn't start, make it executable first with `chmod +x ChordSwitcher`. The app needs GTK 3, EGL and libsecret, which desktops such as Ubuntu, Fedora and Mint already have. On a minimal system, an error like `libgtk-3.so.0: cannot open shared object file` means they're missing: install `libgtk-3-0`, `libegl1` and `libsecret-1-0` (Debian and Ubuntu names).

## Features

- **Six instruments**: piano, guitar, 5-string banjo, tenor banjo, ukulele and baritone ukulele.
- **Tunings**: instruments with more than one common tuning get a tuning switch, such as open G or double C on the banjo.
- **Every way to play a chord**, from the nut up to the 19th fret, with fingers, a staff and tab on each card.
- **Chord figures first**: the shapes players slide along the neck, such as the banjo's F, A and D shapes or the guitar's CAGED shapes, come first, each in its own colour.
- **Depth on the neck**: practise low, middle or high on the fretboard, or any two of them together.
- **Piano inversions**: practise root position and any of the 1st, 2nd and 3rd inversions.
- **MIDI keyboard**: on the piano, plug in a keyboard and the app checks the chord you play, moves on once it's right, and times how fast you switch.
- **Chord kinds**: major, minor, augmented, diminished and five kinds of seventh (dominant, major, minor, half-diminished and diminished), in all twelve keys.
- **A clean, modern window** built with [Flet](https://flet.dev): light and dark mode, charts that rearrange to fit the window as you resize it, and keyboard shortcuts.

## Instruments

| Instrument | Tunings | Chord figures |
|---|---|---|
| Piano | | Inversions instead of figures |
| Guitar | Standard (EADGBE) | The five CAGED shapes |
| Banjo, 5-string | Open G (gDGBD), Double C (gCGCD) | Open G: F, A and D shapes. Double C: barre, triangle and F-shape |
| Tenor banjo | Standard (CGDA), Irish (GDAE) | Three movable shapes per kind of chord |
| Ukulele | Standard (gCEA), Low G (GCEA) | C, A, G, F and D shapes |
| Baritone ukulele | Standard (DGBE) | G, E, D, C and A shapes |

## Running from source

You need [Python](https://www.python.org/downloads/) 3.14.

```sh
git clone https://github.com/j-vb/chord_switcher.git
cd chord_switcher
python -m venv .venv
```

Activate the environment:

```sh
source .venv/Scripts/activate      # Windows, Git Bash
.venv\Scripts\Activate.ps1         # Windows, PowerShell
source .venv/bin/activate          # macOS and Linux
```

Then install and start the app:

```sh
pip install -r requirements.txt
python src/chord_loop.py
```

## Using the app

The menu has two cards. **Practice** sets up the session and **Chords** picks the kinds of chord.

| Setting | What it does |
|---|---|
| Instrument | The instrument to practise on |
| Tuning | Shown for instruments with more than one common tuning |
| How deep on the fretboard | All, or one or two of Low (frets 1–5), Mid (6–10) and High (11+). Picking all three switches back to All |
| Inversions | For the piano: any of root position and the 1st, 2nd and 3rd inversion, or All. Each chord gets a random one of them, and a triad shows a 3rd as its 2nd |
| Change chord every | 1 to 30 seconds |
| Show chart | Draws each chord on the instrument. Without it, only the chord name is shown, large |
| Chords | Major, minor, augmented, diminished and seventh. Pick at least one |
| Kinds of seventh | Shown under Seventh: dominant (C⁷), major (Cmaj⁷), minor (Cm⁷), half-diminished (Cø⁷) and diminished (C°⁷). Seventh on its own means dominant |

Press **Enter** to start and **Escape** to go back to the menu. The button at the top right of the menu switches between light and dark mode.

The app saves your settings as you change them and starts with them next time. They are in `%APPDATA%\ChordSwitcher\settings.json` on Windows, `~/Library/Application Support/ChordSwitcher/settings.json` on macOS and `~/.config/ChordSwitcher/settings.json` on Linux. Delete the file to go back to the defaults.

### Playing on a MIDI keyboard

With the piano picked, the menu has MIDI settings. Connect a keyboard over USB, or pair it over Bluetooth, and pick it under **MIDI keyboard**. The app remembers it, connects to it whenever it is plugged in, and keeps running when it is unplugged. The line under the menu says whether it's connected.

| Setting | What it does |
|---|---|
| MIDI keyboard | The input to listen to, or None. It lists the inputs there now, and the one you picked even while it's away |
| Next chord | **Played or timer**: the next chord comes once you play this one, or when the time is up. **When played**: it waits until you play the chord, without a timer. **Timer only**: it changes on the timer, and the app only checks what you play |
| Strict | Off, any octave, inversion and doubled notes count. On, each note must be played once, with the lowest note of the inversion shown in the bass |
| Sustain pedal counts | Off, only the keys you hold count. On, notes the sustain pedal holds count too, until you lift it |

While practising, the line under the chord shows the notes you play: a tick and the time it took when the chord is right, the notes still missing, or what's wrong, such as a note outside the chord or another chord altogether. A note only counts as wrong once your hands have settled, so a slightly rolled chord isn't marked wrong halfway. The top bar counts the chords you played and your average time from a chord appearing to playing it. A chord the timer moves past before you play it counts as missed.

The button with the line and dots at the top of the menu shows your progress over all sessions:

- how many chords you were asked for, how many you played right, and your average time
- both per day, for the last 14 days you practised
- the slowest chords, and the slowest changes from one chord to the next

Only chords asked for while a keyboard is connected count. The results are in `practice.jsonl`, next to the settings file, and stay on your computer. **Reset** deletes them, after asking.

Notes played within 80 milliseconds of each other count as one chord, even if you let go of the first ones early. To change that, set `roll_window` in the settings file, in milliseconds, up to 500.

On Windows, Bluetooth MIDI keyboards show up too, such as a Kawai ES120 paired in the Bluetooth settings. The usual MIDI library, rtmidi2, can't see them there, so the app also asks the newer Windows MIDI API through the `winrt` packages, which install only on Windows. A keyboard both can see is listed once. On macOS and Linux, a Bluetooth keyboard shows up when the system makes it a MIDI input. Without a keyboard, or on a system without MIDI, the app works as before.

### Reading a chart

Each card is one way to play the chord:

- **Fretboard**: the dots are fingers (1 is the index finger). A long dot is a barre: one finger across several strings. ○ is an open string and × a string you leave out. A number next to the board is the fret it starts at.
- **Figure**: the name at the top right, such as *F-shape*, and the colour of the dots show which chord figure the card is. A figure keeps its colour for its minor and seventh versions. Shapes that are not a figure are grey.
- **Staff and tab**: the notes the shape plays, and the frets as tablature with the highest string on top.
- **The banjo's 5th string** starts at the 5th fret, so it is drawn from a peg there. It is played open when its g belongs to the chord. Otherwise it is fretted up the neck when a finger is free, and marked × when it can't be played.

## Chord figures

Players learn a few chord figures per instrument and slide them up and down the neck. The app shows each figure at every fret where it makes the chord, before any other shape.

| Instrument | Major | Minor | Seventh |
|---|---|---|---|
| Banjo, open G | F, A and D shapes | Fm, Am and Dm shapes | F7, A7 and C7 shapes |
| Banjo, double C | Barre, triangle and F-shape | | |
| Guitar | C, A, G, E and D shapes (CAGED) | Cm, Am, Gm, Em and Dm shapes | C7, A7, G7, E7 and D7 shapes |
| Ukulele | C, A, G, F and D shapes | Cm, Am, Gm, Fm and Dm shapes | C7, A7, G7, F7 and D7 shapes |
| Baritone ukulele | G, E, D, C and A shapes | Gm, Em, Dm, Cm and Am shapes | G7, E7, D7, C7 and A7 shapes |
| Tenor banjo, standard | E♭, C and G shapes | Dm, Cm and Gm shapes | D7, C7 and G7 shapes |
| Tenor banjo, Irish | B♭, G and D shapes | Am, Gm and Dm shapes | A7, G7 and D7 shapes |

Most figures are named after the chord they make at the nut or low on the neck. The baritone ukulele shares the ukulele's shapes, and the Irish tenor banjo the standard one's, each a fifth apart, so the names shift accordingly. On the guitar, the C7-shape leaves out the high E string and the Gm-shape the two highest strings when moved up the neck, as chord guides teach them, since the full forms need five fingers.

Augmented chords have one figure on every instrument, the **Aug-shape**: the augmented chord at the nut. An augmented chord is symmetrical, so its shape makes the next augmented chord four frets higher and appears every four frets. Diminished chords, which the app plays as three-note triads, have no standard figures, and neither have minor and seventh chords on the double-C banjo, so their shapes are drawn in one colour.

The other sevenths have figures on the guitar only, from the E, A and D shapes: the major seventh as Emaj7, Amaj7 and Dmaj7 shapes and the minor seventh as Em7, Am7 and Dm7 shapes. The half-diminished and diminished sevenths get the same three movable shapes, which have no standard names, so they are grey. On the other instruments every seventh is worked out from its notes and drawn grey. A diminished seventh has the same notes from four roots, so on a MIDI keyboard it is named after its lowest note.

## Building a standalone app

`build.py` packs the app into one executable with `flet pack`, which uses PyInstaller:

```sh
pip install "flet[cli]" pyinstaller
python build.py
```

The app lands in `dist/`: `ChordSwitcher.exe` on Windows, `ChordSwitcher.app` on macOS and `ChordSwitcher` on Linux.

GitHub builds it too, with one workflow each for Windows, macOS (Apple Silicon and Intel) and Linux, for every pull request and push to `main` that changes the app. Pushing a tag such as `v1.0.0` attaches the four builds to a release:

```sh
git tag v1.0.0
git push origin v1.0.0
```

## How it works

```
build.py                Builds the executable
src/
  chord_loop.py         The app: menu, practice view and timer, built with Flet
  settings.py           The menu's settings, and the file that keeps them between runs
  stats.py              The results of practising on a MIDI keyboard, and the file that keeps them
  stats_view.py         The view that shows them
  chord_detect.py       Which chord the MIDI notes make, and whether it's the one asked for
  midi_input.py         The connection to a MIDI keyboard, with rtmidi2, and WinRT for Bluetooth on Windows
  piano_drawer.py       Piano charts: a three-octave keyboard with inversions
  guitar_drawer.py      Guitar charts: open chords and the CAGED shapes
  fretted_drawer.py     Banjo, tenor banjo and ukulele charts in any tuning, and the chord figures
  chart_common.py       What every chart shares: chord spelling, the card, the staff, fonts and colours
  banjo_voicings.py     Hand-picked voicings for the open-G banjo
  assets/logo.png       The logo, 32 by 32 pixels drawn 32 times as large, and logo.ico with it in the sizes Windows uses
  assets/fonts/         DejaVu Sans and DejaVu Sans Bold, for systems without the usual fonts and for the ♯, ♭ and other chord symbols
tests/                  Checks every chord shape on every instrument, the MIDI chord detection, practising without the picked keyboard, and the settings file
```

The charts are [Pillow](https://python-pillow.org/) images, drawn at four times their size and scaled down for smooth edges. The app draws the next chord in the background while the current one is showing, crops the chart to what is drawn, and picks the number of columns that makes the cards largest in the window.

`fretted_drawer.py` works out the voicings from the tuning itself. It tries every shape on the neck whose notes all belong to the chord and that holds the root and the third, and the seventh of a seventh chord. Four strings may drop the fifth of a seventh chord. Shapes must fit in a reach of three frets, or four on instruments tuned in fifths, like the tenor banjo. It then gives each shape fingers like a player would, with a barre where the notes at the lowest fret need one. Open strings only count near the nut: higher up, a shape with an open string is just a closed shape with one note swapped.

### Adding a tuning or an instrument

Tunings are listed in `INSTRUMENTS` in `fretted_drawer.py`, with the written pitch of each open string as a MIDI number, from the string on the left of the chart to the one on the right:

```python
"Mandolin": (
    Tuning("Standard", (55, 62, 69, 76)),  # G D A E, written at pitch
),
```

The voicings, fingers, staff and tab follow from that. To show chord figures for it, add a `figures` table like `UKULELE_FIGURES`, with the frets each figure has at the nut.

## Tests

The tests check every chord in every tuning: that each shape plays only notes of its chord and holds the root and third, that its fingers can be held, that each chord figure appears wherever it makes the chord, that standard open chords from chord charts are there, and that related tunings give the same shapes. They also check the MIDI chord detection (every chord in every inversion and octave, missing and extra notes, strict mode, rolled chords and the sustain pedal), connecting to a keyboard and plugging it in again, with a stand-in for the MIDI library, and saving and loading the settings and the practice results. They run on GitHub for every pull request and every push to `main`. They don't cover the app window or a real keyboard, and give the same results on every system, so they run on Linux only.

```sh
pip install -r requirements-dev.txt
pytest
```

## Roadmap

- Minor and seventh figures for the double-C banjo
- Figures for the major and minor seventh on the banjos and ukuleles, and the rarer sevenths: minor-major, augmented and augmented major
- More instruments, such as mandolin and bass, and more guitar tunings, such as drop D and DADGAD

## Sources and further reading

- Tenor banjo: the movable shapes and their fingers come from [banjochords.net](https://banjochords.net/chords/tenor/), and the Irish open chords were checked against [Tradtab](https://tradtab.com/tenor-banjo/chords/).
- Banjo, double C: the barre, triangle and F-shape are named in [Peghead Nation's clawhammer course](https://www.pegheadnation.com/string-school/courses/clawhammer-banjo/movable-chords-double-c-tuning/). The barre matches [this Banjo Hangout thread](https://www.banjohangout.org/archive/313626) and the triangle [Songtive's double-C chords](https://www.songtive.com/en/chords/five-string-banjo/double-c/C).
- Guitar: the CAGED system, explained in [D'Addario's guide](https://www.daddario.com/the-lesson-room/guitar/guitarists-guide-to-the-caged-system/). The partial C7 and Gm shapes are covered in [Online Guitar Books](https://onlineguitarbooks.com/?p=22021) and [MusicRadar](https://www.musicradar.com/how-to/play-guitar-chords-across-the-entire-fretboard-heres-how).
- Banjo, open G: [Deering's 5-string banjo guide for guitar players](https://www.deeringbanjos.com/pages/5-string-banjo-for-guitar-players).

## License

Chord Switcher is released under the [MIT license](LICENSE). The [DejaVu](https://dejavu-fonts.github.io/) fonts in `src/assets/fonts` come with their own license, next to them.
