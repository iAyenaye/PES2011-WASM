"""Per-instruction differential test of the lifter's lowering.

Every instruction of a lifted slice is lowered on its own, run from many randomized
register / flag / VFP / stack states under wasmtime, and compared with the original
instruction executed once in Unicorn (the ARM reference).  This covers data-dependent
behaviour (flags, shifts, carries, memory forms) that a whole-path checkpoint test only
samples at one data point.  Unicorn is test-only; the generated Wasm never decodes ARM.

Usage: python3 constructor/instruction_check.py /path/to/PES2011.s3e [--runtime libpes2011.so]
"""
import argparse
import json
import random
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path

import wasmtime as w
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm

from lift_constructor import HELPERS, control, lower
from reference_image import BASE, STACK, load_image
from runtime_map import LIB, LIB_SPAN, LIB_WASM, load_runtime, with_runtime_map

HERE = Path(__file__).resolve().parent
STATE, VFP = 0x250000, 0x250080
STACK_WASM = 0x230000
REGS = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
SREGS = [getattr(arm, f'UC_ARM_REG_S{i}') for i in range(32)]
EDGE = [0, 1, 2, 3, 4, 7, 8, 0xff, 0x100, 0x7fffffff, 0x80000000, 0x80000001, 0xfffffffe, 0xffffffff, 0x40000000, 0xc0000000]
FP_EDGE = [0.0, -0.0, 1.0, -1.0, 0.5, 2.5, -2.5, 3.5, 1e-3, 12345.678, -12345.678, 65536.0, 1.0e9, -1.0e9]
MEM_OPS = {'ldr', 'str', 'ldrb', 'strb', 'vldr', 'vstr', 'push', 'pop', 'vpush', 'vpop'}


def test_module_text():
    old = (HERE / 'startup.upstream.wat').read_text()
    heap, rest = old.split(' (func $ld', 1)
    return (heap.replace('0x250050', '0x250058').replace('0x250054', '0x25005c') + ' (func $ld' + rest).strip()[:-1]


def no_branch(*_):
    raise AssertionError('control flow used by a straight-line test')


def lower_one(ins):
    return lower(*ins, no_branch, no_branch)


def build(instrs, *, map_runtime=False):
    """Returns (wasm bytes, {index: instruction}, {instruction: error}) for lowerable instructions."""
    funcs, ok, bad = [], {}, {}
    for ins in instrs:
        try:
            body = lower_one(ins)
        except Exception as e:  # unsupported mnemonic or operand form
            bad[ins] = f'{type(e).__name__}: {e}'
            continue
        n = len(ok)
        ok[n] = ins
        funcs.append(f' (func (export "i{n}") (local $block i32) (local $x i32) (local $target i32)\n'
                     + '\n'.join('  ' + s for s in body) + '\n )')
    prefix = test_module_text()
    if map_runtime:
        prefix = with_runtime_map(prefix)
    text = '\n'.join([prefix, HELPERS, *funcs, ')'])
    return bytes(w.wat2wasm(text)), ok, bad


def mem_regs(mn, ops):
    base, index = set(), set()
    for m in re.finditer(r'\[([a-z0-9]+)(?:, ([a-z0-9]+)(?=[,\]]))?', ops):
        base.add(m.group(1))
        if m.group(2) and not m.group(2).startswith('#'):
            index.add(m.group(2))
    if mn.rstrip('s') in ('push', 'pop', 'vpush', 'vpop') or mn in ('push', 'pop', 'vpush', 'vpop'):
        base.add('sp')
    return base, index


def regnum(name):
    return {'sp': 13, 'lr': 14, 'pc': 15, 'ip': 12, 'fp': 11, 'sl': 10, 'sb': 9}.get(name, None) if not re.fullmatch(r'r\d+', name) else int(name[1:])


def pick(rng):
    return rng.choice(EDGE) if rng.random() < 0.5 else rng.getrandbits(32)


def f32bits(x):
    return struct.unpack('<I', struct.pack('<f', x))[0]


def pick_fp(rng):
    return f32bits(rng.choice(FP_EDGE) if rng.random() < 0.4 else rng.uniform(-3e6, 3e6))


def make_state(rng, ins, vfp):
    a, thumb, width, mn, ops = ins
    regs = [pick(rng) for _ in range(15)]
    base, index = mem_regs(re.sub(r'[sv]?(?=$)', '', mn) if False else mn.split('.')[0], ops)
    for name in base:
        n = regnum(name)
        if n is not None and n != 15:
            regs[n] = (STACK + 0x2000 + 4 * rng.randrange(0, 0x6000)) & ~3
    for name in index:
        n = regnum(name)
        if n is not None and n < 15:
            regs[n] = rng.randrange(0, 0x200)
    if mn.split('.')[0] in ('sub', 'add') and re.match(r'sp, ', ops):
        regs[13] = (STACK + 0x4000 + 4 * rng.randrange(0, 0x4000)) & ~3
    cpsr = 0x1d3 | (rng.getrandbits(4) << 28)
    svals = [pick_fp(rng) if vfp else rng.getrandbits(32) for _ in range(32)]
    return regs, cpsr, svals


SCRATCH = 0x20000000


def synthetic():
    """Hand-built encodings of every immediate flag-setting shift, Thumb-1 and ARM.
    Disassembly (not the encodings) supplies the text the lifter sees, as for real code."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
    out = []
    for typ, name in enumerate(('lsls', 'lsrs', 'asrs')):
        lo = 0 if typ == 0 else 1
        for n in range(lo, 32):
            out.append((struct.pack('<H', (typ << 11) | (n << 6) | (3 << 3) | 2), True))            # r2 = r3 <shift> n
            out.append((struct.pack('<I', 0xE1B00000 | (5 << 12) | (n << 7) | (typ << 5) | 5), False))  # r5 = r5 <shift> n
        if typ:  # imm5 == 0 encodes a shift by 32
            out.append((struct.pack('<H', (typ << 11) | (3 << 3) | 2), True))
            out.append((struct.pack('<I', 0xE1B00000 | (5 << 12) | (typ << 5) | 5), False))
    ins = []
    for k, (code, thumb) in enumerate(out):
        d = next(Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM).disasm(code, SCRATCH + 8 * k))
        ins.append(((SCRATCH + 8 * k, thumb, len(code), d.mnemonic, d.op_str), code))
    return ins


def run(s3e, runtime, cfg_instructions, cases, seed):
    image = load_image(s3e)
    instrs = [tuple(i) for i in cfg_instructions]
    synth = synthetic()
    instrs += [i for i, _ in synth]
    library = [i for i in instrs if LIB <= i[0] < LIB + LIB_SPAN]
    if library and runtime is None:
        raise ValueError('library instructions require --runtime libpes2011.so')
    lib_image = load_runtime(runtime) if runtime is not None else None
    straight = [i for i in instrs if not control(i[3], i[4])]
    wasm, ok, bad = build(straight, map_runtime=lib_image is not None)
    engine = w.Engine()
    module = w.Module(engine, wasm)
    assert not module.imports
    store = w.Store(engine)
    ex = w.Instance(store, module, []).exports(store)
    memory = ex['memory']
    memory.write(store, image, 0)
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(BASE, 0x230000)
    uc.mem_write(BASE, image)
    if lib_image is not None:
        memory.write(store, lib_image, LIB_WASM)
        uc.mem_map(LIB, LIB_SPAN)
        uc.mem_write(LIB, lib_image)
    uc.mem_map(STACK, 0x20000)
    uc.mem_map(SCRATCH, 0x10000)
    for (ins, code) in synth:
        uc.mem_write(ins[0], code)
    uc.reg_write(arm.UC_ARM_REG_C1_C0_2, 0x00F00000)
    uc.reg_write(arm.UC_ARM_REG_FPEXC, 0x40000000)
    rng = random.Random(seed)
    results = defaultdict(lambda: [0, 0, None])  # key -> [pass, fail, first failure]
    for n, ins in ok.items():
        a, thumb, width, mn, ops = ins
        vfp = mn.startswith('v')
        key = f'{"T" if thumb else "A"} {mn} {ops}'
        for _ in range(cases):
            regs, cpsr, svals = make_state(rng, ins, vfp)
            stack = rng.randbytes(0x20000)
            uc.mem_write(STACK, stack)
            for r, v in zip(REGS, regs):
                uc.reg_write(r, v)
            for r, v in zip(SREGS, svals):
                uc.reg_write(r, v)
            uc.reg_write(arm.UC_ARM_REG_CPSR, cpsr)
            uc.reg_write(arm.UC_ARM_REG_FPSCR, 0)
            memory.write(store, struct.pack('<15I', *regs) + struct.pack('<I', a), STATE)
            memory.write(store, struct.pack('<2I', cpsr, 0), STATE + 0x40)
            memory.write(store, struct.pack('<32I', *svals), VFP)
            memory.write(store, stack, STACK_WASM)
            try:
                uc.emu_start(a | int(thumb), a + width, count=1)
            except Exception as e:
                raise RuntimeError(f'reference failed at {a:#x} {key}: {e}')
            ex[f'i{n}'](store)
            got = struct.unpack('<15I', bytes(memory.read(store, STATE, STATE + 60)))
            want = [uc.reg_read(r) for r in REGS]
            gc, gf = struct.unpack('<2I', bytes(memory.read(store, STATE + 0x40, STATE + 0x48)))
            wc, wf = uc.reg_read(arm.UC_ARM_REG_CPSR), uc.reg_read(arm.UC_ARM_REG_FPSCR)
            problems = []
            if list(got) != want:
                problems += [f'r{i}: wasm={x:#x} arm={y:#x}' for i, (x, y) in enumerate(zip(got, want)) if x != y]
            if (gc ^ wc) & 0xf0000000:
                problems.append(f'NZCV: wasm={gc >> 28:04b} arm={wc >> 28:04b}')
            if vfp:
                if (gf ^ wf) & 0xf000009f:
                    problems.append(f'FPSCR: wasm={gf & 0xf000009f:#x} arm={wf & 0xf000009f:#x}')
                gs = struct.unpack('<32I', bytes(memory.read(store, VFP, VFP + 128)))
                ws = [uc.reg_read(r) for r in SREGS]
                problems += [f's{i}: wasm={x:#x} arm={y:#x}' for i, (x, y) in enumerate(zip(gs, ws)) if x != y]
            if bytes(memory.read(store, STACK_WASM, STACK_WASM + 0x20000)) != bytes(uc.mem_read(STACK, 0x20000)):
                problems.append('stack memory differs')
            entry = results[key]
            if problems:
                entry[1] += 1
                if entry[2] is None:
                    entry[2] = dict(addr=hex(a), regs_in=[hex(x) for x in regs], cpsr_in=hex(cpsr), problems=problems[:6])
            else:
                entry[0] += 1
    return results, bad, len(library), [i for i in instrs if control(i[3], i[4])]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('s3e', type=Path)
    p.add_argument('--runtime', type=Path)
    p.add_argument('--cases', type=int, default=64)
    p.add_argument('--seed', type=int, default=2011)
    p.add_argument('--cfg', type=Path, default=HERE / 'constructor_cfg.json')
    p.add_argument('--json', type=Path, help='write the full result as JSON')
    a = p.parse_args()
    cfg = json.loads(a.cfg.read_text())
    results, bad, library_count, controls = run(a.s3e, a.runtime, cfg['instructions'], a.cases, a.seed)
    failed = {k: v for k, v in results.items() if v[1]}
    total = sum(v[0] + v[1] for v in results.values())
    print(f'{len(results)} distinct instruction forms, {total} randomized executions; '
          f'{len(failed)} forms FAIL; {len(bad)} unsupported forms; {len(controls)} control-flow instructions not covered here; '
          f'{library_count} library instructions supplied (including control flow)')
    for k, (ok_, bad_, first) in sorted(failed.items()):
        print(f'FAIL {k}: {bad_}/{ok_ + bad_}  e.g. {json.dumps(first)}')
    for ins, e in bad.items():
        print(f'UNSUPPORTED {ins[3]} {ins[4]}: {e}')
    if a.json:
        a.json.write_text(json.dumps({k: v for k, v in results.items()}, indent=1))
    return 1 if failed or bad else 0


if __name__ == '__main__':
    sys.exit(main())
