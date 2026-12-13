"""Create a deterministic, synthetic XML-like fixture; never overwrite a file."""
import argparse
import random
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('output',type=Path)
p.add_argument('--rows',type=int,default=12000)
a=p.parse_args()
if not 1 <= a.rows <= 500000: p.error('rows must be 1..500000')
rng=random.Random(926)
subjects=('memory','storage','compression','robotics','intelligence','architecture','optimization','verification')
verbs=('evaluates','compares','demonstrates','measures','improves','preserves')
with a.output.open('xb') as f:
    f.write(b'<dataset synthetic="true">\n')
    for i in range(a.rows):
        subject=rng.choice(subjects); verb=rng.choice(verbs); target=rng.choice(subjects)
        line=f'<record id="{i}"><title>{subject} research</title><text>The experimental {subject} controller {verb} {target} using measured results and verified reconstruction. Trial {rng.randrange(1000000)}.</text></record>\n'
        f.write(line.encode('ascii'))
    f.write(b'</dataset>\n')
print(f'{a.output}: {a.output.stat().st_size:,} bytes; synthetic, not enwik9')
