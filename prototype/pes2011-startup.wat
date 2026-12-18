;; PES 2011 XE3U: partial ARM/Thumb startup lifted to WebAssembly.
;; start() still stops at 0x4a000050 (s3eMemorySetUserMemMgr).
;; resume() models the registration and runs to 0x4a1d28f0, NOT the next import.
;; Wasm state: r0..r15, CPSR, FPSCR at 0x250000, little endian. The private-to-
;; the-guest callback copy lives at 0x250048 (three ARM/Thumb function pointers).
;; Guest image is mapped at offset 0; guest stack at 0x230000. This partial
;; image has only the literals used by these two blocks. No runtime imports.
(module
 (memory (export "memory") 38 38)
 (global (export "state_offset") i32 (i32.const 0x250000))
 (global (export "initial_sp") i32 (i32.const 0x0801f000))
 (global (export "boundary_pc") i32 (i32.const 0x4a000050))
 (global (export "continuation_pc") i32 (i32.const 0x4a1d28f0))
 (global (export "registered_callbacks_offset") i32 (i32.const 0x250048))
 (global $phase (mut i32) (i32.const 0))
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
  (i32.store (i32.const 0x250048) (i32.const 0))
  (i32.store (i32.const 0x25004c) (i32.const 0))
  (i32.store (i32.const 0x250050) (i32.const 0))
  (global.set $phase (i32.const 1))
  (i32.const 0x4a000050))

 (func (export "resume") (result i32)
  (local $sp i32) (local $psr i32) (local $table i32) (local $arg i32)
  (local $r1 i32) (local $r2 i32) (local $r3 i32)
  (local $stackret i32) (local $entryret i32) (local $ctor_state i32)
  (local $cb0 i32) (local $cb1 i32) (local $cb2 i32)
  ;; Validate this static continuation before issuing any writes. CPSR.T
  ;; must be zero at the ARM import. Internal returns must match this lift.
  (if (i32.ne (global.get $phase) (i32.const 1)) (then unreachable))
  (if (i32.ne (i32.load (i32.const 0x25003c)) (i32.const 0x4a000050)) (then unreachable))
  (if (i32.ne (i32.load (i32.const 0x250038)) (i32.const 0x4a1897b9)) (then unreachable))
  (local.set $psr (i32.load (i32.const 0x250040)))
  (if (i32.and (local.get $psr) (i32.const 0x01000220)) (then unreachable))
  (local.set $sp (i32.load (i32.const 0x250034)))
  (if (i32.or (i32.and (local.get $sp) (i32.const 7))
              (i32.gt_u (i32.sub (local.get $sp) (i32.const 0x08000008)) (i32.const 0x1ffd8)))
   (then unreachable))
  (local.set $stackret (call $ld (i32.add (local.get $sp) (i32.const 12))))
  (local.set $entryret (call $ld (i32.add (local.get $sp) (i32.const 20))))
  (if (i32.ne (local.get $stackret) (i32.const 0x4a1897fd)) (then unreachable))
  (if (i32.ne (local.get $entryret) (i32.const 0x4a1d2a40)) (then unreachable))
  (local.set $table (call $ld (i32.const 0x4a193cdc)))
  (local.set $ctor_state (call $ld (i32.const 0x4a001834)))
  (if (i32.ne (local.get $table) (i32.const 0x4a20f774)) (then unreachable))
  (if (i32.ne (local.get $ctor_state) (i32.const 0x4a228d14)) (then unreachable))

  ;; s3eMemorySetUserMemMgr, this startup path only: register a by-value copy
  ;; of the three words pointed to by r0, not a pointer to the stack frame.
  ;; The native Airplay implementation is not part of this Wasm; callback
  ;; invocation and allocation are not implemented here.
  (local.set $arg (i32.load (i32.const 0x250000)))
  (if (i32.ne (local.get $arg) (local.get $sp)) (then unreachable))
  (local.set $cb0 (call $ld (local.get $arg)))
  (local.set $cb1 (call $ld (i32.add (local.get $arg) (i32.const 4))))
  (local.set $cb2 (call $ld (i32.add (local.get $arg) (i32.const 8))))
  (i32.store (i32.const 0x250048) (local.get $cb0))
  (i32.store (i32.const 0x25004c) (local.get $cb1))
  (i32.store (i32.const 0x250050) (local.get $cb2))

  ;; 4a1897b8: movs r0,#0; bl 4a193cc4. The zero arg fixes the branch there.
  ;; push {r4}; load three defaults at table - 12; write the table; pop {r4}.
  (call $st (i32.sub (local.get $sp) (i32.const 4)) (i32.load (i32.const 0x250010)))
  (local.set $r1 (call $ld (i32.sub (local.get $table) (i32.const 12))))
  (local.set $r2 (call $ld (i32.sub (local.get $table) (i32.const 8))))
  (local.set $r3 (call $ld (i32.sub (local.get $table) (i32.const 4))))
  (call $st (local.get $table) (local.get $r1))
  (call $st (i32.add (local.get $table) (i32.const 4)) (local.get $r2))
  (call $st (i32.add (local.get $table) (i32.const 8)) (local.get $r3))
  ;; movs r0,#0; bx lr; unwind both wrappers (4a18980c solely bx lr).
  ;; After restoring the outer frame, r3 contains the ARM return address.
  (local.set $r3 (local.get $entryret))
  (local.set $sp (i32.add (local.get $sp) (i32.const 24)))
  ;; 4a1d2a40: call a leaf that sets r0=r1=0, then BLX 4a00046c.
  ;; 4a00046c: push {r0,r1,r2,r3,r4,lr} (reuses the same 24 bytes).
  (local.set $sp (i32.sub (local.get $sp) (i32.const 24)))
  (call $st (local.get $sp) (i32.const 0))
  (call $st (i32.add (local.get $sp) (i32.const 4)) (i32.const 0))
  (call $st (i32.add (local.get $sp) (i32.const 8)) (local.get $r2))
  (call $st (i32.add (local.get $sp) (i32.const 12)) (local.get $r3))
  (call $st (i32.add (local.get $sp) (i32.const 16)) (i32.load (i32.const 0x250010)))
  (call $st (i32.add (local.get $sp) (i32.const 20)) (i32.const 0x4a1d2a48))
  ;; 4a1e456c: mov r0,#0x03000000; vmsr fpscr,r0; bx lr.
  ;; FPSCR is tracked as guest state. No guest floating-point math runs here.
  (i32.store (i32.const 0x250044) (i32.const 0x03000000))
  ;; 4a001828: load constructor state pointer; bx lr. Back in Thumb:
  ;; movs r4,r0; movs r0,#0; movs r1,#0; blx 4a1d28f0 (ARM).
  ;; That last MOVS gives N=0,Z=1; C=1,V=0 from the earlier SUBS r0,#12.
  (i32.store (i32.const 0x250000) (i32.const 0))
  (i32.store (i32.const 0x250004) (i32.const 0))
  (i32.store (i32.const 0x250008) (local.get $r2))
  (i32.store (i32.const 0x25000c) (local.get $r3))
  (i32.store (i32.const 0x250010) (local.get $ctor_state))
  (i32.store (i32.const 0x250034) (local.get $sp))
  (i32.store (i32.const 0x250038) (i32.const 0x4a000481))
  (i32.store (i32.const 0x25003c) (i32.const 0x4a1d28f0))
  (i32.store (i32.const 0x250040) (i32.or (i32.and (local.get $psr) (i32.const 0x0fffffff)) (i32.const 0x60000000)))
  (global.set $phase (i32.const 2))
  (i32.const 0x4a1d28f0))
 (data (i32.const 0x193cdc) "\74\f7\20\4a")
 (data (i32.const 0x001834) "\14\8d\22\4a")
 (data (i32.const 0x20f768) "\4c\00\00\4a\54\00\00\4a\48\00\00\4a\4c\00\00\4a\54\00\00\4a\48\00\00\4a")
 (data (i32.const 0x1d2a94) "\f1\97\18\4a")
 (data (i32.const 0x189808) "\60\d7\20\4a")
 (data (i32.const 0x1897c4) "\c4\a8\1e\4a")
 (data (i32.const 0x1ea8c4) "\a5\3c\19\4a\6d\3d\19\4a\71\38\19\4a")
 (data (i32.const 0x20d760) "\00\00\00\00\00\00\00\00\4e\6f\20\4a")
)
