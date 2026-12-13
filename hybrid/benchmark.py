"""Sequential native benchmark. Every successful result is independently hash checked."""
import argparse,csv,hashlib,json,lzma,os,shutil,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('run',type=Path);p.add_argument('--weights',type=Path,required=True);p.add_argument('--bytes',type=int);p.add_argument('--offset',type=int,default=0);p.add_argument('--expected-sha256');p.add_argument('--xz',action='store_true');a=p.parse_args()
    a.source=a.source.resolve();a.weights=a.weights.resolve();size=a.source.stat().st_size
    if a.expected_sha256 and sha(a.source)!=a.expected_sha256.lower():p.error('source hash mismatch')
    n=a.bytes if a.bytes is not None else size-a.offset
    if not 0<n<=1000000000 or a.offset<0 or a.offset+n>size:p.error('invalid range')
    a.run.mkdir(parents=True,exist_ok=False);run=a.run.resolve();source=run/'sample.bin'
    with a.source.open('rb') as f,source.open('xb') as o:
        f.seek(a.offset);left=n
        while left:
            b=f.read(min(left,1<<20));o.write(b);left-=len(b)
            if not b:raise EOFError('source changed')
    expected=sha(source);exe=ROOT/'native'/('apex90-native.exe' if os.name=='nt' else 'apex90-native');results=[]
    (run/'environment.json').write_text(json.dumps({'source':str(a.source),'sample_sha256':expected,'offset':a.offset,'bytes':n,'model_sha256':sha(a.weights),'exe_sha256':sha(exe),'native_limit_bytes':9000000000,'native_cpu_count':1},indent=2))
    for name,opts in [('order3',['--model','order3','--no-match']),('mixed3-match',['--model','mixed3','--match']),('hybrid-match',['--model','hybrid','--match','--weights',str(a.weights)])]+([('xz-9',None)] if a.xz else []):
        dest=run/(name+'.apx');out=run/(name+'.restored');t=time.monotonic()
        if opts is None:
            with source.open('rb') as f,lzma.open(dest,'wb',preset=9) as z:shutil.copyfileobj(f,z,1<<20)
        else:subprocess.run([str(exe),'compress',str(source),str(dest),*opts],check=True)
        enc=time.monotonic()-t;t=time.monotonic()
        if opts is None:
            with lzma.open(dest,'rb') as z,out.open('xb') as f:shutil.copyfileobj(z,f,1<<20)
        else:subprocess.run([str(exe),'decompress',str(dest),str(out),'--max-original',str(n)],check=True)
        dec=time.monotonic()-t
        if out.stat().st_size!=n or sha(out)!=expected:raise RuntimeError('hash mismatch: '+name)
        b=dest.stat().st_size;score=None if opts is None else b+exe.stat().st_size+(a.weights.stat().st_size if name.startswith('hybrid') else 0)
        row=dict(model=name,original_bytes=n,archive_bytes=b,bpb=8*b/n,reduction_percent=100*(1-b/n),compress_seconds=enc,decompress_seconds=dec,exact=True,sha256=expected,estimated_native_package_bytes=score)
        results.append(row);print(json.dumps(row),flush=True)
        with (run/'results.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=row.keys());w.writeheader();w.writerows(results)
        out.unlink() # verified disposable copy only
if __name__=='__main__':main()
