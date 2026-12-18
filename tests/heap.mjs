import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const module = new WebAssembly.Module(readFileSync(new URL('../prototype/pes2011-startup.wasm', import.meta.url)));
assert.deepEqual(WebAssembly.Module.imports(module), [], 'Wasm module must have zero imports');
const make = () => new WebAssembly.Instance(module).exports;
{
 const { memory, heap_alloc, heap_free, heap_used, heap_guest_base, heap_wasm_offset } = make();
 const base=heap_guest_base.value, off=heap_wasm_offset.value;
 assert.equal(heap_used(),0);
 const a=heap_alloc(16); assert.equal(a,base+8); assert.equal(heap_used(),24);
 assert.equal(a%8,0); new Uint8Array(memory.buffer).set([1,2,3,4],off+8);
 assert.deepEqual([...new Uint8Array(memory.buffer).slice(off+8,off+12)],[1,2,3,4]);
 const b=heap_alloc(17); assert.equal(b,a+24);
 const c=heap_alloc(0); assert.equal(c,b+32); assert.equal(c%8,0);
 const reserved=heap_used(); heap_free(a); assert.equal(heap_alloc(8),a); assert.equal(heap_used(),reserved);
 heap_free(a); assert.throws(()=>heap_free(a),WebAssembly.RuntimeError,'double free');
 for (const bad of [0,base,base+9,0x09100000,a+8])
  assert.throws(()=>heap_free(bad),WebAssembly.RuntimeError,`invalid free 0x${bad.toString(16)}`);
}
{
 const {heap_alloc,heap_free,heap_used,heap_guest_base}=make();
 const a=heap_alloc(64); heap_free(a);
 assert.equal(heap_alloc(16),a,'reuse sufficiently large freed block');
 assert.equal(heap_alloc(16),a+72,'fallback to bump allocator');
 assert.equal(heap_used(),96); heap_free(a); heap_free(a+72);
}
{
 const {heap_alloc,heap_free,heap_used}=make();
 const p=heap_alloc(0xffff0); assert.equal(heap_used(),0xffff8);
 assert.throws(()=>heap_alloc(1),WebAssembly.RuntimeError,'heap exhausted');
 heap_free(p); assert.throws(()=>heap_alloc(0xffff1),WebAssembly.RuntimeError,'oversize request');
}
console.log('ok: bounded heap alignment, mapped memory writes, reuse, invalid/double frees, exhaustion');
