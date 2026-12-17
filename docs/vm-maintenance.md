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
