# Local verification (Linux)
- Native C++17 compiled with g++ -O2.
- Original selftest passed: SHA-256 known vectors and seven statistical models with match on/off.
- 21 Python native tests passed (20 original + one new hybrid test covering deterministic archives, match on/off, mixed stored/coded blocks, model corruption and decoding without external weights).
- Five-step PyTorch training/export smoke on synthetic text succeeded. Not a trained competitive model.
- Structural wrapper packed and restored an independent synthetic fixture, byte-compared exactly.
- Benchmark runner completed order3, mixed3+match, hybrid+match and XZ, each SHA-256 exact.
- Synthetic test: 8,800 original bytes; order3 432 bytes; mixed3+match 154 bytes; hybrid+match 17,392 bytes (embedded weights dominate); XZ 180 bytes. This is a negative hybrid size result on a tiny repetitive fixture, not evidence of improvement.
- No Windows compilation, enwik8/enwik9 run, actual peak memory or long-run performance verification. No claim of competition compliance.
