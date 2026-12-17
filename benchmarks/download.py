"""Download pinned model artifacts only. No model code runs during download."""
import argparse, concurrent.futures, json, urllib.request, shutil
from pathlib import Path

sources = {
    "julia": ("SupersonicLabs/Julia-1", "9c4e0c5870f7841fb74a23033eab723b3fea7bd7"),
    "laya": ("convaiinnovations/laya", "ed6524f5ce8961e6b8dbd25004fa9b8ac8e80ec5"),
    "decide": ("fastino/GLiNER2.5-Decide", "9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90"),
}

def fetch(item):
    url, dest = item
    if dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix('.partial')
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as response, tmp.open("wb") as out:
                shutil.copyfileobj(response, out, length=1024*1024)
                if response.length and response.length > 0:
                    raise ValueError("short read")
            tmp.replace(dest)
            print(dest, dest.stat().st_size, flush=True)
            return
        except Exception as exc:
            if attempt == 2:
                raise

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", nargs="?", choices=sources)
    requested = parser.parse_args().model
    items = []
    for tag, (repo, rev) in sources.items():
        if requested and requested != tag:
            continue
        with urllib.request.urlopen(f'https://huggingface.co/api/models/{repo}/revision/{rev}') as r:
            for entry in json.load(r)["siblings"]:
                name = entry["rfilename"]
                if name.startswith(("multilingual/", "typed-decisions/", "julia/router/", "tests/", "metrics/")):
                    continue
                if name.endswith((".json", ".safetensors", ".py", ".toml", "README.md")) and ".." not in name and not Path(name).anchor:
                    items.append((f"https://huggingface.co/{repo}/resolve/{rev}/{name}", Path(".bench/models")/tag/name))
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, sorted(items, key=lambda item: item[0].endswith("safetensors"))))
