/* Game bytes never leave the browser. */
'use strict';
self.onmessage=async ({data})=>{
  try{
    importScripts('vendor/unicorn_arm.js','vendor/lzma-d-min.js','runtime.js');
    const result=await PesHost.boot(MUnicorn,LZMA.decompress,
      new Uint8Array(data.engine),data.archive?new Uint8Array(data.archive):null,event=>postMessage(event));
    postMessage({kind:'result',result});
  }catch(err){postMessage({kind:'error',text:err?.message||String(err)});}
};
