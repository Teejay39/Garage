"""Einrichtung und Optionen für Garage."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TimeSelector,
)

from .const import (
    CONF_LANGUAGE,
    CONF_LEAD_DAYS,
    CONF_LEAD_KM,
    CONF_NOTIFY,
    CONF_OVERDUE_REPEAT,
    CONF_REMINDER_TIME,
    CONF_SUMMER_FROM,
    CONF_WINTER_FROM,
    DEFAULT_LANGUAGE,
    DEFAULT_LEAD_DAYS,
    DEFAULT_LEAD_KM,
    DEFAULT_OVERDUE_REPEAT,
    DEFAULT_REMINDER_TIME,
    DEFAULT_SUMMER_FROM,
    DEFAULT_WINTER_FROM,
    DOMAIN,
)
from .i18n import resolve_language
from .logic import valid_md

NO_SERVICE = "none"
HIDDEN_NOTIFY = {"send_message", "persistent_notification"}


def _number(minimum: int, maximum: int, step: int = 1) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=minimum, max=maximum, step=step, mode=NumberSelectorMode.BOX)
    )


class GarageConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Garage", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GarageOptionsFlow()


class GarageOptionsFlow(OptionsFlow):
    """Schritt 1: Einstellungen. Schritt 2: Benachrichtigungsdienste der Personen."""

    def __init__(self) -> None:
        self._options: dict = {}

    async def async_step_init(self, user_input=None):
        opts = self.config_entry.options
        errors: dict[str, str] = {}

        if user_input is not None:
            for key in (CONF_WINTER_FROM, CONF_SUMMER_FROM):
                if not valid_md(user_input.get(key)):
                    errors[key] = "invalid_day"
            if not errors:
                self._options = {
                    **user_input,
                    CONF_LEAD_DAYS: int(user_input[CONF_LEAD_DAYS]),
                    CONF_LEAD_KM: int(user_input[CONF_LEAD_KM]),
                    CONF_OVERDUE_REPEAT: int(user_input[CONF_OVERDUE_REPEAT]),
                    CONF_WINTER_FROM: user_input[CONF_WINTER_FROM].strip(),
                    CONF_SUMMER_FROM: user_input[CONF_SUMMER_FROM].strip(),
                }
                return await self.async_step_notify()

        defaults = user_input or opts
        schema = vol.Schema(
            {
                vol.Required(CONF_LANGUAGE, default=defaults.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)): SelectSelector(
                    SelectSelectorConfig(
                        options=["auto", "de", "en"],
                        mode=SelectSelectorMode.DROPDOWN,
                        translation_key="language",
                    )
                ),
                vol.Required(CONF_LEAD_DAYS, default=defaults.get(CONF_LEAD_DAYS, DEFAULT_LEAD_DAYS)): _number(1, 365),
                vol.Required(CONF_LEAD_KM, default=defaults.get(CONF_LEAD_KM, DEFAULT_LEAD_KM)): _number(0, 20000, 100),
                vol.Required(
                    CONF_REMINDER_TIME, default=defaults.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME)
                ): TimeSelector(),
                vol.Required(
                    CONF_OVERDUE_REPEAT, default=defaults.get(CONF_OVERDUE_REPEAT, DEFAULT_OVERDUE_REPEAT)
                ): _number(0, 90),
                vol.Required(CONF_WINTER_FROM, default=defaults.get(CONF_WINTER_FROM, DEFAULT_WINTER_FROM)): TextSelector(),
                vol.Required(CONF_SUMMER_FROM, default=defaults.get(CONF_SUMMER_FROM, DEFAULT_SUMMER_FROM)): TextSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)

    def _notify_service_options(self) -> list[dict[str, str]]:
        names = list(self.hass.services.async_services_for_domain("notify"))
        names = sorted(
            (n for n in names if n not in HIDDEN_NOTIFY),
            key=lambda n: (not n.startswith("mobile_app_"), n),  # Handys zuerst
        )
        none_label = (
            "Keine Benachrichtigung"
            if resolve_language(self.hass, self._options.get(CONF_LANGUAGE, "auto")) == "de"
            else "No notification"
        )
        return [{"value": NO_SERVICE, "label": none_label}] + [
            {"value": f"notify.{n}", "label": f"notify.{n}"} for n in names
        ]

    async def async_step_notify(self, user_input=None):
        persons = [s.entity_id for s in self.hass.states.async_all("person")]
        suffix = (
            "Benachrichtigungsdienst"
            if resolve_language(self.hass, self._options.get(CONF_LANGUAGE, "auto")) == "de"
            else "notification service"
        )
        labels: dict[str, str] = {}  # Feldbeschriftung -> entity_id
        for entity_id in persons:
            state = self.hass.states.get(entity_id)
            name = state.name if state else entity_id
            label = f"{name} – {suffix}"
            if label in labels:
                label = f"{name} ({entity_id}) – {suffix}"
            labels[label] = entity_id

        known: dict[str, str] = dict(self.config_entry.options.get(CONF_NOTIFY, {}))

        if user_input is not None:
            notify = dict(known)
            for label, entity_id in labels.items():
                value = (user_input.get(label) or "").strip()
                if value and value != NO_SERVICE:
                    notify[entity_id] = value
                else:
                    notify.pop(entity_id, None)
            return self.async_create_entry(data={**self._options, CONF_NOTIFY: notify})

        selector = SelectSelector(
            SelectSelectorConfig(
                options=self._notify_service_options(), custom_value=True, mode=SelectSelectorMode.DROPDOWN
            )
        )
        schema = vol.Schema(
            {
                vol.Optional(label, description={"suggested_value": known.get(entity_id, NO_SERVICE)}): selector
                for label, entity_id in labels.items()
            }
        )
        return self.async_show_form(step_id="notify", data_schema=schema)
