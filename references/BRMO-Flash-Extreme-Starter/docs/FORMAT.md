# BRMX v1 binary format

All integers are unsigned little-endian. A file consists of a header, a sequence of blocks, and one footer. No external tables are required.

| Part | Layout |
|---|---|
| Header | 8-byte magic `BRMX\x01\x00\r\n`, uint32 block size, uint64 original length |
| Block | uint8 codec ID, uint32 original length, uint32 transformed length, uint32 payload length, 32-byte SHA-256 of original block, payload |
| Footer | ASCII `END!`, 32-byte SHA-256 of complete original stream |

Codec IDs: 0 raw, 1 zlib DEFLATE, 2 bzip2, 3 XZ/LZMA2, 4 reversible word dictionary followed by XZ/LZMA2. Blocks are independent, no references. Block size 1–64 MiB. Every original block length must be exactly min(block size, remaining declared bytes). Payload length is nonzero and no larger than original block length. For codecs other than 4, transformed length equals original length.

Dictionary transform: uint16 count (0–4096), then each entry as uint8 length (4–32) and ASCII word bytes, followed by the transformed input stream. Literal 0xFF is encoded as FF 00 00. A dictionary reference is FF followed by a uint16 index from 1 to count. All other bytes are literal. The table is internal to the compressed payload. The decoder rejects invalid tokens, oversized output, duplicate entries, trailing archive data and checksum mismatch.

`HEADER` is 20 bytes, each block header is 45 bytes, footer is 36 bytes. This integrity and block-independence overhead is part of total archive size. The decoder needs the format version, not access to the original input or encoder parameters. Future codec IDs or changes must be versioned and retain a compatibility test for v1. No filename is embedded and no arbitrary paths are restored.
