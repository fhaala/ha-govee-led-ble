# Fork maintenance on dev/codex-h16b0

Baseline 1538ea63. Keep all runs local. Critical decisions go to the
operator in the active Codex chat. Never include identifiers or raw payloads.

## Resume here

Use the original checkout on `dev/codex-h16b0`. Check `git status -sb`
and `git log -5 --oneline` before continuing. All work stays in the VM.
Never access production Home Assistant or the Mac. Only fast-forward
pushes to fhaala/ha-govee-led-ble on this development branch and unique
non-latest prereleases of its verified tip are authorised. Keep master,
feature/h16b0-support and upstream unchanged. Check workflow triggers
before publication. Never dispatch external CI or make a regular release.
Keep private proxy credentials, addresses and snapshots out of Git and logs.

| Priority | Contract | Evidence | Status |
| --- | --- | --- | --- |
| P0 | Locked tools, generated assets and isolated Core | Bootstrap, build, headless startup and shutdown | Complete |
| P1 | CLI failures and shared checks | 3f2690a9, 4d40382c, full local gate | Complete |
| P2 | Master level independent of retained source levels | 076e9de9 simulated interleaving and [7473defb hardware record](h16b0-development.md#2026-12-17--vm-proxy-master-brightness-check) | Verified for the recorded partitions |
| P2 | Last A5 page missing while connected | Paint and level, including a late fifth page | No replay or false confirmation. New subscription must acquire all 17 positions. |
| P2 | Incomplete segment confirmation | 6a699cc7 simulated disconnect during both paint and relative level readback | Regression covered |
| P2 | Distinguish reasons for a reconnect | 25a88718, four diagnostic cases | Await a matching real incident before changing retry behaviour |
| Deferred | Persistent recovery and custom authoring | [Owner record](h16b0-development.md) | Separate scope and evidence required |

### Next investigation

The earlier debug message was shared by four paths. It cannot establish
that the lamp stopped transmitting. At the next naturally occurring failure
in the VM, capture the sanitised operation, first failed reuse condition,
last complete A5 page and whether the client changed. Do not reproduce an
outage by interrupting a real write. Start with the matching simulation.

| Debug reason | Follow-up |
| --- | --- |
| `encryption_not_ready` | Check negotiation and subscription lifetime. |
| `receive_timeout` | Compare last receive time and subscription start with the stale threshold. |
| `incomplete_segments` | Check missing pages and the collection deadline in `_send_state_queries`. |
| `incomplete_bulk` | Inspect bulk collection on profiles supporting that path. |

For a focused VM check with local socket permission, run
`.venv/bin/pytest tests/test_coordinator_segments.py tests/test_coordinator.py -k 'h16b0_interrupted or replaces_unusable_client' -q`.
The simulated GATT writer exercises the real notification callbacks and
disconnect handler. The connection factory is substituted. No claim is
made about the radio, physical delivery or the reason for the original loss.

Only use the authorised Bluetooth proxy from the isolated VM instance for
a specific unanswered hardware question. Check current identity and state,
plan restoration before writing and compare independent readback afterwards.
Never reuse the earlier snapshot as a restoration target. Ask first about
unknown writes, firmware changes or changes without reliable reversal.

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
   The disconnect simulation covers a lost client. A connected client
   missing a page until its deadline is a separate failure case.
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

## Latest verified source — 25a88718

The four reconnect cases reproduced the misleading address-bearing log
before the fix and passed afterwards. The same conditions run in the same
order. Only the diagnostic changed. Both interrupted confirmation cases
passed with one command, two page replies before disconnect and a full
new palette after reconnect. No additional hardware writes were needed.

`make check` passed locally. Python recorded 10,080 passes, 79 skips and
89.57% coverage including branches. The 350 independent parser cases,
375 frontend unit tests and 63 mobile WebKit cases passed. The local log
is `.build/check-25a88718.log`. No release or publication was performed.

## Development branch operation

The development branch starts at 29107738. The first milestone a9ccbb00
adds a connected timeout case to the existing disconnect regression.
On paint failure the simulated source-colour reconciliation retires the
client. A level timeout leaves the subscription marked incomplete.
Neither case accepts a late fifth page or repeats the command. The new
subscription needs all 17 positions. This is simulated evidence only.

| Operation | Scope | Acceptance |
| --- | --- | --- |
| Local candidate | Exact clean development tip, locked dependencies | Full Make gate, deterministic HACS ZIP, matching version, checksum and isolated import |
| Recovery | VM user timer and persistent pending work | One worker, bounded retries, no idle model calls, no automatic hardware access |
| Publication | Fork development branch only | Audit pending commits and triggers, verify remote tip, reserve a new tag, verify uploaded ZIP, publish as prerelease with Latest disabled |
| Notifications | Operator only | Fixed messages for decisions, permissions, hardware problems and qualified candidates. No diagnostics or secrets |

### Resuming in the VM

Run `git status -sb` first. Use `systemctl --user status govee-maintenance.timer`
and inspect `~/.local/state/govee-maintenance/state.json` for pending work.
The VM keeps its runner under `~/.local/lib/govee-maintenance`. This is a
local operator service, outside the HACS integration. Its timer checks for
pending work. A completed queue stays idle. A paused queue needs the named
prerequisite or explicit review. Stop the timer before manual development
and check that the service is inactive. Never start a second worker during
a running check. Leave dirty work intact for review after an interruption.
Do not run `make clean` in the VM checkout. It deletes local VM state.

Release evidence belongs under the user state directory, indexed by
commit. Keep the candidate notes, ZIP, checksum, check log and Git bundle
together. Never publish the log, bundle, local runner or private files.
Record source SHA and package version in the notes. Hardware results
from earlier builds do not qualify a new install. If a tag or release
already exists, stop and inspect it before choosing the next number.
