# Continue the PES 2011 browser port

**Start here:** Check out `wasm/realloc-startup-continuation` and read [AGENTS.md](AGENTS.md) and [Resume here in PROGRESS.md](PROGRESS.md#resume-here--first-startup-realloc-and-caller-writeback-verified). The tested code checkpoint is `51c3e4c4953a50a4087ee3dc74b315ba7b234748`; this handoff is documentation only. The long-term goal is a match you can start, control, and finish in the browser. This session is about the next startup allocation, not graphics or a general lifter rewrite.

## Baseline

With the pinned local `S3E` and `LIBPES` fixtures and dependencies from `PROGRESS.md`, run from the repository root:

```sh
python3 constructor/arena_startup_diff.py "$S3E" "$LIBPES" --through-realloc
```

The previous run reported a match through the real arena initializer, `malloc(0xa00)`, `malloc(0x10)`, and `s3eReallocBase(NULL, 12)` through caller writeback, stopping at `0x4a139d24`. This is not proof of browser boot or realloc with a non-null pointer. If the fixtures are missing, report that blocker; don't substitute unpinned binaries or commit the game fixtures.

## Next milestone: `s3eMallocBase(0x90)`

1. Extend the ARM reference trace from `0x4a139d24` through the next `s3eMallocBase(0x90)` call. Record the actual target and instruction mode, arguments, return boundary and guest pointer, and relevant heap changes. Capture the first caller use of the returned pointer if reachable.
2. Extend the Wasm differential to those same checkpoints in the **same fresh instance and live arena** as the earlier startup sequence. Compare caller-visible registers, control flow, and relevant memory. Do not reset the instance, seed allocator metadata, restore an ARM snapshot, or inject a return. Keep existing test modes as regressions.
3. Run the documented regression gate. Update **Resume here** with the exact command, what passed, failed or was not run, and one next action. If blocked, commit a runnable trace or reproducer naming the first unresolved boundary or ARM/Wasm mismatch; don't call the milestone complete.

Commit on a new continuation branch. If publishing, push only that branch, never `main` or a force-push, and verify the remote SHA. If publishing isn't possible, leave one verified Git bundle rather than loose files.
