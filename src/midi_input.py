"""Listens to a MIDI keyboard, and keeps listening when it is unplugged and plugged in again.

A background thread looks at the MIDI inputs every second. It opens the picked
one when it appears and closes it when it goes, so a keyboard can come and go
while the app runs. The messages go to a chord_detect.HeldNotes. Without a MIDI
library or a MIDI system, as on a Linux box without sound, the app works as
before and the menu says why MIDI is off.

On Windows, rtmidi2 uses the old MIDI API, which can't see Bluetooth MIDI. The
inputs only the newer Windows API (WinRT) sees, such as a piano paired over
Bluetooth, are added to the list through the winrt packages.
"""
import asyncio
import re
import sys
import threading
import time

import chord_detect

POLL = 1.0  # Seconds between looks at the MIDI inputs

# What status returns
UNAVAILABLE = "unavailable"  # No MIDI library or system
OFF = "off"  # No input picked
WAITING = "waiting"  # The picked input isn't there
CONNECTED = "connected"


def default_input():
    """The MIDI input for this system, which raises when it has no MIDI.

    rtmidi2 everywhere, and on Windows also WinRT for Bluetooth MIDI. When only one of
    them works, that one is used on its own.
    """
    inputs, errors = [], []
    makers = [rtmidi_input] + ([WinRTInput] if sys.platform == "win32" else [])
    for make in makers:
        try:
            inputs.append(make())
        except Exception as error:
            errors.append(error)
    if not inputs:
        raise errors[0]
    return inputs[0] if len(inputs) == 1 else CombinedInput(inputs)


def rtmidi_input():
    """A MIDI input from rtmidi2, which raises when the system has no MIDI."""
    import rtmidi2
    midi_in = rtmidi2.MidiIn("Chord Switcher")
    midi_in.ignore_types(midi_sysex=True, midi_time=True, midi_sense=True)
    return midi_in


def _wait(operation):
    """The result of a WinRT async operation, waited for on a thread of its own.

    The thread has its own event loop, so this works from Flet's event loop too.
    """
    result = {}

    def run():
        async def get():
            return await operation
        try:
            result["value"] = asyncio.run(get())
        except BaseException as error:
            result["error"] = error

    thread = threading.Thread(target=run, name="winrt-midi", daemon=True)
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result["value"]


class WinRTInput:
    """A MIDI input through the Windows Runtime MIDI API, with the same interface as rtmidi2's MidiIn.

    This API also sees Bluetooth MIDI devices, which rtmidi2 can't on Windows.
    """

    def __init__(self):
        from winrt.windows.devices.enumeration import DeviceInformation
        from winrt.windows.devices.midi import MidiInPort
        self._find = DeviceInformation.find_all_async_aqs_filter
        self._from_id = MidiInPort.from_id_async
        self._selector = MidiInPort.get_device_selector()
        self._ids = []  # The device ids of the ports, in the same order
        self._port = None
        self._token = None
        self.callback = None

    @property
    def ports(self):
        devices = [(device.name, device.id) for device in _wait(self._find(self._selector))]
        self._ids = [device_id for _, device_id in devices]
        return [name for name, _ in devices]

    def open_port(self, index):
        self.close_port()
        port = _wait(self._from_id(self._ids[index]))
        if port is None:  # WinRT gives None when the device can't be opened
            raise OSError("Could not open the MIDI input")
        self._token = port.add_message_received(self._on_message)
        self._port = port

    def close_port(self):
        port, self._port = self._port, None
        if port is not None:
            try:
                port.remove_message_received(self._token)
            finally:
                port.close()

    def _on_message(self, _sender, args):
        callback = self.callback
        if callback is not None:
            callback(list(bytes(args.message.raw_data)), 0.0)


class CombinedInput:
    """Several MIDI inputs shown as one list, with the same interface as rtmidi2's MidiIn.

    A port of a later input is left out when an earlier one already has a port with
    the same base name, so a device both APIs see is listed once.
    """

    def __init__(self, inputs):
        self.inputs = inputs
        self._sources = []  # (input, index in that input) for each port
        self._open = None

    @property
    def ports(self):
        names, sources, earlier = [], [], set()
        for source in self.inputs:
            try:
                ports = list(source.ports)
            except Exception:
                ports = []
            for index, name in enumerate(ports):
                if base_name(name) not in earlier:
                    names.append(name)
                    sources.append((source, index))
            earlier.update(base_name(name) for name in ports)
        self._sources = sources
        return names

    def open_port(self, index):
        self.close_port()
        source, source_index = self._sources[index]
        source.open_port(source_index)
        self._open = source

    def close_port(self):
        source, self._open = self._open, None
        if source is not None:
            source.close_port()

    @property
    def callback(self):
        return self._open.callback if self._open is not None else None

    @callback.setter
    def callback(self, function):
        if self._open is not None:
            self._open.callback = function


def base_name(name):
    """A port's name without the numbers some systems add, which change when it is plugged in again.

    Windows adds an index, as in "Kawai ES120 1", and Linux a client and port, as in
    "Kawai ES120:Kawai ES120 MIDI 1 24:0".
    """
    return re.sub(r"(\s+[\d:]+)+$", "", name).strip()


def find_port(wanted, ports):
    """The index of the port with the wanted name, or of the first with the same base name."""
    if wanted in ports:
        return ports.index(wanted)
    for index, port in enumerate(ports):
        if base_name(port) == base_name(wanted):
            return index
    return None


class MidiInput:
    """The connection to one MIDI input, picked by name.

    make_input makes the MIDI library's input object, which has ports, open_port,
    close_port and callback like rtmidi2's MidiIn: default_input unless the tests
    pass a fake one.
    """

    def __init__(self, held, make_input=None, clock=time.monotonic):
        self.held = held
        self.clock = clock
        self.lock = threading.Lock()  # Guards held, which the MIDI thread changes
        self._refreshing = threading.Lock()  # The menu refreshes too when an input is picked
        self.wanted = None
        self.connected = None  # The name of the open port
        self.ports = []
        self.error = None
        self.input = None
        self._wake = threading.Event()
        self._stopped = False
        self._thread = None
        try:
            self.input = (make_input or default_input)()
        except Exception as error:  # The library raises plain errors when the system has no MIDI
            self.error = str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__

    @property
    def available(self):
        return self.input is not None

    def start(self):
        """Start looking at the inputs in the background."""
        if self.available and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="midi", daemon=True)
            self._thread.start()

    def stop(self):
        self._stopped = True
        self._wake.set()

    def _run(self):
        while not self._stopped:
            self.refresh()
            self._wake.wait(POLL)
            self._wake.clear()

    def want(self, name):
        """Pick the input to listen to by name, or None for none."""
        self.wanted = name
        self._wake.set()

    def configure(self, window, sustain):
        """Set the roll window in seconds and whether the sustain pedal holds notes."""
        with self.lock:
            self.held.window = window
            self.held.sustain = sustain

    def refresh(self):
        """Look at the inputs once: open the wanted one when it is there, close it when it's gone."""
        if not self.available:
            return
        with self._refreshing:
            self._refresh()

    def _refresh(self):
        try:
            ports = list(self.input.ports)
        except Exception:
            ports = []
        self.ports = ports
        wanted = self.wanted
        if self.connected is not None and (self.connected not in ports or wanted is None
                                           or find_port(wanted, [self.connected]) is None):
            self._close()
        if self.connected is None and wanted is not None:
            index = find_port(wanted, ports)
            if index is not None:
                self._open(index, ports[index])

    def _open(self, index, name):
        try:
            self.input.open_port(index)
            self.input.callback = self._on_message
        except Exception:
            return
        self.connected = name

    def _close(self):
        try:
            self.input.callback = None
            self.input.close_port()
        except Exception:
            pass
        self.connected = None
        with self.lock:
            self.held.clear()  # Keys held when it went would otherwise stay down

    def _on_message(self, message, _timestamp):
        with self.lock:
            self.held.handle(message, self.clock())

    def status(self):
        if not self.available:
            return UNAVAILABLE
        if self.wanted is None:
            return OFF
        return CONNECTED if self.connected is not None else WAITING

    def judge(self, chord, inversion=None, strict=False):
        """The notes held now and how they compare with the chord, as (notes, chord_detect.Match)."""
        with self.lock:
            now = self.clock()
            return self.held.notes(now), chord_detect.judge(self.held, now, chord, inversion, strict)

    def notes(self):
        with self.lock:
            return self.held.notes(self.clock())
