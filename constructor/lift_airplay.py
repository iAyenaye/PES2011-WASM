"""Ahead-of-time lowering of the pinned PES startup/Airplay trace to Wasm.

The generated module contains Wasm basic blocks, not an ARM decoder, interpreter,
or runtime trace replay. Statically untargeted control flow traps. The existing
constructor module is left intact; this appends a continuation to a separate build.
"""
from collections import defaultdict
import re

from lift_constructor import (
    CONDS, STATE, c, call, fload, freg, fstore, get, load, op, put, reg, store,
)
from reference_image import BASE, MALLOC, STACK

STOP = BASE + 0x240
BAD_TARGET = STATE + 0x60
LIB, LIB_WASM, LIB_SPAN = 0x01000000, 0x260000, 0x78000
HEAP, HEAP_WASM, HEAP_SPAN = 0x09000000, 0x300000, 0x100000
ARENA_META = LIB_WASM + 0x75B84 + 0x14

COND = {**CONDS, 'hi': '(i32.and (call $c) (i32.eqz (call $z)))',
        'ls': '(i32.or (i32.eqz (call $c)) (call $z))',
        'gt': '(i32.and (i32.eqz (call $z)) (i32.eq (call $n) (call $v)))',
        'cs': '(call $c)', 'cc': '(i32.eqz (call $c))'}
PLAIN = set('b bl blx bx adr mov mvn clz uxth add adc sub sbc rsb and orr eor bic lsl lsr asr mul mla smull umull cmp tst ldr ldrb ldrh ldrd str strb strh strd ldm stm stmib push pop vmov vldr vstr vadd vsub vdiv vneg vmul vmla vmls vcvtr vcmpe vmrs vcvt vsqrt vpush vpop'.split())
SETFLAGS = set('add sub rsb and orr bic mov lsl lsr asr mul'.split())
BRANCH = {'b', 'bl', 'blx', 'bx'}

def mnemonic(name):
    stem = name.split('.')[0]
    for suffix in ('', *COND):
        if suffix and not stem.endswith(suffix):
            continue
        base = stem.removesuffix(suffix)
        if base in PLAIN:
            return base, False, COND.get(suffix)
        if base.endswith('s') and base[:-1] in SETFLAGS:
            return base[:-1], True, COND.get(suffix)
    raise ValueError(f'Unsupported instruction {name}')

def pc_write(base, operands):
    return ((base == 'pop' and 'pc' in operands) or
            (base == 'mov' and operands.startswith('pc, ')))

def control(name, operands):
    base = mnemonic(name)[0]
    return base in BRANCH or pc_write(base, operands)


def lower(row, ids, targets, code):
    a, thumb, width, name, operands = row
    b, flags, pred = mnemonic(name)
    q = re.split(r', (?![^\[]*\]|[^{}]*\})', operands)
    out = []
    def v(r):
        if r.startswith('#'):
            return c(int(r[1:], 0))
        return c(a + (4 if thumb else 8)) if r == 'pc' else load(reg(r))
    def shifted(r, s):
        kind, count = s.split()
        return call('shift_' + kind, v(r), v(count))
    def address(text):
        assert text.startswith('[') and text.endswith(']'), text
        p = text[1:-1].split(', ')
        x = c((a + 4) & -4) if thumb and p[0] == 'pc' else v(p[0])
        return op('add', x, shifted(*p[1:]) if len(p) == 3 else v(p[1])) if len(p) > 1 else x
    def jump(dst):
        return f'(return {c(ids[dst])})' if dst in ids else f'(return {call("port_unlifted", c(dst))})'
    def indirect(expr, fixed_mode=False):
        mask = (-2 if thumb else -4) if fixed_mode else -1
        lines = [put('target', op('and', expr, c(mask)))]
        for dst, t in targets:
            assert not fixed_mode or t == thumb
            lines.append(f'(if {op("eq", get("target"), c(dst if fixed_mode else dst | int(t)))} (then {jump(dst)}))')
        return lines + [f'(return {call("port_unlifted", get("target"))})']

    if b in BRANCH:
        if b in ('bl', 'blx'):
            out += [store(reg('lr'), c((a + width) | int(thumb)))]
        out += [jump(int(q[0][1:], 0))] if q[0].startswith('#') else indirect(v(q[0]))
    elif b == 'mov' and q[0] == 'pc':
        out += indirect(v(q[1]), fixed_mode=True)
    elif b in ('ldm', 'stm', 'stmib', 'push', 'pop', 'vpush', 'vpop'):
        stack = b in ('push', 'pop', 'vpush', 'vpop')
        fp, write = b.startswith('v'), b in ('stm', 'stmib', 'push', 'vpush')
        regs = q[-1][1:-1].split(', ')
        if fp:
            regs = [f's{2 * int(r[1:]) + i}' for r in regs for i in (0, 1)]
        n = c(4 * len(regs))
        base = 'sp' if stack else q[0].rstrip('!')
        out.append(put('x', op('sub', v(base), n) if stack and write else v(base)))
        for j, r in enumerate(regs):
            loc = op('add', get('x'), c(4 * (j + int(b == 'stmib'))))
            if write:
                out.append(call('port_st4', loc, load(freg(r)) if fp else v(r)))
            elif r == 'pc':
                out.append(put('pc', call('port_ld4', loc)))
            else:
                out.append(store(freg(r) if fp else reg(r), call('port_ld4', loc)))
        if stack or q[0].endswith('!'):
            out.append(store(reg(base), get('x') if stack and write else op('add', get('x'), n)))
        if 'pc' in regs:
            out += indirect(get('pc'))
    elif b.startswith(('ldr', 'str')) or b in ('vldr', 'vstr'):
        double = b in ('ldrd', 'strd')
        width_bytes = {'b': 1, 'h': 2}.get(b[-1], 4)
        r, ad = q[:2] if not double else (q[0], q[2])
        wb = ad.endswith('!')
        base = ad[1:].split(',')[0].split(']')[0]
        out.append(put('x', address(ad.rstrip('!'))))
        reading = b in ('ldr', 'ldrb', 'ldrh', 'ldrd', 'vldr')
        for i, r in enumerate(q[:2] if double else [r]):
            dst = freg(r) if b.startswith('v') else reg(r)
            addr = get('x') if i == 0 else op('add', get('x'), c(4))
            out.append(store(dst, call(f'port_ld{width_bytes}', addr)) if reading else call(f'port_st{width_bytes}', addr, load(dst)))
        if wb:
            out.append(store(reg(base), get('x')))
        if len(q) == (4 if double else 3):
            assert not wb
            out.append(store(reg(base), op('add', get('x'), v(q[-1]))))
    elif b == 'cmp':
        out.append(f'(drop {call("sub_flags", v(q[0]), v(q[1]))})')
    elif b == 'tst':
        if not thumb and q[1].startswith('#') and code:
            # ARM immediate rotation is encoded separately from the decoded value.
            imm_rot = (int.from_bytes(code, 'little') >> 8) & 15
            if imm_rot:
                out.append(call('flag_mask', c(0x20000000), c((int(q[1][1:], 0) >> 2) & 0x20000000)))
        out.append(call('nz', op('and', v(q[0]), v(q[1]))))
    elif b in ('smull', 'umull'):
        signed = 's' if b == 'smull' else 'u'
        x, y = (f'(i64.extend_i32_{signed} {v(r)})' for r in q[2:])
        out += [put('wide', f'(i64.mul {x} {y})'), store(reg(q[0]), f'(i32.wrap_i64 {get("wide")})'),
                store(reg(q[1]), f'(i32.wrap_i64 (i64.shr_u {get("wide")} (i64.const 32)))')]
    elif b.startswith('v'):
        def f64(r): return f'(f64.promote_f32 {fload(r)})'
        if b == 'vmov':
            dst, src = [freg(r) if re.fullmatch(r's\d+', r) else reg(r) for r in q]
            out.append(store(dst, load(src)))
        elif b == 'vmrs':
            assert q == ['apsr_nzcv', 'fpscr']
            out.append(call('flag_mask', c(0xF0000000), op('and', load(STATE + 68), c(0xF0000000))))
        elif b == 'vcmpe':
            out.append(call('fcmp', *(fload(r) for r in q)))
        elif b == "vcvtr":
            out.append(store(freg(q[0]), call("round_int", fload(q[1]))))
        elif b == 'vcvt':
            assert name.endswith('.f32.s32')
            out.append(fstore(q[0], call('rounded', f'(f64.convert_i32_s {load(freg(q[1]))})')))
        elif b in ('vneg', 'vsqrt'):
            val = f'(f32.neg {fload(q[1])})' if b == 'vneg' else call('rounded', f'(f64.sqrt {f64(q[1])})')
            out.append(fstore(q[0], val))
        else:
            fn = {'vadd': 'add', 'vsub': 'sub', 'vdiv': 'div', 'vmul': 'mul', 'vmla': 'mul', 'vmls': 'mul'}[b]
            val = call('rounded', f'(f64.{fn} {f64(q[1])} {f64(q[2])})')
            if b in ('vmla', 'vmls'):
                val = call('rounded', f'(f64.{"add" if b == "vmla" else "sub"} {f64(q[0])} (f64.promote_f32 {val}))')
            out.append(fstore(q[0], val))
    else:
        dst = q[0]
        if b == 'adr':
            assert thumb, row
            val = op('add', c((a + 4) & -4), v(q[1]))
        elif b in ('clz', 'uxth'):
            val = f'(i32.clz {v(q[1])})' if b == 'clz' else op('and', v(q[1]), c(0xffff))
        elif b in ('mov', 'mvn'):
            val = shifted(*q[1:]) if len(q) == 3 else v(q[1])
            if b == 'mvn':
                val = op('xor', val, c(-1))
            if flags and not thumb:
                assert len(q) == 2 and not q[1].startswith('#'), row
        elif b == 'mla':
            val = op('add', op('mul', v(q[1]), v(q[2])), v(q[3]))
        else:
            x = v(q[1]) if len(q) > 2 else v(dst)
            y = shifted(*q[2:]) if len(q) > 3 else v(q[-1])
            if b == 'rsb':
                x, y = y, x
            if b in ('lsl', 'lsr', 'asr'):
                val = call('shift_' + b, x, y)
                if flags:
                    bit = int(q[-1][1:], 0) if q[-1].startswith('#') else 0
                    assert 0 < bit < 32, row
                    carry_bit = 32 - bit if b == 'lsl' else bit - 1
                    carry = op('and', op('shr_u', x, c(carry_bit)), c(1))
                    out.append(call('flag_mask', c(0x20000000), op('shl', carry, c(29))))
            elif flags and b in ('add', 'sub', 'rsb'):
                val = call('add_flags' if b == 'add' else 'sub_flags', x, y)
                flags = False
            elif b in ('adc', 'sbc'):
                assert not flags, row
                val = op('add', op('add', x, y), call('c')) if b == 'adc' else op('sub', op('sub', x, y), op('xor', call('c'), c(1)))
            else:
                if flags and b in ('and', 'orr', 'bic'):
                    assert thumb and len(q) == 2, row
                fn = {'and': 'and', 'bic': 'and', 'orr': 'or', 'eor': 'xor', 'add': 'add', 'sub': 'sub', 'rsb': 'sub', 'mul': 'mul'}[b]
                val = op(fn, x, op('xor', y, c(-1)) if b == 'bic' else y)
        out.append(store(reg(dst), val))
        if flags:
            out.append(call('nz', v(dst)))
    if pred:
        out = [f'(if {pred} (then', *(' ' + text for text in out), '))']
        if control(name, operands):
            out.append(jump(a + width))
    return out


def lift(old, image, runtime, cfg):
    ins = {r[0]: r for r in cfg['instructions']}
    edges = {int(k): v for k, v in cfg['edges'].items()}
    end = cfg['stop']
    if end != STOP:
        raise ValueError(f'Expected Airplay exit {STOP:#x}, got {end:#x}')
    if end in ins or MALLOC not in ins:
        raise ValueError('Invalid continuation entry/exit')
    leaders = {MALLOC, end}
    predecessors = defaultdict(set)
    for a, t, n, m, args in ins.values():
        for dst, mode in edges[a]:
            if dst in ins and ins[dst][1] != mode:
                raise ValueError(f'Inconsistent ISA at {dst:#x}')
            predecessors[dst].add(a)
            if control(m, args) or dst != a + n:
                leaders.add(dst)
        if control(m, args) and a + n in ins:
            leaders.add(a + n)
    for a in ins:
        if len(predecessors[a]) != 1:
            leaders.add(a)
    ids = {a: i for i, a in enumerate(sorted(leaders), 1)}
    prefix = old.strip()[:-1].replace('(func (export "heap_alloc")', '(func $prototype_heap_alloc').replace('(func (export "heap_free")', '(func $prototype_heap_free').replace('(func (export "heap_used")', '(func $prototype_heap_used')
    out = [prefix, '(type $port_block (func (result i32)))',
           f'(table $port_table {len(ids)+1} {len(ids)+1} funcref)',
           '(elem (i32.const 1) ' + ' '.join(f'$port_b{i}' for i in ids.values()) + ')',
           '(func $port_unlifted (param $target i32) (result i32) ' + store(BAD_TARGET, get('target')) + ' unreachable)',
           f'(global (export "airplay_unlifted_offset") i32 {c(BAD_TARGET)})',
           f'(global (export "airplay_boundary_pc") i32 {c(end)})']
    for a, off, span in ((BASE, 0, 0x228dbc), (STACK, 0x230000, 0x20000), (LIB, LIB_WASM, LIB_SPAN), (HEAP, HEAP_WASM, HEAP_SPAN)):
        out.append(f'(func $port_contains_{off:x} (param $a i32) (param $n i32) (result i32) '
                   f'{op("le_u", op("sub", get("a"), c(a)), op("sub", c(span), get("n")))})')
    out.append('(func $port_addr (param $a i32) (param $n i32) (result i32)')
    for a, off in ((BASE, 0), (STACK, 0x230000), (LIB, LIB_WASM), (HEAP, HEAP_WASM)):
        out.append(f' (if {call(f"port_contains_{off:x}", get("a"), get("n"))} (then (return {op("add", op("sub", get("a"), c(a)), c(off))})))')
    out.append(' (return ' + call('port_unlifted', get('a')) + '))')
    for n, ld, st in ((1, 'load8_u', 'store8'), (2, 'load16_u', 'store16'), (4, 'load', 'store')):
        addr = call('port_addr', get('a'), c(n))
        out += [f'(func $port_ld{n} (param $a i32) (result i32) (i32.{ld} align=1 {addr}))',
                f'(func $port_st{n} (param $a i32) (param $v i32) (i32.{st} align=1 {addr} {get("v")}))']
    for a, i in ids.items():
        t = ins[a][1] if a in ins else edges[next(iter(predecessors[a]))][0][1]
        out += [f'(func $port_b{i} (type $port_block) (result i32) (local $x i32) (local $target i32) (local $pc i32) (local $wide i64)',
                ' ' + store(reg('pc'), c(a)), ' ' + call('flag_mask', c(32), c(32 if t else 0))]
        if a == end:
            out += [' (i32.const 0))']
            continue
        pc = a
        while True:
            row = ins[pc]
            _, t, n, m, args = row
            raw = image[pc - BASE:pc - BASE + n] if pc >= BASE else runtime[pc - LIB:pc - LIB + n]
            try:
                out += [' ' + x for x in lower(row, ids, edges[pc], raw)]
            except (AssertionError, KeyError, ValueError) as e:
                raise ValueError(f'Cannot lower {pc:#x}: {m} {args}') from e
            if control(m, args):
                out.append(' (unreachable))')
                break
            pc += n
            if pc in ids:
                out.append(f' {c(ids[pc])})')
                break
            if pc not in ins:
                raise ValueError(f'Missing fallthrough at {pc:#x}')
    out += ['(func (export "run_airplay") (result i32) (local $block i32)',
            f' (if (i32.or (i32.ne (global.get $phase) (i32.const 3)) {op("ne", load(reg("pc")), c(MALLOC))}) (then unreachable))',
            ' (global.set $phase (i32.const 4))',
            ' ' + store(ARENA_META, c(HEAP)),
            ' ' + store(HEAP_WASM, c(HEAP+0x1000)),
            ' ' + store(HEAP_WASM+4, c(HEAP_SPAN-0x1000)),
            ' ' + store(HEAP_WASM+8, c(HEAP+0x1000)),
            ' ' + put('block', c(ids[MALLOC])),
            ' (loop $next',
            f'  {put("block", f"(call_indirect $port_table (type $port_block) {get('block')})")}',
            '  (br_if $next (local.get $block)))',
            ' (global.set $phase (i32.const 5))', f' {c(end)})']
    # Only static data referenced by the traced slice is copied into the build.
    # Original game data is supplied locally, not checked into this continuation.
    existing = set()
    for addr, s in re.findall(r'\(data \(i32.const (0x[\da-f]+)\) "([^"]*)"\)', old):
        existing.update(range(int(addr, 16), int(addr, 16) + len(s) // 3))
    chunks = []
    for offset in sorted(cfg['read_offsets']):
        if offset in existing:
            continue
        if 0 <= offset < len(image):
            byte = image[offset]
        elif LIB_WASM <= offset < LIB_WASM + len(runtime):
            byte = runtime[offset - LIB_WASM]
        else:
            continue
        if not byte:
            continue
        if chunks and chunks[-1][0] + len(chunks[-1][1]) == offset:
            chunks[-1][1].append(byte)
        else:
            chunks.append((offset, bytearray([byte])))
    for offset, blob in chunks:
        literal = ''.join(f'\\{x:02x}' for x in blob)
        out.append(f'(data (i32.const {offset:#x}) "{literal}")')
    return '\n'.join(out + [')', ''])
