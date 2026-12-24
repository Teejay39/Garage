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
CONF_TIRE_MAX_AGE = "tire_max_age_years"
CONF_SORT_DUE = "sort_by_due"
CONF_CARD_DESIGN = "card_design"
CONF_SHOW_FUEL = "show_fuel"
CONF_RECEIPT_AI = "receipt_ai_entity"  # AI-Task-Entität für Beleg-Bilder; leer = aus

DEFAULT_LANGUAGE = "auto"
DEFAULT_LEAD_DAYS = 30
DEFAULT_LEAD_KM = 1000
DEFAULT_REMINDER_TIME = "09:00:00"
DEFAULT_OVERDUE_REPEAT = 7
DEFAULT_WINTER_FROM = "10-15"  # ab hier gelten Winterreifen (Monat-Tag)
DEFAULT_SUMMER_FROM = "04-15"  # ab hier gelten Sommerreifen
DEFAULT_SHOW_FUEL = True  # Karte: Tankbuch zeigen; aus = Tankbuch überall ausgeblendet
DEFAULT_SORT_DUE = True  # Karte: Nächstes zuerst; aus = feste Reihenfolge
CARD_DESIGNS = ("classic", "modern")  # Aussehen der Karte; Standard bleibt das bisherige
DEFAULT_CARD_DESIGN = "classic"
DEFAULT_TIRE_MAX_AGE = 6  # Jahre; Reifenhersteller empfehlen, ab etwa 6 Jahren zu prüfen und spätestens nach 10 zu tauschen

TIRE_AGE_LEAD_DAYS = 90  # so früh vor dem Höchstalter wird gewarnt (man muss neue Reifen kaufen)
TIRE_LEAD_DAYS = 14  # so früh vor dem Wechseltermin wird erinnert
INSURANCE_WARN_RATIO = 0.9  # ab 90 % der Jahreslaufleistung wird gewarnt
DEFAULT_CANCEL_MD = "11-30"  # typischer Stichtag für den Versicherungswechsel

STORAGE_VERSION = 1
SIGNAL_UPDATED = f"{DOMAIN}_updated"
EVENT_REMINDER = f"{DOMAIN}_reminder"

PLATFORMS = ["sensor", "binary_sensor"]

FRONTEND_VERSION = "0.14.1"
CARD_URL = "/garage_static/garage-card.js"
# Unter /api/, weil der Service Worker von Home Assistant dort nie etwas zwischenspeichert
LOADER_URL = "/api/garage/card.js"
TEXTS_URL = "/garage_static/translations"
