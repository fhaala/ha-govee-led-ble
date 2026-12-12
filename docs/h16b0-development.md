# H16B0 — fork-local experimental development

This is a test-only device registration in fhaala/ha-govee-led-ble, branch feature/h16b0-support. No upstream issue or PR is associated with it. Record observations here; do not send feedback to the upstream project for this test.

## Owner-observed hardware

- Model H16B0 Floor Lamp 3, firmware 1.00.23, reported hardware 3.08.01 / 1.07.00 / 1.01.14.
- Advertisement Govee_H16B0, manufacturer 0x8843, broadcast version 3, Pact 1/3; encrypted session V2 (AES-GCM).
- Successful direct Mac BLE tests: power, 25/50/100% brightness, RGB full-device, independent position 17 (part of base), 2700 and 6500 K across all 17 positions. All restored by independent readback.
- AA01/AA04/AA05/AAA5; five four-record pages, 17 logical positions. Extended mask 0x1FFFF, bit 16 selects position 17. Distinction between 24- and 32-bit mask width remains unresolved; the tested masks generate identical bytes with zero suffix.
- No scene catalogue, effects, segment brightness or segment Kelvin writing enabled. Physical position mapping and other revisions remain unqualified. The full vendor Kelvin range is not claimed.
- Only Pact 1/3 qualifies control operations. Unknown or conflicting identity must not grant writes. No change to encryption implementation.

## Validation remaining

Build generated protocol and frontend assets; run regression and integration tests. Then install only a fork-built copy in Home Assistant and test via ESPHome proxy. The Mac BLE results do not prove Home Assistant or proxy compatibility. The initial candidate uses the existing 24-bit extended static writer restricted to 17 positions. Full application validation is pending.

No private addresses, serial numbers, or keys are recorded.

## Follow-up: independent sources and native scenes

Owner confirmed installation in Home Assistant and RGB, white temperature and brightness control. Keep the existing release as a fallback. The follow-up must qualify pole/base segment mapping, native source enable flags and independent brightness/Kelvin before registering child entities. A read-only diagnostic flag `--inspect-sources` compares AA01, AA04, AA05, candidate AA42 and A5 pages for app-selected states. AA42 is a hypothesis from H60B0, not established on H16B0. Do not equate RGB black with a true off state.

Refresh the exact-SKU catalogue using `uv run --no-sync python tools/ble/refresh_scene_catalogues.py H16B0` and inspect scene type, command version, selector, parameter format and observed AA05 replies before enabling any scene/effect workflow. No inferred H607C effect codec or scene code. No upstream writes or feedback.

Source inspection follow-up: owner reports independent on/off controls in Govee Home, but not independent colour controls. Uploaded diagnostics show AA42 timeout in four visible runs; AA05 and all A5 pages unchanged, including master off. The first run is truncated and the remaining runs are unlabelled. Extend read-only inspection to AA07/08 (H607C device-info hypothesis); no zone control writes are authorized by this evidence. Compare the candidate prefix across separately labelled app states. The scene snapshot has not yet been supplied.

AA07/08 follow-up: three owner readings return validated prefixes aa07086407, aa07086405, aa07086403, consistent with master/pole/base flags 1/2/4 assuming the requested ordering. The new opt-in --test-sources probes only H607C candidate zone selectors 0 and 1, never both off, requires both enabled and static RGB at 100%, checks independent AA07/08 readback, records EE30 and ACK prefixes and restores attempted sources on. Hardware write verification is still pending. The exact-SKU catalogue supplied by owner has 116 entries (15 type 0, 101 type 6 cmdVersion 6); do not activate unverified scene routes. Compare app-selected Rainbow and Sunset Glow or another uniquely named layered scene using AA05 before scene writes.

Owner test follow-up: all four native source writes 33300000/01 and 33300100/01 acknowledged (333000), EE30 notifications 0105/0107/0103/0107, and independent AA07/08 readback agreed, restoration 07. Enable on/off-only pole and base children using shared H607C setting grammar and H16B0 exact status root. No guessed segment partition or per-zone brightness/Kelvin. Restrict final-source-off until separately verified. Owner app scene readbacks AA05041600 (Rainbow), AA05040a00 (Reading), AA05047c3e (Ocean) establish the common LE selector; parse only until activation qualified. Synthetic padded reply fixtures, not full captures. Regression and HA deployment pending.

Next opt-in --test-scenes starts only with both native sources enabled and all 17 RGB slots blue at 100%. Test stock codes 22 and 10 using candidate common 330504 selector, then Ocean exact catalogue marker 0a with shared A3 fragmentation and require checksum-valid A30a00 upload acknowledgement before activation. Stop on mismatch; restore blue and verify power/brightness/Kelvin/segments. Physical rendering remains owner-observed; selector readback does not establish payload rendering. No production scene enablement yet.

Owner test result at d75e9a9: Rainbow and Reading selector writes independently read back codes 22 and 10; exact Ocean catalogue body (300 bytes, marker 0a, seven records) sent as 18 A3 frames, acknowledged A30a00, activated code 15996. All three AA05 readbacks valid; four 330500 ACKs including RGB restoration. All 17 blue slots, RGB mode, master power and brightness restored. Zero rejected encrypted frames. Regression run: 2017 passed, eight dependency warnings. The entire snapshot was checked for 116 unique selectors and 101 marker-0a length-delimited bodies; enable stock and layered catalogue application via shared H607C codec with native_scenes only, explicit selector allowlist and mandatory upload ACK. No custom DIY, music or DreamView capability. The three scene IDs and upload are directly evidenced; visual comparison and individual rendering of the other 113 scenes are still unconfirmed. New catalogue-wide generated-packet tests and server installation pending.

Home Assistant experimental .2 acceptance: main light and both independent zone switches work. Native scene selection failed with "H16B0 native_scenes application is not supported" because the exact-SKU release capability declaration was absent, independently of profile and packet admission. Register only NATIVE_SCENES as selection-only, retain pact restriction and exclude all other workflows. Add application-route and coordinator dispatch regression tests; server retest pending.

Owner accepted .3 in HA: global RGB, CCT, brightness and power, independent source switching, Rainbow/Reading/Ocean and three additional scenes, and return to static colour. Last enabled source is blocked by minimum_enabled_sources=1; this is intentional until both-off transition is characterized. Next diagnostics: --map-sources uses verified masked RGB with interactive owner classification, tries 12/5 split only as a hypothesis and divides mixed groups, restores blue; --test-last-source explicitly tests pole off then base off, reads master and flags and restores master and both sources. Expand existing HA segment action selectors to 32 to match existing validated service input range; individual model geometry still governs writes. No source geometry, new power policy or DIY/music capabilities registered yet.
