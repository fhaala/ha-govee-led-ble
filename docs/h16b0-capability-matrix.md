# H16B0 capability matrix and completion plan

This matrix separates software support from physical evidence. “Confirmed” means a documented owner or VM-proxy observation. BLE readback does not establish visible output unless the record explicitly says the owner observed it.

## Comparison basis

Result: MIXED

The qualified lamp can run built-in scenes, music selectors and static RGB compositions. Studio can paint a complete light source in one edit and open the lamp's 101 layered scene templates. Standalone DIY uploads and exact recovery of unknown colour intent need additional evidence.

This audit starts at f6ae3a78 on 2026-12-17. The [original project](https://github.com/teh-hippo/ha-govee-led-ble) comparison uses the fork's shared ancestor 7a9b07ae and the active [model profiles](../custom_components/ha_govee_led_ble/const.py), [release contract](../custom_components/ha_govee_led_ble/effect_contracts.py) and [catalogues](../custom_components/ha_govee_led_ble/effect_catalogue_registry.py). The [owner record](h16b0-development.md) covers firmware 1.00.23, Pact 1/3 and encrypted V2. VM checks qualify the advertisement and current session independently. A different or absent Pact has only scalar bootstrap, with control writes blocked. No other H16B0 revision is qualified.

| Comparison profile | Reusable architecture | Product distinction |
|---|---|---|
| H607C Floor Lamp 2 | Two light sources, shared command, acknowledgement and setting grammar, zoned native scene route | Pole 1–8 and Base 9–13. Its physical IC counts, companion music bodies, DIY and layered scene layouts are specific to that lamp. H16B0 has Base 9–17. |
| H60B0 Uplighter | Source-aware presentation, segment recovery, separately selected native controls | Nine logical positions plus a separately addressed bottom light. Retained colour semantics and music zones require independent evidence. |
| H61F5 Strip Light 2 Pro | Extended static masks crossing bit 15, four slots per page | Geometry depends on IC count up to 20 positions. H16B0 has 17 fixed logical positions. |
| H617A RGBIC strip | Shared saved, preview and deployment paths, painted, single and multi-layer DIY | Fifteen positions in five groups of three. DIY slot and activation grammar cannot be inferred from Canvas. |
| H6199 DreamView T1 | Revision-dependent Studio projections, native music, palette DIY | Fifteen positions on the main profile. Camera and video controls have no corresponding lamp evidence. |

## Whole-device evidence ledger

| Capability | Current H16B0 implementation | Hardware evidence | Remaining gap / next action |
|---|---|---|---|
| Discovery and setup | HA Bluetooth discovery, Pact identity, revision-gated profile, encrypted setup readback | Proxy observed one Pact 1/3 encrypted advertiser. Isolated Core commissioning tested with a simulated V2 lamp | Check physical commissioning and reconnect on the proxy |
| Power and master brightness | Native light controls and readback | Owner regression 5/5; VM proxy 100→80→100 during scene, exact readback restored | Visible result for VM test unobserved. Capture next naturally occurring brightness fault |
| RGB and Kelvin | Native full-device and segmented codecs, 2700–6500 K | Owner regression 2700/6500 K and RGB; segment intent restored in tests | Qualify arbitrary segment subsets and RGB/Kelvin mixtures through public HA operations |
| Pole and base | Separate power entities, shared native source grammar, source-specific segment maps | Owner regression tested independent switches and colors, both visible source areas | Physical upper/lower base rings share one enable. Test external state changes and restart reconciliation |
| Seventeen logical segments | Five pages, segment RGB, brightness and Kelvin writers; Canvas uses common segment contract | Owner checked independent colors and 40/60% levels; proxy read all 17 and restored state | Verify Canvas edit/clear/save/apply and refresh against an independent live connection |
| Native scenes | All 116 entries compile to their original packets through Studio. 15 plain selectors and 101 type-6 layered scenes | Owner checked Rainbow, Reading, Ocean and three further scenes. VM observed selector 16037, catalogued as Mysterious | Selector readback cannot establish the applied colours. A physical pass over the catalogue is outstanding |
| Layered scene editor | 385 layers across 101 templates round-trip byte for byte. Per-device defaults, Apply and reset tested with Ocean | Stock Ocean has a positive A3 0A acknowledgement and selector 15996. Edited colours tested in software only | Verify a palette edit visually on a recoverable baseline. Preserve opaque trailers. Source mapping and DIY geometry cannot be inferred |
| Music mode selection | Thirteen admitted selectors, resident switching and sensitivity entity. App Custom (0x82) reports a read-only mode on the primary light | Owner verified all 13 in two activation series, including 31/31 steps for the ten additional modes | Verify all templates and external changes through Studio. No 0x82 write |
| Music sensitivity | Native slider, bounds and fresh status readback. All 13 Studio templates pass saved deployment at both endpoints | Owner tested values 30/70, 55, endpoints and selector retention in historical checks | Requalify non-disruptively through current HA entity. No sensitivity write needed for basic selection |
| Music palettes | Selector writes use a zero tail. Status has opaque bytes | Captures show retained palette bytes unchanged across selected modes | Palette authorship/upload unsupported by evidence. Read-only compare other selectors and RGB/Kelvin retained banks |
| Native DIY effects | No H16B0 effect workflow or upload declaration | No H16B0 upload acceptance recorded | Unknown support and wire grammar. Compare H617A/H6199 implementation, then collect read-only status/catalogue evidence. Ask before any new upload command |
| Effect Studio discovery and controls | Native scenes, layered edits and music feed shared Studio alongside the RGB Canvas | H16B0 fixture tests cover server-driven compatibility and editor fallback | Validate Live, authorization and native selector projection in VM |
| Live preview, save and cancel | Simulated Live and cancel across Canvas, music, plain selectors and layered scenes. Strict restoration qualifies all three tested static baselines | No H16B0 Live/DIY hardware qualification recorded | Observe a reversible Live session from a complete static baseline. No standalone DIY on this route |
| Canvas and segment authoring | Shared RGB segment Canvas, 17 positions, fill and clear per source, mobile save and recall | Readable/writable segment protocol and owner RGB/segment checks | Qualify visible segment boundaries and source actions on hardware |
| External state synchronization | Notifications/readback for power, brightness, mode, sources and pages | Repeated status readbacks and owner restart checks | Exercise state changes made in vendor app and verify entities refresh without stale optimistic values |
| Static recovery and Effect Off | Shared recovery admission; conservative when baseline unknown | Owner reported effect-off restoration when baseline qualified; mixed retained static banks observed during music/scene | Persistent/cold recovery deliberately absent after failed experiment. Do not infer native Kelvin intent from RGB pages |
| BLE reconnect | Shared guarded transport; reconnect reason diagnostics and incomplete-page invalidation | Simulated disconnect and late page coverage; live proxy session succeeds | No fresh reproducible radio fault captured. Record reason and page deadline on next natural incident |
| HA entities | Primary light, Pole/Base lights with retained effect levels and music sensitivity number | Isolated Core registers one device, four visible entities and two hidden area switches. Owner regression exercises core controls | Confirm the real lamp's registered state, translations and control permissions |

## Studio gaps and acceptance plan

| Priority and contract | Partitions and evidence | Acceptance and proof boundary |
|---|---|---|
| P0. Read-only hardware qualification | Current Pact 1/3, idle proxy, one advertising target. Compare mode selectors and five pages in the VM | Match power, master, settings and all 17 records twice through encrypted reads. Stop on conflict or competing connection. No visible result inferred. |
| P1. Source-aware Canvas | Existing source map, H607C, separate native sources, no-source and unqualified profiles | Project only complete logical partitions. Fill or clear one source in a single draft update, preserve siblings, save and reopen on mobile. Canvas continues to use ordinary static RGB. |
| P1. Apply, Live and cancellation | Complete RGB versus mixed native Kelvin, incomplete baseline, newer foreground request | Exercise WebSocket and real coordinator against simulated notifications. Confirm masks at 8/9 and 16/17, levels, restoration ownership and absence of uploads. |
| P1. Native scenes and music | 116 scene selectors, 13 activatable music selectors, read-only 0x82, unqualified revision | Exercise templates, saved and direct entry, sensitivity limits, mode attribution and readback. Separate upload acknowledgement from selector observation. |
| P1. Setup and external changes | Discovery with and without fresh identity, independent sources, missing and contradictory reports | Verify public HA entity registry, available controls, source enable and relative levels, mode and sensitivity freshness across reconnect. |
| P2. Edited scenes, palette, layered, painted DIY, single, mixed, Workshop and advanced effects | Inspect exact scene bodies. Distinguish retained authored content from raw catalogue replay. No DIY selector or physical IC geometry captured. | Implement only independently evidenced edits. A shared carrier cannot qualify another body, activation, acknowledgement or restore path. |
| P2. Cold recovery | Existing owner observations include identical RGB records with ambiguous native semantics | Keep qualified recovery available. Refuse uncertain writes across restart. Revisit persistence only with evidence for binding and invalidation. |

## Prioritized work

| Priority | Work | Evidence threshold | Validation |
|---|---|---|---|
| P0 | Exercise H16B0 through isolated HA: discovery, entity registry, segment Canvas, scenes, music and external refresh | Existing declared/readable/writable contracts only | HA Bluetooth fixtures first; then one controlled proxy session with state snapshot and restoration |
| P1 | Close the public workflow gaps for Canvas and Effect Studio | Shared operations already accept H16B0 capabilities | Add public-entry tests for preview admission, Apply, cancel, source segmentation and entity updates |
| P1 | Audit scene catalogue and all 13 music selectors | Existing exact catalogue and captured selector table | Compile/status round-trip partitions, then read-only hardware mode queries |
| P2 | Investigate persistent static recovery after a clean restart | Independent fresh state and explicit color semantics; prior attempt was inconclusive | Simulation across RGB, Kelvin and mixed layouts before any implementation; owner-approved controlled restart test only after reliable restore plan |
| P2 | Investigate DIY and custom palette support | Vendor-visible capability and device status/catalogue evidence | Read-only first. New write formats require user approval and captured baseline |
| P3 | Expand hardware revisions | Exact firmware/Pact evidence | Repeat only when a distinct revision is available |

## Follow-up acceptance

| Contract | Evidence and partitions | Acceptance |
|---|---|---|
| Studio Canvas permission lifetime | Saved and snapshot Apply use the same static deployment. The existing permission check precedes storage and segment writes. | Change primary-light control permission after group one, retain read access and require rejection before group two. Verify all five pages for permitted and interrupted applications through a simulated radio. |
| Catalogue recall | Before the workflow fix, 101 type-6 scene details decoded as layered content and failed the compiler's workflow check. 15 plain selectors passed. H607C admits layered edits. | All 116 H16B0 catalogue details must compile to the exact native packets. Preserve supported editing on H607C. No extra DIY route or unqualified revision. |
| External read-only music mode | App Custom produced selector 0x82. Only writable selectors appear in the light's effect list. | Represent the observed mode without advertising an activation. Keep an unqualified subscription, inactive mode and unverified settings distinct. |
| Commissioning and reconnect | An unsupported marker, an absent revision and a marker contradicting the advertisement each permit only scalar reads. An idle disconnect must not promote a conflicting radio identity. | Require translated HA errors and no writes on power and brightness requests. Recover from the conflict on a fresh qualified subscription. Confirm registered entities and retained levels under one selector. |

## Qualification log

On 2026-12-17, 972 targeted tests passed including HA Bluetooth discovery, config flow, V2 setup, unload, registry and service dispatch. Simulated external scene, music, source enable and static changes reached the registered entities. The test peripheral received exactly the requested sensitivity and master writes. Unsupported, absent and conflicting revisions permitted only scalar queries. Releasing a conflicting connection no longer enables controls from the advertisement alone. A later matching subscription recovered the full profile. The source lights expose `retained_brightness_pct` only for a complete, uniform area under one observed effect. A selector change between pages, unexpected disconnect or incomplete read invalidates that observation.

The full VM gate at 9ac24682 passed 10,125 Python cases with 79 skips, 89.63% coverage including branches, 350 parser cases, 378 frontend unit cases and 64 mobile WebKit cases.

On 2026-12-17, 684 focused deployment, restoration, WebSocket and preview cases passed. The H16B0 simulator accepts power, source, mode and five-page replies through coordinator notifications. Twelve Live sessions covered Canvas, Luminous, Rainbow and edited Ocean with RGB, mixed RGB/2700 K and split 2700/6500 K. Cancel restored all 17 positions, colour intent, levels, source flags and master state. Missing and rejected upload acknowledgements blocked activation. A later foreground command and a lost subscription both prevented stale restoration.

All 13 music templates survived storage and saved Apply at sensitivity 0 and 99, with exact selectors, zero write tails and retained opaque readback. Effect Off restored the original RGB bank. Saved and draft Apply now return `state_unavailable` for incomplete required observations. The tests distinguish missing source flags, colour mode and segment pages from a complete but ambiguous baseline. These are software results. The only radio in these tests is a simulator.

The app Custom fixture reproduced an incorrect Off effect on 2026-12-17. The qualified light now exposes the observed mode, label and read-only flag without offering an unwritable effect. The slider remains unavailable for Custom. The light and slider share a single confirmed mode and sensitivity observation, including after an optimistic update. Live sensitivity still requires the current subscription. Tests cover a transition through Luminous and Ocean, an unqualified Pact, disconnection, clean release, late replies and uncertainty. All 413 focused light, coordinator, number and candidate tests passed.

[Prerelease 8.0.0-rc.77.codex.2](https://github.com/fhaala/ha-govee-led-ble/releases/tag/8.0.0-rc.77.codex.2) at 080632f3 includes Canvas and the scene editor. Local qualification passed with 10,096 Python cases, 79 skips, 89.60% coverage including branches, 350 parser cases, 378 frontend unit cases and 64 mobile WebKit cases. The versioned HACS ZIP built identically twice and passed isolated Core loading, startup and shutdown. Tag, branch and uploaded archive digest were independently verified at publication.

On 2026-12-17 all 116 catalogue entries survived detail generation, JSON storage, compatibility and packet compilation. The H16B0 catalogue supplies its own type-6 bodies. The shared floor lamp codec reproduced all 385 layers and their trailers. An Ocean edit changed exactly one RGB triple in the assembled body and kept its activation packet. The default survived a repository reload, stayed private to its device, reached the mocked coordinator on Apply and reset without an extra write. All 238 focused Python cases and 378 frontend unit cases passed. The compiler requires a positive upload acknowledgement before activation. Device readback can only verify selection. No edited pattern was sent to the lamp.

On 2026-12-17 the saved and draft Canvas WebSocket tests both reproduced a missing control check after the first colour group. Both now reject the second group after permission is revoked. With permission intact the simulated radio receives masks 0xFF, 0xFF00 and 0x10000. Both paths use notification-based readback and preserve relative levels. All 573 focused WebSocket, segment, preview and deployment tests passed.

The upstream tip a00d1864 inspected on 2026-12-17 differs from 7a9b07ae only in dependency files. Model declarations and Studio code used for this comparison are identical. Commit 10a00b9e passed the complete local gate with 10,089 Python passes, 79 skips, 89.58% coverage including branches, 350 independent parser cases, 377 frontend unit cases and 64 mobile WebKit cases. The new mobile check covered fill, clear, save and recall on the H16B0 fixture at 320 pixels. The branch push was verified against its exact commit.

On 2026-12-17 the VM found one matching Pact 1/3 advertiser with all proxy slots free. The first attempt stopped during local Core setup before reading the lamp. After initialising the Core frame helper and replaying the previous snapshot offline, one encrypted V2 session obtained two identical independent status sets. Both AA05 query forms returned the same scene. Power was on, master 100%, both sources enabled, and all five pages agreed across reads. The production coordinator decoded all 17 logical positions. HA light properties showed Mysterious, master 255, Pole 102 and Base 153 on the 0–255 scale. No frames were rejected. No lighting command was sent and no restoration was needed.

The VM forwarded decoded replies to the coordinator and inspected entity properties. This exercises the parser and presentation logic. It does not qualify automatic discovery, actual HA service dispatch or visible light output. The active scene and ambiguous retained white intent precluded a reversible Canvas write on this baseline.

The editor uses the effective source partition for Canvas. Authored content keeps the ordinary complete RGB layout. Source shortcuts are absent on an unqualified Pact or an incomplete layout. The same projection includes the 13-position Floor Lamp 2 and excludes the separately controlled bottom light on the H60B0. Source fills have no independent transport or DIY permission.

## Hardware experiments

1. **Read-only synchronization.** Check free slots and unique fresh identity, then read power, brightness, both AA05 selectors, source flags and all five A5 pages twice. Feed validated data through the production parser. A mode change, busy proxy or inconsistent master level ends the experiment.
2. **Static composition.** Only start from a fully known, restorable static RGB appearance with independently verified levels, flags and no unowned changes. Record the entire baseline privately. Change boundary positions using existing masks, verify all positions, then cancel and compare the entire original appearance. Do not disturb an active scene or ambiguous white bank to set up this test.
3. **Music palette versus Custom.** Two owner-selected palettes on the same mode and sensitivity can distinguish which status bytes change. Compare power, both AA05 selectors, all A5 positions and opaque tails after the app disconnects. This does not authorise writing those tails. A real accepted upload and its acknowledgement are needed to define a writer.
4. **Ordinary DIY.** A named saved DIY outside the music menu is needed. Compare the mode before and after selection, then after a second, distinct selection. Keep raw observations private. App Custom in the music menu already produced 0x82. Do not substitute it for DIY.

## Decisions and boundaries

- Do not label an untested feature unsupported. DIY upload, music palette upload and cold persistent recovery are currently unknown or unqualified.
- Preserve the shared profile, compiler, transport, Studio permission and recovery boundaries. Add a narrow H16B0 declaration only when evidence identifies a different contract.
- Existing hardware notes include legacy proposals and results from reverted candidates. Use the current branch and latest validated release for operations. Historical notes are evidence, not current implementation authority.
- No unknown BLE write is included in this roadmap. A new upload or palette command requires a separate protocol record and explicit operator approval.
