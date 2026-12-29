# Fuel log and receipts

[← Back to the README](https://github.com/Teejay39/Garage/blob/main/README.md)

## Fuel log

- **Fuel log** (optional, per vehicle): log each fuel stop with odometer, liters and price. Garage works out the consumption
  from one full tank to the next (l/100 km, last stop and average) and the fuel cost per 100 km. The odometer is updated too
- **Tank size** (optional, per vehicle): shows the estimated range on a full tank and the estimated amount left before each refuelling, and warns when more liters are logged than fit in the tank. A **"missed a fuel stop"** switch on a stop keeps a forgotten stop from skewing the average
- **Plausibility hints:** a fuel stop that looks odd (odometer goes down or jumps, very high or low consumption, strange price per liter) is saved, but the card tells you to check it
- **CSV export:** the fuel log and the history of a vehicle can be downloaded as a CSV file for Excel or LibreOffice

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
3. **Your AI integration (optional, off by default).** Under **Settings → Devices & services → Garage → Configure → Fuel log and receipts**, in **Read receipts with AI**, pick an *AI Task* entity of Home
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
- Every file creates a notification in the language chosen in the settings and fires the event `garage_receipt_imported` (`vehicle`, `file`, `result` = `imported`, `duplicate` or `failed`).

### Way 2: the service

```yaml
action: garage.import_receipt
data:
  vehicle: Family car            # name, plate or ID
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
            vehicle: Family car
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
