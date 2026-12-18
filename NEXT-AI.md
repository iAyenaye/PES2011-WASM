# Continue the PES 2011 browser port

## Project goal and current scope

**Finish line:** a PES 2011 match you can start, control, and finish in the browser. Keep game logic in Wasm and use the host for platform services. This is a staged reverse-engineering and porting effort; a trace-guided startup harness is not itself a browser game.

**This session's milestone:** extend the startup comparison through the next ARM-observed `s3eMallocBase(0x90)` call after `0x4a139d24`. Do not jump to graphics, broad import shims, gameplay, or a general lifter rewrite. First learn what ARM does at this exact point, then implement the smallest Wasm path that proves it.

## Start here

1. **Start from the handoff in Git.** Clone `https://github.com/iAyenaye/PES2011-WASM.git` at branch `wasm/handoff-verified-setup`, verify the worktree is clean, and create your own task branch from that checkout: `git switch -c wasm/malloc-90-startup` (choose a fresh name if needed). Record `git rev-parse HEAD` as the starting docs revision. The tested code checkpoint remains `51c3e4c4953a50a4087ee3dc74b315ba7b234748`; the handoff branch adds docs only. Read `AGENTS.md`, this file, and the top **Resume here** block in `PROGRESS.md`. Treat that resume block as the current state; this file's milestone-specific details must be refreshed when the milestone changes.
2. **Check the exact inputs.** Use local copies of `PES2011_decoded/assets/PES2011.s3e` and `PES2011_decoded/lib/armeabi/libpes2011.so` from the [pinned source](https://github.com/iAyenaye/PES-2011-decompile/tree/2e4d5c2851d799e3cf3e3c09ee7d8aae0bf85851). The binaries are not supplied in this ZIP. Set `S3E` and `LIBPES` to their absolute paths and run the hash and install steps in the top **Resume here** block before running `--through-realloc`. A missing dependency or bad hash is a setup blocker, not an ARM/Wasm mismatch.
3. **Start in the existing trace.** `constructor/trace_startup_realloc.py:extend()` runs on the live Unicorn instance set up by `constructor/trace_arena_startup.py:trace()`. Add an opt-in continuation at `CALLER` (`0x4a139d24`) without changing the current stop. Inspect the next import/call on ARM first; do not guess the target or return pointer. Then extend `capture()` and `check()` in `constructor/arena_startup_diff.py`. Compare any newly touched caller-visible mapped range if it lies outside existing snapshots. Report the first differing checkpoint with guest PC/address and ARM vs Wasm values.

## Keep the handoff useful across future sessions

- `AGENTS.md` contains durable project rules and is the first file any coding AI should read.
- The **top Resume here** block in `PROGRESS.md` is the authoritative current state: tested code SHA, exact reproduction commands, evidence, passed/failed/not-run checks, known limits, and exactly one next action. Update it after every meaningful checkpoint; never rewrite older history to make it look current.
- `NEXT-AI.md` is the active, task-specific playbook: checkout instructions, prerequisites, relevant code map, acceptance criteria, tests, and safe checkpoint procedure. Refresh its milestone and code map when the task changes; do not let this file override newer verified status in `PROGRESS.md`.
- Relevant README files explain implementation details. If docs conflict, use the newest verified evidence in `PROGRESS.md`, inspect the source/tests, then reconcile the docs in the same checkpoint. Label observations, inference, and unverified claims separately.
- A new AI should report its starting branch/SHA and clean-tree status before edits; preserve existing regressions and run the documented gate before handoff. If inputs or tools are unavailable, stop at the exact setup boundary and mark affected tests **not run** rather than claiming success.

## Working method: how to make progress here

1. **Resume from evidence, not memory.** Start from `wasm/handoff-verified-setup` and make a new task branch before edits. Verify the clean worktree and record the starting SHA. Read `AGENTS.md`, this handoff, the top **Resume here** section of `PROGRESS.md`, and the relevant README. Older progress entries are history; the top resume block is the status source of truth. The tested code checkpoint is `51c3e4c4953a50a4087ee3dc74b315ba7b234748`; the handoff branch contains documentation updates only.
2. **Keep milestones narrow and runnable.** Establish one concrete ARM boundary, then make a regression that can reproduce it. Trace ARM first; only then lift/wire the necessary instructions or call. Avoid speculative refactors. Preserve all existing test modes and regressions. If blocked, leave the smallest runnable reproducer and report the first unsupported call or mismatch rather than broadening scope.
3. **Compare like with like.** For fresh-startup claims, ARM and Wasm must follow the same call sequence from equivalent initial conditions. The Wasm path must use the same fresh instance and live guest arena from initialization onward. The host may supply/protect backing pages and platform services, but must not seed allocator metadata, restore an ARM snapshot, reset the instance between calls, allocate on behalf of the guest, or inject expected return values. A snapshot can be useful for a separately labelled isolated test, but it does not prove integrated startup. Explicitly label fixture bindings, synthetic setup, unsupported paths, and what the test does not prove.
4. **Use the reference to discover behavior, not assumptions.** For each new call, record the ARM callsite, target and ARM/Thumb mode, arguments, entry state, return PC/result, caller-visible registers and relevant writes. Do not infer semantics from names like `malloc` or `realloc`; verify the actual path. If it stops at an import or unsupported instruction, record the exact first boundary and state. Don't fake progress past it.
5. **Make comparisons diagnostic.** Compare control flow, caller-visible registers/flags where relevant, returned guest pointer, and meaningful guest memory/allocator state at named checkpoints. On mismatch, report the first differing checkpoint/address and ARM versus Wasm values, plus the exact command to reproduce it. Keep checks strict; never weaken assertions simply to get a green test.
6. **Checkpoint honestly and often enough to resume.** Finish a small working slice, run the applicable regressions, update the top **Resume here** block with exact commands and passed/failed/not-run status, then commit on the continuation branch. Don't leave the user with several loose source files or claim a checkpoint exists unless a commit/bundle was actually verified. Prefer a branch in GitHub; if that cannot be pushed, provide one verified bundle containing the code checkpoint and name any prerequisite commit. Communicate blockers plainly.

## 1. Repository, fixtures, and safety

- Repository: `iAyenaye/PES2011-WASM`; handoff branch: `wasm/handoff-verified-setup`; tested code checkpoint: `51c3e4c4953a50a4087ee3dc74b315ba7b234748`. Never overwrite prior branches, push to `main`, or force-push. Work on a new task branch; verify the remote SHA after a push.
- Read [AGENTS.md](AGENTS.md), [Resume here in PROGRESS.md](PROGRESS.md#resume-here--first-startup-realloc-and-caller-writeback-verified), and [README-CONSTRUCTOR.md](README-CONSTRUCTOR.md) before changing code. Inspect `git status`, `git branch --show-current`, and `git rev-parse HEAD` first.
- Tests require local copies of pinned `PES2011.s3e` and `libpes2011.so` as `$S3E` and `$LIBPES`; their source, SHA-256 hashes, and Python dependency file `constructor/requirements-test.txt` are documented in `PROGRESS.md`. Also use the listed Python, Node, and `sha256sum` prerequisites. Verify fixture hashes. If a fixture or dependency is unavailable, say which and mark affected tests **not run**; do not substitute a different binary.
- Keep original game binaries/assets, credentials, and generated outputs that embed original library bytes out of Git. Put generated build products in a temporary directory and clean them up. Avoid checking in binaries merely to make the AI's environment convenient.
- Preserve the checked-in prototype unless the milestone genuinely requires changing it. If changing the default prototype, keep tracked WAT/Wasm/checksums synchronized and retain the byte-identical rebuild check.

## 2. Verified baseline and its limits

Run the current baseline once from repository root after fixtures/dependencies are set up:

```sh
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES" --through-realloc
```

The latest reported test uses one fresh Wasmtime instance: real initializer with host-backed `valloc`, `malloc(0xa00)` -> `0x0a0013a0`, `malloc(0x10)` -> `0x0a001da8`, then `s3eReallocBase(NULL, 12)` through caller buffer writeback. It reports matching registers and 3,182,616 bytes at the added checkpoints, stopping at `0x4a139d24`. The `0x4a000054` fixture call is directly bound to Thumb `0x010411c9`; this is not proof of Android import resolution. No ARM snapshot, seeded allocator metadata, or injected return is used in that fresh-instance test.

This proves only the traced startup sequence through that boundary. It does **not** establish default browser boot, a rendered frame, gameplay, non-null realloc behavior, or execution beyond `0x4a139d24`. The older `default_malloc_diff.py` can use ARM-captured state as an isolated regression; do not present that isolated test as fresh Wasm startup. The `run-pes-gate.sh` script was previously reported absent; use the documented shell regression commands and the top checkpoint-specific commands in `PROGRESS.md` and report any missing checks accurately.

## 3. Next milestone: trace and compare `s3eMallocBase(0x90)`

1. **ARM reference first.** Continue the existing ARM startup trace from `0x4a139d24` through the next `s3eMallocBase` request, observed size `0x90`. Establish callsite, actual destination and instruction mode, arguments, return boundary/result, heap changes, and first caller use if reachable. If it does not return, record the exact boundary and reason.
2. **Add an opt-in Wasm extension.** Extend the existing differential test without changing its default stop-before mode or `--through-realloc` behavior. Reuse the existing harness/lifter where supported; implement only the minimum required path. Keep the whole sequence in the same fresh Wasm instance and same live arena, with no reset, seeded metadata, ARM snapshot, host-side allocation, or synthetic return.
3. **Compare checkpoints.** Check the call entry and return/next boundary, caller-visible registers, return pointer, and relevant memory. Compare the first caller use if reachable. If it diverges, leave strict assertions and report exact address/checkpoint and expected ARM versus observed Wasm values. If only the ARM trace is complete, commit that runnable trace and explicitly mark Wasm coverage incomplete.

## 4. Regression gate and handoff

- Follow the exact documented regression gate in `PROGRESS.md`; do not assume an undocumented script exists. Keep the baseline modes, ARM trace, isolated malloc regression, constructor/allocator tests, instruction checks, Node smoke/heap tests, checksums, and byte-identical prototype build checks covered as listed there. Run what applies and report each result as **passed**, **failed**, or **not run** with a short reason.
- Update the top **Resume here** block in `PROGRESS.md` without deleting old notes. Include current branch/SHA, exact commands, actual evidence, known limitations, separate pass/fail/not-run status, and one specific next action. Never claim a broader milestone based on a narrower fixture or harness test.
- Commit the smallest useful result (including a runnable blocker if necessary) on a new continuation branch. With publication approval, push only that branch, never `main` and never force-push; verify the remote branch resolves to the full commit SHA. If the remote cannot be used, make and verify one Git bundle containing the complete continuation and identify its prerequisite. Do not send multiple standalone scripts when a branch or single bundle is available.
- Final update to the user should be concise and factual: repository, branch, full SHA, verified remote link or bundle, what tests passed/failed/not run, exact new test command, first remaining blocker, and one next action. Do not claim tests were run if they weren't.

## 5. Immediate task summary

Starting from the verified realloc checkpoint, rerun `--through-realloc` once. Then trace the next ARM `s3eMallocBase(0x90)` call from `0x4a139d24` and extend the same-instance Wasm comparison through its observed return or first caller use. Preserve the existing checks; commit and update `PROGRESS.md` even if the honest result is a runnable first-divergence report. The longer-term destination remains a real browser match, but graphics and gameplay are later milestones.
