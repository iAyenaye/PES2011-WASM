"""No-JS validation. Unicorn only supplies the original ARM reference in this test."""
import argparse
import random
import struct
from pathlib import Path

import wasmtime as w
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm
from reference_image import load_image, BASE, STACK, ENTRY, FIRST, CHECKPOINT, MALLOC

REGS = [getattr(arm, f'UC_ARM_REG_R{i}') for i in range(13)] + [
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC,
    arm.UC_ARM_REG_CPSR, arm.UC_ARM_REG_FPSCR,
]

STATE=0x250000
VFP=0x250080
SREGS=[getattr(arm, f'UC_ARM_REG_S{i}') for i in range(32)]

def packed(xs):return struct.pack(f'<{len(xs)}I',*xs)

def check(wasm, s3e):
    config=w.Config();config.consume_fuel=True
    engine=w.Engine(config);mod=w.Module(engine,wasm)
    assert not mod.imports, 'unexpected host dependency'
    image=load_image(s3e)
    rng=random.Random(2011)
    stacks=[STACK+0x100,STACK+0x104,STACK+0x1f000,STACK+0x20000,STACK+0x1fffc]
    stacks += [STACK+4*rng.randrange(64,0x8000) for _ in range(128-len(stacks))]
    for index,sp in enumerate(stacks):
        uc=Uc(UC_ARCH_ARM,UC_MODE_ARM);uc.mem_map(BASE,0x230000);uc.mem_write(BASE,image);uc.mem_map(STACK,0x20000)
        uc.reg_write(arm.UC_ARM_REG_C1_C0_2,0x00F00000);uc.reg_write(arm.UC_ARM_REG_FPEXC,0x40000000)
        regs=[rng.getrandbits(32) for _ in range(13)]+[sp,rng.getrandbits(32),ENTRY,0x1d3|(rng.getrandbits(32)&0xf80f0000),0]
        sf=[rng.getrandbits(32) for _ in SREGS]
        def write_regs(names,vals):
            for r,v in zip(names,vals):uc.reg_write(r,v)
        write_regs(REGS,regs);write_regs(SREGS,sf)
        store=w.Store(engine);store.set_fuel(5_000_000);ex=w.Instance(store,mod,[]).exports(store);memory=ex['memory']
        read=lambda a,n:bytes(memory.read(store,a,a+n))
        write=lambda a,d:memory.write(store,d,a)
        write(STATE,packed(regs));write(VFP,packed(sf))
        seed=rng.randbytes(12);uc.mem_write(BASE+0x20f774,seed);write(0x20f774,seed)
        initial_mapped=read(0,0x230000)
        dirty=set();counts=[0];stop=[FIRST]
        def count(uc,a,n,_):
            if a==stop[0]:uc.emu_stop()
            else:counts[0]+=1
        def record(uc,t,a,sz,val,_):
            if BASE<=a<BASE+0x230000:dirty.update(range(a-BASE,a-BASE+sz))
        uc.hook_add(UC_HOOK_CODE,count);uc.hook_add(UC_HOOK_MEM_WRITE,record)
        from unicorn import UC_HOOK_MEM_INVALID
        uc.hook_add(UC_HOOK_MEM_INVALID,lambda uc,t,a,sz,v,_:print(index,hex(sp),hex(a),hex(uc.reg_read(arm.UC_ARM_REG_PC)),counts) or False)
        def check_regs(stage, want_fp=False):
            wregs=struct.unpack('<18I',read(STATE,72)); ref=[uc.reg_read(r) for r in REGS]
            assert list(wregs)==ref, (index,hex(sp),stage,[(r,hex(x),hex(y)) for r,(x,y) in enumerate(zip(wregs,ref)) if x!=y])
            if want_fp:
                wr=struct.unpack('<32I',read(VFP,128)); rr=[uc.reg_read(r) for r in SREGS]
                assert list(wr)==rr, (index,hex(sp),stage,[(r,hex(x),hex(y)) for r,(x,y) in enumerate(zip(wr,rr)) if x!=y])
            assert read(0x230000,0x20000)==bytes(uc.mem_read(STACK,0x20000)), (index,stage,'stack')
        uc.emu_start(ENTRY,0,count=4096);assert counts[0]==20
        assert ex['start'](store)==FIRST;check_regs('start')
        descriptor=uc.reg_read(arm.UC_ARM_REG_R0); callbacks=rng.randbytes(12)
        uc.mem_write(descriptor,callbacks);write(0x230000+descriptor-STACK,callbacks)
        # Model the same registration boundary as upstream; these callbacks are not invoked by the slice.
        uc.reg_write(arm.UC_ARM_REG_R0,0);stop[0]=CHECKPOINT; counts[0]=0
        uc.emu_start(uc.reg_read(arm.UC_ARM_REG_LR),0,count=4096);assert counts[0]==38
        assert ex['resume'](store)==CHECKPOINT;check_regs('resume')
        assert read(STATE+0x48,12)==callbacks
        counts[0]=0;stop[0]=MALLOC;uc.emu_start(CHECKPOINT,0,count=4096)
        assert counts[0]==1447 and uc.reg_read(arm.UC_ARM_REG_PC)==MALLOC
        assert ex['run_constructor'](store)==MALLOC;check_regs('constructor',True)
        assert read(STATE+0x48,12)==callbacks
        # Check every reference write and detect unexpected extra writes to the mapped image.
        expected=bytearray(initial_mapped)
        for i in dirty:expected[i]=uc.mem_read(BASE+i,1)[0]
        mapped=read(0,0x230000)
        assert mapped==expected,(index,'image',[(hex(i),hex(a),hex(b)) for i,(a,b) in enumerate(zip(mapped,expected)) if a!=b][:25])
        assert ex['heap_used'](store)==0
        ptr=ex['heap_alloc'](store,32)
        assert ptr==0x09000008 and read(STATE+0x48,12)==callbacks
        ex['heap_free'](store,ptr)
        assert read(STATE+0x48,12)==callbacks
        try: ex['run_constructor'](store)
        except w.Trap: pass
        else: raise AssertionError('constructor phase can be replayed')
    store=w.Store(engine);store.set_fuel(100_000);ex=w.Instance(store,mod,[]).exports(store)
    try: ex['run_constructor'](store)
    except w.Trap:pass
    else:raise AssertionError('constructor can run out of order')
    ptr=ex['heap_alloc'](store,32); assert ptr==0x09000008
    ex['heap_free'](store,ptr);assert ex['heap_alloc'](store,32)==ptr
    print('PASS: 128/128 cases at all 3 checkpoints; CPU/VFP, stack and image writes agree; zero imports; replay/order traps and heap smoke passed.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('wasm',type=Path);p.add_argument('s3e',type=Path)
    a=p.parse_args();check(a.wasm.read_bytes(),a.s3e)
