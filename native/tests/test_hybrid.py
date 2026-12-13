import hashlib, os, random, subprocess, tempfile, unittest
from pathlib import Path
BIN=Path(os.environ.get('APEX90_NATIVE',Path(__file__).resolve().parents[1]/('apex90-native.exe' if os.name=='nt' else 'apex90-native')))
class HybridTest(unittest.TestCase):
    def test_hybrid_roundtrip_and_model_corruption(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);r=random.Random(12);w=d/'weights.bht';w.write_bytes(b'BHT1'+bytes([1,100])+bytes(r.randrange(256) for _ in range(3*257*16+2*16*16+256*16+256)))
            for match in ('--match','--no-match'):
                src=d/'src';src.write_bytes(b'<xml>abc abc</xml>\n'*600+bytes(r.randrange(256) for _ in range(4096))+b'abc '*1000)
                a=d/'a';b=d/'b';out=d/'out';bad=d/'bad'
                def run(*args):return subprocess.run([str(BIN),*map(str,args)],capture_output=True)
                for dst in (a,b):self.assertEqual(run('compress',src,dst,'--model','hybrid','--weights',w,match,'--block-size','1024').returncode,0)
                self.assertEqual(a.read_bytes(),b.read_bytes());w_saved=w.read_bytes();w.unlink()
                self.assertEqual(run('decompress',a,out).returncode,0);self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),hashlib.sha256(out.read_bytes()).digest())
                corrupted=bytearray(a.read_bytes());corrupted[80]^=1;bad.write_bytes(corrupted)
                self.assertNotEqual(run('decompress',bad,d/'badout').returncode,0);self.assertFalse((d/'badout').exists())
                self.assertNotEqual(run('compress',src,d/'missing','--model','hybrid').returncode,0)
                w.write_bytes(w_saved)
                for x in (a,b,out,bad):x.unlink()
