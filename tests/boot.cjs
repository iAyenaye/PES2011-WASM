// Run: node tests/boot.cjs /path/PES2011.s3e /path/package.dz
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto');
const {boot}=require('../web/runtime.js');
const uc=require('../web/vendor/unicorn_arm.js'),{LZMA}=require('../web/vendor/lzma-d-min.js');
if(!globalThis.crypto)globalThis.crypto=crypto.webcrypto;
(async()=>{
  const [eng,pack]=process.argv.slice(2);
  if(!eng||!pack)throw Error('Supply the paths to both original files.');
  const engine=fs.readFileSync(eng),archive=fs.readFileSync(pack);
  await assert.rejects(boot(uc,LZMA.decompress,new Uint8Array(0),null),/wrong file size/);
  const tampered=Buffer.from(engine);tampered[64]^=1;
  await assert.rejects(boot(uc,LZMA.decompress,tampered,null),/SHA-256 mismatch/);
  const result=await boot(uc,LZMA.decompress,engine,archive);
  console.log(JSON.stringify(result,null,2));
  assert.equal(result.status,'unimplemented-import');
  assert.equal(result.name,'s3eSocketAccept');
  assert.equal(result.pc,'0x4a000334');
  assert.equal(result.firstMalloc,0xa00);
  assert.equal(result.openedArchive,true);
  assert.ok(result.charReads>=7000);
  assert.deepEqual(result.registeredMemoryCallbacks,['0x4a193ca5','0x4a193d6d','0x4a193871']);
})().catch(err=>{console.error(err);process.exitCode=1;});
