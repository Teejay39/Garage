/* Garage – Dashboard-Karte für Home Assistant (ohne externe Abhängigkeiten) */

/* Kommt aus der Adresse, unter der die Karte geladen wurde (?v=<Version>-<Hash>), damit erkennt die Karte, dass der Browser
   eine alte Version geladen hat. Der Wert im Notfall muss zu FRONTEND_VERSION in const.py passen (ein Test prüft das). */
const CARD_VERSION = (() => {
  try { return new URL(import.meta.url).searchParams.get("v").split("-")[0]; } catch (e) { return "0.13.0"; }
})();

/* ===================== Automatisch neu laden nach einem Update =====================
   Eine offene Seite (z. B. Wandtablet) behält sonst die alte Karte. Nach jeder (Wieder-)Verbindung wird die Version
   der Integration abgefragt; ist sie neuer, lädt die Seite einmal neu, sobald es niemanden stört. */
const RELOAD_KEY = "garage-reloaded-for";
const liveCards = new Set(); // Karten, die gerade auf der Seite sind
let watchedConnection = null;
let versionTimer = null;
let reloadTimer = null;
let lastInput = 0;
for (const ev of ["pointerdown", "keydown"]) window.addEventListener(ev, () => { lastInput = Date.now(); }, { capture: true, passive: true });

const isNewer = (a, b) => {
  const [x, y] = [a, b].map((v) => String(v || "").split(".").map((n) => parseInt(n, 10) || 0));
  for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0);
  return false;
};
/* Schon einmal für diese Version neu geladen? Ohne Speicher lieber nie automatisch, sonst droht eine Endlosschleife */
const reloadTried = (version) => {
  try { return sessionStorage.getItem(RELOAD_KEY) === version; } catch (e) { return true; }
};
/* Nicht mitten in einer Eingabe, einem offenen Dialog oder beim Bearbeiten des Dashboards */
const reloadDisturbs = () => {
  if (![...liveCards].some((c) => c.isConnected)) return true; // andere Seite, z. B. Einstellungen
  if (Date.now() - lastInput < 10000) return true;
  if (new URLSearchParams(location.search).has("edit") || history.state?.dialog) return true;
  let el = document.activeElement;
  while (el?.shadowRoot?.activeElement) el = el.shadowRoot.activeElement;
  if (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) && el.type !== "checkbox") return true;
  return [...liveCards].some((c) => c.hasUnsavedInput?.());
};
const reloadWhenIdle = (version) => {
  clearTimeout(reloadTimer);
  if (reloadTried(version)) return;
  if (reloadDisturbs()) { reloadTimer = setTimeout(() => reloadWhenIdle(version), 3000); return; }
  try { sessionStorage.setItem(RELOAD_KEY, version); } catch (e) { return; }
  location.reload();
};
/* Startet Home Assistant noch, kennt es den Befehl noch nicht: dann etwas später noch einmal fragen */
const checkVersion = async (connection, tries = 60) => {
  clearTimeout(versionTimer);
  try {
    const { version } = await connection.sendMessagePromise({ type: "garage/version" });
    if (isNewer(version, CARD_VERSION)) reloadWhenIdle(version);
  } catch (e) {
    if (tries > 0) versionTimer = setTimeout(() => checkVersion(connection, tries - 1), 5000);
  }
};
const watchVersion = (connection) => {
  if (!connection || watchedConnection === connection) return;
  watchedConnection = connection;
  connection.addEventListener("ready", () => checkVersion(connection));
  checkVersion(connection);
};

/* ===================== Abo auf die Daten =====================
   Nach einem Neustart von Home Assistant ist das alte Abo auf dem Server weg, und die automatische Erneuerung der
   Bibliothek schlägt fehl, solange die Integration noch nicht läuft. Darum verwalten wir das Abo selbst: bei jedem
   "ready" der Verbindung neu abonnieren, und bei einem Fehler alle 5 s wiederholen, bis es klappt. */
const subscribeGarage = (connection, onData) => {
  let unsub = null;
  let timer = null;
  let stopped = false;
  let attempt = 0;
  const start = async () => {
    clearTimeout(timer);
    const current = ++attempt;
    try {
      const u = await connection.subscribeMessage(onData, { type: "garage/subscribe" }, { resubscribe: false });
      if (stopped || current !== attempt) u();
      else unsub = u;
    } catch (e) {
      if (!stopped && current === attempt) timer = setTimeout(start, 5000);
    }
  };
  const again = () => { unsub = null; start(); }; // das alte Abo gibt es auf dem Server nicht mehr
  connection.addEventListener("ready", again);
  start();
  return () => {
    stopped = true;
    clearTimeout(timer);
    connection.removeEventListener("ready", again);
    if (unsub) { try { unsub(); } catch (e) { /* Verbindung weg */ } }
  };
};

/* ===================== Texte =====================
   Die Texte liegen in translations/<sprache>.json (de.json, en.json, ...). */
const TEXTS_URL = "/garage_static/translations";
const TR = {};
const TR_LOADING = {};
/* Netzwerkfehler und Serverfehler (z. B. beim Neustart von Home Assistant) werden alle 5 s wiederholt; fehlt die Datei (404),
   gibt es die Sprache nicht. */
const fetchTexts = async (lang, tries = 24) => {
  try {
    const r = await fetch(`${TEXTS_URL}/${encodeURIComponent(lang)}.json`, { cache: "no-cache" });
    if (r.ok) return await r.json();
    if (r.status < 500) return null;
  } catch (e) { /* Verbindung weg */ }
  if (tries <= 0) return null;
  await new Promise((resolve) => setTimeout(resolve, 5000));
  return fetchTexts(lang, tries - 1);
};
const loadTexts = (lang) => {
  if (!(lang in TR_LOADING)) {
    TR_LOADING[lang] = fetchTexts(lang)
      .catch(() => null)
      .then((d) => { TR[lang] = d && typeof d === "object" ? d : null; });
  }
  return TR_LOADING[lang];
};
const loadLanguage = async (lang) => {
  await loadTexts("en");
  if (lang !== "en") {
    await loadTexts(lang);
    if (!TR[lang] && lang.includes("-")) await loadTexts(lang.split("-")[0]);
  }
};
const usableLang = (lang) => (TR[lang] ? lang : TR[lang.split("-")[0]] ? lang.split("-")[0] : "en");
const pickLang = (setting, hass) =>
  setting && setting !== "auto"
    ? String(setting).toLowerCase()
    : String(hass?.locale?.language || hass?.language || "en").toLowerCase();
const tr = (lang, key, params = {}) => {
  if (!TR.en) return "";
  const l = usableLang(lang);
  let s = TR[l]?.[key] ?? TR.en[key] ?? key;
  for (const [k, v] of Object.entries(params)) s = s.replaceAll(`{${k}}`, v);
  return s;
};

const h = (tag, props = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el) el[k] = v;
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
  return el;
};

/* ===================== Datum-Helfer ===================== */
const parseDay = (s) => {
  const [y, m, d] = String(s).slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
};
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const todayStr = () => ymd(new Date());
const addMonthsStr = (s, months) => {
  const d = parseDay(s);
  const idx = d.getMonth() + months;
  const y = d.getFullYear() + Math.floor(idx / 12);
  const m = ((idx % 12) + 12) % 12;
  const last = new Date(y, m + 1, 0).getDate();
  return ymd(new Date(y, m, Math.min(d.getDate(), last)));
};
const pad2 = (n) => String(n).padStart(2, "0");
/* Auswahl für einen Tag im Jahr (Monat + Tag), Wert "MM-TT" */
const dayPicker = (value, onChange, lang, labels) => {
  let [m, d] = /^\d{1,2}-\d{1,2}$/.test(String(value || "")) ? String(value).split("-").map(Number) : [1, 1];
  const monthName = (i) => { try { return new Date(2024, i, 1).toLocaleString(lang, { month: "short" }); } catch (e) { return String(i + 1); } };
  const mSel = h("select", { "aria-label": labels.month }, Array.from({ length: 12 }, (_, i) => h("option", { value: String(i + 1), text: monthName(i), selected: i + 1 === m })));
  const dSel = h("select", { "aria-label": labels.day });
  const fillDays = () => {
    const n = new Date(2024, m, 0).getDate();
    if (d > n) d = n;
    dSel.replaceChildren(...Array.from({ length: n }, (_, i) => h("option", { value: String(i + 1), text: String(i + 1), selected: i + 1 === d })));
  };
  const emit = () => onChange(`${pad2(m)}-${pad2(d)}`);
  mSel.addEventListener("change", () => { m = Number(mSel.value); fillDays(); emit(); });
  dSel.addEventListener("change", () => { d = Number(dSel.value); emit(); });
  fillDays();
  return h("div", { class: "md" }, mSel, dSel);
};
/* Auswahl für einen Monat im Jahr, Wert "JJJJ-MM" oder "" (leer) */
const monthPicker = (value, onChange, lang, labels, range) => {
  const now = new Date().getFullYear();
  const match = /^(\d{4})-(\d{1,2})/.exec(String(value || ""));
  let y = match ? Number(match[1]) : 0;
  let m = match ? Number(match[2]) : 0;
  const monthName = (i) => { try { return new Date(2024, i, 1).toLocaleString(lang, { month: "long" }); } catch (e) { return String(i + 1); } };
  const mSel = h("select", { "aria-label": labels.month });
  const ySel = h("select", { "aria-label": labels.year });
  const fill = () => {
    mSel.replaceChildren(h("option", { value: "", text: "–", selected: !m }), ...Array.from({ length: 12 }, (_, i) => h("option", { value: String(i + 1), text: monthName(i), selected: i + 1 === m })));
    // Standard: nächstes Jahr bis in 8 Jahren (Fälligkeiten). Mit range {from, to}: z. B. Herstellung, neuestes Jahr zuerst
    const years = new Set(range ? Array.from({ length: range.to - range.from + 1 }, (_, i) => range.from + i) : Array.from({ length: 10 }, (_, i) => now - 1 + i));
    if (y) years.add(y);
    const list = [...years].sort((a, b) => (range ? b - a : a - b));
    ySel.replaceChildren(h("option", { value: "", text: "–", selected: !y }), ...list.map((v) => h("option", { value: String(v), text: String(v), selected: v === y })));
  };
  const emit = () => onChange(m && y ? `${y}-${pad2(m)}` : "");
  mSel.addEventListener("change", () => { m = Number(mSel.value) || 0; if (m && !y) { y = now; fill(); } emit(); });
  ySel.addEventListener("change", () => { y = Number(ySel.value) || 0; if (y && !m) { m = new Date().getMonth() + 1; fill(); } emit(); });
  fill();
  const box = h("div", { class: "two" }, mSel, ySel);
  box.setValue = (v) => {
    const t = /^(\d{4})-(\d{1,2})/.exec(String(v || ""));
    y = t ? Number(t[1]) : 0; m = t ? Number(t[2]) : 0; fill();
  };
  return box;
};
/* DOT-Nummer (Woche + Jahr, z. B. 2321) -> "JJJJ-MM" oder "" */
const dotToMonth = (code) => {
  const t = String(code || "").trim();
  if (!/^\d{4}$/.test(t)) return "";
  const week = Number(t.slice(0, 2));
  if (week < 1 || week > 53 || 2000 + Number(t.slice(2)) > new Date().getFullYear()) return "";
  return `${2000 + Number(t.slice(2))}-${pad2(Math.min(12, Math.max(1, Math.ceil((week * 12) / 52.18))))}`;
};
const SEVERITY = { overdue: 0, soon: 1, ok: 2, unset: 3 };
const FIXED_ORDER = { ins_start: 0, tuv: 1, service: 2, ins_km: 3, ins_change: 4, custom: 5, tires: 6, tire_age: 7 };
const CARD_DEFAULTS = { title: "", vehicle: "", show_add: true, design: "auto" };
const KIND_ICON = { tuv: "mdi:clipboard-check-outline", service: "mdi:wrench", ins_km: "mdi:shield-outline", ins_change: "mdi:shield-outline", ins_start: "mdi:shield-check-outline", tires: "mdi:tire", tire_age: "mdi:tire", custom: "mdi:bell-outline" };
const BADGE_DEFAULTS = { vehicle: "", icon: "mdi:car-wrench", show_next: true };

/* Foto verkleinern (lange Seite höchstens 1600 px, JPEG): Belege sind danach meist unter 500 KB */
const shrinkImage = async (file) => {
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const out = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
    return out || file;
  } catch (e) { return file; }
};

/* ===================== Stil ===================== */
const STYLE = `
  :host { display: block; }
  [hidden] { display: none !important; }
  ha-card { padding: 16px; box-sizing: border-box; }
  .head { display: flex; align-items: center; gap: 8px; margin: 0 0 12px; font-size: 1.1rem; font-weight: 500; color: var(--primary-text-color); }
  .head ha-icon { --mdc-icon-size: 22px; color: var(--secondary-text-color); }
  .head .sp { flex: 1; }
  .head .icon-btn { padding: 6px; }
  .head .icon-btn ha-icon { --mdc-icon-size: 22px; }
  .setrow { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0; }
  .hint { margin: -6px 0 10px; font-size: 0.75rem; color: var(--secondary-text-color); }
  .pers { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 0 0 8px; font-size: 0.9rem; color: var(--primary-text-color); }
  .pers select { flex: 0 1 55%; min-width: 0; min-height: 36px; padding: 6px 10px; border: 1px solid var(--divider-color); border-radius: 8px; background: var(--card-background-color, #fff); color: var(--primary-text-color); font: inherit; }
  .veh { padding: 14px 0; border-top: 1px solid var(--divider-color); }
  .veh:first-of-type { border-top: 0; padding-top: 0; }
  .cq { container-type: inline-size; }
  @container (min-width: 700px) {
    .body.multi { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; align-items: start; }
    .body.multi .veh { border: 1px solid var(--divider-color); border-radius: 12px; padding: 14px; }
    .body.multi .veh:first-of-type { padding-top: 14px; }
    .body.multi .veh.wide, .body.multi > .btn.add, .body.multi > .empty { grid-column: 1 / -1; }
    .body.multi > .btn.add { justify-self: start; }
  }
  .vtop { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
  .vname { font-size: 1rem; font-weight: 500; color: var(--primary-text-color); }
  .plate { font-size: 0.8rem; color: var(--secondary-text-color); white-space: nowrap; }
  .meta { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 12px; margin: 2px 0 12px; font-size: 0.85rem; color: var(--secondary-text-color); }
  .meta .sp { flex: 1; }
  .icon-btn { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border: 0; border-radius: 8px; background: transparent; color: var(--secondary-text-color); font: inherit; font-size: 0.8rem; cursor: pointer; }
  .icon-btn:hover, .icon-btn:focus-visible { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .icon-btn ha-icon { --mdc-icon-size: 18px; }
  .group { margin: 14px 0 4px; padding: 10px 12px 2px; border-radius: 12px; background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  .ghead { display: flex; align-items: center; gap: 6px; margin-bottom: 10px; font-size: 0.75rem; font-weight: 500; letter-spacing: 0.06em; text-transform: uppercase; color: var(--secondary-text-color); }
  .ghead ha-icon { --mdc-icon-size: 16px; }
  .item { display: block; width: 100%; margin: 0 0 10px; padding: 0; border: 0; background: none; font: inherit; text-align: left; color: inherit; cursor: pointer; }
  .item.ro { cursor: default; }
  .item:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 6px; }
  .line { display: flex; justify-content: space-between; gap: 12px; font-size: 0.9rem; margin-bottom: 4px; }
  .lbl { color: var(--primary-text-color); }
  .val { text-align: right; color: var(--secondary-text-color); }
  .ok .val { color: var(--success-color, #43a047); }
  .soon .val { color: var(--warning-color, #ffa600); }
  .overdue .val { color: var(--error-color, #db4437); }
  .bar { display: block; height: 6px; border-radius: 3px; background: var(--secondary-background-color); overflow: hidden; }
  .fill { display: block; height: 100%; border-radius: 3px; background: var(--disabled-text-color, #9e9e9e); }
  .ok .fill { background: var(--success-color, #43a047); }
  .soon .fill { background: var(--warning-color, #ffa600); }
  .overdue .fill { background: var(--error-color, #db4437); }
  .sub { display: block; margin-top: 3px; font-size: 0.78rem; color: var(--secondary-text-color); }
  .panel { margin: -2px 0 12px; padding: 10px 12px; border-radius: 8px; background: var(--secondary-background-color); font-size: 0.88rem; color: var(--primary-text-color); }
  .panel p { margin: 0 0 8px; }
  .panel .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 4px; }
  .fld { display: flex; flex-direction: column; gap: 3px; margin: 0 0 10px; font-size: 0.8rem; color: var(--secondary-text-color); }
  .fld input, .fld select { box-sizing: border-box; width: 100%; min-height: 36px; padding: 6px 10px; border: 1px solid var(--divider-color); border-radius: 8px; background: var(--card-background-color, #fff); color: var(--primary-text-color); font: inherit; font-size: 0.9rem; }
  .fld input:focus, .fld select:focus { outline: 2px solid var(--primary-color); outline-offset: 0; }
  .md { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 0 6px; }
  .two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 10px; }
  .chk { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; font-size: 0.9rem; color: var(--primary-text-color); cursor: pointer; }
  .chk input { width: 18px; height: 18px; margin: 0; accent-color: var(--primary-color); }
  .btn { padding: 7px 14px; border: 1px solid var(--divider-color); border-radius: 8px; background: transparent; color: var(--primary-text-color); font: inherit; font-size: 0.85rem; cursor: pointer; }
  .btn:hover, .btn:focus-visible { background: var(--secondary-background-color); }
  .btn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .btn.primary:hover { filter: brightness(1.08); }
  .btn.danger { color: var(--error-color, #db4437); border-color: var(--error-color, #db4437); }
  .kmform { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; margin: 0 0 12px; }
  .kmform .fld { margin: 0; flex: 1 1 140px; }
  .empty { margin: 4px 0 12px; color: var(--secondary-text-color); font-size: 0.9rem; }
  .add { margin-top: 4px; }
  details { margin: 0 0 8px; border: 1px solid var(--divider-color); border-radius: 8px; padding: 0 12px; }
  details[open] { padding-bottom: 4px; }
  summary { cursor: pointer; padding: 10px 0; font-size: 0.9rem; font-weight: 500; color: var(--primary-text-color); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
  .chip { display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px 4px 5px; border: 1px solid var(--divider-color); border-radius: 16px; background: transparent; color: var(--primary-text-color); font: inherit; font-size: 0.85rem; cursor: pointer; }
  .av { flex: none; box-sizing: border-box; width: 24px; height: 24px; border-radius: 50%; object-fit: cover; display: inline-flex; align-items: center; justify-content: center; background: var(--secondary-background-color); color: var(--primary-text-color); font-size: 0.75rem; font-weight: 500; text-transform: uppercase; }
  .chip[aria-pressed="true"] .av { box-shadow: 0 0 0 2px var(--text-primary-color, #fff); }
  .who { display: inline-flex; align-items: center; gap: 8px; min-width: 0; }
  .chip[aria-pressed="true"] { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  .custom { margin: 0 0 10px; padding: 10px; border: 1px solid var(--divider-color); border-radius: 8px; }
  .fuel .stats { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 0 0 10px; font-size: 0.85rem; color: var(--secondary-text-color); }
  .fuel .stats b { font-weight: 500; color: var(--primary-text-color); }
  .fuel .stop { margin: 0 0 8px; }
  .fuel .stop .line { margin-bottom: 0; }
  .fuel .stop .sub { margin-top: 1px; }
  .fuel > .btn { margin: 2px 0 10px; }
  .err { margin: 0 0 8px; color: var(--error-color, #db4437); font-size: 0.85rem; }
  .badge { --c: var(--success-color, #43a047); display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; padding: 10px 12px; border: 0; background: none; font: inherit; text-align: left; color: var(--primary-text-color); }
  button.badge { cursor: pointer; }
  .badge.soon { --c: var(--warning-color, #ffa600); }
  .badge.overdue { --c: var(--error-color, #db4437); }
  .badge .bubble { flex: none; display: inline-flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 50%; color: var(--c); background: color-mix(in srgb, var(--c) 20%, transparent); }
  .badge .bubble ha-icon { --mdc-icon-size: 20px; }
  .badge .txt { min-width: 0; }
  .badge .t1 { display: block; font-size: 0.95rem; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badge .t2 { display: block; font-size: 0.8rem; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 0 0 12px; }
  .ctable { margin: 0 0 12px; padding: 4px 10px; border-radius: 8px; background: var(--secondary-background-color); font-size: 0.85rem; }
  .crow { display: grid; grid-template-columns: minmax(0, 1.1fr) repeat(3, minmax(0, 1fr)); gap: 8px; padding: 5px 0; align-items: baseline; }
  .crow > span { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .crow .n, .chead > span:not(:first-child) { text-align: right; }
  .chead { font-size: 0.72rem; color: var(--secondary-text-color); }
  .crow .k { color: var(--secondary-text-color); }
  .crow .n { color: var(--primary-text-color); }
  .crow:last-child { border-top: 1px solid var(--divider-color); font-weight: 600; }
  .crow:last-child .k { color: var(--primary-text-color); }
  .stat { padding: 8px 10px; border-radius: 8px; background: var(--secondary-background-color); }
  .stat .k { display: block; font-size: 0.72rem; color: var(--secondary-text-color); }
  .stat .n { display: block; margin-top: 2px; font-size: 0.95rem; font-weight: 500; color: var(--primary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .hist { display: block; width: 100%; margin: 0; padding: 8px 0; border: 0; border-top: 1px solid var(--divider-color); background: none; font: inherit; text-align: left; color: inherit; }
  button.hist { cursor: pointer; }
  button.hist:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; border-radius: 6px; }
  .hist .val { color: var(--primary-text-color); white-space: nowrap; }
  .hhead { display: flex; align-items: center; gap: 8px; margin: 0 0 10px; }
  .hhead .sp { flex: 1; }
  .hhead .ghead { margin: 0; }
  .vc .vtop2 { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin: 0 0 12px; }
  .vc .vname { font-size: 1.25rem; font-weight: 600; }
  .vc .vtop2 .meta { display: block; margin: 2px 0 0; }
  .vc .vtop2 .meta span { display: block; }
  .pill { flex: none; padding: 4px 12px; border-radius: 16px; font-size: 0.8rem; font-weight: 500; white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 18%, transparent); }
  .pill.ok { --c: var(--success-color, #43a047); }
  .pill.soon { --c: var(--warning-color, #ffa600); }
  .pill.overdue { --c: var(--error-color, #db4437); }
  .vc .ghead.cap { margin: 14px 4px 8px; }
  .vc .item { --c: var(--disabled-text-color, #9e9e9e); box-sizing: border-box; display: flex; gap: 12px; margin: 0 0 10px; padding: 12px; border-radius: 12px; border-left: 4px solid var(--c); background: color-mix(in srgb, var(--primary-text-color) 5%, transparent); }
  .vc .item.ok { --c: var(--success-color, #43a047); }
  .vc .item.soon { --c: var(--warning-color, #ffa600); }
  .vc .item.overdue { --c: var(--error-color, #db4437); }
  .vc .item .ico { flex: none; width: 24px; padding-top: 1px; color: var(--secondary-text-color); }
  .vc .item .ico ha-icon { --mdc-icon-size: 22px; }
  .vc .item .ibody { flex: 1; min-width: 0; }
  .vc .group { padding: 10px 10px 6px; background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); }
  .vc .tsep { margin: 16px 0 0; padding-top: 14px; border-top: 1px solid var(--divider-color); }
  .vc .tsep .ghead { margin: 0 4px 10px; }
  .vc .panel { margin: -2px 0 10px; }
  .acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  .acts .icon-btn { flex: 1 1 auto; justify-content: center; padding: 10px 12px; border-radius: 20px; background: var(--secondary-background-color); font-size: 0.85rem; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
`;

/* ===================== Gemeinsame Auswertung ===================== */
class GarageBase extends HTMLElement {
  _lang() { return pickLang(this._cfg?.language && this._cfg.language !== "auto" ? this._cfg.language : this._langSetting, this._hass); }
  _t(key, params) { return tr(this._lang(), key, params); }
  _locale() {
    const l = usableLang(this._lang());
    const tag = l === "de" ? "de-DE" : l === "en" ? "en-GB" : l;
    try { return Intl.DateTimeFormat.supportedLocalesOf([tag])[0] || "en-GB"; } catch (e) { return "en-GB"; }
  }
  _fmtDate(iso) {
    try { return parseDay(iso).toLocaleDateString(this._locale(), { day: "2-digit", month: "2-digit", year: "numeric" }); } catch (e) { return String(iso); }
  }
  _fmtMonth(iso) {
    try { return parseDay(iso).toLocaleDateString(this._locale(), { month: "long", year: "numeric" }); } catch (e) { return String(iso); }
  }
  _fmtNum(n) { return Math.round(n).toLocaleString(this._locale()); }
  _km(n) { return `${this._fmtNum(n)} km`; }
  _dec(n, digits) { return Number(n).toLocaleString(this._locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }); }
  _fuelMoney(n, digits = 2) {
    const currency = this._data?.currency || this._hass?.config?.currency || "EUR";
    try { return Number(n).toLocaleString(this._locale(), { style: "currency", currency, minimumFractionDigits: digits, maximumFractionDigits: digits }); } catch (e) { return `${this._dec(n, digits)} ${currency}`; }
  }
  _costLabel(currency) {
    const cur = currency || this._data?.currency;
    let sym = cur || "";
    try { sym = (0).toLocaleString(this._locale(), { style: "currency", currency: cur }).replace(/[\d\s.,\u00a0]/g, "") || cur; } catch (e) { /* keine Währung */ }
    return sym ? this._t("cost_label", { currency: sym }) : this._t("cost");
  }
  _money(n, currency) {
    const cur = currency || this._data?.currency;
    try {
      if (cur) return Number(n).toLocaleString(this._locale(), { style: "currency", currency: cur });
    } catch (e) { /* unbekannte Währung */ }
    return `${Number(n).toLocaleString(this._locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${cur ? ` ${cur}` : ""}`;
  }

  _ensureTexts() {
    const lang = this._lang();
    if (this._loadingFor === lang) return;
    this._loadingFor = lang;
    loadLanguage(lang).then(() => {
      if (this._loadingFor !== lang) return;
      this._textsReady();
    });
  }
  _textsReady() { this._render(); }

  _ensureSubscribed() {
    if (this._unsub || !this._hass || !this.isConnected) return;
    this._unsub = subscribeGarage(this._hass.connection, (data) => this._onData(data));
  }
  connectedCallback() { liveCards.add(this); this._ensureSubscribed(); }
  disconnectedCallback() { liveCards.delete(this); if (this._unsub) { this._unsub(); this._unsub = null; } }
  /* Angefangene Eingabe: dann nicht automatisch neu laden (die Karte überschreibt es, die Mini-Anzeige hat keine) */
  hasUnsavedInput() { return false; }

  _vehicles() {
    const all = this._data?.vehicles || [];
    const want = String(this._cfg?.vehicle || "").trim().toLowerCase();
    if (!want) return all;
    return all.filter((v) => [v.id, v.name, v.plate].some((x) => String(x || "").toLowerCase() === want));
  }

  /* "5 Wochen" für Tageszahlen */
  _span(days) {
    if (days >= 90) return this._t("span_months", { n: Math.round(days / 30.44) });
    if (days >= 21) return this._t("span_weeks", { n: Math.round(days / 7) });
    return this._t("span_days", { n: days });
  }

  _dayText(days) {
    if (days < 0) return days === -1 ? this._t("late_yesterday") : this._t("late_span", { span: this._t("span_days", { n: -days }) });
    if (days === 0) return this._t("due_today");
    if (days === 1) return this._t("due_tomorrow");
    return this._t("in_span", { span: this._span(days) });
  }

  _kmText(item) {
    if (item.km_left == null) return "";
    if (item.km_left <= 0) return this._t("km_over", { km: this._km(-item.km_left) });
    if (item.forecast_days != null) return this._t("km_left_eta", { km: this._km(item.km_left), span: this._span(item.forecast_days) });
    return this._t("km_left", { km: this._km(item.km_left) });
  }

  _seasonName(season, item) {
    // Im Sommer können Allwetterreifen aufgezogen sein (item.summer_type)
    if (season === "summer" && item?.summer_type === "allseason") season = "allseason";
    return this._t(`season_${season === "winter" || season === "allseason" ? season : "summer"}`);
  }

  /* Beschriftung, Statustext und Zusatzzeile einer Fälligkeit */
  _itemInfo(item) {
    const kind = item.kind;
    let label = kind === "custom" ? item.name : kind === "tire_age" ? `${item.name}${item.mounted ? ` · ${this._t("tire_mounted")}` : ""}` : this._t(`kind_${kind}`);
    let main = "";
    let sub = "";
    if (item.status === "unset") {
      main = this._t("unset");
    } else if (kind === "tire_age") {
      main = this._dayText(item.days_left);
      const y = Math.floor(item.age_months / 12);
      const m = item.age_months % 12;
      const age = y ? (m ? this._t("age_ym", { y, m }) : this._t("age_y", { y })) : this._t("age_m", { m });
      sub = [item.size, this._t("tire_age_sub", { made: this._fmtMonth(item.made), age, due: this._fmtMonth(item.due_date) })].filter(Boolean).join(" · ");
    } else if (kind === "ins_start") {
      main = this._t("ins_start_main", { date: this._fmtDate(item.start_date) });
      sub = this._t("ins_start_sub") + (item.start_km != null ? ` ${this._t("ins_start_guess", { km: this._km(item.start_km) })}` : "");
      return { label, main, sub, pct: 100 };
    } else if (kind === "ins_km") {
      main = this._t("ins_used", { used: this._fmtNum(item.used), limit: this._fmtNum(item.limit) });
      const bits = [];
      if (item.status === "overdue") bits.push(this._t("ins_exceeded"));
      else if (item.projected != null) bits.push(this._t("ins_projected", { km: this._fmtNum(item.projected) }));
      if (item.exceed_date && item.status !== "overdue") bits.push(this._t("ins_exceed", { date: this._fmtDate(item.exceed_date) }));
      bits.push(this._t("ins_period", { date: this._fmtDate(item.end_date) }));
      sub = bits.join(" · ");
    } else if (kind === "tires") {
      label = this._t("tires_label", { season: this._seasonName(item.current, item) });
      if (item.days_left < 0) {
        main = this._t("tires_switch_now", { season: this._seasonName(item.target, item) });
      } else {
        main = this._t("tires_change_in", { when: this._dayText(item.days_left) });
        const from = this._t("tires_from", { season: this._seasonName(item.target, item), date: this._fmtDate(item.due_date) });
        sub = from.charAt(0).toUpperCase() + from.slice(1);
      }
    } else {
      const parts = [];
      const dateFirst = item.basis !== "km";
      const dayPart = item.days_left != null ? (kind === "tuv" && item.days_left === 0 ? this._t("tuv_last_day") : this._dayText(item.days_left)) : "";
      const kmPart = this._kmText(item);
      if (dateFirst) parts.push(dayPart, kmPart); else parts.push(kmPart, dayPart);
      main = parts.filter(Boolean)[0] || "";
      const rest = parts.filter(Boolean).slice(1);
      const targets = [];
      if (item.due_date) targets.push(kind === "tuv" ? this._fmtMonth(item.due_date) : this._fmtDate(item.due_date));
      if (item.due_km != null) targets.push(this._km(item.due_km));
      sub = [...rest.map((x) => x), targets.length ? this._t(kind === "ins_change" ? "target_change" : "target", { value: targets.join(" / ") }) : ""].filter(Boolean).join(" · ");
    }
    // Alle Balken füllen sich, je näher die Fälligkeit rückt (voll = fällig oder überfällig, dann rot).
    // Laufleistung: Gefahrenes (passt zum Text "x von y km"); sonst der schon vergangene Teil der Zeit bzw. Strecke.
    const fill = 1 - (item.fraction ?? 1);
    const pct = kind === "ins_km" && item.status !== "unset"
      ? Math.min(100, Math.max(2, Math.round((item.used / item.limit) * 100)))
      : item.status === "overdue" ? 100 : Math.max(item.status === "unset" ? 0 : 4, Math.round(fill * 100));
    return { label, main, sub, pct };
  }

  /* Kurzname für die Mini-Anzeige ("Reifenwechsel" statt "Reifen: Winterreifen montiert") */
  _shortName(item) {
    return item.kind === "tires" ? this._t("kind_tires") : this._itemInfo(item).label;
  }

  _sorted(items) {
    if (this._data?.settings?.sort_by_due === false) {
      // feste Reihenfolge: Sortierung ist stabil, eigene Einträge bleiben in ihrer Reihenfolge
      return [...items].sort((a, b) => (FIXED_ORDER[a.kind] ?? 9) - (FIXED_ORDER[b.kind] ?? 9));
    }
    return [...items].sort((a, b) => (SEVERITY[a.status] - SEVERITY[b.status]) || ((a.eta_days ?? 1e9) - (b.eta_days ?? 1e9)));
  }
}

/* ===================== Karte ===================== */
class GarageCard extends GarageBase {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._cfg = { ...CARD_DEFAULTS };
    this._data = null;
    this._langSetting = "auto";
    this._ui = { km: null, open: null, form: null, edit: null, settings: false, history: null, hform: null };
    this._hist = null;
    this._sig = "";
    this._flash = "";
  }

  /* Aussehen: pro Karte gewählt (design) oder aus den Einstellungen ("auto") */
  _design() {
    const own = this._cfg?.design;
    if (own === "classic" || own === "modern") return own;
    return this._data?.settings?.card_design === "modern" ? "modern" : "classic";
  }

  _statusPill(v) {
    if (!v.items?.length) return null;
    const overdue = v.items.filter((i) => i.status === "overdue").length;
    const soon = v.items.filter((i) => i.status === "soon").length;
    const [cls, text] = overdue ? ["overdue", this._t("status_overdue", { n: overdue })] : soon ? ["soon", this._t("status_soon", { n: soon })] : ["ok", this._t("status_ok")];
    return h("span", { class: `pill ${cls}`, text });
  }

  /* Die Ansichtskarte (GarageViewCard) überschreibt das: nur lesen, nichts ändern */
  get _ro() { return false; }

  static getStubConfig() { return {}; }
  static getConfigElement() { return document.createElement("garage-card-editor"); }

  setConfig(config) {
    this._cfg = { ...CARD_DEFAULTS, ...config };
    this._build();
  }
  getCardSize() { return 3 + (this._vehicles().length || 1) * 3; }
  getGridOptions() { return { columns: 12, min_columns: 6 }; }

  set hass(hass) {
    this._hass = hass;
    this._ensureSubscribed();
    this._ensureTexts();
    watchVersion(hass.connection);
  }

  _call(msg) { return this._hass.callWS(msg); }

  _build() {
    this._title = h("div", { class: "head" });
    this._body = h("div", { class: "body" });
    // Container für die Breitenabfrage: ab genug Breite stehen zwei Fahrzeuge nebeneinander
    this._card = h("ha-card", {}, this._title, h("div", { class: "cq" }, this._body));
    this.shadowRoot.replaceChildren(h("style", { text: STYLE }), this._card);
    this._sig = "";
    this._render();
  }

  _onData(data) {
    this._data = data;
    this._langSetting = data.language || "auto";
    this._ensureTexts();
    const sig = JSON.stringify(data) + this._lang();
    if (sig === this._sig) return;
    this._histStale = true;  // Kosten oder Einträge könnten sich geändert haben
    if (this._busy()) { this._pending = true; return; }
    this._render();
  }

  hasUnsavedInput() { return this._busy(); }
  _busy() { return Boolean(this._ui.km || this._ui.form || this._ui.edit || this._ui.settings || this._ui.hform || this._ui.fuel); }
  _setUi(patch) {
    this._ui = { ...this._ui, ...patch };
    if (!this._busy() && this._pending) this._pending = false;
    this._render();
  }

  _render() {
    if (!this._body || !this._data || !TR.en) return;
    this._sig = JSON.stringify(this._data) + this._lang();
    this._card.lang = usableLang(this._lang());
    const title = this._cfg.title;
    this._title.replaceChildren(
      h("ha-icon", { icon: "mdi:car" }),
      h("span", { text: title || this._t("title") }),
      h("span", { class: "sp" }),
      ...(this._ui.settings || this._ro ? [] : [h("button", {
        type: "button", class: "icon-btn", title: this._t("settings"), "aria-label": this._t("settings"),
        onclick: () => this._setUi({ settings: true, edit: null, km: null, form: null, history: null, hform: null }),
      }, h("ha-icon", { icon: "mdi:cog" }))]),
    );

    if (this._ui.settings) {
      this._body.classList.remove("multi");
      this._body.replaceChildren(this._settingsPanel());
      return;
    }
    const vehicles = this._vehicles();
    const blocks = vehicles.map((v) => (this._ui.edit === v.id ? this._editor(v) : this._vehicleBlock(v)));
    if (this._ui.edit === "new") blocks.push(this._editor(null));
    if (!vehicles.length && this._ui.edit !== "new") blocks.push(h("p", { class: "empty", text: this._t("no_vehicles") }));
    if (this._cfg.show_add && !this._ro && this._ui.edit !== "new") {
      blocks.push(h("button", { type: "button", class: "btn add", onclick: () => this._setUi({ edit: "new", km: null, form: null, settings: false }), text: this._t("add_vehicle") }));
    }
    this._body.classList.toggle("multi", vehicles.length > 1);
    this._body.replaceChildren(...blocks);
  }

  /* ---------- Fahrzeug ---------- */
  _vehicleBlock(v) {
    const meta = [];
    meta.push(h("span", { text: v.odometer != null ? this._km(v.odometer) : this._t("no_odometer") }));
    if (v.avg_km_month) meta.push(h("span", { text: this._t("per_month", { km: this._fmtNum(v.avg_km_month) }) }));
    if (v.costs?.year) meta.push(h("span", { text: this._t("costs_year_short", { amount: this._money(v.costs.year) }) }));
    const btns = [];
    const modern = this._design() === "modern";
    const histOpen = this._ui.history === v.id;
    btns.push(h("button", {
      type: "button", class: "icon-btn", "aria-pressed": String(histOpen),
      onclick: () => this._setUi({ history: histOpen ? null : v.id, hform: null, km: null, form: null, open: null }),
    }, h("ha-icon", { icon: "mdi:history" }), this._t("history")));
    if (v.odometer_writable && !this._ro) {
      btns.push(h("button", { type: "button", class: "icon-btn", onclick: () => this._setUi({ km: v.id, form: null, open: null }) }, h("ha-icon", { icon: "mdi:counter" }), this._t("enter_km")));
    }
    if (!this._ro) btns.push(h("button", { type: "button", class: "icon-btn", "aria-label": this._t("edit"), onclick: () => this._setUi({ edit: v.id, km: null, form: null, history: null, hform: null }) }, h("ha-icon", { icon: "mdi:pencil" }), this._t("edit")));

    let nodes;
    if (modern) {
      // Kopf: Name, Kennzeichen · km, Durchschnitt · Kosten und rechts die Gesamtlage; die Knöpfe stehen unten
      const odo = meta.slice(0, 1).map((m) => m.textContent);
      const rest = meta.slice(1).map((m) => m.textContent);
      nodes = [h("div", { class: "vtop2" },
        h("div", {}, h("span", { class: "vname", text: v.name }),
          h("div", { class: "meta" }, [[v.plate, ...odo].filter(Boolean).join(" · "), rest.join(" · ")].filter(Boolean).map((t) => h("span", { text: t })))),
        this._statusPill(v))];
    } else {
      meta.push(h("span", { class: "sp" }), ...btns);
      nodes = [
        h("div", { class: "vtop" }, h("span", { class: "vname", text: v.name }), v.plate ? h("span", { class: "plate", text: v.plate }) : null),
        h("div", { class: "meta" }, meta),
      ];
    }
    if (this._ui.km === v.id) nodes.push(this._kmForm(v));
    if (this._ui.history === v.id) {
      nodes.push(this._historyBlock(v));
      if (this._flash === v.id) nodes.push(h("p", { class: "err", role: "alert", text: this._t("save_failed") }));
      return h("section", { class: "veh" }, nodes);
    }
    const isTire = (i) => i.kind === "tires" || i.kind === "tire_age";
    const items = this._sorted(v.items);
    if (!items.length) nodes.push(h("p", { class: "empty", text: this._t(this._ro ? "no_items_ro" : "no_items") }));
    const rows = (list) => list.flatMap((item) => [
      this._itemRow(v, item),
      ...(!this._ro && this._ui.open === `${v.id}:${item.id}` ? [this._itemPanel(v, item)] : []),
    ]);
    const grouped = modern && this._data?.settings?.sort_by_due !== false;
    const main = items.filter((i) => !isTire(i));
    const tires = items.filter(isTire);
    if (grouped) {
      // Moderne Ansicht nach Dringlichkeit: erst was bald fällig ist, dann der Rest
      const due = main.filter((i) => i.status === "overdue" || i.status === "soon");
      const fine = main.filter((i) => !due.includes(i));
      if (due.length) nodes.push(h("div", { class: "ghead cap", text: this._t("group_due") }), ...rows(due));
      if (fine.length) nodes.push(h("div", { class: "ghead cap", text: this._t("group_ok") }), ...rows(fine));
    } else {
      nodes.push(...rows(main));
    }
    // Die Reifen stehen immer getrennt darunter: klassisch als hinterlegter Kasten, modern nur mit einer Trennlinie
    if (tires.length) {
      nodes.push(h("div", { class: modern ? "tsep" : "group" },
        h("div", { class: "ghead" }, h("ha-icon", { icon: "mdi:tire" }), h("span", { text: this._t("group_tires") })),
        ...rows(tires)));
    }
    if (v.fuel?.enabled && this._data?.settings?.show_fuel !== false) nodes.push(this._fuelBlock(v));
    if (modern) nodes.push(h("div", { class: "acts" }, btns));
    if (this._flash === v.id) nodes.push(h("p", { class: "err", role: "alert", text: this._t("save_failed") }));
    return h("section", { class: modern ? "veh vc" : "veh" }, nodes);
  }

  _itemRow(v, item) {
    const info = this._itemInfo(item);
    const key = `${v.id}:${item.id}`;
    const open = this._ui.open === key;
    const parts = [
      h("span", { class: "line" }, h("span", { class: "lbl", text: info.label }), h("span", { class: "val", text: info.main })),
      h("span", { class: "bar" }, h("span", { class: "fill", style: `width: ${info.pct}%` })),
      info.sub ? h("span", { class: "sub", text: info.sub }) : null,
    ];
    // Kartenansicht: Symbol links, Text daneben
    const inner = this._design() === "modern"
      ? [h("span", { class: "ico" }, h("ha-icon", { icon: KIND_ICON[item.kind] || "mdi:bell-outline" })), h("span", { class: "ibody" }, parts)]
      : parts;
    if (this._ro) return h("div", { class: `item ro ${item.status}` }, inner);
    return h("button", {
      type: "button", class: `item ${item.status}`, "aria-expanded": String(open),
      onclick: () => this._setUi({ open: open ? null : key, form: null, km: null }),
    }, inner);
  }

  _itemPanel(v, item) {
    const key = `${v.id}:${item.id}`;
    if (this._ui.form === key) return this._doneForm(v, item);
    const actions = [];
    const edit = () => this._setUi({ edit: v.id, open: null, form: null });
    if (item.kind === "ins_start") {
      actions.push(h("button", { type: "button", class: "btn primary", text: this._t("ins_start_btn"), onclick: () => this._setUi({ form: key }) }));
    } else if (item.kind === "tire_age") {
      if (item.status !== "unset") actions.push(h("button", { type: "button", class: "btn primary", text: this._t("tire_new_btn"), onclick: () => this._setUi({ form: key }) }));
      actions.push(h("button", { type: "button", class: "btn", text: this._t(item.status === "unset" ? "set_date" : "edit_tire_sets"), onclick: edit }));
    } else if (item.status === "unset" || item.kind === "ins_km") {
      actions.push(h("button", { type: "button", class: "btn", text: this._t(item.kind === "ins_km" ? "edit_insurance" : "set_date"), onclick: edit }));
    } else {
      actions.push(h("button", { type: "button", class: "btn primary", text: this._t("done"), onclick: () => this._setUi({ form: key }) }));
    }
    const hint = item.kind === "ins_km" && item.status !== "unset" ? h("p", { text: this._t("ins_hint") }) : null;
    return h("div", { class: "panel" }, hint, h("div", { class: "actions" }, actions));
  }

  /* ---------- Tankbuch ---------- */
  _fuelBlock(v) {
    const fuel = v.fuel;
    const stats = [];
    if (fuel.avg_l_100km != null) stats.push(h("span", {}, this._t("fuel_avg") + " ", h("b", { text: this._t("fuel_l100", { n: this._dec(fuel.avg_l_100km, 1) }) })));
    if (fuel.last_l_100km != null) stats.push(h("span", { text: this._t("fuel_last", { value: this._t("fuel_l100", { n: this._dec(fuel.last_l_100km, 1) }) }) }));
    if (fuel.cost_100km != null) stats.push(h("span", { text: this._t("fuel_cost", { value: this._fuelMoney(fuel.cost_100km) }) }));
    if (fuel.range_km != null) stats.push(h("span", { text: this._t("fuel_range", { n: this._km(fuel.range_km) }) }));
    const nodes = [h("div", { class: "ghead" }, h("ha-icon", { icon: "mdi:gas-station" }), h("span", { text: this._t("group_fuel") }))];
    if (stats.length) nodes.push(h("div", { class: "stats" }, stats));
    else nodes.push(h("p", { class: "hint", style: "margin:0 0 10px", text: this._t(fuel.count ? "fuel_need_more" : "fuel_empty") }));
    if (this._fuelWarn?.vid === v.id && !this._ro) {
      nodes.push(h("div", { class: "update", role: "status" },
        h("span", {}, h("b", { text: this._t("fuel_warn_title") }), h("br"), this._fuelWarn.codes.map((c) => this._t(`fuel_warn_${c}`)).join(" ")),
        h("button", { type: "button", class: "btn", text: this._t("fuel_warn_ok"), onclick: () => { this._fuelWarn = null; this._render(); } })));
    }
    const open = this._ui.fuel;
    if (!this._ro && open === `${v.id}:new`) nodes.push(this._fuelForm(v, null));
    else if (!this._ro && !open) {
      nodes.push(h("button", { type: "button", class: "btn", onclick: () => this._setUi({ fuel: `${v.id}:new`, km: null, form: null, open: null }) }, this._t("fuel_add")));
    }
    if (fuel.count) nodes.push(h("button", { type: "button", class: "icon-btn", onclick: () => this._exportCsv(v.id, "fuel") }, h("ha-icon", { icon: "mdi:download" }), this._t("export_csv")));
    for (const e of fuel.recent || []) {
      const main = [this._t("fuel_liters", { n: this._dec(e.liters, 2) }), e.price != null ? this._fuelMoney(e.price) : ""].filter(Boolean).join(" · ");
      const sub = [
        this._km(e.km),
        e.l_100km != null ? this._t("fuel_l100", { n: this._dec(e.l_100km, 1) }) : "",
        e.price_l != null ? this._t("fuel_per_l", { value: this._fuelMoney(e.price_l, 3) }) : "",
        e.full ? "" : this._t("fuel_partial"),
        e.missed ? this._t("fuel_missed_tag") : "",
        e.rest_l != null ? this._t("fuel_rest", { n: this._dec(e.rest_l, 0) }) : "",
        e.note,
      ].filter(Boolean).join(" · ");
      const inner = [
        h("span", { class: "line" }, h("span", { class: "lbl", text: this._fmtDate(e.date) }), h("span", { class: "val", text: main })),
        h("span", { class: "sub", text: sub }),
      ];
      if (this._ro) { nodes.push(h("div", { class: "item ro stop" }, inner)); continue; }
      const key = `${v.id}:${e.id}`;
      nodes.push(h("button", { type: "button", class: "item stop", "aria-expanded": String(open === key),
        onclick: () => this._setUi({ fuel: open === key ? null : key, km: null, form: null, open: null }) }, inner));
      if (open === key) nodes.push(this._fuelForm(v, e));
    }
    if (fuel.count > (fuel.recent || []).length) nodes.push(h("p", { class: "hint", style: "margin:0 0 10px", text: this._t("fuel_more", { n: fuel.count }) }));
    return h("div", { class: "group fuel" }, nodes);
  }

  _fuelForm(v, entry) {
    const num = (value, step) => h("input", { type: "number", min: "0", step, inputMode: "decimal", value: value ?? "" });
    const date = h("input", { type: "date", value: entry?.date || todayStr() });
    const km = num(entry ? entry.km : v.odometer, "1");
    const liters = num(entry?.liters, "0.01");
    const price = num(entry?.price, "0.01");
    const full = h("input", { type: "checkbox", checked: entry ? entry.full : true });
    const missed = h("input", { type: "checkbox", checked: Boolean(entry?.missed) });
    const note = h("input", { type: "text", maxLength: 200, value: entry?.note || "" });
    const perL = h("p", { class: "hint", style: "margin:-6px 0 10px" });
    const updatePerL = () => {
      const l = Number(liters.value), p = Number(price.value);
      perL.textContent = liters.value !== "" && price.value !== "" && l > 0 ? this._t("fuel_per_l", { value: this._fuelMoney(p / l, 3) }) : "";
    };
    liters.addEventListener("input", updatePerL);
    price.addEventListener("input", updatePerL);
    updatePerL();
    const error = h("p", { class: "err", role: "alert", hidden: true });
    const fail = (key) => { error.textContent = this._t(key); error.hidden = false; };
    const close = () => this._setUi({ fuel: null });
    // Beleg (PDF) einlesen: füllt nur das Formular vor, gespeichert wird erst mit "Speichern"
    const receiptInfo = h("p", { class: "hint", style: "margin:-6px 0 10px", hidden: true });
    const picker = h("input", { type: "file", accept: "application/pdf,.pdf,image/jpeg,image/png", hidden: true });
    picker.addEventListener("change", async () => {
      const file = picker.files?.[0];
      picker.value = "";
      if (!file) return;
      error.hidden = true;
      receiptInfo.hidden = false;
      receiptInfo.textContent = this._t(this._data?.settings?.receipt_ai && file.type.startsWith("image/") ? "fuel_receipt_reading_ai" : "fuel_receipt_reading");
      try {
        // Fotos vom Handy sind groß: vor dem Senden verkleinern (reicht zum Lesen und spart Datenmenge)
        const blob = file.type.startsWith("image/") ? await shrinkImage(file) : file;
        if (blob.size > 2_500_000) { receiptInfo.hidden = true; return fail("fuel_receipt_failed"); }
        const bytes = new Uint8Array(await blob.arrayBuffer());
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const r = await this._call({ type: "garage/parse_receipt", filename: file.name, data: btoa(bin) });
        const got = [];
        if (r.date) { date.value = r.date; got.push(this._t("fuel_f_date_short")); }
        if (r.liters != null) { liters.value = r.liters; got.push(this._t("fuel_f_liters")); }
        if (r.price != null) { price.value = r.price; got.push(this._t("fuel_f_price_short")); }
        updatePerL();
        const missing = r.liters == null || r.price == null;
        const why = r.ai_failed ? "fuel_receipt_ai_failed" : r.image_only ? (this._data?.settings?.receipt_ai ? "fuel_receipt_none" : "fuel_receipt_image") : "fuel_receipt_partial";
        receiptInfo.textContent = got.length
          ? this._t(r.source === "ai" ? "fuel_receipt_ok_ai" : "fuel_receipt_ok", { fields: got.join(", ") }) + (missing ? " " + this._t(why) : "")
          : this._t(why === "fuel_receipt_partial" ? "fuel_receipt_none" : why);
        if (r.liters != null) liters.focus(); else if (r.date) liters.focus();
      } catch (e) { receiptInfo.hidden = true; fail("fuel_receipt_failed"); }
    });
    const save = async () => {
      if (km.value === "" || !(Number(km.value) >= 0)) { km.focus(); return fail("fuel_need_km"); }
      if (!(Number(liters.value) > 0)) { liters.focus(); return fail("fuel_need_liters"); }
      const msg = {
        type: "garage/save_fuel", vehicle_id: v.id, date: date.value || undefined,
        km: Number(km.value), liters: Number(liters.value), price: price.value !== "" ? Number(price.value) : undefined,
        full: full.checked, missed: missed.checked, note: note.value.trim(),
      };
      if (entry) msg.entry_id = entry.id;
      try {
        const saved = await this._call(msg);
        this._flash = "";
        this._fuelWarn = saved?.warnings?.length ? { vid: v.id, codes: saved.warnings } : null;
        close();
      } catch (e) { fail("save_failed"); }
    };
    const remove = async () => {
      if (!window.confirm(this._t("fuel_delete_confirm", { date: this._fmtDate(entry.date) }))) return;
      try { await this._call({ type: "garage/delete_fuel", vehicle_id: v.id, entry_id: entry.id }); close(); } catch (e) { fail("save_failed"); }
    };
    for (const el of [km, liters, price, note]) el.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); if (e.key === "Escape") close(); });
    if (!entry) setTimeout(() => liters.focus(), 0);
    const field = (label, el) => h("label", { class: "fld" }, h("span", { text: label }), el);
    return h("div", { class: "panel" },
      entry ? null : h("div", { class: "actions", style: "margin:0 0 10px" },
        h("button", { type: "button", class: "btn", onclick: () => picker.click() }, h("ha-icon", { icon: "mdi:file-pdf-box", style: "--mdc-icon-size:18px;margin-right:4px" }), this._t("fuel_receipt_btn")),
        picker),
      entry ? null : receiptInfo,
      h("div", { class: "two" }, field(this._t("fuel_date"), date), field(this._t("odometer_now"), km)),
      h("div", { class: "two" }, field(this._t("fuel_f_liters"), liters), field(this._t("fuel_f_price"), price)),
      perL,
      h("label", { class: "chk" }, full, this._t("fuel_f_full")),
      h("p", { class: "hint", text: this._t("fuel_full_hint") }),
      h("label", { class: "chk" }, missed, this._t("fuel_f_missed")),
      h("p", { class: "hint", text: this._t("fuel_missed_hint") }),
      field(this._t("fuel_f_note"), note),
      error,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: close }),
        entry ? h("button", { type: "button", class: "btn danger", text: this._t("delete"), onclick: remove }) : null));
  }

  /* ---------- Kilometerstand ---------- */
  _kmForm(v) {
    const input = h("input", { type: "number", min: "0", step: "1", inputMode: "numeric", value: v.odometer ?? "" });
    const save = async () => {
      const km = Number(input.value);
      if (input.value === "" || !(km >= 0)) { input.focus(); return; }
      try { await this._call({ type: "garage/set_odometer", vehicle_id: v.id, km }); this._flash = ""; } catch (e) { this._flash = v.id; }
      this._setUi({ km: null });
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); if (e.key === "Escape") this._setUi({ km: null }); });
    setTimeout(() => input.focus(), 0);
    return h("div", { class: "kmform" },
      h("label", { class: "fld" }, h("span", { text: this._t("odometer_now") }), input),
      h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
      h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ km: null }) }));
  }

  /* ---------- Erledigt-Formular ---------- */
  _startKmForm(v, item) {
    const input = h("input", { type: "number", min: "0", step: "1", inputMode: "numeric", value: item.start_km ?? v.odometer ?? "" });
    const error = h("p", { class: "err", role: "alert", hidden: true });
    const save = async () => {
      const km = Number(input.value);
      if (input.value === "" || !(km >= 0)) { input.focus(); return; }
      try {
        await this._call({ type: "garage/set_insurance_start", vehicle_id: v.id, km });
        this._flash = "";
        this._setUi({ form: null, open: null });
      } catch (e) { error.textContent = this._t("save_failed"); error.hidden = false; }
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
    setTimeout(() => input.focus(), 0);
    return h("div", { class: "panel" },
      h("p", { text: this._t("ins_start_help", { date: this._fmtDate(item.start_date) }) }),
      h("label", { class: "fld" }, h("span", { text: this._t("ins_start_label", { date: this._fmtDate(item.start_date) }) }), input),
      error,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ form: null }) })));
  }

  _newTiresForm(v, item) {
    let made = "";
    const picker = monthPicker("", (m) => { made = m; }, this._lang(), { month: this._t("set_month"), year: this._t("set_year") });
    const error = h("p", { class: "err", role: "alert", hidden: true });
    const extra = this._costNoteFields();
    const save = async () => {
      if (!made) { error.textContent = this._t("tire_made_required"); error.hidden = false; return; }
      try {
        await this._call({ type: "garage/complete", vehicle_id: v.id, item_id: item.id, next_date: made, ...extra.collect() });
        this._flash = "";
        this._setUi({ form: null, open: null });
      } catch (e) { error.textContent = this._t("save_failed"); error.hidden = false; }
    };
    return h("div", { class: "panel" },
      h("p", { text: this._t("tire_new_help", { name: item.name }) }),
      h("div", { class: "fld" }, h("span", { text: this._t("tire_made_new") }), picker),
      extra.row,
      error,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ form: null }) })));
  }

  _doneForm(v, item) {
    if (item.kind === "ins_start") return this._startKmForm(v, item);
    if (item.kind === "tire_age") return this._newTiresForm(v, item);
    const cfg = item.kind === "service" ? v.config.service : item.kind === "tuv" ? v.config.tuv : v.config.custom.find((c) => c.id === item.id) || {};
    const date = h("input", { type: "date", value: todayStr() });
    const km = h("input", { type: "number", min: "0", step: "1", value: v.odometer ?? "" });
    let touchedDate = false;
    const monthLabels = { month: this._t("set_month"), year: this._t("set_year") };
    let nextMonth = "";
    const nextDate = item.kind === "tuv"
      ? monthPicker("", (v2) => { nextMonth = v2; touchedDate = true; }, this._lang(), monthLabels)
      : h("input", { type: "date" });
    const nextKm = h("input", { type: "number", min: "0", step: "1" });
    let touchedKm = false;
    const recalc = () => {
      if (!touchedDate) {
        const calc = cfg.interval_months && date.value ? addMonthsStr(date.value, cfg.interval_months) : "";
        if (item.kind === "tuv") { nextMonth = calc.slice(0, 7); nextDate.setValue(nextMonth); } else nextDate.value = calc;
      }
      if (!touchedKm) nextKm.value = cfg.interval_km && km.value !== "" ? String(Number(km.value) + cfg.interval_km) : "";
    };
    date.addEventListener("input", recalc);
    km.addEventListener("input", recalc);
    if (item.kind !== "tuv") nextDate.addEventListener("input", () => { touchedDate = true; });
    nextKm.addEventListener("input", () => { touchedKm = true; });
    recalc();

    const field = (label, el) => h("label", { class: "fld" }, h("span", { text: label }), el);
    const nodes = [];
    const msg = { type: "garage/complete", vehicle_id: v.id, item_id: item.id };
    const extra = this._costNoteFields();
    let collect = () => {};
    if (item.kind === "tires") {
      nodes.push(h("p", { text: this._t("confirm_tires", { season: this._seasonName(item.target, item) }) }));
    } else if (item.kind === "ins_change") {
      nodes.push(h("p", { text: this._t("confirm_insurance") }));
    } else if (item.kind === "tuv") {
      nodes.push(h("div", { class: "two" }, field(this._t("done_on"), date), field(this._t("next_date"), nextDate)));
      collect = () => ({ date: date.value || undefined, next_date: nextMonth || undefined });
    } else {
      nodes.push(h("div", { class: "two" }, field(this._t("done_on"), date), field(this._t("odometer_now"), km)));
      nodes.push(h("div", { class: "two" }, field(this._t("next_date"), nextDate), field(this._t("next_km"), nextKm)));
      collect = () => ({
        date: date.value || undefined,
        km: km.value !== "" ? Number(km.value) : undefined,
        next_date: nextDate.value || undefined,
        next_km: nextKm.value !== "" ? Number(nextKm.value) : undefined,
      });
    }
    nodes.push(extra.row);
    const save = async () => {
      try { await this._call({ ...msg, ...collect(), ...extra.collect() }); this._flash = ""; } catch (e) { this._flash = v.id; }
      this._setUi({ form: null, open: null });
    };
    return h("div", { class: "panel" }, nodes,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn primary", text: this._t("done"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ form: null }) })));
  }

  /* Kosten und Notiz für "Erledigt" (landen in der Historie) */
  _costNoteFields() {
    const cost = h("input", { type: "number", min: "0", step: "0.01", inputMode: "decimal" });
    const note = h("input", { type: "text", maxLength: 200 });
    const field = (label, el) => h("label", { class: "fld" }, h("span", { text: label }), el);
    return {
      row: h("div", { class: "two" }, field(this._costLabel(), cost), field(this._t("note"), note)),
      collect: () => ({
        ...(cost.value !== "" && Number(cost.value) >= 0 ? { cost: Number(cost.value) } : {}),
        ...(note.value.trim() ? { note: note.value.trim() } : {}),
      }),
    };
  }

  /* ---------- Historie und Kosten ---------- */
  async _loadHistory(vid) {
    this._histStale = false;
    this._histLoading = vid;
    try {
      const data = await this._call({ type: "garage/history", vehicle_id: vid });
      this._hist = { vid, data };
    } catch (e) {
      this._hist = { vid, data: null, error: true };
    }
    this._histLoading = null;
    if (this._ui.history === vid && !this._ui.hform) this._render();
  }

  _histLabel(entry) {
    if (["tuv", "service", "tires", "ins_change"].includes(entry.item)) return this._t(`kind_${entry.item}`);
    if (entry.item === "ins_start") return this._t("hist_ins_start");
    if (entry.item.startsWith("tireage_")) return this._t("hist_new_tires", { name: entry.name });
    return entry.name;
  }

  /* CSV vom Server holen und als Datei speichern */
  async _exportCsv(vid, kind) {
    try {
      const r = await this._call({ type: "garage/export_csv", vehicle_id: vid, kind });
      const url = URL.createObjectURL(new Blob([r.csv], { type: "text/csv;charset=utf-8" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = r.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) { this._flash = vid; this._render(); }
  }

  _historyBlock(v) {
    const cached = this._hist?.vid === v.id ? this._hist : null;
    if ((!cached || this._histStale) && this._histLoading !== v.id) this._loadHistory(v.id);
    const nodes = [];
    const head = [h("div", { class: "ghead" }, h("ha-icon", { icon: "mdi:history" }), h("span", { text: this._t("history") })), h("span", { class: "sp" })];
    if (!this._ro && this._ui.hform !== "new") {
      head.push(h("button", { type: "button", class: "icon-btn", onclick: () => this._setUi({ hform: "new" }) }, h("ha-icon", { icon: "mdi:plus" }), this._t("hist_add")));
    }
    head.push(h("button", { type: "button", class: "icon-btn", "aria-label": this._t("export_csv"), title: this._t("export_csv"), onclick: () => this._exportCsv(v.id, "history") }, h("ha-icon", { icon: "mdi:download" })));
    head.push(h("button", { type: "button", class: "icon-btn", "aria-label": this._t("close"), onclick: () => this._setUi({ history: null, hform: null }) }, h("ha-icon", { icon: "mdi:close" })));
    nodes.push(h("div", { class: "hhead" }, head));
    if (!cached) {
      nodes.push(h("p", { class: "empty", text: this._t("loading") }));
      return h("div", {}, nodes);
    }
    if (cached.error || !cached.data) {
      nodes.push(h("p", { class: "err", role: "alert", text: this._t("hist_failed") }));
      return h("div", {}, nodes);
    }
    const { entries, costs, fuel_costs: fuelCosts, all_costs: allCosts, currency } = cached.data;
    const stat = (key, amount) => h("div", { class: "stat" }, h("span", { class: "k", text: this._t(key) }), h("span", { class: "n", text: this._money(amount, currency) }));
    if (fuelCosts && allCosts) {
      // Tankbuch an: Tanken, Wartung und Gesamt getrennt
      const row = (label, c) => h("div", { class: "crow" }, h("span", { class: "k", text: label }),
        h("span", { class: "n", text: this._money(c.year, currency) }), h("span", { class: "n", text: this._money(c.last_12m, currency) }), h("span", { class: "n", text: this._money(c.total, currency) }));
      nodes.push(h("div", { class: "ctable" },
        h("div", { class: "crow chead" }, h("span", {}), h("span", { text: this._t("costs_year") }), h("span", { text: this._t("costs_12m") }), h("span", { text: this._t("costs_total") })),
        row(this._t("costs_fuel"), fuelCosts), row(this._t("costs_maintenance"), costs), row(this._t("costs_all"), allCosts)));
    } else {
      nodes.push(h("div", { class: "stats" }, stat("costs_year", costs.year), stat("costs_12m", costs.last_12m), stat("costs_total", costs.total)));
    }
    if (this._ui.hform === "new") nodes.push(this._historyForm(v, null, currency));
    if (!entries.length) nodes.push(h("p", { class: "empty", text: this._t("hist_empty") }));
    for (const entry of entries) {
      if (this._ui.hform === entry.id) { nodes.push(this._historyForm(v, entry, currency)); continue; }
      const sub = [this._fmtDate(entry.date), entry.km != null ? this._km(entry.km) : null, entry.note || null].filter(Boolean).join(" · ");
      const kids = [
        h("span", { class: "line" }, h("span", { class: "lbl", text: this._histLabel(entry) }), h("span", { class: "val", text: entry.cost != null ? this._money(entry.cost, currency) : "" })),
        h("span", { class: "sub", text: sub }),
      ];
      nodes.push(this._ro
        ? h("div", { class: "hist" }, kids)
        : h("button", { type: "button", class: "hist", "aria-label": `${this._histLabel(entry)}, ${this._t("edit")}`, onclick: () => this._setUi({ hform: entry.id }) }, kids));
    }
    return h("div", {}, nodes);
  }

  _historyForm(v, entry, currency) {
    const isNew = !entry;
    const manual = isNew || entry.item === "manual";
    const field = (label, el) => h("label", { class: "fld" }, h("span", { text: label }), el);
    const name = h("input", { type: "text", maxLength: 60, value: entry?.name ?? "", placeholder: this._t("hist_name_hint") });
    const date = h("input", { type: "date", value: entry?.date ?? todayStr() });
    const km = h("input", { type: "number", min: "0", step: "1", inputMode: "numeric", value: entry ? (entry.km ?? "") : (v.odometer ?? "") });
    const cost = h("input", { type: "number", min: "0", step: "0.01", inputMode: "decimal", value: entry?.cost ?? "" });
    const note = h("input", { type: "text", maxLength: 200, value: entry?.note ?? "" });
    const error = h("p", { class: "err", role: "alert", hidden: true });
    const fail = (key) => { error.textContent = this._t(key); error.hidden = false; };
    const save = async () => {
      if (manual && !name.value.trim()) { name.focus(); return fail("name_required"); }
      if (!date.value) { date.focus(); return; }
      const data = {
        date: date.value,
        km: km.value !== "" ? Number(km.value) : null,
        cost: cost.value !== "" ? Number(cost.value) : null,
        note: note.value.trim(),
        ...(manual ? { name: name.value.trim() } : {}),
      };
      try {
        await this._call(isNew ? { type: "garage/add_history", vehicle_id: v.id, ...data } : { type: "garage/update_history", entry_id: entry.id, ...data });
        this._histStale = true;
        this._setUi({ hform: null });
      } catch (e) { fail("save_failed"); }
    };
    const remove = async () => {
      if (!window.confirm(this._t("hist_delete_confirm", { name: this._histLabel(entry) }))) return;
      try {
        await this._call({ type: "garage/delete_history", entry_id: entry.id });
        this._histStale = true;
        this._setUi({ hform: null });
      } catch (e) { fail("save_failed"); }
    };
    if (manual) setTimeout(() => name.focus(), 0);
    return h("div", { class: "panel" },
      manual ? field(this._t("f_name"), name) : h("p", { text: this._histLabel(entry) }),
      h("div", { class: "two" }, field(this._t("hist_date"), date), field(this._t("f_odometer"), km)),
      h("div", { class: "two" }, field(this._costLabel(currency), cost), field(this._t("note"), note)),
      error,
      h("div", { class: "actions" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ hform: null }) }),
        isNew ? null : h("button", { type: "button", class: "btn danger", text: this._t("delete"), onclick: remove })));
  }

  /* ---------- Fahrzeug anlegen / bearbeiten ---------- */
  _avatar(state) {
    const name = state.attributes?.friendly_name || state.entity_id;
    const picture = state.attributes?.entity_picture;
    return picture
      ? h("img", { class: "av", src: picture, alt: "", loading: "lazy" })
      : h("span", { class: "av", "aria-hidden": "true", text: String(name).trim().charAt(0) });
  }
  _personStates() {
    return Object.values(this._hass?.states || {}).filter((s) => s.entity_id.startsWith("person."));
  }
  _odometerEntities(current) {
    const ids = Object.values(this._hass?.states || {})
      .filter((s) => s.entity_id.startsWith("input_number.") || (s.entity_id.startsWith("sensor.") && s.attributes?.device_class === "distance"))
      .map((s) => s.entity_id);
    if (current && !ids.includes(current)) ids.push(current);
    return ids.sort();
  }

  /* ---------- Einstellungen ---------- */
  _aiEntities(current) {
    const ids = Object.keys(this._hass?.states || {}).filter((id) => id.startsWith("ai_task."));
    if (current && !ids.includes(current)) ids.push(current);
    return ids.sort();
  }

  _notifyServices(current) {
    const hidden = new Set(["send_message", "persistent_notification"]);
    const names = Object.keys(this._hass?.services?.notify || {}).filter((n) => !hidden.has(n));
    const ids = names.map((n) => `notify.${n}`);
    if (current && !ids.includes(current)) ids.push(current);
    return ids.sort((a, b) => Number(b.startsWith("notify.mobile_app_")) - Number(a.startsWith("notify.mobile_app_")) || a.localeCompare(b));
  }

  _settingsPanel() {
    const lang = this._lang();
    const draft = JSON.parse(JSON.stringify(this._data.settings || {}));
    draft.notify = draft.notify || {};
    const num = (key, label, hint, extra = {}) => [
      h("label", { class: "fld" }, h("span", { text: label }),
        h("input", { type: "number", inputMode: "numeric", min: "0", value: draft[key] ?? "", oninput: (e) => { draft[key] = e.target.value; }, ...extra })),
      hint ? h("p", { class: "hint", text: hint }) : null,
    ];
    const dayLabels = { month: this._t("set_month"), day: this._t("set_day") };
    const day = (key, label) => h("div", { class: "fld" }, h("span", { text: label }), dayPicker(draft[key], (v) => { draft[key] = v; }, lang, dayLabels));

    const language = h("select", { onchange: (e) => { draft.language = e.target.value; } },
      ["auto", "de", "en"].map((l) => h("option", { value: l, text: this._t(`lang_${l}`), selected: (draft.language || "auto") === l })));

    const persons = this._personStates();
    const notifyRows = persons.length
      ? persons.map((st) => {
          const current = draft.notify[st.entity_id] || "";
          return h("label", { class: "pers" }, h("span", { class: "who" }, this._avatar(st), h("span", { text: st.attributes.friendly_name || st.entity_id })),
            h("select", { onchange: (e) => { if (e.target.value) draft.notify[st.entity_id] = e.target.value; else delete draft.notify[st.entity_id]; } },
              h("option", { value: "", text: this._t("set_notify_none"), selected: !current }),
              this._notifyServices(current).map((id) => h("option", { value: id, text: id, selected: id === current }))));
        })
      : [h("p", { class: "hint", text: this._t("set_no_persons") })];

    const error = h("p", { class: "err", role: "alert", hidden: true });
    const save = async () => {
      try {
        await this._call({ type: "garage/save_settings", settings: draft });
        this._setUi({ settings: false });
      } catch (e) {
        error.textContent = this._t("save_failed");
        error.hidden = false;
      }
    };

    return h("section", { class: "veh wide" },
      h("div", { class: "vname", text: this._t("settings") }),
      h("div", { class: "meta" }),
      h("label", { class: "fld" }, h("span", { text: this._t("set_language") }), language),
      h("label", { class: "fld" }, h("span", { text: this._t("set_design") }),
        h("select", { onchange: (e) => { draft.card_design = e.target.value; } },
          ["classic", "modern"].map((d) => h("option", { value: d, text: this._t(`design_${d}`), selected: (draft.card_design || "classic") === d })))),
      h("p", { class: "hint", text: this._t("set_design_hint") }),
      h("label", { class: "chk" },
        h("input", { type: "checkbox", checked: draft.sort_by_due !== false, onchange: (e) => { draft.sort_by_due = e.target.checked; } }),
        this._t("set_sort")),
      h("p", { class: "hint", text: this._t("set_sort_hint") }),
      h("label", { class: "chk" },
        h("input", { type: "checkbox", checked: draft.show_fuel !== false, onchange: (e) => { draft.show_fuel = e.target.checked; } }),
        this._t("set_fuel")),
      h("p", { class: "hint", text: this._t("set_fuel_hint") }),
      h("label", { class: "fld" }, h("span", { text: this._t("set_receipt_ai") }),
        h("select", { onchange: (e) => { draft.receipt_ai = e.target.value; } },
          h("option", { value: "", text: this._t("set_receipt_ai_off"), selected: !draft.receipt_ai },
          ),
          this._aiEntities(draft.receipt_ai).map((id) => h("option", { value: id, text: this._hass.states[id]?.attributes?.friendly_name ? `${this._hass.states[id].attributes.friendly_name} (${id})` : id, selected: id === draft.receipt_ai })))),
      h("p", { class: "hint", text: this._t("set_receipt_ai_hint") }),
      h("details", { open: true }, h("summary", { text: this._t("sec_reminders" ) }),
        h("label", { class: "fld" }, h("span", { text: this._t("set_time") }),
          h("input", { type: "time", value: draft.reminder_time || "09:00", onchange: (e) => { if (e.target.value) draft.reminder_time = e.target.value; } })),
        h("div", { class: "two" }, num("lead_days", this._t("set_lead_days"), ""), num("lead_km", this._t("set_lead_km"), "", { step: "100" })),
        num("overdue_repeat_days", this._t("set_overdue"), this._t("set_overdue_hint"))),
      h("details", { open: true }, h("summary", { text: this._t("sec_season") }),
        h("div", { class: "two" }, day("winter_from", this._t("set_winter")), day("summer_from", this._t("set_summer"))),
        num("tire_max_age_years", this._t("set_tire_age"), this._t("set_tire_age_hint"), { max: "15" })),
      h("details", { open: true }, h("summary", { text: this._t("sec_notify") }),
        h("p", { class: "hint", text: this._t("set_notify_hint") }), notifyRows),
      error,
      h("div", { class: "actions", style: "display:flex;flex-wrap:wrap;gap:8px;margin-top:8px" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ settings: false }) })));
  }

  _editor(v) {
    const isNew = !v;
    const draft = isNew
      ? {
          name: "", plate: "", persons: [], odometer: "", odometer_entity: "", est_year_km: "",
          tuv: { enabled: true, due_date: "", interval_months: 24 },
          service: { enabled: true, due_date: "", due_km: "", interval_months: 12, interval_km: 15000 },
          tires: { enabled: false, current: "summer", summer_type: "summer", year_round: false },
          insurance: { enabled: false, limit_km: "", start_date: "", start_km: "", cancel_md: "11-30", track_change: true },
          custom: [], tire_sets: [], fuel: { enabled: false, tank_liters: "" },
        }
      : {
          name: v.name, plate: v.plate, persons: [...v.persons], odometer: v.odometer ?? "", odometer_entity: v.odometer_entity,
          est_year_km: v.est_year_km ?? "",
          tuv: { ...v.config.tuv }, service: { ...v.config.service }, tires: { ...v.config.tires },
          insurance: { ...v.config.insurance }, custom: v.config.custom.map((c) => ({ ...c })),
          tire_sets: (v.config.tire_sets || []).map((t) => ({ ...t })),
          fuel: { enabled: Boolean(v.fuel?.enabled), tank_liters: v.fuel?.tank_liters ?? "" },
        };
    for (const group of [draft.tuv, draft.service, draft.insurance]) {
      for (const k of Object.keys(group)) if (group[k] === null) group[k] = "";
    }
    for (const c of draft.custom) for (const k of Object.keys(c)) if (c[k] === null) c[k] = "";
    for (const t of draft.tire_sets) for (const k of Object.keys(t)) if (t[k] === null) t[k] = "";

    const field = (obj, key, label, type = "text", extra = {}) =>
      h("label", { class: "fld" }, h("span", { text: label }),
        h("input", { type, value: obj[key] ?? "", oninput: (e) => { obj[key] = e.target.value; }, ...extra }));
    const check = (obj, key, label) =>
      h("label", { class: "chk" }, h("input", { type: "checkbox", checked: Boolean(obj[key]), onchange: (e) => { obj[key] = e.target.checked; } }), label);
    const section = (title, ...kids) => h("details", { open: isNew }, h("summary", { text: title }), kids);

    const persons = h("div", { class: "chips" }, this._personStates().map((s) => {
      const chip = h("button", { type: "button", class: "chip", "aria-pressed": String(draft.persons.includes(s.entity_id)) },
        this._avatar(s), h("span", { text: s.attributes.friendly_name || s.entity_id }));
      chip.addEventListener("click", () => {
        const i = draft.persons.indexOf(s.entity_id);
        if (i >= 0) draft.persons.splice(i, 1); else draft.persons.push(s.entity_id);
        chip.setAttribute("aria-pressed", String(i < 0));
      });
      return chip;
    }));

    const entitySelect = h("select", { onchange: (e) => { draft.odometer_entity = e.target.value; } },
      h("option", { value: "", text: this._t("f_no_helper") }),
      this._odometerEntities(draft.odometer_entity).map((id) => h("option", { value: id, text: this._hass.states[id]?.attributes?.friendly_name ? `${this._hass.states[id].attributes.friendly_name} (${id})` : id, selected: id === draft.odometer_entity })));

    const tiresSelect = h("select", { onchange: (e) => { draft.tires.current = e.target.value; } },
      ["summer", "winter"].map((s) => h("option", { value: s, text: this._seasonName(s, draft.tires), selected: draft.tires.current === s })));
    const summerTypeSelect = h("select", {
      onchange: (e) => {
        draft.tires.summer_type = e.target.value;
        [...tiresSelect.options].forEach((o) => { o.text = this._seasonName(o.value, draft.tires); });
      },
    }, ["summer", "allseason"].map((s) => h("option", { value: s, text: this._t(`season_${s}`), selected: (draft.tires.summer_type || "summer") === s })));
    const seasonal = h("div", {},
      h("label", { class: "fld" }, h("span", { text: this._t("f_tires_summer_type") }), summerTypeSelect),
      h("label", { class: "fld" }, h("span", { text: this._t("f_tires_current") }), tiresSelect));
    seasonal.hidden = Boolean(draft.tires.year_round);
    const yearRound = h("label", { class: "chk" },
      h("input", { type: "checkbox", checked: Boolean(draft.tires.year_round), onchange: (e) => { draft.tires.year_round = e.target.checked; seasonal.hidden = e.target.checked; } }),
      this._t("f_tires_year_round"));

    const customBox = h("div", {});
    const renderCustom = () => {
      customBox.replaceChildren(
        ...draft.custom.map((c, i) => h("div", { class: "custom" },
          field(c, "name", this._t("f_custom_name")),
          h("div", { class: "two" }, field(c, "due_date", this._t("f_due_date"), "date"), field(c, "due_km", this._t("f_due_km"), "number")),
          h("div", { class: "two" }, field(c, "interval_months", this._t("f_interval_months"), "number"), field(c, "interval_km", this._t("f_interval_km"), "number")),
          h("button", { type: "button", class: "btn danger", text: this._t("remove"), onclick: () => { draft.custom.splice(i, 1); renderCustom(); } }))),
        h("button", { type: "button", class: "btn", text: this._t("add_custom"), onclick: () => { draft.custom.push({ name: "", due_date: "", due_km: "", interval_months: "", interval_km: "" }); renderCustom(); } }));
    };
    renderCustom();

    const setsBox = h("div", {});
    const renderSets = () => {
      setsBox.replaceChildren(
        ...draft.tire_sets.map((t, i) => {
          const thisYear = new Date().getFullYear();
          const picker = monthPicker(t.made, (m) => { t.made = m; }, this._lang(), { month: this._t("set_month"), year: this._t("set_year") }, { from: thisYear - 20, to: thisYear });
          const dotInfo = h("p", { class: "hint", text: this._t("f_tire_dot_hint") });
          const dot = h("input", { type: "text", inputMode: "numeric", maxLength: 4, placeholder: "2321", oninput: (e) => {
            const digits = e.target.value.replace(/\D/g, "").slice(0, 4);
            if (e.target.value !== digits) e.target.value = digits;
            dotInfo.style.color = "";
            if (digits.length < 4) { dotInfo.textContent = this._t("f_tire_dot_hint"); return; }
            const m = dotToMonth(digits);
            if (m) {
              t.made = m; picker.setValue(m);
              dotInfo.textContent = this._t("f_tire_dot_ok", { date: this._fmtMonth(`${m}-01`) });
            } else {
              dotInfo.textContent = this._t("f_tire_dot_bad");
              dotInfo.style.color = "var(--error-color, #db4437)";
            }
          } });
          const season = h("select", { onchange: (e) => { t.season = e.target.value; } },
            ["winter", "summer", "allseason"].map((x) => h("option", { value: x, text: this._t(`season_${x}`), selected: (t.season || "summer") === x })));
          return h("div", { class: "custom" },
            h("div", { class: "two" }, field(t, "name", this._t("f_tire_name"), "text", { placeholder: this._t("f_tire_name_ph") }),
              h("label", { class: "fld" }, h("span", { text: this._t("f_tire_season") }), season)),
            field(t, "size", this._t("f_tire_size"), "text", { placeholder: "205/55 R16" }),
            h("label", { class: "fld" }, h("span", { text: this._t("f_tire_dot") }), dot),
            dotInfo,
            h("div", { class: "fld" }, h("span", { text: this._t("f_tire_made") }), picker),
            field(t, "max_age", this._t("f_tire_max_age"), "number", { min: "1", max: "15", placeholder: String(this._data?.settings?.tire_max_age_years ?? 6) }),
            check(t, "active", this._t("f_tire_active")),
            h("button", { type: "button", class: "btn danger", text: this._t("remove"), onclick: () => { draft.tire_sets.splice(i, 1); renderSets(); } }));
        }),
        h("p", { class: "hint", text: this._t("f_tire_hint") }),
        h("button", { type: "button", class: "btn", text: this._t("add_tire_set"), onclick: () => { draft.tire_sets.push({ name: "", season: "winter", size: "", made: "", max_age: "", active: true }); renderSets(); } }));
    };
    renderSets();

    const error = h("p", { class: "err", role: "alert", hidden: true });
    const save = async () => {
      if (!draft.name.trim()) { error.textContent = this._t("name_required"); error.hidden = false; return; }
      for (const t of draft.tire_sets) {
        if (!String(t.name).trim()) t.name = [this._t(`season_${t.season || "summer"}`), t.size].filter(Boolean).join(" ");
      }
      const payload = JSON.parse(JSON.stringify(draft));
      try {
        await this._call({ type: "garage/save_vehicle", ...(isNew ? {} : { vehicle_id: v.id }), vehicle: payload });
        this._flash = "";
        this._setUi({ edit: null });
      } catch (e) {
        error.textContent = this._t("save_failed");
        error.hidden = false;
      }
    };
    const remove = async () => {
      if (!window.confirm(this._t("delete_confirm", { name: v.name }))) return;
      try { await this._call({ type: "garage/delete_vehicle", vehicle_id: v.id }); } catch (e) { /* bleibt stehen */ }
      this._setUi({ edit: null });
    };

    return h("section", { class: "veh wide" },
      h("div", { class: "vname", text: isNew ? this._t("add_vehicle") : this._t("edit_vehicle", { name: v.name }) }),
      h("div", { class: "meta" }),
      h("div", { class: "two" }, field(draft, "name", this._t("f_name")), field(draft, "plate", this._t("f_plate"))),
      h("span", { class: "fld" }, h("span", { text: this._t("f_persons") })), persons,
      h("div", { class: "two" }, field(draft, "odometer", this._t("f_odometer"), "number", { min: "0" }), field(draft, "est_year_km", this._t("f_est_year"), "number", { min: "0" })),
      h("label", { class: "fld" }, h("span", { text: this._t("f_helper") }), entitySelect),
      section(this._t("sec_tuv"), check(draft.tuv, "enabled", this._t("f_enabled")),
        h("div", { class: "two" },
          h("div", { class: "fld" }, h("span", { text: this._t("f_due_month") }),
            monthPicker(draft.tuv.due_date, (v2) => { draft.tuv.due_date = v2; }, this._lang(), { month: this._t("set_month"), year: this._t("set_year") })),
          field(draft.tuv, "interval_months", this._t("f_interval_months"), "number"))),
      section(this._t("sec_service"), check(draft.service, "enabled", this._t("f_enabled")),
        h("div", { class: "two" }, field(draft.service, "due_date", this._t("f_due_date"), "date"), field(draft.service, "due_km", this._t("f_due_km"), "number")),
        h("div", { class: "two" }, field(draft.service, "interval_months", this._t("f_interval_months"), "number"), field(draft.service, "interval_km", this._t("f_interval_km"), "number"))),
      section(this._t("sec_tires"), check(draft.tires, "enabled", this._t("f_enabled")),
        yearRound, seasonal),
      section(this._t("sec_insurance"), check(draft.insurance, "enabled", this._t("f_enabled")),
        field(draft.insurance, "limit_km", this._t("f_ins_limit"), "number"),
        h("div", { class: "two" }, field(draft.insurance, "start_date", this._t("f_ins_start"), "date"), field(draft.insurance, "start_km", this._t("f_ins_start_km"), "number")),
        h("div", { class: "fld" }, h("span", { text: this._t("f_ins_cancel") }),
          dayPicker(draft.insurance.cancel_md, (v) => { draft.insurance.cancel_md = v; }, this._lang(), { month: this._t("set_month"), day: this._t("set_day") })),
        check(draft.insurance, "track_change", this._t("f_ins_track"))),
      section(this._t("sec_tire_sets"), setsBox),
      section(this._t("sec_custom"), customBox),
      this._data?.settings?.show_fuel === false ? null : section(this._t("sec_fuel"), check(draft.fuel, "enabled", this._t("f_fuel_enabled")), h("p", { class: "hint", text: this._t("f_fuel_hint") }),
        field(draft.fuel, "tank_liters", this._t("f_fuel_tank"), "number", { min: "1", max: "500", step: "0.1", inputMode: "decimal" }),
        h("p", { class: "hint", text: this._t("f_fuel_tank_hint") })),
      error,
      h("div", { class: "actions", style: "display:flex;flex-wrap:wrap;gap:8px;margin-top:8px" },
        h("button", { type: "button", class: "btn primary", text: this._t("save"), onclick: save }),
        h("button", { type: "button", class: "btn", text: this._t("cancel"), onclick: () => this._setUi({ edit: null }) }),
        isNew ? null : h("button", { type: "button", class: "btn danger", text: this._t("delete"), onclick: remove })));
  }
}

/* ===================== Mini-Anzeige ===================== */
/* Ansichtskarte: zeigt dasselbe wie die Garage-Karte, lässt sich aber nicht bedienen. Alle Einstellungen kommen von der Garage-Karte. */
class GarageViewCard extends GarageCard {
  get _ro() { return true; }
  static getConfigElement() { return document.createElement("garage-view-card-editor"); }
}

class GarageBadge extends GarageBase {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._cfg = { ...BADGE_DEFAULTS };
    this._data = null;
    this._langSetting = "auto";
  }
  static getStubConfig() { return {}; }
  static getConfigElement() { return document.createElement("garage-badge-editor"); }

  setConfig(config) {
    this._cfg = { ...BADGE_DEFAULTS, ...config };
    this._card = h("ha-card", {});
    this.shadowRoot.replaceChildren(h("style", { text: STYLE }), this._card);
    this._render();
  }
  getCardSize() { return 1; }
  getGridOptions() { return { columns: 6, rows: "auto", min_columns: 3, min_rows: 1 }; }

  set hass(hass) {
    this._hass = hass;
    this._ensureSubscribed();
    this._ensureTexts();
    watchVersion(hass.connection);
  }
  _onData(data) { this._data = data; this._langSetting = data.language || "auto"; this._ensureTexts(); this._render(); }

  _tapAction() { return this._cfg.tap_action && this._cfg.tap_action.action ? this._cfg.tap_action : { action: "none" }; }
  _fireTap() {
    this.dispatchEvent(new CustomEvent("hass-action", {
      bubbles: true, composed: true, detail: { config: { tap_action: this._tapAction() }, action: "tap" },
    }));
  }

  _render() {
    if (!this._card || !this._data || !TR.en) return;
    const vehicles = this._vehicles();
    const items = vehicles.flatMap((v) => v.items.filter((i) => i.status === "overdue" || i.status === "soon").map((i) => ({ v, i })));
    const overdue = items.filter((x) => x.i.status === "overdue").length;
    const soon = items.length - overdue;
    const status = overdue ? "overdue" : soon ? "soon" : "ok";
    let headline;
    if (!vehicles.length) headline = this._t("no_vehicles_short");
    else if (!items.length) headline = this._t("badge_ok");
    else headline = [overdue ? this._t("badge_overdue", { n: overdue }) : "", soon ? this._t("badge_soon", { n: soon }) : ""].filter(Boolean).join(" · ");
    let detail = "";
    if (this._cfg.show_next && items.length) {
      const sorted = items.sort((a, b) => (SEVERITY[a.i.status] - SEVERITY[b.i.status]) || ((a.i.eta_days ?? 1e9) - (b.i.eta_days ?? 1e9)));
      detail = sorted.slice(0, 2).map(({ v, i }) => `${vehicles.length > 1 ? `${v.name}: ` : ""}${this._shortName(i)}`).join(" · ");
    } else if (this._cfg.show_next && vehicles.length) {
      // Alles in Ordnung: trotzdem zeigen, was als Nächstes ansteht
      const upcoming = vehicles.flatMap((v) => v.items.filter((i) => i.status === "ok" && i.eta_days != null).map((i) => ({ v, i })))
        .sort((a, b) => a.i.eta_days - b.i.eta_days)[0];
      if (upcoming) {
        const what = `${vehicles.length > 1 ? `${upcoming.v.name}: ` : ""}${this._shortName(upcoming.i)} ${this._dayText(upcoming.i.eta_days)}`;
        detail = this._t("badge_next", { item: what });
      }
    }
    const tap = this._tapAction().action !== "none";
    const inner = [
      h("span", { class: "bubble" }, h("ha-icon", { icon: this._cfg.icon || BADGE_DEFAULTS.icon })),
      h("span", { class: "txt" }, h("span", { class: "t1", text: headline }), detail ? h("span", { class: "t2", text: detail }) : null),
    ];
    const cls = `badge ${status}`;
    const el = tap
      ? h("button", { type: "button", class: cls, "aria-label": `${headline}. ${detail}`, onclick: () => this._fireTap() }, inner)
      : h("div", { class: cls, role: "group", "aria-label": `${headline}. ${detail}` }, inner);
    this._card.replaceChildren(el);
    this._card.lang = usableLang(this._lang());
  }
}

/* ===================== Editoren (ha-form) ===================== */
class GarageEditorBase extends HTMLElement {
  setConfig(config) { this._config = { ...config }; this._render(); }
  set hass(hass) { this._hass = hass; this._ensureVehicles(); this._render(); }
  _lang() { return pickLang("auto", this._hass); }
  _ensureVehicles() {
    if (this._vehiclesRequested || !this._hass) return;
    this._vehiclesRequested = true;
    this._unsub = subscribeGarage(this._hass.connection, (data) => {
      this._vehicles = data.vehicles || [];
      this._render();
    });
  }
  disconnectedCallback() { if (this._unsub) { this._unsub(); this._unsub = null; this._vehiclesRequested = false; } }

  _schema(lang) {
    const select = (options, extra = {}) => ({ select: { mode: "dropdown", options, ...extra } });
    const vehicles = [{ value: "", label: tr(lang, "opt_vehicle_all") }, ...(this._vehicles || []).map((v) => ({ value: v.id, label: v.plate ? `${v.name} (${v.plate})` : v.name }))];
    return this._fields(lang, select, vehicles);
  }

  _render() {
    if (!this._config || !this._hass) return;
    const lang = this._lang();
    if (this._loadedFor !== lang) { this._loadedFor = lang; loadLanguage(lang).then(() => this._render()); }
    if (!TR.en) return;
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.addEventListener("value-changed", (ev) => this._changed(ev));
      this.append(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { ...this._defaults, ...this._config };
    this._form.schema = this._schema(lang);
    this._form.computeLabel = (schema) => tr(lang, `${this._prefix}${schema.name}`);
  }

  _changed(ev) {
    ev.stopPropagation();
    const value = { ...this._config, ...ev.detail.value };
    for (const k of Object.keys(value)) {
      if (k === "type") continue;
      if (k in this._defaults && JSON.stringify(value[k]) === JSON.stringify(this._defaults[k])) delete value[k];
      else if (value[k] === undefined || (value[k] === "" && k !== "title") || (k === "tap_action" && (!value[k] || value[k].action === "none"))) delete value[k];
    }
    this._config = value;
    this._render();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: value }, bubbles: true, composed: true }));
  }
}

const designs = (lang) => ["auto", "classic", "modern"].map((d) => ({ value: d, label: tr(lang, `opt_design_${d}`) }));

class GarageCardEditor extends GarageEditorBase {
  get _defaults() { return CARD_DEFAULTS; }
  get _prefix() { return "ed_card_"; }
  _fields(lang, select, vehicles) {
    return [
      { name: "title", selector: { text: {} } },
      { name: "vehicle", selector: select(vehicles) },
      { name: "show_add", selector: { boolean: {} } },
      { name: "design", selector: select(designs(lang)) },
    ];
  }
}

class GarageViewCardEditor extends GarageEditorBase {
  get _defaults() { return { title: "", vehicle: "", design: "auto" }; }
  get _prefix() { return "ed_card_"; }
  _fields(lang, select, vehicles) {
    return [
      { name: "title", selector: { text: {} } },
      { name: "vehicle", selector: select(vehicles) },
      { name: "design", selector: select(designs(lang)) },
    ];
  }
}

class GarageBadgeEditor extends GarageEditorBase {
  get _defaults() { return BADGE_DEFAULTS; }
  get _prefix() { return "ed_badge_"; }
  _fields(lang, select, vehicles) {
    return [
      { name: "vehicle", selector: select(vehicles) },
      { name: "show_next", selector: { boolean: {} } },
      { name: "icon", selector: { icon: {} } },
      { name: "tap_action", selector: { ui_action: {} } },
    ];
  }
}

const register = () => {
  customElements.define("garage-card", GarageCard);
  customElements.define("garage-card-editor", GarageCardEditor);
  customElements.define("garage-view-card", GarageViewCard);
  customElements.define("garage-view-card-editor", GarageViewCardEditor);
  customElements.define("garage-badge", GarageBadge);
  customElements.define("garage-badge-editor", GarageBadgeEditor);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "garage-card",
    name: "Garage",
    description: "Vehicles with inspection, service, tire change, insurance mileage and reminders",
    preview: false,
  });
  const _deUi = String((typeof navigator !== "undefined" && navigator.language) || "").toLowerCase().startsWith("de");
  window.customCards.push({
    type: "garage-view-card",
    name: _deUi ? "Garage Ansicht" : "Garage view",
    description: _deUi
      ? "Nur-Lese-Ansicht der Garage-Karte, zum Beispiel für Wanddisplays. Nichts lässt sich ändern."
      : "Read-only view of the Garage card, for example for wall displays. Nothing can be changed.",
    preview: false,
  });
  window.customCards.push({
    type: "garage-badge",
    name: _deUi ? "Garage Mini-Anzeige" : "Garage mini display",
    description: _deUi
      ? "Winzige Info-Anzeige (nur lesen): ist beim Auto etwas bald fällig oder überfällig? Mini, Übersicht, TÜV, Service"
      : "Tiny read-only info display: is anything due soon or overdue? Mini, overview, inspection, service",
    preview: true,
  });
};
/* Erst definieren, wenn Home Assistant seine eigenen Elemente kennt; sonst kann die Karte beim Neustart "Konfigurationsfehler" zeigen.
   Ohne <home-assistant> (z. B. Cast) gibt es nichts abzuwarten. */
if (document.querySelector("home-assistant")) customElements.whenDefined("home-assistant").then(register);
else register();
