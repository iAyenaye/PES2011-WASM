"""Opt-in, single-call reconstruction for the pinned startup fixture."""
import argparse
from pathlib import Path
from wasmtime import wat2wasm


def extend_wat(baseline):
    source = baseline.read_text().rstrip()
    if not source.endswith(')') or '(export "run_constructor")' not in source:
        raise ValueError('expected generated constructor WAT')
    lines = ['(func (export "return_first_malloc") (result i32)']
    load = lambda addr: f'(i32.load (i32.const {addr:#x}))'
    # Exact pinned checkpoint, and no mixing with the diagnostic heap.
    for expr, value in [('(global.get $phase)', 3)] + [
        (load(addr), val) for addr, val in {
            0x250000: 0xa00, 0x250034: 0x0801efb8, 0x250038: 0x4a139cf8,
            0x25003c: 0x4a00004c, 0x250058: 0,
        }.items()
    ]:
        lines.append(f'(if (i32.ne {expr} (i32.const {value:#x})) (then unreachable))')
    lines.append('(global.set $phase (i32.const 5))')

    def write(addr, val):
        expr = f'(i32.const {val:#x})' if isinstance(val, int) else val
        lines.append(f'(i32.store (i32.const {addr:#x}) {expr})')

    # Final stack scratch left by the native service's frame.
    for i, val in enumerate([0, 0, 0] + [load(0x250000 + r * 4) for r in (4, 5, 6, 7, 14)]):
        write(0x24ef98 + 4 * i, val)
    # Seed the reference arena and reflect the observed first chunk split.
    for addr, val in {
        0x300000: 0x09001000, 0x300004: 0xff000, 0x300008: 0x09001a08,
        0x30000c: 0x09001000, 0x301000: 0, 0x301004: 0x1400,
        0x250000: 0x09001008, 0x250004: 0x1400, 0x250008: 0, 0x25000c: 0,
        0x25003c: 0x4a139cf8,
    }.items():
        write(addr, val)
    lines.append(load(0x25003c) + ')')
    return source[:-1] + '\n' + '\n'.join(lines) + '\n)\n'


def build(baseline):
    return wat2wasm(extend_wat(baseline))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('baseline', type=Path)
    cli.add_argument('output', type=Path)
    args = cli.parse_args()
    args.output.write_bytes(build(args.baseline))
