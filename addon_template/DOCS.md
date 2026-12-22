# Add-on Template

A working add-on to build a new one from. It has a web page in the Home
Assistant sidebar, a live link to Home Assistant, its own sensors, saved
settings and diagnostics, so a new add-on only needs its own work adding.

## Using it

1. Install the add-on and start it. Open it from the sidebar. On a phone (up
   to 640 px wide) the tabs are in a bar along the bottom.
2. **Overview** shows what it's doing in a banner at the top: its status,
   the example entity's reading and the example option. Each tab has one;
   Settings › **Appearance** switches them to plain cards (**Basic**), and has
   light or dark (Auto, Light, Dark or Sunset; with Sunset, day and night
   touches: a sun or moon on the banner): one
   self-contained block (`// ---------- light or dark`) at the end of
   `src/static/index.html`, plus a line at the top of `<head>`.
   Settings › **Seasonal look** (on) gives every tab's banner a theme for
   each month (New Year to Christmas), with a chip in the title bar: each
   one's month can be changed or turned off, and two extras (a picture on
   each card, a scene at the bottom of the page) each have a switch. It's one self-contained block
   at the end of `src/static/index.html` (`SEASONS`), with
   `SEASON_DEFAULTS` in `src/app_settings.py`; it decorates the element
   marked `data-season-hero` (every tab's banner; the hat only on the first), and adds
   `data-season` and `--season-slot` to the page for anything else you want to colour.
   Clicking the seasonal icon on a banner plays an easter egg for that theme (fireworks, hearts,
   petals, an egg hatching, a bee, a butterfly, a wave and crab, shooting stars, falling apples, a
   ghost and bat, rockets and Catherine wheels, Santa's sleigh); 5 quick clicks play a bigger one,
   and with reduced motion the icon just nods. That's the `EGG` part of the block: scenes painted
   on a canvas over the page, one `PLAY` function per theme (what happens when), with the pictures and
   the particles above them; keep the literal 360 out of the page if an add-on's tests look for it.
3. **Settings** has the example entity picker: type to search Home
   Assistant's entities, pick one, and its reading appears on the Overview
   and updates live.
4. **Diagnostics › Health** shows the version, uptime and the link to Home
   Assistant; anything wrong also turns the dot next to the title amber or
   red. **Diagnostics › Debug** has the log level (kept after a restart),
   recent log lines, a diagnostics bundle to download and a restart button.

It posts two sensors to Home Assistant, `sensor.addon_template_status` and
`sensor.addon_template_ticks`. They show as unavailable while the add-on is
stopped.

### Options

- **Example option:** shown on the Overview. Replace it with your own.

## Making it your own

Where everything lives (all under this folder):

| What | Where |
| --- | --- |
| Name, version, options and their schema | `config.yaml` (labels in `translations/en.yaml`) |
| Reading the options | `src/config.py` |
| Your add-on's work | `worker()` in `src/__main__.py` (start more tasks next to it) |
| What the web page shows | `src/shared_state.py` (the state) and `renderState()` in `src/static/index.html` |
| Web page and API | `src/static/index.html` and `src/api.py` |
| The Settings and Diagnostics lists | `setupRows()` in `src/static/index.html` |
| Home Assistant: entities to follow, service calls | `src/ha_link.py` (`ENTITY_KEYS`, `call_service()`, `query()`) |
| Sensors the add-on posts to Home Assistant | `src/ha_entities.py` (`SENSORS` and `values()`) |
| Settings made on the web page | `src/app_settings.py` |
| Logs, diagnostics, restart | `src/debug_tools.py`, `src/log_filters.py` |
| Python packages | `requirements.txt` (tests: `requirements-dev.txt`) |
| Tests | `tests/` (`python -m pytest tests/`) |
| Icons | `icon.png` (128×128) and `logo.png` (250×100); the sidebar icon is `panel_icon` in `config.yaml` |

Some recipes:

- **Add an option:** add it under `options` and `schema` in `config.yaml`,
  give it a name and description in `translations/en.yaml`, and add a field
  with a default to `Config` in `src/config.py`.
- **Follow another entity:** add a key to `ENTITY_KEYS` in `src/ha_link.py`
  (with the domains it may be), a `<span class="picker" data-key="...">` on
  the Settings tab, and handle it in `entity_changed()` in
  `src/__main__.py`.
- **Add a setting:** a `<div class="card">` with an `<h2>` on the Settings
  tab, under a `section-title`, then a line for it in that list in
  `setupRows()` in `src/static/index.html` (`t`: the h2's text, an `id`,
  an `icon` from `ROW_ICON`, and `sum`: what its row says while folded).
  **Everyday** is for what people change now and then; **Advanced** is
  folded (`foldRows`) for what's set once.
- **Say how to fix a problem:** in `currentIssues()`, give an issue a third
  item, its fix: `{label, go: 'settings:<row id>'}` opens that setting,
  `{label, post: '<api path>', body}` does it with a POST, `{label, href}`
  opens a Home Assistant page (`fixButton()`).
- **Undo a change:** after saving it, `undoToast('Deleted', async () => {...})`
  shows the message with **Undo** for 10 seconds; the function puts it back.
- **Colours for text:** use `var(--link)`, `--ok-t`, `--warn-t`, `--err-t`
  and `--info-t` for text in the accent colours (a darker shade in light
  mode, readable on a white card); `--primary`, `--ok`... for fills.
- **Do something in Home Assistant:**
  `await link.call_service("light", "turn_on", target={"entity_id": "light.hall"})`.
- **Post another sensor:** add it to `SENSORS` in `src/ha_entities.py` and
  give its value in `values()`. Use `device_class`, `state_class` and
  `unit_of_measurement` so Home Assistant records it properly.
- **Show something new on the page:** add a field to `SharedState`, set it
  in your code, and show it in `renderState()`. Changes are pushed to the
  page within a second. For something on its own tab, add a `<section>`
  and a tab button, and load it in `refreshTab()`.
- **Search** (top right, `/` or Ctrl+K) reads the page when it's opened:
  each card's `h2`, each row of a list, and each `.row` with a `.grow`
  label and a control in it can be found and gone to, with no more to do.
  Keep labels short (80 characters or less) and put explanations in a
  `.note`, which is searched too.
- **Add an API call:** a handler in `src/api.py` and a route in
  `create_api_app()`; call it from the page with `api('your/path')`.

The page follows Home Assistant's theme (light or dark) when opened from the
sidebar, and works on a phone.

## Issues: automatic triage

Every new issue in the repository is read by an AI model with the add-on's
README, its source files and latest changes, and gets a comment: what kind
of issue it is, what's missing, the likely cause and a suggested fix, plus
labels (bug, enhancement or question, and the add-on's folder). It's
`.github/workflows/issue-triage.yaml`, with the prompt built by
`.github/scripts/triage_prompt.py`; it finds the add-ons by their
`config.yaml`, so a new add-on is covered as soon as it's in the
repository. Keep the README's how-to (what it needs, how to set it up,
troubleshooting) and each `src/` file's first docstring line up to date:
they're what it works from.

It works with any OpenAI-compatible chat completions API. Set it up under
the repository's **Settings › Secrets and variables › Actions**: the secret
`TRIAGE_API_KEY` (the provider's API key), and the variables
`TRIAGE_API_URL` (its URL ending `/chat/completions`) and `TRIAGE_MODEL`.
Until all three are set it skips, without failing. **Actions › Issue triage
› Run workflow** triages an issue again. In another repository, copy those
two files and set the same secret and variables.

## Releasing a change

1. Make the change, and bump `version` in `config.yaml`.
2. Add an entry at the top of `CHANGELOG.md`: `## X.Y.Z — Title`, then
   bullets starting **Feature:**, **Improvement:**, **Fix:**, **Change:** or
   **Docs:**.
3. Commit, tag it `addon_template-X.Y.Z` (the add-on's folder name and
   the version, as other add-ons share this repository), and push the
   branch and the tag. The Builder workflow builds and publishes the image;
   Home Assistant then offers the update.
