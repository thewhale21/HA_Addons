# Changelog

## 0.1.29 — Back sooner after a restart

- **Fix:** after Home Assistant had restarted a few times, the add-on took up to a minute to reconnect
  each time. It's back within a few seconds again, however often that's happened.
- **Fix:** an entity list's chosen one is marked whatever its setting is called.

## 0.1.28 — Drop-down lists in full

- **Fix:** drop-down lists of entities in Settings could be cut off at the bottom of
  their card. They open over the page now, upwards where there isn't room below.

## 0.1.27 — Seasonal surprises, smoother on phones

- **Improvement:** the seasonal surprises take much less work to draw, so they run more smoothly on phones.

## 0.1.26 — Seasonal surprises, redrawn

- **Improvement:** the seasonal surprises redrawn from scratch, all twelve and their big versions.

## 0.1.25 — Seasonal touches

- **Improvement:** one of the seasonal surprises grows more naturally, and only one of the big
  versions plays at a time.

## 0.1.24 — Seasonal touches

- **Improvement:** a couple of the seasonal surprises tweaked.

## 0.1.23 — A little slower

- **Improvement:** the seasonal surprises take their time a little more.

## 0.1.22 — Smoother seasonal surprises

- **Improvement:** the seasonal surprises move more smoothly and naturally, the icon reacts when you
  press it, and they're lighter on a phone.
- **Fix:** clicking the Summer holidays one several times no longer hides what the earlier clicks
  started.

## 0.1.21 — Seasonal touches

- **Improvement:** a few of the seasonal surprises have been reworked, and they're smoother.

## 0.1.20 — Seasonal easter eggs

- **Feature:** try clicking the seasonal icon on a banner. And then a few times quickly.
- **Improvement:** the seasonal look is on every tab's banner, not just the Overview's (the hat
  stays on the Overview's ring).
- **Fix:** the picture on a card's top edge no longer covers what's at the right of its heading.

## 0.1.19 — Tabs along the bottom on a phone

- **Improvement:** on a phone (up to 640 px wide, as in the Home Assistant app) the tabs are in a
  bar along the bottom of the screen, within reach of your thumb, the tab you're on picked out
  behind its icon; buttons are bigger to tap, and messages sit above the bar. Wider screens keep the
  tabs at the top.

## 0.1.18 — Undo

- **Feature:** `undoToast(text, undo)`: a message with **Undo** for 10 seconds, with a ring
  counting down, for an add-on's own changes (the change is saved straight away; `undo` puts it
  back).

## 0.1.17 — Everyday and Advanced settings, fix buttons, easier to read

- **Change:** the Settings tab is two lists: **Everyday** (Appearance, Seasonal look) and
  **Advanced**, folded (the example entity and "Show all entities"), with `foldRows()` for an
  add-on's own.
- **Feature:** an issue in `currentIssues()` can say how to fix it: a button next to it opens the
  setting, does it, or opens a Home Assistant page (`fixButton()`).
- **Improvement:** easier to read: `--link`, `--ok-t`, `--warn-t`, `--err-t` and `--info-t` for text
  in the accent colours (darker in light mode); in the grey dark mode, grey text is a little
  lighter. A keyboard shows where it is, and with **Reduce motion** on nothing pulses or slides.

## 0.1.16 — A garland and a wreath for Christmas

- **Change:** at Christmas the cards have a fir garland with coloured lights along the top edge
  instead of snow, and a wreath in the middle of the edge instead of holly in the corner. A card
  with its own themed banner (Automations › Schedule) has neither.

## 0.1.15 — Snow you can see on a white card

- **Improvement:** the Christmas snow on the cards is deeper and, in light mode, has a soft
  blue-grey edge and shadow under it, so it shows up on a white card. Dark mode is unchanged.

## 0.1.14 — Seasonal pictures on every card

- **Fix:** on cards that trim anything outside their edges (the Settings and Diagnostics lists),
  the seasonal picture and the Christmas snow were cut off at the top; they now sit just inside
  the card's top edge. A card with its own themed banner (Automations › Schedule) has none.

## 0.1.13 — A grey dark mode, and sun and moon with Sunset only

- **Change:** the day and night touches (the sun or moon on the banner, the stars, the seasonal
  scene's sky) show only with Light or dark set to **Sunset**; their switch shows only then too.
- **Change:** dark is grey rather than near-black: a grey page with the cards a shade darker
  (Home Assistant's own colours are still used with Auto inside Home Assistant).

## 0.1.12 — Light or dark

- **Feature:** Settings › Appearance › **Light or dark**: Auto (Home Assistant's theme, or this
  device's when the page is opened on its own; as before), Light, Dark, or Sunset: light while
  Home Assistant's sun is up, dark after sunset (read from the Home Assistant page it's open in;
  opened on its own, as Auto). Saved in each browser, and set before the page is drawn, so it
  doesn't flash the wrong colours.
- **Feature:** **Day and night touches** (on): a sun on the banner by day, a moon and stars at
  night, and the seasonal scene's sky to match. No sunrise or sunset times are shown.

## 0.1.11 — Seasonal extras

- **Feature:** Settings › Seasonal look has two extras, as in OCPP Charge Proxy 2.128.0, each
  with its own switch: a picture on each card's top edge (and snow on them at Christmas), and a
  scene at the bottom of the page, for all 12 themes. None with Basic.

## 0.1.10 — Seasonal look follows the banner

- **Improvement:** the seasonal look is drawn on the element marked `data-season-hero` by that
  attribute, not a class, so a page that rewrites the banner's classes (e.g. for its status)
  keeps it; Christmas's snow drift is lower, clear of the banner's text.

## 0.1.9 — Seasonal look

- **Feature:** **Settings › Seasonal look**, as in OCPP Charge Proxy: a theme for each month
  on the Overview's banner (New Year, Valentine's Day, Spring, Easter, Bluebells, Midsummer,
  Summer holidays, Shooting stars, Harvest, Halloween, Bonfire Night, Christmas), a chip in
  the title bar and, for some, lights. Each one's month can be changed or turned off, saved
  with the add-on (`seasons` in `/api/settings`). New add-ons have it as they are: mark your
  main banner `data-season-hero`.

## 0.1.8 — Search

- **Feature:** a search button at the top right of the page (or `/`, or
  Ctrl+K), as in OCPP Charge Proxy: it finds any card, row or labelled
  setting on any tab and goes to it (its tab, its row opened, scrolled to
  and flashed). New add-ons have it as they are: it reads the page, so
  anything added to it can be found without more work.
## 0.1.7 — Settings and Diagnostics as lists

- **Improvement:** the Settings and Diagnostics tabs are lists, as in OCPP
  Charge Proxy and the EVDC SoC Range Manager: each card is a row with an
  icon, its title and a one-line summary kept up to date, opened in place
  (which are open is remembered on each device). New add-ons start with
  it: add a card to a list in setupRows() in src/static/index.html.

## 0.1.6 — Each tab from the top

- **Change:** switching tab goes back to the top of the page, instead of
  staying as far down as you'd scrolled on the last one.

## 0.1.5 — The banner theme

- **New:** the page has the same look as the other add-ons: a coloured
  banner at the top of each tab (Overview: the status with the example
  values as tiles; Settings; Diagnostics › Health: **All good**, or orange
  or red when something needs attention), fading from `--primary` to
  `--hero2`.
- **New:** Settings › **Appearance**: **Colourful** (the banners) or
  **Basic** (plain cards), saved in each browser.
- **For new add-ons:** the banner classes (`.bnr`, `.top`, `.ttl`,
  `.main`, `.lead`, `.ring`, `.hb`, `.side`, `.stats`/`.stat`) and
  `.masonry` (cards side by side without gaps) are ready to reuse.

## 0.1.4 — Issue triage with any AI provider

- **Docs:** GitHub Models was retired on 30 July 2026, so issue triage now
  works with any OpenAI-compatible API: set the `TRIAGE_API_KEY` secret and
  the `TRIAGE_API_URL` and `TRIAGE_MODEL` variables. Until they're set it
  skips, without failing.

## 0.1.3 — README as a how-to, and issue triage

- **Docs:** the README is laid out as a how-to for users (what you need,
  install, set it up, troubleshooting), ready to fill in for a new add-on:
  the issue triage reads it.
- **Docs:** DOCS.md says how issues are triaged (the repository's
  `.github/workflows/issue-triage.yaml`, which covers every add-on in the
  repository, a new one too) and how to take it to another repository.

## 0.1.2 — Passes the add-on linter

- **Fix:** `panel_icon` is no longer set to its default (`mdi:puzzle`),
  which the add-on linter rejects. It's left as a comment in `config.yaml`
  for setting your own add-on's sidebar icon.

## 0.1.1 — Log level applies straight away

- **Fix:** a log level set through the API's settings (or anything other
  than the page's log level buttons) was saved but not used until a
  restart; it now applies at once.

## 0.1.0 — First version

- **Feature:** a working add-on to start from: a web page in the Home
  Assistant sidebar (Overview, Settings, Diagnostics), a live link to
  Home Assistant with an entity picker, its own sensors posted to Home
  Assistant, saved settings, a log level, recent log lines, a diagnostics
  bundle and a restart button.
