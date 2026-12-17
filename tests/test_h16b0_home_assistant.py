"""Home Assistant commissioning with a synthetic H16B0 V2 peripheral."""

from unittest.mock import AsyncMock

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from homeassistant import config_entries
from homeassistant.components.bluetooth import BluetoothServiceInfo
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.components.bluetooth import inject_bluetooth_service_info

from custom_components.ha_govee_led_ble.const import CONF_MODEL, CONF_REGISTER_EFFECT_STUDIO, DOMAIN
from custom_components.ha_govee_led_ble.govee_encryption import (
    KEY_HANDSHAKE,
    parse_v2_handshake,
    parse_wire,
    seal,
    unseal,
)
from tests.coordinator_test_support import _packet
from tests.test_govee_encryption import client

ADDRESS = "AA:BB:CC:DD:EE:FF"


@pytest.fixture
def project_bluetooth(monkeypatch, enable_custom_integrations):
    # Keep HA's actual custom manifest lookup and discovery matcher. Core's
    # unrelated sensor integration also claims Govee* in a full installation.
    monkeypatch.setattr("homeassistant.loader.BLUETOOTH", [])


@pytest.fixture
def lamp(monkeypatch):
    state = {
        "marker": bytes.fromhex("020200000103"),
        "power": 1,
        "brightness": 100,
        "flags": 7,
        "mode": [4, 0xA5, 0x3E],
        "packets": [],
        "connections": [],
    }

    async def connect(hass, address, **_kwargs):
        assert address == ADDRESS
        assert not any(connection.is_connected for connection in state["connections"])
        device = client(state["marker"])
        state["connections"].append(device)
        device.disconnect.side_effect = lambda: setattr(device, "is_connected", False)
        counter = 0
        host_iv = None
        device_iv = len(state["connections"]).to_bytes(8, "little")
        nonce = device_iv + bytes(4)
        header = b"\xe7\x11\0" + nonce
        identity = device_iv + b"H16B0" + bytes.fromhex("ffeeddccbbaa")
        response = header + AESGCM(KEY_HANDSHAKE).encrypt(nonce, identity, header)
        _, key = parse_v2_handshake(response)

        async def write(_uuid, data, **_kwargs):
            nonlocal host_iv, counter
            notify = device.start_notify.call_args.args[1]
            if host_iv is None:
                handshake = parse_wire("V2Request", data)
                host_iv = AESGCM(KEY_HANDSHAKE).decrypt(handshake.nonce, handshake.sealed, data[:16])
                notify(None, bytearray(response))
                return
            _, packet = unseal(data, host_iv, key)
            state["packets"].append(packet)
            action = packet[1]
            if packet[:2] == b"\x33\x04":
                state["brightness"] = packet[2]
                body = [0]
            elif packet[:3] == b"\x33\x05\x13":
                assert packet[3] == state["mode"][1] and packet[5:19] == bytes(14)
                state["mode"][2] = packet[4]
                body = [0]
            elif packet[0] != 0xAA:
                raise AssertionError(f"Unexpected write {packet.hex()}")
            elif action == 1:
                body = [state["power"]]
            elif action == 4:
                body = [state["brightness"]]
            elif action == 5:
                body = state["mode"]
            elif action == 7 and packet[2] == 8:
                body = [8, state["brightness"], state["flags"]]
            elif action == 0xA5:
                page = packet[2]
                body = [page] + ([40, 255, 0, 38] if page <= 2 else [60, 0, 21, 255]) * (1 if page == 5 else 4)
            else:
                raise AssertionError(f"Unexpected query {packet.hex()}")
            counter += 1
            notify(None, bytearray(seal(_packet(packet[0], action, body), device_iv, key, counter)))

        device.write_gatt_char.side_effect = write
        return device

    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.coordinator.async_establish_ble_connection", AsyncMock(side_effect=connect)
    )
    return state


async def _discover(hass, manufacturer_data):
    info = BluetoothServiceInfo("Govee_H16B0_ABCD", ADDRESS, -52, manufacturer_data, {}, [], "local")
    inject_bluetooth_service_info(hass, info)
    flow = hass.config_entries.flow
    await hass.async_block_till_done(wait_background_tasks=True)
    discovered = flow.async_progress_by_handler(DOMAIN)
    assert len(discovered) == 1
    assert discovered[0]["context"]["source"] == config_entries.SOURCE_BLUETOOTH
    result = await flow.async_configure(discovered[0]["flow_id"], None)
    for step in ("bluetooth_confirm", "experimental", "effect_studio"):
        assert result["type"] is FlowResultType.FORM and result["step_id"] == step, result
        data = {CONF_REGISTER_EFFECT_STUDIO: True} if step == "effect_studio" else {}
        result = await flow.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == ADDRESS and entry.data == {CONF_MODEL: "H16B0"}
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    return entry


@pytest.mark.parametrize(
    ("marker", "advertisement"),
    [("020200000101", "ec000101"), ("0102", None), ("020200000101", "ec000103")],
)
async def test_unqualified_bootstrap_does_not_send_control_writes(
    hass, project_bluetooth, enable_bluetooth, entity_registry, lamp, marker, advertisement
):
    lamp["marker"] = bytes.fromhex(marker)
    entry = await _discover(hass, {0x8843: bytes.fromhex(advertisement)} if advertisement else {})
    try:
        primary = entity_registry.async_get_entity_id("light", DOMAIN, "aabbccddeeff")
        assert hass.states.get(primary).state == "on"
        assert entry.runtime_data.effect_authorization_profile.command_operations == frozenset()
        assert not entry.runtime_data.profile.music_selector_only
        assert entity_registry.async_get_entity_id("number", DOMAIN, "aabbccddeeff_music_sensitivity_level") is None
        for service, data in [("turn_on", {"brightness": 51}), ("turn_off", {}), ("turn_on", {})]:
            if service == "turn_on" and not data:
                lamp["power"] = 0
                await entry.runtime_data.async_refresh()
                assert hass.states.get(primary).state == "off"
            with pytest.raises(HomeAssistantError) as error:
                await hass.services.async_call("light", service, {"entity_id": primary, **data}, blocking=True)
            assert error.value.translation_key == (
                "unsupported_model" if advertisement == "ec000101" else "identity_not_ready"
            )
        assert all(packet[:2] in {b"\xaa\x01", b"\xaa\x04"} for packet in lamp["packets"])
        if advertisement == "ec000103":
            assert entry.runtime_data.pact_readiness == "conflicting"
            lamp["marker"] = bytes.fromhex("020200000103")
            lamp["power"] = 1
            await entry.runtime_data._async_disconnect_on_timeout(entry.runtime_data._disconnect_generation)
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            assert entry.runtime_data.profile.music_selector_only
            assert entity_registry.async_get_entity_id("number", DOMAIN, "aabbccddeeff_music_sensitivity_level")
            assert hass.states.get(primary).attributes["effect"] == "Mysterious"
            assert all(packet[0] == 0xAA for packet in lamp["packets"])
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_floor_lamp_3_bluetooth_setup_and_registered_entities(
    hass, project_bluetooth, enable_bluetooth, entity_registry, lamp
):
    entry = await _discover(hass, {0x8843: bytes.fromhex("ec000103")})
    try:
        registered = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
        entities = {item.unique_id: item.entity_id for item in registered}
        assert set(entities) == {
            "aabbccddeeff",
            "aabbccddeeff_pole",
            "aabbccddeeff_base",
            "aabbccddeeff_music_sensitivity_level",
            "aabbccddeeff_pole_enabled",
            "aabbccddeeff_base_enabled",
        }
        assert {item.unique_id for item in registered if item.hidden_by} == {
            "aabbccddeeff_pole_enabled",
            "aabbccddeeff_base_enabled",
        }
        master = hass.states.get(entities["aabbccddeeff"])
        assert master.state == "on"
        assert master.attributes["effect"] == "Mysterious"
        assert master.attributes["brightness"] == 255
        assert len(lamp["connections"]) == 1
        assert not lamp["connections"][0].is_connected
        assert all(packet[0] == 0xAA for packet in lamp["packets"])
        pole = entities["aabbccddeeff_pole"]
        base = entities["aabbccddeeff_base"]
        slider = entities["aabbccddeeff_music_sensitivity_level"]
        assert entry.runtime_data.segment_state_source == "observed", [p[:3].hex() for p in lamp["packets"]]
        assert entry.runtime_data.segment_brightness == [40] * 8 + [60] * 9
        assert hass.states.get(pole).state == hass.states.get(base).state == "on"
        # HA suppresses live brightness for an unknown colour mode. A5
        # contains retained levels, not the instantaneous animated output.
        for entity, retained in ((pole, 40), (base, 60)):
            attrs = hass.states.get(entity).attributes
            assert attrs["brightness"] is None
            assert attrs["retained_brightness_pct"] == retained
            assert attrs["rgb_color"] is None and attrs["color_temp_kelvin"] is None
        assert hass.states.get(slider).state == "unavailable"
        assert len({item.device_id for item in registered}) == 1
        assert all(item.device_id is not None for item in registered)
        assert entry.runtime_data.profile.music_selector_only
        lamp["mode"] = [0x13, 0x51, 47, 8, 1, 0x5D, 255, 17, 0, 0]
        lamp["flags"] = 5
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert len(lamp["connections"]) == 2
        assert not lamp["connections"][-1].is_connected
        assert hass.states.get(pole).state == "off"
        assert hass.states.get(base).state == "on"
        assert hass.states.get(base).attributes["retained_brightness_pct"] == 60
        assert hass.states.get(slider).state == "47"
        observed = hass.states.get(master.entity_id)
        assert "Luminous" in observed.attributes["effect"]
        assert observed.attributes["music_mode"] == "luminous"
        assert all(packet[0] == 0xAA for packet in lamp["packets"])
        await hass.services.async_call("number", "set_value", {"entity_id": slider, "value": 55}, blocking=True)
        await hass.async_block_till_done()
        assert hass.states.get(slider).state == "55"
        assert lamp["mode"][:3] == [0x13, 0x51, 55]
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": master.entity_id, "brightness": 51}, blocking=True
        )
        await hass.async_block_till_done()
        assert lamp["brightness"] == 20
        assert hass.states.get(master.entity_id).attributes["brightness"] == 51
        assert [packet[:5] for packet in lamp["packets"] if packet[0] == 0x33] == [
            bytes.fromhex("3305135137"),
            bytes.fromhex("3304140000"),
        ]
        # A vendor-app change happens after HA has released the connection.
        coord = entry.runtime_data
        await coord._async_disconnect_on_timeout(coord._disconnect_generation)
        assert not lamp["connections"][-1].is_connected
        lamp["mode"] = [0x15, 0, 0, 0]
        lamp["flags"] = 7
        lamp["packets"].clear()
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(pole).state == "on", [packet[:3].hex() for packet in lamp["packets"]]
        assert hass.states.get(pole).attributes["color_mode"] == "rgb", entry.runtime_data.color_mode
        assert hass.states.get(pole).attributes["brightness"] == 102
        assert hass.states.get(base).attributes["brightness"] == 153
        assert "retained_brightness_pct" not in hass.states.get(pole).attributes
        assert "retained_brightness_pct" not in hass.states.get(base).attributes
        assert hass.states.get(slider).state == "unavailable"
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)
    assert not any(connection.is_connected for connection in lamp["connections"])
