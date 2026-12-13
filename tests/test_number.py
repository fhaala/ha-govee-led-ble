"""Shared native number validation and device dispatch."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest
from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ha_govee_led_ble.number import GoveeBLELowBlueLightLevel, GoveeBLERippleSpeed


@pytest.mark.parametrize(
    ("entity_type", "method", "suffix"),
    [
        (GoveeBLELowBlueLightLevel, "async_set_low_blue_light", "low_blue_light_level"),
        (GoveeBLERippleSpeed, "async_set_source_value", "ripple_speed"),
    ],
)
async def test_native_level_validation_and_dispatch(mock_coordinator, entity_type, method, suffix, caplog):
    entity = entity_type(SimpleNamespace(runtime_data=mock_coordinator))
    writer = getattr(mock_coordinator, method)
    assert entity.unique_id == f"aabbccddeeff_{suffix}"
    for value in (entity.native_min_value, entity.native_max_value):
        await entity.async_set_native_value(value)
        expected = (
            call(level=int(value)) if suffix == "low_blue_light_level" else call("top", "ripple_speed", int(value))
        )
        assert writer.await_args == expected
    writer.reset_mock()
    for value in (entity.native_min_value - 1, entity.native_max_value + 1, entity.native_min_value + 0.5):
        with pytest.raises(ServiceValidationError):
            await entity.async_set_native_value(value)
    writer.assert_not_awaited()
    for error in (BleakError, ValueError, TimeoutError):
        caplog.clear()
        writer.side_effect = error("device failure")
        with pytest.raises(HomeAssistantError) as caught:
            await entity.async_set_native_value(entity.native_min_value)
        assert caught.value.translation_key == "device_command_failed"
        expected = f"operation={entity_type.__name__} model={mock_coordinator.model} failure={error.__name__}"
        assert expected in caplog.text
        assert "device failure" not in caplog.text and mock_coordinator.address not in caplog.text


async def test_selector_only_music_sensitivity_number(mock_coordinator):
    from custom_components.ha_govee_led_ble.const import device_profile
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode
    from custom_components.ha_govee_led_ble.number import GoveeBLEMusicSensitivity

    c = mock_coordinator
    c.profile = device_profile("H16B0", 1, 3)
    c.is_on = True
    c.color_mode = ParsedMode.MUSIC
    c.music_mode = "rhythm"
    c.music_sensitivity = 47
    c.observed_music_sensitivity = 47
    c.async_set_music_sensitivity_level = AsyncMock()
    entity = GoveeBLEMusicSensitivity(SimpleNamespace(runtime_data=c))
    assert entity.unique_id == "aabbccddeeff_music_sensitivity_level"
    assert (entity.native_min_value, entity.native_max_value, entity.native_value) == (0, 99, 47)
    c.music_sensitivity = 80
    assert entity.native_value == 47  # an optimistic value cannot replace the observed one
    c.observed_music_sensitivity = 80
    assert entity.native_value == 80
    await entity.async_set_native_value(20)
    c.async_set_music_sensitivity_level.assert_awaited_once_with(20)
    c.async_set_music_sensitivity_level.reset_mock()
    for value in (-1, 100, 20.5):
        with pytest.raises(ServiceValidationError):
            await entity.async_set_native_value(value)
    c.async_set_music_sensitivity_level.assert_not_awaited()
    c.observed_music_sensitivity = None
    assert entity.native_value is None
    assert not entity.available


async def test_selector_only_sensitivity_write_checks_readback(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import coordinator as module
    from custom_components.ha_govee_led_ble.const import device_profile
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, ParsedColorModeResponse, StatusDomain

    c = module.GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H16B0", configuration_url=None)
    c.profile = device_profile("H16B0", 1, 3)
    c.is_on = True
    c.color_mode = ParsedMode.MUSIC
    c.music_mode = "rhythm"
    c.music_sensitivity = 11
    monkeypatch.setattr(c, "source_field_fresh", lambda field: True)
    monkeypatch.setattr(c, "control_state_uncertain", lambda *fields: False)
    observe = AsyncMock(return_value=True)
    monkeypatch.setattr(c, "async_observe_effect", observe)
    connect = AsyncMock()
    monkeypatch.setattr(c, "_ensure_connected", connect)

    async def write(coordinator, packet, **kwargs):
        kwargs["write_guard"]()
        assert "state_values" not in kwargs
        coordinator._arm_expected(packet)
        if kwargs.get("expected_values") is not None:
            coordinator._arm_expected_values(kwargs["expected_values"])
        # Exercise the actual notification decoder's expectation matching rather
        # than only mocking the independent observation result.
        fields = coordinator._apply_color_mode_payload(
            ParsedColorModeResponse(mode=ParsedMode.MUSIC, music_mode="rhythm",
                                    music_sensitivity=20, music_color_present=False)
        )
        assert {"color_mode", "music_mode", "music_sensitivity"} <= set(fields)
        coordinator._mark_received(StatusDomain.COLOUR_MODE, *fields)

    writer = AsyncMock(side_effect=write)
    monkeypatch.setattr(module, "async_send_guarded_command", writer)
    await c.async_set_music_sensitivity_level(20)
    packet = writer.await_args.args[1]
    assert packet[:5] == bytes.fromhex("3305137214")
    assert packet[5:19] == bytes(14)
    connect.assert_awaited_once()
    assert c.observed_music_sensitivity == 20
    assert observe.await_count == 2
    assert observe.await_args.args[0]["music_sensitivity"] == 20
    writer.reset_mock()
    observe.return_value = None
    with pytest.raises(ValueError):
        await c.async_set_music_sensitivity_level(80)
    writer.assert_not_awaited()
    c.music_mode = "paired"
    with pytest.raises(ValueError):
        await c.async_set_music_sensitivity_level(80)
    writer.assert_not_awaited()


def test_music_sensitivity_presentation_retains_confirmed_idle_value(hass):
    from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
    from custom_components.ha_govee_led_ble.const import device_profile
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, StatusDomain

    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H16B0", configuration_url=None)
    c.profile = device_profile("H16B0", 1, 3)
    c.is_on = True
    c.color_mode = ParsedMode.MUSIC
    c.music_mode = "rhythm"
    c.music_sensitivity = 47
    assert c.observed_music_sensitivity is None
    c._mark_received(StatusDomain.COLOUR_MODE, "color_mode", "music_mode", "music_sensitivity")
    assert not c.source_field_fresh("color_mode")
    assert c.observed_music_sensitivity == 47
    c.music_sensitivity = 80
    assert c.observed_music_sensitivity == 47
    c._mark_received(StatusDomain.COLOUR_MODE, "color_mode", "music_mode", "music_sensitivity")
    assert c.observed_music_sensitivity == 80
    c._unconfirmed_state_fields.add("music_sensitivity")
    assert c.observed_music_sensitivity is None
    c._mark_received(StatusDomain.COLOUR_MODE, "color_mode", "music_mode", "music_sensitivity")
    assert c.observed_music_sensitivity == 80
    c.is_on = False
    c._mark_received(StatusDomain.POWER, "is_on")
    assert c.observed_music_sensitivity is None
    c.is_on = True
    c.music_mode = "paired"
    assert c.observed_music_sensitivity is None
    c.music_mode = "rhythm"
    c.color_mode = ParsedMode.COLOUR
    c._mark_received(StatusDomain.COLOUR_MODE, "color_mode")
    assert c.observed_music_sensitivity is None


async def test_h16b0_resident_music_switch_without_static_history(hass, monkeypatch):
    from custom_components.ha_govee_led_ble import coordinator as module
    from custom_components.ha_govee_led_ble.const import device_profile
    from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode, ParsedColorModeResponse, StatusDomain

    c = module.GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H16B0", configuration_url=None)
    c.profile = device_profile("H16B0", 1, 3)
    c.is_on = True
    c.color_mode = ParsedMode.MUSIC
    c.music_mode = "luminous"
    c.music_sensitivity = 21
    c._mark_received(StatusDomain.COLOUR_MODE, "color_mode", "music_mode", "music_sensitivity")
    monkeypatch.setattr(c, "source_field_fresh", lambda field: True)
    monkeypatch.setattr(c, "control_state_uncertain", lambda *fields: False)
    monkeypatch.setattr(c, "_ensure_connected", AsyncMock())
    observe = AsyncMock(return_value=True)
    monkeypatch.setattr(c, "async_observe_effect", observe)

    async def write(coordinator, packet, **kwargs):
        # Reproduce the nested context used by the real shared sequence writer.
        kwargs["write_guard"]()
        async with coordinator.async_mode_transition() as transition:
            assert coordinator._mode_transition is transition
            assert not coordinator.can_switch_retained_music("torch")
            kwargs["write_guard"]()
            # Superseding the owned transition must still prevent a write.
            transition.superseded = True
            with pytest.raises(ValueError, match="Resident music selector changed"):
                kwargs["write_guard"]()
            transition.superseded = False
            assert "state_values" not in kwargs and "expected_values" not in kwargs
            assert packet.hex() == "3305135015000000000000000000000000000060"
            coordinator._arm_expected(packet)
            fields = coordinator._apply_color_mode_payload(
                ParsedColorModeResponse(mode=ParsedMode.MUSIC, music_mode="torch",
                                        music_sensitivity=21, music_color_present=False)
            )
            assert {"color_mode", "music_mode", "music_sensitivity"} <= set(fields)
            coordinator._mark_received(StatusDomain.COLOUR_MODE, *fields)

    writer = AsyncMock(side_effect=write)
    monkeypatch.setattr(module, "async_send_guarded_command", writer)
    assert c.can_switch_retained_music("torch")
    async with c.async_mode_transition():
        assert not c.can_switch_retained_music("torch")
        with pytest.raises(ValueError, match="Resident music switch is not available"):
            await c.async_switch_retained_music("torch")
    writer.assert_not_awaited()
    await c.async_switch_retained_music("torch")
    assert c._mode_transition is None
    assert c.music_mode == "torch"
    assert c.observed_music_sensitivity == 21
    assert c._pre_mode_snapshot is None
    assert observe.await_count == 2
    assert observe.await_args.args[0]["music_mode"] == "torch"
    assert observe.await_args.args[0]["music_sensitivity"] == 21
    writer.reset_mock()
    assert not c.can_switch_retained_music("paired")
    c.color_mode = ParsedMode.COLOUR
    assert not c.can_switch_retained_music("luminous")
    with pytest.raises(ValueError):
        await c.async_switch_retained_music("luminous")
    writer.assert_not_awaited()
    c.color_mode = ParsedMode.MUSIC
    observe.return_value = False
    with pytest.raises(ValueError):
        await c.async_switch_retained_music("luminous")
    writer.assert_not_awaited()
