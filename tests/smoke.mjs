// Run: node tests/smoke.mjs
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
const bytes = readFileSync(new URL('../prototype/pes2011-startup.wasm', import.meta.url));
assert(WebAssembly.validate(bytes));
const module = new WebAssembly.Module(bytes);
assert.deepEqual(WebAssembly.Module.imports(module), []);
const callbacks = [0x4a193ca5, 0x4a193d6d, 0x4a193871];
const defaults = [0x4a00004c, 0x4a000054, 0x4a000048];
for (const delta of [0, 4]) {
  const { memory, start, resume, state_offset, initial_sp, boundary_pc,
    continuation_pc, registered_callbacks_offset } = new WebAssembly.Instance(module).exports;
  const d = new DataView(memory.buffer), S = state_offset.value;
  const r = offset => d.getUint32(offset, true);
  const w = (offset, value) => d.setUint32(offset, value, true);
  const words = (offset, count) => Array.from({ length: count }, (_, i) => r(offset + 4 * i));
  assert.throws(() => resume(), WebAssembly.RuntimeError);
  w(S + 0x34, initial_sp.value + delta);
  w(S + 0x38, 0x4a000000);
  w(S + 0x40, 0x300001d3);
  assert.equal(start() >>> 0, boundary_pc.value);
  assert.equal(r(S + 0x3c), boundary_pc.value);
  const stack = r(S + 0x34) - 0x08000000 + 0x230000;
  assert.deepEqual(words(stack, 3), callbacks);
  assert.deepEqual(words(registered_callbacks_offset.value, 3), [0, 0, 0]);
  w(stack + 12, 0);
  assert.throws(() => resume(), WebAssembly.RuntimeError);
  assert.deepEqual(words(registered_callbacks_offset.value, 3), [0, 0, 0]);
  w(stack + 12, 0x4a1897fd);
  for (let i = 0; i < 3; i++) w(0x20f774 + i * 4, 0xdeadbeef);
  assert.equal(resume() >>> 0, continuation_pc.value);
  assert.equal(r(S + 0x3c), continuation_pc.value);
  assert.equal(r(S + 0x40), 0x600001d3);
  assert.equal(r(S + 0x44), 0x03000000);
  assert.deepEqual(words(registered_callbacks_offset.value, 3), callbacks);
  assert.deepEqual(words(0x20f774, 3), defaults);
  assert.deepEqual(words(stack, 6), [0, 0, defaults[1], 0x4a1d2a40, 0, 0x4a1d2a48]);
  assert.throws(() => resume(), WebAssembly.RuntimeError);
  w(S + 0x34, initial_sp.value);
  assert.equal(start() >>> 0, boundary_pc.value);
  assert.deepEqual(words(registered_callbacks_offset.value, 3), [0, 0, 0]);
}
console.log('ok: zero-import Wasm; start, resume, and invalid transitions');
