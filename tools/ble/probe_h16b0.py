"""Fork-only H16B0 discovery probe; no application-level GATT writes.

Install bleak in a local virtual environment and run:
    python tools/ble/probe_h16b0.py
    python tools/ble/probe_h16b0.py --gatt

Run on a Bluetooth-capable computer near the lamp, not on a remote server.
Close Govee Home before the optional GATT connection. No addresses, device
name suffixes, advertising payloads, or characteristic values are printed.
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
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--gatt", action="store_true", help="Connect and enumerate GATT only")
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
