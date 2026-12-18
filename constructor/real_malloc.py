"""Build an opt-in native Wasm allocator slice from the pinned local library."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from wasmtime import Engine, Module, wat2wasm

from lift_constructor import control, lift
from runtime_map import LIB, LIB_WASM, load_runtime, with_runtime_map

ENTRY, LIMIT = LIB + 0x40fe8, LIB + 0x41084
# Standalone harness return address, in ARM mode. Also used as the sole
# allowed indirect target; a different saved LR traps instead of dispatching.
RETURN = 0x4a139cf8


def config(image):
    """Decode the bounded region statically, without a captured execution path."""
    code = image[ENTRY - LIB:LIMIT - LIB]
    ins = [(i.address, True, i.size, i.mnemonic, i.op_str)
           for i in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(code, ENTRY)]
    if sum(i[2] for i in ins) != len(code):
        raise ValueError('incomplete allocator decode')
    starts = {i[0] for i in ins}
    edges = {}
    for a, _, _, mn, ops in ins:
        if control(mn, ops):
            if (mn, ops) == ('pop', '{r4, r5, r6, r7, pc}'):
                edges[a] = [(RETURN, False)]
            elif ops.startswith('#'):
                target = int(ops[1:], 0)
                # Out-of-region branches/calls remain trapping exits.
                if ENTRY <= target < LIMIT and target not in starts:
                    raise ValueError(f'unaligned branch at {a:#x}')
                edges[a] = [(target, True)] if target in starts else []
            else:
                raise ValueError(f'unexpected indirect flow at {a:#x}')
    return dict(instructions=ins, edges=edges, read_offsets=[])


def build(baseline, image, cfg):
    wat = lift(with_runtime_map(baseline), b'', cfg, entry=ENTRY,
               end=RETURN, phase=8, next_phase=0, export='allocator_body',
               include_helpers=False)
    wat = wat.replace('(export "allocator_body")', '$allocator_body', 1)
    stub = f'''
 (func (export "run_real_malloc") (result i32)
  (if (i32.ne (global.get $phase) (i32.const 0)) (then unreachable))
  (if (i32.ne (i32.load (i32.const 0x250038)) (i32.const {RETURN:#x})) (then unreachable))
  (global.set $phase (i32.const 8))
  (i32.store (i32.const 0x25003c) (i32.const {ENTRY:#x}))
  (call $flag_mask (i32.const 32) (i32.const 32))
  (call $allocator_body))
'''
    # Local build only. Do not commit this WAT/Wasm or the original image.
    data = ''.join(f'\\{b:02x}' for b in image.rstrip(b'\0'))
    wat = wat.strip()[:-1] + stub + f' (data (i32.const {LIB_WASM:#x}) "{data}")\n)\n'
    blob = bytes(wat2wasm(wat))
    if Module(Engine(), blob).imports:
        raise ValueError('unexpected imports')
    return wat, blob


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runtime', type=Path)
    p.add_argument('baseline', type=Path)
    p.add_argument('output', type=Path, help='directory for local-only artifacts')
    a = p.parse_args()
    image = load_runtime(a.runtime)
    cfg = config(image)
    wat, blob = build(a.baseline.read_text(), image, cfg)
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output / 'allocator_cfg.json').write_text(json.dumps(cfg) + '\n')
    files = {'allocator.wat': wat.encode(), 'allocator.wasm': blob}
    for name, content in files.items():
        (a.output / name).write_bytes(content)
    (a.output / 'SHA256SUMS.txt').write_text(''.join(
        f'{sha256(content).hexdigest()}  {name}\n' for name, content in files.items()))


if __name__ == '__main__':
    main()
