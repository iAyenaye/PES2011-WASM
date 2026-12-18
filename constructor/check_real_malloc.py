"""Compare the local native-Wasm allocator with the real ARM allocator offline."""
import argparse
from pathlib import Path

import wasmtime as w
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC

import airplay_reference as ar
from constructor_check import REGS, SREGS
from real_malloc import ENTRY, RETURN


def check(s3e, runtime, wasm):
    uc = ar.arm_instance(ar.load_image(s3e), ar.load_runtime(runtime))
    ar.boot(uc)
    store = w.Store()
    module = w.Module.from_file(store.engine, wasm)
    assert not module.imports
    ex = w.Instance(store, module, []).exports(store)
    mem = ex['memory']
    regs = lambda ids: ar.words(*(uc.reg_read(r) for r in ids))
    stack, heap = 0x230000, 0x300000
    lib = ar.LIB_WASM
    mem.write(store, uc.mem_read(ar.STACK, 0x20000), stack)
    mem.write(store, uc.mem_read(ar.HEAP, ar.HEAP_SPAN), heap)
    mem.write(store, uc.mem_read(ar.LIB + ar.LIB_GLOBALS + 0x14, 4), lib + ar.LIB_GLOBALS + 0x14)
    mem.write(store, regs(REGS), 0x250000)
    mem.write(store, regs(SREGS), 0x250080)
    for size in (0xa00, 0x10, 0x90, 0x2c, 0x18, 8, 0, 1, 3, 4):
        uc.reg_write(UC_ARM_REG_R0, size)
        uc.reg_write(UC_ARM_REG_LR, RETURN)
        mem.write(store, ar.words(size), 0x250000)
        mem.write(store, ar.words(RETURN), 0x250038)
        uc.emu_start(ENTRY | 1, RETURN, count=500)
        assert uc.reg_read(UC_ARM_REG_PC) == RETURN
        assert ex['run_real_malloc'](store) == RETURN
        assert mem.read(store, 0x250000, 0x250048) == regs(REGS), hex(size)
        assert mem.read(store, 0x250080, 0x250100) == regs(SREGS), hex(size)
        for offset, guest, span in [(stack, ar.STACK, 0x20000),
                                    (heap, ar.HEAP, ar.HEAP_SPAN),
                                    (lib, ar.LIB, ar.LIB_SPAN)]:
            assert mem.read(store, offset, offset + span) == uc.mem_read(guest, span), (hex(size), hex(guest))
    # A request too large for the seeded arena branches out of the lifted range.
    mem.write(store, ar.words(ar.HEAP_SPAN), 0x250000)
    try:
        ex['run_real_malloc'](store)
    except w.Trap:
        pass
    else:
        raise AssertionError('expected unlifted allocator exit to trap')
    print('PASS: ten consecutive allocations match ARM (CPU, VFP, stack, heap, library); unlifted exit traps')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('s3e', 'runtime', 'wasm'):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    check(args.s3e, args.runtime, args.wasm)
