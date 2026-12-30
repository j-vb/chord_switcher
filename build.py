"""Build the chord switcher executable with Flet and PyInstaller: python build.py"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = Path("src")
NAME = "ChordSwitcher"
# Bluetooth MIDI on Windows. midi_input imports these only when it runs, and they
# load each other the same way, so PyInstaller is told about them.
WINRT = ["winrt.runtime", "winrt.system", "winrt.windows.devices.enumeration", "winrt.windows.devices.midi",
         "winrt.windows.foundation", "winrt.windows.foundation.collections", "winrt.windows.storage.streams"]


def main():
    modules = ["flet_cli", "flet_desktop", "PyInstaller", "PIL", "rtmidi2"]
    if sys.platform == "win32":
        modules += WINRT
    for module in modules:
        if importlib.util.find_spec(module) is None:
            sys.exit(f"{module} is missing. Run: \"{sys.executable}\" -m pip install "
                     f"-r \"{ROOT / 'requirements.txt'}\" \"flet[cli]\" pyinstaller")

    hidden = ["--hidden-import", *WINRT] if sys.platform == "win32" else []
    # Windows wants an .ico. PyInstaller turns the .png into the kind that macOS wants
    icon = SRC / "assets" / ("logo.ico" if sys.platform == "win32" else "logo.png")
    result = subprocess.run(
        [sys.executable, "-m", "flet_cli.cli", "pack", str(SRC / "chord_loop.py"), "--name", NAME, "--yes",
         "--icon", str(icon),
         "--add-data", f"{SRC / 'assets'}{os.pathsep}assets", *hidden],
        cwd=ROOT,
    )
    if result.returncode != 0:
        sys.exit(result.returncode)

    name = f"{NAME}.exe" if sys.platform == "win32" else NAME
    print(f"Built {ROOT / 'dist' / name}")


if __name__ == "__main__":
    main()
