"""Detailed differential test of the AOT native WebAssembly startup slice."""
import struct
from pathlib import Path
import wasmtime as w
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_CODE
from airplay_reference import arm_instance, boot, EXTERNALS
from constructor_check import REGS, SREGS, STATE, VFP
from lift_airplay import STOP, LIB, LIB_WASM, LIB_SPAN, HEAP, HEAP_WASM, HEAP_SPAN
from reference_image import BASE, STACK, MALLOC

REGIONS = ((BASE, 0, 0x228dbc), (STACK, 0x230000, 0x20000), (LIB, LIB_WASM, LIB_SPAN), (HEAP, HEAP_WASM, HEAP_SPAN))

def compare(module, image, runtime):
    engine = w.Engine()
    mod = w.Module(engine, module)
    if mod.imports:
        raise AssertionError(f'Unexpected imports: {list(mod.imports)}')
    store = w.Store(engine)
    e = w.Instance(store, mod, []).exports(store)
    memory = e['memory']
    def wasm_regs():
        return (*struct.unpack('<18I', memory.read(store, STATE, STATE + 72)),
                *struct.unpack('<32I', memory.read(store, VFP, VFP + 128)))
    uc = arm_instance(image, runtime)
    def arm_regs():
        return tuple(uc.reg_read(r) for r in REGS + SREGS)
    def equal(got, want, where):
        names = [f'r{i}' for i in range(13)] + ['sp', 'lr', 'pc', 'cpsr', 'fpscr'] + [f's{i}' for i in range(32)]
        diff = [f'{n}: Wasm={a:#010x}, ARM={b:#010x}' for n, a, b in zip(names, got, want) if a != b]
        if diff:
            raise AssertionError(f'{where}: ' + ', '.join(diff))
    def wasm_region(off, span):
        return bytes(memory.read(store, off, off+span))
    # Out-of-order call must not mutate state or poison a subsequent valid run.
    try:
        e['run_airplay'](store)
    except w.Trap:
        pass
    else:
        raise AssertionError('Airplay can be called before start/constructor')
    memory.write(store, struct.pack('<I', STACK+0x1f000), STATE+52)
    memory.write(store, struct.pack('<I', 0x1d3), STATE+64)
    assert e['start'](store) == BASE + 0x50
    assert e['resume'](store) == BASE + 0x1d28f0
    assert e['run_constructor'](store) == MALLOC
    boot(uc)
    uc.ctl_flush_tb()
    equal(wasm_regs(), arm_regs(), 'at constructor exit')
    initial = [wasm_region(off, span) for _, off, span in REGIONS]
    written = set()
    def write(_, kind, a, n, v, user_data):
        for base, off, span in REGIONS:
            if base <= a and a+n <= base+span:
                written.update(range(a, a+n))
                return
        raise AssertionError(f'Unmapped reference write to {a:#x} ({n})')
    pc = MALLOC
    count = 0
    stops = []
    def step(uc, a, size, userdata):
        if BASE <= a < BASE + 0x390:
            stops.append(a)
            uc.emu_stop()
    uc.hook_add(UC_HOOK_CODE, step)
    uc.hook_add(UC_HOOK_MEM_WRITE, write)
    while pc in EXTERNALS:
        prev = len(stops)
        uc.emu_start(EXTERNALS[pc], 0, count=50000)
        if len(stops) != prev + 1:
            raise AssertionError(f'No single import exit from {pc:#x}')
        pc = stops[-1]
        count += 1
        if count > 512:
            raise AssertionError('Exceeded linked service call budget')
    assert (pc, count) == (STOP, 160), (hex(pc), count)
    assert e['run_airplay'](store) == pc
    equal(wasm_regs(), arm_regs(), 'at Airplay config call')
    assert wasm_region(STATE+0x60,4) == bytes(4)
    # Compare every byte modified by the ARM reference and reject Wasm-only
    # writes. Original regions contain read-only data not needed by this build,
    # so untouched bytes retain their individual pre-continuation values.
    for base, off, span in REGIONS:
        if base == HEAP:
            written.update(range(HEAP, HEAP + 16))
        if base == LIB:
            written.update(range(LIB + 0x75b98, LIB + 0x75b9c))
    for (base, off, span), before in zip(REGIONS, initial):
        want = bytearray(before)
        original = uc.mem_read(base, span)
        for a in written:
            if base <= a < base+span:
                want[a-base] = original[a-base]
        got = wasm_region(off, span)
        if got != want:
            diffs = [(hex(base+i), hex(g), hex(h)) for i,(g,h) in enumerate(zip(got,want)) if g != h]
            raise AssertionError(f'{len(diffs)} different bytes in {base:#x}; Wasm/ARM (first 20): {diffs[:20]}')
    try:
        e['run_airplay'](store)
    except w.Trap:
        pass
    else:
        raise AssertionError('Airplay continuation can be replayed')
    print(f'PASS: {count} original Airplay heap calls; GPRs, CPU/VFP state and {len(written):,} reference-written bytes match at s3eConfigGetString; no unexpected writes, no imports.')
