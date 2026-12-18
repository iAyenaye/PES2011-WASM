"""Build-time PES2011 constructor lift. The output never decodes guest instructions."""
import json
import re
from pathlib import Path
from collections import defaultdict

BASE, ENTRY, END = 0x4a000000, 0x4a1d28f0, 0x4a00004c
STATE, VFP = 0x250000, 0x250080
ALIASES = dict(sp=13, lr=14, pc=15, ip=12, fp=11, sl=10, sb=9)
CONDS = dict(eq='(call $z)',ne='(i32.eqz (call $z))',hs='(call $c)',lo='(i32.eqz (call $c))',mi='(call $n)',pl='(i32.eqz (call $n))',ge='(i32.eq (call $n) (call $v))',lt='(i32.ne (call $n) (call $v))',le='(i32.or (call $z) (i32.ne (call $n) (call $v)))',
 hi='(i32.and (call $c) (i32.eqz (call $z)))',ls='(i32.or (i32.eqz (call $c)) (call $z))',gt='(i32.and (i32.eqz (call $z)) (i32.eq (call $n) (call $v)))')
OPS=set('add and asr b bic bl blx bx cmp ldr ldrb lsl lsr mov mvn orr pop push rsb str strb sub tst vcmpe vcvt vcvtr vldr vmls vmov vmrs vmul vneg vpop vpush vstr'.split())

def c(x): return f'(i32.const {x:#x})'
def op(o,a,b): return f'(i32.{o} {a} {b})'
def call(n,*args): return f'(call ${n}'+''.join(' '+v for v in args)+')'
def get(k): return f'(local.get ${k})'
def put(k,v): return f'(local.set ${k} {v})'
def load(off): return f'(i32.load {c(off)})'
def store(off,v): return f'(i32.store {c(off)} {v})'
def reg(r): return STATE+4*(ALIASES[r] if r in ALIASES else int(r[1:]))
def freg(r): return VFP+4*int(r[1:])
def fload(r): return f'(f32.load {c(freg(r))})'
def fstore(r,v): return f'(f32.store {c(freg(r))} {v})'
def split(m):
 b=m.split('.')[0]
 if b in OPS: return b,False,None
 if b[-1:]=='s' and b[:-1] in ('add','sub','mov','lsl','lsr','asr','and','orr','bic'):return b[:-1],True,None
 if b[-2:] in CONDS and b[:-2] in OPS:return b[:-2],False,b[-2:]
 raise ValueError(m)

def control(m,o):return split(m)[0] in ('b','bl','blx','bx') or (m=='pop' and 'pc' in o)

def lower(a,t,w,m,args,goto,indirect):
 b,flags,cond=split(m); q=re.split(r', (?![^\[]*\]|[^\{]*\})',args)
 def v(r):return c(int(r[1:],0)) if r.startswith('#') else c(a+(4 if t else 8)) if r=='pc' else load(reg(r))
 def shift(o,r,n):return call('shift_'+o,v(r),v(n))
 def shifted(r,s):return shift(s.split()[0],r,s.split()[1])
 def addr(s):
  p=s[1:-1].split(', '); x=c((a+4)&-4) if t and p[0]=='pc' else v(p[0]);
  return op('add',x,shifted(*p[1:]) if len(p)==3 else v(p[1])) if len(p)>1 else x
 out=[]
 if b in ('b','bl','blx','bx'):
  if b in ('bl','blx'):out.append(store(reg('lr'),c((a+w)|int(t))))
  if q[0].startswith('#'):out.append(goto(int(q[0][1:],0)))
  else:out += [put('target',v(q[0]))]+indirect(a)
 elif b in ('push','pop','vpush','vpop'):
  regs=q[0][1:-1].split(', '); fp=b.startswith('v')
  if fp:regs=[f's{int(d[1:])*2+i}' for d in regs for i in range(2)]
  n=c(4*len(regs)); push=b.endswith('push');out.append(put('x',op('sub',v('sp'),n) if push else v('sp')))
  for j,r in enumerate(regs):
   loc=op('add',get('x'),c(4*j))
   if push:out.append(call('st',loc,load(freg(r)) if fp else v(r)))
   elif r=='pc':out.append(put('target',call('ld',loc)))
   else:out.append(store(freg(r) if fp else reg(r),call('ld',loc)))
  out.append(store(reg('sp'),get('x') if push else op('add',get('x'),n)))
  if 'pc' in regs:out.extend(indirect(a))
 elif b=='strb':
  out.append(f'(i32.store8 {call("map",addr(q[1]))} {v(q[0])})')
 elif b in ('ldr','str','ldrb','vldr','vstr'):
  assert '!' not in args and not re.search(r'\],',args),'writeback/post-indexed addressing is not lowered'
  r=q[0]; off=freg(r) if b.startswith('v') else reg(r); loc=addr(q[1])
  if b in ('ldr','vldr'):out.append(store(off,call('ld',loc)))
  elif b=='ldrb':out.append(store(off,call('ld8',loc)))
  else:out.append(call('st',loc,load(off)))
 elif b=='vmov':
  d,s=q;out.append(store(freg(d) if d.startswith('s') else reg(d),load(freg(s)) if s.startswith('s') else v(s)))
 elif b in ('vmul','vmls','vneg','vcvt','vcvtr','vcmpe','vmrs'):
  if b in ('vmul','vmls'):
   p=call('rounded',f'(f64.mul (f64.promote_f32 {fload(q[1])}) (f64.promote_f32 {fload(q[2])}))')
   out.append(fstore(q[0],p if b=='vmul' else call('rounded',f'(f64.sub (f64.promote_f32 {fload(q[0])}) (f64.promote_f32 {p}))')))
  if b=='vneg':out.append(fstore(q[0],f'(f32.neg {fload(q[1])})'))
  if b=='vcvt':out.append(fstore(q[0],call('rounded',f'(f64.convert_i32_s {load(freg(q[1]))})')))
  if b=='vcvtr':out.append(store(freg(q[0]),call('round_int',fload(q[1]))))
  if b=='vcmpe':out.append(call('fcmp',*(fload(r) for r in q)))
  if b=='vmrs':out.append(call('flag_mask',c(0xf0000000),op('and',load(STATE+68),c(0xf0000000))))
 elif b in ('cmp','tst'):
  out.append(f'(drop {call("sub_flags",v(q[0]),v(q[1]))})' if b=='cmp' else call('nz',op('and',v(q[0]),v(q[1]))))
 else:
  r=q[0]
  if b in ('mov','mvn'):
   # C is untouched by 16-bit Thumb movs/mvns and by ARM movs/mvns of a plain register (shift #0).
   if flags:assert (t and w==2) or (len(q)==2 and not q[1].startswith('#')),'flag-setting mov/mvn form is not lowered (shifter carry)'
   val=shifted(*q[1:]) if len(q)==3 else v(q[1]);val=op('xor',val,c(-1)) if b=='mvn' else val
  else:
   x=v(q[1]) if len(q)>2 else v(r);y=shifted(*q[2:]) if len(q)>3 else v(q[-1]);
   if b=='rsb':x,y=y,x
   if b in ('lsl','lsr','asr'):
    val=call('shift_'+b,x,y)
    if flags:
     if q[-1].startswith('#'):
      # C is the last bit shifted out; LSLS #0 preserves C.
      n=int(q[-1][1:],0)
      if b=='lsl':assert 0<=n<=31
      else:assert 1<=n<=32
      if n:out.append(call('flag_mask',c(0x20000000),op('shl',op('and',op('shr_u',x,c(32-n if b=='lsl' else n-1)),c(1)),c(29))))
     else:
      assert t and w==2 and len(q)==2 and b in ('lsl','lsr'), 'flag-setting register shift form is not lowered'
      # Thumb register shifts use the low byte. Zero preserves C; >32 clears C.
      out.append(put('x',op('and',y,c(255))))
      n=get('x')
      bit=op('sub',c(32),n) if b=='lsl' else op('sub',n,c(1))
      carry=op('and',op('shr_u',x,bit),c(1))
      carry=op('shl',f'(select {carry} {c(0)} {op("le_u",n,c(32))})',c(29))
      out.append(f'(if {n} (then {call("flag_mask",c(0x20000000),carry)}))')
   elif flags and b in ('add','sub','rsb'):val=call('add_flags' if b=='add' else 'sub_flags',x,y);flags=False
   else:
    # Flag-setting logical ops leave C untouched (so N,Z only is exact) for the 16-bit Thumb
    # register forms; ARM-mode forms depend on the shifter carry, which is not lowered.
    if flags:assert t and w==2 and len(q)==2 and b in ('and','orr','bic'),f'flag-setting {b} form is not lowered'
    val=op(dict(and_='and',orr='or',add='add',sub='sub',rsb='sub',bic='and')[b if b!='and' else 'and_'],x,op('xor',y,c(-1)) if b=='bic' else y)
  out.append(store(reg(r),val))
  if flags:out.append(call('nz',v(r)))
 if cond:out=[f'(if {CONDS[cond]} (then',*(' '+s for s in out),'))']
 if control(m,args) and cond:out.append(goto(a+w))
 return out

def lift(old, image, cfg, *, entry=ENTRY, phase=2, export="run_constructor", include_helpers=True, end=END, next_phase=None, end_thumb=False):
 if next_phase is None:next_phase=3 if include_helpers else 6
 ins={i[0]:i for i in cfg['instructions']}; edges={int(k):v for k,v in cfg['edges'].items()}
 leaders={entry,end}
 for a,t,w,m,o in ins.values():
  if control(m,o):
   leaders.update(x for x,_ in edges[a]);
   if a+w in ins:leaders.add(a+w)
 blocks={a:[] for a in leaders}
 for a in leaders-{end}:
  start=a
  while True:
   i=ins[a];blocks[start].append(i);a+=i[2]
   if control(i[3],i[4]) or a in leaders:break
   if a not in ins:raise ValueError(f'no fallthrough at {a:x}')
 ascending=sorted(blocks); ids={a:i for i,a in enumerate(ascending)}
 def goto(a):return put('block',c(ids[a]))+' (br $dispatch)' if a in ids else f'(unreachable) ;; unlifted branch target {a:#x}'
 def indirect(a):
  return [f'(if {op("eq",get("target"),c(x|int(t)))} (then {goto(x)}))' for x,t in edges[a]]+['(unreachable)']
 prefix=old.strip()[:-1].replace('resume() models the registration and runs to 0x4a1d28f0, NOT the next import.', 'resume() preserves its checkpoint; run_constructor() advances to s3eMallocBase.').replace('image has only the literals used by these two blocks.','image contains only data needed by these startup slices.')
 out=[prefix]
 if include_helpers:
  out.extend([HELPERS,
 ' (global (export "malloc_boundary_pc") i32 (i32.const 0x4a00004c))',
 ' (global (export "vfp_offset") i32 (i32.const 0x250080))'])
 out.extend([
 f' (func (export "{export}") (result i32) (local $block i32) (local $x i32) (local $target i32)',
 f'  (if (i32.ne (global.get $phase) (i32.const {phase})) (then unreachable))',
 f'  (if (i32.ne (i32.load (i32.const 0x25003c)) (i32.const {entry:#x})) (then unreachable))',
 '  (if (i32.lt_u (i32.load (i32.const 0x250034)) (i32.const 0x0800007c)) (then unreachable))',
 '  (global.set $phase (i32.const 4)) ;; Do not replay after a partial run traps.',
 '  '+put('block',c(ids[entry])),'  (loop $dispatch'])
 out.extend(f'   (block $b{ids[a]}' for a in reversed(ascending))
 out.append(f'    (if (i32.ge_u (local.get $block) {c(len(ids))}) (then unreachable))')
 out.append('    (br_table '+' '.join(f'$b{ids[a]}' for a in ascending)+f' $b{ids[end]} (local.get $block))')
 for a in ascending:
  out.append(f'   ) ;; basic block {ids[a]}: {a:#010x}')
  if a==end:
   out.extend(('    '+store(reg('pc'),c(end)), f'    (call $flag_mask (i32.const 32) (i32.const {32 if end_thumb else 0}))',f'    (global.set $phase (i32.const {next_phase}))', '    (return '+c(end)+')'));continue
  for i in blocks[a]:
   out.append(f'    ;; {i[0]:08x} {"Thumb" if i[1] else "ARM"}: {i[3]} {i[4]}')
   out.extend('    '+s for s in lower(*i,goto,indirect))
  a,t,n,m,o=blocks[a][-1]
  if not control(m,o):out.append('    '+goto(a+n))
 out.extend(('  )','  (unreachable)',' )'))
 earlier=set()
 for a,s in re.findall(r'\(data \(i32.const (0x[\da-f]+)\) "([^"]*)"\)',prefix):
  assert len(s)%3==0;earlier.update(range(int(a,16),int(a,16)+len(s)//3))
 ranges=[]
 for i in sorted(i for i in cfg['read_offsets'] if i not in earlier and image[i]):
  if not ranges or i!=ranges[-1][1]:ranges.append([i,i+1])
  else:ranges[-1][1]+=1
 for a,b in ranges:
  lit=''.join(f'\\{n:02x}' for n in image[a:b]);out.append(f' (data (i32.const {a:#x}) "{lit}")')
 return '\n'.join(out+[')',''])

HELPERS=r"""
 (func $flag_mask (param $mask i32) (param $val i32)
  (i32.store (i32.const 0x250040) (i32.or (i32.and (i32.load (i32.const 0x250040)) (i32.xor (local.get $mask) (i32.const -1))) (local.get $val))))
 (func $nz_bits (param $a i32) (result i32)
  (i32.or (i32.and (local.get $a) (i32.const 0x80000000)) (i32.shl (i32.eqz (local.get $a)) (i32.const 30))))
 (func $nz (param $a i32) (call $flag_mask (i32.const 0xc0000000) (call $nz_bits (local.get $a))))
 (func $n (result i32) (i32.shr_u (i32.load (i32.const 0x250040)) (i32.const 31)))
 (func $z (result i32) (i32.and (i32.shr_u (i32.load (i32.const 0x250040)) (i32.const 30)) (i32.const 1)))
 (func $c (result i32) (i32.and (i32.shr_u (i32.load (i32.const 0x250040)) (i32.const 29)) (i32.const 1)))
 (func $v (result i32) (i32.and (i32.shr_u (i32.load (i32.const 0x250040)) (i32.const 28)) (i32.const 1)))
 (func $add_flags (param $a i32) (param $b i32) (result i32) (local $r i32)
  (local.set $r (i32.add (local.get $a) (local.get $b)))
  (call $flag_mask (i32.const 0xf0000000) (i32.or (call $nz_bits (local.get $r))
   (i32.or (i32.shl (i32.lt_u (local.get $r) (local.get $a)) (i32.const 29))
    (i32.and (i32.shr_u (i32.and (i32.xor (local.get $a) (local.get $r)) (i32.xor (local.get $b) (local.get $r))) (i32.const 3)) (i32.const 0x10000000)))))
  (local.get $r))
 (func $sub_flags (param $a i32) (param $b i32) (result i32) (local $r i32)
  (local.set $r (i32.sub (local.get $a) (local.get $b)))
  (call $flag_mask (i32.const 0xf0000000) (i32.or (call $nz_bits (local.get $r))
   (i32.or (i32.shl (i32.ge_u (local.get $a) (local.get $b)) (i32.const 29))
    (i32.and (i32.shr_u (i32.and (i32.xor (local.get $a) (local.get $b)) (i32.xor (local.get $a) (local.get $r))) (i32.const 3)) (i32.const 0x10000000)))))
  (local.get $r))
 (func $ld8 (param $a i32) (result i32) (i32.load8_u (call $map (local.get $a))))
 (func $shift_lsl (param $x i32) (param $n i32) (result i32)
  (local.set $n (i32.and (local.get $n) (i32.const 255)))
  (select (i32.shl (local.get $x) (local.get $n)) (i32.const 0) (i32.lt_u (local.get $n) (i32.const 32))))
 (func $shift_lsr (param $x i32) (param $n i32) (result i32)
  (local.set $n (i32.and (local.get $n) (i32.const 255)))
  (select (i32.shr_u (local.get $x) (local.get $n)) (i32.const 0) (i32.lt_u (local.get $n) (i32.const 32))))
 (func $shift_asr (param $x i32) (param $n i32) (result i32)
  (local.set $n (i32.and (local.get $n) (i32.const 255)))
  (i32.shr_s (local.get $x) (select (local.get $n) (i32.const 31) (i32.lt_u (local.get $n) (i32.const 32)))))
 ;; The verified path uses finite inputs and default rounding; not a general VFP implementation.
 (func $fp_inexact
  (i32.store (i32.const 0x250044) (i32.or (i32.load (i32.const 0x250044)) (i32.const 16))))
 (func $rounded (param $n f64) (result f32) (local $r f32)
  (local.set $r (f32.demote_f64 (local.get $n)))
  (if (f64.ne (f64.promote_f32 (local.get $r)) (local.get $n)) (then (call $fp_inexact)))
  (local.get $r))
 (func $round_int (param $x f32) (result i32) (local $r f32)
  (local.set $r (f32.nearest (local.get $x)))
  (if (f32.ne (local.get $x) (local.get $r)) (then (call $fp_inexact)))
  (i32.trunc_f32_s (local.get $r)))
 (func $fcmp (param $a f32) (param $b f32) (local $f i32)
  (local.set $f (i32.const 0x30000000))
  (if (f32.gt (local.get $a) (local.get $b)) (then (local.set $f (i32.const 0x20000000))))
  (if (f32.lt (local.get $a) (local.get $b)) (then (local.set $f (i32.const 0x80000000))))
  (if (f32.eq (local.get $a) (local.get $b)) (then (local.set $f (i32.const 0x60000000))))
  (i32.store (i32.const 0x250044) (i32.or (i32.and (i32.load (i32.const 0x250044)) (i32.const 0x0fffffff)) (local.get $f))))
"""
