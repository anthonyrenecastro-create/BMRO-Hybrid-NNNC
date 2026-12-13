"""Experimental structural routing: native hybrid body, XZ metadata, ZIP_STORED framing.
This is a local trusted-input experiment, not a hardened archive parser or contest package.
"""
import argparse,hashlib,json,lzma,os,shutil,subprocess,tempfile,zipfile
from pathlib import Path
from codec import NAMES,split,join,sha
ROOT=Path(__file__).resolve().parents[1]
EXE=ROOT/'native'/('apex90-native.exe' if os.name=='nt' else 'apex90-native')
LIMIT=1000000000

def pack(source,dest,weights):
    n=source.stat().st_size
    if n>LIMIT or dest.exists():raise ValueError('size limit or output exists')
    with tempfile.TemporaryDirectory() as t:
        d=Path(t);split(source,d);manifest={'size':n,'sha256':sha(source),'format':'BHS1','streams':{}}
        for name in NAMES:
            raw=d/name;enc=d/(name+'.enc');manifest['streams'][name]={'size':raw.stat().st_size,'sha256':sha(raw)}
            if name=='body':subprocess.run([str(EXE),'compress',str(raw),str(enc),'--model','hybrid','--match','--weights',str(weights)],check=True)
            else:
                with raw.open('rb') as f,lzma.open(enc,'wb',preset=6) as z:shutil.copyfileobj(f,z,1<<20)
        with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_STORED) as z:
            z.writestr('manifest.json',json.dumps(manifest,separators=(',',':')))
            for name in NAMES:z.write(d/(name+'.enc'),name+'.enc')

def unpack(source,dest):
    if dest.exists():raise FileExistsError(dest)
    with tempfile.TemporaryDirectory() as t,zipfile.ZipFile(source) as z:
        d=Path(t);expected={'manifest.json',*(n+'.enc' for n in NAMES)}
        if len(z.namelist())!=len(expected) or set(z.namelist())!=expected:raise ValueError('unexpected entries')
        if z.getinfo('manifest.json').file_size>10000:raise ValueError('manifest too large')
        m=json.loads(z.read('manifest.json'))
        if m['format']!='BHS1' or not 0<=m['size']<=LIMIT:raise ValueError('invalid manifest')
        for name in NAMES:
            enc=d/(name+'.enc');raw=d/name;meta=m['streams'][name];n=meta['size']
            if not 0<=n<=LIMIT or z.getinfo(name+'.enc').file_size>LIMIT+10000000:raise ValueError('stream size cap')
            with z.open(name+'.enc') as f,enc.open('xb') as o:shutil.copyfileobj(f,o,1<<20)
            if name=='body':subprocess.run([str(EXE),'decompress',str(enc),str(raw),'--max-original',str(n)],check=True)
            else:
                with lzma.open(enc,'rb') as f,raw.open('xb') as o:
                    left=n
                    while left:
                        b=f.read(min(1<<20,left))
                        if not b:raise ValueError('truncated stream')
                        o.write(b);left-=len(b)
                    if f.read(1):raise ValueError('stream exceeds declared length')
            if raw.stat().st_size!=n or sha(raw)!=meta['sha256']:raise ValueError('stream integrity failure')
        # Stage reconstruction on destination volume; publish only after hash verification.
        with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
            out=Path(stage)/'verified';join(d,out,m['size'],m['sha256'])
            with out.open('rb') as f,dest.open('xb') as o:shutil.copyfileobj(f,o,1<<20)

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('pack');a.add_argument('source',type=Path);a.add_argument('dest',type=Path);a.add_argument('--weights',required=True,type=Path)
    a=s.add_parser('unpack');a.add_argument('source',type=Path);a.add_argument('dest',type=Path)
    a=p.parse_args()
    if a.cmd=='pack':pack(a.source.resolve(),a.dest.resolve(),a.weights.resolve())
    else:unpack(a.source.resolve(),a.dest.resolve())
if __name__=='__main__':main()
