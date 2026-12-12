"""Fork-only H16B0 discovery probe; no application-level GATT writes.

Install bleak in a local virtual environment and run:
    python tools/ble/probe_h16b0.py
    python tools/ble/probe_h16b0.py --gatt

Run on a Bluetooth-capable computer near the lamp, not on a remote server.
Close Govee Home before the optional GATT connection. No addresses, device
name suffixes, raw advertising payloads, or raw characteristic values are printed.
Remove this investigation helper before submitting an upstream change.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from typing import Any

from bleak import BleakClient, BleakScanner

_NAME = re.compile(
    r"^(?:(?:ihoment|Govee|Minger|GBK|GVH)_H16B0|GVH?16B0|H16B0)(?=_|$)",
    re.IGNORECASE,
)


_LIGHT_SERVICE = "00010203-0405-0607-0809-0a0b0c0d1910"
_MARKER_CHAR = "00010203-0405-0607-0809-0a0b0c0d2b12"


def advertisement_header(company: int, payload: bytes) -> dict[str, Any]:
    """Report only the candidate shared Pact header, never the unknown tail.

    Diagnostic comparison with govee_encryption.ksy; not write authority.
    """
    wire = company.to_bytes(2, "little") + payload
    if len(wire) < 6 or wire[1:3] != b"\x88\xec":
        return {"recognized_shared_header": False}
    return {
        "recognized_shared_header": True,
        "broadcast_version": wire[0] & 0x0F,
        "encryption_flag": bool(wire[0] & 0x40),
        "pact_type": int.from_bytes(wire[3:5], "big"),
        "pact_code": wire[5],
    }


def marker_header(raw: bytes) -> dict[str, Any]:
    """Compare the known marker structure without printing opaque bytes."""
    if raw == b"\x00":
        return {"length": 1, "single_zero_marker": True}
    report: dict[str, Any] = {"length": len(raw), "recognized_shared_marker": False}
    if len(raw) < 2 or raw[0] not in (1, 2) or raw[1] not in (0, 1, 2):
        return report
    if raw[0] == 2 and len(raw) < 6:
        return report
    report.update(recognized_shared_marker=True, format=raw[0], version=raw[1])
    if raw[0] == 2:
        report.update(pact_type=int.from_bytes(raw[3:5], "big"), pact_code=raw[5])
    return report


def name_prefix(name: str | None) -> str | None:
    """Return only the model prefix, not its unique suffix."""
    match = _NAME.match(name or "")
    return match.group(0) if match else None


async def probe(seconds: float, gatt: bool) -> dict[str, Any]:
    """Collect non-identifying advertising metadata and optional GATT structure."""
    discovered = await BleakScanner.discover(timeout=seconds, return_adv=True)
    matches = [
        (device, advertisement, prefix)
        for device, advertisement in discovered.values()
        if (prefix := name_prefix(advertisement.local_name or device.name)) is not None
    ]
    report: dict[str, Any] = {
        "sku": "H16B0",
        "matching_devices": len(matches),
        "advertisements": [
            {
                "name_prefix": prefix,
                "manufacturer_data_lengths": {
                    f"0x{company:04x}": len(data)
                    for company, data in advertisement.manufacturer_data.items()
                },
                "candidate_pact_headers": [
                    advertisement_header(company, bytes(data))
                    for company, data in advertisement.manufacturer_data.items()
                ],
                "service_uuids": sorted(advertisement.service_uuids),
                "service_data_lengths": {
                    uuid: len(data) for uuid, data in advertisement.service_data.items()
                },
            }
            for _, advertisement, prefix in matches
        ],
    }
    if gatt:
        if len(matches) != 1:
            report["gatt"] = "Skipped: exactly one matching lamp is required."
        else:
            device, _, _ = matches[0]
            async with BleakClient(device, timeout=20) as client:
                report["gatt"] = [
                    {
                        "uuid": service.uuid,
                        "characteristics": [
                            {
                                "uuid": characteristic.uuid,
                                "properties": sorted(characteristic.properties),
                            }
                            for characteristic in service.characteristics
                        ],
                    }
                    for service in client.services
                ]
                characteristic = next(
                    (
                        char
                        for service in client.services
                        if service.uuid == _LIGHT_SERVICE
                        for char in service.characteristics
                        if char.uuid == _MARKER_CHAR and "read" in char.properties
                    ),
                    None,
                )
                if characteristic is not None:
                    try:
                        raw = await client.read_gatt_char(characteristic)
                        report["candidate_encryption_marker"] = marker_header(bytes(raw))
                    except Exception as exc:
                        report["candidate_encryption_marker"] = {"error": type(exc).__name__}
                else:
                    report["candidate_encryption_marker"] = {"error": "characteristic_not_found"}
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--gatt", action="store_true", help="Connect, enumerate GATT, and read the encryption marker")
    args = parser.parse_args()
    if not 0 < args.seconds <= 120:
        parser.error("--seconds must be between 0 and 120")
    try:
        report = asyncio.run(probe(args.seconds, args.gatt))
    except Exception as exc:
        # Backend exception messages can contain unique device identifiers.
        parser.exit(1, f"BLE probe failed: {type(exc).__name__}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
