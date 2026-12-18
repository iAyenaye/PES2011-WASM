# Continue the PES 2011 browser port

**Finish line:** A PES 2011 match you can start, control, and finish in the browser. Keep game logic in Wasm; the host provides platform services. The immediate milestone is much smaller: extend the startup comparison through the next `s3eMallocBase(0x90)` call. Do not start graphics, build broad import shims, or rewrite the lifter for this task.

## 1. Start from the right checkpoint

- Use `iAyenaye/PES2011-WASM`, branch `wasm/realloc-startup-continuation`. The tested code checkpoint is `51c3e4c4953a50a4087ee3dc74b315ba7b234748`; the later handoff commits only change documentation. Verify your starting SHA and clean working tree, then create a separate continuation branch. Do not start from `main` or import older bundles over this checkpoint.
- Read [AGENTS.md](AGENTS.md), the top [Resume here block in PROGRESS.md](PROGRESS.md#resume-here--first-startup-realloc-and-caller-writeback-verified), and [README-CONSTRUCTOR.md](README-CONSTRUCTOR.md) before editing. Treat the older progress sections as history, not the current stopping point.
- Use local copies of the pinned `PES2011.s3e` and `libpes2011.so` fixtures as `S3E` and `LIBPES`. Follow `PROGRESS.md` for the pinned source, hashes, and dependencies (`constructor/requirements-test.txt`, Python, and Node). Verify the fixture hashes before running tests. If a fixture or dependency is missing, name it and mark affected checks not run; don't use substitute binaries. Keep original game binaries, assets, credentials, and outputs embedding original bytes out of Git. Put test-generated builds in a temporary directory.

## 2. Know exactly what the current tests prove

From the repo root, reproduce the existing baseline once:

```sh
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES" --through-realloc
```

The checkpoint reports one fresh Wasmtime instance running the real initializer with host-backed `valloc`, `malloc(0xa00)` returning `0x0a0013a0`, and `malloc(0x10)` returning `0x0a001da8`. The first `s3eReallocBase(NULL, 12)` uses the same live arena and returns `0x0a001dc0` before caller writeback. The fixture directly binds `0x4a000054` to Thumb `0x010411c9`; this is not a test of the Android import resolver. The comparison covers selected registers and 3,182,616 bytes of readable memory at the new checkpoints and stops at `0x4a139d24`. No ARM snapshot, seeded allocator metadata, or injected return is used in this fresh-instance test.

This is trace-guided Wasm startup, not the default browser entry point or browser boot. The checked-in prototype is unchanged. Non-null realloc and Wasm execution beyond `0x4a139d24` are unverified at this checkpoint. The isolated `default_malloc_diff.py` may use captured ARM state for its own regression, but that is not evidence for fresh startup.

## 3. Do one milestone: ARM first, then Wasm

1. Extend the ARM reference trace from `0x4a139d24` through the next `s3eMallocBase` request (observed size `0x90`). Record call site, actual target and instruction mode, arguments, return boundary and pointer, and relevant heap writes. If reachable, capture the first caller use of the pointer. If ARM stops before return, capture the exact boundary and why instead of guessing.
2. Reuse the existing tracer, lifter and fixture setup where they support the path. Add an opt-in extension to the Wasm differential so the default stop-before-realloc run and `--through-realloc` keep their existing checkpoints. Run the new path in the **same fresh instance and live arena** as the initializer and previous calls. The host can supply backing memory and the required platform services, but must not write allocator metadata, restore ARM state, reset the instance, allocate in place of the guest, or inject the expected result. Label any fixture bindings and unsupported paths explicitly.
3. Compare the same entry, return, and reachable caller-use checkpoints on both sides: control flow, caller-visible registers, return pointer, and relevant memory changes. If they diverge, keep the check strict and report the first mismatch with the checkpoint address, expected ARM value, observed Wasm value, and exact reproduction command. If only the ARM trace is finished, commit it as a runnable checkpoint and call Wasm coverage incomplete.

## 4. Validate and hand back a resumable checkpoint

- Run the documented shell gate in `PROGRESS.md` (don't assume `run-pes-gate.sh` exists). Keep the default stop-before test, `--init-only`, `--through-realloc`, the ARM trace, and the isolated `default_malloc_diff.py` regression passing. If a check can't run, say why. Keep tracked WAT, Wasm, and checksums in sync if you intentionally change the default prototype; otherwise preserve the byte-identical rebuild check.
- Update the top **Resume here** block in `PROGRESS.md` without removing the older notes. Include the exact commands, what was checked, **passed / failed / not run**, limitations, and one next action the next session can execute. Don't label a stub, fixture handoff, or ARM-only result as working Wasm startup.
- Commit the smallest runnable result on your continuation branch, even if it only demonstrates the first blocker. With the user's approval to publish, push only that branch, never `main` and never force-push. Verify the remote ref resolves to your full commit SHA. If publishing isn't possible, leave one verified Git bundle, not loose Python files, and identify any prerequisite commit needed to import it.
- Final handoff: repo, branch, full SHA, verified remote link or bundle, exact new test command, first unresolved boundary if any, and the one next action. No separate code archive is needed when the branch is verified on GitHub.
