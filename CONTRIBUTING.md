# Contributing

Thanks for helping with Garage! Bug reports, ideas, translations and code are all welcome.

## Add a language

The card, its editor and the form texts live in plain JSON files, so a new language needs no code.

1. Open [`custom_components/garage/frontend/translations/en.json`](custom_components/garage/frontend/translations/en.json)
   and save a copy as `<language>.json` in the same folder, for example `fr.json` or `pt-br.json`
   (the lower case language code Home Assistant uses).
2. Translate the **values**. Keep the keys and placeholders like `{name}`, `{n}` or `{date}` as they are.
   Keys you leave out fall back to English.
3. Test it: set `language: fr` in the card.

Notifications and the integration's own settings are translated separately:

- `custom_components/garage/translations/<language>.json` (Home Assistant's settings dialogs and entity names)
- `custom_components/garage/i18n.py` (notification texts, currently German and English)

## Report a bug

Please open an issue. The Home Assistant version, the Garage version and the logs
(**Settings → System → Logs**, search for `garage`) help a lot.

## Code

- The integration is plain Python in `custom_components/garage/`, the card is one dependency-free JavaScript file.
- The date and kilometre logic is in `logic.py` and does not import Home Assistant, so it is easy to test.
- Keep the changes small and focused, and mention them in `CHANGELOG.md`.
- **Every release raises the version in all of these places together**, otherwise open dashboards do not notice the update:
  - `version` in `custom_components/garage/manifest.json`
  - `FRONTEND_VERSION` in `custom_components/garage/const.py`
  - `FALLBACK_VERSION` in `custom_components/garage/frontend/garage-card.js`

  Add a section for the new version at the top of `CHANGELOG.md`. A test fails if the three versions differ.
- Run the tests: `pip install -r requirements_test.txt`, then `pytest`. The workflow runs them on every push and pull request.
- The GitHub workflow `Validate` (hassfest, HACS and tests) must pass.
