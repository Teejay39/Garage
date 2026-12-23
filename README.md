# Garage

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/garage/brand/dark_logo.png">
  <img alt="Garage" src="custom_components/garage/brand/logo.png">
</picture>

A vehicle card for your Home Assistant dashboard. It keeps track of the **inspection (TÜV)**, the **service**, the
**winter/summer tire change** and the **insurance** (annual mileage limit and the date to switch insurer), tells you
what is due soon, and sends a push notification before it is.
The card and the notifications are available in **English and German**, and more languages can be added with a single file.

<p align="center"><img src="docs/images/designs.gif" alt="The designs of the Garage card: Classic and Modern" width="400"></p>

## Features

- **Inspection (TÜV / MOT):** due **month** and interval (24 months by default), no day needed. Tick it off and the next month is set for you
- **Service:** due by date, by odometer or both (for example every 12 months or 15,000 km, whichever comes first)
- **Custom items** such as an oil change, brake fluid or a vignette, with their own date and/or kilometres
- **Tires:** only what you asked for, the change between winter and summer tires. The card knows the season from the date
  (winter tires from 15 Oct, summer tires from 15 Apr, both configurable in the cog menu) and warns when the wrong set is mounted.
  In the vehicle form you choose what you drive in summer: **summer or all-season tires** (they alternate with the winter tires, so the change
  reminders keep working). If you run all-season tires **all year**, tick that box: there is no change and no reminder then
- **Tire inventory:** list your tire sets per vehicle with the **month they were made** (the DOT number fills it in). The card shows how old each set is, marks the mounted one and warns 90 days before the maximum age (6 years by default, adjustable) is reached
- **Insurance:**
  - the **annual mileage limit** with a progress bar, a warning at 90 % and a message when you will exceed it
    (the policy year rolls over by itself)
  - the **switch date** (default 30 Nov): a reminder to compare insurers, until you tick it off for the year
  - at the **new insurance year** the card asks for the odometer reading of the first day (task "Start odometer"), and the mileage is recalculated
- **Forecast:** from the odometer history (or an estimated yearly mileage) the card knows how many days are left until a
  kilometre-based item is due, so "service in 1,000 km" becomes "soon" at the right time
- **Odometer from a helper:** point a vehicle at an `input_number` or a distance sensor and Garage follows it.
  Or type the reading into the card, or call a service from an automation
- **Fuel log** (optional, per vehicle): log each fuel stop with odometer, liters and price. Garage works out the consumption
  from one full tank to the next (l/100 km, last stop and average) and the fuel cost per 100 km. The odometer is updated too
- **Tank size** (optional, per vehicle): shows the estimated range on a full tank and the estimated amount left before each refuelling, and warns when more liters are logged than fit in the tank. A **"missed a fuel stop"** switch on a stop keeps a forgotten stop from skewing the average
- **Plausibility hints:** a fuel stop that looks odd (odometer goes down or jumps, very high or low consumption, strange price per liter) is saved, but the card tells you to check it
- **CSV export:** the fuel log and the history of a vehicle can be downloaded as a CSV file for Excel or LibreOffice
- **Backup:** all data is stored in Home Assistant's own storage, so it is part of every normal Home Assistant backup. No extra export needed
- **Fuel receipts:** in the form for a new fuel stop, **Read receipt (PDF or photo)** fills in date, liters and total price from the receipt
  of a fuel app (tested with PACE Drive and Tankstar). Text PDFs work offline, pictures need text recognition or, optionally, your own AI integration. You check it and save, nothing is stored without that. See [Fuel receipts](#fuel-receipts)
- **Several vehicles**, each with its own people to notify
- **Reminders** to the people of a vehicle: when something becomes due soon, when it is overdue and every 7 days after that (configurable)
- **Costs and history:** every item you tick off is kept per vehicle, with an optional cost and note. Add your own
  entries (repairs, a new battery, a car wash) and see what the car cost this year, in the last 12 months and in total
- **Two designs:** the classic list or **Modern**, where every item is a card with an icon and a colored edge, grouped into "Due soon" and "All good". Chosen in the settings, and per card if you like
- **View card:** the full overview, but read-only, for wall displays or family members who should only look
- **Mini display:** a tiny read-only card ("1 due soon") for a header or next to other tiles
- **Sensors** for the odometer, the next due date, the number of open items, the insurance kilometres left and the costs this year, plus a
  **problem** sensor per vehicle for automations
- **Visual card editor**, no YAML needed
- Vehicles are stored inside Home Assistant and survive restarts

## Installation

### HACS (custom repository)

1. HACS → three dots (top right) → **Custom repositories**
2. Add `https://github.com/Teejay39/Garage` with category **Integration**
3. Install **Garage** and restart Home Assistant

### Manual

1. Copy `custom_components/garage` to `/config/custom_components/garage`
2. Restart Home Assistant

## Setup

1. **Settings → Devices & services → Add integration → Garage**
2. Edit your dashboard → **Add card → Garage**
3. In the card press **Add vehicle** and fill in what is relevant. Everything is optional, an item that is switched off or has no date is simply not shown.

The card loads itself, no dashboard resource needs to be added. After an update, open pages (for example a wall tablet) reload themselves once, as soon as nobody is typing or editing; there is no need to clear the browser cache.

### Wide cards

On a wide card (about 700 px and more, for example a wide section or the panel view) two vehicles are shown **side by side**. On a narrow card they are stacked.

<p align="center"><img src="docs/images/card-wide.png" alt="Two vehicles side by side on a wide card" width="720"></p>

### Ticking something off

Tap an item, press **Done** and confirm the date and the odometer. The next due date and kilometres are filled in from the interval, so one tap is usually enough.

<p align="center"><img src="docs/images/card-done.png" alt="Ticking off a service" width="400"></p>

You can also enter what it cost and a short note. Both end up in the history.

### History and costs

Press **History** next to a vehicle to see everything that was done, newest first, with the date, the odometer, the
cost and the note. At the top are the costs for this year, the last 12 months and in total.

- **Entry** adds something that is not a due item, for example a repair, a battery or new wiper blades.
- Tap an entry to correct the date, the odometer, the cost or the note, or to delete it.
- The currency is the one set in Home Assistant (**Settings → System → General**).
- Garage keeps the newest 200 entries per vehicle. When you delete a vehicle, its history goes with it.

The view card shows the history too, but read-only.

## Card options

```yaml
type: custom:garage-card
title: Garage      # leave empty for no heading
vehicle: Passat    # only this vehicle (name, plate or ID); empty = all
show_add: true     # show the "Add vehicle" button
design: auto       # auto = as in the settings, classic or modern
```

| Option | Default | Meaning |
| --- | --- | --- |
| `title` | empty | Heading of the card |
| `vehicle` | all | Show only this vehicle (name, plate or ID) |
| `show_add` | `true` | Show the button to add a vehicle |
| `design` | `auto` | `auto` (as in the settings), `classic` or `modern`. See [Design](#design) |
| `language` | `auto` | `auto`, `de` or `en`. Overrides the setting of the integration |

## View card

`custom:garage-view-card` shows the same overview as the Garage card, but **read-only**: no cog, no edit, no odometer entry, no "Add vehicle", and tapping an item does nothing. Use it on a wall display or for family members who should only look. Add it with **Add card → Garage view**, or by hand:

```yaml
type: custom:garage-view-card
title: Garage    # leave empty for no heading
vehicle: Passat  # empty = all vehicles
design: auto     # auto = as in the settings, classic or modern
```

All settings (design, order, language, reminders and so on) are made in the Garage card, so there is nothing to keep in sync. Only the design can be chosen per card as well. Two vehicles are shown side by side on a wide card, just like in the Garage card.

<p align="center"><img src="docs/images/view-card.png" alt="The read-only view card" width="720"></p>

The view card only hides the buttons. It is not a permission system: anyone who can use your dashboards could still call the integration's services.

## Mini display

`custom:garage-badge` is a tiny read-only card that shows whether anything is due soon or overdue.
It is green when everything is fine (and then tells you what comes next), orange when something is due soon and red when something is overdue.

<p align="center"><img src="docs/images/mini-display.png" alt="The mini display in its four states" width="560"></p>

Add it with **Add card**, search for `mini` or `Garage`, or by hand:

```yaml
type: custom:garage-badge
vehicle: Passat          # empty = all vehicles
show_next: true          # also show what is due next (when all is fine too)
icon: mdi:car-wrench
tap_action:
  action: navigate
  navigation_path: /lovelace/garage
```

## What happens when

| Item | Becomes "soon" | Is "overdue" |
| --- | --- | --- |
| Inspection (to the end of its month), service, custom item | 30 days or 1,000 km before the due date (configurable), or earlier if the forecast says you will reach it | The date has passed or the odometer is above the due kilometres |
| Tires | 14 days before the change date | The tires mounted do not match the season |
| Tire age | 90 days before the maximum age | The maximum age has been reached |
| Insurance mileage | Forecast reaches the limit, or 90 % used | Limit exceeded |
| Insurance switch | 30 days before the switch date | Date passed and not ticked off this year |
| Start odometer | A new insurance year has begun and the reading is not confirmed yet | never overdue, stays "soon" until you enter it |

Ticking an item off (**Done**) sets the next due date from the interval, so you only enter the first date.
If an item has no interval, the date or kilometre field you did not fill in stays empty.

### The forecast

Garage works out your average kilometres per day from the odometer history. That needs about **30 days** of readings
(use a helper that follows the odometer, or enter the reading now and then). Until then, enter **Estimated kilometres per year**
for the vehicle and the forecast uses that.

## Design

The card comes in the designs below, all with the same content. Choose it in the settings (cog), or for a single card with `design:` in the card editor, for example to keep the view card on the wall display classic. On a wide card, vehicles stand side by side in both designs.

### Classic

The default: a list with colored bars. The tires have their own section at the bottom.

<p align="center"><img src="docs/images/card-classic.png" alt="The Classic design" width="400"></p>
<p align="center"><img src="docs/images/card-classic-wide.png" alt="The Classic design with two vehicles side by side" width="720"></p>

### Modern

Every item is a card with an icon, a colored edge (green, orange, red) and the bar. The top shows the state of the vehicle ("All in order", "2 due soon", "1 overdue", tires included), the buttons sit at the bottom. With *Show what is due next first* switched on, the items are grouped into **Due soon** (overdue first) and **All good**. The tires always stand apart below, separated by a thin line, and are sorted by due date among themselves.

<p align="center"><img src="docs/images/card-modern.png" alt="The Modern design" width="400"></p>
<p align="center"><img src="docs/images/card-modern-wide.png" alt="The Modern design with two vehicles side by side" width="720"></p>

## Settings

Press the **cog** at the top of the card. Everything is set there and applies at once:

<p align="center"><img src="docs/images/card-settings.png" alt="The settings in the card" width="400"></p>

| Setting | Default | Meaning |
| --- | --- | --- |
| Language | Automatic | Card and notifications: automatic (same as Home Assistant), Deutsch or English |
| Card design | Classic | **Classic** is the list you know. **Modern** shows every item as a card, see [Design](#design). Applies to the Garage card and the view card |
| Show what is due next first | On | Within each vehicle the most urgent item is at the top. Off: fixed order (inspection, service, insurance, custom items). The tires always have their own section at the bottom. With the *Modern* design, on means the groups "Due soon" and "All good" |
| Time of the reminders | 09:00 | Time of day the reminders are sent |
| Warn … days before | 30 | Lead time for items with a date |
| Warn … km before | 1000 | Lead distance for items with kilometres |
| When overdue: remind every … days | 7 | `0` = only once |
| Tires: maximum age in years | 6 | Age at which a tire set is reported as too old. Can be set per set |
| Winter tires from | 15 October | Day the winter tires are due (month and day) |
| Summer tires from | 15 April | Day the summer tires are due (month and day) |
| Phone notifications | none | Per person: pick the phone's notification service from the list |

You choose the people to notify for each vehicle in the vehicle form. Notifications go to the phones you set here.

## Entities

For every vehicle Garage creates a device with:

| Entity | Meaning |
| --- | --- |
| `sensor.<vehicle>_odometer` | Current odometer in km |
| `sensor.<vehicle>_next_due` | Days until the next item is due (negative = overdue) |
| `sensor.<vehicle>_items_due_or_overdue` | Number of items that are soon or overdue |
| `sensor.<vehicle>_insurance_km_remaining` | Kilometres left in the policy year (only with insurance and a limit) |
| `sensor.<vehicle>_average_consumption` | Average consumption in l/100 km (only with the fuel log switched on). Attributes `tank_liters` and `estimated_range_km` once a tank size is set |
| `sensor.<vehicle>_average_fuel_cost` | Fuel cost per 100 km, in your Home Assistant currency (only with the fuel log switched on) |
| `sensor.<vehicle>_costs_this_year` | Sum of the costs in the history for the current calendar year, with the total and the last 12 months as attributes |
| `binary_sensor.<vehicle>_needs_attention` | On when anything is soon or overdue |

The exact IDs depend on your language and the vehicle name, check **Settings → Devices & services → Garage**.

## Services

| Service | What it does |
| --- | --- |
| `garage.set_odometer` | Records the odometer of a vehicle (`vehicle`: name, plate or ID; `km`) |
| `garage.set_insurance_start` | Confirms the odometer reading at the start of the insurance year (`vehicle`, `km`) and recalculates the annual mileage |
| `garage.add_fuel` | Adds a fuel stop (`vehicle`, `km`, `liters`; optional `date`, `price`, `full`, `missed`, `note`). `missed: true` means a stop before this one was forgotten, so that stretch is left out of the consumption |
| `garage.import_receipt` | Reads a receipt file (`vehicle`, `file`) and adds it to the fuel log, see [Receipts by folder or automation](#receipts-by-folder-or-automation) |
| `garage.scan_receipts` | Reads new files in the receipt folders right now |
| `garage.complete_item` | Marks an item as done: `item` is `TÜV`, `Service`, `Tires`, `Insurance`, the name of a tire set or of a custom item. For new tires `next_date` is the date they were made. Optional `date`, `km`, `next_date`, `next_km`, `cost`, `note` |

Example, from an automation that runs when you fill up and enter the odometer in the app:

```yaml
action: garage.set_odometer
data:
  vehicle: Passat
  km: "{{ states('input_number.passat_km') | int }}"
```

## Fuel receipts

Open **Add fuel stop** in the fuel log and tap **Read receipt (PDF or photo)**. Garage reads the file on your Home Assistant,
fills in **date, liters and total price** and leaves the rest to you: the odometer is not on the receipt, so it keeps the current
reading until you change it. Nothing is saved until you tap **Save**, and the file itself is not kept.

How a receipt is read, in this order:

1. **Text in the PDF.** Works offline and covers most fuel apps (tested with PACE Drive). It looks for the date, "Menge … L" / "… Liter"
   and "Gesamt / Total … EUR".
2. **Text recognition on your server (optional).** If the Python package `rapidocr-onnxruntime` is installed in the Home Assistant
   environment (about 90 MB), pictures are read locally. Garage does not install it, because it does not exist for every platform
   (not for Home Assistant OS, for example).
3. **Your AI integration (optional, off by default).** In the cog menu, under **Read receipts with AI**, pick an *AI Task* entity of Home
   Assistant (for example from Google Gemini, OpenAI, Anthropic or a local Ollama). Receipts that are only a picture are then
   read by it. **The picture of the receipt goes to the provider of that integration**, and AI can misread, so check the values.
   Needs an entity that supports attachments.
4. **Otherwise** the date is taken from the file name (for example `..._16_12_2026_...pdf` or `IMG_20261216_...jpg`) and you type liters and price.

Photos (JPG and PNG) are shrunk in the browser before they are sent. They are always a "picture", so they need step 2 or 3.

| Receipt | Result |
| --- | --- |
| PACE Drive (PDF with text) | date, liters, total price (step 1) |
| Tankstar (the PDF is only a picture) | all three with step 2 or 3, otherwise the date from the file name |
| Other apps | date, liters and total if the PDF contains text like the above |

Garage needs the small package `pypdf`, which Home Assistant installs by itself.

## Receipts by folder or automation

Garage can read receipts on its own. There are two ways to hand them over: **a folder** (drop a file) or **the service `garage.import_receipt`** (from an automation).
Both need the fuel log to be switched on for the vehicle (*Edit → Fuel log*) and the vehicle to have an odometer reading.

### Way 1: a folder per vehicle

For every vehicle with the fuel log on, Garage creates `/config/garage_receipts/<vehicle name>/`. Put a PDF, JPG or PNG there and within 5 minutes it is read like in the
form and added to the fuel log. The folder tells Garage which vehicle the receipt belongs to.

How to get a file into the folder:

- **Home Assistant OS:** install the add-on **Samba share** (or *File editor* / *Studio Code Server*). The folder then shows up as `config/garage_receipts/<vehicle>` in
  Windows Explorer, on the Mac, or in the add-on's file browser. Copy the receipt there.
- **Tankstar and other portals:** download the PDF as usual and move it into the folder. No mail needed.
- **From your phone:** the Companion app cannot write into `/config` directly. Use Samba from the phone's file manager, or use the **Read receipt** button in the card.

What happens next:

- **Done files** move to `erledigt/`, **unreadable ones** to `fehler/` (inside the vehicle's folder). A receipt that is already in the fuel log (same date, liters and price) is not added twice.
- **The odometer is not on the receipt.** The stop gets the vehicle's current odometer reading and the note "odometer estimated", so you can correct it in the fuel log.
- **Nothing is added** if liters or price are missing (the date falls back to the file name, then to the file's date). Garage tells you in a Home Assistant notification. Pictures need the text recognition or the AI setting, see [Fuel receipts](#fuel-receipts).
- Every file creates a notification and fires the event `garage_receipt_imported` (`vehicle`, `file`, `result` = `imported`, `duplicate` or `failed`).

### Way 2: the service

```yaml
action: garage.import_receipt
data:
  vehicle: Passat            # name, plate or ID
  file: /config/www/receipts/pace-2026-12-16.pdf   # a file under /config, or in a folder from allowlist_external_dirs
```

The file stays where it is. Instead of `file` you can pass the receipt itself as Base64 text in `data` (and a `filename`). That is what the mail example below uses.

### Receipts from e-mail (for example PACE Drive)

Garage does not fetch mail itself, but Home Assistant's own **IMAP** integration can hand the attachment over. Set up the IMAP integration for the mailbox that gets the receipts
(*Settings → Devices & services → Add integration → IMAP*; for Gmail you need an app password), then create an automation like this. The sender and subject below are those of a real
PACE Drive mail ("Dein Tankbeleg vom …", from `no-reply@connectedfueling.com`, the PDF is attached as `receipt.pdf`). The automation itself was **not run against a real mailbox yet**:
adjust the vehicle and watch the first runs in the automation's trace. The mail body has the date and the amount but no liters, so Garage reads the attached PDF.

```yaml
alias: PACE Drive receipt to Garage
triggers:
  - trigger: event
    event_type: imap_content
    event_data:
      sender: "no-reply@connectedfueling.com"
conditions:
  - condition: template
    value_template: "{{ 'Tankbeleg' in trigger.event.data['subject'] }}"
actions:
  - repeat:
      for_each: >-
        {{ trigger.event.data['parts'].items()
           | selectattr('1.content_type', 'eq', 'application/pdf')
           | map(attribute='0') | list }}
      sequence:
        - action: imap.fetch_part
          data:
            entry: "{{ trigger.event.data['entry_id'] }}"
            uid: "{{ trigger.event.data['uid'] }}"
            part: "{{ repeat.item }}"
          response_variable: pdf
        - action: garage.import_receipt
          data:
            vehicle: Passat
            data: "{{ pdf['part_data'] }}"
            filename: "pace-{{ trigger.event.data['uid'] }}.pdf"
```

If that does not work out, use a mail rule or an add-on that saves attachments into `/config/garage_receipts/<vehicle>/`, and way 1 does the rest.

### If nothing happens

| Symptom | What to check |
| --- | --- |
| No folder appears | The fuel log must be on for the vehicle. Reload the integration or restart Home Assistant once after updating. |
| The file stays in the folder | Wait up to 5 minutes, or run the service `garage.scan_receipts` (Developer tools → Actions). |
| The file is in `fehler/` | See the notification: liters or price not found, no odometer reading, or the file is too large (limit 3 MB) or not a PDF/JPG/PNG. A picture-only receipt needs the AI setting. |
| The file is in `erledigt/` but there is no new stop | It was a duplicate (same date, liters and price), see the notification. |
| `garage.import_receipt` says the path is not allowed | Move the file under `/config`, or add the folder to `allowlist_external_dirs` in `configuration.yaml`. |
| The odometer of an imported stop is wrong | Expected, the receipt has none. Tap the stop in the fuel log and correct it. |

## Events and notifications

Every reminder fires the event `garage_reminder` with `vehicle`, `item`, `kind` (`soon` or `overdue`) and the texts,
so you can also use it in automations (smart speaker, light, ...). Reminders sent to a phone with the Companion app
are grouped under "Garage".

## Roadmap

- Link to Task Board: create a task when an item becomes due

## Contributing

See [CONTRIBUTING](CONTRIBUTING.md). Translations, ideas and bug reports are welcome.

## License

[MIT](LICENSE)
