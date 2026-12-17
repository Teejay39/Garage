"""Konstanten für Garage."""

DOMAIN = "garage"

CONF_LANGUAGE = "language"
CONF_LEAD_DAYS = "lead_days"
CONF_LEAD_KM = "lead_km"
CONF_REMINDER_TIME = "reminder_time"
CONF_OVERDUE_REPEAT = "overdue_repeat_days"
CONF_WINTER_FROM = "winter_from"
CONF_SUMMER_FROM = "summer_from"
CONF_NOTIFY = "notify_targets"

DEFAULT_LANGUAGE = "auto"
DEFAULT_LEAD_DAYS = 30
DEFAULT_LEAD_KM = 1000
DEFAULT_REMINDER_TIME = "09:00:00"
DEFAULT_OVERDUE_REPEAT = 7
DEFAULT_WINTER_FROM = "10-15"  # ab hier gelten Winterreifen (Monat-Tag)
DEFAULT_SUMMER_FROM = "04-15"  # ab hier gelten Sommerreifen

TIRE_LEAD_DAYS = 14  # so früh vor dem Wechseltermin wird erinnert
INSURANCE_WARN_RATIO = 0.9  # ab 90 % der Jahreslaufleistung wird gewarnt
DEFAULT_CANCEL_MD = "11-30"  # typischer Stichtag für den Versicherungswechsel

STORAGE_VERSION = 1
SIGNAL_UPDATED = f"{DOMAIN}_updated"
EVENT_REMINDER = f"{DOMAIN}_reminder"

PLATFORMS = ["sensor", "binary_sensor"]

FRONTEND_VERSION = "0.2.0"
CARD_URL = "/garage_static/garage-card.js"
TEXTS_URL = "/garage_static/translations"
