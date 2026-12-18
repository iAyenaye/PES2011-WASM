"""Offline Wasm/ARM comparison at the first malloc return."""
import argparse
from pathlib import Path
import wasmtime as w
import airplay_reference as ar
from constructor_check import REGS, SREGS
from first_malloc import build
from post_malloc import build_post_malloc
from unicorn import UC_HOOK_MEM_WRITE


def check(s3e, runtime, baseline, continuation=False):
    uc = ar.arm_instance(ar.load_image(s3e), ar.load_runtime(runtime))
    ar.boot(uc)
    store = w.Store()
    code = build_post_malloc(s3e, baseline) if continuation else build(baseline)
    module = w.Module(store.engine, code)
    assert not module.imports
    ex = w.Instance(store, module, []).exports(store)
    mem = ex['memory']
    run = lambda name: ex[name](store)
    arm_regs = lambda regs: ar.words(*(uc.reg_read(r) for r in regs))

    def trap(export='return_first_malloc'):
        try:
            run(export)
        except w.Trap:
            return
        raise AssertionError('expected invalid service call to trap')

    if continuation:
        trap('run_post_malloc')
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
    if continuation:
        # Expected memory starts with the generated (sparse) image. Check all
        # reference writes, plus absence of unexpected writes elsewhere.
        expected = bytearray(mem.read(store, 0, 0x230000))
        dirty = set()

        def record(_uc, _kind, addr, size, _value, _userdata):
            if ar.BASE <= addr < ar.BASE + len(expected):
                dirty.update(range(addr - ar.BASE, addr - ar.BASE + size))

        uc.hook_add(UC_HOOK_MEM_WRITE, record)
        uc.ctl_flush_tb()
        uc.emu_start(ret, ar.MALLOC, count=1000)
        assert uc.reg_read(REGS[15]) == ar.MALLOC
        assert uc.reg_read(REGS[0]) == 0x10 and uc.reg_read(REGS[14]) == 0x4a05f248
        assert run('run_post_malloc') == ar.MALLOC
        assert mem.read(store, 0x250000, 0x250048) == arm_regs(REGS)
        assert mem.read(store, 0x250080, 0x250100) == arm_regs(SREGS)
        assert mem.read(store, 0x230000, 0x250000) == uc.mem_read(ar.STACK, 0x20000)
        assert mem.read(store, 0x300000, 0x400000) == uc.mem_read(ar.HEAP, ar.HEAP_SPAN)
        for offset in dirty:
            expected[offset] = uc.mem_read(ar.BASE + offset, 1)[0]
        assert mem.read(store, 0, 0x230000) == expected
        trap('run_post_malloc')
        trap()
        print('PASS: second malloc boundary, registers, VFP, image writes, stack and heap match')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ('s3e', 'runtime', 'baseline'):
        cli.add_argument(arg, type=Path)
    cli.add_argument('--continuation', action='store_true')
    args = cli.parse_args()
    check(args.s3e, args.runtime, args.baseline, args.continuation)
