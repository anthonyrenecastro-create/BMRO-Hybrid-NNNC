# BRMO Apex90 Hybrid — development starter v0.1
Axiom Zeta Innovations | Private R&D | December 2026

Independent neural-statistical lossless compression branch. No EVIE runtime, no GPU inference, no commercial Nexus dependency. This is an executable development baseline, not a prize-ready submission.

## What is included
- `native/`: C++17 range coder, statistical contexts, long-range match coding, stored fallback, SHA-256, new `hybrid` model and deterministic INT8 causal-attention inference. The neural predictor is a deliberately tiny 17,200-parameter attention/FFN architecture (not a full multi-layer transformer). It operates on eight preceding bytes, with learned Q/K/V lookup tables, residual connections, and a two-layer FFN. Its stride and confidence threshold select when neural inference is attempted; skipped positions need no hidden-state updates. Statistical and neural frequencies are mixed before coding the original byte. The mixer resets at block boundaries so stored-block fallback remains synchronized. The model blob and its SHA-256 are embedded in hybrid archives; no external model is needed to decode.
- `hybrid/train.py`: offline training/export using PyTorch, approximate quantization-aware forward pass, provenance manifest. No pretrained production model is supplied. Native inference is integer-only; training softmax and rounding are approximations, so measure actual coding results.
- `hybrid/benchmark.py`: exact-hash-checked sequential comparisons against order3, mixed3+match, hybrid+match and optional XZ. Includes both model copies in a conservative native package-size estimate; not an official contest score.
- `structural/`: original reversible eight-stream XML transform extracted from supplied PowerShell; `hybrid_archive.py` sends the body stream to native hybrid and other streams to XZ. This experimental wrapper requires Python and is for trusted local archives only. Compare separately against raw native compression; it is not a submission-ready self-extracting codec.
- `references/`: unmodified supplied native C++ baseline, original structural PowerShell, and original BRMO Extreme package. Old documentation and evidence are historical, not new test results. PAQ8PX is not included; the reference script requires your own preserved executable.

## Windows quick start
Extract the ZIP and open **Developer PowerShell for VS 2022 (x64)**. MSVC, clang++ or g++ and Python 3.11+ are required. From the repository root:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\native\build.ps1
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
py -3 -m unittest discover -s native/tests -v
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
py -3 -m pip install -r requirements-training.txt
```

Train on a separate documented text corpus (use enwik8 for development if desired, but do not treat overlapping enwik9 evaluation as held out; enwik8 is a prefix of enwik9):

```powershell
$Train = 'C:\Datasets\training-text.bin'
$Corpus = 'C:\Datasets\enwik9'
py -3 hybrid/train.py $Train model.bht --steps 2000 --stride 4 --gate 85
py -3 hybrid/benchmark.py $Corpus run-1m --weights model.bht --bytes 1048576 --offset 500000000 --xz
```

Use fresh output paths. Repeat at multiple offsets and then 10 MiB, full enwik8, and only then full enwik9. Keep model provenance and SHA-256 logs. The benchmark copies the selected window and deletes only its own verified disposable restoration files. It retains all archives and CSV evidence.

For the structural experiment:

```powershell
py -3 structural/hybrid_archive.py pack run-1m/sample.bin sample.bhs --weights model.bht
py -3 structural/hybrid_archive.py unpack sample.bhs restored.bin
(Get-FileHash run-1m/sample.bin).Hash -eq (Get-FileHash restored.bin).Hash
```

## Linux
`bash native/build.sh`, `python3 -m unittest discover -s native/tests -v`, then use the same Python commands. Native runtime has no PyTorch dependency.

## Resource design
Native process pins itself to one allowed logical CPU and imposes a 9,000,000,000-byte virtual-address-space cap on Linux or per-process committed-memory Job Object cap on Windows. It fails closed if enforcement is unavailable. Windows enforcement is implemented but not executed here; an existing incompatible job may block launch. Hybrid order-3 contexts capped at 262,144 entries; hybrid uses mixed3 (no word map). Match chain is a bounded 1 MiB ring instead of an input-length array. Native reads entire input/output into memory; the input file cap is 1.1 GB and default decode cap is 1 GiB. Limits are not a measured peak-RAM or throughput result. Python structural wrapper/training are outside native process guard and not contest-ready. No parallel native threads or GPU calls. Target runtime <12 hours per operation, unverified.

## Validation and next milestones
See `VALIDATION.md` for actual local results. Preserve reported c8dc750 separately: its updated ZIP was not available here, so the source is based on the earlier uploaded December 12 development archive. Do not claim parity with that commit. Establish identical-corpus baselines, compare model with gate=0 (neural disabled but same hybrid context cap/format), gate=85, stride=1/4/8, and account for model bytes on both sides. Improve model dimensions, positional information, match gating and preprocessing only if held-out compression improves. Full enwik9, Windows resource behavior, memory telemetry, runtime, trained compression advantage, and contest packaging are outstanding. Source licensing/public disclosure requires owner approval. No record is claimed.
