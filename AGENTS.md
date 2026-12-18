# Working on PES2011-WASM

## Durable project rules

- Keep the long-term goal in view: start, control, and finish a PES 2011 match in the browser, with game logic in Wasm and platform services in the host. Do not describe a trace harness, isolated allocator test, or startup smoke as a playable browser game.
- Read the **top Resume here** block in `PROGRESS.md`, then `NEXT-AI.md` and the relevant README before work. `PROGRESS.md` is the source of truth for current verified status; old entries are history. `NEXT-AI.md` is task-specific and must be refreshed when the milestone changes. Keep these roles consistent.
- Before edits, verify repository, current branch, `git rev-parse HEAD`, and clean working tree. Make a new continuation branch; never overwrite another branch, push to `main`, or force-push. Publish only when the user has asked for publication. After a push, verify the remote branch resolves to the full commit SHA.
- Trace the ARM reference first. Do not infer behavior from API names. Record callsite, target and ARM/Thumb mode, arguments, return or exact stop boundary, relevant registers, writes, and caller-visible effects. Then add the smallest runnable Wasm comparison.
- Keep comparisons honest: use equivalent fresh state and the same Wasm instance/arena for integrated startup. Do not seed allocator metadata, restore ARM snapshots, reset between calls, allocate for the guest, or inject expected returns as proof of integrated behavior. Label fixture bindings, synthetic setup, isolated tests, unsupported boundaries, and unverified behavior.
- Preserve existing tests and strict assertions. Diagnose first divergence with exact PC/address and ARM-vs-Wasm values; do not weaken checks to get a pass. Run the documented regression gate and report each relevant test as **passed**, **failed**, or **not run**, with reasons.
- Keep original game binaries/assets, credentials, and generated outputs embedding library bytes outside Git. Use only pinned fixture revisions and verify hashes. Preserve checked-in prototype files; if changing default WAT/Wasm, update checksums and retain byte-identical rebuild verification.
- Keep prior progress notes. Update the top resume block with the tested code SHA, exact commands, measured evidence, gate status, known limitations, and one concrete next action. Never claim a test was run if it was not.

## Handoff file responsibilities

- `AGENTS.md`: these durable rules; edit only when project-wide practice changes.
- `PROGRESS.md`: authoritative verified state and chronological history; update the top block after each checkpoint.
- `NEXT-AI.md`: active task instructions, code map, setup and acceptance criteria; refresh it for each new milestone and reconcile it with `PROGRESS.md`.
- Relevant README files: technical and architecture details. If sources conflict, inspect code/tests and latest verified evidence, then reconcile in a checkpoint.
