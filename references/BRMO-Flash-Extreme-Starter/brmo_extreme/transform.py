"""Reversible per-block word substitution. No training data or external dictionary."""
import collections
import re
import struct

MARK = b'\xff'
WORD = re.compile(rb'[A-Za-z][A-Za-z0-9_]{3,31}')
TOKEN = re.compile(rb'\xff|[A-Za-z][A-Za-z0-9_]{3,31}')
MAX_WORDS = 4096
MAX_DICT_BYTES = 2 + MAX_WORDS * 33


def looks_textual(raw: bytes) -> bool:
    sample = raw[:65536]
    return bool(sample) and sum(c in b'\t\n\r' or 32 <= c <= 126 or c >= 128 for c in sample) / len(sample) > .95 and b'\x00' not in sample


def encode(raw: bytes) -> bytes:
    # Estimate candidates from a bounded sample, not the whole block.
    sample = raw[:1024 * 1024]
    counts = collections.Counter(WORD.findall(sample))
    scored = [(n * (len(w) - 3) - len(w) - 1, w) for w, n in counts.items() if n >= 3]
    words = [w for gain, w in sorted(scored, key=lambda x: (-x[0], x[1]))[:MAX_WORDS] if gain > 0]
    mapping = {w: MARK + struct.pack('<H', i + 1) for i, w in enumerate(words)}
    header = struct.pack('<H', len(words)) + b''.join(bytes([len(w)]) + w for w in words)
    return header + TOKEN.sub(lambda m: MARK + b'\x00\x00' if m[0] == MARK else mapping.get(m[0], m[0]), raw)


def decode(data: bytes, expected: int) -> bytes:
    if len(data) < 2:
        raise ValueError('Truncated dictionary')
    n, = struct.unpack_from('<H', data)
    if n > MAX_WORDS:
        raise ValueError('Excessive dictionary entries')
    pos = 2
    words = [MARK]
    for _ in range(n):
        if pos >= len(data):
            raise ValueError('Truncated dictionary entry')
        length = data[pos]; pos += 1
        word = data[pos:pos + length]
        if not (4 <= length <= 32) or len(word) != length or WORD.fullmatch(word) is None:
            raise ValueError('Invalid dictionary entry')
        words.append(word); pos += length
    if len(set(words)) != len(words):
        raise ValueError('Duplicate dictionary entry')
    out = bytearray()
    while pos < len(data):
        end = data.find(MARK, pos)
        if end == -1:
            end = len(data)
        if len(out) + end - pos > expected:
            raise ValueError('Decoded block exceeds declared size')
        out.extend(data[pos:end]); pos = end
        if pos == len(data):
            break
        if pos + 3 > len(data):
            raise ValueError('Truncated dictionary token')
        idx, = struct.unpack_from('<H', data, pos + 1)
        if idx >= len(words) or len(out) + len(words[idx]) > expected:
            raise ValueError('Invalid dictionary token or decoded size')
        out.extend(words[idx]); pos += 3
    if len(out) != expected:
        raise ValueError('Decoded block size mismatch')
    return bytes(out)
