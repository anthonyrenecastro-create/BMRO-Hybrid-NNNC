import hashlib
import os
import random
import struct
import tempfile
import unittest
from pathlib import Path
from brmo_extreme import archive, transform, benchmark


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def roundtrip(self, data, profile):
        src=self.root/'source'; dest=self.root/'archive'; restored=self.root/'restored'
        src.write_bytes(data)
        stats=archive.pack(src,dest,profile=profile,block_mib=1)
        self.assertEqual(stats['archive_bytes'],dest.stat().st_size)
        self.assertEqual(stats['sha256'],hashlib.sha256(data).hexdigest())
        self.assertTrue(archive.restore(dest,expected_sha256=stats['sha256'])['verified'])
        archive.restore(dest,restored,expected_sha256=stats['sha256'])
        self.assertEqual(restored.read_bytes(),data)
        dest.unlink(); restored.unlink()

    def test_empty(self): self.roundtrip(b'', 'extreme')
    def test_binary(self): self.roundtrip(random.Random(3).randbytes(12000), 'extreme')
    def test_repeated_text(self): self.roundtrip((b'<article>compression optimization architecture</article>\n'*3000),'extreme')
    def test_dictionary(self): self.roundtrip((b'compression optimization architecture \xff\n'*3000),'dictionary')
    def test_lzma(self): self.roundtrip(b'abcdefghi'*10000,'lzma')
    def test_deflate(self): self.roundtrip(b'abcdefghi'*10000,'deflate')
    def test_unicode(self): self.roundtrip(('hello \u00e1\u6f22\u5b57 \U0001f30d world\n'*200).encode(),'dictionary')
    def test_multiple_blocks(self): self.roundtrip(b'abc123'*200000,'deflate')

    def fixture(self):
        src=self.root/'src'; p=self.root/'archive'; src.write_bytes(b'repeated data'*10000)
        archive.pack(src,p,profile='deflate',block_mib=1); return src,p

    def test_existing_output(self):
        src,p=self.fixture(); saved=p.read_bytes()
        with self.assertRaises(FileExistsError): archive.pack(src,p)
        self.assertEqual(p.read_bytes(),saved)
        with self.assertRaises(FileExistsError): archive.restore(p,src)
        self.assertEqual(src.read_bytes(),b'repeated data'*10000)

    def test_truncated(self):
        _,p=self.fixture(); p.write_bytes(p.read_bytes()[:-4]); dest=self.root/'out'
        with self.assertRaises(ValueError): archive.restore(p,dest)
        self.assertFalse(dest.exists())

    def test_corruption(self):
        _,p=self.fixture(); b=bytearray(p.read_bytes()); b[-1]^=1; p.write_bytes(b)
        with self.assertRaises(ValueError): archive.restore(p)

    def test_trailing_bytes(self):
        _,p=self.fixture(); p.write_bytes(p.read_bytes()+b'junk')
        with self.assertRaises(ValueError): archive.restore(p)

    def test_wrong_source_hash(self):
        _,p=self.fixture(); dest=self.root/'out'
        with self.assertRaises(ValueError): archive.restore(p,dest,expected_sha256='0'*64)
        self.assertFalse(dest.exists())

    def test_block_size_validation(self):
        _,p=self.fixture(); b=bytearray(p.read_bytes()); struct.pack_into('<I',b,8,0); p.write_bytes(b)
        with self.assertRaises(ValueError): archive.restore(p)

    def test_length_validation(self):
        _,p=self.fixture(); b=bytearray(p.read_bytes()); struct.pack_into('<I',b,archive.HEADER.size+9,0xffffffff); p.write_bytes(b)
        with self.assertRaises(ValueError): archive.restore(p)

    def test_bounded_decompression(self):
        data=archive.zlib.compress(b'a'*100000)
        with self.assertRaises(ValueError): archive._decompress(1,data,10)

    def test_benchmark(self):
        src=self.root/'src'; src.write_bytes(b'<text>architecture memory compression</text>\n'*100)
        run=self.root/'run'; restore=self.root/'restore'
        result=benchmark.benchmark(src,run,methods=('zip','xz','extreme'),block_mib=1,restore_dir=restore)
        self.assertTrue(result['all_exact']); self.assertEqual(len(result['results']),3)
        self.assertTrue((run/'summary.json').exists()); self.assertEqual(len(list(restore.iterdir())),3)
        for p in restore.iterdir(): self.assertEqual(p.read_bytes(),src.read_bytes())

    def test_benchmark_wrong_hash(self):
        src=self.root/'src'; src.write_bytes(b'data'); run=self.root/'run'
        with self.assertRaises(ValueError): benchmark.benchmark(src,run,expected_sha256='0'*64)
        self.assertFalse(run.exists())


class TransformTests(unittest.TestCase):
    def test_escape_every_byte(self):
        raw=bytes(range(256))*100+b'\xff'*1000
        self.assertEqual(transform.decode(transform.encode(raw),len(raw)),raw)
    def test_random_roundtrips(self):
        rng=random.Random(17)
        for n in (0,1,2,3,10,1000,9000):
            raw=rng.randbytes(n); self.assertEqual(transform.decode(transform.encode(raw),n),raw)
    def test_invalid_token(self):
        with self.assertRaises(ValueError): transform.decode(b'\x00\x00\xff\x01\x00',1)
    def test_output_bound(self):
        with self.assertRaises(ValueError): transform.decode(b'\x00\x00abcdef',3)
    def test_truncated_token(self):
        with self.assertRaises(ValueError): transform.decode(b'\x00\x00\xff\x00',1)

if __name__=='__main__': unittest.main()
