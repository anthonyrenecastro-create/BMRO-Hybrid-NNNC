# BRMO Flash Extreme v0.1.0 — Research starter

Axiom Zeta Innovations | Experimental maximum-compression branch

## Purpose

This is a **new, independently runnable starting point** for the maximum-lossless-compression branch of BRMO Flash. It is not a recovered BRMO Flash 2.0 source repository, a patch to the Windows executable, or a replacement for BRMO-pVRAM. It does not open existing BRMO Flash archives. Keep those applications and their data intact.

The project uses adaptive per-block codec selection, a reversible word-dictionary transform, bounded decoding and SHA-256 integrity checks. The next research step is predictive compression / context mixing, which is **not implemented yet**. The long-term objective is to improve enwik9 compression under strict exact-reconstruction and resource constraints, not to promise a particular compression ratio.

## 1. Quick start on your USB drive

Requires **CPython 3.11+ with zlib, bz2 and lzma support**. No pip dependencies, compiler, WSL, internet connection, installation of this project, or administrator access is required. Python must already be installed on the host computer. This is source code, not a standalone Windows EXE.

1. Confirm that your USB drive is still the intended drive. Your reported drive was `F:` / `USB20FD` / FAT32 / approximately 62 GB. Drive letters can change.
2. Extract the ZIP into a new folder, e.g. `F:\BRMO-Flash-Extreme-Starter`. Do not format the drive or overwrite other project folders.
3. Open PowerShell in the extracted project folder. Run:

```powershell
Set-Location 'F:\BRMO-Flash-Extreme-Starter'
py -3 --version
py -3 -m unittest discover -s tests -v
```

If `py` is unavailable, use `python` instead. The packaged tests run using temporary files on the host. Run them before any large USB benchmark. Do not bypass a failed test.

### Small physical-drive smoke test

The following makes a *new* synthetic file and *new* archive on the USB. It never deletes or overwrites existing files. Use new filenames for another run.

```powershell
py -3 tools\make_fixture.py sample.xml --rows 12000
py -3 -m brmo_extreme pack sample.xml sample.brmx --profile extreme --block-mib 4
py -3 -m brmo_extreme unpack sample.brmx sample.restored.xml
Get-FileHash sample.xml,sample.restored.xml -Algorithm SHA256
```

Both SHA-256 hashes must match. The sample is synthetic and intentionally structured; its compression result is not a real-world claim.

## 2. enwik9 USB benchmark

Use the exact `enwik9` file you already verified against its publisher's checksums. Do not substitute a truncated or transformed copy. The script checks the volume identity before writing, restricts output to a new directory under `F:\BRMO_Extreme_Lab`, and never changes partition or filesystem settings.

Replace the example source path with the actual path on your machine. The parent of any optional restore directory must already exist. Example:

```powershell
$Source = 'E:\Datasets\enwik9'
$SHA = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
$Run = 'F:\BRMO_Extreme_Lab\enwik9-run-001'
.\Benchmark-USB.ps1 -Source $Source -RunDirectory $Run -ExpectedSha256 $SHA -Methods 'zip,xz,extreme' -Rounds 1 -BlockMiB 16
```

This computes a local SHA-256 from your previously publisher-verified file. It is not itself a publisher checksum. Preserve the original publisher verification log separately. If PowerShell execution policy blocks the script, do not change the machine policy for this project; create a new `F:\BRMO_Extreme_Lab` folder manually after checking the volume and use the direct CLI instead:

```powershell
Get-Volume -DriveLetter F
py -3 -m brmo_extreme benchmark $Source $Run --expected-sha256 $SHA --methods zip,xz,extreme --rounds 1 --block-mib 16
```

The direct CLI does **not** check the volume identity; do that manually. It requires the run directory's parent to exist. By default it reconstructs and hashes all data in a stream without writing a restored file. For a real full-file restoration, add `-RestoreDirectory 'E:\BRMO-restores-001'` to the PowerShell script or `--restore-dir 'E:\BRMO-restores-001'` to the CLI. Choose a new directory on a host drive with adequate free space. This enables a separate SHA-256 reread of each restored file. The preflight free-space check conservatively reserves all archives and restores as though they were on the archive drive; it may reject a run that would fit on separate drives.

Outputs in the run directory:

- `environment.json`: Python/OS, source hash, methodology and measurement scope.
- `trials.csv` and `trials.jsonl`: size, allocated bytes, wall/CPU time, throughput, reconstruction hash, selected codecs.
- `summary.json`: median size/time for each method and all-exact gate.
- The encoded files themselves, retained for repeat verification.

Begin with one round. For a controlled comparison, run a fresh directory with `--rounds 3` after the first run passes. CPU-heavy runs on a one-billion-byte file may take substantial time; use Ctrl+C if needed, and retain completed trial logs. A forced termination or USB removal may leave an incomplete archive or restored file. Do not trust those outputs; use a fresh directory to repeat. Always safely eject the USB device after the program has closed. This starter is **not** a crash-safe repository or a flash filesystem.

## 3. Codec modes and ablations

| Mode | Algorithm |
|---|---|
| `deflate` | Per-block DEFLATE level 9 or raw bytes |
| `lzma` | Per-block XZ/LZMA2 preset 7 or raw bytes |
| `dictionary` | Reversible byte-safe word substitution followed by XZ/LZMA2 preset 7, or raw bytes |
| `extreme` | Actual size selection among raw, DEFLATE, bzip2, XZ/LZMA2, and word-dictionary XZ/LZMA2 on text-like blocks |
| `zip` | Benchmark-only whole-file ZIP DEFLATE level 9 |
| `xz` | Benchmark-only whole-file XZ/LZMA2 preset 7 |

Ablation example (new run directory):

```powershell
py -3 -m brmo_extreme benchmark $Source 'F:\BRMO_Extreme_Lab\ablation-001' --methods zip,xz,deflate,lzma,dictionary,extreme --block-mib 16 --rounds 3 --expected-sha256 $SHA
```

Test alternative block sizes (1–64 MiB) in separate runs. Per-block selection minimizes encoded bytes among the tried representations; the archive's headers, checksums and block boundaries can still cause it to lose against whole-file XZ or ZIP. Stronger compression may also be slow. The dictionary is derived only from source bytes and is included in the compressed representation. It uses no external training data, and preserves arbitrary binary and UTF-8 bytes exactly.

## 4. What to measure

- **Payload bytes:** sum of chosen block representations, including compressed dictionary data; excludes block headers and checksums.
- **Archive bytes:** entire `.brmx` file, including all reconstruction metadata and checksums.
- **Allocated bytes:** Windows `FileStandardInfo.AllocationSize` or POSIX `st_blocks * 512` when available; includes allocation slack of the archive file but excludes directory metadata, program/runtime files, logs and restoration staging. Unknown allocation is reported as null.
- Reduction = `100 * (1 - stored_bytes / original_bytes)`. Empty input has an undefined ratio (null).
- Exact reconstruction is mandatory. Compare the decoded SHA-256 with the source SHA-256; if restoring to a file, also reread the file.

The existing v0.1 enwik9 result was **67.47% allocated-space reduction**, as reported by the project owner. That is roughly 325.3 MB allocated out of one billion source bytes, not an independently verified result or payload-only measurement. The original executable and `Benchmark.ps1` are not bundled; use the preserved baseline and its raw results for matched comparisons. Compare like-for-like metrics, hardware, run modes and input hashes.

Research milestones for a one-billion-byte file:

| Archive size target | Reduction |
|---:|---:|
| 250,000,000 bytes | 75% |
| 200,000,000 bytes | 80% |
| 150,000,000 bytes | 85% |
| 130,000,000 bytes | 87% |
| 100,000,000 bytes | 90% |

These are **targets**, not predicted or achieved enwik9 results. An archive-only size is not the official Hutter Prize score. Before a submission, check the current rules and leaderboard at https://prize.hutter1.net/; account for all required decoder/executable/model data and the applicable time, CPU, memory and exact reconstruction rules. The Python runtime is not accounted for in our local archive measurements. No prize eligibility is claimed.

## 5. Safety and current limitations

- One input file per archive; no multi-file repository, cross-file deduplication, encryption, authentication or delta encoding. Use separate BRMO Flash Adaptive for those objectives.
- Format v1 limits archive size to 4,294,967,295 bytes (FAT32 single-file limit). The benchmark limits source size further; enwik9 fits. Split archives are a future feature. A restored file must fit on its destination filesystem.
- SHA-256 detects accidental corruption; an adversary able to replace archive data and hashes can forge an archive. Supply a trusted external source digest when possible. The decoder has bounded block and XZ memory checks, but this is not an audited secure format. Use trusted test archives only.
- Never use this experimental format as the sole copy of important files. Keep source files and verify restoration before deleting anything elsewhere.
- Native Windows allocation and the USB wrapper were written for the target environment but not run on Windows or the physical USB during this build. Linux unit tests and a small synthetic benchmark are included in `results/`.
- The controller borrows the BRMO engineering idea of selecting a representation using measured cost. It is not a full IFT, Hieromath, HRM or pVRAM mathematical implementation. No novelty or superiority is claimed.

## 6. Continue in Codex

Open this extracted folder as a new local Codex project and paste `docs/CODEX_NEXT.md`. Keep the original BRMO projects separate. `docs/FORMAT.md` describes the binary format. `docs/RESEARCH_PLAN.md` defines the predictive-compression research stages.

Treat this as private research unless you explicitly decide otherwise. No publication, remote services, telemetry, uploads or network calls are included.
