# BMRO-Hybrid-NNNC benchmark — 2026-12-12

Source: https://github.com/anthonyrenecastro-create/BMRO-Hybrid-NNNC
Single file `BRMO-Apex90-Hybrid-v0.1 (1).zip` (123,682 bytes, commit 3d59c57,
zip SHA-256 71fc3c240756ceca1d0e48d1e57dfd471f198f54dc58efdae8b9a8e5c1af45fb).

Build: g++ 13.3 -O2, C++17. Executable `apex90-native` = 91,448 bytes.
Selftest OK; 21/21 Python native tests pass.

Model: `hybrid/train.py`, 2,000 steps, batch 256, stride 4, gate 85, seed 20261212,
trained ONLY on first 90,000,000 bytes of enwik8 (SHA-256
f8978bd9ca51fbea387d5145d310652ab39904bcbc8ab2647932c8c2e0539e64).
Weights 17,206 bytes (17,200 INT8 params), SHA-256
fb68a1bbfe6685de910b10e089717ae7444aac7d756e98d2e20f0f068c3ec9a8.
Final training-batch loss 3.598 bpb (approximate QAT; not coding performance).

Corpora: enwik8 100,000,000 bytes, MD5 a1fa5ffddb56f4953e226637dabbb36a.
enwik9 1,000,000,000 bytes, MD5 e206c3450ac99950df65bf70ef61a12d
(downloaded from mattmahoney.net/dc/enwik9.zip).

Every archive below decompressed SHA-256 exact. Hybrid archives embed the
17,206-byte model. Times measured while EVIE-CE training shared the CPU;
treat times as upper bounds, sizes as exact.

## 10,000,000-byte windows (archive bytes / bpb)

| Window | order3 | mixed3+match | hybrid+match | xz-9 | hybrid−mixed | neural coding gain* |
|---|---:|---:|---:|---:|---:|---:|
| enwik8 @90M (held out) | 3,186,120 / 2.549 | 2,801,830 / 2.241 | 2,817,794 / 2.254 | 2,680,572 / 2.144 | +15,964 | 1,242 |
| enwik9 @200M | 3,197,945 / 2.558 | 2,793,679 / 2.235 | 2,809,728 / 2.248 | 2,680,312 / 2.144 | +16,049 | 1,157 |
| enwik9 @500M | 1,704,460 / 1.364 | 1,234,922 / 0.988 | 1,250,253 / 1.000 | 1,007,256 / 0.806 | +15,331 | 1,875 |
| enwik9 @700M | 3,169,626 / 2.536 | 2,719,105 / 2.175 | 2,735,023 / 2.188 | 2,599,592 / 2.080 | +15,918 | 1,288 |
| enwik9 @900M | 2,889,288 / 2.311 | 2,400,578 / 1.920 | 2,415,846 / 1.933 | 2,241,884 / 1.794 | +15,268 | 1,938 |
| **enwik9 4-window total (40 MB)** | **10,961,319 / 2.192** | **9,148,284 / 1.830** | **9,210,850 / 1.842** | **8,529,044 / 1.706** | **+62,566** | **6,258 total** |

*Neural coding gain = 17,206 embedded model bytes − (hybrid − mixed3) archive
difference. Gate=0 ablation on 1 MiB held-out enwik8 confirmed the mechanism:
hybrid gate0 = 336,864, gate85 = 336,362, mixed3+match = 319,626; neural gain
502 bytes there, shrinking per-byte as statistical contexts warm up.

## Findings

1. Hybrid loses to its own statistical base (mixed3+match) on every window,
   by ~15.3–16.0 KB per 10 MB. The 17.2K-parameter attention model contributes
   only ~1.2–1.9 KB of coding gain per 10 MB — it does not pay for its own
   embedded bytes, and at ~156 bytes/MB average gain it would barely cover
   the model counted twice (~34 KB) over a full enwik9 run.
2. xz-9 beats mixed3+match by 6.8% in aggregate (619,240 bytes over 40 MB)
   and compresses roughly 5x faster. Beating xz is the first bar.
3. Regional variance is huge: enwik9 @500M (templated stub articles) runs
   0.988 bpb mixed3 vs 2.235 bpb @200M. Single-window extrapolations to a
   full-file score are unreliable. Naive 4-window average (1.830 bpb) implies
   ~229 MB for full enwik9, but cold-start windows overestimate: a full run
   keeps contexts/match history warm. Either way, far from the 100,424,672-byte
   awarded record / 92,377,889-byte best pending (0.80 / 0.74 bpb).
4. Speed (10 MB, CPU shared): mixed3+match ~66–138 s compress, hybrid
   ~92–212 s, xz-9 ~15–30 s. Full enwik9 at these rates: roughly 2–4 hours
   per native config, inside the 12-hour Hutter limit but with little margin
   for a much larger neural model at stride 4.

## Verdict

Executable, exact, honestly documented development baseline. The hybrid
neural component as configured (17K params, 8-byte context, 512K training
samples) is a net negative. Next levers, in expected-value order: match
parsing / longer-range matches, order-4/5 contexts, logistic context mixing,
structural XML transform, and only then a substantially larger/longer-trained
neural model measured by gate on/off ablation at 10 MB+ scale.
