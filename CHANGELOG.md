# Changelog

## 0.14.3

- **Fixed:** The start kilometers of the insurance year now also set the current odometer, if they are higher than the stored one. This applies when you confirm them at the start of a new insurance year and when you change them by hand in the vehicle. A lower value leaves the odometer as it is. A vehicle whose odometer comes from a sensor keeps the sensor's value.

## 0.14.2

- **Changed:** Open pages no longer reload by themselves after an update. Every card, including the view card and the mini display, shows **New version available** with a **Reload** button; one tap updates all cards. The button shows up from the next update on: pages still running 0.14.1 reload by themselves one last time.
- **Fixed:** A single item with broken data could stop the reminders for all other items. Now only that one notification is skipped and written to the log.
- **Fixed:** If the date to switch insurer had passed, the reminder said "in -3 days". It now says how many days ago the deadline was.
- **Changed:** The messages about automatically imported receipts now come in German or English, as chosen in the settings. Before, they were always in English.
- **Changed:** The installation guide uses the Marketplace, the new name of HACS since Home Assistant 2026.11, with a button that opens Garage directly.

## 0.14.1

- **New: back to the menu.** After **OK** in a category you return to the settings menu and can open the next one, without opening the dialog again. Every category is saved right away. **Done** closes the dialog.

## 0.14.0

- **Changed: new settings menu, the same in all my integrations.** Task Board, Garage, Valve Watch and Lebensretter now share one structure. If you know one, you know them all. You find it under **Settings → Devices & services → Garage → Configure**.
- **Changed:** The menu always starts with **General** and **Notifications**. After that come the categories only Garage has: **Tires**, **Fuel log and receipts**. Each category is saved on its own.
- **Changed:** Setting up the integration follows the same pattern everywhere: it only asks for what is needed, everything else can be changed later. All your existing settings are kept.
- **Changed:** The settings have moved out of the card. The cog in the Garage card now takes you to the integration, where you press **Configure**. Only administrators see the cog and can change the settings. Your vehicles stay in the card as before.
- **New:** Language and card design can be chosen right when you add Garage. Both are preset, so you can simply continue.

## 0.13.0

- **New:** With the fuel log on, the top of the history shows the costs of **Fuel**, **Maintenance** and **All** side by side (this year, last 12 months, total). The fuel costs are the prices of the fill-ups; the single fill-ups stay in the fuel log. With the fuel log off, the history looks as before.
- **Changed:** With the fuel log on, the sensor *Costs this year* and the "this year" amount on the vehicle line include the fuel costs. The sensor gets the attributes `maintenance_this_year` and `fuel_this_year` for the split. With the fuel log off, nothing changes.

## 0.12.1

- **Changed:** The card now manages its subscription to the data itself. It subscribes again every time the connection to Home Assistant is back and tries again every 5 seconds while the integration is still starting, so after a restart it no longer depends on a later update to get its data. The same goes for the card editor and the language files. A card that stayed stuck after a restart could not be reproduced in a test Home Assistant, so this is a safeguard.
- **Changed:** The cards are registered only after Home Assistant has defined its own elements, so a page loaded during a restart does not show a configuration error.
- **Changed:** Example texts in the service descriptions use the invented vehicle "Family car".

## 0.12.0

- **New:** A second design for the card, **Modern**. Every item is a card with an icon and a colored edge, the top shows the state of the vehicle ("All in order", "2 due soon", "1 overdue"), the buttons sit at the bottom. The classic design stays the default and is unchanged.
- **New:** *Card design* in the settings (cog) and a *Design* option in the editor of the Garage card and the view card (`design: auto | classic | modern`, default `auto` = as in the settings), so the wall display can keep another design than the phone.
- **Changed:** With the Modern design and *Show what is due next first* on, the items are grouped into **Due soon** (overdue first) and **All good**. The tires always stand apart below, separated by a thin line, sorted by due date among themselves, and still count in the state at the top. Off: fixed order, as before. On a wide card, vehicles are still shown side by side.
- **Changed:** The insurance date says **"Switch by 30/11/2027"** (German: "Wechseln bis 30.11.2027") instead of "Target:" in both designs and in the view card. Inspection, service and mileage keep "Target".

## 0.11.1

- **Fixed:** The card compared itself to a version number that had not been updated since 0.9.1, so it always thought it was outdated. It now reads its version from the address it was loaded from and can no longer get out of sync. The automatic reload after an update works again.
- **Changed:** The notice "The card was updated. Please reload." and its button are gone. The card still notices an update in the background and reloads the page by itself when nobody is typing or editing.

## 0.11.0

- **New:** **Tank size** per vehicle (optional, in the vehicle form under *Fuel log*). Without it everything works as before.
- **New:** With the tank size the fuel log shows the **estimated range** on a full tank (tank size divided by your average consumption, rounded to 10 km) and, for every full tank, the **estimated amount left before refuelling** (tank size minus the liters you filled in). Both are estimates, the card says so. The consumption sensor has the new attributes `tank_liters` and `estimated_range_km`.
- **New:** **Warning** after saving a stop with more liters than fit in the tank (5 % tolerance). The stop is saved anyway.
- **New:** **"I missed a fuel stop before this one"** in the fuel stop form (and `missed` in `garage.add_fuel` and `garage/save_fuel`). The consumption of that stretch is left out, so a forgotten stop no longer skews the average. The next full tank starts a new stretch from there.
- Note: a half-empty tank before a full fill never skewed the consumption, it is worked out from one full tank to the next. Only a partial fill logged as "full tank" or a forgotten stop did, and the new switch covers the second case.

## 0.10.0

- **New:** All-season tires in the tire change. In the vehicle form you choose what you drive in summer, summer or all-season tires. They alternate with the winter tires, so the change reminders work as before and say "all-season tires" instead of "summer tires".
- **New:** Option **All-season tires all year**: no change, no reminder. The tire inventory still marks the all-season set as mounted.
- **Changed:** The tire inventory marks the right set as mounted for all of this. Existing vehicles keep working unchanged (summer tires in summer).

## 0.9.1

- **Fixed:** After an update the browser sometimes still showed the old card, because Home Assistant caches the start page together with the card address. Home Assistant now gets a tiny loader with a fixed address (`/api/garage/card.js`, never cached) that always points to the current card.
- **New:** A page that is already open (for example a wall tablet) reloads itself once after a restart with a new version, but never while you are typing, a form is open, or the dashboard is being edited.

## 0.9.0

- **New:** **Receipts by folder.** Garage creates `/config/garage_receipts/<vehicle>/` for every vehicle with the fuel log on. PDFs and photos put there are read every 5 minutes and added to the fuel log. Done files move to `erledigt/`, unreadable ones to `fehler/`, duplicates are skipped. The odometer is not on a receipt, so the current reading is used and noted ("odometer estimated").
- **New:** Services `garage.import_receipt` (`vehicle`, plus `file` or the receipt as Base64 in `data`, so a mail attachment from the IMAP integration can be passed on) and `garage.scan_receipts`, and the event `garage_receipt_imported`. Every file also creates a Home Assistant notification.

## 0.8.0

- **New:** **Warnings for odd fuel stops.** After saving a fuel stop the card shows a hint (the stop is saved anyway) when the odometer is lower than at a neighbouring stop or jumps by more than 3,000 km, when the consumption is more than 1.5 times or less than 0.6 times your average (often a missed stop), or when the price per liter looks off (below 0.5 or above 4.0, or more than 40 % away from the last stop). The WebSocket answer of `garage/save_fuel` has a `warnings` list.

## 0.7.0

- **New:** **Export CSV.** The fuel log has an **Export CSV** button (date, odometer, liters, total price, price per liter, full tank, l/100 km, note), and the history has a download button (date, entry, odometer, cost, note). The file opens in Excel or LibreOffice: with a German Home Assistant it uses `;` and decimal commas, otherwise `,` and decimal points. Notes that start with `=`, `+`, `-` or `@` are defused so they are never read as formulas.
- **New:** WebSocket command `garage/export_csv`.
- **Changed:** The server-side size limit for receipts is now 3 MB (it fits the WebSocket limit once encoded); the card already rejected files over 2.5 MB.

## 0.6.1

- **New:** **Photos of receipts** (JPG, PNG) can be read like PDFs. The card shrinks them before sending.
- **New:** Setting **Read receipts with AI** in the cog menu (off by default). Pick an *AI Task* entity of Home Assistant and receipts that are only a picture, such as Tankstar, are read by it. The picture goes to the provider of that integration.

## 0.6.0

- **New:** **Fuel log** per vehicle, switched on under *Edit → Fuel log*. The card gets a "Fuel log" section with the average and the last consumption, the cost per 100 km, the latest fuel stops and a button **Add fuel stop** (date, odometer, liters, total price, full tank yes/no, note). Tap a stop to change or delete it.
- **New:** Consumption is worked out from one full tank to the next. Partial fills in between count towards the next full tank, so forgetting a full tank only skews one interval.
- **New:** Service `garage.add_fuel` and the sensors **Average consumption** (l/100 km) and **Average fuel cost** (per 100 km) for vehicles with the fuel log on.
- **New:** Setting **Show fuel log** in the cog menu. Off hides the fuel log on all cards and in the vehicle editor (entries are kept).
- **New:** **Read receipt (PDF)** in the form for a new fuel stop (tested with PACE Drive and Tankstar). Date, liters and total price are filled in for you to check. Picture-only receipts need the optional text recognition (`rapidocr-onnxruntime`), otherwise only the date from the file name is used. Adds the requirement `pypdf`, and the WebSocket command `garage/parse_receipt`.
- **Changed:** A fuel stop with a higher odometer reading also updates the odometer (and so the forecast). A back-dated stop with a lower reading leaves it alone.
- **Changed:** English and German texts for all of the above. The read-only view card shows the fuel log too, without the buttons.

## 0.5.0

- **New:** **History** per vehicle. The card has a History button next to each vehicle: everything that was ticked off, newest first, with date, odometer, cost and note. Entries can be corrected or deleted, and **Entry** adds things that are not a due item (a repair, a battery, a car wash).
- **New:** **Costs.** "Done" (and "New tires") now asks for an optional cost and a note. The history shows the costs for this year, the last 12 months and in total, and the vehicle line shows this year's costs. The currency comes from the Home Assistant settings.
- **New:** Sensor **Costs this year** per vehicle (device class monetary), with the total and the last 12 months as attributes.
- **New:** `garage.complete_item` accepts `cost`. New WebSocket commands `garage/history`, `garage/add_history`, `garage/update_history` and `garage/delete_history`.
- **Changed:** The history keeps the newest 200 entries **per vehicle** (it used to be 500 for all vehicles together). Deleting a vehicle now deletes its history too; leftover history of vehicles deleted earlier is removed on the next start.

## 0.4.1

- **Fixed:** The "Made in" year list of a tire set started at the current year, so older tires could only be set through the DOT number. It now reaches 20 years back and stops at the current year, newest first.
- **Changed:** The DOT field has a hint right under it (where to find the number, what the digits mean) and answers while you type: "Filled in: made June 2021", or an explanation if the number does not fit (week above 53, year in the future). Only digits are accepted.
- **Changed:** The DOT field now comes before the month and year, because it fills them in.

## 0.4.0

- **New:** Third card **Garage view** (`custom:garage-view-card`): the same overview as the Garage card, but read-only. No cog, no edit, no odometer entry, no "Add vehicle", and tapping does nothing. It is meant for wall displays and for family members who should only look. All settings (order, language, reminders and so on) come from the Garage card, so there is nothing to keep in sync.

## 0.3.7

- **New:** On a wide card (about 700 px and more, for example a wide section or a panel view) **two vehicles are shown side by side**. On narrow cards, and with only one vehicle, nothing changes.

## 0.3.6

- **Changed:** The tire change row now says "Change in 4 months" on the right, and the date ("Summer tires from 15/04/2027") is underneath.

## 0.3.5

- **New:** Setting **Show what is due next first** in the cog menu. On (default): the most urgent item of each vehicle is at the top. Off: fixed order (inspection, service, insurance, custom items), with the tires always at the bottom.
- **Changed:** Better order in the card. Inspection, service, insurance and custom items come first. The tire change and the tire sets are in their own tinted section "Tires" below them.

## 0.3.4

- **Changed:** All bars now **fill up** as the due date or kilometre count comes closer (they used to shrink). Full means due, and red means overdue.

## 0.3.3

- **Changed:** The mini display now looks like the standard tiles: the icon sits in a round, tinted circle (green, orange or red).
- **Fixed:** Opening the settings in the card showed the word "null" at the top right.
- **Fixed:** In the settings, the month names of the tire change dates were cut off. They are shown short now (Oct, Apr).
- **Changed:** The mini display says "Tire change" instead of "Tires: winter tires on".
- **Docs:** Screenshots in the README (made with invented example vehicles).
- **Changed:** When everything is fine, the mini display now also shows what is coming up next, e.g. "Next: Service in 1 month". It still follows the option **Show next due items**.

## 0.3.2

- **Changed:** The bar of the insurance mileage now shows how much you have driven (27,782 of 40,000 km = 70 % full), so it matches the text.
- **Changed:** The insurance switch row is simply called "Insurance". The deadline stays underneath.

## 0.3.1

- **Fixed:** An empty orange bar showed at the top of the card. It is the "reload" notice, which should be hidden unless the card is out of date.

## 0.3.0

- **New:** **Tire inventory** per vehicle. In the vehicle form (section **Tire inventory**) you add every tire set you own: name, type (winter, summer, all-season), size and the **month they were made**. The DOT number from the sidewall fills the month for you (2321 = week 23 of 2021).
- **New:** The card shows every set with its age and the date it reaches the maximum age, marks the mounted set, and warns **90 days before** the limit and when it is passed (also as a notification and as the `garage_reminder` event). The default maximum age is **6 years**, set in the cog menu, and can be changed per set. A set you threw away can be ticked off as "not in stock".
- **New:** **New tires fitted:** tick it off and enter the month the new tires were made, the age starts again. `garage.complete_item` accepts the name of a tire set, with the production date as `next_date`.
- **Changed:** The separate settings dialog under **Configure** is gone. It had plain text fields for the dates and a time field with seconds. All settings are now in the cog menu of the card.

## 0.2.0

- **Changed:** The inspection (TÜV / HU) is tied to a **month**, not a day. In the vehicle form and when you tick it off you pick a month and a year. The card and the notifications say "Due in March 2027". An existing date is kept and counts until the end of its month. `garage.complete_item` still takes a full date for `next_date`, it is rounded to the end of the month.
- **New:** **Start odometer at the new insurance year.** When the insurance year rolls over, the card shows the task "Start odometer" (and sends one notification). Enter the reading of the first day, and the annual mileage is recalculated. Until then Garage uses an estimate from the odometer history. New service `garage.set_insurance_start`.
- **New:** People in the vehicle form and in the settings have their **profile picture** (or their initial).
- **Fixed:** Tire dates (and the other settings) changed under **Configure** now show up in an open card at once. Before, the card could keep showing the old dates until the page was reloaded.

## 0.1.1

- **New:** Settings are now in the card. Press the cog at the top of the card: reminder time as a normal time field, warning lead times, the tire change dates and the insurance deadline as month and day pickers, and the phone for each person as a list. Changes apply at once, the integration no longer reloads when you save.
- **Changed:** The insurance deadline in the vehicle form is a month and day picker instead of a text field (`MM-DD`).
- The settings dialog under **Configure** still works and points to the card.

## 0.1.0

First version.

- **New:** Vehicle card with inspection (TÜV), service, custom items (for example an oil change), winter/summer tire change and insurance (annual mileage limit and switch date).
- **New:** Forecast from the odometer history or an estimated yearly mileage, so kilometre-based items become "soon" at the right time.
- **New:** Odometer from an `input_number` or a distance sensor, or typed into the card.
- **New:** Reminders per vehicle and person (soon, overdue, repeated), and the event `garage_reminder`.
- **New:** Mini display `custom:garage-badge`.
- **New:** Sensors per vehicle (odometer, next due, open items, insurance kilometres left) and a problem sensor.
- **New:** Services `garage.set_odometer` and `garage.complete_item`.
- English and German.
