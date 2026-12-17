"""Install only the ONNX weights and vocabulary for the two CPU recognizers."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request


def fetch(item):
    url, dest, spec = item
    for attempt in range(3):
        try:
            tmp = dest.with_suffix(".partial")
            with urllib.request.urlopen(url, timeout=90) as src, tmp.open("wb") as out:
                shutil.copyfileobj(src, out, 1024**2)
            if tmp.stat().st_size != spec["size"]:
                raise ValueError("incomplete download")
            if "lfs" in spec:
                with tmp.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != spec["lfs"]["sha256"]:
                        raise ValueError("checksum mismatch")
            tmp.replace(dest)
            print(dest, flush=True)
            return
        except Exception:
            if attempt == 2:
                raise


if __name__ == "__main__":
    jobs = []
    for name, model in [("parakeet", "nemo-parakeet-tdt-0.6b-v3"), ("moonshine", "moonshine-base-en")]:
        repo = f"csukuangfj/sherpa-onnx-{model}-int8"
        with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}?blobs=true") as src:
            meta = json.load(src)
        directory = Path(".bench") / name
        directory.mkdir(parents=True, exist_ok=True)
        for spec in meta["siblings"]:
            file = spec["rfilename"]
            if Path(file).name == file and (file.endswith(".onnx") or file == "tokens.txt"):
                jobs.append((f"https://huggingface.co/{repo}/resolve/{meta['sha']}/{file}", directory/file, spec))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, jobs))
