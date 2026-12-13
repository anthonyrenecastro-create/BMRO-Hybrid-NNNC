"""Bounded, single-file experimental archive. Not a production backup format."""
from __future__ import annotations
import bz2
import collections
import contextlib
import hashlib
import lzma
import os
from pathlib import Path
import struct
import zlib
from . import transform

MIB = 1024 ** 2
MAX_BLOCK = 64 * MIB
MAX_ARCHIVE = 2 ** 32 - 1  # FAT32 single-file limit; enforced on every write
MAGIC = b'BRMX\x01\x00\r\n'
HEADER = struct.Struct('<8sIQ')  # magic, block size, original length
BLOCK = struct.Struct('<BIII32s')  # codec, original length, transformed length, stored length, SHA256
FOOTER = struct.Struct('<4s32s')
CODECS = {0: 'raw', 1: 'deflate', 2: 'bzip2', 3: 'lzma', 4: 'worddict-lzma'}
PROFILES = ('deflate', 'lzma', 'dictionary', 'extreme')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while b := f.read(MIB):
            h.update(b)
    return h.hexdigest()


@contextlib.contextmanager
def new_output(path: Path):
    # Exclusive creation, never overwrites an existing user file. A process kill
    # may leave a partial file; readers reject incomplete archives.
    f = open(path, 'xb')
    try:
        with f:
            yield f
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def read_exact(f, n):
    data = f.read(n)
    if len(data) != n:
        raise ValueError('Truncated archive')
    return data


def select(raw: bytes, profile: str):
    # Choose by actual encoded length, not by an unvalidated predictor.
    best = (0, len(raw), raw)
    def consider(codec, transformed_len, payload):
        nonlocal best
        if len(payload) < len(best[2]):
            best = (codec, transformed_len, payload)
    if profile in ('deflate', 'extreme'):
        consider(1, len(raw), zlib.compress(raw, 9))
    if profile == 'extreme':
        consider(2, len(raw), bz2.compress(raw, 9))
    if profile in ('lzma', 'extreme'):
        consider(3, len(raw), lzma.compress(raw, format=lzma.FORMAT_XZ, preset=7))
    if profile == 'dictionary' or (profile == 'extreme' and transform.looks_textual(raw)):
        transformed = transform.encode(raw)
        consider(4, len(transformed), lzma.compress(transformed, format=lzma.FORMAT_XZ, preset=7))
    return best


def pack(source, dest, *, profile='extreme', block_mib=16):
    source, dest = Path(source), Path(dest)
    if profile not in PROFILES or not 1 <= block_mib <= 64:
        raise ValueError('Invalid profile or block size')
    if not source.is_file():
        raise ValueError('Source must be one regular file')
    n = source.stat().st_size
    block_size = block_mib * MIB
    whole = hashlib.sha256(); seen = 0; payload_bytes = 0
    counts = collections.Counter(); codec_bytes = collections.Counter()
    with open(source, 'rb') as src, new_output(dest) as out:
        out.write(HEADER.pack(MAGIC, block_size, n))
        while raw := src.read(block_size):
            if seen + len(raw) > n:
                raise ValueError('Input changed during compression')
            whole.update(raw); seen += len(raw)
            codec, transformed_size, payload = select(raw, profile)
            if out.tell() + BLOCK.size + len(payload) + FOOTER.size > MAX_ARCHIVE:
                raise ValueError('Archive exceeds FAT32 single-file limit; use a smaller source')
            out.write(BLOCK.pack(codec, len(raw), transformed_size, len(payload), hashlib.sha256(raw).digest()))
            out.write(payload); payload_bytes += len(payload)
            counts[CODECS[codec]] += 1; codec_bytes[CODECS[codec]] += len(payload)
        if seen != n:
            raise ValueError('Input changed during compression')
        out.write(FOOTER.pack(b'END!', whole.digest()))
    return {'original_bytes': n, 'archive_bytes': dest.stat().st_size, 'encoded_payload_bytes': payload_bytes,
            'sha256': whole.hexdigest(), 'codec_blocks': dict(counts), 'codec_payload_bytes': dict(codec_bytes)}


def _decompress(codec, payload, size):
    if codec == 0:
        raw = payload
    elif codec == 1:
        d = zlib.decompressobj(); raw = d.decompress(payload, size + 1)
        if not d.eof or d.unused_data or d.unconsumed_tail:
            raise ValueError('Invalid or oversized DEFLATE stream')
    elif codec == 2:
        d = bz2.BZ2Decompressor(); raw = d.decompress(payload, max_length=size + 1)
        if not d.eof or d.unused_data:
            raise ValueError('Invalid or oversized bzip2 stream')
    elif codec in (3, 4):
        d = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=256*MIB)
        raw = d.decompress(payload, max_length=size + 1)
        if not d.eof or d.unused_data:
            raise ValueError('Invalid or oversized XZ stream')
    else:
        raise ValueError('Unknown codec')
    if len(raw) != size:
        raise ValueError('Decoded size mismatch')
    return raw


def restore(archive, dest=None, *, expected_sha256=None):
    archive = Path(archive)
    if dest is not None:
        dest = Path(dest)
    whole = hashlib.sha256(); seen = 0; blocks = 0
    with open(archive, 'rb') as src:
        magic, block_size, original = HEADER.unpack(read_exact(src, HEADER.size))
        if magic != MAGIC or not MIB <= block_size <= MAX_BLOCK:
            raise ValueError('Invalid archive header or unsupported format')
        # Every encoded byte is at least bounded by the physical file size.
        if original > 2**63 - 1 or archive.stat().st_size > MAX_ARCHIVE:
            raise ValueError('Unsupported archive size')
        if dest is not None:
            import shutil
            if original > shutil.disk_usage(dest.parent).free:
                raise ValueError('Not enough free space for declared output')
        with (new_output(dest) if dest is not None else contextlib.nullcontext(None)) as out:
            while seen < original:
                codec, raw_n, trans_n, stored_n, digest = BLOCK.unpack(read_exact(src, BLOCK.size))
                if codec not in CODECS or raw_n != min(block_size, original - seen):
                    raise ValueError('Invalid block header')
                if not 0 < stored_n <= raw_n or (codec == 0 and stored_n != raw_n):
                    raise ValueError('Invalid stored size')
                if codec == 4:
                    if not 2 <= trans_n <= 3 * raw_n + transform.MAX_DICT_BYTES:
                        raise ValueError('Invalid transformed size')
                elif trans_n != raw_n:
                    raise ValueError('Invalid transformed size')
                decoded = _decompress(codec, read_exact(src, stored_n), trans_n)
                raw = transform.decode(decoded, raw_n) if codec == 4 else decoded
                if hashlib.sha256(raw).digest() != digest:
                    raise ValueError('Block checksum mismatch')
                whole.update(raw); seen += len(raw); blocks += 1
                if out is not None:
                    out.write(raw)
            tag, digest = FOOTER.unpack(read_exact(src, FOOTER.size))
            if tag != b'END!' or digest != whole.digest() or src.read(1):
                raise ValueError('Invalid archive footer, checksum, or trailing data')
            if expected_sha256 is not None and whole.hexdigest() != expected_sha256.lower():
                raise ValueError('External source SHA256 mismatch')
    return {'original_bytes': seen, 'blocks': blocks, 'sha256': whole.hexdigest(), 'verified': True}
