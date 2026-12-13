from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path
from . import __version__, archive, benchmark


def hash_arg(value):
    if not re.fullmatch(r'[a-fA-F0-9]{64}',value):
        raise argparse.ArgumentTypeError('Expected a 64-character hexadecimal SHA256')
    return value.lower()


def main():
    p=argparse.ArgumentParser(description='BRMO Flash Extreme experimental compression research starter')
    p.add_argument('--version',action='version',version=__version__)
    sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('pack',help='Encode a single file into a new archive')
    q.add_argument('source',type=Path); q.add_argument('archive',type=Path)
    q.add_argument('--profile',choices=archive.PROFILES,default='extreme')
    q.add_argument('--block-mib',type=int,default=16)
    for name in ('unpack','verify'):
        q=sub.add_parser(name,help='Restore a new file' if name=='unpack' else 'Decode and validate without writing output')
        q.add_argument('archive',type=Path)
        if name=='unpack': q.add_argument('output',type=Path)
        q.add_argument('--expected-sha256',type=hash_arg)
    q=sub.add_parser('hash',help='Compute SHA256 of a source file')
    q.add_argument('source',type=Path)
    q=sub.add_parser('benchmark',help='Compare codecs and record exact reconstruction')
    q.add_argument('source',type=Path); q.add_argument('run_dir',type=Path)
    q.add_argument('--methods',default='zip,xz,extreme',help='Comma-separated zip,xz,deflate,lzma,dictionary,extreme')
    q.add_argument('--rounds',type=int,default=1); q.add_argument('--block-mib',type=int,default=16)
    q.add_argument('--expected-sha256',type=hash_arg); q.add_argument('--restore-dir',type=Path)
    a=p.parse_args()
    try:
        if a.command=='pack': result=archive.pack(a.source,a.archive,profile=a.profile,block_mib=a.block_mib)
        elif a.command in ('unpack','verify'): result=archive.restore(a.archive,getattr(a,'output',None),expected_sha256=a.expected_sha256)
        elif a.command=='hash': result={'sha256':archive.sha256_file(a.source)}
        else: result=benchmark.benchmark(a.source,a.run_dir,methods=tuple(m.strip() for m in a.methods.split(',')),
                  rounds=a.rounds,block_mib=a.block_mib,expected_sha256=a.expected_sha256,restore_dir=a.restore_dir)
    except (OSError, ValueError, RuntimeError, EOFError, archive.lzma.LZMAError, archive.zlib.error, benchmark.zipfile.BadZipFile) as e:
        print(f'ERROR: {e}',file=sys.stderr); return 1
    print(json.dumps(result,indent=2)); return 0

if __name__=='__main__':
    raise SystemExit(main())
