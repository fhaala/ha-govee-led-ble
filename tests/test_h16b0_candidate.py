"""Fork-only pre-registration tests for the H16B0 scalar control contract.

Hardware evidence: owner-observed Govee_H16B0, firmware 1.00.23, reported
hardware 3.08.01 / 1.07.00 / 1.01.14, Pact (1, 3), encrypted version 2.
On 2026-12-12, AA01/AA04 readback and visible power/dimming matched the
tested 3301/3304 writes; restoring power on and 100% was independently read
back. Only reply prefixes were captured, so padded replies below are
synthetic schema fixtures, not complete hardware captures.

Keep this profile unregistered until the exact-SKU support issue and scene
catalogue check exist. No colour, segment or effect capability is qualified.
"""

import pytest

from custom_components.ha_govee_led_ble import generated_protocol_adapter as adapter
from custom_components.ha_govee_led_ble.const import ModelProfile, ReadDomain, SupportQuality
from custom_components.ha_govee_led_ble.transport import xor_checksum

H16B0_CANDIDATE = ModelProfile(
    "H16B0 Floor Lamp 3",
    support_quality=SupportQuality.EXPERIMENTAL,
    command_grammar="H607C",
    command_ack_grammar="H607C",
    status_grammar="H607C",
    command_operations=frozenset({"power", "brightness"}),
    read_domains=frozenset({ReadDomain.POWER, ReadDomain.BRIGHTNESS}),
    setup_required_read_domains=frozenset({ReadDomain.POWER, ReadDomain.BRIGHTNESS}),
    effect_workflows=frozenset(),
)


def frame(prefix: str) -> bytes:
    body = bytes.fromhex(prefix).ljust(19, b"\0")
    return body + bytes((xor_checksum(body),))


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (False, "3301000000000000000000000000000000000032"),
        (True, "3301010000000000000000000000000000000033"),
    ],
)
def test_candidate_power_matches_owner_capture(on, expected):
    packet = adapter.build_power(on, "H16B0", profile=H16B0_CANDIDATE)
    assert packet == bytes.fromhex(expected)
    adapter.require_profile_packet(packet, H16B0_CANDIDATE)
    parsed = adapter.parse_command_result(packet, "H16B0", profile=H16B0_CANDIDATE)
    assert parsed.parsed is not None
    assert parsed.parsed.body.is_on == int(on)


@pytest.mark.parametrize(
    ("percent", "expected"),
    [
        (25, "330419000000000000000000000000000000002e"),
        (50, "3304320000000000000000000000000000000005"),
        (100, "3304640000000000000000000000000000000053"),
    ],
)
def test_candidate_brightness_matches_owner_capture(percent, expected):
    packet = adapter.build_brightness(percent, "H16B0", profile=H16B0_CANDIDATE)
    assert packet == bytes.fromhex(expected)
    adapter.require_profile_packet(packet, H16B0_CANDIDATE)
    parsed = adapter.parse_command_result(packet, "H16B0", profile=H16B0_CANDIDATE)
    assert parsed.parsed is not None
    assert parsed.parsed.body.percent == percent


def test_candidate_query_packets_match_owner_capture():
    for builder, expected in (
        (adapter.build_power_query, "aa010000000000000000000000000000000000ab"),
        (adapter.build_brightness_query, "aa040000000000000000000000000000000000ae"),
    ):
        packet = builder("H16B0", profile=H16B0_CANDIDATE)
        assert packet == bytes.fromhex(expected)
        adapter.require_profile_packet(packet, H16B0_CANDIDATE)


@pytest.mark.parametrize(
    ("prefix", "field", "expected"),
    [
        ("aa0100", "is_on", 0),
        ("aa0101", "is_on", 1),
        ("aa0419", "register", 25),
        ("aa0432", "register", 50),
        ("aa0464", "register", 100),
    ],
)
def test_candidate_synthetic_scalar_readback(prefix, field, expected):
    packet = frame(prefix)
    parsed = adapter.parse_status_result(packet, "H16B0", profile=H16B0_CANDIDATE)
    assert parsed.parsed is not None
    assert getattr(parsed.parsed.body, field) == expected
    damaged = packet[:-1] + bytes((packet[-1] ^ 1,))
    assert adapter.parse_status_result(damaged, "H16B0", profile=H16B0_CANDIDATE).parsed is None


@pytest.mark.parametrize("prefix", ["330100", "330400"])
def test_candidate_synthetic_success_ack(prefix):
    parsed = adapter.parse_command_ack_result(frame(prefix), "H16B0", profile=H16B0_CANDIDATE)
    assert parsed.parsed is not None
    assert parsed.parsed.is_success


def test_candidate_denies_unqualified_features():
    assert not H16B0_CANDIDATE.supports_rgb
    assert not H16B0_CANDIDATE.supports_color_temperature
    assert not H16B0_CANDIDATE.supports_segments
    assert not H16B0_CANDIDATE.supports_scenes
    assert not H16B0_CANDIDATE.supports_custom_effects
    for packet in (frame("3305040100"), frame("aa0500")):
        with pytest.raises(ValueError):
            adapter.require_profile_packet(packet, H16B0_CANDIDATE)
