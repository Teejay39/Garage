"""Einrichtung und Einstellungen von Garage. Fahrzeuge werden in der Karte angelegt."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .const import (
    CARD_DESIGNS,
    CONF_CARD_DESIGN,
    CONF_LANGUAGE,
    CONF_LEAD_DAYS,
    CONF_LEAD_KM,
    CONF_NOTIFY,
    CONF_OVERDUE_REPEAT,
    CONF_RECEIPT_AI,
    CONF_REMINDER_TIME,
    CONF_SHOW_FUEL,
    CONF_SORT_DUE,
    CONF_SUMMER_FROM,
    CONF_TIRE_MAX_AGE,
    CONF_WINTER_FROM,
    DEFAULT_CARD_DESIGN,
    DEFAULT_LANGUAGE,
    DEFAULT_LEAD_DAYS,
    DEFAULT_LEAD_KM,
    DEFAULT_OVERDUE_REPEAT,
    DEFAULT_REMINDER_TIME,
    DEFAULT_SHOW_FUEL,
    DEFAULT_SORT_DUE,
    DEFAULT_SUMMER_FROM,
    DEFAULT_TIRE_MAX_AGE,
    DEFAULT_WINTER_FROM,
    DOMAIN,
)
from .i18n import resolve_language
from .logic import parse_md, valid_md

HIDDEN_NOTIFY = {"send_message", "persistent_notification"}
MONTHS = [f"{month:02d}" for month in range(1, 13)]
# Home Assistant hat kein Feld für einen Tag ohne Jahr, deshalb je ein Feld für Monat und Tag
SEASONS = ((CONF_WINTER_FROM, DEFAULT_WINTER_FROM), (CONF_SUMMER_FROM, DEFAULT_SUMMER_FROM))


def _number(minimum: int, maximum: int) -> NumberSelector:
    return NumberSelector(NumberSelectorConfig(min=minimum, max=maximum, step=1, mode=NumberSelectorMode.BOX))


def _select(options: list[str], translation_key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, translation_key=translation_key)
    )


def _general_schema(options: dict) -> vol.Schema:
    """Sprache und Design: dieselben Felder bei der Einrichtung und unter „Allgemein“."""
    return vol.Schema(
        {
            vol.Required(CONF_LANGUAGE, default=options.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)): _select(
                ["auto", "de", "en"], "language"
            ),
            vol.Required(CONF_CARD_DESIGN, default=options.get(CONF_CARD_DESIGN, DEFAULT_CARD_DESIGN)): _select(
                list(CARD_DESIGNS), "card_design"
            ),
        }
    )


class GarageConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Garage", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=_general_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GarageOptionsFlow()


class GarageOptionsFlow(OptionsFlow):
    """Menü mit Kategorien: erst Allgemein und Benachrichtigungen (wie bei allen Integrationen), dann das Eigene."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["general", "notifications", "tires", "fuel", "finish"])

    async def _save(self, changes: dict):
        """Sofort speichern und zurück ins Menü. Nur die Werte dieser Kategorie ändern sich, alle anderen bleiben."""
        self.hass.config_entries.async_update_entry(
            self.config_entry, options={**self.config_entry.options, **changes}
        )
        return await self.async_step_init()

    async def async_step_finish(self, user_input=None):
        """Dialog schließen. Gespeichert ist schon alles, auch wenn man ihn stattdessen mit dem X schließt."""
        return self.async_create_entry(data=dict(self.config_entry.options))

    async def async_step_general(self, user_input=None):
        if user_input is not None:
            return await self._save(user_input)
        opts = self.config_entry.options
        schema = _general_schema(opts).extend(
            {vol.Required(CONF_SORT_DUE, default=opts.get(CONF_SORT_DUE, DEFAULT_SORT_DUE)): BooleanSelector()}
        )
        return self.async_show_form(step_id="general", data_schema=schema)

    def _notify_service_options(self) -> list[str]:
        names = sorted(
            (n for n in self.hass.services.async_services_for_domain("notify") if n not in HIDDEN_NOTIFY),
            key=lambda n: (not n.startswith("mobile_app_"), n),  # Handys zuerst
        )
        return [f"notify.{n}" for n in names]

    def _phone_fields(self) -> dict[str, str]:
        """Feldbeschriftung -> Person."""
        german = resolve_language(self.hass, self.config_entry.options.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)) == "de"
        labels: dict[str, str] = {}
        for state in self.hass.states.async_all("person"):
            label = f"Handy von {state.name}" if german else f"Phone of {state.name}"
            if label in labels:  # doppelte Namen unterscheidbar halten
                label = f"{label} ({state.entity_id})"
            labels[label] = state.entity_id
        return labels

    async def async_step_notifications(self, user_input=None):
        opts = self.config_entry.options
        phones = self._phone_fields()
        known: dict[str, str] = dict(opts.get(CONF_NOTIFY, {}))

        if user_input is not None:
            changes = {key: value for key, value in user_input.items() if key not in phones}
            for label, entity_id in phones.items():
                value = (user_input.get(label) or "").strip()
                if value:
                    known[entity_id] = value if value.startswith("notify.") else f"notify.{value}"
                else:
                    known.pop(entity_id, None)
            for key in (CONF_LEAD_DAYS, CONF_LEAD_KM, CONF_OVERDUE_REPEAT):
                changes[key] = int(changes[key])
            return await self._save({**changes, CONF_NOTIFY: known})

        service = SelectSelector(
            SelectSelectorConfig(
                options=self._notify_service_options(), custom_value=True, mode=SelectSelectorMode.DROPDOWN
            )
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_REMINDER_TIME, default=opts.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME)
                ): TimeSelector(),
                vol.Required(CONF_LEAD_DAYS, default=opts.get(CONF_LEAD_DAYS, DEFAULT_LEAD_DAYS)): _number(1, 365),
                vol.Required(CONF_LEAD_KM, default=opts.get(CONF_LEAD_KM, DEFAULT_LEAD_KM)): _number(0, 20000),
                vol.Required(
                    CONF_OVERDUE_REPEAT, default=opts.get(CONF_OVERDUE_REPEAT, DEFAULT_OVERDUE_REPEAT)
                ): _number(0, 90),
                **{
                    vol.Optional(label, description={"suggested_value": known.get(entity_id)}): service
                    for label, entity_id in phones.items()
                },
            }
        )
        return self.async_show_form(step_id="notifications", data_schema=schema)

    async def async_step_tires(self, user_input=None):
        opts = self.config_entry.options
        errors: dict[str, str] = {}
        if user_input is not None:
            changes: dict = {CONF_TIRE_MAX_AGE: int(user_input[CONF_TIRE_MAX_AGE])}
            for key, _default in SEASONS:
                value = f"{user_input[f'{key}_month']}-{int(user_input[f'{key}_day']):02d}"
                if not valid_md(value):  # z. B. 31. April
                    errors[f"{key}_day"] = "invalid_day"
                changes[key] = value
            if not errors:
                return await self._save(changes)

        fields: dict = {}
        for key, default in SEASONS:
            month, day = parse_md(opts.get(key, default), default)
            fields[vol.Required(f"{key}_month", default=f"{month:02d}")] = _select(MONTHS, "month")
            fields[vol.Required(f"{key}_day", default=day)] = _number(1, 31)
        fields[vol.Required(CONF_TIRE_MAX_AGE, default=opts.get(CONF_TIRE_MAX_AGE, DEFAULT_TIRE_MAX_AGE))] = _number(1, 15)
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), user_input)
        return self.async_show_form(step_id="tires", data_schema=schema, errors=errors)

    async def async_step_fuel(self, user_input=None):
        if user_input is not None:
            return await self._save(
                {CONF_SHOW_FUEL: user_input[CONF_SHOW_FUEL], CONF_RECEIPT_AI: user_input.get(CONF_RECEIPT_AI) or ""}
            )
        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_SHOW_FUEL, default=opts.get(CONF_SHOW_FUEL, DEFAULT_SHOW_FUEL)): BooleanSelector(),
                vol.Optional(
                    CONF_RECEIPT_AI, description={"suggested_value": opts.get(CONF_RECEIPT_AI) or None}
                ): EntitySelector(EntitySelectorConfig(domain="ai_task")),
            }
        )
        return self.async_show_form(step_id="fuel", data_schema=schema)
