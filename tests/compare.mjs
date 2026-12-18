// Node driver for tests/differential.py. No game logic in JavaScript.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const wasm = new WebAssembly.Module(readFileSync(new URL('../prototype/pes2011-startup.wasm', import.meta.url)));
assert.deepEqual(WebAssembly.Module.imports(wasm), []);
const cases = JSON.parse(readFileSync(0, 'utf8'));
for (const [i, c] of cases.entries()) {
  const { memory, start, resume, state_offset, registered_callbacks_offset } = new WebAssembly.Instance(wasm).exports;
  const S = state_offset.value;
  const d = new DataView(memory.buffer);
  const u8 = new Uint8Array(memory.buffer);
  const words = (offset, count) => Array.from({length: count}, (_, j) => d.getUint32(offset + 4*j, true));
  c.initial.forEach((v, j) => d.setUint32(S + 4*j, v, true));
  const compare = (expected, actualPC, label) => {
    assert.equal(actualPC >>> 0, expected.regs[15], `case ${i} ${label} return PC`);
    assert.deepEqual(words(S, 18), expected.regs, `case ${i} ${label} CPU state`);
    for (const [offset, hex] of expected.memory) {
      assert.equal(Buffer.from(u8.subarray(offset, offset + hex.length / 2)).toString('hex'), hex,
        `case ${i} ${label} memory 0x${offset.toString(16)}`);
    }
  };
  // Distinguish the default table copy from leaving the initial data alone.
  u8.set(Buffer.from(c.table_seed, 'hex'), 0x20f774);
  compare(c.before, start(), 'first Airplay call');
  u8.set(Buffer.from(c.descriptor, 'hex'), 0x230000 + c.before.regs[13] - 0x08000000);
  compare(c.after, resume(), 'constructor checkpoint');
  assert.deepEqual(words(registered_callbacks_offset.value, 3), c.callbacks, `case ${i} registered callbacks`);
}
console.log(`ok: ${cases.length}/${cases.length} ARM/S3E reference comparisons at both checkpoints`);
