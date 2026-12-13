"""Reproducible single-file comparisons; no third-party dependencies."""
from __future__ import annotations
import contextlib
import csv
import hashlib
import json
import lzma
import os
import platform
import shutil
import statistics
import sys
import time
import zipfile
from pathlib import Path
from . import __version__, archive

METHODS = ('zip', 'xz') + archive.PROFILES


def allocated_bytes(path: Path):
    """Actual file allocation where OS supports it; never substitute logical size."""
    if os.name == 'nt':
        try:
            import ctypes
            import msvcrt
            from ctypes import wintypes
            class FileStandardInfo(ctypes.Structure):
                _fields_ = [('AllocationSize', ctypes.c_int64), ('EndOfFile', ctypes.c_int64),
                            ('NumberOfLinks', wintypes.DWORD), ('DeletePending', ctypes.c_ubyte),
                            ('Directory', ctypes.c_ubyte)]
            fn = ctypes.WinDLL('kernel32', use_last_error=True).GetFileInformationByHandleEx
            fn.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            fn.restype = wintypes.BOOL
            with open(path, 'rb') as f:
                info = FileStandardInfo()
                if fn(msvcrt.get_osfhandle(f.fileno()), 1, ctypes.byref(info), ctypes.sizeof(info)):
                    return int(info.AllocationSize), 'Windows FileStandardInfo.AllocationSize'
        except (OSError, AttributeError, ImportError):
            pass
    elif hasattr(path.stat(), 'st_blocks'):
        return path.stat().st_blocks * 512, 'POSIX st_blocks * 512'
    return None, 'unavailable'


def _baseline_pack(source, dest, method):
    with archive.new_output(dest) as raw:
        if method == 'zip':
            # One member with a deterministic name. Deflate level 9.
            info = zipfile.ZipInfo('data.bin', (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            # Set the per-member compression level explicitly on all supported versions.
            if hasattr(info, 'compress_level'):
                info.compress_level = 9
            else:
                info._compresslevel = 9
            info.file_size = source.stat().st_size
            with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=True) as z:
                with z.open(info, 'w', force_zip64=info.file_size >= 2**31) as member, open(source, 'rb') as src:
                    shutil.copyfileobj(src, member, archive.MIB)
        elif method == 'xz':
            with lzma.LZMAFile(raw, 'w', format=lzma.FORMAT_XZ, preset=7) as x, open(source, 'rb') as src:
                shutil.copyfileobj(src, x, archive.MIB)
        else:
            raise ValueError('Unknown baseline')
        if raw.tell() > archive.MAX_ARCHIVE:
            raise ValueError('Baseline exceeds FAT32 file limit')
    return {}


def _baseline_restore(path, method, dest, expected, original_bytes):
    h = hashlib.sha256(); n = 0
    with contextlib.ExitStack() as stack:
        if method == 'zip':
            z = stack.enter_context(zipfile.ZipFile(path, 'r'))
            if z.namelist() != ['data.bin']:
                raise ValueError('Unexpected ZIP members')
            src = stack.enter_context(z.open('data.bin'))
        else:
            src = stack.enter_context(lzma.open(path, 'rb'))
        out = stack.enter_context(archive.new_output(dest)) if dest else None
        while block := src.read(archive.MIB):
            n += len(block)
            if n > original_bytes:
                raise ValueError('Baseline restored excess data')
            h.update(block)
            if out:
                out.write(block)
        if n != original_bytes or h.hexdigest() != expected:
            raise ValueError('Baseline restoration mismatch')
    return {'sha256': h.hexdigest(), 'verified': True}


def timed(func):
    start = time.perf_counter(); cpu = time.process_time()
    result = func()
    return result, time.perf_counter() - start, time.process_time() - cpu


def reduction(n, s):
    return None if n == 0 or s is None else 100 * (1 - s/n)


def benchmark(source, run_dir, *, methods=('zip','xz','extreme'), block_mib=16, rounds=1,
              expected_sha256=None, restore_dir=None):
    source = Path(source).resolve(strict=True); run_dir = Path(run_dir).resolve()
    if not source.is_file():
        raise ValueError('Source must be one regular file')
    if not methods or len(set(methods)) != len(methods) or any(m not in METHODS for m in methods):
        raise ValueError('Invalid or repeated benchmark method')
    if not 1 <= rounds <= 10 or not 1 <= block_mib <= 64:
        raise ValueError('Invalid rounds or block size')
    if run_dir.exists():
        raise FileExistsError(f'Run directory must be new: {run_dir}')
    if restore_dir is not None:
        restore_dir = Path(restore_dir).resolve()
        if restore_dir == run_dir or restore_dir.is_relative_to(run_dir) or run_dir.is_relative_to(restore_dir) or restore_dir.exists():
            raise ValueError('Restore directory must be new and separate from run directory')
    n = source.stat().st_size
    if n >= archive.MAX_ARCHIVE - 16*archive.MIB:
        raise ValueError('Starter benchmark accepts files smaller than FAT32 limit minus 16 MiB')
    expected = archive.sha256_file(source)
    if expected_sha256 and expected != expected_sha256.lower():
        raise ValueError('Input does not match supplied SHA256; no run created')
    # Conservative capacity check, including baseline expansion allowance.
    # Each archive is retained, rather than deleting prior runs automatically.
    budget = rounds * len(methods) * (n + max(archive.MIB, n//100))
    if restore_dir is not None:
        # Reserve combined worst-case space even if directories are on different disks.
        budget += rounds * len(methods) * n
        if shutil.disk_usage(restore_dir.parent).free < rounds * len(methods) * n:
            raise ValueError('Insufficient restore space')
    if shutil.disk_usage(run_dir.parent).free < budget:
        raise ValueError('Insufficient conservative free-space budget for all retained archives/restores')
    run_dir.mkdir(exist_ok=False)
    if restore_dir is not None:
        restore_dir.mkdir(exist_ok=False)
    environment = {'version': __version__, 'python': sys.version, 'platform': platform.platform(),
                   'cpu_count': os.cpu_count(), 'source': str(source), 'source_bytes': n,
                   'source_sha256': expected, 'supplied_sha256_checked': bool(expected_sha256),
                   'block_mib': block_mib, 'rounds': rounds, 'methods': list(methods),
                   'verification': 'restore-file and independent SHA256 reread' if restore_dir else 'decoded stream SHA256; no file written',
                   'caching': 'normal OS caching; method order rotates; no cache flushing',
                   'allocation_scope': 'archive file only; excludes directory metadata, program/runtime, logs and restore staging',
                   'baselines': {'zip':'single-member DEFLATE level 9', 'xz':'whole-file XZ/LZMA2 preset 7'},
                   'contest': 'not an official Hutter submission; decoder/runtime size and official limits not assessed'}
    (run_dir/'environment.json').write_text(json.dumps(environment, indent=2)+'\n', encoding='utf-8')
    rows = []
    with open(run_dir/'trials.jsonl','x',encoding='utf-8') as log:
        for r in range(rounds):
            order = methods[r%len(methods):] + methods[:r%len(methods)]
            for method in order:
                ident = f'r{r+1:02d}-{method}'
                ext = 'zip' if method == 'zip' else 'xz' if method == 'xz' else 'brmx'
                path = run_dir/f'{ident}.{ext}'
                dest = restore_dir/f'{ident}.restored' if restore_dir else None
                print(f'{ident}: compressing {n:,} bytes', file=sys.stderr, flush=True)
                if method in ('zip','xz'):
                    stats, wt, wc = timed(lambda: _baseline_pack(source, path, method))
                    restored, rt, rc = timed(lambda: _baseline_restore(path, method, dest, expected, n))
                else:
                    stats, wt, wc = timed(lambda: archive.pack(source, path, profile=method, block_mib=block_mib))
                    if stats['sha256'] != expected:
                        raise ValueError('Source changed during compression')
                    restored, rt, rc = timed(lambda: archive.restore(path, dest, expected_sha256=expected))
                if dest and archive.sha256_file(dest) != expected:
                    raise ValueError('Independent restored file SHA256 mismatch')
                alloc, alloc_method = allocated_bytes(path); file_bytes = path.stat().st_size
                row = {'round':r+1,'method':method,'original_bytes':n,'archive_bytes':file_bytes,
                       'allocated_bytes':alloc,'allocation_method':alloc_method,
                       'archive_reduction_percent':reduction(n,file_bytes),'allocated_reduction_percent':reduction(n,alloc),
                       'encoded_payload_bytes':stats.get('encoded_payload_bytes'),
                       'payload_reduction_percent':reduction(n,stats.get('encoded_payload_bytes')),
                       'write_seconds':wt,'read_seconds':rt,'write_cpu_seconds':wc,'read_cpu_seconds':rc,
                       'write_mib_s':n/archive.MIB/wt if wt else None,'read_mib_s':n/archive.MIB/rt if rt else None,
                       'byte_perfect':restored['sha256']==expected,'sha256':restored['sha256'],
                       'restored_file_written':bool(dest),'codec_blocks':stats.get('codec_blocks'),
                       'codec_payload_bytes':stats.get('codec_payload_bytes')}
                rows.append(row); log.write(json.dumps(row)+'\n'); log.flush(); os.fsync(log.fileno())
                print(f'{ident}: {file_bytes:,} archive bytes; exact SHA256 match',file=sys.stderr,flush=True)
    if archive.sha256_file(source) != expected:
        raise ValueError('Source changed during benchmark; reject results')
    with open(run_dir/'trials.csv','x',newline='',encoding='utf-8') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v) if isinstance(v,dict) else v for k,v in row.items()})
    summary = []
    for method in methods:
        rs = [r for r in rows if r['method']==method]
        sizes = [r['allocated_bytes'] for r in rs if r['allocated_bytes'] is not None]
        summary.append({'method':method,'trials':len(rs),'all_exact':all(r['byte_perfect'] for r in rs),
                        'median_archive_bytes':statistics.median(r['archive_bytes'] for r in rs),
                        'median_allocated_bytes':statistics.median(sizes) if len(sizes)==len(rs) else None,
                        'median_write_seconds':statistics.median(r['write_seconds'] for r in rs),
                        'median_read_seconds':statistics.median(r['read_seconds'] for r in rs)})
    for s in summary:
        s['archive_reduction_percent'] = reduction(n,s['median_archive_bytes'])
        s['allocated_reduction_percent'] = reduction(n,s['median_allocated_bytes'])
    result = {'source_bytes':n,'source_sha256':expected,'all_exact':all(r['byte_perfect'] for r in rows),
              'results':summary, 'note':'Archive and allocation metrics exclude runtime; not a contest score.'}
    (run_dir/'summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result
