"""Single-use, clean-shutdown history for qualified retained static banks.

A saved RGB bank is not evidence of Kelvin authorship. Only a previously
qualified static snapshot is eligible, and current device observations must
match before it can enter the normal recovery path. Never write on startup.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from bleak.exc import BleakError
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN, NATIVE_ZONE_CONTROLS, ModelProfile, ReadDomain, same_control_profile
from .control_arbiter import ControlIntent, async_control_intent
from .coordinator_refresh import STATIC_RECOVERY_SETTINGS, RefreshRequest
from .coordinator_status import ParsedMode
from .effect_deployments import PriorControlState
from .effect_persistence_validation import EffectStorageError

if TYPE_CHECKING:
    from . import GoveeBLEConfigEntry
    from .coordinator import GoveeBLECoordinator

_LOGGER = logging.getLogger(__name__)
_READ_DOMAINS = frozenset({ReadDomain.POWER, ReadDomain.BRIGHTNESS, ReadDomain.COLOUR_MODE, ReadDomain.SEGMENTS})


def _store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, 1, f"{DOMAIN}.static_restart.{entry_id}", private=True, atomic_writes=True)


def _zones(profile: ModelProfile) -> frozenset[str]:
    return profile.boolean_controls.intersection(NATIVE_ZONE_CONTROLS)


def _validated_state(state: PriorControlState, profile: ModelProfile) -> PriorControlState | None:
    if (
        not profile.static_restart_history
        or profile.basic_controls_only
        or state.mode != "colour"
        or not state.is_on
        or state.brightness_pct_known is False
        or not state.static_colour_observed
        or not state.segment_brightness_observed
        or state.segment_colors is None
        or state.segment_brightness is None
        or len(state.segment_colors) != profile.segment_count
        or len(state.segment_brightness) != profile.segment_count
        or not _zones(profile)
        or any(type(getattr(state, name)) is not bool for name in _zones(profile))
        or not any(getattr(state, name) for name in _zones(profile))
    ):
        return None
    # Do not let a generic palette inference authorize a recovered Kelvin intent.
    if not state.static_rgb_known and (
        state.segment_kelvin is None or any(intent is None for intent in state.segment_kelvin)
    ):
        return None
    intents = state.static_segment_kelvin(profile)
    if intents is None:
        return None
    return replace(state, segment_kelvin=intents, source_static_intents=None)


def _resident_selector(coordinator: GoveeBLECoordinator) -> tuple[str, str | int] | None:
    if coordinator._observed_color_mode is not coordinator.color_mode:
        return None
    if coordinator.color_mode is ParsedMode.MUSIC and coordinator.music_mode in coordinator.profile.music_modes:
        return "music", coordinator.music_mode
    if (
        coordinator.color_mode is ParsedMode.SCENE
        and coordinator.scene_code is not None
        and coordinator.profile.scene_codes is not None
        and coordinator.scene_code in coordinator.profile.scene_codes
    ):
        return "scene", coordinator.scene_code
    return None


def _fields(profile: ModelProfile) -> tuple[str, ...]:
    return (
        "is_on", "brightness_pct", "color_mode", "segment_colors", "segment_brightness",
        *(f"boolean_{name}" for name in sorted(_zones(profile))),
    )


def retained_history_matches(coordinator: GoveeBLECoordinator, state: PriorControlState) -> bool:
    profile = coordinator.profile
    if (
        _validated_state(state, profile) is None
        or _resident_selector(coordinator) is None
        or not coordinator.identity_fields_confirmed(frozenset({"pact"}))
        or not same_control_profile(profile, coordinator._authorization_profile())
        or any(not coordinator.source_field_fresh(field) for field in _fields(profile))
        or coordinator.control_state_uncertain(*_fields(profile), "music_mode", "scene_code")
    ):
        return False
    current = coordinator.capture_effect_control_state()
    return (
        current.is_on == state.is_on
        and current.brightness_pct_known is not False
        and current.brightness_pct == state.brightness_pct
        and current.segment_brightness_observed
        and current.segment_colors == state.segment_colors
        and current.segment_brightness == state.segment_brightness
        and all(getattr(current, name) == getattr(state, name) for name in _zones(profile))
    )


async def _async_fresh_match(coordinator: GoveeBLECoordinator, state: PriorControlState) -> bool:
    fields = _fields(coordinator.profile)
    revisions = {field: coordinator._field_revisions.get(field, 0) for field in fields}
    profile = coordinator.profile
    refreshed = await coordinator.refresh_state(
        RefreshRequest(
            refresh_all=True,
            query_segments=True,
            query_native_settings=STATIC_RECOVERY_SETTINGS,
            required_domains=_READ_DOMAINS,
        )
    )
    return (
        refreshed is True
        and same_control_profile(profile, coordinator.profile)
        and all(coordinator._field_revisions.get(field, 0) > revisions[field] for field in fields)
        and retained_history_matches(coordinator, state)
    )


def _shutdown_record(coordinator: GoveeBLECoordinator) -> dict[str, Any]:
    state = coordinator._pre_mode_snapshot
    selector = _resident_selector(coordinator)
    if (
        state is None
        or selector is None
        or coordinator._mode_transition is not None
        or coordinator._incomplete_static_exit is not None
        or coordinator._static_history_invalidated
        or coordinator._pre_mode_profile is None
        or not same_control_profile(coordinator._pre_mode_profile, coordinator.profile)
        or not coordinator.is_on
        or coordinator.control_state_uncertain(*_fields(coordinator.profile), "music_mode", "scene_code")
        or type(coordinator.pact_type) is not int
        or type(coordinator.pact_code) is not int
    ):
        return {}
    validated = _validated_state(state, coordinator.profile)
    if validated is None:
        return {}
    return {
        "model": coordinator.model,
        "pact": [coordinator.pact_type, coordinator.pact_code],
        "selector": list(selector),
        "state": validated.to_dict(),
    }


async def _async_install_record(coordinator: GoveeBLECoordinator, raw: dict[str, Any]) -> bool:
    if (
        set(raw) != {"model", "pact", "selector", "state"}
        or raw["model"] != coordinator.model
        or not isinstance(raw["pact"], list)
        or len(raw["pact"]) != 2
        or any(type(value) is not int for value in raw["pact"])
        or raw["pact"] != [coordinator.pact_type, coordinator.pact_code]
        or not isinstance(raw["selector"], list)
        or len(raw["selector"]) != 2
        or not isinstance(raw["state"], dict)
    ):
        return False
    state = _validated_state(PriorControlState.from_dict(raw["state"]), coordinator.profile)
    if state is None:
        return False
    async with async_control_intent(coordinator, ControlIntent.BACKGROUND):
        if (
            coordinator._pre_mode_snapshot is not None
            or coordinator._incomplete_static_exit is not None
            or coordinator._static_history_invalidated
            or not await _async_fresh_match(coordinator, state)
        ):
            return False
        selector = _resident_selector(coordinator)
        if (
            selector is None
            or list(selector) != raw["selector"]
            or raw["pact"] != [coordinator.pact_type, coordinator.pact_code]
            or coordinator._pre_mode_snapshot is not None
            or coordinator._incomplete_static_exit is not None
            or coordinator._static_history_invalidated
            or coordinator._prepare_static_colour(state) is None
        ):
            return False
        coordinator._pre_mode_snapshot = state
        coordinator._pre_mode_profile = coordinator.profile
        coordinator._pre_mode_needs_qualification = False
        coordinator._restart_restored_snapshot = state
        return True


async def async_recheck_restart_history(coordinator: GoveeBLECoordinator) -> None:
    """A later control must freshly requalify the imported history again."""
    state = coordinator._restart_restored_snapshot
    if state is None or coordinator._pre_mode_snapshot is not state:
        return
    try:
        matched = await _async_fresh_match(coordinator, state)
    except (BleakError, HomeAssistantError, TimeoutError, ValueError):
        matched = False
    if not matched and coordinator._pre_mode_snapshot is state:
        coordinator._discard_static_baseline()


async def async_setup_restart_history(
    hass: HomeAssistant, entry: GoveeBLEConfigEntry, coordinator: GoveeBLECoordinator
) -> None:
    store = _store(hass, entry.entry_id)
    try:
        raw = await store.async_load()
        if raw:
            # Consume before admission: an old record must not become a fallback
            # after an unrelated later crash or failed recovery.
            await store.async_save({})
            installed = isinstance(raw, dict) and await _async_install_record(coordinator, raw)
            _LOGGER.debug("Static restart history %s model=%s", "qualified" if installed else "rejected", coordinator.model)
    except (BleakError, EffectStorageError, HomeAssistantError, OSError, TypeError, ValueError, TimeoutError):
        _LOGGER.warning("Unable to qualify static restart history model=%s", coordinator.model)

    async def save_on_stop(_event: Event) -> None:
        try:
            await store.async_save(_shutdown_record(coordinator))
        except (EffectStorageError, HomeAssistantError, OSError, TypeError, ValueError):
            _LOGGER.warning("Unable to save static restart history model=%s", coordinator.model)

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, save_on_stop))


async def async_remove_restart_history(hass: HomeAssistant, entry_id: str) -> None:
    try:
        await _store(hass, entry_id).async_remove()
    except (HomeAssistantError, OSError, ValueError):
        _LOGGER.warning("Unable to remove static restart history")
