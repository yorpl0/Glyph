"""Private, on-demand llama.cpp process. No cloud connection or action dispatch."""
from pathlib import Path
import json
import queue
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from contextlib import suppress

ROOT = Path(__file__).resolve().parents[1] / ".bench"
MODES = ("Balanced", "Gaming", "Performance", "Lightweight")


class OfflineError(RuntimeError):
    pass


class Qwen:
    def __init__(self, mode="Balanced"):
        self.mode = mode
        self.game_active = False
        self.lock = threading.RLock()
        self.proc = self.timer = None

    def close(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.proc:
                proc, self.proc = self.proc, None
                with suppress(OSError, subprocess.TimeoutExpired):
                    proc.terminate()
                    proc.wait(timeout=2)

    def preload(self):
        """Start llama.cpp in Performance mode only. Its own warmup runs asynchronously."""
        with self.lock:
            if self.mode == "Performance" and (not self.proc or self.proc.poll() is not None):
                try:
                    self._start()
                except (OSError, OfflineError):
                    pass  # Direct commands remain available. Retry on demand.

    def _idle(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self.close()

    def _start(self):
        server, weights = ROOT/"llama/llama-server.exe", ROOT/"qwen4.gguf"
        if not server.is_file() or not weights.is_file():
            raise OfflineError("Local Qwen files missing. See README or use a direct command.")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        self.key = secrets.token_hex(24)
        self.proc = subprocess.Popen(
            [server, "-m", weights, "--host", "127.0.0.1", "--port", self.url.split(":")[-1],
             "--api-key", self.key, "--no-ui", "-ngl", "0" if self.mode == "Gaming" or self.game_active else "99",
             "-t", "4", "-c", "2048", "-np", "1", "--reasoning", "off"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW)

    @staticmethod
    def _request(url, key, body, finished):
        http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def call(path, data=None):
            req = urllib.request.Request(url + path, data, headers={
                "Authorization": "Bearer " + key, "Content-Type": "application/json"})
            with http.open(req, timeout=.35 if data is None else 35) as r:
                return json.load(r)
        while not finished.is_set():
            try:
                if call("/health").get("status") == "ok":
                    break
            except OSError:
                pass
            finished.wait(.08)
        if not finished.is_set():
            result = call("/v1/chat/completions", json.dumps(body).encode())
            return json.loads(result["choices"][0]["message"]["content"])

    def predict(self, text, names, stop):
        if self.mode == "Lightweight" or stop.is_set():
            return {}
        schema = {"type":"object","properties":{
                  "action":{"enum":["open_app","focus","minimize","maximize","music","youtube","clarify"]},
                  "target":{"type":"string","maxLength":120}},
                  "required":["action","target"],"additionalProperties":False}
        prompt = ('Classify ONE command as JSON with action and target. '
                  'Actions: open_app, focus, minimize, maximize, music, youtube, clarify. '
                  'Copy target words from the request. Questions or uncertain requests use clarify. '
                  'Examples: I feel like listening to Adele -> {"action":"music","target":"Adele"}. '
                  'Find cats on YouTube -> {"action":"youtube","target":"cats"}. '
                  'Hide Paint -> {"action":"minimize","target":"Paint"}. '
                  'App candidates: ' + json.dumps(names))
        return self._complete(prompt, text, schema, stop)

    def propose(self, text, candidates, stop):
        """Only propose reversible window operations for named candidates."""
        if self.mode == "Lightweight" or stop.is_set():
            return {}
        item = {"type":"object", "properties":{
            "action":{"enum":["open_app","focus","minimize","maximize"]},
            "target":{"enum":list(candidates)}},
            "required":["action","target"], "additionalProperties":False}
        schema = {"type":"object", "properties":{"steps":{
            "type":"array", "items":item, "maxItems":4}},
            "required":["steps"], "additionalProperties":False}
        prompt = ("Plan the user's Windows request. Return JSON with steps, in execution order. "
                  "Give each named app one action. open_app launches or brings forward, focus "
                  "switches to a running window, minimize hides, maximize enlarges. "
                  "Background means minimize. Foreground means focus. Put the requested foreground app last. If unclear or unsupported return empty steps. "
                  "Example: Keep X in the background with Y in the foreground -> "
                  '{"steps":[{"action":"minimize","target":"X"},{"action":"focus","target":"Y"}]}. '
                  "Allowed target names and current state: " + json.dumps(candidates))
        return self._complete(prompt, text, schema, stop)

    def _complete(self, prompt, text, schema, stop):
        body = {"messages":[{"role":"system","content":prompt},{"role":"user","content":text}],
                "temperature":0,"max_tokens":220,"response_format":{"type":"json_object","schema":schema}}
        with self.lock:
            if self.timer:
                self.timer.cancel()
            if not self.proc or self.proc.poll() is not None:
                self._start()
            done, out = threading.Event(), queue.Queue()
            url, key = self.url, self.key
            def work():
                try:
                    out.put(self._request(url, key, body, done))
                except Exception as exc:
                    out.put(exc)
            threading.Thread(target=work, daemon=True).start()
            deadline = time.monotonic() + 55
            try:
                while not stop.is_set():
                    if self.proc.poll() is not None or time.monotonic() > deadline:
                        break
                    try:
                        answer = out.get(timeout=.1)
                    except queue.Empty:
                        continue
                    if isinstance(answer, Exception):
                        break
                    if self.mode != "Performance":
                        self.timer = threading.Timer(300, self._idle)
                        self.timer.daemon = True
                        self.timer.start()
                    return answer
                self.close()
                if stop.is_set():
                    return {}
                raise OfflineError("Qwen unavailable. Try a direct command or Gaming mode.")
            finally:
                done.set()
