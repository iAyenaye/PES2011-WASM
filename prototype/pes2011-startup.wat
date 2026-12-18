;; PES 2011 XE3U: partial ARM/Thumb startup lifted to WebAssembly.
;; start() still stops at 0x4a000050 (s3eMemorySetUserMemMgr).
;; resume() preserves its checkpoint; run_constructor() advances to s3eMallocBase.
;; Wasm state: r0..r15, CPSR, FPSCR at 0x250000, little endian. The private-to-
;; the-guest callback copy lives at 0x250048 (three ARM/Thumb function pointers).
;; Guest image is mapped at offset 0; guest stack at 0x230000. This partial
;; image contains only data needed by these startup slices. No runtime imports.
(module
 (memory (export "memory") 64 64)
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
    ;; Synthetic heap guest addresses map to a reserved 1 MiB Wasm region.
    (if (i32.lt_u (i32.sub (local.get $a) (i32.const 0x09000000)) (i32.const 0x00100000))
     (then (return (i32.add (i32.const 0x300000) (i32.sub (local.get $a) (i32.const 0x09000000))))))
    (if (i32.ge_u (i32.sub (local.get $a) (i32.const 0x08000000)) (i32.const 0x1fffd)) (then unreachable))
    (i32.add (i32.sub (local.get $a) (i32.const 0x08000000)) (i32.const 0x230000)))))
 ;; Standalone heap shim, not yet called by the constructor or s3eMallocBase.
 ;; Cursor at 0x250058; free-list head at 0x25005c; heap offsets 0x300000..0x400000.
 (global (export "heap_guest_base") i32 (i32.const 0x09000000))
 (global (export "heap_wasm_offset") i32 (i32.const 0x300000))
 (global (export "heap_capacity") i32 (i32.const 0x00100000))
 (func (export "heap_used") (result i32)
  (local $cursor i32)
  (local.set $cursor (i32.load (i32.const 0x250058)))
  (if (i32.eqz (local.get $cursor)) (then (return (i32.const 0))))
  (i32.sub (local.get $cursor) (i32.const 0x300000)))
 (func (export "heap_alloc") (param $n i32) (result i32)
  (local $size i32) (local $need i32) (local $cursor i32)
  (local $head i32) (local $prev i32) (local $cur i32)
  (local $next i32) (local $block i32)
  ;; 8-byte alignment, 8-byte header, bounded requests.
  (if (i32.gt_u (local.get $n) (i32.const 0xffff0)) (then unreachable))
  (local.set $size (select (local.get $n) (i32.const 1) (i32.ne (local.get $n) (i32.const 0))))
  (local.set $size (i32.and (i32.add (local.get $size) (i32.const 7)) (i32.const -8)))
  (local.set $need (i32.add (local.get $size) (i32.const 8)))
  (local.set $cursor (i32.load (i32.const 0x250058)))
  (if (i32.eqz (local.get $cursor))
   (then (local.set $cursor (i32.const 0x300000)) (i32.store (i32.const 0x250058) (local.get $cursor))))
  ;; First fit in the free list. Reuses the whole block (no splitting/coalescing yet).
  (local.set $head (i32.load (i32.const 0x25005c)))
  (local.set $prev (i32.const 0))
  (local.set $cur (local.get $head))
  (block $search_done
   (loop $search
    (br_if $search_done (i32.eqz (local.get $cur)))
    (local.set $block (i32.and (i32.load (local.get $cur)) (i32.const -2)))
    (local.set $next (i32.load (i32.add (local.get $cur) (i32.const 4))))
    (if (i32.ge_u (local.get $block) (local.get $need))
     (then
      (if (i32.eqz (local.get $prev))
       (then (i32.store (i32.const 0x25005c) (local.get $next)))
       (else (i32.store (i32.add (local.get $prev) (i32.const 4)) (local.get $next))))
      (i32.store (local.get $cur) (i32.or (local.get $block) (i32.const 1)))
      (i32.store (i32.add (local.get $cur) (i32.const 4)) (i32.const 0))
      (return (i32.add (i32.const 0x09000008) (i32.sub (local.get $cur) (i32.const 0x300000)))))
    )
    (local.set $prev (local.get $cur))
    (local.set $cur (local.get $next))
    (br $search)))
  ;; Bump allocation; check end before touching the reserved region.
  (if (i32.gt_u (i32.add (local.get $cursor) (local.get $need)) (i32.const 0x400000)) (then unreachable))
  (i32.store (i32.const 0x250058) (i32.add (local.get $cursor) (local.get $need)))
  (i32.store (local.get $cursor) (i32.or (local.get $need) (i32.const 1)))
  (i32.store (i32.add (local.get $cursor) (i32.const 4)) (i32.const 0))
  (i32.add (i32.const 0x09000008) (i32.sub (local.get $cursor) (i32.const 0x300000)))
 )
 (func (export "heap_free") (param $ptr i32)
  (local $off i32) (local $cursor i32) (local $scan i32)
  (local $size i32) (local $head i32)
  (if (i32.lt_u (local.get $ptr) (i32.const 0x09000008)) (then unreachable))
  (if (i32.ge_u (local.get $ptr) (i32.const 0x09100000)) (then unreachable))
  (if (i32.ne (i32.and (local.get $ptr) (i32.const 7)) (i32.const 0)) (then unreachable))
  (local.set $off (i32.add (i32.const 0x300000) (i32.sub (local.get $ptr) (i32.const 0x09000008))))
  (local.set $cursor (i32.load (i32.const 0x250058)))
  (if (i32.eqz (local.get $cursor)) (then unreachable))
  ;; Accept only exact live allocation starts; this catches interior and double frees.
  (local.set $scan (i32.const 0x300000))
  (block $not_found
   (loop $walk
    (if (i32.ge_u (local.get $scan) (local.get $cursor)) (then (br $not_found)))
    (local.set $size (i32.load (local.get $scan)))
    (local.set $size (i32.and (local.get $size) (i32.const -2)))
    (if (i32.lt_u (local.get $size) (i32.const 16)) (then unreachable))
    (if (i32.ne (i32.and (local.get $size) (i32.const 7)) (i32.const 0)) (then unreachable))
    (if (i32.gt_u (i32.add (local.get $scan) (local.get $size)) (local.get $cursor)) (then unreachable))
    (if (i32.eq (local.get $scan) (local.get $off))
     (then
      (if (i32.eqz (i32.and (i32.load (local.get $scan)) (i32.const 1))) (then unreachable))
      (local.set $head (i32.load (i32.const 0x25005c)))
      (i32.store (local.get $scan) (local.get $size))
      (i32.store (i32.add (local.get $scan) (i32.const 4)) (local.get $head))
      (i32.store (i32.const 0x25005c) (local.get $scan))
      (return)))
    (local.set $scan (i32.add (local.get $scan) (local.get $size)))
    (br $walk)))
  unreachable)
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

 (global (export "malloc_boundary_pc") i32 (i32.const 0x4a00004c))
 (global (export "vfp_offset") i32 (i32.const 0x250080))
 (func (export "run_constructor") (result i32) (local $block i32) (local $x i32) (local $target i32)
  (if (i32.ne (global.get $phase) (i32.const 2)) (then unreachable))
  (if (i32.ne (i32.load (i32.const 0x25003c)) (i32.const 0x4a1d28f0)) (then unreachable))
  (if (i32.lt_u (i32.load (i32.const 0x250034)) (i32.const 0x0800007c)) (then unreachable))
  (global.set $phase (i32.const 4)) ;; Do not replay after a partial run traps.
  (local.set $block (i32.const 0x2d))
  (loop $dispatch
   (block $b49
   (block $b48
   (block $b47
   (block $b46
   (block $b45
   (block $b44
   (block $b43
   (block $b42
   (block $b41
   (block $b40
   (block $b39
   (block $b38
   (block $b37
   (block $b36
   (block $b35
   (block $b34
   (block $b33
   (block $b32
   (block $b31
   (block $b30
   (block $b29
   (block $b28
   (block $b27
   (block $b26
   (block $b25
   (block $b24
   (block $b23
   (block $b22
   (block $b21
   (block $b20
   (block $b19
   (block $b18
   (block $b17
   (block $b16
   (block $b15
   (block $b14
   (block $b13
   (block $b12
   (block $b11
   (block $b10
   (block $b9
   (block $b8
   (block $b7
   (block $b6
   (block $b5
   (block $b4
   (block $b3
   (block $b2
   (block $b1
   (block $b0
    (if (i32.ge_u (local.get $block) (i32.const 0x32)) (then unreachable))
    (br_table $b0 $b1 $b2 $b3 $b4 $b5 $b6 $b7 $b8 $b9 $b10 $b11 $b12 $b13 $b14 $b15 $b16 $b17 $b18 $b19 $b20 $b21 $b22 $b23 $b24 $b25 $b26 $b27 $b28 $b29 $b30 $b31 $b32 $b33 $b34 $b35 $b36 $b37 $b38 $b39 $b40 $b41 $b42 $b43 $b44 $b45 $b46 $b47 $b48 $b49 $b0 (local.get $block))
   ) ;; basic block 0: 0x4a00004c
    (i32.store (i32.const 0x25003c) (i32.const 0x4a00004c))
    (call $flag_mask (i32.const 32) (i32.const 0))
    (global.set $phase (i32.const 3))
    (return (i32.const 0x4a00004c))
   ) ;; basic block 1: 0x4a000480
    ;; 4a000480 Thumb: adds r0, r0, #1
    (i32.store (i32.const 0x250000) (call $add_flags (i32.load (i32.const 0x250000)) (i32.const 0x1)))
    ;; 4a000482 Thumb: str r0, [r4, #4]
    (call $st (i32.add (i32.load (i32.const 0x250010)) (i32.const 0x4)) (i32.load (i32.const 0x250000)))
    ;; 4a000484 Thumb: movs r0, #0
    (i32.store (i32.const 0x250000) (i32.const 0x0))
    (call $nz (i32.load (i32.const 0x250000)))
    ;; 4a000486 Thumb: movs r1, #0
    (i32.store (i32.const 0x250004) (i32.const 0x0))
    (call $nz (i32.load (i32.const 0x250004)))
    ;; 4a000488 Thumb: blx #0x4a1d2938
    (i32.store (i32.const 0x250038) (i32.const 0x4a00048d))
    (local.set $block (i32.const 0x2f)) (br $dispatch)
   ) ;; basic block 2: 0x4a00048c
    ;; 4a00048c Thumb: str r0, [r4, #0xc]
    (call $st (i32.add (i32.load (i32.const 0x250010)) (i32.const 0xc)) (i32.load (i32.const 0x250000)))
    ;; 4a00048e Thumb: movs r0, #0
    (i32.store (i32.const 0x250000) (i32.const 0x0))
    (call $nz (i32.load (i32.const 0x250000)))
    ;; 4a000490 Thumb: movs r1, #0
    (i32.store (i32.const 0x250004) (i32.const 0x0))
    (call $nz (i32.load (i32.const 0x250004)))
    ;; 4a000492 Thumb: blx #0x4a1d28a8
    (i32.store (i32.const 0x250038) (i32.const 0x4a000497))
    (local.set $block (i32.const 0x2b)) (br $dispatch)
   ) ;; basic block 3: 0x4a000496
    ;; 4a000496 Thumb: str r0, [r4, #0x10]
    (call $st (i32.add (i32.load (i32.const 0x250010)) (i32.const 0x10)) (i32.load (i32.const 0x250000)))
    ;; 4a000498 Thumb: bl #0x4a0017d4
    (i32.store (i32.const 0x250038) (i32.const 0x4a00049d))
    (local.set $block (i32.const 0x4)) (br $dispatch)
   ) ;; basic block 4: 0x4a0017d4
    ;; 4a0017d4 Thumb: push {r4, r5, r6, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x10)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250014)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x250018)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a0017d6 Thumb: ldr r4, [pc, #0x18]
    (i32.store (i32.const 0x250010) (call $ld (i32.add (i32.const 0x4a0017d8) (i32.const 0x18))))
    ;; 4a0017d8 Thumb: add r4, pc
    (i32.store (i32.const 0x250010) (i32.add (i32.load (i32.const 0x250010)) (i32.const 0x4a0017dc)))
    ;; 4a0017da Thumb: ldr r5, [pc, #0x18]
    (i32.store (i32.const 0x250014) (call $ld (i32.add (i32.const 0x4a0017dc) (i32.const 0x18))))
    ;; 4a0017dc Thumb: add r5, pc
    (i32.store (i32.const 0x250014) (i32.add (i32.load (i32.const 0x250014)) (i32.const 0x4a0017e0)))
    ;; 4a0017de Thumb: b #0x4a0017e8
    (local.set $block (i32.const 0x6)) (br $dispatch)
   ) ;; basic block 5: 0x4a0017e0
    ;; 4a0017e0 Thumb: ldr r0, [r4]
    (i32.store (i32.const 0x250000) (call $ld (i32.load (i32.const 0x250010))))
    ;; 4a0017e2 Thumb: adds r0, r0, r4
    (i32.store (i32.const 0x250000) (call $add_flags (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250010))))
    ;; 4a0017e4 Thumb: blx r0
    (i32.store (i32.const 0x250038) (i32.const 0x4a0017e7))
    (local.set $target (i32.load (i32.const 0x250000)))
    (if (i32.eq (local.get $target) (i32.const 0x4a139ca8)) (then (local.set $block (i32.const 0x21)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 6: 0x4a0017e8
    ;; 4a0017e8 Thumb: cmp r4, r5
    (drop (call $sub_flags (i32.load (i32.const 0x250010)) (i32.load (i32.const 0x250014))))
    ;; 4a0017ea Thumb: bne #0x4a0017e0
    (if (i32.eqz (call $z)) (then
     (local.set $block (i32.const 0x5)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a0017ec
   ) ;; basic block 7: 0x4a12ab3c
    ;; 4a12ab3c ARM: b #0x4a193c9c
    (local.set $block (i32.const 0x29)) (br $dispatch)
   ) ;; basic block 8: 0x4a12b1a0
    ;; 4a12b1a0 ARM: push {r4, r5, r6, r7, r8, sl, fp, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x20)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250014)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x250018)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x25001c)))
    (call $st (i32.add (local.get $x) (i32.const 0x10)) (i32.load (i32.const 0x250020)))
    (call $st (i32.add (local.get $x) (i32.const 0x14)) (i32.load (i32.const 0x250028)))
    (call $st (i32.add (local.get $x) (i32.const 0x18)) (i32.load (i32.const 0x25002c)))
    (call $st (i32.add (local.get $x) (i32.const 0x1c)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a12b1a4 ARM: vmov r2, s0
    (i32.store (i32.const 0x250008) (i32.load (i32.const 0x250080)))
    ;; 4a12b1a8 ARM: cmp r2, #0x39800000
    (drop (call $sub_flags (i32.load (i32.const 0x250008)) (i32.const 0x39800000)))
    ;; 4a12b1ac ARM: vstrle s0, [r0]
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (call $st (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250080)))
    ))
    ;; 4a12b1b0 ARM: vldrle s0, [pc, #0x11c]
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.const 0x4a12b1b8) (i32.const 0x11c))))
    ))
    ;; 4a12b1b4 ARM: ble #0x4a12b2cc
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (unreachable) ;; unlifted branch target 0x4a12b2cc
    ))
    (local.set $block (i32.const 0x9)) (br $dispatch)
   ) ;; basic block 9: 0x4a12b1b8
    ;; 4a12b1b8 ARM: bic r3, r2, #0xff000000
    (i32.store (i32.const 0x25000c) (i32.and (i32.load (i32.const 0x250008)) (i32.xor (i32.const 0xff000000) (i32.const -0x1))))
    ;; 4a12b1bc ARM: lsl r2, r2, #1
    (i32.store (i32.const 0x250008) (call $shift_lsl (i32.load (i32.const 0x250008)) (i32.const 0x1)))
    ;; 4a12b1c0 ARM: orr r3, r3, #0x800000
    (i32.store (i32.const 0x25000c) (i32.or (i32.load (i32.const 0x25000c)) (i32.const 0x800000)))
    ;; 4a12b1c4 ARM: lsr r2, r2, #0x18
    (i32.store (i32.const 0x250008) (call $shift_lsr (i32.load (i32.const 0x250008)) (i32.const 0x18)))
    ;; 4a12b1c8 ARM: subs ip, r2, #0x7f
    (i32.store (i32.const 0x250030) (call $sub_flags (i32.load (i32.const 0x250008)) (i32.const 0x7f)))
    ;; 4a12b1cc ARM: movpl r7, #0
    (if (i32.eqz (call $n)) (then
     (i32.store (i32.const 0x25001c) (i32.const 0x0))
    ))
    ;; 4a12b1d0 ARM: lsl r5, r3, #5
    (i32.store (i32.const 0x250014) (call $shift_lsl (i32.load (i32.const 0x25000c)) (i32.const 0x5)))
    ;; 4a12b1d4 ARM: mov r3, #0
    (i32.store (i32.const 0x25000c) (i32.const 0x0))
    ;; 4a12b1d8 ARM: mov r2, #0x20000000
    (i32.store (i32.const 0x250008) (i32.const 0x20000000))
    ;; 4a12b1dc ARM: movpl ip, r7
    (if (i32.eqz (call $n)) (then
     (i32.store (i32.const 0x250030) (i32.load (i32.const 0x25001c)))
    ))
    ;; 4a12b1e0 ARM: bpl #0x4a12b248
    (if (i32.eqz (call $n)) (then
     (local.set $block (i32.const 0xd)) (br $dispatch)
    ))
    (local.set $block (i32.const 0xa)) (br $dispatch)
   ) ;; basic block 10: 0x4a12b1e4
    ;; 4a12b1e4 ARM: ldr lr, [pc, #0xec]
    (i32.store (i32.const 0x250038) (call $ld (i32.add (i32.const 0x4a12b1ec) (i32.const 0xec))))
    ;; 4a12b1e8 ARM: add lr, pc, lr
    (i32.store (i32.const 0x250038) (i32.add (i32.const 0x4a12b1f0) (i32.load (i32.const 0x250038))))
    ;; 4a12b1ec ARM: mov r4, #1
    (i32.store (i32.const 0x250010) (i32.const 0x1))
    ;; 4a12b1f0 ARM: sub lr, lr, ip, lsl #3
    (i32.store (i32.const 0x250038) (i32.sub (i32.load (i32.const 0x250038)) (call $shift_lsl (i32.load (i32.const 0x250030)) (i32.const 0x3))))
    ;; 4a12b1f4 ARM: ldr r7, [lr, #-4]
    (i32.store (i32.const 0x25001c) (call $ld (i32.add (i32.load (i32.const 0x250038)) (i32.const -0x4))))
    ;; 4a12b1f8 ARM: ldr lr, [lr, #-8]
    (i32.store (i32.const 0x250038) (call $ld (i32.add (i32.load (i32.const 0x250038)) (i32.const -0x8))))
    ;; 4a12b1fc ARM: add ip, ip, r7
    (i32.store (i32.const 0x250030) (i32.add (i32.load (i32.const 0x250030)) (i32.load (i32.const 0x25001c))))
    ;; 4a12b200 ARM: rsb ip, ip, #0
    (i32.store (i32.const 0x250030) (i32.sub (i32.const 0x0) (i32.load (i32.const 0x250030))))
    ;; 4a12b204 ARM: rsb lr, lr, r5, lsl #1
    (i32.store (i32.const 0x250038) (i32.sub (call $shift_lsl (i32.load (i32.const 0x250014)) (i32.const 0x1)) (i32.load (i32.const 0x250038))))
    ;; 4a12b208 ARM: asr r5, lr, ip
    (i32.store (i32.const 0x250014) (call $shift_asr (i32.load (i32.const 0x250038)) (i32.load (i32.const 0x250030))))
    ;; 4a12b20c ARM: mov ip, #0
    (i32.store (i32.const 0x250030) (i32.const 0x0))
    ;; 4a12b210 ARM: b #0x4a12b240
    (local.set $block (i32.const 0xc)) (br $dispatch)
   ) ;; basic block 11: 0x4a12b214
    ;; 4a12b214 ARM: lsl lr, r4, ip
    (i32.store (i32.const 0x250038) (call $shift_lsl (i32.load (i32.const 0x250010)) (i32.load (i32.const 0x250030))))
    ;; 4a12b218 ARM: tst lr, #0xd1
    (call $nz (i32.and (i32.load (i32.const 0x250038)) (i32.const 0xd1)))
    ;; 4a12b21c ARM: lsl lr, ip, #1
    (i32.store (i32.const 0x250038) (call $shift_lsl (i32.load (i32.const 0x250030)) (i32.const 0x1)))
    ;; 4a12b220 ARM: add ip, ip, #1
    (i32.store (i32.const 0x250030) (i32.add (i32.load (i32.const 0x250030)) (i32.const 0x1)))
    ;; 4a12b224 ARM: asr lr, r3, lr
    (i32.store (i32.const 0x250038) (call $shift_asr (i32.load (i32.const 0x25000c)) (i32.load (i32.const 0x250038))))
    ;; 4a12b228 ARM: addeq lr, lr, r2
    (if (call $z) (then
     (i32.store (i32.const 0x250038) (i32.add (i32.load (i32.const 0x250038)) (i32.load (i32.const 0x250008))))
    ))
    ;; 4a12b22c ARM: subeq r2, r3, r2
    (if (call $z) (then
     (i32.store (i32.const 0x250008) (i32.sub (i32.load (i32.const 0x25000c)) (i32.load (i32.const 0x250008))))
    ))
    ;; 4a12b230 ARM: subne lr, r2, lr
    (if (i32.eqz (call $z)) (then
     (i32.store (i32.const 0x250038) (i32.sub (i32.load (i32.const 0x250008)) (i32.load (i32.const 0x250038))))
    ))
    ;; 4a12b234 ARM: addne r2, r2, r3
    (if (i32.eqz (call $z)) (then
     (i32.store (i32.const 0x250008) (i32.add (i32.load (i32.const 0x250008)) (i32.load (i32.const 0x25000c))))
    ))
    ;; 4a12b238 ARM: lsl r3, r2, #1
    (i32.store (i32.const 0x25000c) (call $shift_lsl (i32.load (i32.const 0x250008)) (i32.const 0x1)))
    ;; 4a12b23c ARM: mov r2, lr
    (i32.store (i32.const 0x250008) (i32.load (i32.const 0x250038)))
    (local.set $block (i32.const 0xc)) (br $dispatch)
   ) ;; basic block 12: 0x4a12b240
    ;; 4a12b240 ARM: cmp ip, r7
    (drop (call $sub_flags (i32.load (i32.const 0x250030)) (i32.load (i32.const 0x25001c))))
    ;; 4a12b244 ARM: blt #0x4a12b214
    (if (i32.ne (call $n) (call $v)) (then
     (local.set $block (i32.const 0xb)) (br $dispatch)
    ))
    (local.set $block (i32.const 0xd)) (br $dispatch)
   ) ;; basic block 13: 0x4a12b248
    ;; 4a12b248 ARM: mov lr, #0
    (i32.store (i32.const 0x250038) (i32.const 0x0))
    ;; 4a12b24c ARM: mov r6, lr
    (i32.store (i32.const 0x250018) (i32.load (i32.const 0x250038)))
    ;; 4a12b250 ARM: ldr fp, [pc, #0x84]
    (i32.store (i32.const 0x25002c) (call $ld (i32.add (i32.const 0x4a12b258) (i32.const 0x84))))
    ;; 4a12b254 ARM: lsl r4, ip, #1
    (i32.store (i32.const 0x250010) (call $shift_lsl (i32.load (i32.const 0x250030)) (i32.const 0x1)))
    ;; 4a12b258 ARM: add fp, pc, fp
    (i32.store (i32.const 0x25002c) (i32.add (i32.const 0x4a12b260) (i32.load (i32.const 0x25002c))))
    (local.set $block (i32.const 0xe)) (br $dispatch)
   ) ;; basic block 14: 0x4a12b25c
    ;; 4a12b25c ARM: lsls r5, r5, #1
    (call $flag_mask (i32.const 0x20000000) (i32.shl (i32.and (i32.shr_u (i32.load (i32.const 0x250014)) (i32.const 0x1f)) (i32.const 0x1)) (i32.const 0x1d)))
    (i32.store (i32.const 0x250014) (call $shift_lsl (i32.load (i32.const 0x250014)) (i32.const 0x1)))
    (call $nz (i32.load (i32.const 0x250014)))
    ;; 4a12b260 ARM: asr r8, r3, r4
    (i32.store (i32.const 0x250020) (call $shift_asr (i32.load (i32.const 0x25000c)) (i32.load (i32.const 0x250010))))
    ;; 4a12b264 ARM: addmi r8, r8, r2
    (if (call $n) (then
     (i32.store (i32.const 0x250020) (i32.add (i32.load (i32.const 0x250020)) (i32.load (i32.const 0x250008))))
    ))
    ;; 4a12b268 ARM: ldr sl, [fp, ip, lsl #2]
    (i32.store (i32.const 0x250028) (call $ld (i32.add (i32.load (i32.const 0x25002c)) (call $shift_lsl (i32.load (i32.const 0x250030)) (i32.const 0x2)))))
    ;; 4a12b26c ARM: subpl r8, r2, r8
    (if (i32.eqz (call $n)) (then
     (i32.store (i32.const 0x250020) (i32.sub (i32.load (i32.const 0x250008)) (i32.load (i32.const 0x250020))))
    ))
    ;; 4a12b270 ARM: asr r2, r2, lr
    (i32.store (i32.const 0x250008) (call $shift_asr (i32.load (i32.const 0x250008)) (i32.load (i32.const 0x250038))))
    ;; 4a12b274 ARM: submi r3, r3, r2
    (if (call $n) (then
     (i32.store (i32.const 0x25000c) (i32.sub (i32.load (i32.const 0x25000c)) (i32.load (i32.const 0x250008))))
    ))
    ;; 4a12b278 ARM: addmi r5, r5, sl
    (if (call $n) (then
     (i32.store (i32.const 0x250014) (i32.add (i32.load (i32.const 0x250014)) (i32.load (i32.const 0x250028))))
    ))
    ;; 4a12b27c ARM: addpl r3, r3, r2
    (if (i32.eqz (call $n)) (then
     (i32.store (i32.const 0x25000c) (i32.add (i32.load (i32.const 0x25000c)) (i32.load (i32.const 0x250008))))
    ))
    ;; 4a12b280 ARM: mov r2, r8
    (i32.store (i32.const 0x250008) (i32.load (i32.const 0x250020)))
    ;; 4a12b284 ARM: subpl r5, r5, sl
    (if (i32.eqz (call $n)) (then
     (i32.store (i32.const 0x250014) (i32.sub (i32.load (i32.const 0x250014)) (i32.load (i32.const 0x250028))))
    ))
    ;; 4a12b288 ARM: add r6, r6, #1
    (i32.store (i32.const 0x250018) (i32.add (i32.load (i32.const 0x250018)) (i32.const 0x1)))
    ;; 4a12b28c ARM: cmp r6, #0x20
    (drop (call $sub_flags (i32.load (i32.const 0x250018)) (i32.const 0x20)))
    ;; 4a12b290 ARM: add ip, ip, #1
    (i32.store (i32.const 0x250030) (i32.add (i32.load (i32.const 0x250030)) (i32.const 0x1)))
    ;; 4a12b294 ARM: add lr, lr, #1
    (i32.store (i32.const 0x250038) (i32.add (i32.load (i32.const 0x250038)) (i32.const 0x1)))
    ;; 4a12b298 ARM: add r4, r4, #1
    (i32.store (i32.const 0x250010) (i32.add (i32.load (i32.const 0x250010)) (i32.const 0x1)))
    ;; 4a12b29c ARM: blt #0x4a12b25c
    (if (i32.ne (call $n) (call $v)) (then
     (local.set $block (i32.const 0xe)) (br $dispatch)
    ))
    (local.set $block (i32.const 0xf)) (br $dispatch)
   ) ;; basic block 15: 0x4a12b2a0
    ;; 4a12b2a0 ARM: vmov s0, r3
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x25000c)))
    ;; 4a12b2a4 ARM: vcvt.f32.s32 s1, s0
    (f32.store (i32.const 0x250084) (call $rounded (f64.convert_i32_s (i32.load (i32.const 0x250080)))))
    ;; 4a12b2a8 ARM: vldr s0, [pc, #0x30]
    (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.const 0x4a12b2b0) (i32.const 0x30))))
    ;; 4a12b2ac ARM: vmul.f32 s1, s1, s0
    (f32.store (i32.const 0x250084) (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x250084))) (f64.promote_f32 (f32.load (i32.const 0x250080))))))
    ;; 4a12b2b0 ARM: vstr s1, [r0]
    (call $st (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250084)))
    ;; 4a12b2b4 ARM: vmov s1, r2
    (i32.store (i32.const 0x250084) (i32.load (i32.const 0x250008)))
    ;; 4a12b2b8 ARM: ldr r3, [r0]
    (i32.store (i32.const 0x25000c) (call $ld (i32.load (i32.const 0x250000))))
    ;; 4a12b2bc ARM: vcvt.f32.s32 s1, s1
    (f32.store (i32.const 0x250084) (call $rounded (f64.convert_i32_s (i32.load (i32.const 0x250084)))))
    ;; 4a12b2c0 ARM: sub r3, r3, r7, lsl #23
    (i32.store (i32.const 0x25000c) (i32.sub (i32.load (i32.const 0x25000c)) (call $shift_lsl (i32.load (i32.const 0x25001c)) (i32.const 0x17))))
    ;; 4a12b2c4 ARM: str r3, [r0]
    (call $st (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x25000c)))
    ;; 4a12b2c8 ARM: vmul.f32 s0, s1, s0
    (f32.store (i32.const 0x250080) (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x250084))) (f64.promote_f32 (f32.load (i32.const 0x250080))))))
    ;; 4a12b2cc ARM: vstr s0, [r1]
    (call $st (i32.load (i32.const 0x250004)) (i32.load (i32.const 0x250080)))
    ;; 4a12b2d0 ARM: pop {r4, r5, r6, r7, r8, sl, fp, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (i32.store (i32.const 0x250014) (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250018) (call $ld (i32.add (local.get $x) (i32.const 0x8))))
    (i32.store (i32.const 0x25001c) (call $ld (i32.add (local.get $x) (i32.const 0xc))))
    (i32.store (i32.const 0x250020) (call $ld (i32.add (local.get $x) (i32.const 0x10))))
    (i32.store (i32.const 0x250028) (call $ld (i32.add (local.get $x) (i32.const 0x14))))
    (i32.store (i32.const 0x25002c) (call $ld (i32.add (local.get $x) (i32.const 0x18))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x1c))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x20)))
    (if (i32.eq (local.get $target) (i32.const 0x4a12bda4)) (then (local.set $block (i32.const 0x16)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 16: 0x4a12b60c
    ;; 4a12b60c Thumb: ldr r1, [r0]
    (i32.store (i32.const 0x250004) (call $ld (i32.load (i32.const 0x250000))))
    ;; 4a12b60e Thumb: cmp r1, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250004)) (i32.const 0x0)))
    ;; 4a12b610 Thumb: bne #0x4a12b61a
    (if (i32.eqz (call $z)) (then
     (unreachable) ;; unlifted branch target 0x4a12b61a
    ))
    (local.set $block (i32.const 0x11)) (br $dispatch)
   ) ;; basic block 17: 0x4a12b612
    ;; 4a12b612 Thumb: movs r1, #1
    (i32.store (i32.const 0x250004) (i32.const 0x1))
    (call $nz (i32.load (i32.const 0x250004)))
    ;; 4a12b614 Thumb: str r1, [r0]
    (call $st (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250004)))
    ;; 4a12b616 Thumb: movs r0, r1
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250004)))
    (call $nz (i32.load (i32.const 0x250000)))
    ;; 4a12b618 Thumb: bx lr
    (local.set $target (i32.load (i32.const 0x250038)))
    (if (i32.eq (local.get $target) (i32.const 0x4a139ce8)) (then (local.set $block (i32.const 0x25)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 18: 0x4a12bd1c
    ;; 4a12bd1c ARM: vmov r0, s0
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250080)))
    ;; 4a12bd20 ARM: push {r1, r2, r3, r4, r5, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x18)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250004)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250008)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x25000c)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x10)) (i32.load (i32.const 0x250014)))
    (call $st (i32.add (local.get $x) (i32.const 0x14)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a12bd24 ARM: lsl r0, r0, #1
    (i32.store (i32.const 0x250000) (call $shift_lsl (i32.load (i32.const 0x250000)) (i32.const 0x1)))
    ;; 4a12bd28 ARM: lsr r0, r0, #0x18
    (i32.store (i32.const 0x250000) (call $shift_lsr (i32.load (i32.const 0x250000)) (i32.const 0x18)))
    ;; 4a12bd2c ARM: cmp r0, #0x73
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x73)))
    ;; 4a12bd30 ARM: vldrlo s0, [pc, #0xb0]
    (if (i32.eqz (call $c)) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.const 0x4a12bd38) (i32.const 0xb0))))
    ))
    ;; 4a12bd34 ARM: blo #0x4a12bd64
    (if (i32.eqz (call $c)) (then
     (unreachable) ;; unlifted branch target 0x4a12bd64
    ))
    (local.set $block (i32.const 0x13)) (br $dispatch)
   ) ;; basic block 19: 0x4a12bd38
    ;; 4a12bd38 ARM: vmov r0, s0
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250080)))
    ;; 4a12bd3c ARM: mvn r0, r0, asr #23
    (i32.store (i32.const 0x250000) (i32.xor (call $shift_asr (i32.load (i32.const 0x250000)) (i32.const 0x17)) (i32.const -0x1)))
    ;; 4a12bd40 ARM: tst r0, #0xff
    (call $nz (i32.and (i32.load (i32.const 0x250000)) (i32.const 0xff)))
    ;; 4a12bd44 ARM: bne #0x4a12bd68
    (if (i32.eqz (call $z)) (then
     (local.set $block (i32.const 0x14)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a12bd48
   ) ;; basic block 20: 0x4a12bd68
    ;; 4a12bd68 ARM: add r0, sp, #8
    (i32.store (i32.const 0x250000) (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x8)))
    ;; 4a12bd6c ARM: bl #0x4a12d6a8
    (i32.store (i32.const 0x250038) (i32.const 0x4a12bd70))
    (local.set $block (i32.const 0x1a)) (br $dispatch)
   ) ;; basic block 21: 0x4a12bd70
    ;; 4a12bd70 ARM: vldr s0, [sp, #8]
    (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x8))))
    ;; 4a12bd74 ARM: mov r5, r0
    (i32.store (i32.const 0x250014) (i32.load (i32.const 0x250000)))
    ;; 4a12bd78 ARM: add r0, sp, #4
    (i32.store (i32.const 0x250000) (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4)))
    ;; 4a12bd7c ARM: mov r1, sp
    (i32.store (i32.const 0x250004) (i32.load (i32.const 0x250034)))
    ;; 4a12bd80 ARM: vldr s1, [pc, #0x68]
    (i32.store (i32.const 0x250084) (call $ld (i32.add (i32.const 0x4a12bd88) (i32.const 0x68))))
    ;; 4a12bd84 ARM: vcmpe.f32 s0, s1
    (call $fcmp (f32.load (i32.const 0x250080)) (f32.load (i32.const 0x250084)))
    ;; 4a12bd88 ARM: vmrs apsr_nzcv, fpscr
    (call $flag_mask (i32.const 0xf0000000) (i32.and (i32.load (i32.const 0x250044)) (i32.const 0xf0000000)))
    ;; 4a12bd8c ARM: vneglo.f32 s0, s0
    (if (i32.eqz (call $c)) (then
     (f32.store (i32.const 0x250080) (f32.neg (f32.load (i32.const 0x250080))))
    ))
    ;; 4a12bd90 ARM: movhs r4, #0
    (if (call $c) (then
     (i32.store (i32.const 0x250010) (i32.const 0x0))
    ))
    ;; 4a12bd94 ARM: movlo r4, #1
    (if (i32.eqz (call $c)) (then
     (i32.store (i32.const 0x250010) (i32.const 0x1))
    ))
    ;; 4a12bd98 ARM: vstrlo s0, [sp, #8]
    (if (i32.eqz (call $c)) (then
     (call $st (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x8)) (i32.load (i32.const 0x250080)))
    ))
    ;; 4a12bd9c ARM: vldr s0, [sp, #8]
    (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x8))))
    ;; 4a12bda0 ARM: bl #0x4a12b1a0
    (i32.store (i32.const 0x250038) (i32.const 0x4a12bda4))
    (local.set $block (i32.const 0x8)) (br $dispatch)
   ) ;; basic block 22: 0x4a12bda4
    ;; 4a12bda4 ARM: cmp r4, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250010)) (i32.const 0x0)))
    ;; 4a12bda8 ARM: vldrne s0, [sp, #4]
    (if (i32.eqz (call $z)) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4))))
    ))
    ;; 4a12bdac ARM: and r0, r5, #3
    (i32.store (i32.const 0x250000) (i32.and (i32.load (i32.const 0x250014)) (i32.const 0x3)))
    ;; 4a12bdb0 ARM: vnegne.f32 s0, s0
    (if (i32.eqz (call $z)) (then
     (f32.store (i32.const 0x250080) (f32.neg (f32.load (i32.const 0x250080))))
    ))
    ;; 4a12bdb4 ARM: vstrne s0, [sp, #4]
    (if (i32.eqz (call $z)) (then
     (call $st (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4)) (i32.load (i32.const 0x250080)))
    ))
    ;; 4a12bdb8 ARM: cmp r0, #1
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x1)))
    ;; 4a12bdbc ARM: vldreq s0, [sp, #4]
    (if (call $z) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4))))
    ))
    ;; 4a12bdc0 ARM: beq #0x4a12bde0
    (if (call $z) (then
     (unreachable) ;; unlifted branch target 0x4a12bde0
    ))
    (local.set $block (i32.const 0x17)) (br $dispatch)
   ) ;; basic block 23: 0x4a12bdc4
    ;; 4a12bdc4 ARM: cmp r0, #2
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x2)))
    ;; 4a12bdc8 ARM: beq #0x4a12bddc
    (if (call $z) (then
     (local.set $block (i32.const 0x19)) (br $dispatch)
    ))
    (local.set $block (i32.const 0x18)) (br $dispatch)
   ) ;; basic block 24: 0x4a12bdcc
    ;; 4a12bdcc ARM: cmp r0, #3
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x3)))
    ;; 4a12bdd0 ARM: vldreq s0, [sp, #4]
    (if (call $z) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4))))
    ))
    ;; 4a12bdd4 ARM: vldrne s0, [sp]
    (if (i32.eqz (call $z)) (then
     (i32.store (i32.const 0x250080) (call $ld (i32.load (i32.const 0x250034))))
    ))
    ;; 4a12bdd8 ARM: pop {r1, r2, r3, r4, r5, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250004) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (i32.store (i32.const 0x250008) (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x25000c) (call $ld (i32.add (local.get $x) (i32.const 0x8))))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0xc))))
    (i32.store (i32.const 0x250014) (call $ld (i32.add (local.get $x) (i32.const 0x10))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x14))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x18)))
    (if (i32.eq (local.get $target) (i32.const 0x4a182fac)) (then (local.set $block (i32.const 0x28)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 25: 0x4a12bddc
    ;; 4a12bddc ARM: vldr s0, [sp]
    (i32.store (i32.const 0x250080) (call $ld (i32.load (i32.const 0x250034))))
    ;; 4a12bde0 ARM: vneg.f32 s0, s0
    (f32.store (i32.const 0x250080) (f32.neg (f32.load (i32.const 0x250080))))
    ;; 4a12bde4 ARM: pop {r1, r2, r3, r4, r5, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250004) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (i32.store (i32.const 0x250008) (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x25000c) (call $ld (i32.add (local.get $x) (i32.const 0x8))))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0xc))))
    (i32.store (i32.const 0x250014) (call $ld (i32.add (local.get $x) (i32.const 0x10))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x14))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x18)))
    (if (i32.eq (local.get $target) (i32.const 0x4a182fac)) (then (local.set $block (i32.const 0x28)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 26: 0x4a12d6a8
    ;; 4a12d6a8 ARM: push {r4, r5, r6, r7, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x14)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250014)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x250018)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x25001c)))
    (call $st (i32.add (local.get $x) (i32.const 0x10)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a12d6ac ARM: mov r5, r0
    (i32.store (i32.const 0x250014) (i32.load (i32.const 0x250000)))
    ;; 4a12d6b0 ARM: ldr r6, [pc, #0x250]
    (i32.store (i32.const 0x250018) (call $ld (i32.add (i32.const 0x4a12d6b8) (i32.const 0x250))))
    ;; 4a12d6b4 ARM: vpush {d8, d9, d10}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x18)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x2500c0)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x2500c4)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x2500c8)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x2500cc)))
    (call $st (i32.add (local.get $x) (i32.const 0x10)) (i32.load (i32.const 0x2500d0)))
    (call $st (i32.add (local.get $x) (i32.const 0x14)) (i32.load (i32.const 0x2500d4)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a12d6b8 ARM: vmov.f32 s16, s0
    (i32.store (i32.const 0x2500c0) (i32.load (i32.const 0x250080)))
    ;; 4a12d6bc ARM: sub sp, sp, #4
    (i32.store (i32.const 0x250034) (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x4)))
    ;; 4a12d6c0 ARM: vldr s19, [pc, #0x244]
    (i32.store (i32.const 0x2500cc) (call $ld (i32.add (i32.const 0x4a12d6c8) (i32.const 0x244))))
    ;; 4a12d6c4 ARM: vldr s17, [pc, #0x244]
    (i32.store (i32.const 0x2500c4) (call $ld (i32.add (i32.const 0x4a12d6cc) (i32.const 0x244))))
    ;; 4a12d6c8 ARM: vmov r0, s16
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x2500c0)))
    ;; 4a12d6cc ARM: vldr s18, [pc, #0x240]
    (i32.store (i32.const 0x2500c8) (call $ld (i32.add (i32.const 0x4a12d6d4) (i32.const 0x240))))
    ;; 4a12d6d0 ARM: bic r0, r0, #0x80000000
    (i32.store (i32.const 0x250000) (i32.and (i32.load (i32.const 0x250000)) (i32.xor (i32.const 0x80000000) (i32.const -0x1))))
    ;; 4a12d6d4 ARM: cmp r0, r6
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250018))))
    ;; 4a12d6d8 ARM: movlt r4, #0
    (if (i32.ne (call $n) (call $v)) (then
     (i32.store (i32.const 0x250010) (i32.const 0x0))
    ))
    ;; 4a12d6dc ARM: blt #0x4a12d7a8
    (if (i32.ne (call $n) (call $v)) (then
     (local.set $block (i32.const 0x1f)) (br $dispatch)
    ))
    (local.set $block (i32.const 0x1b)) (br $dispatch)
   ) ;; basic block 27: 0x4a12d6e0
    ;; 4a12d6e0 ARM: vldr s0, [pc, #0x230]
    (i32.store (i32.const 0x250080) (call $ld (i32.add (i32.const 0x4a12d6e8) (i32.const 0x230))))
    ;; 4a12d6e4 ARM: vmul.f32 s0, s16, s0
    (f32.store (i32.const 0x250080) (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x2500c0))) (f64.promote_f32 (f32.load (i32.const 0x250080))))))
    ;; 4a12d6e8 ARM: vmov r0, s0
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250080)))
    ;; 4a12d6ec ARM: bl #0x4a1e4478
    (i32.store (i32.const 0x250038) (i32.const 0x4a12d6f0))
    (local.set $block (i32.const 0x31)) (br $dispatch)
   ) ;; basic block 28: 0x4a12d6f0
    ;; 4a12d6f0 ARM: subs r4, r0, #0
    (i32.store (i32.const 0x250010) (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x0)))
    ;; 4a12d6f4 ARM: mvnlt r2, #0
    (if (i32.ne (call $n) (call $v)) (then
     (i32.store (i32.const 0x250008) (i32.xor (i32.const 0x0) (i32.const -0x1)))
    ))
    ;; 4a12d6f8 ARM: movge r0, r4
    (if (i32.eq (call $n) (call $v)) (then
     (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250010)))
    ))
    ;; 4a12d6fc ARM: movge r2, #1
    (if (i32.eq (call $n) (call $v)) (then
     (i32.store (i32.const 0x250008) (i32.const 0x1))
    ))
    ;; 4a12d700 ARM: rsblt r0, r4, #0
    (if (i32.ne (call $n) (call $v)) (then
     (i32.store (i32.const 0x250000) (i32.sub (i32.const 0x0) (i32.load (i32.const 0x250010))))
    ))
    ;; 4a12d704 ARM: cmp r0, #0x1000
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x1000)))
    ;; 4a12d708 ARM: bge #0x4a12d72c
    (if (i32.eq (call $n) (call $v)) (then
     (unreachable) ;; unlifted branch target 0x4a12d72c
    ))
    (local.set $block (i32.const 0x1d)) (br $dispatch)
   ) ;; basic block 29: 0x4a12d70c
    ;; 4a12d70c ARM: vmov s0, r4
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250010)))
    ;; 4a12d710 ARM: vcvt.f32.s32 s0, s0
    (f32.store (i32.const 0x250080) (call $rounded (f64.convert_i32_s (i32.load (i32.const 0x250080)))))
    ;; 4a12d714 ARM: vmls.f32 s16, s0, s19
    (f32.store (i32.const 0x2500c0) (call $rounded (f64.sub (f64.promote_f32 (f32.load (i32.const 0x2500c0))) (f64.promote_f32 (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x250080))) (f64.promote_f32 (f32.load (i32.const 0x2500cc)))))))))
    ;; 4a12d718 ARM: vmov s0, r4
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250010)))
    ;; 4a12d71c ARM: vcvt.f32.s32 s0, s0
    (f32.store (i32.const 0x250080) (call $rounded (f64.convert_i32_s (i32.load (i32.const 0x250080)))))
    ;; 4a12d720 ARM: vmls.f32 s16, s0, s17
    (f32.store (i32.const 0x2500c0) (call $rounded (f64.sub (f64.promote_f32 (f32.load (i32.const 0x2500c0))) (f64.promote_f32 (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x250080))) (f64.promote_f32 (f32.load (i32.const 0x2500c4)))))))))
    ;; 4a12d724 ARM: vmov s0, r4
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250010)))
    ;; 4a12d728 ARM: b #0x4a12d7a0
    (local.set $block (i32.const 0x1e)) (br $dispatch)
   ) ;; basic block 30: 0x4a12d7a0
    ;; 4a12d7a0 ARM: vcvt.f32.s32 s0, s0
    (f32.store (i32.const 0x250080) (call $rounded (f64.convert_i32_s (i32.load (i32.const 0x250080)))))
    ;; 4a12d7a4 ARM: vmls.f32 s16, s0, s18
    (f32.store (i32.const 0x2500c0) (call $rounded (f64.sub (f64.promote_f32 (f32.load (i32.const 0x2500c0))) (f64.promote_f32 (call $rounded (f64.mul (f64.promote_f32 (f32.load (i32.const 0x250080))) (f64.promote_f32 (f32.load (i32.const 0x2500c8)))))))))
    (local.set $block (i32.const 0x1f)) (br $dispatch)
   ) ;; basic block 31: 0x4a12d7a8
    ;; 4a12d7a8 ARM: ldr r2, [pc, #0x178]
    (i32.store (i32.const 0x250008) (call $ld (i32.add (i32.const 0x4a12d7b0) (i32.const 0x178))))
    ;; 4a12d7ac ARM: vmov r1, s16
    (i32.store (i32.const 0x250004) (i32.load (i32.const 0x2500c0)))
    ;; 4a12d7b0 ARM: bic r0, r1, #0x80000000
    (i32.store (i32.const 0x250000) (i32.and (i32.load (i32.const 0x250004)) (i32.xor (i32.const 0x80000000) (i32.const -0x1))))
    ;; 4a12d7b4 ARM: cmp r0, r2
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.load (i32.const 0x250008))))
    ;; 4a12d7b8 ARM: vstrle s16, [r5]
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (call $st (i32.load (i32.const 0x250014)) (i32.load (i32.const 0x2500c0)))
    ))
    ;; 4a12d7bc ARM: movle r0, r4
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250010)))
    ))
    ;; 4a12d7c0 ARM: ble #0x4a12d7fc
    (if (i32.or (call $z) (i32.ne (call $n) (call $v))) (then
     (local.set $block (i32.const 0x20)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a12d7c4
   ) ;; basic block 32: 0x4a12d7fc
    ;; 4a12d7fc ARM: add sp, sp, #4
    (i32.store (i32.const 0x250034) (i32.add (i32.load (i32.const 0x250034)) (i32.const 0x4)))
    ;; 4a12d800 ARM: vpop {d8, d9, d10}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x2500c0) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (i32.store (i32.const 0x2500c4) (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x2500c8) (call $ld (i32.add (local.get $x) (i32.const 0x8))))
    (i32.store (i32.const 0x2500cc) (call $ld (i32.add (local.get $x) (i32.const 0xc))))
    (i32.store (i32.const 0x2500d0) (call $ld (i32.add (local.get $x) (i32.const 0x10))))
    (i32.store (i32.const 0x2500d4) (call $ld (i32.add (local.get $x) (i32.const 0x14))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x18)))
    ;; 4a12d804 ARM: pop {r4, r5, r6, r7, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (i32.store (i32.const 0x250014) (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250018) (call $ld (i32.add (local.get $x) (i32.const 0x8))))
    (i32.store (i32.const 0x25001c) (call $ld (i32.add (local.get $x) (i32.const 0xc))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x10))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x14)))
    (if (i32.eq (local.get $target) (i32.const 0x4a12bd70)) (then (local.set $block (i32.const 0x15)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 33: 0x4a139ca8
    ;; 4a139ca8 ARM: push {r4, r5, r6, r7, r8, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x18)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250014)))
    (call $st (i32.add (local.get $x) (i32.const 0x8)) (i32.load (i32.const 0x250018)))
    (call $st (i32.add (local.get $x) (i32.const 0xc)) (i32.load (i32.const 0x25001c)))
    (call $st (i32.add (local.get $x) (i32.const 0x10)) (i32.load (i32.const 0x250020)))
    (call $st (i32.add (local.get $x) (i32.const 0x14)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a139cac ARM: ldr r0, [pc, #0x17c]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a139cb4) (i32.const 0x17c))))
    ;; 4a139cb0 ARM: bl #0x4a182fa0
    (i32.store (i32.const 0x250038) (i32.const 0x4a139cb4))
    (local.set $block (i32.const 0x27)) (br $dispatch)
   ) ;; basic block 34: 0x4a139cb4
    ;; 4a139cb4 ARM: vmov s0, r0
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250000)))
    ;; 4a139cb8 ARM: ldr r4, [pc, #0x174]
    (i32.store (i32.const 0x250010) (call $ld (i32.add (i32.const 0x4a139cc0) (i32.const 0x174))))
    ;; 4a139cbc ARM: ldr r0, [pc, #0x174]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a139cc4) (i32.const 0x174))))
    ;; 4a139cc0 ARM: vstr s0, [r4]
    (call $st (i32.load (i32.const 0x250010)) (i32.load (i32.const 0x250080)))
    ;; 4a139cc4 ARM: bl #0x4a182fa0
    (i32.store (i32.const 0x250038) (i32.const 0x4a139cc8))
    (local.set $block (i32.const 0x27)) (br $dispatch)
   ) ;; basic block 35: 0x4a139cc8
    ;; 4a139cc8 ARM: vmov s0, r0
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250000)))
    ;; 4a139ccc ARM: ldr r0, [pc, #0x168]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a139cd4) (i32.const 0x168))))
    ;; 4a139cd0 ARM: vstr s0, [r4, #4]
    (call $st (i32.add (i32.load (i32.const 0x250010)) (i32.const 0x4)) (i32.load (i32.const 0x250080)))
    ;; 4a139cd4 ARM: ldr r0, [r0]
    (i32.store (i32.const 0x250000) (call $ld (i32.load (i32.const 0x250000))))
    ;; 4a139cd8 ARM: tst r0, #1
    (call $nz (i32.and (i32.load (i32.const 0x250000)) (i32.const 0x1)))
    ;; 4a139cdc ARM: bne #0x4a139d2c
    (if (i32.eqz (call $z)) (then
     (unreachable) ;; unlifted branch target 0x4a139d2c
    ))
    (local.set $block (i32.const 0x24)) (br $dispatch)
   ) ;; basic block 36: 0x4a139ce0
    ;; 4a139ce0 ARM: ldr r0, [pc, #0x154]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a139ce8) (i32.const 0x154))))
    ;; 4a139ce4 ARM: blx #0x4a12b60c
    (i32.store (i32.const 0x250038) (i32.const 0x4a139ce8))
    (local.set $block (i32.const 0x10)) (br $dispatch)
   ) ;; basic block 37: 0x4a139ce8
    ;; 4a139ce8 ARM: cmp r0, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250000)) (i32.const 0x0)))
    ;; 4a139cec ARM: beq #0x4a139d2c
    (if (call $z) (then
     (unreachable) ;; unlifted branch target 0x4a139d2c
    ))
    (local.set $block (i32.const 0x26)) (br $dispatch)
   ) ;; basic block 38: 0x4a139cf0
    ;; 4a139cf0 ARM: mov r0, #0xa00
    (i32.store (i32.const 0x250000) (i32.const 0xa00))
    ;; 4a139cf4 ARM: bl #0x4a12ab3c
    (i32.store (i32.const 0x250038) (i32.const 0x4a139cf8))
    (local.set $block (i32.const 0x7)) (br $dispatch)
   ) ;; basic block 39: 0x4a182fa0
    ;; 4a182fa0 ARM: push {r4, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x8)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a182fa4 ARM: vmov s0, r0
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250000)))
    ;; 4a182fa8 ARM: bl #0x4a12bd1c
    (i32.store (i32.const 0x250038) (i32.const 0x4a182fac))
    (local.set $block (i32.const 0x12)) (br $dispatch)
   ) ;; basic block 40: 0x4a182fac
    ;; 4a182fac ARM: vmov r0, s0
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250080)))
    ;; 4a182fb0 ARM: pop {r4, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x8)))
    (if (i32.eq (local.get $target) (i32.const 0x4a139cb4)) (then (local.set $block (i32.const 0x22)) (br $dispatch)))
    (if (i32.eq (local.get $target) (i32.const 0x4a139cc8)) (then (local.set $block (i32.const 0x23)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 41: 0x4a193c9c
    ;; 4a193c9c ARM: add ip, pc, #1
    (i32.store (i32.const 0x250030) (i32.add (i32.const 0x4a193ca4) (i32.const 0x1)))
    ;; 4a193ca0 ARM: bx ip
    (local.set $target (i32.load (i32.const 0x250030)))
    (if (i32.eq (local.get $target) (i32.const 0x4a193ca5)) (then (local.set $block (i32.const 0x2a)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 42: 0x4a193ca4
    ;; 4a193ca4 Thumb: ldr r1, [pc, #4]
    (i32.store (i32.const 0x250004) (call $ld (i32.add (i32.const 0x4a193ca8) (i32.const 0x4))))
    ;; 4a193ca6 Thumb: ldr r1, [r1]
    (i32.store (i32.const 0x250004) (call $ld (i32.load (i32.const 0x250004))))
    ;; 4a193ca8 Thumb: bx r1
    (local.set $target (i32.load (i32.const 0x250004)))
    (if (i32.eq (local.get $target) (i32.const 0x4a00004c)) (then (local.set $block (i32.const 0x0)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 43: 0x4a1d28a8
    ;; 4a1d28a8 ARM: push {r4, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x8)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a1d28ac ARM: cmp r1, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250004)) (i32.const 0x0)))
    ;; 4a1d28b0 ARM: beq #0x4a1d28dc
    (if (call $z) (then
     (local.set $block (i32.const 0x2c)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a1d28b4
   ) ;; basic block 44: 0x4a1d28dc
    ;; 4a1d28dc ARM: ldr r0, [pc, #8]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a1d28e4) (i32.const 0x8))))
    ;; 4a1d28e0 ARM: add r0, pc, r0
    (i32.store (i32.const 0x250000) (i32.add (i32.const 0x4a1d28e8) (i32.load (i32.const 0x250000))))
    ;; 4a1d28e4 ARM: pop {r4, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x8)))
    (if (i32.eq (local.get $target) (i32.const 0x4a000497)) (then (local.set $block (i32.const 0x3)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 45: 0x4a1d28f0
    ;; 4a1d28f0 ARM: push {r4, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x8)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a1d28f4 ARM: cmp r1, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250004)) (i32.const 0x0)))
    ;; 4a1d28f8 ARM: beq #0x4a1d2924
    (if (call $z) (then
     (local.set $block (i32.const 0x2e)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a1d28fc
   ) ;; basic block 46: 0x4a1d2924
    ;; 4a1d2924 ARM: ldr r0, [pc, #8]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a1d292c) (i32.const 0x8))))
    ;; 4a1d2928 ARM: add r0, pc, r0
    (i32.store (i32.const 0x250000) (i32.add (i32.const 0x4a1d2930) (i32.load (i32.const 0x250000))))
    ;; 4a1d292c ARM: pop {r4, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x8)))
    (if (i32.eq (local.get $target) (i32.const 0x4a000481)) (then (local.set $block (i32.const 0x1)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 47: 0x4a1d2938
    ;; 4a1d2938 ARM: push {r4, lr}
    (local.set $x (i32.sub (i32.load (i32.const 0x250034)) (i32.const 0x8)))
    (call $st (i32.add (local.get $x) (i32.const 0x0)) (i32.load (i32.const 0x250010)))
    (call $st (i32.add (local.get $x) (i32.const 0x4)) (i32.load (i32.const 0x250038)))
    (i32.store (i32.const 0x250034) (local.get $x))
    ;; 4a1d293c ARM: cmp r1, #0
    (drop (call $sub_flags (i32.load (i32.const 0x250004)) (i32.const 0x0)))
    ;; 4a1d2940 ARM: beq #0x4a1d296c
    (if (call $z) (then
     (local.set $block (i32.const 0x30)) (br $dispatch)
    ))
    (unreachable) ;; unlifted branch target 0x4a1d2944
   ) ;; basic block 48: 0x4a1d296c
    ;; 4a1d296c ARM: ldr r0, [pc, #8]
    (i32.store (i32.const 0x250000) (call $ld (i32.add (i32.const 0x4a1d2974) (i32.const 0x8))))
    ;; 4a1d2970 ARM: add r0, pc, r0
    (i32.store (i32.const 0x250000) (i32.add (i32.const 0x4a1d2978) (i32.load (i32.const 0x250000))))
    ;; 4a1d2974 ARM: pop {r4, pc}
    (local.set $x (i32.load (i32.const 0x250034)))
    (i32.store (i32.const 0x250010) (call $ld (i32.add (local.get $x) (i32.const 0x0))))
    (local.set $target (call $ld (i32.add (local.get $x) (i32.const 0x4))))
    (i32.store (i32.const 0x250034) (i32.add (local.get $x) (i32.const 0x8)))
    (if (i32.eq (local.get $target) (i32.const 0x4a00048d)) (then (local.set $block (i32.const 0x2)) (br $dispatch)))
    (unreachable)
   ) ;; basic block 49: 0x4a1e4478
    ;; 4a1e4478 ARM: vmov s0, r0
    (i32.store (i32.const 0x250080) (i32.load (i32.const 0x250000)))
    ;; 4a1e447c ARM: vcvtr.s32.f32 s2, s0
    (i32.store (i32.const 0x250088) (call $round_int (f32.load (i32.const 0x250080))))
    ;; 4a1e4480 ARM: vmov r0, s2
    (i32.store (i32.const 0x250000) (i32.load (i32.const 0x250088)))
    ;; 4a1e4484 ARM: bx lr
    (local.set $target (i32.load (i32.const 0x250038)))
    (if (i32.eq (local.get $target) (i32.const 0x4a12d6f0)) (then (local.set $block (i32.const 0x1c)) (br $dispatch)))
    (unreachable)
  )
  (unreachable)
 )
 (data (i32.const 0x17f0) "\7c\80\20")
 (data (i32.const 0x17f4) "\e0\84\20")
 (data (i32.const 0x12b2d8) "\b8\f9\0b")
 (data (i32.const 0x12b2dc) "\78\f8\0b")
 (data (i32.const 0x12b2e0) "\ee\74\9b\30")
 (data (i32.const 0x12d908) "\e4\cb\16\40")
 (data (i32.const 0x12d90e) "\c9\3f")
 (data (i32.const 0x12d911) "\a0\fd\39\69\21\a2\33\83\f9\22\3f")
 (data (i32.const 0x12d928) "\db\0f\49\3f")
 (data (i32.const 0x139e30) "\db\0f\49\3f\c0\9c\20\4a\e4\cb\16\40\34\fe\20\4a")
 (data (i32.const 0x193cac) "\74\f7\20\4a")
 (data (i32.const 0x1d28ec) "\d8\6c\03")
 (data (i32.const 0x1d2934) "\08\6e\03")
 (data (i32.const 0x1d297c) "\d0\6e\03")
 (data (i32.const 0x1eaadc) "\0b\ce\58\3b\f2\eb\b6\3e\35\75\ab\3f\6e\b7\ea\3f\77\ab\fa\3f\b7\aa\fe\3f\ab\aa\ff\3f\ab\ea\ff\3f\ab\fa\ff\3f\ab\fe\ff\3f\ab\ff\ff\3f\eb\ff\ff\3f\fb\ff\ff\3f\ff\ff\ff\3f")
 (data (i32.const 0x1eab17) "\40")
 (data (i32.const 0x1eab1b) "\40")
 (data (i32.const 0x1eab1f) "\40")
 (data (i32.const 0x1eab23) "\40")
 (data (i32.const 0x1eab27) "\40")
 (data (i32.const 0x1eab2b) "\40")
 (data (i32.const 0x1eab2f) "\40")
 (data (i32.const 0x1eab33) "\40")
 (data (i32.const 0x1eab37) "\40")
 (data (i32.const 0x1eab3b) "\40")
 (data (i32.const 0x1eab3f) "\40")
 (data (i32.const 0x1eab43) "\40")
 (data (i32.const 0x1eab47) "\40")
 (data (i32.const 0x1eab4b) "\40")
 (data (i32.const 0x1eab4f) "\40")
 (data (i32.const 0x1eab53) "\40")
 (data (i32.const 0x1eab57) "\40")
 (data (i32.const 0x1eab5b) "\40")
 (data (i32.const 0x1eaba8) "\a9\f6\43\32\01")
 (data (i32.const 0x209858) "\50\04\f3\ff")
)
