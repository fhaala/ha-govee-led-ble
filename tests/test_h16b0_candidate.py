"""Fork-only pre-registration tests for the H16B0 scalar control contract.

Hardware evidence: owner-observed Govee_H16B0, firmware 1.00.23, reported
hardware 3.08.01 / 1.07.00 / 1.01.14, Pact (1, 3), encrypted version 2.
On 2026-12-12, AA01/AA04 readback and visible power/dimming matched the
tested 3301/3304 writes; restoring power on and 100% was independently read
back. Only reply prefixes were captured, so padded replies below are
synthetic schema fixtures, not complete hardware captures.

The scalar baseline below deliberately denies colour and effects. The registered
fork-local experimental profile covers owner-confirmed RGB, 17 positions and
Kelvin endpoints; no effect or relative-brightness capability is qualified.
"""

import base64

import pytest

from custom_components.ha_govee_led_ble import generated_protocol_adapter as adapter
from custom_components.ha_govee_led_ble.const import ModelProfile, ReadDomain, SupportQuality, device_profile
from custom_components.ha_govee_led_ble.native_scenes import build_native_scene_packets
from custom_components.ha_govee_led_ble.scenes import MODEL_SCENES, scene_supported
from custom_components.ha_govee_led_ble.transport import fragment_a3, reassemble_a3, xor_checksum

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


# The identical zero suffix in the observed 24/32-bit candidates means that
# the precise wire width is not yet resolved. Reuse the 24-bit writer only
# for masks inside the observed 17-position geometry.
H16B0_STATIC_CANDIDATE = device_profile("H16B0", 1, 3)


@pytest.mark.parametrize(
    ("mask", "rgb", "wire"),
    [
        (0x10000, (255, 0, 0), "33051501ff0000000000000000000100000000dc"),
        (0x1FFFF, (0, 255, 0), "3305150100ff000000000000ffff0100000000dc"),
        (0x1FFFF, (0, 0, 255), "330515010000ff0000000000ffff0100000000dc"),
    ],
)
def test_candidate_extended_rgb_matches_owner_capture(mask, rgb, wire):
    profile = H16B0_STATIC_CANDIDATE
    packet = adapter.build_segment_colour(mask, *rgb, "H16B0", profile=profile)
    assert packet == bytes.fromhex(wire)
    adapter.require_profile_packet(packet, profile)
    parsed = adapter.parse_command_result(packet, "H16B0", profile=profile).parsed
    assert parsed.body.sub_body.static_body.mask.bits == mask


@pytest.mark.parametrize(
    ("kelvin", "wire"),
    [
        (2700, "33051501ffffff0a8cffae54ffff01000000005f"),
        (6500, "33051501ffffff1964fff9fbffff01000000005c"),
    ],
)
def test_candidate_kelvin_matches_owner_capture(kelvin, wire):
    profile = H16B0_STATIC_CANDIDATE
    packet = adapter.build_colour_temperature(kelvin, 0x1FFFF, "H16B0", profile=profile)
    assert packet == bytes.fromhex(wire)
    adapter.require_profile_packet(packet, profile)


@pytest.mark.parametrize(
    ("wire", "group", "count", "rgb"),
    [
        ("aaa501640000ff640000ff640000ff640000ff0e", 1, 4, (0, 0, 255)),
        ("aaa5046400ff006400ff006400ff006400ff000b", 4, 4, (0, 255, 0)),
        ("aaa50564ff000000000000000000000000000091", 5, 1, (255, 0, 0)),
        ("aaa50564ffae540000000000000000000000006b", 5, 1, (255, 174, 84)),
        ("aaa50564fff9fb00000000000000000000000093", 5, 1, (255, 249, 251)),
    ],
)
def test_candidate_observed_segment_pages(wire, group, count, rgb):
    parsed = adapter.parse_status_result(bytes.fromhex(wire), "H16B0", profile=H16B0_STATIC_CANDIDATE).parsed
    assert parsed.body.group == group
    assert len(parsed.body.segments) == count
    for segment in parsed.body.segments:
        assert segment.brightness == 100
        assert (segment.colour.red, segment.colour.green, segment.colour.blue) == rgb


@pytest.mark.parametrize(("prefix", "kelvin"), [("aa0515000000", 0), ("aa0515000a8c", 2700)])
def test_candidate_observed_static_mode(prefix, kelvin):
    parsed = adapter.parse_status_result(frame(prefix), "H16B0", profile=H16B0_STATIC_CANDIDATE).parsed
    assert parsed.body.mode_body.kelvin == kelvin


def test_candidate_static_profile_denies_unqualified_operations():
    profile = H16B0_STATIC_CANDIDATE
    assert profile.whole_device_mask == 0x1FFFF
    assert profile.segment_group_count == 5
    assert profile.supports_segment_brightness
    assert profile.supports_segment_color_temperature
    assert profile.supports_scenes
    assert not profile.supports_custom_effects
    with pytest.raises(ValueError):
        adapter.require_profile_packet(frame("aaa506"), profile)
    with pytest.raises(ValueError):
        adapter.require_profile_packet(frame("3305040100"), profile)


@pytest.mark.parametrize(("prefix", "percent"), [("aa0419", 25), ("aa0432", 50), ("aa0464", 100)])
def test_registered_h16b0_brightness_status_contract(prefix, percent):
    parsed = adapter.parse_status_result(frame(prefix), "H16B0", profile=H16B0_STATIC_CANDIDATE).parsed
    assert parsed is not None
    assert parsed.body.percent == percent


@pytest.mark.parametrize(
    ("control", "enabled", "wire"),
    [
        ("pole_enabled", False, "3330000000000000000000000000000000000003"),
        ("pole_enabled", True, "3330000100000000000000000000000000000002"),
        ("base_enabled", False, "3330010000000000000000000000000000000002"),
        ("base_enabled", True, "3330010100000000000000000000000000000003"),
    ],
)
def test_registered_h16b0_source_writes(control, enabled, wire):
    profile = H16B0_STATIC_CANDIDATE
    packet = adapter.build_boolean_control(control, enabled, "H16B0", profile=profile)
    assert packet == bytes.fromhex(wire)
    adapter.require_profile_packet(packet, profile)
    query = adapter.build_boolean_control_query(control, "H16B0", profile=profile)
    assert query == frame("aa0708")
    adapter.require_profile_packet(query, profile)


@pytest.mark.parametrize(
    ("flags", "pole", "base"), [(7, True, True), (5, False, True), (3, True, False), (0, False, False)]
)
def test_registered_h16b0_source_readback(flags, pole, base):
    profile = H16B0_STATIC_CANDIDATE
    result = adapter.parse_status_result(frame(f"aa070864{flags:02x}"), "H16B0", profile=profile)
    assert result.parsed is not None and result.parsed.is_device_info
    assert adapter.parse_boolean_control(result.parsed, "H16B0", profile=profile) == {
        "pole_enabled": pole,
        "base_enabled": base,
    }
    notification = adapter.parse_zone_notification(frame(f"ee3001{flags:02x}"), profile).parsed
    assert notification is not None
    assert notification.is_on is bool(flags & 1)
    assert notification.pole_enabled is pole and notification.base_enabled is base


@pytest.mark.parametrize(("prefix", "code"), [("aa05041600", 22), ("aa05040a00", 10), ("aa05047c3e", 15996)])
def test_h16b0_observed_scene_readback(prefix, code):
    parsed = adapter.parse_status_result(frame(prefix), "H16B0", profile=H16B0_STATIC_CANDIDATE).parsed
    assert parsed is not None and parsed.body.mode_body.scene_id == code


def test_h16b0_sources_have_observed_geometry_and_revision_gated():
    profile = H16B0_STATIC_CANDIDATE
    assert {source.key for source in profile.light_sources} == {"pole", "base"}
    assert {source.key: source.segments for source in profile.light_sources} == {
        "pole": tuple(range(1, 9)),
        "base": tuple(range(9, 18)),
    }
    assert profile.supports_segment_brightness
    assert profile.supports_segment_color_temperature
    unknown = device_profile("H16B0", 1, 1)
    assert not unknown.boolean_controls
    with pytest.raises(ValueError):
        adapter.require_profile_packet(frame("33300000"), unknown)


@pytest.mark.parametrize(
    ("code", "wire"),
    [
        (22, "3305041600000000000000000000000000000024"),
        (10, "3305040a00000000000000000000000000000038"),
        (15996, "3305047c3e000000000000000000000000000070"),
    ],
)
def test_h16b0_confirmed_scene_activation(code, wire):
    profile = H16B0_STATIC_CANDIDATE
    entry = next(entry for entry in MODEL_SCENES["H16B0"].values() if entry.code == code)
    packets = build_native_scene_packets("H16B0", entry, profile=profile)
    assert packets[-1] == bytes.fromhex(wire)
    if code == 15996:
        raw = base64.b64decode(entry.param, validate=True)
        assert len(raw) == 300 and raw[:2] == bytes.fromhex("0a07")
        assert packets[:-1] == fragment_a3(0x0A, raw[1:])
        assert len(packets[:-1]) == 18
        ack = adapter.parse_command_ack_result(frame("a30a00"), "H16B0", profile=profile).parsed
        assert ack is not None and ack.is_success
    else:
        assert len(packets) == 1
    for packet in packets:
        adapter.require_profile_packet(packet, profile)


def test_h16b0_full_catalogue_packet_contract():
    profile = H16B0_STATIC_CANDIDATE
    entries = tuple(MODEL_SCENES["H16B0"].values())
    assert len(entries) == 116
    assert {entry.code for entry in entries} == profile.scene_codes
    assert sum(entry.scene_type == 0 for entry in entries) == 15
    assert sum(entry.scene_type == 6 and entry.command_version == 6 for entry in entries) == 101
    for entry in entries:
        assert scene_supported(entry, profile)
        packets = build_native_scene_packets("H16B0", entry, profile=profile)
        for packet in packets:
            adapter.require_profile_packet(packet, profile)
        if entry.scene_type == 6:
            raw = base64.b64decode(entry.param, validate=True)
            assert raw[0] == 0x0A
            assert packets[:-1] == fragment_a3(0x0A, raw[1:])
            adapter.parse_a3_effect_envelope(reassemble_a3(packets[:-1]), "H16B0", profile=profile)
        else:
            assert len(packets) == 1
        assert packets[-1] == frame("330504" + entry.code.to_bytes(2, "little").hex())
    unknown = device_profile("H16B0", 1, 1)
    assert not unknown.supports_scenes
    with pytest.raises(ValueError):
        adapter.require_profile_packet(frame("3305041600"), unknown)
    with pytest.raises(ValueError):
        adapter.require_profile_packet(frame("3305040100"), profile)


def test_h16b0_native_scene_application_contract():
    from custom_components.ha_govee_led_ble.effect_contracts import (
        CapabilityWorkflow,
        release_capabilities_for_model,
        require_effect_route,
    )

    profile = device_profile("H16B0", 1, 3)
    assert {cap.workflow for cap in release_capabilities_for_model("H16B0")} == {
        CapabilityWorkflow.NATIVE_SCENES,
        CapabilityWorkflow.LAYERED_SCENES,
        CapabilityWorkflow.NATIVE_MUSIC,
    }
    assert require_effect_route("H16B0", CapabilityWorkflow.NATIVE_SCENES, profile=profile) == "H607C"
    assert require_effect_route("H16B0", CapabilityWorkflow.LAYERED_SCENES, profile=profile) == "H607C"
    assert require_effect_route("H16B0", CapabilityWorkflow.NATIVE_MUSIC, profile=profile) == "H607C"
    with pytest.raises(ValueError):
        require_effect_route("H16B0", CapabilityWorkflow.NATIVE_SCENES, profile=device_profile("H16B0", 1, 1))
    with pytest.raises(ValueError):
        require_effect_route("H16B0", CapabilityWorkflow.LAYERED_SCENES, profile=device_profile("H16B0", 1, 1))
    for workflow in CapabilityWorkflow:
        if workflow not in {
            CapabilityWorkflow.NATIVE_SCENES,
            CapabilityWorkflow.LAYERED_SCENES,
            CapabilityWorkflow.NATIVE_MUSIC,
        }:
            with pytest.raises(ValueError):
                require_effect_route("H16B0", workflow, profile=profile)


async def test_h16b0_last_source_off_has_no_minimum_guard(hass):
    from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator

    coordinator = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H16B0", configuration_url=None)
    coordinator.profile = device_profile("H16B0", 1, 3)
    assert coordinator.profile.minimum_enabled_sources == 0
    assert await coordinator.async_validate_source_power("base_enabled", False) is None
    assert await coordinator.async_validate_source_power("pole_enabled", False) is None


@pytest.mark.parametrize(
    ("mask", "percent", "wire"),
    [
        (0x1FF00, 40, "330515022800ff010000000000000000000000f7"),
        (0x1FF00, 100, "330515026400ff010000000000000000000000bb"),
    ],
)
def test_h16b0_segment_brightness_matches_owner_capture(mask, percent, wire):
    profile = H16B0_STATIC_CANDIDATE
    packet = adapter.build_segment_brightness(mask, percent, "H16B0", profile=profile)
    assert packet == bytes.fromhex(wire)
    adapter.require_profile_packet(packet, profile)
    with pytest.raises(ValueError):
        adapter.require_profile_packet(packet, device_profile("H16B0", 1, 1))


@pytest.mark.parametrize(
    ("mask", "wire"),
    [
        (0xFF, "33051501ffffff0a8cffae54ff000000000000a1"),
        (0x1FF00, "33051501ffffff0a8cffae5400ff0100000000a0"),
    ],
)
def test_h16b0_masked_kelvin_matches_owner_capture(mask, wire):
    profile = H16B0_STATIC_CANDIDATE
    packet = adapter.build_colour_temperature(2700, mask, "H16B0", profile=profile)
    assert packet == bytes.fromhex(wire)
    adapter.require_profile_packet(packet, profile)
    with pytest.raises(ValueError):
        adapter.require_profile_packet(packet, device_profile("H16B0", 1, 1))


@pytest.mark.parametrize(
    ("slug", "code", "wire"),
    [
        ("luminous", 0x51, "330513511c000000000000000000000000000068"),
        ("touching", 0x73, "330513731c00000000000000000000000000004a"),
        ("hopping", 0x33, "330513331c00000000000000000000000000000a"),
    ],
)
def test_h16b0_music_selector_only_matches_owner_capture(slug, code, wire):
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, parse_color_mode
    from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes

    profile = device_profile("H16B0", 1, 3)
    sequence = prepare_music_profile_writes("H16B0", slug, 28, None, False, {}, profile=profile)
    assert sequence.body is None
    packets = tuple(packet for packet, _ in sequence.writes)
    assert packets == (adapter.build_power(True, "H16B0", profile=profile), bytes.fromhex(wire))
    for packet in packets:
        adapter.require_profile_packet(packet, profile)
    result = adapter.parse_status_result(frame(f"aa0513{code:02x}1c08015dff110000"), "H16B0", profile=profile)
    parsed = parse_color_mode(result.parsed, "H16B0", profile=profile)
    assert parsed.mode is ParsedMode.MUSIC
    assert parsed.music_mode == slug and parsed.music_sensitivity == 28
    with pytest.raises(ValueError):
        adapter.require_profile_packet(packets[-1], device_profile("H16B0", 1, 1))


def test_h16b0_music_rejects_unqualified_selector_and_palette():
    from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes
    from custom_components.ha_govee_led_ble.transport import fragment_a3

    profile = device_profile("H16B0", 1, 3)
    assert profile.music_modes == (
        "luminous",
        "touching",
        "hopping",
        "rhythm",
        "fusion",
        "fantasy",
        "stippling",
        "splash",
        "spring",
        "bounce",
        "spray",
        "torch",
        "separation",
    )
    for packet in (
        frame("330513821c"),
        frame("330513ff1c"),
        frame("3305135164"),
        frame("330513511c01"),
        fragment_a3(0x41, bytes.fromhex("5101ff0000"))[0],
    ):
        with pytest.raises(ValueError):
            adapter.require_profile_packet(packet, profile)
    with pytest.raises(ValueError):
        prepare_music_profile_writes("H16B0", "luminous", 28, None, False, {}, profile=profile, palette=[(255, 0, 0)])


@pytest.mark.parametrize(
    ("slug", "code", "wire"),
    [
        ("rhythm", 0x72, "330513720b00000000000000000000000000005c"),
        ("fusion", 0x4F, "3305134f0b000000000000000000000000000061"),
        ("fantasy", 0x74, "330513740b00000000000000000000000000005a"),
        ("stippling", 0x83, "330513830b0000000000000000000000000000ad"),
        ("splash", 0x84, "330513840b0000000000000000000000000000aa"),
        ("spring", 0x85, "330513850b0000000000000000000000000000ab"),
        ("bounce", 0x86, "330513860b0000000000000000000000000000a8"),
        ("spray", 0x87, "330513870b0000000000000000000000000000a9"),
        ("torch", 0x50, "330513500b00000000000000000000000000007e"),
        ("separation", 0x89, "330513890b0000000000000000000000000000a7"),
    ],
)
def test_h16b0_extended_music_selector_matches_owner_capture(slug, code, wire):
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, parse_color_mode
    from custom_components.ha_govee_led_ble.music_commands import prepare_music_profile_writes
    from custom_components.ha_govee_led_ble.music_protocol import music_mode_has_parameter_write

    profile = device_profile("H16B0", 1, 3)
    sequence = prepare_music_profile_writes("H16B0", slug, 11, None, False, {}, profile=profile)
    assert sequence.body is None
    packets = tuple(packet for packet, _ in sequence.writes)
    assert packets == (adapter.build_power(True, "H16B0", profile=profile), bytes.fromhex(wire))
    assert not music_mode_has_parameter_write("H16B0", code, profile=profile)
    adapter.require_profile_packet(packets[-1], profile)
    for tail in ("08015dff110000", "07000000ff0000", "0000ff00000000", "0700ff00000000"):
        result = adapter.parse_status_result(frame(f"aa0513{code:02x}0b{tail}"), "H16B0", profile=profile)
        parsed = parse_color_mode(result.parsed, "H16B0", profile=profile)
        assert parsed.mode is ParsedMode.MUSIC
        assert parsed.music_mode == slug and parsed.music_sensitivity == 11
        assert not parsed.music_color_present
    with pytest.raises(ValueError):
        adapter.require_profile_packet(packets[-1], device_profile("H16B0", 1, 1))
    if code in (0x50, 0x86, 0x87, 0x89):
        with pytest.raises(ValueError):
            adapter.require_profile_packet(packets[-1], device_profile("H607C", 1, 3))
