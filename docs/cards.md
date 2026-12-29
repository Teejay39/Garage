# Cards

[← Back to the README](https://github.com/Teejay39/Garage/blob/main/README.md)

## Garage card

```yaml
type: custom:garage-card
title: Garage      # leave empty for no heading
vehicle: Family car    # only this vehicle (name, plate or ID); empty = all
show_add: true     # show the "Add vehicle" button
design: auto       # auto = as in the settings, classic or modern
language: auto     # auto, de or en
```

The design can be chosen per card, see [Design](https://github.com/Teejay39/Garage/blob/main/README.md#design).

### Wide cards

On a wide card (about 700 px and more, for example a wide section or the panel view) two vehicles are shown **side by side**, in both designs. On a narrow card they are stacked.

<p align="center"><img src="images/card-classic-wide.png" alt="Two vehicles side by side, Classic design" width="720"></p>
<p align="center"><img src="images/card-modern-wide.png" alt="Two vehicles side by side, Modern design" width="720"></p>

## View card

`custom:garage-view-card` shows the same overview as the Garage card, but **read-only**: no cog, no edit, no odometer entry, no "Add vehicle", and tapping an item does nothing. Use it on a wall display or for family members who should only look. Add it with **Add card → Garage view**, or by hand:

```yaml
type: custom:garage-view-card
title: Garage    # leave empty for no heading
vehicle: Family car  # empty = all vehicles
design: auto     # auto = as in the settings, classic or modern
```

All settings (design, order, language, reminders and so on) are made under **Settings → Devices & services → Garage → Configure**, so there is nothing to keep in sync. Only the design can be chosen per card as well. Two vehicles are shown side by side on a wide card, just like in the Garage card.

<p align="center"><img src="images/view-card.png" alt="The read-only view card" width="720"></p>

After an update of the integration it shows **New version available** with a **Reload** button, like the Garage card.

The view card only hides the buttons. It is not a permission system: anyone who can use your dashboards could still call the integration's services.

## Mini display

`custom:garage-badge` is a tiny read-only card that shows whether anything is due soon or overdue.
It is green when everything is fine (and then tells you what comes next), orange when something is due soon and red when something is overdue.

<p align="center"><img src="images/mini-display.png" alt="The mini display in its four states" width="560"></p>

The display updates by itself. After an update of the integration it shows **New version available** with a **Reload** button, like the big card.

Add it with **Add card**, search for `mini` or `Garage`, or by hand:

```yaml
type: custom:garage-badge
vehicle: Family car          # empty = all vehicles
show_next: true          # also show what is due next (when all is fine too)
icon: mdi:car-wrench
tap_action:
  action: navigate
  navigation_path: /lovelace/garage
```
