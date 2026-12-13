# BRMO Flash Extreme: predictive compression research plan

## Current state

The starter implements standard lossless codecs and experimental reversible word substitution. It does not implement a new predictive compressor. The previous reported v0.1 enwik9 allocation is roughly 325.3 MB. Reaching 130 MB would require a roughly 60% reduction of that remaining size; standard codec selection alone is unlikely to close this gap.

## Stage A: establish honest baselines

- Freeze original Flash v0.1 binary, source hash and benchmark reports. Freeze this v1 archive decoder and test vectors.
- Reproduce enwik9 with whole-file XZ and ZIP, then profile the starter across block sizes and codec selection. Retain negative results. Record archive vs allocated bytes separately.
- Add native Windows 7-Zip PPMd and LZMA2 benchmarks, Zstandard and a suitable maintained context-mixing reference if available, with exact versions, configurations, resource use and licenses. Keep external codecs distinct from BRMO's own algorithms.
- Use held-out text, Silesia and binary samples for development. Do not repeatedly tune enwik9 and then label it an independent holdout. For contest-specific engineering, label it as a contest target and follow rules on auxiliary data.

## Stage B: reversible modeling transformations

- Build a byte-preserving XML/text tokenizer. Preserve malformed XML, whitespace, punctuation, entity spellings, invalid UTF-8 and exact attribute order. Never parse and reserialize XML in a way that normalizes bytes.
- Prototype dictionary rank coding, case decomposition, reversible markup-stream separation and vocabulary coding. Include dictionary and stream framing sizes in score.
- Evaluate one transform at a time against the same codec and against untransformed bytes. Retain only improvements with bounded decode complexity.

## Stage C: actual predictive codec

Implement a new native codec in C++ or Rust (no GPU requirement). Start with a versioned fixed-point range coder and adaptive order-0/order-1 byte models. Cross-check encoder/decoder state with deterministic trace vectors. Extend to higher-order contexts and bitwise models.

Candidate predictors: short and long byte contexts, match model, word/markup contexts, sparse contexts, run model. Mix probabilities using deterministic integer arithmetic with bounded adaptive updates. The next bit probability must depend only on already decoded symbols and shared encoded metadata; future bytes cannot leak into the decoder.

For bit t, compute p_t = mix(p_1,...,p_k), clamp to an agreed nonzero interval, encode the bit using the range coder, then update the model states. Encoder and decoder must perform updates in precisely the same order. Use fixed-width unsigned arithmetic and explicit overflow behavior. Model initialization, tables, contexts and format version must be deterministic.

The predictive log loss sum(-log2(p_t(actual bit))) is a diagnostic, not the final archive score. Account for range coder termination, model tables, metadata, executable/runtime and memory. Start on small files, fuzz, then larger independent samples.

## Stage D: measurable BRMO control

Use BRMO-inspired bounded state to choose between model mixtures and transforms by measured encoded cost, retrieval time and memory. Compare against static configurations. For a maximum-compression profile, prioritize total reconstructible byte count while imposing explicit resource limits. Any per-block or per-file decision must be serialized or deterministically reproduced. No unmeasured theoretical advantage is assumed.

## Stage E: portable implementation and contest readiness

- Build a native Windows portable CLI with deterministic tests and a standalone decoder. Keep format/decoder versioned. Verify on a real FAT32 flash drive.
- Measure peak working set, CPU time and wall time in separately launched processes. The starter reports CPU/wall time but not peak memory. Add OS-specific measurement with documented methodology.
- Avoid relying on Python interpreter availability for a contest submission. Count all necessary bytes as the contest rules require.
- Verify current Hutter Prize rules directly at https://prize.hutter1.net/ before optimizing for eligibility. Record exact published thresholds, permitted resources and independent verification steps. Do not assume benchmark output constitutes a submission.

## Acceptance gate

A new candidate must achieve exact byte-for-byte output, reproduce the source digest, pass format and fault tests, and report all required storage overhead. A compression gain on one corpus is not general superiority. Preserve raw logs, code hashes, seeds, versions and negative results. Stop at any silent corruption or unbounded memory/restore behavior.
