# BRMO Apex90 structural compression experiment. Windows PowerShell 5.1+.
# Reads the preserved BRMO source; writes only to a new Desktop workspace.
[CmdletBinding()]
param(
    [string]$SourcePath,
    [string]$CorpusPath,
    [ValidateRange(1,10)][int]$Level = 6,
    [ValidateRange(1,95)][int]$SampleMiB = 1,
    [switch]$Full,
    [switch]$SkipBenchmark
)
$ErrorActionPreference = 'Stop'

if (-not $SourcePath) {
    $SourcePath = @(
        'F:\BRMO-Flash-Extreme-Starter',
        "$HOME\BRMO_Unified_Source_20261210_031226\Extreme"
    ) | Where-Object {
        Test-Path -LiteralPath (Join-Path $_ 'brmo_extreme\archive.py') -PathType Leaf
    } | Select-Object -First 1
}
if (-not $SourcePath) { throw 'Source not found. Pass -SourcePath pointing to your preserved BRMO Extreme folder.' }
$SourcePath = (Resolve-Path -LiteralPath $SourcePath).Path
if (-not (Test-Path -LiteralPath (Join-Path $SourcePath 'brmo_extreme\archive.py') -PathType Leaf)) {
    throw 'Source does not contain brmo_extreme\archive.py.'
}
$PaqSource = @(
    'project-apex-v0.5\upstream\paq8px\release\paq8px.exe',
    'project-apex-v0.5\upstream\paq8px\local-build\paq8px.exe'
) | ForEach-Object { Join-Path $SourcePath $_ } | Where-Object {
    Test-Path -LiteralPath $_ -PathType Leaf
} | Select-Object -First 1
if (-not $PaqSource) { throw 'The preserved PAQ8PX reference executable was not found in the source tree.' }
if (-not (Get-Command py.exe -ErrorAction SilentlyContinue)) { throw 'Python launcher py.exe not found.' }
& py -3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ required.' }
$Desktop = [Environment]::GetFolderPath('Desktop')
$Stamp = (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,6)
$Project = Join-Path $Desktop "BRMO-Apex90-$Stamp"
$Drive = New-Object System.IO.DriveInfo ([IO.Path]::GetPathRoot($Desktop))
if ($Full -and -not $SkipBenchmark -and $Drive.AvailableFreeSpace -lt 12GB) { throw 'Full run requires at least 12 GiB free on the Desktop drive.' }
New-Item -ItemType Directory -Path $Project | Out-Null
foreach ($Folder in @('brmo_extreme','tests','tools')) {
    $From = Join-Path $SourcePath $Folder
    if (Test-Path -LiteralPath $From -PathType Container) { Copy-Item -LiteralPath $From -Destination $Project -Recurse }
}
$Bin = Join-Path $Project 'bin'
New-Item -ItemType Directory -Path $Bin | Out-Null
$Paq = Join-Path $Bin 'paq8px.exe'
Copy-Item -LiteralPath $PaqSource -Destination $Paq
if ((Get-FileHash -LiteralPath $Paq -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $PaqSource -Algorithm SHA256).Hash) {
    throw 'Reference binary copy hash mismatch.'
}
$Module = Join-Path $Project 'brmo_extreme\apex90.py'
if (Test-Path -LiteralPath $Module) { throw 'apex90.py already exists in the copied source. Do not overwrite it.' }
$PythonCode = @'
"""Experimental BRMO structural codec. Python 3.11+, optional local PAQ8PX.
Only use the PAQ decoder on trusted, locally generated research archives.
"""
import argparse
import contextlib
import hashlib
import json
import lzma
import os
from pathlib import Path
import random
import re
import shutil
import struct
import subprocess
import tempfile
import time

MAGIC = b'BRAPX90\x01'
CHUNK = 1 << 20
NAMES = ('route', 'body', 'structure', 'title', 'timestamp', 'user', 'idtemplate', 'iddelta')
ID = re.compile(rb'([ \t]*<(id|parentid)>)(0|[1-9][0-9]{0,18})(</\2>[ \t]*(?:\r?\n)?)')
TEMPLATE = re.compile(rb'([ \t]*<(id|parentid)>)(</\2>[ \t]*(?:\r?\n)?)')
TAG = re.compile(rb'[ \t]*</?([a-zA-Z][a-zA-Z0-9:_-]*)(?=[\s/>])')
TAGS = {b'title': 3, b'timestamp': 4, b'username': 5, b'ip': 5, b'contributor': 5}
STRUCTURE = set(b'mediawiki siteinfo sitename dbname base generator case namespaces namespace page revision id parentid restrictions redirect minor comment model format sha1'.split())
EXTENSION = re.compile(r'\.paq8px[0-9]*$', re.I)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(CHUNK), b''):
            h.update(b)
    return h.hexdigest()


def putint(f, n):
    n = n * 2 if n >= 0 else -n * 2 - 1
    while n >= 128:
        f.write(bytes([(n & 127) | 128])); n >>= 7
    f.write(bytes([n]))


def getint(f):
    n = 0
    for shift in range(0, 70, 7):
        b = f.read(1)
        if not b:
            raise ValueError('Missing ID delta')
        n |= (b[0] & 127) << shift
        if b[0] < 128:
            return n // 2 if not n & 1 else -(n // 2) - 1
    raise ValueError('Invalid ID delta')


def split(src, d):
    counts = [0] * len(NAMES)
    previous = {}
    with contextlib.ExitStack() as stack:
        fs = [stack.enter_context((d / n).open('xb')) for n in NAMES]
        f = stack.enter_context(src.open('rb'))
        for line in iter(lambda: f.readline(CHUNK), b''):
            m = ID.fullmatch(line)
            if m and len(line) < CHUNK:
                prefix, kind, digits, suffix = m.groups()
                key = (prefix, kind)
                value = int(digits)
                putint(fs[7], value - previous.get(key, 0))
                previous[key] = value
                k = 6
                fs[k].write(prefix + suffix)
            else:
                tag = TAG.match(line)
                t = tag.group(1) if tag else b''
                k = TAGS.get(t, 2 if t in STRUCTURE else 1)
                fs[k].write(line)
            fs[0].write(bytes([k])); counts[k] += 1
    return counts


def join(d, dest, expected_size, expected_hash):
    previous = {}; total = 0; h = hashlib.sha256()
    with contextlib.ExitStack() as stack:
        fs = [stack.enter_context((d / n).open('rb')) for n in NAMES]
        out = stack.enter_context(dest.open('xb'))
        for route in iter(lambda: fs[0].read(CHUNK), b''):
            for k in route:
                if not 1 <= k <= 6:
                    raise ValueError('Invalid route')
                line = fs[k].readline(CHUNK)
                if not line:
                    raise ValueError('Missing stream record')
                if k == 6:
                    m = TEMPLATE.fullmatch(line)
                    if not m:
                        raise ValueError('Invalid ID template')
                    prefix, kind, suffix = m.groups()
                    key = (prefix, kind)
                    v = previous.get(key, 0) + getint(fs[7])
                    if not 0 <= v < 10**19:
                        raise ValueError('Invalid ID value')
                    previous[key] = v
                    line = prefix + str(v).encode('ascii') + suffix
                total += len(line)
                if total > expected_size:
                    raise ValueError('Restoration exceeds declared source size')
                h.update(line); out.write(line)
        if any(f.read(1) for f in fs[1:]):
            raise ValueError('Unused stream data')
    if total != expected_size or h.hexdigest() != expected_hash:
        raise ValueError('SHA-256 or size mismatch')


def run(args, cwd):
    print('Running:', ' '.join(map(str, args)), flush=True)
    subprocess.run([str(a) for a in args], cwd=cwd, check=True)


def paq_pack(paq, level, raw):
    run([paq, '-' + str(level), raw.name], raw.parent)
    files = [p for p in raw.parent.glob(raw.name + '.paq8px*') if EXTENSION.fullmatch(p.name[len(raw.name):])]
    if len(files) != 1:
        raise RuntimeError('Expected one PAQ8PX archive; check local PAQ CLI version')
    return files[0]


def xz_pack(raw, target):
    with raw.open('rb') as a, lzma.open(target, 'xb', preset=6) as b:
        shutil.copyfileobj(a, b, CHUNK)


def copy_exact(src, dst, length):
    while length:
        data = src.read(min(CHUNK, length))
        if not data:
            raise ValueError('Truncated archive')
        dst.write(data); length -= len(data)


def pack(src, archive, paq=None, level=6):
    src = src.resolve(); archive = archive.resolve()
    if archive.exists():
        raise FileExistsError(archive)
    n = src.stat().st_size; digest = sha(src)
    with tempfile.TemporaryDirectory(prefix='pack-', dir=archive.parent) as tmp:
        d = Path(tmp); counts = split(src, d); entries = []; paths = []
        for name in NAMES:
            raw = d / name
            if paq and name == 'body' and raw.stat().st_size:
                enc = paq_pack(paq, level, raw); codec = 'paq'; suffix = enc.name[len(name):]
            else:
                enc = d / (name + '.xz'); xz_pack(raw, enc); codec = 'xz'; suffix = '.xz'
            entries.append({'name': name, 'codec': codec, 'suffix': suffix, 'bytes': enc.stat().st_size, 'raw_bytes': raw.stat().st_size})
            paths.append(enc)
        header = json.dumps({'size': n, 'sha256': digest, 'streams': entries}, separators=(',', ':')).encode('ascii')
        staging = d / 'archive.tmp'
        with staging.open('xb') as out:
            out.write(MAGIC + struct.pack('<I', len(header)) + header)
            for p in paths:
                with p.open('rb') as f: shutil.copyfileobj(f, out, CHUNK)
        if sha(src) != digest:
            raise RuntimeError('Source changed while encoding')
        # No replacement of an existing target.
        with staging.open('rb') as f, archive.open('xb') as out:
            shutil.copyfileobj(f, out, CHUNK)
    return counts


def unpack(archive, dest, paq=None):
    archive = archive.resolve(); dest = dest.resolve()
    if dest.exists(): raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(prefix='unpack-', dir=dest.parent) as tmp, archive.open('rb') as f:
        d = Path(tmp)
        if f.read(len(MAGIC)) != MAGIC: raise ValueError('Not a BRAPX90 archive')
        hlen = struct.unpack('<I', f.read(4))[0]
        if not 0 < hlen <= 65536: raise ValueError('Invalid header length')
        header = json.loads(f.read(hlen)); entries = header['streams']; n = header['size']
        if type(n) is not int or n < 0 or [e['name'] for e in entries] != list(NAMES): raise ValueError('Invalid stream table')
        if not re.fullmatch('[0-9a-f]{64}', header['sha256']): raise ValueError('Invalid hash')
        for e in entries:
            if type(e['bytes']) is not int or type(e['raw_bytes']) is not int or not 0 <= e['raw_bytes'] <= n or not 0 <= e['bytes'] <= archive.stat().st_size:
                raise ValueError('Invalid stream size')
        if sum(e['bytes'] for e in entries) != archive.stat().st_size - f.tell(): raise ValueError('Archive size mismatch')
        for e in entries:
            name = e['name']; codec = e['codec']; suffix = e['suffix']; raw = d / name
            if codec == 'xz' and suffix == '.xz': pass
            elif codec == 'paq' and name == 'body' and EXTENSION.fullmatch(suffix) and paq: pass
            else: raise ValueError('Unsupported codec or missing matching PAQ executable')
            enc = d / (name + suffix)
            with enc.open('xb') as out: copy_exact(f, out, e['bytes'])
            if codec == 'paq':
                run([paq, '-d', enc.name], d)
            else:
                with lzma.open(enc, 'rb') as a, raw.open('xb') as b:
                    copy_exact(a, b, e['raw_bytes'])
                    if a.read(1): raise ValueError('Decoded stream too long')
            if raw.stat().st_size != e['raw_bytes']: raise ValueError('Decoded stream size mismatch')
        stage = d / 'restored.tmp'; join(d, stage, n, header['sha256'])
        with stage.open('rb') as a, dest.open('xb') as b: shutil.copyfileobj(a, b, CHUNK)


def selftest(paq=None, level=1):
    rng = random.Random(90)
    examples = [b'', bytes(range(256)), b'<id>0007</id>\n<id>42</id>\n<id>7</id>\n  <parentid>9223372036854775807</parentid>\r\n',
                b'<title>Example</title>\r\n<timestamp>2026-12-12</timestamp>\n<text>Mixed bytes \x00\xff</text>\n<id>9</id>',
                b'<id>10</id>\n'+b'x'*(CHUNK+7)+b'\n<id>5</id>\n'+rng.randbytes(12000),
                b'\n'.join([b'  <id>'+str(i).encode()+b'</id>\r' for i in range(2000)])]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        for i, data in enumerate(examples):
            src = d/f'source{i}'; arc = d/f'archive{i}'; out = d/f'out{i}'
            src.write_bytes(data); pack(src, arc); unpack(arc, out)
            assert out.read_bytes() == data
        bad = d/'bad'; bad.write_bytes(arc.read_bytes()[:-1])
        try: unpack(bad, d/'bad-output')
        except (ValueError, EOFError, lzma.LZMAError): pass
        else: raise AssertionError('Accepted truncated archive')
        if paq:
            src = d/'paq-input'; src.write_bytes(examples[3]*80)
            arc = d/'paq-archive'; out = d/'paq-out'; pack(src,arc,paq,level); unpack(arc,out,paq)
            assert src.read_bytes() == out.read_bytes()
    print('PASS: exact reconstruction, boundary cases and truncated archive rejection.', flush=True)


def benchmark(src, result, paq, level, full=False, sample_mib=1):
    result.mkdir(parents=False, exist_ok=False)
    source_hash = sha(src); original_n = src.stat().st_size
    expected = '159b85351e5f76e60cbe32e04c677847a9ecba3adc79addab6f4c6c7aa3744bc'
    if original_n != 1_000_000_000 or source_hash != expected:
        raise ValueError('Input is not the previously verified 1,000,000,000-byte enwik9 file')
    offsets = [0] if full else [0, 173_000_000, 789_000_000]
    size = original_n if full else sample_mib * CHUNK
    if not full and size > 100_000_000: raise ValueError('Sample size too large for disjoint fixed windows')
    results = []
    for off in offsets:
        d = result / str(off); d.mkdir(); sample = d/'input.bin'
        with src.open('rb') as f, sample.open('xb') as out:
            f.seek(off); copy_exact(f, out, size)
        digest = sha(sample); n = sample.stat().st_size
        # Raw PAQ control. The copied sample is the only input PAQ touches.
        t = time.perf_counter(); rawarc = paq_pack(paq,level,sample); rawsec = time.perf_counter()-t
        control = d/'control-restore'; control.mkdir(); copied = control/rawarc.name; shutil.copyfile(rawarc,copied)
        t = time.perf_counter(); run([paq,'-d',copied.name],control); rawdec = time.perf_counter()-t
        if sha(control/sample.name) != digest: raise RuntimeError('Raw PAQ verification failed')
        # New BRMO structural codec, all stream bytes counted in its archive.
        archive = d/'apex90.brapx'; restored = d/'restored.bin'
        t = time.perf_counter(); counts = pack(sample,archive,paq,level); encsec = time.perf_counter()-t
        t = time.perf_counter(); unpack(archive,restored,paq); decsec = time.perf_counter()-t
        if sha(restored) != digest: raise RuntimeError('BRMO verification failed')
        for label, p, enc, dec in [('raw-paq', rawarc, rawsec, rawdec), ('apex90', archive, encsec, decsec)]:
            b = p.stat().st_size
            row = {'offset':off,'original_bytes':n,'method':label,'archive_bytes':b,'reduction_percent':100*(1-b/n),'bits_per_byte':8*b/n,'compress_seconds':enc,'restore_seconds':dec,'sha256':digest,'exact':True,'level':level,'full_enwik9':full,'archive_plus_decoder_files_estimate':b+paq.stat().st_size+(Path(__file__).stat().st_size if label=='apex90' else 0)}
            results.append(row); print(json.dumps(row),flush=True)
        print('Stream record counts:',dict(zip(NAMES,counts)),flush=True)
        print('APEX90 byte improvement versus raw PAQ:',rawarc.stat().st_size-archive.stat().st_size,flush=True)
        (result/'results.json').write_text(json.dumps({'source_sha256':source_hash,'paq_sha256':sha(paq),'results':results,'note':'Archive bytes are measured. Decoder-file estimate counts the PAQ binary and, for Apex90, this module; excludes Python runtime and other dependencies. Not an official contest score. RAM and official runtime not certified.'},indent=2),encoding='utf-8')
    print('Report:',result/'results.json',flush=True)


def main():
    p = argparse.ArgumentParser(); sub = p.add_subparsers(dest='cmd',required=True)
    for cmd in ('pack','unpack','benchmark','selftest'):
        a = sub.add_parser(cmd); a.add_argument('--paq',type=Path); a.add_argument('--level',type=int,choices=range(1,11),default=6 if cmd!='selftest' else 1)
        if cmd != 'selftest': a.add_argument('source',type=Path); a.add_argument('output',type=Path)
        if cmd == 'benchmark': a.add_argument('--full',action='store_true'); a.add_argument('--sample-mib',type=int,default=1)
    a=p.parse_args(); paq=a.paq.resolve() if a.paq else None
    if paq and not paq.is_file(): p.error('PAQ binary not found')
    if a.cmd=='pack': pack(a.source,a.output,paq,a.level)
    elif a.cmd=='unpack': unpack(a.source,a.output,paq)
    elif a.cmd=='selftest': selftest(paq,a.level)
    else:
        if not paq or not 1 <= a.sample_mib <= 95: p.error('benchmark needs --paq and valid --sample-mib')
        benchmark(a.source.resolve(),a.output.resolve(),paq,a.level,a.full,a.sample_mib)

if __name__=='__main__': main()
'@
[IO.File]::WriteAllText($Module, $PythonCode, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Workspace: $Project" -ForegroundColor Cyan
Write-Host "Original source (read-only): $SourcePath"
Write-Host "Reference PAQ SHA256: $((Get-FileHash -LiteralPath $Paq -Algorithm SHA256).Hash)"
Set-Location -LiteralPath $Project
if (Test-Path -LiteralPath 'tests' -PathType Container) {
    & py -3 -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Original BRMO regression tests failed.' }
}
& py -3 -m brmo_extreme.apex90 selftest --paq $Paq --level 1
if ($LASTEXITCODE -ne 0) { throw 'Apex90 self-test failed. Do not proceed to corpus benchmarking.' }
if (-not $CorpusPath) {
    $CorpusPath = @(
        "$HOME\Documents\Codex\2026-12-08\develop-brmo-flash-v0-1-for\work\enwik9-input\enwik9\enwik9",
        'E:\Datasets\enwik9'
    ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
}
if ($CorpusPath) { $CorpusPath = (Resolve-Path -LiteralPath $CorpusPath).Path }
[ordered]@{ project=$Project; source=$SourcePath; corpus=$CorpusPath; paq=$Paq; level=$Level } |
    ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Project 'run-config.json') -Encoding UTF8
if ($SkipBenchmark) { Write-Host 'Self-tests complete. Benchmark skipped.'; return }
if (-not $CorpusPath) { throw 'Workspace created and tested. Dataset not found. Supply -CorpusPath with the exact full enwik9 file or run the benchmark directly in this workspace.' }
$Run = Join-Path $Project 'benchmark-first'
$BenchArgs = @('-3','-m','brmo_extreme.apex90','benchmark',$CorpusPath,$Run,'--paq',$Paq,'--level',"$Level",'--sample-mib',"$SampleMiB")
if ($Full) { $BenchArgs += '--full' }
& py @BenchArgs
if ($LASTEXITCODE -ne 0) { throw 'Benchmark failed; inspect output. No verified result claimed.' }
$Report = Get-Content -LiteralPath (Join-Path $Run 'results.json') -Raw | ConvertFrom-Json
$Report.results | Format-Table offset,method,archive_bytes,reduction_percent,exact,compress_seconds,restore_seconds -AutoSize
Write-Host "Evidence: $Run\results.json" -ForegroundColor Green
Write-Host 'Original G: project and F: project were not modified. No Hutter Prize result is claimed.'

