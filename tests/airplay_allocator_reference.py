#!/usr/bin/env python3
"""Probe the pinned Airplay allocator offline; observations are not Wasm parity tests."""
import argparse, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'constructor'))
import airplay_reference as ar
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC

def main(s3e,runtime):
 u=ar.arm_instance(ar.load_image(s3e),ar.load_runtime(runtime)); ar.boot(u)
 assert u.reg_read(UC_ARM_REG_PC)==ar.MALLOC
 sentinel=ar.BASE+0x391
 def malloc(n):
  u.reg_write(UC_ARM_REG_R0,n);u.reg_write(UC_ARM_REG_LR,sentinel);hit=[]
  def stop(uc,addr,size,_):
   if addr==(sentinel&~1):hit.append(addr);uc.emu_stop()
  h=u.hook_add(UC_HOOK_CODE,stop)
  try:u.emu_start(ar.EXTERNALS[ar.MALLOC],0,count=250000)
  finally:u.hook_del(h)
  assert hit,f'allocator did not return for {n:#x}'
  return u.reg_read(UC_ARM_REG_R0)
 out=[]
 for n in (0xa00,0x10,0x90,0x2c,0x18,0x8):
  p=malloc(n);out.append((n,p));print(f'malloc({n:#x}) -> {p:#010x}')
 assert out[0]==(0xa00,0x09001008),out
 print('PASS: first constructor-sized allocation matches the pinned ARM reference run.')
 print('Other addresses are observations only; no Wasm allocator equivalence is claimed.')
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('s3e',type=Path);p.add_argument('runtime',type=Path);a=p.parse_args();main(a.s3e,a.runtime)
