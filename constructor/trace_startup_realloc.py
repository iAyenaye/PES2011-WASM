"""Trace the first startup realloc and caller writeback on an unseeded ARM arena."""
import argparse
from pathlib import Path

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

import trace_arena_startup as ref
from runtime_map import load_runtime

TARGET = ref.ar.EXTERNALS[ref.REALLOC]  # Direct fixture binding, not Android import resolution.
RETURN = 0x4a0c7a66
CALLER = 0x4a139d24  # First instruction after the caller's buffer writeback and epilogue.
RESULT = 0x0a001dc0
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
        UC_ARM_REG_SP, UC_ARM_REG_LR)
HEAP_WRITES = ((0x0a00102c, 4, 0x0a001dc8), (0x0a001dbc, 4, 0x11),
               (0x0a001dcc, 4, 0x2ff5d1))
CALLER_WRITES = ((0x0a001da8, 4, RESULT), (RESULT, 4, 0x0a0013a8), (0x0a001dac, 4, 1))


def registers(uc):
    return tuple(uc.reg_read(r) for r in REGS)


def extend(uc, *, observe=None):
    """Continue the live ARM reference at the import; never fabricate a return."""
    entry = registers(uc)
    ref.require(uc.reg_read(UC_ARM_REG_PC) == ref.REALLOC and
                entry == (0, 12, ref.REALLOC, 4, 0x0801ef90, RETURN | 1),
                f'unexpected ARM realloc entry: {tuple(map(hex, entry))}')
    print(f's3eReallocBase {ref.REALLOC:#010x} -> Thumb {TARGET:#010x}: '
          f'r0-r3={tuple(map(hex, entry[:4]))}, SP={entry[4]:#010x}, LR={entry[5]:#010x}')
    writes, caller_writes, path = [], [], []
    boundary = None
    returned = False

    def step(uc, pc, size, _):
        nonlocal boundary, returned
        in_s3e_imports = ref.ar.BASE <= pc < ref.ar.BASE + 0x390
        in_plt = ref.ar.LIB + 0x9f38 <= pc < ref.ar.LIB + 0xa5b8
        if in_s3e_imports or in_plt:
            boundary = pc, registers(uc)
            uc.emu_stop()
            return
        path.append(pc)
        if pc == RETURN:
            ref.require(not returned and registers(uc)[0] == RESULT and
                        registers(uc)[4] == entry[4] and uc.reg_read(UC_ARM_REG_CPSR) & 32,
                        'wrong ARM realloc return (PC, Thumb, r0 or SP)')
            returned = True
        if observe is not None:
            observe(uc, pc, size)
        if pc == CALLER:
            uc.emu_stop()

    def write(uc, _kind, addr, size, value, _):
        if not ref.ar.STACK <= addr < ref.ar.STACK + 0x20000:
            (caller_writes if returned else writes).append((addr, size, value))

    hooks = (uc.hook_add(UC_HOOK_CODE, step), uc.hook_add(UC_HOOK_MEM_WRITE, write))
    try:
        uc.emu_start(TARGET, 0, count=20_000)
    except UcError as exc:
        raise RuntimeError(f'ARM stopped at {uc.reg_read(UC_ARM_REG_PC):#010x}: {exc}; '
                           f'r0-r3, SP, LR={tuple(map(hex, registers(uc)))}') from exc
    finally:
        for hook in hooks:
            uc.hook_del(hook)
    if boundary is not None:
        pc, regs = boundary
        raise RuntimeError(f'ARM unresolved call at {pc:#010x}; r0-r3, SP, LR={tuple(map(hex, regs))}')
    ref.require(path and path[0] == TARGET & ~1 and path[-1] == CALLER and returned and
                ref.ALLOCATOR in path and ref.DEFAULT_MALLOC in path,
                f'ARM did not reach the expected allocator/caller path; PC={uc.reg_read(UC_ARM_REG_PC):#010x}')
    ref.require(tuple(writes) == HEAP_WRITES, f'unexpected realloc writes: {writes}')
    ref.require(tuple(caller_writes) == CALLER_WRITES, f'unexpected caller writes: {caller_writes}')
    for addr, size, value in (*HEAP_WRITES, *CALLER_WRITES):
        ref.require(int.from_bytes(uc.mem_read(addr, size), 'little') == value,
                    f'ARM memory does not match observed store at {addr:#010x}')
    for label, changes in (('realloc heap writes', writes), ('caller buffer writes', caller_writes)):
        print(f'{label}: ' + ', '.join(f'[{a:#010x}]/{n} = {v:#010x}' for a, n, v in changes))
    print(f'PASS ARM: realloc returned {RESULT:#010x} at {RETURN:#010x}; caller reached {CALLER:#010x}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('s3e', type=Path)
    parser.add_argument('runtime', type=Path)
    args = parser.parse_args()
    ref.trace(ref.ar.load_image(args.s3e), load_runtime(args.runtime), 'full', after=extend)


if __name__ == '__main__':
    main()
