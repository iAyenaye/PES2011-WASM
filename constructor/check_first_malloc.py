"""Offline Wasm/ARM comparison at the first malloc return."""
import argparse
from pathlib import Path
import wasmtime as w
import airplay_reference as ar
from constructor_check import REGS, SREGS
from first_malloc import build


def check(s3e, runtime, baseline):
    uc = ar.arm_instance(ar.load_image(s3e), ar.load_runtime(runtime))
    ar.boot(uc)
    store = w.Store()
    module = w.Module(store.engine, build(baseline))
    assert not module.imports
    ex = w.Instance(store, module, []).exports(store)
    mem = ex['memory']
    run = lambda name: ex[name](store)
    arm_regs = lambda regs: ar.words(*(uc.reg_read(r) for r in regs))

    def trap():
        try:
            run('return_first_malloc')
        except w.Trap:
            return
        raise AssertionError('expected invalid service call to trap')

    trap()
    mem.write(store, ar.words(ar.STACK + 0x1f000, 0, ar.ENTRY, 0x1d3), 0x250034)
    assert run('start') == ar.FIRST
    run('resume')
    assert run('run_constructor') == ar.MALLOC
    assert mem.read(store, 0x250000, 0x250048) == arm_regs(REGS)
    mem.write(store, ar.words(0xa01), 0x250000)
    trap()
    mem.write(store, ar.words(0xa00), 0x250000)
    ret = 0x4a139cf8
    uc.emu_start(ar.EXTERNALS[ar.MALLOC], ret, count=50000)
    assert uc.reg_read(REGS[15]) == ret
    assert run('return_first_malloc') == ret
    assert mem.read(store, 0x250000, 0x250048) == arm_regs(REGS)
    assert mem.read(store, 0x250080, 0x250100) == arm_regs(SREGS)
    assert mem.read(store, 0x230000, 0x250000) == uc.mem_read(ar.STACK, 0x20000)
    assert mem.read(store, 0x300000, 0x400000) == uc.mem_read(ar.HEAP, ar.HEAP_SPAN)
    trap()
    print('PASS: zero imports; malloc return PC, registers, VFP, full stack and heap match')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('s3e', 'runtime', 'baseline'):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    check(args.s3e, args.runtime, args.baseline)
