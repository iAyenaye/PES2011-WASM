"""Differential test for the first default Airplay allocation, not Wasm startup.

Use a live pre-BL snapshot from the unseeded ARM reproducer. The ARM trace
selects the bounded lift slice; Wasm still computes branches and effects from
its own state. Untranslated targets trap. No snapshot or Wasm file is emitted.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import struct

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from unicorn import UC_PROT_READ
import wasmtime as w

from constructor_check import REGS, SREGS, packed
from lift_constructor import STATE, VFP, control, lift, split
from runtime_map import load_runtime
from trace_arena_startup import DEFAULT_MALLOC, DISPATCH, ar, require, trace

RETURN = DISPATCH + 4
CPSR = 16
THUMB = 0x20
NZCV = 0xf0000000


def cpu(uc):
    return tuple(uc.reg_read(r) for r in REGS)


def regions(uc):
    """Snapshot every readable ARM mapping, retaining guard-page holes."""
    return {lo: bytes(uc.mem_read(lo, hi - lo + 1))
            for lo, hi, perms in uc.mem_regions() if perms & UC_PROT_READ}


def capture(image, runtime):
    before = after = None
    path = []
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def observe(uc, pc, width):
        nonlocal before, after
        if after is not None or (before is None and pc != DISPATCH):
            return
        state = cpu(uc)
        require(state[CPSR] & THUMB, f'ARM left Thumb mode at {pc:#010x}')
        if before is None:
            require(state[1] == 0xa00, 'did not capture the first startup allocation')
            before = state, packed([uc.reg_read(r) for r in SREGS]), regions(uc)
        elif pc == RETURN:
            after = state, regions(uc)
            return
        require(len(path) < 10_000, 'ARM instruction budget exceeded inside allocator')
        ins = next(decoder.disasm(bytes(uc.mem_read(pc, width)), pc), None)
        require(ins is not None and ins.size == width, f'decode failed at {pc:#010x}')
        path.append((pc, True, width, ins.mnemonic, ins.op_str))

    trace(image, runtime, 'full', observe=observe)
    require(before is not None and after is not None, 'ARM did not reach call and return')
    require(len(path) > 2 and path[1][0] == DEFAULT_MALLOC, 'BL did not enter default allocator')
    return before, path, after


def slice_config(path):
    ins = {row[0]: row for row in path}
    require(all(ins[row[0]] == row for row in path), 'ARM code changed during trace')
    successors = defaultdict(set)
    for row, target in zip(path, [p[0] for p in path[1:]] + [RETURN]):
        pc, thumb, width, mnemonic, operands = row
        if control(mnemonic, operands):
            _, _, cond = split(mnemonic)
            if operands.startswith('#'):
                direct = int(operands[1:], 0)
                allowed = {direct, pc + width} if cond else {direct}
                require(target in allowed, f'wrong direct successor {pc:#010x} -> {target:#010x}')
                if direct in ins or direct == RETURN:
                    successors[pc].add((direct, thumb))
            else:
                successors[pc].add((target, thumb))
            successors[pc]  # A control instruction may have no in-slice branch target.
        else:
            require(target == pc + width, f'unexpected control flow at {pc:#010x}')
    return dict(instructions=list(ins.values()),
                edges={pc: sorted(edges) for pc, edges in successors.items()}, read_offsets=[])


def module_text(initial, cfg):
    """Map snapshot regions without changing the prototype's production map."""
    offsets, cursor = {}, 0x260000  # Beyond the lifter's CPU state and VFP slots.
    map_cases = []
    for base, data in initial.items():
        offsets[base] = cursor
        map_cases.append(f'''
        (if (i32.lt_u (i32.sub (local.get $a) (i32.const {base})) (i32.const {len(data) - 3}))
          (then (return (i32.add (i32.const {cursor}) (i32.sub (local.get $a) (i32.const {base}))))))''')
        cursor += len(data)
    prefix = f'''(module
      (memory (export "memory") {(cursor + 0xffff) // 0x10000})
      (global $phase (mut i32) (i32.const 0))
      (func $map (param $a i32) (result i32)
        {''.join(map_cases)}
        (unreachable))
      (func $ld (param $a i32) (result i32) (i32.load (call $map (local.get $a))))
      (func $st (param $a i32) (param $v i32) (i32.store (call $map (local.get $a)) (local.get $v)))
    )'''
    return lift(prefix, b'', cfg, entry=DISPATCH, end=RETURN, end_thumb=True,
                phase=0, next_phase=4, export='default_malloc'), offsets


def compare(label, arm, wasm):
    require(arm == wasm, f'{label}: ARM={arm:#010x} Wasm={wasm:#010x}')


def check(s3e, elf):
    (entry, vfp, initial), path, (expected, final) = capture(ar.load_image(s3e), load_runtime(elf))
    require(initial.keys() == final.keys() and all(len(data) == len(final[base])
            for base, data in initial.items()), 'allocator changed the ARM memory map')
    text, offsets = module_text(initial, slice_config(path))
    cfg = w.Config()
    cfg.consume_fuel = True
    engine = w.Engine(cfg)
    store = w.Store(engine)
    store.set_fuel(1_000_000)
    module = w.Module(engine, text)
    require(not module.imports, 'allocator lift unexpectedly needs host imports')
    ex = w.Instance(store, module, []).exports(store)
    mem = ex['memory']
    mem.write(store, packed(entry), STATE)
    mem.write(store, vfp, VFP)
    for base, data in initial.items():
        mem.write(store, data, offsets[base])
    returned = ex['default_malloc'](store)
    actual = struct.unpack('<18I', mem.read(store, STATE, STATE + 4 * len(REGS)))
    compare('return', expected[15], returned)
    require(returned == RETURN, f'wrong caller return PC: {returned:#010x}')
    for i, name in enumerate([f'r{i}' for i in range(13)] + ['sp', 'lr', 'pc']):
        compare(name, expected[i], actual[i])
    compare('NZCV', expected[CPSR] & NZCV, actual[CPSR] & NZCV)
    compare('Thumb mode', expected[CPSR] & THUMB, actual[CPSR] & THUMB)
    for base, arm_bytes in final.items():
        wasm_bytes = mem.read(store, offsets[base], offsets[base] + len(arm_bytes))
        if arm_bytes != wasm_bytes:
            for offset, (a, b) in enumerate(zip(arm_bytes, wasm_bytes, strict=True)):
                compare(f'memory byte at {base + offset:#010x}', a, b)
    print(f'PASS: malloc({entry[1]:#x}), return PC={returned:#010x}, r0={actual[0]:#010x}, '
          f'NZCV={(actual[CPSR] & NZCV) >> 28:#x}; {len(path)} ARM instructions, '
          f'{sum(map(len, final.values())):,} readable guest bytes compared (isolated snapshot)')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('s3e', type=Path)
    cli.add_argument('runtime', type=Path)
    args = cli.parse_args()
    check(args.s3e, args.runtime)


if __name__ == '__main__':
    main()
