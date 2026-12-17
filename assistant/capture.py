"""Push-to-talk and independent stop shortcuts. No speech engine dependency."""
from array import array
from threading import Event, RLock, Thread
from time import monotonic


DEFAULT = "Windows default"
_preferred = {}  # In-memory only. Revalidate the device name on every recording.


def microphones():
    """Return names, never persist PortAudio's volatile device numbers."""
    import sounddevice
    hosts = sounddevice.query_hostapis()
    devices = {}
    for i, item in enumerate(sounddevice.query_devices()):
        if not item["max_input_channels"]:
            continue
        api = hosts[item["hostapi"]]["name"]
        if api not in ("Windows WASAPI", "Windows DirectSound"):
            continue
        devices.setdefault(item["name"], []).append((api != "Windows WASAPI", i))
    return {name: [i for _, i in sorted(indices)] for name, indices in devices.items()}


def _stream(callback, name=DEFAULT):
    import sounddevice
    from contextlib import contextmanager

    @contextmanager
    def opened():
        indices = [None] if name == DEFAULT else microphones().get(name, [])
        if name != DEFAULT and _preferred.get(name) in indices:
            indices.sort(key=lambda i: i != _preferred[name])
        error = "Reconnect the selected headset, then restart or select another input."
        for index in indices:
            try:
                options = {}
                if index is not None:
                    device = sounddevice.query_devices(index)
                    if device["name"] != name or not device["max_input_channels"]:
                        continue
                    api = sounddevice.query_hostapis(device["hostapi"])["name"]
                    if api == "Windows WASAPI" and device["default_samplerate"] != 16000:
                        options["extra_settings"] = sounddevice.WasapiSettings(auto_convert=True)
                stream = sounddevice.RawInputStream(device=index, samplerate=16000, latency=.03,
                                                     channels=1, dtype="int16", callback=callback, **options)
                try:
                    stream.start()
                except Exception:
                    stream.close()
                    raise
            except sounddevice.PortAudioError as exc:
                error = str(exc)
                continue
            if index is not None:
                _preferred[name] = index
            try:
                yield
            finally:
                stream.close()
            return
        raise OSError(f"{name}: {error}")
    return opened()


def _key(key):
    name = getattr(key, "name", None) or getattr(key, "char", None) or str(key)
    return name.casefold().removeprefix("key.").removesuffix("_l").removesuffix("_r")


class Capture:
    def __init__(self, on_audio, on_show, on_stop, on_listening, on_error=lambda message: None,
                 *, talk="f8", show="ctrl+space", stop="ctrl+alt+esc", limit=20,
                 stream=_stream, listener=None, on_level=lambda value: None):
        self.level = on_level
        self.chords = [frozenset(k.strip().lower() for k in s.split("+"))
                       for s in (talk, show, stop)]
        if any(not all(c) or any(c <= d for j, d in enumerate(self.chords) if i != j)
               for i, c in enumerate(self.chords)):
            raise ValueError("Choose distinct non-overlapping hotkeys")
        self.audio, self.show, self.stop = on_audio, on_show, on_stop
        self.listening, self.error = on_listening, on_error
        self.limit, self.stream, self.listener_factory = limit, stream, listener
        self.held = set()
        self.listener = self.worker = None
        self.lock = RLock()
        self.closed = False
        self.released, self.discard = Event(), Event()
        self.hotkey = None
        self.shutting_down = Event()
        self.native = False
        self.calibration = None
        self.timing = {}
        self.released_at = None

    def start(self):
        if self.listener:
            return
        if self.listener_factory is None:
            from pynput.keyboard import Listener
            self.listener_factory = Listener
        self.listener = self.listener_factory(on_press=self._press, on_release=self._release)
        self.listener.start()
        if self.chords[0] == {"f8"} and self.listener_factory.__module__.startswith("pynput"):
            self.hotkey = Thread(target=self._hotkey, name="voice-hotkey", daemon=True)
            self.hotkey.start()

    def _hotkey(self):
        """Receive F8 as an explicit Windows hotkey, not just a passive key observation."""
        import ctypes
        from ctypes import wintypes
        user = ctypes.windll.user32
        vk_f8, wm_hotkey = 0x77, 0x312
        if not user.RegisterHotKey(None, 1, 0x4000, vk_f8):  # MOD_NOREPEAT
            return  # Keep the listener fallback when another app owns F8.
        self.native = True
        msg = wintypes.MSG()
        try:
            while not self.shutting_down.wait(.008):
                if user.PeekMessageW(ctypes.byref(msg), None, wm_hotkey, wm_hotkey, 1):
                    self._begin()
                if self.worker and not self.released.is_set() and not user.GetAsyncKeyState(vk_f8) & 0x8000:
                    self._end()
        finally:
            user.UnregisterHotKey(None, 1)
            self.native = False

    def _press(self, key):
        name = _key(key)
        if self.closed or name in self.held:
            return
        self.held.add(name)
        talk, show, stop = self.chords
        if stop <= self.held:
            self.cancel()
            self.stop()
        elif self.held == show:
            self.show()
        elif self.held == talk and not self.native:
            self._begin()

    def _begin(self):
        with self.lock:
            if self.closed or self.worker and self.worker.is_alive():
                return
            self.released_at = None
            self.released.clear()
            self.discard.clear()
            # Pin the destination before starting the thread. A calibration clip
            # must never reach the command queue, even if its dialog closes.
            self.worker = Thread(target=self._record, args=(self.calibration, monotonic()),
                                 daemon=True, name="voice-capture")
            self.worker.start()

    def _release(self, key):
        name = _key(key)
        self.held.discard(name)
        if name in self.chords[0]:
            self._end()

    def _end(self):
        if not self.released.is_set():
            self.released_at = monotonic()
            self.released.set()

    def _record(self, calibration=None, pressed=None):
        listening, level, audio, error = self.listening, self.level, self.audio, self.error
        if calibration is not None:
            listening, level, audio, error = calibration
        pressed = pressed or monotonic()
        self.timing = {}
        data = bytearray()
        fault = Event()
        next_update = peak = 0

        def append(block, frames, time_info, status):
            nonlocal next_update, peak
            if self.released.is_set():
                return
            if status:
                fault.set()
                self.released.set()
            if not self.released.is_set():
                samples = bytes(block)
                data.extend(samples)
                peak = max(peak, max(map(abs, array("h", samples)), default=0))
                now = monotonic()
                if not next_update:
                    self.timing["Mic startup"] = round((now-pressed)*1000)
                if now >= next_update:
                    level(peak)
                    next_update, peak = now + .08, 0
                if len(data) >= self.limit * 32000:
                    fault.set()
                    self.released.set()

        listening(True)
        completed = False
        try:
            with self.stream(append):
                expired = not self.released.wait(timeout=self.limit)
                self.timing["released"] = self.released_at or monotonic()
                # Freeze the clip before PortAudio tears down the Bluetooth stream.
                self.released.set()
                listening(False)
                completed = True
                with self.lock:
                    if self.closed or self.discard.is_set():
                        return
                    if fault.is_set() or expired:
                        error("Recording interrupted or too long. Try a shorter command.")
                    elif data:
                        audio(bytes(data))
                    else:
                        error("No audio captured. Hold the key until speaking is finished.")
        except Exception as exc:
            if not completed:
                listening(False)
            if not completed and not self.discard.is_set():
                error(f"Microphone unavailable ({exc})")

    def cancel(self):
        with self.lock:
            self.discard.set()
            self.released.set()

    def close(self):
        self.closed = True
        self.shutting_down.set()
        if self.hotkey:
            self.hotkey.join(timeout=1)
        self.cancel()
        if self.listener:
            self.listener.stop()
        if self.worker:
            self.worker.join(timeout=1)
