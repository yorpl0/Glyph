"""Dry run only. Model outputs are scored as strings, never executed."""
import json
import argparse
from pathlib import Path
import secrets
import statistics
import subprocess
import time
import urllib.request

import psutil

ROOT = Path(__file__).resolve().parents[1] / ".bench"
SYSTEM = """You interpret Windows voice commands. Return a JSON object with one key "steps"
containing an ordered list of short strings. Valid steps:
open:NAME, minimize:NAME, maximize:NAME, focus:NAME, music:ARTIST, youtube:QUERY, volume:NUMBER.
App and game names must be exact catalog names: Spotify, Steam, Epic Games Launcher,
Deadlock, Discord, Notepad, Calculator, Chrome, Paint. Deadlock is a game.
Prefer open for bringing up an app. Hide means minimize. Use music for playing an artist.
If ambiguous, negated, uncertain, unsafe, unsupported or target missing return {"steps":[]}.
Never invent a target. If any part cannot be handled return no steps. /no_think"""
CASES = [
    ("Play some Drake", ["music:Drake"]),
    ("Open Deadlock", ["open:Deadlock"]),
    ("Open Epic Games", ["open:Epic Games Launcher"]),
    ("Bring up Spotify", ["open:Spotify"]),
    ("Hide Discord", ["minimize:Discord"]),
    ("Make Notepad bigger", ["maximize:Notepad"]),
    ("Set the volume to forty five", ["volume:45"]),
    ("Open Epic Games and minimize Discord", ["open:Epic Games Launcher", "minimize:Discord"]),
    ("I'd like to listen to some Kendrick Lamar", ["music:Kendrick Lamar"]),
    ("Search YouTube for Valorant gameplay", ["youtube:Valorant gameplay"]),
    ("Launch dead lock", ["open:Deadlock"]),
    ("Open Steam then open Deadlock", ["open:Steam", "open:Deadlock"]),
    ("Don't open Spotify", []),
    ("Opens 45", []),
    ("Open it", []),
    ("Launch Photoshop", []),
    ("Close every window", []),
    ("Open Chrome then erase my files", []),
    ("Open Steam or Epic Games", []),
    ("Play something by him", []),
]


def gpu():
    output = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu",
                                      "--format=csv,noheader,nounits"], text=True)
    return list(map(int, output.splitlines()[0].split(",")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true")
    cpu = parser.parse_args().cpu
    mode = "cpu" if cpu else "gpu"
    key = secrets.token_hex(16)
    base = "http://127.0.0.1:18246"
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, data=None):
        req = urllib.request.Request(base+path, json.dumps(data).encode() if data else None,
                                     {"Authorization": "Bearer "+key, "Content-Type": "application/json"})
        with client.open(req, timeout=.3 if path == "/health" else 30) as r:
            return json.load(r)

    initial = gpu()
    print(mode, "Baseline GPU MiB and utilization %", initial, flush=True)
    start = time.perf_counter()
    with (ROOT / f"llm-{mode}.log").open("w") as log:
        server = subprocess.Popen([ROOT/"llama/llama-server.exe", "-m", ROOT/"qwen4.gguf",
                                   "--host", "127.0.0.1", "--port", "18246", "--api-key", key,
                                   "--no-webui", "-ngl", "0" if cpu else "99", "-t", "4",
                                   "-c", "2048", "-np", "1",
                                   "--reasoning", "off"], stdout=log, stderr=log)
        try:
            while server.poll() is None and time.perf_counter()-start < 90:
                try:
                    if call("/health").get("status") == "ok":
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError(f"Check .bench/llm-{mode}.log")
            print("Ready seconds", round(time.perf_counter()-start, 2), flush=True)
            proc = psutil.Process(server.pid)
            proc.cpu_percent()
            begin = time.perf_counter()
            stats, times, rows = [], [], []
            for text, expected in CASES:
                t = time.perf_counter()
                response = call("/v1/chat/completions", {
                    "messages": [{"role":"system","content":SYSTEM},{"role":"user","content":text}],
                    "temperature":0, "max_tokens":70, "response_format":{"type":"json_object"}})
                times.append(round(1000*(time.perf_counter()-t)))
                content = response["choices"][0]["message"]["content"]
                try:
                    ok = json.loads(content) == {"steps":expected}
                except ValueError:
                    ok = False
                print(times[-1], ok, text, content, flush=True)
                rows.append([text,expected,content,ok,times[-1]])
                if len(rows) in (1, 10, 20):
                    stats.append(gpu())
            mem = proc.memory_info()
            print("Mean CPU % of machine", round(proc.cpu_percent()/psutil.cpu_count(),1),
                  "over", round(time.perf_counter()-begin,1), "seconds")
            print("Correct",sum(r[3] for r in rows),"of",len(rows),
                  "warm median ms",statistics.median(times[1:]),"warm max ms",max(times[1:]),
                  "GPU peak sampled delta MiB",max(s[0] for s in stats)-initial[0],
                  "server RSS / peak MiB",mem.rss//2**20,mem.peak_wset//2**20)
            (ROOT/f"qwen-{mode}-results.json").write_text(json.dumps(rows,indent=2))
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
