// Smoke test for prototype/pes2011-startup.wasm. Run: node tests/smoke.mjs
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const bytes = readFileSync(new URL('../prototype/pes2011-startup.wasm', import.meta.url));
assert(WebAssembly.validate(bytes), 'module must validate');
const module = new WebAssembly.Module(bytes);
assert.equal(WebAssembly.Module.imports(module).length, 0, 'no imports allowed (no JS game logic)');

const { memory, start, state_offset, initial_sp, boundary_pc } = new WebAssembly.Instance(module, {}).exports;
const mem = new DataView(memory.buffer);
const S = state_offset.value;                 // guest register file: r0..r15 then CPSR
mem.setUint32(S + 0x34, initial_sp.value, true); // SP
mem.setUint32(S + 0x38, 0x4a000000, true);       // LR (any value)

const pc = start() >>> 0;
assert.equal(pc, boundary_pc.value >>> 0, 'start() must stop at the Airplay boundary');
assert.equal(mem.getUint32(S + 0x3c, true), boundary_pc.value >>> 0, 'saved PC must be the boundary');
console.log('ok: stopped at 0x' + pc.toString(16));
