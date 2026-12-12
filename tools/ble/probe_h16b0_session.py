"""Fork-only H16B0 encrypted handshake and read-only status investigation.

Requires Python 3.11+, bleak, cryptography, kaitaistruct 0.11, and the
repository's generated govee_encryption module. See the accompanying chat
instructions for single-schema generation on macOS. No lighting mutations,
raw device identities, session keys or opaque response tails are printed.
"""

from __future__ import annotations

import asyncio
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


async def investigate(report: dict[str, Any]) -> None:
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
    headers = [
        advertisement_header(company, bytes(data))
        for company, data in advertisement.manufacturer_data.items()
    ]
    pacts = {
        (header["pact_type"], header["pact_code"])
        for header in headers
        if header.get("recognized_shared_header") and header.get("broadcast_version")
    }
    encrypted = any(
        header.get("recognized_shared_header") and header.get("encryption_flag")
        for header in headers
    )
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
            # Diagnostic hypotheses from status_query.ksy (AA01 and AA04).
            # Only these two read-only requests are allowed; never a 0x33 write.
            for domain, name in ((0x01, "power"), (0x04, "brightness")):
                while not received.empty():
                    received.get_nowait()
                body = bytes((0xAA, domain)) + bytes(17)
                packet = body + bytes((transport.xor_checksum(body),))
                result: dict[str, Any] = {"query": name, "request": packet.hex()}
                report["queries"].append(result)
                await client.write_gatt_char(write_char, session.encode(packet), response=False)
                try:
                    async with asyncio.timeout(5):
                        while True:
                            reply = await received.get()
                            if reply[:2] != bytes((0xAA, domain)):
                                continue
                            result["reply_length"] = len(reply)
                            result["checksum_valid"] = len(reply) == 20 and transport.xor_checksum(reply) == 0
                            if result["checksum_valid"]:
                                result["reply_prefix"] = reply[:3].hex()
                            break
                except TimeoutError:
                    result["result"] = "no_matching_reply"
            report["result"] = "completed"
            report["rejected_frames"] = session.rejected_frames
        finally:
            await client.stop_notify(read_char)
            session.reset()


def main() -> None:
    report: dict[str, Any] = {"sku": "H16B0"}
    try:
        asyncio.run(investigate(report))
    except Exception as exc:
        # Never print backend exception text, which may contain unique identifiers.
        report["error"] = type(exc).__name__
        if isinstance(exc, ModuleNotFoundError):
            report["hint"] = "Check Python dependencies and generated Kaitai module."
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
