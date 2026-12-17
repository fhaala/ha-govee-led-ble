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
libraries and fonts. Request scoped permission for local test sockets and
WebKit IPC. The Vite fixture server binds to 127.0.0.1. The VM launcher
retains unpacked library paths and skips Playwright's OS package inventory.
The earlier asyncio polling adjustment is disabled.

Run `.venv/bin/python .build/core.py --smoke` for one Core startup and stop.
Omit the flag for a foreground instance. Core loads the local component,
config flow, light and number platforms. This headless instance does not
run onboarding, create device entries or connect to Bluetooth. Its private
storage stays under `.build/ha`. Avoid the default CLI bootstrap, which
automatically starts additional services outside this smoke test.

Use the original checkout for all Git operations. Request scoped write
permission if Git metadata is read-only. The original branch advanced
from 4877d2bb to 4c97107f after verifying ancestry and matching the working
files. All six commit IDs since 1538ea63 are preserved. Git fsck passed.
The full backup is `.build/backup-4c97107f.bundle`. Verify it with
`sha256sum -c .build/backup-4c97107f.sha256` and `git bundle verify
.build/backup-4c97107f.bundle`. Preserve it before cleaning ignored files.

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
| Disconnect after two A5 replies | H16B0 paint and relative level through simulated GATT | Reject incomplete confirmation, never replay the write, ignore old callbacks, publish only a complete new observation. |
| Connected client cannot be reused | Encryption readiness, receive timeout, incomplete segment or bulk query | Record the first failed condition and model without a device address. Preserve replacement and cleanup. |

Use `.build/check-vm` to capture a timestamped Make log and append the
result to `.build/check-history`. A failure emits a terminal bell and
preserves the failing exit status. During an active task Codex can send
critical decisions through chat. There is no unattended external notifier.

## Remaining work

1. Keep the master brightness incident open. Synthetic notifications
   reproduce interleaving with stable levels. They cannot establish why
   a connection became stale or whether a real lamp visibly changed.
   For an interrupted paint, trace write confirmation across
   the subscription change before altering reconciliation.
2. Preserve the existing cold-start recovery refusal. Unknown intent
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

Initial restricted run on 076e9de9. The 10,154 Python cases produced 9,973 passes,
79 skips and 102 failures at local aiohttp socket creation. Coverage
including branches was 88.68% on this incomplete run. The gate stopped
before browser tests. See `.build/final-check.log`, `.build/coverage.log`
and `.build/web5.log`. The branch is not cleared for publication.

On 4c97107f all 102 previously blocked cases passed with local socket
permission and unchanged assertions. The exact test IDs are recorded in
`.build/socket-tests.txt` and the result in `.build/socket-rerun.log`.

The first browser run reached WebKit but could not initialise EGL.
The VM environment now points to Mesa's local EGL vendor and DRI driver
directories and uses software rendering without a display. With these
settings, `make check` passed on 4c97107f. Python reported 10,075 passes
and 79 skips with 89.57% coverage including branches. All 63 mobile
WebKit tests passed. See `.build/vm-verified.log`. No assertions changed.
