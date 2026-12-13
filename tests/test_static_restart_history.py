"""Restart recovery requires saved authorship and a matching live static bank."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.ha_govee_led_ble.const import device_profile
from custom_components.ha_govee_led_ble.coordinator_status import ParsedMode
from custom_components.ha_govee_led_ble.effect_deployments import PriorControlState
from custom_components.ha_govee_led_ble.static_restart_history import (
    _async_install_record,
    _shutdown_record,
    _validated_state,
    retained_history_matches,
)


@pytest.fixture
def restart_state():
    return PriorControlState(
        mode="colour", is_on=True, brightness_pct=80, rgb_color=(255, 174, 84),
        pole_enabled=True, base_enabled=True,
        segment_colors=((255, 174, 84),) * 8 + ((255, 249, 251),) * 9,
        segment_brightness=(40,) * 8 + (60,) * 9,
        segment_kelvin=(2700,) * 8 + (6500,) * 9,
        static_colour_observed=True, segment_brightness_observed=True,
    )


def test_restart_state_keeps_explicit_kelvin(restart_state):
    profile = device_profile("H16B0", 1, 3)
    validated = _validated_state(restart_state, profile)
    assert validated is not None
    assert validated.segment_kelvin == restart_state.segment_kelvin
    assert _validated_state(replace(restart_state, segment_kelvin=None), profile) is None
    assert _validated_state(replace(restart_state, segment_brightness_observed=False), profile) is None
    assert _validated_state(replace(restart_state, pole_enabled=None), profile) is None
    assert _validated_state(restart_state, replace(profile, static_restart_history=False)) is None


def test_restart_history_rejects_mismatched_bank(restart_state):
    profile = device_profile("H16B0", 1, 3)
    current = replace(restart_state, mode="music", segment_kelvin=None, static_colour_observed=False)
    coordinator = SimpleNamespace(
        profile=profile, color_mode=ParsedMode.MUSIC, _observed_color_mode=ParsedMode.MUSIC,
        music_mode="luminous", identity_fields_confirmed=Mock(return_value=True),
        _authorization_profile=Mock(return_value=profile), source_field_fresh=Mock(return_value=True),
        control_state_uncertain=Mock(return_value=False), capture_effect_control_state=Mock(return_value=current),
    )
    assert retained_history_matches(coordinator, restart_state)
    for mismatch in (
        replace(current, segment_brightness=(39,) + current.segment_brightness[1:]),
        replace(current, segment_colors=((0, 0, 255),) + current.segment_colors[1:]),
        replace(current, brightness_pct=20),
        replace(current, base_enabled=False),
        replace(current, segment_brightness_observed=False),
    ):
        coordinator.capture_effect_control_state.return_value = mismatch
        assert not retained_history_matches(coordinator, restart_state)
    coordinator.capture_effect_control_state.return_value = current
    coordinator.source_field_fresh.return_value = False
    assert not retained_history_matches(coordinator, restart_state)


async def test_restart_record_install_requires_new_observations(hass, monkeypatch, restart_state):
    from custom_components.ha_govee_led_ble.coordinator import GoveeBLECoordinator
    from custom_components.ha_govee_led_ble import static_restart_history as history

    c = GoveeBLECoordinator(hass, "11:22:33:44:55:66", "H16B0", configuration_url=None)
    c.profile = device_profile("H16B0", 1, 3)
    c.pact_type, c.pact_code = 1, 3
    c.color_mode = c._observed_color_mode = ParsedMode.MUSIC
    c.music_mode = "luminous"
    c.is_on = True
    c._pre_mode_snapshot = restart_state
    c._pre_mode_profile = c.profile
    monkeypatch.setattr(c, "control_state_uncertain", lambda *fields: False)
    raw = _shutdown_record(c)
    assert raw["selector"] == ["music", "luminous"]
    c._pre_mode_snapshot = None
    c._pre_mode_profile = None
    monkeypatch.setattr(c, "_prepare_static_colour", Mock(return_value=object()))
    match = AsyncMock(return_value=False)
    monkeypatch.setattr(history, "_async_fresh_match", match)
    assert not await _async_install_record(c, raw)
    assert c._pre_mode_snapshot is None
    match.return_value = True
    assert not await _async_install_record(c, {**raw, "pact": [1, 2]})
    assert not await _async_install_record(c, {**raw, "selector": ["music", "torch"]})
    assert await _async_install_record(c, raw)
    assert c._pre_mode_snapshot is c._restart_restored_snapshot
    assert c._pre_mode_snapshot.segment_kelvin == restart_state.segment_kelvin
    match.return_value = False
    await history.async_recheck_restart_history(c)
    assert c._pre_mode_snapshot is None
    assert c._restart_restored_snapshot is None
