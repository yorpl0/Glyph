# Local LLM trial · 14 December 2026

[Dry-run benchmark](local_llm.py) on Windows with CPU and Vulkan GPU backends. Qwen3 4B Q4_K_M with thinking off, 2048 context, temperature zero, JSON object generation, fixed example catalog. The 20 independent text requests share a cached system prompt. No audio or actions. The catalog includes Deadlock for testing and does not establish whether it is installed.

| Mode | Clear requests | Correct abstentions | Warm median / slowest | Sampled VRAM increase | Peak process working set |
|---|---:|---:|---:|---:|---:|
| Vulkan | 12/12 | 3/8 | 97 / 915 ms | 2764 MiB | 3114 MiB |
| CPU, four threads | 11/12 | 3/8 | 2311 / 4860 ms | 101 MiB | 2959 MiB |

The repeated GPU run took 4.49 s to start and 7.63 s to answer the first request. The first run had a slow health check and the same warm median. VRAM is a system-wide delta from three samples and can include unrelated activity. No gaming performance measurement. Both modes guessed at “Opens 45”, unresolved pronouns and alternatives, and failed to reject an unsupported chain. Keep deterministic checks and validate the complete plan before dispatch.

Use [llama.cpp b13265](https://github.com/ggml-org/llama.cpp/releases/tag/b13265) Windows x64 Vulkan in `.bench/llama` and [Qwen3-4B-Q4_K_M.gguf](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b) as `.bench/qwen4.gguf`. Run `.\.venv\Scripts\python.exe benchmarks/local_llm.py` or append `--cpu`. Per-command results are in `.bench/qwen-{gpu,cpu}-results.json`.

## Local decision model trial · 13 December 2026

**Result.** GLiNER2.5 Decide was the strongest candidate for a restricted fallback. The [main assistant](../README.md#configuration) has since moved to templates and Qwen. This standalone trial never executes actions.

Double-click **Try Local Model.cmd** in the project root. It loads GLiNER2.5 once and accepts typed transcripts until a blank line. The console shows the standalone guess and a restricted result. This is a five-action demo covering only Spotify, Notepad and Chrome. There is no microphone, network inference, command dispatch or paid API.

## Measurements

Windows · four Torch CPU threads · batch size one · isolated Python 3.12.4 · CPU-only PyTorch 2.10.0 · no GPU allocation. Each model ran in a fresh process. Loading includes imports and a first inference. Cold times can vary significantly with the OS file cache. RAM is peak process working set in decimal MB. Latency measures the warm standalone classifier on 65 text inputs. It excludes Whisper, opening apps and Windows focus time.

| Model | Standalone correct / 65 | Wrong choices | Median / p95 ms | First use s | Peak MB |
|---|---:|---:|---:|---:|---:|
| [Julia-1](https://huggingface.co/SupersonicLabs/Julia-1) | 36 | 24 | 51 / 58 | 44.69 | 901 |
| [Laya classic](https://huggingface.co/convaiinnovations/laya) | 43 | 20 | 405 / 430 | 12.79 | 2934 |
| [GLiNER2.5 Decide](https://huggingface.co/fastino/GLiNER2.5-Decide) | 46 | 19 | 462 / 500 | 15.33 | 4349 |

The standalone task uses five possible actions plus a catch-all label. Julia and Laya use typed choice questions. GLiNER uses its classification API. These are top choices without model-specific confidence calibration. All three chose an action on 18 of 20 out-of-scope or ambiguous cases. For example, “Do not launch Notepad” produced an incorrect launch prediction from GLiNER. No action was executed.

## Replay using the assistant's parser

| Decision fallback | Direct / 13 | Flexible / 20 | Misheard / 12 | Correctly outside scope / 20 | Wrong choices | Missed requests |
|---|---:|---:|---:|---:|---:|---:|
| No model | 13 | 0 | 0 | 20 | 0 | 32 |
| Julia | 13 | 10 | 0 | 20 | 4 | 18 |
| Laya | 13 | 13 | 0 | 20 | 2 | 17 |
| GLiNER | 13 | 15 | 0 | 20 | 0 | 17 |

The replay passes the same inputs through assistant.commands.route, substituting a model for the JEV decision callback. Only recognizable app names and allowed phrasing reach that callback. Open and focus count as equivalent for a running app. “None” means no mapped single action among the five being tested. The full assistant supports other commands such as search, close and dictation. This test does not certify their safety.

GLiNER recovered all 12 constructed app-name errors in the standalone task with only three apps to choose from. The existing name check blocked all 12 from automatic dispatch. Optional voice suggestions are listed separately in the JSON and never counted as automatic successes. “Opens 45” was intentionally scored as ambiguous. Standalone GLiNER chose Spotify, Laya abstained and Julia chose Notepad. For “Open 45” GLiNER switched to Notepad. Keep the confirmation.

These are manually chosen challenge cases, not estimates of normal accuracy. The same test set was used to compare candidates. There were no user recordings, model training, GPU tests or live JEV calls. GLiNER emitted configuration type warnings on loading. It completed every inference. An independent test with real transcripts should precede automatic routing.

## Reproduction

The ignored .bench directory contains pinned snapshots and the separate test runtime. Run from the project root. Review downloaded model source before running it on a fresh machine.

```powershell
python -m venv .bench/eval
.\.bench\eval\Scripts\python.exe -m pip install -r benchmarks/requirements-cpu.txt
.\.bench\eval\Scripts\python.exe benchmarks/download.py
foreach ($model in 'rules','julia','laya','decide') {
    .\.bench\eval\Scripts\python.exe benchmarks/trial.py $model
}
```

[Rules output](rules-cpu.json) · [Julia output](julia-cpu.json) · [Laya output](laya-cpu.json) · [GLiNER output](decide-cpu.json). Each file includes exact phrases, expected labels, predictions, suggested corrections and per-case timings. The benchmark uses only local checkpoints and sets Hugging Face offline mode during inference.
