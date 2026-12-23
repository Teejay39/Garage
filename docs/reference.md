# Reference: entities, services and events

[← Back to the README](https://github.com/Teejay39/Garage/blob/main/README.md)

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
| `sensor.<vehicle>_costs_this_year` | Sum of the costs in the history for the current calendar year, with the total and the last 12 months as attributes. With the fuel log on, the fuel costs are included; the attributes `maintenance_this_year` and `fuel_this_year` show the split |
| `binary_sensor.<vehicle>_needs_attention` | On when anything is soon or overdue |

The exact IDs depend on your language and the vehicle name, check **Settings → Devices & services → Garage**.

## Services

| Service | What it does |
| --- | --- |
| `garage.set_odometer` | Records the odometer of a vehicle (`vehicle`: name, plate or ID; `km`) |
| `garage.set_insurance_start` | Confirms the odometer reading at the start of the insurance year (`vehicle`, `km`) and recalculates the annual mileage |
| `garage.add_fuel` | Adds a fuel stop (`vehicle`, `km`, `liters`; optional `date`, `price`, `full`, `missed`, `note`). `missed: true` means a stop before this one was forgotten, so that stretch is left out of the consumption |
| `garage.import_receipt` | Reads a receipt file (`vehicle`, `file`) and adds it to the fuel log, see [Receipts by folder or automation](https://github.com/Teejay39/Garage/blob/main/docs/fuel.md#receipts-by-folder-or-automation) |
| `garage.scan_receipts` | Reads new files in the receipt folders right now |
| `garage.complete_item` | Marks an item as done: `item` is `TÜV`, `Service`, `Tires`, `Insurance`, the name of a tire set or of a custom item. For new tires `next_date` is the date they were made. Optional `date`, `km`, `next_date`, `next_km`, `cost`, `note` |

Example, from an automation that runs when you fill up and enter the odometer in the app:

```yaml
action: garage.set_odometer
data:
  vehicle: Family car
  km: "{{ states('input_number.family_car_km') | int }}"
```

## Events and notifications

Every reminder fires the event `garage_reminder` with `vehicle`, `item`, `kind` (`soon` or `overdue`) and the texts,
so you can also use it in automations (smart speaker, light, ...). Reminders sent to a phone with the Companion app
are grouped under "Garage".
