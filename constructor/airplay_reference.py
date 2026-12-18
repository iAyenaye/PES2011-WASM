"""Offline reference harness for the original Airplay heap entrypoints and PES startup.

This is a pinned test fixture, not an Android loader. The object is relocated only
for local R_ARM_RELATIVE references; reaching any other foreign call fails closed.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_ALL
from unicorn.arm_const import UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC, UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1
from reference_image import BASE, STACK, ENTRY, FIRST, MALLOC, load_image

LIB = 0x01000000
LIB_SPAN = 0x78000
LIB_WASM = 0x260000
LIB_GLOBALS = 0x75b84
HEAP = 0x09000000
HEAP_SPAN = 0x100000
ARENA = HEAP
ARENA_START = HEAP+0x1000
EXTERNALS = {MALLOC: LIB+0x40fe9, BASE+0x54: LIB+0x411c9}
EXTERNALS[BASE+0x48] = LIB+0x40345

def u32(buf, off=0):
    return struct.unpack_from('<I',buf,off)[0]

def words(*xs):
    return struct.pack('<'+'I'*len(xs), *(x & 0xffffffff for x in xs))

def load_runtime(path):
    elf=path.read_bytes()
    if sha256(elf).hexdigest()!='f1be49552dab203e6266d35aad4a9189be489d551ae9a79111b7262c57fc12e3':
        raise ValueError('unexpected libpes2011.so revision')
    image=bytearray(LIB_SPAN)
    image[:0x6729c]=elf[:0x6729c]
    image[0x6f29c:0x6f5b4]=elf[0x6729c:0x675b4]
    for offset,info in struct.iter_unpack('<II',elf[0x1fe0:0x9af0]):
        if info==23: # R_ARM_RELATIVE
            struct.pack_into('<I',image,offset,LIB+u32(image,offset))
    return bytes(image)

def seed_arena(uc):
    uc.mem_write(LIB+LIB_GLOBALS+0x14,words(ARENA))
    uc.mem_write(ARENA,words(ARENA_START,HEAP+HEAP_SPAN-ARENA_START,ARENA_START,0))

def arm_instance(image, runtime):
    uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for address,span,data in [(BASE,0x230000,image),(LIB,LIB_SPAN,runtime),(STACK,0x20000,b''),(HEAP,HEAP_SPAN,b'')]:
        uc.mem_map(address,span,UC_PROT_ALL)
        if data:
            uc.mem_write(address,data)
    uc.reg_write(UC_ARM_REG_C1_C0_2,0xf00000)
    uc.reg_write(UC_ARM_REG_FPEXC,0x40000000)
    seed_arena(uc)
    return uc

def boot(uc):
    uc.reg_write(UC_ARM_REG_CPSR,0x1d3)
    uc.reg_write(UC_ARM_REG_SP,STACK+0x1f000)
    for start,expected in [(ENTRY,FIRST),(None,MALLOC)]:
        uc.emu_start(start or uc.reg_read(UC_ARM_REG_LR),expected,count=10000)
        assert uc.reg_read(UC_ARM_REG_PC)==expected
        if expected==FIRST:
            # Same pre-existing registration boundary as the constructor ZIP.
            uc.reg_write(UC_ARM_REG_R0,0)

def trace(image,runtime, supported=EXTERNALS):
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
    uc=arm_instance(image,runtime)
    boot(uc)
    dec=[Cs(CS_ARCH_ARM,v) for v in (CS_MODE_ARM,CS_MODE_THUMB)]
    instructions={}
    edges=defaultdict(set)
    offsets=defaultdict(set)
    branches=[]
    run=[]
    calls=[]
    seed_image=bytes(uc.mem_read(BASE,0x230000))
    def step(uc,a,size,_):
        thumb=bool(uc.reg_read(UC_ARM_REG_CPSR)&32)
        if run:
            edges[run[-1][0]].add((a,thumb))
        run.append((a,thumb))
        if BASE<=a<BASE+0x390:
            branches.append(a)
            uc.emu_stop()
            return
        if a in instructions:
            if instructions[a][1]!=thumb: raise ValueError(f'inconsistent ISA at {a:#x}')
            return
        if not (BASE<=a<BASE+len(image) or LIB+0xa5b8<=a<LIB+0x5b268):
            raise ValueError(f'unhandled platform or unmapped code at {a:#x}')
        ins=next(dec[thumb].disasm(uc.mem_read(a,size),a))
        instructions[a]=(a,thumb,size,ins.mnemonic,ins.op_str)
    def mem(uc,kind,a,n,v,_):
        d=offsets['reads' if kind==16 else 'writes']
        if BASE<=a<BASE+len(image):d.update(range(a-BASE,a-BASE+n))
        if LIB<=a<LIB+len(runtime):d.update(range(LIB_WASM+a-LIB,LIB_WASM+a-LIB+n))
    uc.hook_add(UC_HOOK_CODE,step)
    uc.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,mem)
    pc=MALLOC
    for _ in range(32):
        if pc not in supported:
            break
        dst=supported[pc]
        calls.append((pc,uc.reg_read(UC_ARM_REG_R0),uc.reg_read(UC_ARM_REG_R1),uc.reg_read(UC_ARM_REG_LR)))
        instructions[pc]=(pc,False,4,'b',f'#{dst & ~1:#x}')  # register-preserving import link
        edges[pc].add((dst&~1,bool(dst&1)))
        if not run:run.append((pc,False))
        uc.emu_start(dst,0,count=50000)
        pc=uc.reg_read(UC_ARM_REG_PC)
        if not branches or pc!=branches[-1]:raise RuntimeError(f'no external checkpoint at {pc:#x}')
    else:
        raise RuntimeError('trace did not reach a new unsupported import within the limit')
    return dict(instructions=[instructions[x] for x in sorted(instructions)],edges={x:sorted(v) for x,v in sorted(edges.items())},
                read_offsets=sorted(offsets['reads']), stop=pc, calls=calls, count=len(run),
                upstream_changed_offsets=[i for i in sorted(offsets['reads']) if i<len(image) and seed_image[i]!=image[i]])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('s3e',type=Path);p.add_argument('runtime',type=Path);p.add_argument('json',type=Path);p.add_argument('--limit',type=int,default=3)
    a=p.parse_args()
    result=trace(load_image(a.s3e),load_runtime(a.runtime),dict(list(EXTERNALS.items())[:a.limit]))
    a.json.write_text(json.dumps(result,separators=(',',':'))+'\n')
    print('checkpoint',hex(result['stop']),'trace count',result['count'],'distinct translated PC candidates',len(result['instructions']))
    print('service calls:', [[hex(x) for x in c] for c in result['calls']])
    print('mnemonics:',sorted({r[3] for r in result['instructions']}))
