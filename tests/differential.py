"""Compare port state to the original S3E guest in Unicorn. Requires Unicorn 2.1.4 and Node.
Usage: python3 tests/differential.py /path/to/PES2011.s3e
"""
import hashlib
import json
import lzma
from pathlib import Path
import random
import struct
import subprocess
import sys

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn import arm_const as arm

BASE, STACK = 0x4A000000, 0x08000000
ENTRY, FIRST, CHECKPOINT, MALLOC = (BASE + x for x in (0x1D2A20, 0x50, 0x1D28F0, 0x4C))
REGS = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(13)] + [
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC,
    arm.UC_ARM_REG_CPSR, arm.UC_ARM_REG_FPSCR,
]

def load_image(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e':
        raise ValueError('Unexpected PES2011.s3e revision; see README.md')
    data = lzma.decompress(raw, format=lzma.FORMAT_ALONE)
    image_off, image_size, image_span = struct.unpack_from('<III', data, 0x14)
    if data[:4] != b'XE3U' or (image_off, image_size, image_span) != (0x22F5C, 0x2106A8, 0x228DBC):
        raise ValueError('Unexpected XE3U image layout')
    names = data[0x50BA:].split(b'\x00', 232)
    assert names[0x50 // 4] == b's3eMemorySetUserMemMgr'
    assert names[0x4C // 4] == b's3eMallocBase'
    return data[image_off:image_off + image_size]


def reference(image, rng, sp, show_next=False):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(BASE, 0x230000)
    uc.mem_write(BASE, image)
    uc.mem_map(STACK, 0x20000)
    uc.reg_write(arm.UC_ARM_REG_C1_C0_2, 0x00F00000)
    uc.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)
    initial = [rng.getrandbits(32) for _ in range(13)] + [sp, rng.getrandbits(32), ENTRY,
               0x1D3 | (rng.getrandbits(32) & 0xF80F0000), 0]
    for r, v in zip(REGS, initial):
        uc.reg_write(r, v)
    seed = rng.randbytes(12)
    uc.mem_write(BASE + 0x20F774, seed)
    stop_at = FIRST
    before_count, after_count, import_count = 0, 0, 0
    def hook(emu, addr, size, _):
        nonlocal before_count, after_count, import_count
        if addr == stop_at:
            emu.emu_stop()
            return
        assert not (BASE <= addr < BASE + 232 * 4), f'unexpected import at {addr:#x}'
        if stop_at == FIRST:
            before_count += 1
        elif stop_at == CHECKPOINT:
            after_count += 1
        else:
            import_count += 1
    uc.hook_add(UC_HOOK_CODE, hook)
    stack_start = max(STACK, sp - 48)
    def snapshot():
        return {'regs': [uc.reg_read(r) for r in REGS], 'memory': [
            (0x230000 + stack_start - STACK, uc.mem_read(stack_start, sp - stack_start).hex()),
            (0x20D760, uc.mem_read(BASE + 0x20D760, 12).hex()),
            (0x20F768, uc.mem_read(BASE + 0x20F768, 24).hex()),
        ]}
    uc.emu_start(ENTRY, 0, count=200)
    before = snapshot()
    assert before['regs'][15] == FIRST and before_count == 20
    desc = bytes(uc.mem_read(before['regs'][0], 12))
    assert struct.unpack('<III', desc) == (0x4A193CA5, 0x4A193D6D, 0x4A193871)
    if not show_next:
        # No callbacks are invoked in the continuation. Verify registration is
        # a copy of the actual descriptor, not hard-coded callback addresses.
        desc = rng.randbytes(12)
        uc.mem_write(before['regs'][0], desc)
    callbacks = struct.unpack('<III', desc)
    stop_at = CHECKPOINT
    uc.reg_write(arm.UC_ARM_REG_R0, 0)  # ignored by the next guest instruction
    uc.emu_start(uc.reg_read(arm.UC_ARM_REG_LR), 0, count=200)
    after = snapshot()
    assert after['regs'][15] == CHECKPOINT and after_count == 38, (hex(after['regs'][15]), after_count)
    if show_next:
        # Seed was deliberately different for testing the copy; the guest has
        # restored the original default table before the constructor is called.
        stop_at = MALLOC
        uc.emu_start(CHECKPOINT, 0, count=20000)
        assert uc.reg_read(arm.UC_ARM_REG_PC) == MALLOC
        assert after_count + import_count == 1485, (after_count, import_count)
        print('ARM reference only: next Airplay call s3eMallocBase (0x4a00004c) after 1,485 instructions', flush=True)
    return dict(initial=initial, before=before, after=after, table_seed=seed.hex(),
                descriptor=desc.hex(), callbacks=callbacks)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    image = load_image(Path(sys.argv[1]))
    rng = random.Random(2011)
    stacks = [0x0801F000, STACK + 0x28, STACK + 0x2C, STACK + 0x20000, STACK + 0x1FFFC]
    stacks += [STACK + 4 * rng.randrange(12, 0x8000) for _ in range(128 - len(stacks))]
    cases = [reference(image, rng, sp, show_next=i == 0) for i, sp in enumerate(stacks)]
    subprocess.run(['node', str(Path(__file__).with_name('compare.mjs'))],
                   input=json.dumps(cases).encode(), check=True)

if __name__ == '__main__':
    main()
