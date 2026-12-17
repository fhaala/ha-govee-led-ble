"""Fork-only H16B0 encrypted handshake, status investigation, and opt-in scalar control test.

Requires Python 3.11+, bleak, cryptography, kaitaistruct 0.11, and the
repository's generated govee_encryption module. See the accompanying chat
instructions for single-schema generation on macOS. Default mode is read-only.
--controls explicitly enables a temporary power
and brightness test with best-effort restoration. No raw device identities,
session keys or opaque response tails are printed.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import importlib
import json
import sys
import types
from pathlib import Path
from typing import Any

from bleak import BleakClient, BleakScanner
from probe_h16b0 import advertisement_header, name_prefix

_RUNTIME = Path(__file__).resolve().parents[2] / "custom_components" / "ha_govee_led_ble"


def load_runtime() -> tuple[Any, Any]:
    """Reuse the actual transport and crypto without importing Home Assistant."""
    package = "_h16b0_probe_runtime"
    module = types.ModuleType(package)
    module.__path__ = [str(_RUNTIME)]
    sys.modules[package] = module
    return (
        importlib.import_module(f"{package}.govee_encryption.session"),
        importlib.import_module(f"{package}.transport"),
    )


async def investigate(
    report: dict[str, Any],
    controls: bool = False,
    inspect_mode: bool = False,
    inspect_segments: bool = False,
    inspect_sources: bool = False,
    test_sources: bool = False,
    test_rgb: bool = False,
    test_kelvin: bool = False,
    test_scenes: bool = False,
    map_sources: bool = False,
    test_zone_values: bool = False,
    test_last_source: bool = False,
    test_music_selector: bool = False,
    test_music_modes: bool = False,
    test_music_activation: bool = False,
    test_more_music_modes: bool = False,
    test_master_brightness: bool = False,
    test_retained_music_switch: bool = False,
) -> None:
    report["stage"] = "load_runtime"
    crypto, transport = load_runtime()
    report["stage"] = "scan"
    discovered = await BleakScanner.discover(timeout=20, return_adv=True)
    matches = [
        (device, advertisement)
        for device, advertisement in discovered.values()
        if name_prefix(advertisement.local_name or device.name) is not None
    ]
    report["matching_devices"] = len(matches)
    if len(matches) != 1:
        report["result"] = "requires_exactly_one_H16B0"
        return
    device, advertisement = matches[0]
    headers = [advertisement_header(company, bytes(data)) for company, data in advertisement.manufacturer_data.items()]
    pacts = {
        (header["pact_type"], header["pact_code"])
        for header in headers
        if header.get("recognized_shared_header") and header.get("broadcast_version")
    }
    encrypted = any(header.get("recognized_shared_header") and header.get("encryption_flag") for header in headers)
    if pacts != {(1, 3)} or not encrypted:
        report["result"] = "unexpected_advertisement_no_writes"
        return

    report["stage"] = "connect"
    async with BleakClient(device, timeout=20) as client:
        session = crypto.GoveeEncryptionSession()
        report["stage"] = "select_encryption"
        await session.async_select(client, advertised=True)
        report["selected_version"] = session.version
        report["mtu"] = client.mtu_size
        if session.version != 2 or session.marker_pact not in (None, (1, 3)):
            report["result"] = "unexpected_marker_no_writes"
            return
        chars = {
            char.uuid: char
            for service in client.services
            if service.uuid == transport.LIGHT_SERVICE_UUID
            for char in service.characteristics
        }
        read_char = chars[transport.READ_UUID]
        write_char = chars[transport.WRITE_UUID]
        report["max_write_without_response"] = write_char.max_write_without_response_size
        received: asyncio.Queue[bytes] = asyncio.Queue()

        def notification(_sender: Any, data: bytearray) -> None:
            plain = session.decode(bytes(data))
            if plain is not None:
                received.put_nowait(plain)

        report["stage"] = "subscribe"
        await client.start_notify(read_char, notification)
        try:
            report["stage"] = "handshake"
            try:
                await session.async_negotiate(client)
            finally:
                report["handshake"] = {
                    "active": session.active,
                    "result": session.last_result,
                    "rejected_frames": session.rejected_frames,
                }
            if not session.active or session.version != 2:
                report["result"] = "encrypted_session_not_ready"
                return
            report["stage"] = "status_queries"
            report["queries"] = []
            report["acknowledgements"] = []

            async def send(header: int, domain: int, value: int = 0) -> str:
                body = bytes((header, domain, value)) + bytes(16)
                packet = body + bytes((transport.xor_checksum(body),))
                await client.write_gatt_char(write_char, session.encode(packet), response=False)
                return packet.hex()

            async def read(domain: int, label: str) -> int | None:
                while not received.empty():
                    received.get_nowait()
                result: dict[str, Any] = {"query": label}
                report["queries"].append(result)
                result["request"] = await send(0xAA, domain)
                try:
                    async with asyncio.timeout(5):
                        while True:
                            reply = await received.get()
                            if reply[:2] != bytes((0xAA, domain)):
                                if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                                    report["acknowledgements"].append(reply[:3].hex())
                                continue
                            result["reply_length"] = len(reply)
                            result["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                            if not result["checksum_valid"]:
                                return None
                            result["reply_prefix"] = reply[:3].hex()
                            result["tail_is_zero"] = not any(reply[3:19])
                            value = reply[2]
                            if value > (1 if domain == 1 else 100):
                                result["result"] = "out_of_range"
                                return None
                            return value
                except TimeoutError:
                    result["result"] = "no_matching_reply"
                    return None

            initial_power = await read(1, "initial_power")
            initial_brightness = await read(4, "initial_brightness")
            if any(
                (
                    inspect_mode,
                    inspect_segments,
                    inspect_sources,
                    test_sources,
                    test_rgb,
                    test_kelvin,
                    test_scenes,
                    map_sources,
                    test_last_source,
                    test_zone_values,
                    test_music_selector,
                    test_music_modes,
                    test_music_activation,
                    test_more_music_modes,
                    test_master_brightness,
                    test_retained_music_switch,
                )
            ):
                report["stage"] = "mode_inspection"
                report["mode_queries"] = []
                # Candidate status selectors from status_query.ksy. This is
                # intentionally not a colour write or a declared capability.
                for selector in (0, 1):
                    while not received.empty():
                        received.get_nowait()
                    entry: dict[str, Any] = {"selector": selector}
                    report["mode_queries"].append(entry)
                    entry["request"] = await send(0xAA, 0x05, selector)
                    try:
                        async with asyncio.timeout(5):
                            while True:
                                reply = await received.get()
                                if reply[:2] != b"\xaa\x05":
                                    continue
                                entry["reply_length"] = len(reply)
                                entry["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                                if entry["checksum_valid"]:
                                    # Only a light-mode prefix, never identity or crypto replies.
                                    entry["mode_reply_prefix"] = reply[:12].hex()
                                    entry["tail_is_zero"] = not any(reply[12:19])
                                break
                    except TimeoutError:
                        entry["result"] = "no_matching_reply"
            if test_music_selector or test_music_modes or test_music_activation or test_more_music_modes:
                report["stage"] = "music_selector_test"
                initial = report["mode_queries"]
                prefixes = [item.get("mode_reply_prefix", "") for item in initial]
                if (
                    initial_power != 1
                    or initial_brightness is None
                    or len(prefixes) != 2
                    or prefixes[0] != prefixes[1]
                    or not all(item.get("checksum_valid") and item.get("tail_is_zero") for item in initial)
                    or not prefixes[0].startswith("aa051351")
                    or prefixes[0][10:] not in {"07000000ff0000", "08015dff110000"}
                ):
                    report["result"] = "requires_luminous_observed_palette_no_writes"
                    return
                baseline = bytes.fromhex(prefixes[0])
                sensitivity = baseline[4]
                if not 0 <= sensitivity <= 99:
                    report["result"] = "unexpected_sensitivity_no_writes"
                    return
                report["music_selector_tests"] = []

                async def music_readback() -> bytes | None:
                    while not received.empty():
                        received.get_nowait()
                    await send(0xAA, 0x05)
                    try:
                        async with asyncio.timeout(5):
                            while True:
                                reply = await received.get()
                                if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[:2] == b"\xaa\x05":
                                    return reply[:19]
                    except TimeoutError:
                        return None

                async def set_music(value: int, code: int = 0x51, *, exact: bool = True) -> bool:
                    # Candidate H607C selector-only envelope; no A3 upload.
                    body = bytes((0x33, 0x05, 0x13, code, value)) + bytes(14)
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry: dict[str, Any] = {"mode_code": code, "sensitivity": value, "request": packet.hex()}
                    report["music_selector_tests"].append(entry)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(6 if test_more_music_modes and code != 0x51 else 3)
                    reply = await music_readback()
                    expected = baseline[:4] + bytes((value,)) + baseline[5:] + bytes(7)
                    entry["readback"] = None if reply is None else reply.hex()
                    entry["power"] = await read(1, "music_power")
                    entry["brightness"] = await read(4, "music_brightness")
                    entry["verified"] = (
                        (
                            reply == expected
                            if exact
                            else reply is not None and reply[:5] == bytes((0xAA, 0x05, 0x13, code, value))
                        )
                        and entry["power"] == initial_power
                        and entry["brightness"] == initial_brightness
                    )
                    return bool(entry["verified"])

                async def set_static_blue() -> bool:
                    body = bytes.fromhex("330515010000ff0000000000ffff0100000000")
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry: dict[str, Any] = {"operation": "static_blue", "request": packet.hex()}
                    report["music_selector_tests"].append(entry)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(3)
                    reply = await music_readback()
                    entry["readback"] = None if reply is None else reply.hex()
                    entry["power"] = await read(1, "static_power")
                    entry["brightness"] = await read(4, "static_brightness")
                    entry["verified"] = (
                        reply is not None
                        and reply[:6] == bytes.fromhex("aa0515000000")
                        and entry["power"] == initial_power
                        and entry["brightness"] == initial_brightness
                    )
                    return bool(entry["verified"])

                try:
                    if test_more_music_modes:
                        report["stage"] = "extended_music_activation_test"
                        # IDs independently read from the H16B0 after owner app selection.
                        # Neither the paired/custom mode nor any companion upload is attempted.
                        for name, code in (
                            ("Rhythmus", 0x72),
                            ("Mischen", 0x4F),
                            ("Fantasie", 0x74),
                            ("Tupfen", 0x83),
                            ("Spritzen", 0x84),
                            ("Federn", 0x85),
                            ("Bouncen", 0x86),
                            ("spruehen", 0x87),
                            ("Fackel", 0x50),
                            ("Trennung", 0x89),
                        ):
                            print(f"Statisches Blau vor Musikmodus {name}", file=sys.stderr, flush=True)
                            if not await set_static_blue():
                                report["result"] = "static_mode_readback_mismatch"
                                break
                            print(
                                f"Musikmodus {name} testen, optische Reaktion beobachten.", file=sys.stderr, flush=True
                            )
                            if not await set_music(sensitivity, code, exact=False):
                                report["result"] = "extended_music_activation_readback_mismatch"
                                break
                            if not await set_music(sensitivity):
                                report["result"] = "music_mode_return_readback_mismatch"
                                break
                        else:
                            report["result"] = "extended_music_activation_verified"
                    elif test_music_activation:
                        report["stage"] = "music_activation_test"
                        for name, code in (("Luminous", 0x51), ("Touching", 0x73), ("Hopping", 0x33)):
                            print("Statisches Blau testen; danach Musikmodus " + name, file=sys.stderr, flush=True)
                            if not await set_static_blue():
                                report["result"] = "static_mode_readback_mismatch"
                                break
                            print("Musikmodus " + name + " aktivieren.", file=sys.stderr, flush=True)
                            if not await set_music(sensitivity, code, exact=code == 0x51):
                                report["result"] = "music_activation_readback_mismatch"
                                break
                            if not await set_music(sensitivity):
                                report["result"] = "music_mode_return_readback_mismatch"
                                break
                        else:
                            report["result"] = "music_activation_from_static_verified"
                    elif test_music_modes:
                        report["stage"] = "music_mode_switch_test"
                        for name, code in (("Touching", 0x73), ("Hopping", 0x33)):
                            print(
                                f"Musikmodus {name} testen, optische Reaktion beobachten.", file=sys.stderr, flush=True
                            )
                            if not await set_music(sensitivity, code, exact=False):
                                report["result"] = "music_mode_switch_readback_mismatch"
                                break
                            if not await set_music(sensitivity):
                                report["result"] = "music_mode_return_readback_mismatch"
                                break
                        else:
                            report["result"] = "music_mode_switch_selectors_verified"
                    else:
                        target = 60 if sensitivity != 60 else 28
                        report["result"] = (
                            "music_sensitivity_selector_verified"
                            if await set_music(target)
                            else "music_selector_readback_mismatch"
                        )
                finally:
                    report["restored"] = False
                    try:
                        if client.is_connected and session.active:
                            report["restored"] = await set_music(sensitivity)
                    except Exception as exc:
                        report["restoration_error"] = type(exc).__name__
                    report["rejected_frames"] = session.rejected_frames
                return

            async def read_segments() -> list[dict[str, Any]]:
                pages: list[dict[str, Any]] = []
                # Candidate read-only page requests from shared status_query.ksy.
                # A nonempty reply is not proof of actual geometry: unused slots
                # and out-of-range responses can be zero or repeat earlier data.
                for group in range(1, 6):
                    while not received.empty():
                        received.get_nowait()
                    entry: dict[str, Any] = {"group": group}
                    pages.append(entry)
                    entry["request"] = await send(0xAA, 0xA5, group)
                    try:
                        async with asyncio.timeout(3):
                            while True:
                                reply = await received.get()
                                if reply[:2] != b"\xaa\xa5":
                                    continue
                                entry["reply_length"] = len(reply)
                                entry["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                                if not entry["checksum_valid"]:
                                    continue
                                if reply[2] != group:
                                    entry.setdefault("other_reply_groups", []).append(reply[2])
                                    continue
                                entry["reply"] = reply.hex()
                                entry["candidate_slots"] = [
                                    {"brightness": reply[i], "rgb": list(reply[i + 1 : i + 4])} for i in range(3, 19, 4)
                                ]
                                break
                    except TimeoutError:
                        entry["result"] = "no_matching_reply"
                return pages

            if inspect_sources:
                report["stage"] = "source_inspection"
                # AA42 is a source-state query on H60B0. H16B0 support is
                # unknown; never infer flags or issue source-control writes.
                while not received.empty():
                    received.get_nowait()
                source_info: dict[str, Any] = {"request": await send(0xAA, 0x42)}
                report["source_query"] = source_info
                try:
                    async with asyncio.timeout(5):
                        while True:
                            reply = await received.get()
                            if reply[:2] != b"\xaa\x42":
                                continue
                            source_info["reply_length"] = len(reply)
                            source_info["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                            if source_info["checksum_valid"]:
                                source_info["reply_prefix"] = reply[:10].hex()
                                source_info["remaining_tail_is_zero"] = not any(reply[10:19])
                            break
                except TimeoutError:
                    source_info["result"] = "no_matching_reply"

            async def read_device_info() -> dict[str, Any]:
                while not received.empty():
                    received.get_nowait()
                info: dict[str, Any] = {"request": await send(0xAA, 0x07, 0x08)}
                try:
                    async with asyncio.timeout(5):
                        while True:
                            reply = await received.get()
                            if reply[:3] != b"\xaa\x07\x08":
                                continue
                            info["reply_length"] = len(reply)
                            info["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                            if info["checksum_valid"]:
                                info["reply_prefix"] = reply[:5].hex()
                            break
                except TimeoutError:
                    info["result"] = "no_matching_reply"
                return info

            if (
                inspect_sources
                or test_sources
                or test_scenes
                or map_sources
                or test_last_source
                or test_zone_values
                or test_master_brightness
            ):
                report["candidate_device_info"] = await read_device_info()

            if test_retained_music_switch:
                report["stage"] = "retained_music_switch"
                initial = report["mode_queries"]
                baseline = await read_segments()
                report["baseline_segments"] = baseline
                info = await read_device_info()
                report["baseline_device_info"] = info

                def signature(pages: list[dict[str, Any]]) -> list[str] | None:
                    if len(pages) != 5 or any(
                        p.get("group") != i or not p.get("checksum_valid") or not p.get("reply")
                        for i, p in enumerate(pages, 1)
                    ):
                        return None
                    return [p["reply"] for p in pages]

                original = signature(baseline)
                expected = [
                    "aaa50128ffae5428ffae5428ffae5428ffae540e",
                    "aaa50228ffae5428ffae5428ffae5428ffae540d",
                    "aaa5033cfff9fb3cfff9fb3cfff9fb3cfff9fb0c",
                    "aaa5043cfff9fb3cfff9fb3cfff9fb3cfff9fb0b",
                    "aaa5053cfff9fb000000000000000000000000cb",
                ]
                if (
                    initial_power != 1
                    or initial_brightness != 80
                    or len(initial) != 2
                    or not all(
                        m.get("checksum_valid")
                        and m.get("tail_is_zero")
                        and m.get("mode_reply_prefix") == "aa0513511508015dff110000"
                        for m in initial
                    )
                    or not info.get("checksum_valid")
                    or info.get("reply_prefix") != "aa07085007"
                    or original != expected
                    or session.rejected_frames
                ):
                    report["result"] = "unexpected_retained_baseline_no_writes"
                    report["rejected_frames"] = session.rejected_frames
                    return

                report["music_operations"] = []

                async def read_music_mode(selector: int) -> str | None:
                    while not received.empty():
                        received.get_nowait()
                    await send(0xAA, 0x05, selector)
                    try:
                        async with asyncio.timeout(5):
                            while True:
                                reply = await received.get()
                                if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[:2] == b"\xaa\x05":
                                    return reply[:19].hex()
                    except TimeoutError:
                        return None

                async def select_music(code: int) -> bool:
                    body = bytes((0x33, 0x05, 0x13, code, 21)) + bytes(14)
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry: dict[str, Any] = {"mode_code": code, "request": packet.hex()}
                    report["music_operations"].append(entry)
                    print(
                        "Fackel" if code == 0x50 else "Leuchtend",
                        "– sichtbare Reaktion beobachten.",
                        file=sys.stderr,
                        flush=True,
                    )
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(6)
                    replies = [await read_music_mode(selector) for selector in (0, 1)]
                    entry["mode_readbacks"] = replies
                    entry["power"] = await read(1, "music_power")
                    entry["brightness"] = await read(4, "music_brightness")
                    entry["device_info"] = await read_device_info()
                    entry["segments"] = await read_segments()
                    entry["segments_unchanged"] = signature(entry["segments"]) == original
                    entry["verified"] = (
                        replies[0] is not None
                        and replies[0] == replies[1]
                        and replies[0].startswith(f"aa0513{code:02x}15")
                        and (code != 0x51 or replies[0] == initial[0]["mode_reply_prefix"] + "00" * 7)
                        and entry["power"] == 1
                        and entry["brightness"] == 80
                        and entry["device_info"].get("checksum_valid")
                        and entry["device_info"].get("reply_prefix") == "aa07085007"
                        and entry["segments_unchanged"]
                        and not session.rejected_frames
                    )
                    return bool(entry["verified"])

                try:
                    report["result"] = (
                        "retained_music_switch_verified"
                        if await select_music(0x50)
                        else "retained_music_switch_mismatch"
                    )
                finally:
                    report["restored"] = False
                    try:
                        if client.is_connected and session.active:
                            report["restored"] = await select_music(0x51)
                    except Exception as exc:
                        report["restoration_error"] = type(exc).__name__
                    report["rejected_frames"] = session.rejected_frames
                return

            if test_master_brightness:
                # Compare the same ordinary master packet used by HA with the
                # app-established mixed static baseline. No masked writes or power cycles.
                report["stage"] = "master_brightness_test"
                baseline = await read_segments()
                report["baseline_segments"] = baseline

                def segment_signature(pages: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
                    if len(pages) != 5 or any(
                        p.get("group") != i or not p.get("checksum_valid") or len(p.get("candidate_slots", [])) != 4
                        for i, p in enumerate(pages, 1)
                    ):
                        return None
                    return [slot for p in pages for slot in p["candidate_slots"]][:17]

                signature = segment_signature(baseline)
                expected_levels = [40] * 8 + [60] * 9
                # Previously qualified source flags: 07 both, 05 base only, 03 pole only.
                info = report["candidate_device_info"]
                flags = info.get("reply_prefix", "")[-2:]
                report["source_flags"] = flags
                modes = report["mode_queries"]
                if (
                    initial_power != 1
                    or initial_brightness not in (20, 80)
                    or len(modes) != 2
                    or not all(
                        m.get("checksum_valid")
                        and m.get("mode_reply_prefix") == "aa0515000000000000000000"
                        and m.get("tail_is_zero")
                        for m in modes
                    )
                    or not info.get("checksum_valid")
                    or flags not in {"03", "05", "07"}
                    or info.get("reply_prefix") != f"aa0708{initial_brightness:02x}{flags}"
                    or signature is None
                    or [slot["brightness"] for slot in signature] != expected_levels
                    or any(slot["rgb"] != [0, 21, 255] for slot in signature)
                    or session.rejected_frames
                ):
                    report["result"] = "unexpected_mixed_static_baseline_no_writes"
                    report["rejected_frames"] = session.rejected_frames
                    return
                report["master_operations"] = []

                async def set_master(value: int) -> bool:
                    entry: dict[str, Any] = {"target": value}
                    report["master_operations"].append(entry)
                    print(f"Gesamthelligkeit {value}%: sichtbare Reaktion beobachten.", file=sys.stderr, flush=True)
                    entry["request"] = await send(0x33, 4, value)
                    await asyncio.sleep(6)
                    entry["brightness"] = await read(4, "master_readback")
                    entry["power"] = await read(1, "power_readback")
                    entry["device_info"] = await read_device_info()
                    entry["segments"] = await read_segments()
                    entry["segments_unchanged"] = segment_signature(entry["segments"]) == signature
                    entry["verified"] = (
                        entry["brightness"] == value
                        and entry["power"] == 1
                        and entry["device_info"].get("reply_prefix") == f"aa0708{value:02x}{flags}"
                        and entry["segments_unchanged"]
                        and not session.rejected_frames
                    )
                    return entry["verified"]

                try:
                    other = 80 if initial_brightness == 20 else 20
                    report["result"] = (
                        "master_readback_verified" if await set_master(other) else "master_readback_mismatch"
                    )
                finally:
                    report["restored"] = False
                    try:
                        if client.is_connected and session.active:
                            report["restored"] = await set_master(initial_brightness)
                    except Exception as exc:
                        report["restoration_error"] = type(exc).__name__
                    report["rejected_frames"] = session.rejected_frames
                return

            if test_sources or test_last_source:
                report["stage"] = "source_toggle_test"
                if (
                    initial_power != 1
                    or initial_brightness != 100
                    or report["candidate_device_info"].get("reply_prefix") != "aa07086407"
                    or not all(
                        item.get("mode_reply_prefix", "").startswith("aa0515000000") for item in report["mode_queries"]
                    )
                ):
                    report["result"] = "requires_both_sources_on_rgb_at_100_percent_no_writes"
                    return
                report["source_tests"] = []

                async def toggle(zone: int, enabled: int, expected: int | None) -> bool:
                    body = bytes((0x33, 0x30, zone, enabled)) + bytes(15)
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry: dict[str, Any] = {
                        "zone_selector": zone,
                        "enabled": enabled,
                        "expected_flags": expected,
                        "request": packet.hex(),
                        "notifications": [],
                    }
                    report["source_tests"].append(entry)
                    if test_last_source:
                        print(
                            f"{'Saeule' if zone == 0 else 'Sockel'} {'AN' if enabled else 'AUS'}:"
                            " Saeule, oberen und unteren Ring beobachten.",
                            file=sys.stderr,
                            flush=True,
                        )
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(5 if test_last_source else 3)
                    while not received.empty():
                        reply = received.get_nowait()
                        if len(reply) == 20 and transport.xor_checksum(reply) == 0:
                            if reply[:2] == b"\xee\x30":
                                entry["notifications"].append(reply[:4].hex())
                            elif reply[:2] == b"\x33\x30":
                                report["acknowledgements"].append(reply[:3].hex())
                    info = await read_device_info()
                    entry["readback"] = info
                    entry["verified"] = (
                        info.get("checksum_valid") is True and "reply_prefix" in info
                        if expected is None
                        else info.get("reply_prefix") == f"aa070864{expected:02x}"
                    )
                    return bool(entry["verified"])

                attempted: set[int] = set()
                try:
                    sequence = (
                        ((0, 0, 5), (1, 0, None)) if test_last_source else ((0, 0, 5), (0, 1, 7), (1, 0, 3), (1, 1, 7))
                    )
                    for zone, enabled, expected in sequence:
                        attempted.add(zone)
                        if not await toggle(zone, enabled, expected):
                            report["result"] = "source_readback_mismatch"
                            break
                    else:
                        if test_last_source:
                            report["last_source_power"] = await read(1, "after_last_source_off")
                            report["last_source_flags"] = await read_device_info()
                            report["result"] = "last_source_transition_observed"
                            if (
                                report["last_source_power"] == 0
                                and report["last_source_flags"].get("reply_prefix") == "aa07086400"
                            ):
                                report["direct_wake_tests"] = []
                                for zone, expected in ((0, 3), (1, 5)):
                                    print(
                                        "Direkt aus AUS einschalten, ohne Hauptschalter.", file=sys.stderr, flush=True
                                    )
                                    before = len(report["source_tests"])
                                    await toggle(zone, 1, expected)
                                    observed_power = await read(1, "after_direct_source_on")
                                    observed_flags = await read_device_info()
                                    report["direct_wake_tests"].append(
                                        {
                                            "zone": zone,
                                            "power": observed_power,
                                            "flags": observed_flags,
                                            "only_requested_source": observed_power == 1
                                            and observed_flags.get("reply_prefix") == f"aa070864{expected:02x}",
                                            "toggle": report["source_tests"][before],
                                        }
                                    )
                                    if not report["direct_wake_tests"][-1]["only_requested_source"]:
                                        break
                                    if not await toggle(zone, 0, 0):
                                        break
                                    if await read(1, "after_direct_source_off") != 0:
                                        break
                        else:
                            report["result"] = "source_switching_verified_by_readback"
                finally:
                    report["stage"] = "source_restore"
                    try:
                        if client.is_connected and session.active:
                            if test_last_source:
                                await send(0x33, 1, 1)
                                await asyncio.sleep(2)
                            for zone in sorted(attempted):
                                await toggle(zone, 1, 7)
                            if test_last_source:
                                report["restored_master_power"] = await read(1, "restored_master_power")
                            report["source_restoration"] = await read_device_info()
                            report["restored"] = report["source_restoration"].get("reply_prefix") == "aa07086407"
                            if test_last_source:
                                report["restored"] = report["restored"] and report["restored_master_power"] == 1
                        else:
                            report["restored"] = False
                    except Exception as exc:
                        report["restoration_error"] = type(exc).__name__
                    report["rejected_frames"] = session.rejected_frames
                return

            if (
                inspect_segments
                or inspect_sources
                or test_rgb
                or test_kelvin
                or test_scenes
                or map_sources
                or test_zone_values
            ):
                report["stage"] = "segment_inspection"
                report["segment_queries"] = await read_segments()

            if test_rgb or test_kelvin or test_scenes or map_sources or test_zone_values:
                report["stage"] = "rgb_test"
                blue = (100, 0, 0, 255)
                red = (100, 255, 0, 0)
                green = (100, 0, 255, 0)

                def slots(pages: list[dict[str, Any]]) -> list[tuple[int, ...]] | None:
                    if len(pages) != 5:
                        return None
                    records = []
                    for page in pages:
                        if not page.get("checksum_valid") or "candidate_slots" not in page:
                            return None
                        records.extend((slot["brightness"], *slot["rgb"]) for slot in page["candidate_slots"])
                    if len(records) != 20 or records[17:] != [(0, 0, 0, 0)] * 3:
                        return None
                    return records[:17]

                modes = report["mode_queries"]
                if (
                    initial_power != 1
                    or initial_brightness != 100
                    or not all(item.get("mode_reply_prefix", "").startswith("aa0515000000") for item in modes)
                    or slots(report["segment_queries"]) != [blue] * 17
                ):
                    report["result"] = "requires_uniform_blue_rgb_at_100_percent_no_colour_writes"
                    return

                if (test_scenes or map_sources or test_zone_values) and report["candidate_device_info"].get(
                    "reply_prefix"
                ) != "aa07086407":
                    report["result"] = "requires_both_sources_on_no_scene_writes"
                    return

                report["rgb_tests"] = []
                report["kelvin_tests"] = []

                async def paint(
                    mask: int, rgb: tuple[int, int, int], label: str, expected: list[tuple[int, ...]]
                ) -> bool:
                    # Candidate common 33 05 15 01 layout. For bit 16, the
                    # third mask octet is nonzero; three- and four-byte
                    # masks with zero padding are indistinguishable here.
                    payload = bytes((0x33, 0x05, 0x15, 0x01, *rgb)) + bytes(5) + mask.to_bytes(3, "little") + bytes(4)
                    packet = payload + bytes((transport.xor_checksum(payload),))
                    test: dict[str, Any] = {"operation": label, "mask": hex(mask), "request": packet.hex()}
                    report["rgb_tests"].append(test)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(2)
                    while not received.empty():
                        reply = received.get_nowait()
                        if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                            report["acknowledgements"].append(reply[:3].hex())
                    pages = await read_segments()
                    observed = slots(pages)
                    test["pages"] = pages
                    test["verified"] = observed == expected
                    if observed is not None:
                        test["changed_from_blue"] = [i for i, record in enumerate(observed, 1) if record != blue]
                    return bool(test["verified"])

                async def read_kelvin() -> int | None:
                    while not received.empty():
                        received.get_nowait()
                    await send(0xAA, 0x05, 0)
                    try:
                        async with asyncio.timeout(5):
                            while True:
                                reply = await received.get()
                                if (
                                    len(reply) == 20
                                    and transport.xor_checksum(reply) == 0
                                    and reply[:3] == b"\xaa\x05\x15"
                                ):
                                    return int.from_bytes(reply[4:6], "big")
                    except TimeoutError:
                        return None

                async def set_kelvin(kelvin: int, preview: str) -> bool:
                    # Shared table companions for these two candidate temperatures.
                    payload = (
                        bytes.fromhex("33051501ffffff")
                        + kelvin.to_bytes(2, "big")
                        + bytes.fromhex(preview)
                        + bytes.fromhex("ffff01")
                        + bytes(4)
                    )
                    packet = payload + bytes((transport.xor_checksum(payload),))
                    test: dict[str, Any] = {"expected_kelvin": kelvin, "request": packet.hex()}
                    report["kelvin_tests"].append(test)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(3)
                    while not received.empty():
                        reply = received.get_nowait()
                        if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                            report["acknowledgements"].append(reply[:3].hex())
                    observed = await read_kelvin()
                    test["observed_kelvin"] = observed
                    test["pages"] = await read_segments()
                    records = slots(test["pages"])
                    test["all_17_records_available"] = records is not None
                    if records is not None:
                        test["distinct_records"] = sorted(set(records))
                    test["verified"] = observed == kelvin and records is not None
                    return bool(test["verified"])

                async def scene_readback(code: int, entry: dict[str, Any]) -> bool:
                    while not received.empty():
                        reply = received.get_nowait()
                        if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                            report["acknowledgements"].append(reply[:3].hex())
                    await send(0xAA, 0x05, 0)
                    try:
                        async with asyncio.timeout(5):
                            while True:
                                reply = await received.get()
                                if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[:2] == b"\xaa\x05":
                                    entry["reply_prefix"] = reply[:5].hex()
                                    return reply[:5] == b"\xaa\x05\x04" + code.to_bytes(2, "little")
                    except TimeoutError:
                        return False

                async def activate_scene(code: int, name: str) -> bool:
                    # Common H607C selector hypothesis, with the type byte
                    # zero as used by the existing native scene builder.
                    body = b"\x33\x05\x04" + code.to_bytes(2, "little") + bytes(14)
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry = {"name": name, "code": code, "request": packet.hex()}
                    report["scene_tests"].append(entry)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(4)
                    entry["verified"] = await scene_readback(code, entry)
                    return bool(entry["verified"])

                async def upload_ocean() -> bool:
                    # Exact owner-fetched catalogue entry, not arbitrary
                    # user-provided bytes or a borrowed SKU's effect.
                    catalogue = json.loads((_RUNTIME / "scene_catalogues" / "H16B0.json").read_text())
                    if catalogue.get("sku") != "H16B0":
                        raise ValueError("Unexpected catalogue SKU")
                    ocean = next(
                        item for item in catalogue["effects"] if item["code"] == 15996 and item["name"] == "Ocean"
                    )
                    if (ocean["scene_type"], ocean["command_version"]) != (6, 6):
                        raise ValueError("Unexpected Ocean catalogue route")
                    payload = base64.b64decode(ocean["param"], validate=True)
                    if len(payload) < 3 or len(payload) > 1024 or payload[0] != 0x0A:
                        raise ValueError("Unexpected layered scene marker or size")
                    offset = 2
                    for _ in range(payload[1]):
                        if offset >= len(payload) or not payload[offset]:
                            raise ValueError("Invalid layered record")
                        offset += 1 + payload[offset]
                    if offset != len(payload):
                        raise ValueError("Invalid layered record lengths")
                    packets = transport.fragment_a3(0x0A, payload[1:])
                    upload = {"name": "Ocean", "subtype": "0a", "frames": len(packets), "replies": []}
                    report["scene_upload"] = upload
                    while not received.empty():
                        received.get_nowait()
                    for packet in packets:
                        await client.write_gatt_char(write_char, session.encode(packet), response=False)
                        await asyncio.sleep(0.15)
                    try:
                        async with asyncio.timeout(6):
                            while True:
                                reply = await received.get()
                                if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0xA3:
                                    upload["replies"].append(reply[:3].hex())
                                    if reply[1] == 0x0A:
                                        upload["acknowledged"] = reply[2] == 0
                                        return bool(upload["acknowledged"])
                    except TimeoutError:
                        upload["acknowledged"] = False
                        return False

                async def map_group(indices: list[int]) -> bool:
                    mask = sum(1 << (i - 1) for i in indices)
                    label = f"{indices[0]}-{indices[-1]}"
                    print(f"Beobachte jetzt Segmente {label}: Wo erscheint ROT?", file=sys.stderr, flush=True)
                    if not await paint(
                        mask,
                        (255, 0, 0),
                        f"map_{indices[0]}_{indices[-1]}",
                        [red if i in indices else blue for i in range(1, 18)],
                    ):
                        return False
                    await asyncio.sleep(3)
                    # Restore before waiting for human input. A disconnect
                    # during the prompt should not leave a mixed palette.
                    if not await paint(mask, (0, 0, 255), f"restore_{indices[0]}_{indices[-1]}", [blue] * 17):
                        return False
                    print(
                        f"Segmente {label}, vorher ROT: [s] nur Saeule, [o] nur oberer Ring,"
                        " [u] nur unterer Ring, [m] mehrere Bereiche, [a] Abbruch/unklar",
                        file=sys.stderr,
                        flush=True,
                    )
                    while True:
                        pending = asyncio.create_task(asyncio.to_thread(input))
                        while not pending.done():
                            done, _ = await asyncio.wait({pending}, timeout=2)
                            if done:
                                break
                            # The peripheral may drop an idle connection.
                            # Only issue a known read while waiting; no
                            # writes or automatic reconnect during input.
                            if client.is_connected and session.active:
                                try:
                                    await read(1, "mapping_keepalive")
                                except Exception as exc:
                                    report["mapping_keepalive_error"] = type(exc).__name__
                        answer = pending.result().strip().lower()
                        if answer in {"s", "o", "u", "m", "a"}:
                            break
                        print("Bitte s, o, u, m oder a eingeben.", file=sys.stderr, flush=True)
                    report["mapping_observations"].append({"segments": indices, "observed": answer})
                    if answer in {"s", "o", "u"}:
                        report["physical_mapping"][
                            {"s": "column", "o": "upper_ring", "u": "lower_ring"}[answer]
                        ].extend(indices)
                        return client.is_connected and session.active
                    if answer == "a" or len(indices) == 1 or not client.is_connected or not session.active:
                        return False
                    middle = len(indices) // 2
                    return await map_group(indices[:middle]) and await map_group(indices[middle:])

                async def zone_values_write(label: str, body: bytes, expected: list[tuple[int, ...]]) -> bool:
                    packet = body + bytes((transport.xor_checksum(body),))
                    entry: dict[str, Any] = {"operation": label, "request": packet.hex()}
                    report["zone_value_tests"].append(entry)
                    await client.write_gatt_char(write_char, session.encode(packet), response=False)
                    await asyncio.sleep(4)
                    while not received.empty():
                        reply = received.get_nowait()
                        if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                            report["acknowledgements"].append(reply[:3].hex())
                    entry["pages"] = await read_segments()
                    entry["master_brightness"] = await read(4, label + "_master_brightness")
                    entry["master_power"] = await read(1, label + "_master_power")
                    entry["device_info"] = await read_device_info()
                    entry["verified"] = (
                        slots(entry["pages"]) == expected
                        and entry["master_brightness"] == 100
                        and entry["master_power"] == 1
                        and entry["device_info"].get("reply_prefix") == "aa07086407"
                    )
                    return bool(entry["verified"])

                async def test_mapped_values() -> None:
                    report["zone_value_tests"] = []
                    report["zone_value_results"] = {}
                    for name, indices in (("pole", range(1, 9)), ("base", range(9, 18))):
                        mask = sum(1 << (i - 1) for i in indices)

                        def level_body(value: int, mask: int = mask) -> bytes:
                            return bytes((0x33, 0x05, 0x15, 0x02, value)) + mask.to_bytes(3, "little") + bytes(11)

                        changed = False
                        restored = False
                        try:
                            print(
                                f"Helligkeit: {name} 40%, anderer Bereich 100%. Beobachten.",
                                file=sys.stderr,
                                flush=True,
                            )
                            changed = await zone_values_write(
                                name + "_brightness_40",
                                level_body(40),
                                [(40, 0, 0, 255) if i in indices else blue for i in range(1, 18)],
                            )
                        finally:
                            if client.is_connected and session.active:
                                restored = await zone_values_write(
                                    name + "_brightness_restore", level_body(100), [blue] * 17
                                )
                        report["zone_value_results"][name + "_brightness"] = {"verified": changed, "restored": restored}
                        if not restored:
                            report["result"] = "zone_values_stopped_brightness_restoration_unconfirmed"
                            return
                        warm = bytes.fromhex("33051501ffffff0a8cffae54") + mask.to_bytes(3, "little") + bytes(4)
                        print(
                            f"Weisslicht: {name} warmweiss, anderer Bereich blau. Beobachten.",
                            file=sys.stderr,
                            flush=True,
                        )
                        changed = False
                        restored = False
                        try:
                            changed = await zone_values_write(
                                name + "_kelvin_2700",
                                warm,
                                [(100, 255, 174, 84) if i in indices else blue for i in range(1, 18)],
                            )
                            report["zone_value_tests"][-1]["reported_kelvin"] = await read_kelvin()
                        finally:
                            if client.is_connected and session.active:
                                restored = await paint(0x1FFFF, (0, 0, 255), name + "_kelvin_restore", [blue] * 17)
                                restored = restored and await read_kelvin() == 0
                        report["zone_value_results"][name + "_kelvin"] = {"verified": changed, "restored": restored}
                        if not restored:
                            report["result"] = "zone_values_stopped_kelvin_restoration_unconfirmed"
                            return
                    report["result"] = "zone_values_probed"

                try:
                    if test_zone_values:
                        await test_mapped_values()
                    elif map_sources:
                        report["stage"] = "source_mapping"
                        report["physical_mapping"] = {"column": [], "upper_ring": [], "lower_ring": []}
                        report["mapping_observations"] = []
                        # These initial groups are only a search strategy.
                        mapped = (
                            await map_group(list(range(1, 9)))
                            and await map_group(list(range(9, 13)))
                            and await map_group(list(range(13, 18)))
                        )
                        mapping = report["physical_mapping"]
                        if (
                            mapped
                            and all(mapping.values())
                            and sorted(mapping["column"] + mapping["upper_ring"] + mapping["lower_ring"])
                            == list(range(1, 18))
                        ):
                            report["result"] = "physical_mapping_observed_by_owner"
                        else:
                            report["result"] = "physical_mapping_incomplete"
                    elif test_scenes:
                        report["stage"] = "scene_test"
                        report["scene_tests"] = []
                        if not await activate_scene(22, "Rainbow") or not await activate_scene(10, "Reading"):
                            report["result"] = "stock_scene_readback_mismatch"
                        elif not await upload_ocean():
                            report["result"] = "stock_scenes_verified_layered_upload_unconfirmed"
                        elif await activate_scene(15996, "Ocean"):
                            report["result"] = "stock_and_layered_scenes_verified_by_readback"
                        else:
                            report["result"] = "layered_scene_readback_mismatch"
                    elif test_kelvin:
                        report["stage"] = "kelvin_test"
                        if await set_kelvin(2700, "ffae54") and await set_kelvin(6500, "fff9fb"):
                            report["result"] = "kelvin_register_verified_by_readback"
                        else:
                            report["result"] = "kelvin_readback_mismatch"
                    elif await paint(0x10000, (255, 0, 0), "segment_17_red", [blue] * 16 + [red]):
                        if await paint(0x1FFFF, (0, 255, 0), "all_17_green", [green] * 17):
                            report["result"] = "rgb_verified_by_readback"
                        else:
                            report["result"] = "whole_rgb_readback_mismatch"
                    else:
                        report["result"] = "segment_17_readback_mismatch"
                finally:
                    report["stage"] = "rgb_restore"
                    report["rgb_restoration"] = {}
                    try:
                        if client.is_connected and session.active:
                            restored = await paint(0x1FFFF, (0, 0, 255), "restore_blue", [blue] * 17)
                            final_kelvin = await read_kelvin()
                            final_power = await read(1, "final_power")
                            final_brightness = await read(4, "final_brightness")
                            report["rgb_restoration"].update(
                                colour_verified=restored,
                                rgb_mode_verified=final_kelvin == 0,
                                power_verified=final_power == 1,
                                brightness_verified=final_brightness == 100,
                            )
                        else:
                            report["rgb_restoration"]["error"] = "connection_lost_restore_manually"
                    except Exception as exc:
                        report["rgb_restoration"]["error"] = type(exc).__name__
                    report["rejected_frames"] = session.rejected_frames
                return

            if not controls:
                report["result"] = "completed"
                report["rejected_frames"] = session.rejected_frames
                return
            # Only mutate a known powered-on baseline with nonzero brightness.
            if initial_power != 1 or initial_brightness is None or initial_brightness == 0:
                report["result"] = "requires_powered_on_baseline_no_control_writes"
                return
            report["stage"] = "control_test"
            report["controls"] = []

            async def change(domain: int, value: int, label: str, *, wait: float = 2) -> bool:
                entry: dict[str, Any] = {"operation": label, "expected": value}
                report["controls"].append(entry)
                entry["request"] = await send(0x33, domain, value)
                await asyncio.sleep(wait)
                # Record possible acknowledgements but require independent AA readback.
                while not received.empty():
                    reply = received.get_nowait()
                    if len(reply) == 20 and transport.xor_checksum(reply) == 0 and reply[0] == 0x33:
                        report["acknowledgements"].append(reply[:3].hex())
                observed = await read(domain, label + "_readback")
                entry["observed"] = observed
                entry["verified"] = observed == value
                return observed == value

            try:
                for domain, value, label in (
                    (4, 25, "brightness_25"),
                    (4, 50, "brightness_50"),
                    (1, 0, "power_off"),
                    (1, 1, "power_on"),
                ):
                    if not await change(domain, value, label):
                        report["result"] = "control_readback_mismatch"
                        break
                else:
                    report["result"] = "controls_verified_by_readback"
            finally:
                report["stage"] = "restore"
                report["restoration"] = {}
                try:
                    if not client.is_connected or not session.active:
                        report["restoration"]["error"] = "connection_lost_restore_manually"
                    else:
                        await change(1, initial_power, "restore_power")
                        await change(4, initial_brightness, "restore_brightness")
                        final_power = await read(1, "final_power")
                        final_brightness = await read(4, "final_brightness")
                        report["restoration"].update(
                            power_verified=final_power == initial_power,
                            brightness_verified=final_brightness == initial_brightness,
                        )
                except Exception as exc:
                    report["restoration"]["error"] = type(exc).__name__
                report["rejected_frames"] = session.rejected_frames
        finally:
            await client.stop_notify(read_char)
            session.reset()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument(
        "--controls", action="store_true", help="Temporarily change power and brightness, then restore"
    )
    options.add_argument("--inspect-mode", action="store_true", help="Read two candidate colour-mode status selectors")
    options.add_argument("--inspect-segments", action="store_true", help="Inspect candidate mode and segment pages")
    options.add_argument(
        "--inspect-sources", action="store_true", help="Read candidate AA42 source state, mode and segment pages"
    )
    options.add_argument(
        "--test-sources", action="store_true", help="Opt-in candidate pole/base toggle test; restore both on"
    )
    options.add_argument(
        "--test-rgb", action="store_true", help="Test candidate segment 17 and whole RGB, restore blue"
    )
    options.add_argument("--test-kelvin", action="store_true", help="Test 2700 and 6500 K, then restore uniform blue")
    options.add_argument(
        "--test-scenes", action="store_true", help="Opt-in Rainbow/Reading and Ocean candidate upload; restore blue"
    )
    options.add_argument(
        "--map-sources", action="store_true", help="Interactive physical segment mapping; restore blue"
    )
    options.add_argument(
        "--test-last-source", action="store_true", help="Opt-in last-source-off transition with master/zone restoration"
    )
    options.add_argument(
        "--test-zone-values", action="store_true", help="Probe mapped pole/base brightness and Kelvin; restore blue"
    )
    options.add_argument(
        "--test-music-selector",
        action="store_true",
        help="Opt-in Luminous sensitivity-only probe, no palette upload; restore sensitivity",
    )
    options.add_argument(
        "--test-music-modes",
        action="store_true",
        help="Opt-in selector-only Touching/Hopping switches from Luminous, restore original selector",
    )
    options.add_argument(
        "--test-music-activation",
        action="store_true",
        help="Opt-in static-blue to observed music selectors, restore Luminous",
    )
    options.add_argument(
        "--test-more-music-modes",
        action="store_true",
        help="Opt-in static-blue activation of ten observed H16B0 music modes; restore Luminous",
    )
    options.add_argument(
        "--test-master-brightness",
        action="store_true",
        help="Opt-in master-only brightness test of confirmed mixed static baseline; restore original master",
    )
    options.add_argument(
        "--test-retained-music-switch",
        action="store_true",
        help="Opt-in Luminous to Torch and back with exact mixed Kelvin-derived baseline; no static writes",
    )
    args = parser.parse_args()
    report: dict[str, Any] = {"sku": "H16B0", "control_test": args.controls}
    try:
        asyncio.run(
            investigate(
                report,
                controls=args.controls,
                inspect_mode=args.inspect_mode,
                inspect_segments=args.inspect_segments,
                inspect_sources=args.inspect_sources,
                test_sources=args.test_sources,
                test_rgb=args.test_rgb,
                test_kelvin=args.test_kelvin,
                test_scenes=args.test_scenes,
                map_sources=args.map_sources,
                test_zone_values=args.test_zone_values,
                test_last_source=args.test_last_source,
                test_music_selector=args.test_music_selector,
                test_music_modes=args.test_music_modes,
                test_music_activation=args.test_music_activation,
                test_more_music_modes=args.test_more_music_modes,
                test_master_brightness=args.test_master_brightness,
                test_retained_music_switch=args.test_retained_music_switch,
            )
        )
    except Exception as exc:
        # Never print backend exception text, which may contain unique identifiers.
        report["error"] = type(exc).__name__
        if isinstance(exc, ModuleNotFoundError):
            report["hint"] = "Check Python dependencies and generated Kaitai module."
    print(json.dumps(report, indent=2))
    if "error" in report:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
