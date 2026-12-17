# Changelog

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
