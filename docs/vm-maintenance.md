# Fork maintenance on feature/h16b0-support

Baseline 1538ea63. Keep all runs local. Critical decisions go to the
operator in the active Codex chat. Never include identifiers or raw payloads.

| Priority | Contract and partitions | Acceptance evidence | Blocker at intake |
| --- | --- | --- | --- |
| P0 | Locked Python and Node builds, generated assets, isolated Core | Bootstrap, build, local startup and shutdown without hardware | Missing tools and browser libraries |
| P1 | Fork checks and diagnostic failures | Ruff, explicit failure status with sanitised output, simulated success and failure | 46 lint findings and session CLI exits successfully on exceptions |
| P1 | Shared runtime, frontend and H16B0 regression | make check including independent regeneration, coverage and mobile WebKit | Pending |
| P2 | Intermittent master brightness and incomplete segment confirmation | Reproduce with simulated transport before changing ownership or retries | No deterministic reproduction yet |
| Deferred | Persistent recovery and custom authoring | Separate scope and evidence required | See [owner record](h16b0-development.md) |

The owner reported 29/29 regular checks on 97242d1. Retain the fork-local
designation and the guard against restoring unknown static intent.
Keep probe scripts and fork CI separate from any future upstream proposal.

## Local VM runbook

The ARM64 VM uses a checkout-local environment. From the repository root,
run `source .build/env` before invoking Make. The ignored environment points
to user-installed Node 26.15.0, Kaitai 0.11, Java 21 and uv, local browser
libraries and a VM-only asyncio polling adjustment. Socket sends from
worker threads are denied here. The adjustment limits selector waits to
10 ms so that queued callbacks run. Timing results need confirmation in
an unrestricted test environment. Keep the adjustment out of shipped code.

Run `.venv/bin/python .build/core.py --smoke` for one Core startup and stop.
Omit the flag for a foreground instance. Core loads the local component,
config flow, light and number platforms. This headless instance does not
run onboarding, create device entries or connect to Bluetooth. Its private
storage stays under `.build/ha`. Avoid the default CLI bootstrap, which
automatically starts additional services outside this smoke test.

The sandbox mounts the original Git metadata read-only. The first two
commits are on the original branch. Run `.build/git-local log -5 --oneline`
to inspect the continuation in the local repository sharing this worktree.
Preserve the bundle before cleaning ignored files. Do not apply it over
the existing modified worktree.

## Review and decisions

The fork diverged across 40 files in 70 commits through 1538ea63. Runtime
changes span revision selection, source wake, catalogue validation, scene
and music selection, and sensitivity reporting. The independent protocol
generation covers 223 schemas. Keep the experimental scripts local.
The session CLI now emits sanitised JSON and exits 1 on exceptions.
An empty scan remains a completed scan. The resident music guard captures
an optional transaction, checked again inside the nested writer. Its type
now reflects both stages without weakening any ownership check.

| Additional case | Evidence | Acceptance |
| --- | --- | --- |
| Master level across interrupted page sequence | Owner reported 20/80/20 with base only and both sources | Inject AA04 between A5 pages and check master, source levels and flags via light entities. This covers interleaving only, without disconnect or physical delivery. |

Use `.build/check-vm` to capture a timestamped Make log and append the
result to `.build/check-history`. A failure emits a terminal bell and
preserves the failing exit status. During an active task Codex can send
critical decisions through chat. There is no unattended external notifier.

## Remaining work

1. Re-run the gate inside a sandbox that permits local test servers and
   WebKit IPC. The browser launcher in the VM copy retains local library
   paths. OS package detection was skipped for a launch diagnostic because
   the libraries were unpacked locally. A browser page still requires IPC.
2. Keep the master brightness incident open. Synthetic notifications
   reproduce interleaving with stable levels. They cannot establish why
   a connection became stale or whether a real lamp visibly changed.
   For an interrupted paint, trace write confirmation across
   the subscription change before altering reconciliation.
3. Preserve the existing cold-start recovery refusal. Unknown intent
   after disconnect cannot be inferred from palette bytes. Additional
   firmware and custom authoring need independent evidence.

## Local evidence on 2026-12-17

Core 2026.11.3 reached RUNNING with the local 8.0.0-rc.77 modules and
then STOPPED. The VM-only `.build/reconnect.py` exercise used two simulated
clients and real notification callbacks. Disconnect after A5 pages 1–2
cleared collection. Late callbacks from the old client were ignored.
Pages 3–5 alone on the new client did not publish a mixed observation.
A full fresh read restored eight 40% and nine 60% levels with their
respective colours. No paint, physical write or exact Kelvin restoration
was exercised. This evidence supports retaining the current guard.

Both CLI cases and both master/source partitions passed in the full run.
Ruff, Vulture, mypy (472 files), frontend type checking, 375 frontend unit
tests, 350 parser tests and independent generated-output comparisons passed.

Final source 076e9de9. The 10,154 Python cases produced 9,973 passes,
79 skips and 102 failures at local aiohttp socket creation. Coverage
including branches was 88.68% on this incomplete run. The gate stopped
before browser tests. See `.build/final-check.log`, `.build/coverage.log`
and `.build/web5.log`. The branch is not cleared for publication.
