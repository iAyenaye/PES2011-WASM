/* PES 2011 browser host; emulates the unmodified ARM game payload. */
'use strict';
const PesHost = (() => {
  const BASE=0x4a000000, STACK=0x08000000, EXIT=BASE-0x100, HEAP=0x10000000;
  const IMG=0x22f5c, DATA=0x2106a8, SPAN=0x228dbc, SIZE=0x2337d4, START=0x1d2a20;
  const HEAP_SIZE=0x02000000, SLOTS=232, MAX_IMPORTS=50000;
  const HEX=n=>'0x'+(n>>>0).toString(16).padStart(8,'0');
  const HASH={engine:'fa565f26029eb91b61f86376bdcd6337835e0c4e8c849ab07ebb61a79823130e',
              archive:'eb1b2e276e15e7fbbd1c6db0202c40322d134173918562199ba2bbb458c0447c'};
  const ASCII=new TextDecoder('ascii');
  async function verify(who, bytes, size, expected) {
    if (!(bytes instanceof Uint8Array) || bytes.length!==size) throw Error(`${who}: wrong file size.`);
    const got=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
    if(got!==expected) throw Error(`${who}: SHA-256 mismatch. Only the documented Android revision is supported.`);
  }
  function image(raw, decompress) {
    const bytes=Uint8Array.from(decompress(raw));
    if(bytes.length!==SIZE || ASCII.decode(bytes.subarray(0,4))!=='XE3U') throw Error('Unexpected decompressed engine layout.');
    const view=new DataView(bytes.buffer);
    for(const [off,n] of [[0x14,IMG],[0x18,DATA],[0x1c,SPAN],[0x28,START],[0x34,BASE]]) {
      if(view.getUint32(off,true)!==n) throw Error('Unexpected XE3U header at '+HEX(off));
    }
    const names=[];
    for(let i=0, at=0x50ba;i<SLOTS;i++) {
      const e=bytes.indexOf(0,at);
      if(e<at || e>0x5f70) throw Error('Invalid import name table.');
      names.push(ASCII.decode(bytes.subarray(at,e))); at=e+1;
    }
    if(names[19]!=='s3eMallocBase'||names[20]!=='s3eMemorySetUserMemMgr') throw Error('Unexpected Airplay imports.');
    return {names, code:bytes.subarray(IMG,IMG+DATA)};
  }
  async function boot(factory, decompress, engineData, archiveData, onEvent=()=>{}) {
    await verify('PES2011.s3e',engineData,812632,HASH.engine);
    if(archiveData) await verify('package.dz',archiveData,37338999,HASH.archive);
    onEvent({kind:'phase',text:'Original engine verified. Starting ARM/Thumb/VFP execution in WebAssembly.'});
    const guest=image(engineData,decompress);
    const uc=await factory();
    const e=new uc.Unicorn(uc.ARCH_ARM,uc.MODE_ARM);
    const r=k=>e.reg_read_i32(uc['ARM_REG_'+k])>>>0;
    const w=(k,n)=>e.reg_write_i32(uc['ARM_REG_'+k],n|0);
    const put=(p,x)=>{const v=new Uint8Array(4);new DataView(v.buffer).setUint32(0,x,true);e.mem_write(p,v);};
    const string=(p)=>{if(!p)return '';const len=Math.min(256,0x1000-(p&0xfff));const m=e.mem_read(p,len);const q=m.indexOf(0);if(q<0)throw Error('Unexpected guest string at '+HEX(p));return ASCII.decode(m.subarray(0,q));};
    let hit=0, next=BASE+START, heapTop=HEAP, fileNext=0x40001;
    const counts=Object.create(null), files=new Map(), allocated=new Map();
    const dataFile=p=>string(p).replaceAll('\\','/').replace(/^\.\//,'').toLowerCase()==='package.dz' ? archiveData : null;
    let callbackTable=null, vfsTable=null, firstMalloc=null, openedArchive=false, fileBytes=0, charReads=0, seen=0, current='';
    const alloc=(n)=>{
      const length=Math.max(8,Math.ceil(n/8)*8);
      if(length>HEAP+HEAP_SIZE-heapTop) return 0;
      const ptr=heapTop; heapTop+=length; allocated.set(ptr,n);return ptr;
    };
    const guestWords=(p,n)=>{const m=e.mem_read(p,n*4),v=new DataView(m.buffer,m.byteOffset,m.byteLength);return Array.from({length:n},(_,i)=>v.getUint32(4*i,true));};
    const report=(status, extra={})=>({status, calls:seen, counts, firstMalloc, openedArchive, fileBytes, charReads,
      registeredMemoryCallbacks:callbackTable?.map(HEX)||null, registeredFilesystemCallbacks:vfsTable?.map(HEX)||null,
      ...extra});
    const host=(name,[a,b,c,d])=>{
      switch(name){
        case 's3eMemorySetUserMemMgr': callbackTable=guestWords(a,3);return 0;
        case 's3eMallocBase':
          if(firstMalloc===null){firstMalloc=a;onEvent({kind:'phase',text:`Constructor reached the original allocator (${a} bytes).`});}
          return alloc(a);
        case 's3eFreeBase': if(a && !allocated.delete(a)) throw Error('Invalid free: '+HEX(a));return 0;
        case 's3eReallocBase': {
          if(a && !allocated.has(a))throw Error('Invalid realloc: '+HEX(a));
          if(a && !b){allocated.delete(a);return 0;}
          const ptr=alloc(b);if(!ptr)return 0;
          if(a){const size=Math.min(allocated.get(a),b);if(size)e.mem_write(ptr,e.mem_read(a,size));allocated.delete(a);}
          return ptr;
        }
        case 's3eConfigGetString': {
          const key=string(a).toLowerCase()+'.'+string(b).toLowerCase();
          if(key==='derbh.autoload' && archiveData){e.mem_write(c,[112,97,99,107,97,103,101,46,100,122,0]);return 0;}
          if(c)e.mem_write(c,[0]);return -1;
        }
        case 's3eConfigGetInt': {
          const section=string(a).toLowerCase(),key=string(b).toLowerCase();
          if(section==='util'&&key==='maxallocationwarning'){put(c,0);return 0;}
          return -1;
        }
        case 's3eFileAddUserFileSys': vfsTable=guestWords(a,11);return 0; // only records the descriptor
        case 's3eFileCheckExists': return dataFile(a)?1:0;
        case 's3eFileOpen': {
          const content=dataFile(a), mode=string(b);
          if(!content||!['r','rb'].includes(mode))return 0;
          const handle=fileNext++;files.set(handle,{content,pos:0});
          if(!openedArchive){openedArchive=true;onEvent({kind:'phase',text:'The original ARM engine opened the local package.dz.'});}
          return handle;
        }
        case 's3eFileClose': return files.delete(a)?0:-1;
        case 's3eFileGetChar': {
          const f=files.get(a);if(!f||f.pos>=f.content.length)return -1;
          charReads++;fileBytes++;return f.content[f.pos++];
        }
        case 's3eFileSeek': {
          const f=files.get(a);if(!f||c>2)return -1;
          const dest=[0,f.pos,f.content.length][c]+(b|0);
          if(dest<0||dest>0x7fffffff)return -1;
          f.pos=dest;return 0;
        }
        case 's3eFileTell':return files.get(a)?.pos??-1;
        case 's3eFileGetSize':return files.get(a)?.content.length??-1;
        case 's3eFileRead': {
          const f=files.get(d);if(!f||!b||!c)return 0;
          const n=Math.min(c,Math.floor(Math.max(0,f.content.length-f.pos)/b));
          const nBytes=n*b;
          if(nBytes){e.mem_write(a,f.content.subarray(f.pos,f.pos+nBytes));f.pos+=nBytes;fileBytes+=nBytes;}
          return n;
        }
        default:return undefined;
      }
    };
    let recoverable=true;
    try {
      // Enable VFP in the emulated ARM core before loading the guest.
      const scratch=0x09000000;
      w('CPSR',0x1d3);w('FPEXC',0x40000000);
      e.mem_map(scratch,4096,uc.PROT_ALL);e.mem_write(scratch,[0x50,0x0f,1,0xee]); // mcr p15,0,r0,c1,c0,2
      w('R0',0xf00000);e.emu_start(scratch,scratch+4,0,0);e.mem_unmap(scratch,4096);
      e.mem_map(BASE,0x230000,uc.PROT_ALL);e.mem_write(BASE,guest.code);
      e.mem_map(STACK,0x20000,uc.PROT_READ|uc.PROT_WRITE);
      e.mem_map(HEAP,HEAP_SIZE,uc.PROT_READ|uc.PROT_WRITE);
      w('R0',0);w('SP',STACK+0x1f000);w('LR',EXIT);w('CPSR',0x300001d3);
      e.hook_add(uc.HOOK_CODE,(_,p)=>{hit=Number(p);e.emu_stop();},null,BASE,BASE+4*SLOTS-1);
      while(seen<MAX_IMPORTS){
        hit=0;
        // The pinned Unicorn.js count hook fails on this image. The browser runs
        // this uncounted guest in a terminable worker with a wall-clock deadline.
        e.emu_start(next,EXIT,0,0);
        if(!hit){const p=r('PC');return report(p===EXIT?'returned':'unexpected-stop',{pc:HEX(p)});}
        const idx=(hit-BASE)/4;
        if(!Number.isInteger(idx)||!guest.names[idx])return report('unknown-import',{pc:HEX(hit)});
        current=guest.names[idx];counts[current]=(counts[current]||0)+1;seen++;
        const args=['R0','R1','R2','R3'].map(r), lr=r('LR');
        const result=host(current,args);
        if(result===undefined)return report('unimplemented-import',{name:current,pc:HEX(hit),caller:HEX(lr),args:args.map(HEX)});
        if(current!=='s3eFreeBase')w('R0',result);
        next=lr;
      }
      return report('call-limit',{limit:MAX_IMPORTS});
    } catch(err){
      if(err instanceof WebAssembly.RuntimeError)recoverable=false;
      let pc;try{pc=HEX(r('PC'));}catch{}
      return report('runtime-error',{pc,name:current,error:String(err)});
    } finally{if(recoverable){try{e.close();}catch{}}}
  }
  return {boot};
})();
if(typeof module==='object' && module.exports)module.exports=PesHost;
