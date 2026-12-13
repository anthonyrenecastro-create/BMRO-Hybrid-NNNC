"""Offline training only. Export fixed-layout INT8 model for native inference.
Training uses approximate QAT; integer inference, not training loss, is decisive.
No EVIE dependency. Supply a separate training corpus and document its provenance.
"""
import argparse, hashlib, json, mmap, math, random
from pathlib import Path

def main():
    p=argparse.ArgumentParser(); p.add_argument('corpus',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--steps',type=int,default=2000);p.add_argument('--batch',type=int,default=256)
    p.add_argument('--stride',type=int,choices=range(1,65),default=4);p.add_argument('--gate',type=int,choices=range(101),default=85)
    p.add_argument('--seed',type=int,default=20261212);a=p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():p.error('output exists')
    if a.steps<1 or a.batch<1 or a.corpus.stat().st_size<9:p.error('invalid training input')
    import torch
    from torch import nn
    torch.set_num_threads(1);torch.manual_seed(a.seed); rng=random.Random(a.seed)
    def q(x):
        z=(x*32).round().clamp(-127,127)/32
        return x+(z-x).detach()
    def clamp(x):return x.clamp(-127/32,127/32)
    class Model(nn.Module):
        def __init__(self):
            super().__init__(); self.q=nn.Parameter(torch.randn(257,16)*.15);self.k=nn.Parameter(torch.randn(257,16)*.15);self.v=nn.Parameter(torch.randn(257,16)*.15)
            self.f1=nn.Parameter(torch.randn(16,16)*.12);self.f2=nn.Parameter(torch.randn(16,16)*.12);self.o=nn.Parameter(torch.randn(256,16)*.12);self.b=nn.Parameter(torch.zeros(256))
        def forward(self,t):
            query=q(self.q)[t[:,-1]];keys=q(self.k)[t];vals=q(self.v)[t]
            att=((query[:,None,:]*keys).sum(-1)*math.log(2)/4).softmax(-1)
            x=clamp(query+(att[:,:,None]*vals).sum(1));h=clamp(x@q(self.f1).T).relu();y=clamp(x+h@q(self.f2).T)
            return (y@q(self.o).T+q(self.b))*math.log(2)
    m=Model(); opt=torch.optim.AdamW(m.parameters(),lr=.008)
    with a.corpus.open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for step in range(a.steps):
            starts=[rng.randrange(len(mm)-8) for _ in range(a.batch)]
            t=torch.tensor([list(mm[i:i+8]) for i in starts],dtype=torch.long);y=torch.tensor([mm[i+8] for i in starts],dtype=torch.long)
            loss=nn.functional.cross_entropy(m(t),y);opt.zero_grad();loss.backward();opt.step()
            if step%100==0 or step+1==a.steps:print(f'step={step+1} training_bpb={loss.item()/math.log(2):.4f}',flush=True)
    weights=b''.join(bytes((int(x)&255 for x in (v.detach()*32).round().clamp(-127,127).flatten().tolist())) for v in (m.q,m.k,m.v,m.f1,m.f2,m.o,m.b))
    blob=b'BHT1'+bytes([a.stride,a.gate])+weights
    with a.output.open('xb') as f:f.write(blob)
    digest=hashlib.sha256()
    with a.corpus.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):digest.update(block)
    manifest={'corpus':str(a.corpus),'corpus_bytes':a.corpus.stat().st_size,'corpus_sha256':digest.hexdigest(),'weights_bytes':len(blob),'weights_sha256':hashlib.sha256(blob).hexdigest(),'parameters':len(weights),'steps':a.steps,'batch':a.batch,'seed':a.seed,'stride':a.stride,'gate':a.gate,'training_loss_bpb':loss.item()/math.log(2),'warning':'Approximate QAT training loss is not native coding performance; verify held-out data.'}
    a.output.with_suffix('.json').write_text(json.dumps(manifest,indent=2)+'\n');print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
