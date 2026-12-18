"""Opt-in memory map for the pinned Airplay library, not an Android loader."""
from hashlib import sha256
import struct

LIB, LIB_SPAN, LIB_WASM = 0x01000000, 0x78000, 0x260000

def load_runtime(path):
    elf = path.read_bytes()
    if sha256(elf).hexdigest() != 'f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3':
        raise ValueError('unexpected libpes2011.so revision')
    image = bytearray(LIB_SPAN)
    image[:0x6729c] = elf[:0x6729c]
    image[0x6f29c:0x6f5b4] = elf[0x6729c:0x675b4]
    for offset, info in struct.iter_unpack('<II', elf[0x1fe0:0x9af0]):
        if info == 23:  # R_ARM_RELATIVE; other relocations are not resolved.
            value, = struct.unpack_from('<I', image, offset)
            struct.pack_into('<I', image, offset, LIB + value)
    return bytes(image)

def with_runtime_map(wat):
    """Add a region to $map without changing the default startup prototype."""
    marker = ' (func $map (param $a i32) (result i32)\n'
    if wat.count(marker) != 1:
        raise ValueError('unexpected $map signature')
    # $map is shared by word and byte ops; reserve the final three bytes to
    # prevent a word access from crossing the boundary (as for the stack).
    extra = f'''  (if (i32.lt_u (i32.sub (local.get $a) (i32.const {LIB:#x})) (i32.const {LIB_SPAN - 3:#x}))
   (then (return (i32.add (i32.const {LIB_WASM:#x}) (i32.sub (local.get $a) (i32.const {LIB:#x}))))))
'''
    return wat.replace(marker, marker + extra, 1)
