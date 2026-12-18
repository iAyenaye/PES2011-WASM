"""Trace-guided ARM/Wasm differential for the unseeded Airplay startup fixture.

Unicorn selects the bounded slice and is the comparison oracle, not a source
of initial Wasm CPU or heap state. The original checked-in prototype is not
modified. No fixture binaries, snapshots, or compiled modules are emitted.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import re
import struct

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs
from unicorn import UC_PROT_READ
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_R0
import wasmtime as w

import trace_arena_startup as ref
import trace_startup_realloc as realloc
from constructor_check import packed
from lift_constructor import (HELPERS, STATE, c, call, control, get, load,
                              lower, op, put, reg, store)
from runtime_map import LIB_SPAN, load_runtime

SP = ref.ar.STACK + 0x1f000
CPSR = STATE + 64
THUMB = 32
STARTUP_RESET = 0x1d3  # Matches the explicit CPU setup in the ARM fixture.
HOST_END = ref.SCRATCH + 0x20000
PERMISSIONS = 0x250100
IMPORTS = {ref.ar.FIRST: ref.REGISTER | 1, ref.ar.MALLOC: ref.ALLOCATOR | 1}
SIZES = (0xa00, 0x10)
RESULTS = (0x0a0013a0, 0x0a001da8)


def require(condition, message):
    ref.require(condition, message)


def is_control(mnemonic, operands):
    if mnemonic == 'mov' and operands.startswith('pc, '):
        return True
    try:
        return control(mnemonic, operands)
    except ValueError:
        return False  # The strict lowering step handles additional forms.


def capture(image, runtime, *, through_realloc=False):
    decoders = [Cs(CS_ARCH_ARM, mode) for mode in (CS_MODE_ARM, CS_MODE_THUMB)]
    rows, edges, checkpoints = {}, defaultdict(set), []
    previous = None
    pending = None
    abi = {}
    terminals = (*IMPORTS, *ref.PLT_NAMES, ref.NATIVE_RETURN, ref.REALLOC)

    def observe(uc, pc, width):
        nonlocal previous, pending
        if pc not in rows:
            if pc in terminals:
                rows[pc] = (pc, False, width, '', '')
            else:
                thumb = bool(uc.reg_read(UC_ARM_REG_CPSR) & THUMB)
                ins = next(decoders[thumb].disasm(bytes(uc.mem_read(pc, width)), pc), None)
                require(ins is not None and ins.size == width, f'cannot decode {pc:#010x}')
                rows[pc] = (pc, thumb, width, ins.mnemonic, ins.op_str)
        thumb = bool(uc.reg_read(UC_ARM_REG_CPSR) & THUMB) if pc in terminals else rows[pc][1]
        if previous is not None:
            edges[previous].add(pc | int(thumb))
        _, _, _, mnemonic, operands = rows[pc]
        previous = pc if pc in ref.PLT_NAMES or (mnemonic and is_control(mnemonic, operands)) else None
        if through_realloc and pc in (ref.REALLOC, realloc.RETURN, realloc.CALLER):
            require(pc not in abi, f'duplicate realloc checkpoint {pc:#010x}')
            abi[pc] = realloc.registers(uc)
        if pc == ref.NATIVE_RETURN or pc == pending or pc in abi:
            regions = [(ref.RECORD, 8), (ref.GLOBALS + 0x88, 4), (ref.CALLBACKS, 12)]
            regions.extend((lo, hi - lo + 1) for lo, hi, perms in uc.mem_regions()
                           if ref.BACKING <= lo < HOST_END and perms & UC_PROT_READ)
            checkpoints.append((pc, uc.reg_read(UC_ARM_REG_R0),
                                {lo: bytes(uc.mem_read(lo, size)) for lo, size in regions}))
            pending = None
        elif pc == ref.ar.MALLOC:
            require(pending is None, 'unexpected nested allocation in ARM')
            pending = uc.reg_read(UC_ARM_REG_LR) & ~1

    def after(uc):
        realloc.extend(uc, observe=observe)

    ref.trace(image, runtime, 'full', observe=observe, after=after if through_realloc else None)
    require(checkpoints[0][0] == ref.NATIVE_RETURN and tuple(x[1] for x in checkpoints[:3]) == (0, *RESULTS),
            'ARM did not capture the expected startup returns')
    tail = (ref.REALLOC, realloc.RETURN, realloc.CALLER) if through_realloc else ()
    require(tuple(x[0] for x in checkpoints[3:]) == tail, 'unexpected ARM realloc checkpoints')
    return rows, edges, checkpoints, abi


def extra_lower(pc, thumb, width, mnemonic, operands):
    """Only forms outside the shared lowerer needed by the pinned startup."""
    args = re.split(r', (?![^\[]*\]|[^\{]*\})', operands)
    dst = args[0]
    r = lambda name: load(reg(name))
    if mnemonic == 'ldrd' and not thumb and width == 4 and len(args) == 3:
        # The caller uses the A32 immediate-offset form with zero offset,
        # no writeback, and an even/odd register pair.
        lo, hi, addr = args
        if (re.fullmatch(r'r(?:0|2|4|6|8|10|12)', lo) and hi == f'r{int(lo[1:]) + 1}'
                and re.fullmatch(r'\[r(?:[0-9]|1[0-2])\]', addr)):
            return [put('x', r(addr[1:-1])), store(reg(lo), call('ld', get('x'))),
                    store(reg(hi), call('ld', op('add', get('x'), c(4))))]
    if mnemonic == 'sbcs' and thumb and width == 2 and len(args) == 2:
        return [store(reg(dst), call('sbc_flags', r(dst), r(args[1])))]
    if mnemonic == 'rsbs' and thumb and width == 2 and len(args) == 3 and args[2] == '#0':
        return [store(reg(dst), call('sub_flags', c(0), r(args[1])))]
    if mnemonic == 'mvns' and thumb and width == 2 and len(args) == 2:
        return [store(reg(dst), op('xor', r(args[1]), c(-1))), call('nz', r(dst))]
    if mnemonic == 'ldrsb' and thumb and width == 2 and len(args) == 2:
        base, index = args[1][1:-1].split(', ')
        return [store(reg(dst), f'(i32.extend8_s {call("ld8", op("add", r(base), r(index)))})')]
    if mnemonic in ('ldm', 'stm') and thumb and width == 2 and len(args) == 2:
        base = dst.rstrip('!')
        registers = args[1][1:-1].split(', ')
        require('pc' not in registers and (base not in registers or mnemonic == 'ldm' and dst == base),
                f'unsupported base overlap or PC transfer at {pc:#010x}')
        result = [put('x', r(base))]
        for i, name in enumerate(registers):
            addr = op('add', get('x'), c(4 * i))
            result.append(store(reg(name), call('ld', addr)) if mnemonic == 'ldm' else call('st', addr, r(name)))
        if dst.endswith('!'):
            result.append(store(reg(base), op('add', get('x'), c(4 * len(registers)))))
        return result
    if mnemonic == 'vmsr' and args[0] == 'fpscr' and len(args) == 2:
        return [store(STATE + 68, r(args[1]))]
    return None


SBC = '''
(func $sbc_flags (param $a i32) (param $b i32) (result i32)
  (local $borrow i64) (local $subtrahend i64) (local $signed i64) (local $r i32)
  (local.set $borrow (i64.extend_i32_u (i32.eqz (call $c))))
  (local.set $subtrahend (i64.add (i64.extend_i32_u (local.get $b)) (local.get $borrow)))
  (local.set $r (i32.wrap_i64 (i64.sub (i64.extend_i32_u (local.get $a)) (local.get $subtrahend))))
  (local.set $signed (i64.sub (i64.sub (i64.extend_i32_s (local.get $a))
                                    (i64.extend_i32_s (local.get $b))) (local.get $borrow)))
  (call $nz (local.get $r))
  (call $flag_mask (i32.const 0x30000000)
    (i32.or (i32.shl (i64.ge_u (i64.extend_i32_u (local.get $a)) (local.get $subtrahend)) (i32.const 29))
            (i32.shl (i64.ne (local.get $signed) (i64.extend_i32_s (local.get $r))) (i32.const 28))))
  (local.get $r))
'''


def module_text(rows, edges, regions, *, imports=IMPORTS):
    """Emit a bounded Wasm dispatcher and lower all traced guest instructions."""
    ids = {pc: i for i, pc in enumerate(sorted(rows))}
    offsets, cursor = {}, 0x260000
    for base, span in regions.items():
        offsets[base] = cursor
        cursor += span
    out = [f'''(module
    (type $ins (func (result i32)))
    (import "platform" "service" (func $service (param i32 i32 i32 i32 i32)))
    (memory (export "memory") {(cursor + 0xffff) // 0x10000})
    (table {len(ids)} funcref)
    (elem (i32.const 0) {' '.join(f'$i{i}' for i in ids.values())})
    (global $next (mut i32) (i32.const {ids[ref.NATIVE_CALL]}))
    (func $map (param $a i32) (result i32) (local $delta i32)
    ''']
    for base, span in regions.items():
        delta = op('sub', get('a'), c(base))
        result = op('add', c(offsets[base]), get('delta'))
        permission = ''
        if base == ref.BACKING:
            permission = '\n'.join(
                f'(if (i32.eqz (i32.load8_u {op("add", c(PERMISSIONS), op("shr_u", a, c(12)))})) (then unreachable))'
                for a in (get('delta'), op('add', get('delta'), c(3))))
        out.append(f'''{put('delta', delta)}
          (if {op('lt_u', get('delta'), c(span - 3))}
            (then {permission} (return {result})))''')
    out.append('''(unreachable))
    (func $ld (param $a i32) (result i32) (i32.load (call $map (local.get $a))))
    (func $st (param $a i32) (param $v i32) (i32.store (call $map (local.get $a)) (local.get $v)))
    ''')
    out += [HELPERS, SBC]

    def goto(target):
        return f'(return {c(ids[target])})' if target in ids else f'(unreachable) ;; unlifted {target:#x}'

    def indirect(pc):
        return [f'(if {op("eq", get("target"), c(dst))} (then {goto(dst & ~1)}))'
                for dst in sorted(edges[pc])] + ['(unreachable)']

    for pc, i in ids.items():
        _, thumb, width, mnemonic, operands = rows[pc]
        out += [f'(func $i{i} (type $ins) (result i32) (local $x i32) (local $target i32)',
                f' ;; {pc:08x} {"Thumb" if thumb else "ARM"} {mnemonic} {operands}',
                store(reg('pc'), c(pc))]
        if mnemonic:
            try:
                result = extra_lower(*rows[pc])
                out += [call('flag_mask', c(THUMB), c(THUMB if thumb else 0))]
                if mnemonic == 'mov' and operands.startswith('pc, '):
                    require(thumb and width == 2, f'unsupported PC move at {pc:#010x}')
                    # Thumb MOV to PC stays in Thumb state, ignoring source bit 0.
                    src = operands.split(', ')[1]
                    out += [put('target', op('or', load(reg(src)), c(1))), *indirect(pc)]
                else:
                    out += result if result is not None else lower(*rows[pc], goto, indirect)
            except (ValueError, KeyError, AssertionError, IndexError) as exc:
                raise RuntimeError(f'cannot lower {pc:#010x}: {mnemonic} {operands}: {exc}') from exc
            if not is_control(mnemonic, operands):
                out += [goto(pc + width)]
        elif pc in imports:
            out += [goto(imports[pc] & ~1)]
        elif pc in ref.PLT_NAMES:
            out += [call('service', c(pc), *(load(reg(f'r{j}')) for j in range(4))),
                    put('target', load(reg('lr'))), *indirect(pc)]
        else:
            out += ['(unreachable)']  # Terminal checkpoints are stopped before executing.
        out += ['(unreachable))']
    out += ['''(func (export "run_to") (param $stop i32) (result i32)
      (loop $run
        (if (i32.eq (global.get $next) (local.get $stop)) (then (return (global.get $next))))
        (global.set $next (call_indirect (type $ins) (global.get $next)))
        (br $run))
      (unreachable))''',
            f'''(func (export "enter_s3e")
              (if (i32.ne (global.get $next) {c(ids[ref.NATIVE_RETURN])}) (then unreachable))
              {store(reg('sp'), c(SP))}
              {store(CPSR, c(STARTUP_RESET))}
              (global.set $next {c(ids[ref.ar.ENTRY])}))''', ')']
    return '\n'.join(out), offsets, ids


class Mappings:
    """Backing is fresh Wasm memory; the host can only change page access bits."""
    def __init__(self, mem, store_):
        self.mem, self.store = mem, store_

    def mark(self, addr, size, enabled):
        require(ref.BACKING <= addr < addr + size <= HOST_END and not (addr % ref.PAGE or size % ref.PAGE),
                f'invalid host map request at {addr:#010x}')
        self.mem.write(self.store, bytes([enabled]) * (size // ref.PAGE),
                       PERMISSIONS + (addr - ref.BACKING) // ref.PAGE)

    def mem_map(self, addr, size, perms):
        self.mark(addr, size, bool(perms))

    mem_protect = mem_map

    def mem_unmap(self, addr, size):
        self.mark(addr, size, False)


def check(image, runtime, *, init_only=False, through_realloc=False):
    rows, edges, checkpoints, abi = capture(image, runtime, through_realloc=through_realloc)
    imports = {**IMPORTS, ref.REALLOC: realloc.TARGET} if through_realloc else IMPORTS
    spans = {ref.ar.BASE: 0x230000, ref.ar.LIB: LIB_SPAN, ref.ar.STACK: 0x20000,
             ref.BACKING: HOST_END - ref.BACKING}
    text, offsets, ids = module_text(rows, edges, spans, imports=imports)
    config = w.Config()
    config.consume_fuel = True
    engine = w.Engine(config)
    s = w.Store(engine)
    s.set_fuel(160_000_000)
    module = w.Module(engine, text)

    def service(caller, pc, *args):
        result = host.service(pc, tuple(arg & 0xffffffff for arg in args))
        require(result is not None, f'unhandled {ref.PLT_NAMES[pc]} at {pc:#010x}: {args}')
        if result:
            caller['memory'].write(caller, packed(result), STATE)

    fun = w.Func(s, w.FuncType([w.ValType.i32()] * 5, []), service, access_caller=True)
    ex = w.Instance(s, module, [fun]).exports(s)
    mem = ex['memory']
    host = ref.Host(Mappings(mem, s))

    def read32(offset):
        return struct.unpack('<I', mem.read(s, offset, offset + 4))[0]

    def check_at(label, checkpoint):
        pc, result, expected = checkpoint
        try:
            require(ex['run_to'](s, ids[pc]) == ids[pc], f'{label}: wrong stop')
        except (RuntimeError, w.Trap) as exc:
            raise RuntimeError(f'{label}: Wasm stopped at guest PC {read32(reg("pc")):#010x}: {exc}') from exc
        require(read32(STATE) == result,
                f'{label}: r0 ARM={result:#010x}, Wasm={read32(STATE):#010x}')
        if pc in abi:
            names = ('r0', 'r1', 'r2', 'r3', 'sp', 'lr')
            for name, arm in zip(names, abi[pc], strict=True):
                actual = read32(reg(name))
                require(actual == arm, f'{label}: {name} ARM={arm:#010x}, Wasm={actual:#010x}')
        for lo, arm in expected.items():
            base = ref.ar.LIB if lo < ref.BACKING else ref.BACKING
            offset = offsets[base] + lo - base
            actual = mem.read(s, offset, offset + len(arm))
            if actual != arm:
                bad = next(i for i, (a, b) in enumerate(zip(arm, actual, strict=True)) if a != b)
                raise RuntimeError(f'{label}: memory at {lo + bad:#010x}: ARM={arm[bad]:#04x}, Wasm={actual[bad]:#04x}')
        root = read32(offsets[ref.ar.LIB] + ref.RECORD - ref.ar.LIB)
        start = offsets[ref.BACKING] + root - ref.BACKING
        digest = sha256(mem.read(s, start, start + 0xdc0)).hexdigest()
        print(f'PASS {label}: {pc:#010x}, r0={result:#010x}, arena root={root:#010x}, '
              f'{sum(map(len, expected.values())):,} compared bytes, prefix SHA-256={digest}')

    # Only loader bytes and the documented boundary SP/CPSR are supplied.
    # All other registers, stack, and arena backing start as fresh Wasm zeros.
    mem.write(s, image, offsets[ref.ar.BASE])
    mem.write(s, runtime, offsets[ref.ar.LIB])
    mem.write(s, packed((SP,)), reg('sp'))
    mem.write(s, packed((STARTUP_RESET | THUMB,)), CPSR)
    require(read32(offsets[ref.ar.LIB] + ref.RECORD - ref.ar.LIB) == 0, 'arena is not fresh')
    check_at('native initializer return', checkpoints[0])
    if init_only:
        return
    ex['enter_s3e'](s)
    for size, checkpoint in zip(SIZES, checkpoints[1:3], strict=True):
        check_at(f'malloc({size:#x}) return', checkpoint)
    if through_realloc:
        for label, checkpoint in zip(('realloc entry', 'realloc return', 'caller buffer writeback'),
                                     checkpoints[3:], strict=True):
            check_at(label, checkpoint)
        return
    try:
        require(ex['run_to'](s, ids[ref.REALLOC]) == ids[ref.REALLOC], 'wrong final stop')
    except w.Trap as exc:
        raise RuntimeError(f'Wasm stopped at {read32(reg("pc")):#010x} before s3eReallocBase: {exc}') from exc
    print(f'PASS stopped before s3eReallocBase at {ref.REALLOC:#010x} (not executed)')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('s3e', type=Path)
    parser.add_argument('runtime', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--init-only', action='store_true', help='stop Wasm immediately after the verified native init')
    mode.add_argument('--through-realloc', action='store_true', help='also verify the first realloc and caller writeback')
    args = parser.parse_args()
    check(ref.ar.load_image(args.s3e), load_runtime(args.runtime),
          init_only=args.init_only, through_realloc=args.through_realloc)


if __name__ == '__main__':
    main()
