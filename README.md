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

<sub>All pictures show invented sample data.</sub>

## Features

- **Inspection, service and your own items** (oil change, vignette, ...) by date, by kilometres or both, with a **forecast** from your odometer history
- **Tires:** the winter/summer (or all-season) change by season, plus a **tire inventory** that warns when a set gets too old
- **Insurance:** annual mileage limit with a warning in time, and the date to switch insurer
- **Fuel log** with consumption, cost per 100 km, estimated range, plausibility hints and **receipt import** (PDF, photo, folder, e-mail), see [Fuel log and receipts](https://github.com/Teejay39/Garage/blob/main/docs/fuel.md)
- **History and costs:** everything you tick off is kept per vehicle, with an optional cost; CSV export
- **Reminders** to the people of a vehicle, as push notifications
- **Several vehicles**, two **designs**, a read-only **view card**, a **mini display**, **sensors** for automations and a visual card editor
- All data stays in Home Assistant and is part of every normal backup

More in [Using Garage](https://github.com/Teejay39/Garage/blob/main/docs/usage.md) and [Cards](https://github.com/Teejay39/Garage/blob/main/docs/cards.md).

## Installation

### Marketplace

The Marketplace is what HACS is called since Home Assistant 2026.11. Garage is not in its list yet, so you add it as a **custom repository**:

1. Click the button below and confirm that you want to add the repository
2. Click **Install**
3. Restart Home Assistant

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Teejay39&repository=Garage&category=integration)

Without the button: in the Marketplace choose **Add from link** and enter `https://github.com/Teejay39/Garage`.
Before Home Assistant 2026.11: HACS → three dots (top right) → **Custom repositories**, the same address, category **Integration**.

### Manual

1. Copy `custom_components/garage` to `/config/custom_components/garage`
2. Restart Home Assistant

## Setup

1. **Settings → Devices & services → Add integration → Garage** and choose language and card design
2. Edit your dashboard → **Add card → Garage**
3. In the card press **Add vehicle** and fill in what is relevant. Everything is optional, an item that is switched off or has no date is simply not shown.

The card loads itself, no dashboard resource needs to be added. After an update, open pages (for example a wall tablet) show **New version available** with a **Reload** button on every card, including the view card and the mini display. One tap reloads the page and updates all cards.

## Design

Click an image to see it large. Choose the design in the [settings](#settings), or for a single card with `design:` in the card editor, for example to keep the view card on a wall display classic. On a wide card, two vehicles stand side by side in both designs.

### Classic

The default: a list with colored bars. The tires have their own section at the bottom.

<p align="center"><a href="https://github.com/Teejay39/Garage/blob/main/docs/images/card-classic.png"><img src="docs/images/card-classic.png" alt="The Classic design" width="300"></a></p>

### Modern

Every item is a card with an icon, a colored edge (green, orange, red) and the bar. The top shows the state of the vehicle ("All in order", "2 due soon", "1 overdue", tires included), the buttons sit at the bottom. With *Show what is due next first* switched on, the items are grouped into **Due soon** (overdue first) and **All good**. The tires always stand apart below, separated by a thin line, and are sorted by due date among themselves.

<p align="center"><a href="https://github.com/Teejay39/Garage/blob/main/docs/images/card-modern.png"><img src="docs/images/card-modern.png" alt="The Modern design" width="300"></a></p>
<p align="center"><a href="https://github.com/Teejay39/Garage/blob/main/docs/images/card-modern-wide.png"><img src="docs/images/card-modern-wide.png" alt="The Modern design with two vehicles side by side" width="560"></a></p>

## Card options

| Option | Default | Meaning |
| --- | --- | --- |
| `title` | empty | Heading of the card |
| `vehicle` | all | Show only this vehicle (name, plate or ID) |
| `show_add` | `true` | Show the button to add a vehicle |
| `design` | `auto` | `auto` (as in the settings), `classic` or `modern` |
| `language` | `auto` | `auto`, `de` or `en`. Overrides the setting of the integration |

The read-only view card and the mini display are described in [Cards](https://github.com/Teejay39/Garage/blob/main/docs/cards.md).

## Settings

**Settings → Devices & services → Garage → Configure** opens a menu with four categories. The **cog** at the top of the card takes you there (only administrators see it). **OK** saves a category at once and brings you back to the menu, **Done** closes it.

<p align="center"><img src="docs/images/settings-menu.png" alt="The settings menu with its categories" width="400"></p>

### General

| Setting | Default | Meaning |
| --- | --- | --- |
| Language | Automatic | Card and notifications: automatic (same as Home Assistant), Deutsch or English |
| Card design | Classic | **Classic** is the list you know. **Modern** shows every item as a card, see [Design](#design). Applies to the Garage card and the view card |
| Show what is due next first | On | Within each vehicle the most urgent item is at the top. Off: fixed order (inspection, service, insurance, custom items). The tires always have their own section at the bottom. With the *Modern* design, on means the groups "Due soon" and "All good" |

### Notifications

| Setting | Default | Meaning |
| --- | --- | --- |
| Time of the reminders | 09:00 | Time of day the reminders are sent |
| Warn … days before | 30 | Lead time for items with a date |
| Warn … km before | 1000 | Lead distance for items with kilometres |
| When overdue: remind every … days | 7 | `0` = only once |
| Phone of each person | none | Pick the person's phone from the list, or type your own service. Empty = no notification |

### Tires

| Setting | Default | Meaning |
| --- | --- | --- |
| Winter tires from | 15 October | Day the winter tires are due (month and day) |
| Summer tires from | 15 April | Day the summer tires are due (month and day) |
| Maximum age of the tires in years | 6 | Age at which a tire set is reported as too old. Can be set per set |

### Fuel log and receipts

| Setting | Default | Meaning |
| --- | --- | --- |
| Show fuel log | On | Off hides the fuel log on the card and in the vehicle form. Your entries are kept |
| Read receipts with AI | off | An *AI Task* entity for receipts that are only a picture, see [Fuel log and receipts](https://github.com/Teejay39/Garage/blob/main/docs/fuel.md) |

Your vehicles stay in the card: you add, edit and tick them off there.
You choose the people to notify for each vehicle in the vehicle form. Notifications go to the phones you set here.

## More

- [Using Garage](https://github.com/Teejay39/Garage/blob/main/docs/usage.md): what is tracked, ticking items off, history and costs, when something becomes "soon" or "overdue", the forecast, troubleshooting
- [Cards](https://github.com/Teejay39/Garage/blob/main/docs/cards.md): all card options, the view card, the mini display, wide cards
- [Fuel log and receipts](https://github.com/Teejay39/Garage/blob/main/docs/fuel.md): fuel stops, importing receipts by form, folder, service or e-mail, troubleshooting
- [Entities, services and events](https://github.com/Teejay39/Garage/blob/main/docs/reference.md): for automations

## Contributing

See [CONTRIBUTING](https://github.com/Teejay39/Garage/blob/main/CONTRIBUTING.md). Translations, ideas and bug reports are welcome.
The only thing on the roadmap is a link to Task Board (a task when an item becomes due).

## License

[MIT](https://github.com/Teejay39/Garage/blob/main/LICENSE)

---

*This integration was built with the help of [Claude](https://claude.ai) by Anthropic.*
