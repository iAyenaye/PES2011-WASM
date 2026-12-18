"""Verify and unpack a user-supplied original PES2011.s3e."""
import hashlib
import lzma
import struct

BASE, STACK = 0x4A000000, 0x08000000
ENTRY, FIRST, CHECKPOINT, MALLOC = (BASE + x for x in (0x1D2A20, 0x50, 0x1D28F0, 0x4C))

def load_image(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e':
        raise ValueError('Unexpected PES2011.s3e revision; see README.md')
    data = lzma.decompress(raw, format=lzma.FORMAT_ALONE)
    image_off, image_size, image_span = struct.unpack_from('<III', data, 0x14)
    if data[:4] != b'XE3U' or (image_off, image_size, image_span) != (0x22F5C, 0x2106A8, 0x228DBC):
        raise ValueError('Unexpected XE3U image layout')
    names = data[0x50BA:].split(b'\x00', 232)
    if (names[0x50 // 4], names[0x4C // 4]) != (b's3eMemorySetUserMemMgr', b's3eMallocBase'):
        raise ValueError('Unexpected import table')
    return data[image_off:image_off + image_size]

