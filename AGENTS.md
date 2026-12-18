# Working on PES2011-WASM

- Read the **Resume here** block in `PROGRESS.md` and the relevant README before changing code. Verify the named Git checkpoint, branch, and working tree. Use a separate continuation branch; don't overwrite work, push to `main`, force-push, or publish without approval.
- Keep original binaries, assets, and any outputs embedding them outside Git. Use the pinned fixture revisions and verify their hashes. Keep tracked WAT, Wasm, and checksums in sync when changing the default prototype.
- Keep game logic in Wasm and platform services in the host. Prove a new path on the ARM reference before lifting it. Label seeded tests, direct fixture bindings, unsupported boundaries, and unobserved paths explicitly. Don't count stubs or injected allocator metadata as startup.
- Reproduce the baseline, run the regression gate before handoff, and record passed, failed, and not run separately. Keep old progress notes; update the top block with the verified checkpoint, exact commands, known gaps, and one next action.
