# Using Garage

[← Back to the README](https://github.com/Teejay39/Garage/blob/main/README.md)

## What Garage tracks

- **Inspection (TÜV / MOT):** due **month** and interval (24 months by default), no day needed. Tick it off and the next month is set for you
- **Service:** due by date, by odometer or both (for example every 12 months or 15,000 km, whichever comes first)
- **Custom items** such as an oil change, brake fluid or a vignette, with their own date and/or kilometres
- **Tires:** only what you asked for, the change between winter and summer tires. The card knows the season from the date
  (winter tires from 15 Oct, summer tires from 15 Apr, both configurable under **Configure → Tires**) and warns when the wrong set is mounted.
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

## Ticking something off

Tap an item, press **Done** and confirm the date and the odometer. The next due date and kilometres are filled in from the interval, so one tap is usually enough.

<p align="center"><img src="images/card-done.png" alt="Ticking off a service" width="400"></p>

You can also enter what it cost and a short note. Both end up in the history.

## History and costs

Press **History** next to a vehicle to see everything that was done, newest first, with the date, the odometer, the
cost and the note. At the top are the costs for this year, the last 12 months and in total.
With the [fuel log](fuel.md) on, the top shows **Fuel**, **Maintenance** and **All** as separate rows; the fuel costs are the prices of the fill-ups.

- **Entry** adds something that is not a due item, for example a repair, a battery or new wiper blades.
- Tap an entry to correct the date, the odometer, the cost or the note, or to delete it.
- The currency is the one set in Home Assistant (**Settings → System → General**).
- Garage keeps the newest 200 entries per vehicle. When you delete a vehicle, its history goes with it.

The view card shows the history too, but read-only.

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

## Troubleshooting

**The card looks old after an update.** Restart Home Assistant after installing the update. Open dashboards then show **New version available**
on every card; tap **Reload**. If a card still looks old, reload the page with `Ctrl+Shift+R`
(in the mobile app: *Settings → Companion app → Debugging → Reset frontend cache*).

**No notification arrives.** Check that the vehicle has people selected (**Edit** in the card) and that each of them has a phone under
**Settings → Devices & services → Garage → Configure → Notifications**.
