;; PES 2011 XE3U: partial A32/T32 startup lifted to Wasm; NOT the game.
;; Original entry 0x4a1d2a20; boundary 0x4a000050 (s3eMemorySetUserMemMgr).
;; No runtime imports or JavaScript game code. start() stops before the Airplay
;; call and returns its original guest address. It is not currently resumable.
;; Memory ABI (little endian): state at 0x250000: r0..r15, then CPSR.
;; Write guest SP in [0x08000020,0x08020000] (4-byte aligned), LR and any
;; initial regs/flags; invoke start(). Calling twice requires resetting state.
;; Wasm memory offset = guest image address - 0x4a000000, or
;; guest stack address - 0x08000000 + 0x230000. Only needed words are seeded.
;; ABI constants are immutable exports. initial_sp is suggested, not preset.
(module
 (memory (export "memory") 38 38)
 (global (export "state_offset") i32 (i32.const 0x250000))
 (global (export "initial_sp") i32 (i32.const 0x0801f000))
 (global (export "boundary_pc") i32 (i32.const 0x4a000050))
 (func $map (param $a i32) (result i32)
  (if (result i32) (i32.lt_u (i32.sub (local.get $a) (i32.const 0x4a000000)) (i32.const 0x228db9))
   (then (i32.sub (local.get $a) (i32.const 0x4a000000)))
   (else
    (if (i32.ge_u (i32.sub (local.get $a) (i32.const 0x08000000)) (i32.const 0x1fffd)) (then unreachable))
    (i32.add (i32.sub (local.get $a) (i32.const 0x08000000)) (i32.const 0x230000)))))
 (func $ld (param $a i32) (result i32) (i32.load align=1 (call $map (local.get $a))))
 (func $st (param $a i32) (param $v i32) (i32.store align=1 (call $map (local.get $a)) (local.get $v)))
 (func (export "start") (result i32)
  (local $r0 i32) (local $r1 i32) (local $r2 i32) (local $r3 i32) (local $r5 i32)
  (local $sp i32) (local $lr i32) (local $psr i32) (local $tmp i32)
  (local.set $r2 (i32.load (i32.const 0x250008)))
  (local.set $r3 (i32.load (i32.const 0x25000c)))
  (local.set $sp (i32.load (i32.const 0x250034)))
  (local.set $lr (i32.load (i32.const 0x250038)))
  (local.set $psr (i32.load (i32.const 0x250040)))
  (if (i32.or (i32.and (local.get $sp) (i32.const 3)) (i32.gt_u (i32.sub (local.get $sp) (i32.const 0x08000020)) (i32.const 0x1ffe0))) (then unreachable))
  (if (i32.and (local.get $psr) (i32.const 0x01000220)) (then unreachable))
  ;; 4a1d2a20: push {r5,lr}
  (local.set $sp (i32.sub (local.get $sp) (i32.const 8)))
  (call $st (local.get $sp) (i32.load (i32.const 0x250014)))
  (call $st (i32.add (local.get $sp) (i32.const 4)) (local.get $lr))
  ;; 4a1d2a24–4a1d2a30: tst sp,#4; moveq r5,#0; movne r5,#1; subne sp,sp,#4
  (local.set $tmp (i32.and (local.get $sp) (i32.const 4)))
  (local.set $r5 (i32.shr_u (local.get $tmp) (i32.const 2)))
  (local.set $psr (i32.or (i32.and (local.get $psr) (i32.const 0x3fffffff)) (i32.shl (i32.eqz (local.get $tmp)) (i32.const 30))))
  (local.set $sp (i32.sub (local.get $sp) (local.get $tmp)))
  ;; 4a1d2a34: ldr r0,[pc,#0x58]; mov lr,pc; bx r0 (known Thumb target)
  (local.set $r0 (call $ld (i32.const 0x4a1d2a94)))
  (local.set $lr (i32.const 0x4a1d2a40))
  (if (i32.ne (local.get $r0) (i32.const 0x4a1897f1)) (then unreachable))
  ;; 4a1897f0: push {r3,lr}; ldr r1,[pc,#0x14]; mov r0,sp; str r0,[r1,#4]
  (local.set $sp (i32.sub (local.get $sp) (i32.const 8)))
  (call $st (local.get $sp) (local.get $r3))
  (call $st (i32.add (local.get $sp) (i32.const 4)) (local.get $lr))
  (local.set $r1 (call $ld (i32.const 0x4a189808)))
  (local.set $r0 (local.get $sp))
  (call $st (i32.add (local.get $r1) (i32.const 4)) (local.get $r0))
  ;; 4a1897f8: bl 0x4a1897a8; push {r1,r2,r3,lr}; ldr r1,[pc,#0x18]; mov r0,sp
  (local.set $lr (i32.const 0x4a1897fd))
  (local.set $sp (i32.sub (local.get $sp) (i32.const 16)))
  (call $st (local.get $sp) (local.get $r1))
  (call $st (i32.add (local.get $sp) (i32.const 4)) (local.get $r2))
  (call $st (i32.add (local.get $sp) (i32.const 8)) (local.get $r3))
  (call $st (i32.add (local.get $sp) (i32.const 12)) (local.get $lr))
  (local.set $r1 (call $ld (i32.const 0x4a1897c4)))
  (local.set $r0 (local.get $sp))
  ;; 4a1897ae: ldm r1,{r1,r2,r3}; stm r0!,{r1,r2,r3}; mov r0,sp
  (local.set $r3 (call $ld (i32.add (local.get $r1) (i32.const 8))))
  (local.set $r2 (call $ld (i32.add (local.get $r1) (i32.const 4))))
  (local.set $r1 (call $ld (local.get $r1)))
  (call $st (local.get $r0) (local.get $r1))
  (call $st (i32.add (local.get $r0) (i32.const 4)) (local.get $r2))
  (call $st (i32.add (local.get $r0) (i32.const 8)) (local.get $r3))
  (local.set $r0 (local.get $sp))
  ;; 4a1897b4: blx 0x4a000050, then return to the harness before the host call.
  ;; ARM state at boundary matches entry state (T bit clear).
  (local.set $lr (i32.const 0x4a1897b9))
  (i32.store (i32.const 0x250000) (local.get $r0))
  (i32.store (i32.const 0x250004) (local.get $r1))
  (i32.store (i32.const 0x250008) (local.get $r2))
  (i32.store (i32.const 0x25000c) (local.get $r3))
  (i32.store (i32.const 0x250014) (local.get $r5))
  (i32.store (i32.const 0x250034) (local.get $sp))
  (i32.store (i32.const 0x250038) (local.get $lr))
  (i32.store (i32.const 0x25003c) (i32.const 0x4a000050))
  (i32.store (i32.const 0x250040) (local.get $psr))
  (i32.const 0x4a000050))
 (data (i32.const 0x1d2a94) "\f1\97\18\4a")
 (data (i32.const 0x189808) "\60\d7\20\4a")
 (data (i32.const 0x1897c4) "\c4\a8\1e\4a")
 (data (i32.const 0x1ea8c4) "\a5\3c\19\4a\6d\3d\19\4a\71\38\19\4a")
 (data (i32.const 0x20d760) "\00\00\00\00\00\00\00\00\4e\6f\20\4a")
)
