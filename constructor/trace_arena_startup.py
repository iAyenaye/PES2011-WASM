"""Replay the pinned native memory-init call and S3E startup without arena seeding.

This is a bounded ARM reference test and a check of the missing Wasm edge. It
is neither an Android loader nor an integrated ARM-vs-Wasm differential test.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_PROT_READ, UC_PROT_WRITE
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_SP)

import airplay_reference as ar
from real_malloc import config as seeded_allocator_config
from runtime_map import load_runtime

# Absolute guest PCs are even; set bit 0 to enter Thumb code.
NATIVE_CALL, INIT, REGISTER, ALLOCATOR, DISPATCH, DEFAULT_MALLOC, NULL_ARENA = (
    ar.LIB + off for off in (0x34272, 0x40db4, 0x40d6c, 0x40fe8, 0x41024, 0x2224c, 0x41040))
NATIVE_RETURN = NATIVE_CALL + 4
REALLOC = ar.BASE + 0x54
GLOBALS = ar.LIB + ar.LIB_GLOBALS
RECORD = GLOBALS + 0x10
CALLBACKS = GLOBALS + 0x98
VALLOC, MPROTECT, HOST_MALLOC, HOST_FREE, LDIVMOD, LMUL = (
    ar.LIB + off for off in (0xa414, 0xa51c, 0xa054, 0xa5a0, 0xa564, 0xa12c))
PLT_NAMES = dict(zip((VALLOC, MPROTECT, HOST_MALLOC, HOST_FREE, LDIVMOD, LMUL),
                     ('valloc', 'mprotect', 'libc malloc', 'libc free', '__aeabi_ldivmod', '__aeabi_lmul')))
PAGE = 0x1000
BACKING, SCRATCH = 0x0a000000, 0x0a400000
PRIMARY = BACKING + PAGE
RW = UC_PROT_READ | UC_PROT_WRITE


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Host:
    """Only the bounded calls observed in this test; no guest metadata writes."""

    def __init__(self, uc):
        self.uc = uc
        self.blocks = {}
        self.next_addr = {VALLOC: BACKING, HOST_MALLOC: SCRATCH}
        self.memory_calls = []
        self.arithmetic_calls = []

    def service(self, pc, args):
        r0, r1, r2, r3 = args
        if pc == LDIVMOD and (r1, r2, r3) == (0, 10, 0) and r0 <= 7:
            # Only the positive decimal conversions observed on this path.
            q, rem = divmod(r0, r2)
            self.arithmetic_calls.append((pc, r0))
            return q, 0, rem, 0
        if pc == LMUL and (r0, r1, r2, r3) == (0, 0, 10, 0):
            self.arithmetic_calls.append((pc, r0))
            return 0, 0
        if (pc == VALLOC and r0 in (0x305000, 0x6000)) or (pc == HOST_MALLOC and r0 in (6, 0x11170)):
            span = (r0 + PAGE - 1) & -PAGE
            addr = self.next_addr[pc]
            require(addr + span <= (SCRATCH if pc == VALLOC else SCRATCH + 0x20000), 'host mapping exceeded fixture range')
            self.uc.mem_map(addr, span, RW)
            self.next_addr[pc] += span
            self.blocks[addr] = (pc, span)
            self.memory_calls.append((pc, r0))
            return addr,
        if (pc == MPROTECT and r1 == PAGE and r2 == 0 and r0 % PAGE == 0
                and any(kind == VALLOC and base <= r0 < base + span
                        for base, (kind, span) in self.blocks.items())):
            self.uc.mem_protect(r0, PAGE, 0)
            self.memory_calls.append((pc, r0))
            return 0,
        if pc == HOST_FREE and self.blocks.get(r0, (None,))[0] == HOST_MALLOC:
            _, span = self.blocks.pop(r0)
            self.uc.mem_unmap(r0, span)
            self.memory_calls.append((pc, r0))
            return ()  # void; preserve registers not specified by the return ABI
        return None


def trace(image, runtime, mode, *, observe=None, after=None):
    uc = ar.arm_instance(image, runtime, seeded=False)
    uc.reg_write(UC_ARM_REG_CPSR, 0x1d3)
    uc.reg_write(UC_ARM_REG_SP, ar.STACK + 0x1f000)
    host = Host(uc)
    events, writes, checkpoints, default_calls, allocations = [], [], [], [], []
    pending = None
    stop = None
    watched_pcs = (NATIVE_CALL, INIT, REGISTER, ALLOCATOR, NULL_ARENA)
    regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

    def words(address, count):
        return struct.unpack(f'<{count}I', uc.mem_read(address, count * 4))

    def snapshot(label):
        root, alternate = words(RECORD, 2)
        require((root, alternate) == (PRIMARY, 0), f'{label}: wrong heap record')
        require(words(GLOBALS + 0x88, 1) == (0,), f'{label}: wrong selected heap index')
        # Includes the guest allocator state, both chunk headers and payloads,
        # and the post-0x10 top header. Record a digest rather than dumping bytes.
        region = uc.mem_read(root, 0xdc0)
        offsets = (0x39c, 0xda4, 0xdbc)
        heads = tuple(struct.unpack_from('<I', region, off)[0] for off in offsets)
        checkpoints.append(heads)
        print(f'{label}: root={root:#010x} alternate={alternate:#010x} '
              f'heads={tuple(hex(v) for v in heads)} heap-prefix-sha256={sha256(region).hexdigest()}')

    def end(address, reason):
        nonlocal stop
        stop = address
        print(f'stop {address:#010x}: {reason}')
        uc.emu_stop()

    def step(_uc, address, _size, _data):
        nonlocal pending
        if observe is not None:
            observe(uc, address, _size)
        if pending and address == pending[1]:
            result = uc.reg_read(UC_ARM_REG_R0)
            allocations.append((pending[0], result))
            pending = None
            snapshot(f'malloc({allocations[-1][0]:#x}) -> {result:#010x}')
        if address in watched_pcs:
            events.append(address)
        if address == NATIVE_RETURN or address == REALLOC:
            end(address, 'native memory-init return' if address == NATIVE_RETURN else 's3eReallocBase (not executed)')
        elif ar.LIB + 0x9f38 <= address < ar.LIB + 0xa5b8:
            args = tuple(uc.reg_read(r) for r in regs)
            result = host.service(address, args) if mode == 'full' else None
            if result is None or address not in (LDIVMOD, LMUL):
                arg_text = ', '.join(hex(v) for v in args)
                print(f'{PLT_NAMES.get(address, "unknown PLT")} @ {address:#010x} ({arg_text}), '
                      f'LR={uc.reg_read(UC_ARM_REG_LR):#010x}')
            if result is None:
                end(address, 'unresolved host call')
            else:
                for reg, value in zip(regs, result):
                    uc.reg_write(reg, value)
                uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        elif address == ar.FIRST:
            require(not pending, 'unexpected registration while malloc is in flight')
            uc.reg_write(UC_ARM_REG_PC, REGISTER | 1)
        elif address == ar.MALLOC:
            require(pending is None, 'unexpected nested S3E malloc')
            pending = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_LR) & ~1
            # The baseline fixture's direct link; not the Android XE3U resolver.
            uc.reg_write(UC_ARM_REG_PC, ALLOCATOR | 1)
        elif address == DEFAULT_MALLOC:
            lr = uc.reg_read(UC_ARM_REG_LR)
            if pending is None:
                print(f'native init internal allocation at {address:#010x}, LR={lr:#010x}')
                return  # distinct from calls through the S3E import
            target = uc.reg_read(UC_ARM_REG_R0)
            require(lr == ((DISPATCH + 4) | 1), 'wrong allocator call site')
            default_calls.append((target, uc.reg_read(UC_ARM_REG_R1)))
            print(f'default allocator BL {DISPATCH:#010x} -> {address:#010x}, state={target:#010x}')
        elif ar.BASE <= address < ar.BASE + 0x390:
            end(address, 'unresolved S3E import')

    def write(_uc, _access, addr, size, value, _data):
        if addr < RECORD + 8 and addr + size > RECORD:
            pc = uc.reg_read(UC_ARM_REG_PC)
            writes.append((pc, addr, size, value))
            print(f'guest write PC {pc:#010x}: [{addr:#010x}]/{size} = {value:#x}')

    hooks = (uc.hook_add(UC_HOOK_CODE, step), uc.hook_add(UC_HOOK_MEM_WRITE, write))
    require(words(RECORD, 2) == (0, 0), 'arena metadata must start zero and unseeded')
    if mode != 'without-init':
        print(f'native BL at {NATIVE_CALL:#010x}; Thumb initializer entry {INIT | 1:#010x}')
        # Do not enter the caller's epilogue: it's not a whole Android boot.
        uc.emu_start(NATIVE_CALL | 1, 0, count=6_000_000)
        require(events[:2] == [NATIVE_CALL, INIT], 'native BL did not enter initializer')
        if mode == 'first-import':
            require(stop == VALLOC and uc.reg_read(UC_ARM_REG_R0) == 0x305000, 'expected valloc(0x305000)')
            require(words(RECORD, 2) == (0, 0), 'arena record changed without backing memory')
            return
        require(stop == NATIVE_RETURN and uc.reg_read(UC_ARM_REG_R0) == 0, 'initializer did not return success')
        require((ar.LIB + 0x407de, RECORD, 4, PRIMARY) in writes, 'missing guest arena-root store')
        require([c[0] for c in host.memory_calls] == [VALLOC, MPROTECT, MPROTECT, HOST_MALLOC,
                    VALLOC, MPROTECT, MPROTECT, HOST_MALLOC, HOST_MALLOC, HOST_FREE], 'wrong host memory call order')
        require(host.arithmetic_calls, 'no EABI arithmetic observed')
        require(words(CALLBACKS, 3) == (ALLOCATOR | 1, ar.LIB + 0x411c9, ar.LIB + 0x40405),
                'wrong default callbacks after native memory init')
        snapshot('after native init')
        stop = None

    uc.reg_write(UC_ARM_REG_CPSR, 0x1d3)
    uc.reg_write(UC_ARM_REG_SP, ar.STACK + 0x1f000)
    uc.emu_start(ar.ENTRY, 0, count=300_000)
    require(words(CALLBACKS, 3) == (0x4a193ca5, 0x4a193d6d, 0x4a193871), 'real callback registration was not observed')
    if mode == 'without-init':
        require(stop == LDIVMOD and events == [REGISTER, ALLOCATOR, NULL_ARENA], 'expected null-arena error path')
        require(pending and pending[0] == 0xa00 and not allocations and not writes and words(RECORD, 2) == (0, 0),
                'unexpected allocator success or arena write without init')
        return
    require(stop == REALLOC and pending is None, 'expected to stop before s3eReallocBase')
    require(events == [NATIVE_CALL, INIT, REGISTER, ALLOCATOR, ALLOCATOR], 'wrong guest call order')
    require(allocations == [(0xa00, PRIMARY + 0x3a0), (0x10, PRIMARY + 0xda8)], 'wrong startup allocations')
    require(default_calls == [(words(PRIMARY + 0x378, 1)[0], size) for size in (0xa00, 0x10)]
            and PRIMARY <= default_calls[0][0] < PRIMARY + 0x398, 'allocations did not share the same state')
    require(checkpoints == [(0x300001, 0, 0), (0xa09, 0x2ff5f9, 0), (0xa09, 0x19, 0x2ff5e1)], 'unexpected heap chunk headers')
    cfg = seeded_allocator_config(runtime)
    require(any(row[0] == DISPATCH and row[3] == 'bl' and int(row[4][1:], 0) == DEFAULT_MALLOC
                for row in cfg['instructions']), 'seeded configuration no longer agrees with ARM decode')
    require(cfg['edges'][DISPATCH] == [], 'Wasm default dispatch edge is no longer missing; update this probe')
    print(f'Existing Wasm slice has no edge for BL {DISPATCH:#010x} -> {DEFAULT_MALLOC:#010x}.')
    if after is not None:
        for hook in hooks:
            uc.hook_del(hook)
        after(uc)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('s3e', type=Path)
    cli.add_argument('runtime', type=Path)
    cli.add_argument('mode', choices=('first-import', 'without-init', 'full'))
    args = cli.parse_args()
    trace(ar.load_image(args.s3e), load_runtime(args.runtime), args.mode)
    print('PASS: expected ARM reference result (not integrated Wasm startup)')


if __name__ == '__main__':
    main()
