# Handover notes

Context for picking this repository up in a new Claude session or
subscription. `CLAUDE.md` has the working rules; this file has the
background: what each add-on does, how the owner uses them, what was
decided and why, and what's still open.

**Last updated:** 01 Jan 2027 (ocpp_charge_proxy 2.148.4).

**Keep this file current.** Whoever changes the repository (any AI agent
or person) updates this file in the same commit when the change affects
anything below, and bumps the "Last updated" line.

## The owner and how they work

- Matt runs everything inside **Home Assistant** (HA OS, add-ons from this
  repository: `https://github.com/thewhale21/HA_Addons`). Windows PC; the
  repo lives at `C:\Users\Matthew\VScodeRepo\HA_Addons`.
- **The owner pushes.** Commit and tag each release, then give one
  paste-ready PowerShell line, starting
  `cd C:\Users\Matthew\VScodeRepo\HA_Addons;`, with every tag not yet
  pushed: `git push origin main <tags>`.
- PowerShell must be paste-ready (pasted straight into a window, not saved
  as a .ps1).
- Writing style on pages, docs, changelogs and logs: plain British English,
  short sentences, no jargon, "you/your". Examples with real times
  (e.g. "15:30–21:30 with an 18:00–19:00 session: 14:30–18:00 and
  19:00–21:30"). Match the existing tone of DOCS.md and the page's notes.
- Never put credentials in code, the repo, logs or the page (the owner
  once pasted an Octopus API key in chat; it must never be written
  anywhere). Add-ons take keys from their options only.
- The owner often asks follow-up questions mid-task ("question, not an
  ask"): answer questions without changing code unless asked.

## Home energy setup (what the add-ons serve)

- **Octopus Energy, Intelligent Octopus Go (IOG):** off-peak 23:30–05:30
  (about 7p); dispatches at the off-peak rate; Octopus's limit is 6 hours
  of smart charging in any day, resetting at 12:00. Export on Agile
  Outgoing (rates out about 16:00 for the next day).
- **Sigenergy:** two inverters, a house battery and a V2G/DC car charger
  (the EVDC), run by **Predbat** in Home Assistant.
- **The OCPP Charge Proxy is a virtual charger** (reports as a Wallbox
  Pulsar Plus, PLP2) connected to Octopus as the IOG device. Octopus
  dispatches to it; the real batteries/car charge from those cheap slots
  through Predbat. Max current is set to 6 A (the lowest a real Wallbox
  goes; below 6 A was discussed and rejected).
- **Predbat** (upstream, `apps.yaml` with `num_cars: 3`): car 0 is the OCPP
  virtual charger (IOG slots, `octopus_intelligent_slot`, a car charging
  rate cap of 0.1 kW so it adds no load), car 1 a Hypervolt, car 2 the
  Sigenergy EVDC. Predbat plans the house battery around the dispatches
  (confirmed working: dispatch 12:30–14:00, battery charged to 100%).
- **Free electricity sessions** come from the Octopus Energy integration's
  Power Up calendar (`calendar.octopus_energy_<account>_octoplus_power_up`,
  disabled in HA until enabled); saving sessions from its Power Down
  calendar. Axle Energy's sensors exist but have been unavailable.
- **Coming soon:** an Octopus **Cosy** heat pump (see "Ideas" below).

## Add-ons in this repository

| Folder | Version | Notes |
|---|---|---|
| `ocpp_charge_proxy` | 2.148.4 | The main one: below. |
| `octopus_charge_pack` | 0.10.11 | Octopus API helpers; 0.10.8 drops old `device_id`/`poll_seconds` options via the Supervisor API (`POST http://supervisor/addons/self/options`). 0.10.9: setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it. 0.10.10: OctopusClient._dispatches raises when the plan is null with an error (_partial); reader.keep_up re-summarises the last plan while reads fail; link STEADY_S. 0.10.11: calendar_sync.plan: a dispatch already started matches the event it's part of; only a moved end replaces it. |
| `sigenergy_evdc_soc_range_manager` | 0.75.1 | "SigEnergy DC Charger": keeps the EVDC car between limits on a weekly schedule. Limits are named **Maximum charge** and **Keep at least**; an entry can be Maximum charge / Keep at least / Both / Charge only / Discharge only (one-way entries stay within the limits); entries may overlap; start == end means 24 hours; the week view has three lanes (one-way entries in the middle). The Overview's Car SoC chart shows charge/discharge only as a coloured strip along the bottom (0.43.0; points in `soc_history.json` carry a 6th value, "charge"/"discharge", only then). Notifications (0.44.0): the notify service box suggests HA's notify services (`/api/notify_services`) with a Test button; **What to send** (`notify_level`: info = everything incl. starts/stops, warning, error, none; default info); warnings/errors in its log are sent too (`src/log_notify.py`, ported from OCPP's). Seasonal look (0.45.0): the same block as OCPP/template at the end of index.html, `valid_seasons`/`SEASON_DEFAULTS` in app_settings.py, hero #o-bnr (its className is rewritten by renderState: the block styles `[data-season-hero]`, not a class; the alarm `.err` banner keeps its red); no search button, so the chip goes at the end of the header bar. Car and home battery switches (0.53.0) removed in 0.57.0 (owner): stopping the charger to stop the car filling the home battery also stopped it supplying the house, as the add-on can only start and stop it; all their code went (only the history labels `no_car_to_battery` / `no_battery_to_car` stay in index.html RULES for old entries). Pause with the power limits (0.54.0, owner, off by default: `pause_with_limits`, `pause_check_s` 60): a "stop" from the controller sets entities `charge_limit` / `discharge_limit` (number.sigen_inverter_dc_charger_max_charging/discharging_power_limit; min 0, checked by the owner) to 0 via `Manager.set_value`, a "start" while paused puts them back to `car_rate_kw`; while paused observe() gives the controller active=False, inactive_for=1e9 (rested, so no restart wait), the resume held for press_gap_s; pause ends (limits back) on unplug, charger stop or alarm, Stop pressed on the page, and `release()` at shutdown; `paused_at` saved in state.json; still >0.3 kW for pause_check_s: Stop pressed (rule `pause_failed`), `pause_failed` set until a restart, notified. Manual Stop on the page still presses Stop. 0.55.0 (bug review): `_end_pause()` in step() ends a pause when V2X mode goes off (limits back only), or the setting or a limit entity goes (Stop pressed, rule `pause_ended`, then limits back); a pause whose set_value fails part-way puts both limits back and falls through to pressing Stop; paused inactive_for = max(restart wait, time paused) (was 1e9: the page said stopped 31 years ago), `paused_at` in the snapshot for the Overview; the restore warning is logged once. 0.56.0 (owner): the schedule editor kept `form.only` (meant for older entries with a limit and a one way) after another kind was picked, so keep-at-least after charge-only saved both; a click on a different `data-sets` now clears `form.only`. about 114 tests (test_api needs pytest-asyncio; one notify test needs aiohttp). 0.58.0 (owner): a pause that didn't stop the charger sets `_pause_blocked` (Stop used) only until the charger's stopped or unplugged (observe()); the next stop pauses again; `pause_failed` (the message) clears once a pause works (was: until a restart). 0.59.0 (as OCPP 2.136.0): Settings Everyday (watch, timing, rates, appearance) / Advanced folded (`sig-settings-advanced`); rowList won't put one card in two rows and takes `pk: true/false` (the "Statistics" settings card and the Statistics entity group share an h2); currentIssues items take a 3rd item, the fix (go settings:watch / timing / pk-the-charger); text colour vars, focus ring, reduced motion. 0.60.0: Undo (undoToast) for the limit schedule: delete -> add the old entry again (new id, skips kept), add -> delete it, update -> post the old entry, skip the other way, Ended (a hold) -> add it again. 0.61.0: tabs along the bottom on a phone (as OCPP 2.138.0). 0.62.0 (owner: UX review, all 12): ring coloured by state (#o-ring.st-*), only Start or Stop (#o-ctl under the chips), flow grid/battery one value with an arrow and idle nodes in g.idle (opacity .35; also evdc-power-flow-card.js), the virtual battery extras under Details (#o-energy-more), socLegend() hides key items not drawn, What it did and why (#o-act-card, latest 3, All history scrolls to #h-card), phone schedule list drawPhoneWeek() (#w-phone) above a sideways-scrolling grid, calmer week bars (colour-mix, name once a week), dual-range default limits drawDual(), Statistics #t-start progress and "How it's worked out" folds, every .bnr data-season-hero (season block loops all heroes, hat on the first), Banner only button (#season-light), kW to 1 decimal. 0.63.0: seasonal easter eggs (the same EGG code as ocpp 2.142.0: click a banner's seasonal icon, 5 quick clicks for the big one); card picture no longer covers the heading's right; Banner only removed. 0.63.1: the 0.63.0 changelog entry no longer says what the easter eggs are (owner). 0.63.2: easter eggs reworked as in ocpp 2.142.2 (changelog vague on purpose). 0.63.3: easter egg engine as ocpp 2.142.3 (smoother, single beach, Christmas tree). 0.63.4: easter eggs PACE 1.3 (owner: felt rushed). 0.63.5 (owner): phone hides the week grid (#w-grid children but .slot-pop, .wlegend; the list opens the editor); touch: no drag-select or resize on the grid (tap adds, pointercancel resets, track touch-action manipulation); /api/history?since= (>=, page dedupes; full every 5 min, redraw only when new); snapshot log 30 -> 5 (Overview shows 3); removed txt, firstNote, helpers.slugify. 0.63.6: easter eggs as ocpp 2.142.5 (sleighs at random heights; the tree goes as the star bursts). 0.63.7: easter eggs as ocpp 2.142.6 (the tree grows as one; one big one at a time). 0.64.0 (owner installed TypQxQ/Sigenergy-Local-Modbus-mySigen): helpers.find_mysigen_mode (select.*dc_charging_mode_mysigen, else sensor.*current_dc_charging_mode_mysigen; not unavailable) fills v2x_mode in ensure_helpers when empty or the add-on's own helper (logged: the old helper can be deleted); manager.mode_name maps mySigen labels/keys (select state is the English label, e.g. "Charge and let the car supply power (V2X)"; sensor gives keys bidirectional/solar_surplus/fast_charging) to V2X/Solar Surplus/Fast Charging, also for mode_options, so the <mode> binary sensor IDs stay; v2x_mode picker takes sensor. 0.64.1 (owner: "the table view" meant the day-by-day list): the phone list (#w-phone, drawPhoneWeek, .wp-*) removed and the week grid shown on a phone again (as OCPP); touch still taps only (no drag-select/resize); axis every 6 h under 640 px. 0.65.0 (owner: option 2): app setting mode_names [[state, name], ...] (default MODE_NAMES_DEFAULT = mySigen labels + sensor keys; valid_mode_names: pairs, both filled, <= 30, first of a state kept) replaces the fixed map; manager.mode_name(value, names); readings mode_raw / mode_raw_options; Settings › Advanced › Charging mode names table (rows saved as a whole; unnamed options shown in amber; Back to the defaults). 0.65.1 (owner: maintainability if Sigenergy renames things): LIST_DEFAULTS charging_states ["Charging"] (Settings > Advanced > Charging) replaces the fixed running_state == "charging" checks; Inputs.charging (active, not discharging, in charging_states) used by controller decide, ha_entities mode_sensors, charging_since, _direction/soc_state (now take a charging bool). 0.66.0: index kept in memory (mtime/size) with an ETag, no-cache (304); /api/events via src/event_hub.py (copied from ocpp 2.143.0).two solar strings with names beside the solar circle on the power flow 0.68.0: flow_pv1..4_power under Settings > Statistics; solar power = strings that report added together (manager.solar_kw), for stats and the flow; strings drawn on the Overview too and passed in the power flow sensor attributes (pv_strings). 0.69.0: sensor.sigen_dc_charger_solar_power (kW, measurement): readings pv_kw (strings summed, else inverter), strings + source attributes; throttled 5 s. 0.69.1: Settings > Statistics > Solar power row: drawSolarTotal() chip with the strings' total (state.readings.pv_kw) when strings picked. 0.70.0: Statistics > Solar power = SOLAR_KEYS (pv_power, flow_pv2..4_power) + flow_pv_names, + add / x remove, summed (solar_parts/solar_kw); flow_pv_show for each beside the circle; flow_pv_power/flow_pv1_power gone (migrate_solar on load). 0.70.1: the solar circle and "Together" open sensor.sigen_dc_charger_solar_power with 2+ solar sensors. 0.71.0: Manager.eta() (to_full_min / to_empty_min at the car rate smoothed over RATE_SMOOTH_S) in state.energy; Overview rows and sensors virtual_battery_time_to_full / _time_to_empty (min, posted at most every 30 s). 0.72.0: Manager._no_reading (running state None: held NO_READING_HOLD_S, never unplugged); limits_before put back after a pause; is_new_install -> Watch only + setup_done False (drawSetup card); state.no_charger; schedule.json.bak; link wait reset after STEADY_S; limits named Keep at least / Maximum charge in reasons. 0.73.0: the shared EGG block rewritten as canvas scenes (see OCPP 2.145.0). 0.73.1: shared EGG block, cheaper to draw (see OCPP 2.145.1). 0.74.0 (owner): `raise_limits` (off by default; `raise_full_pct` 100, `raise_empty_pct` 0): `_raise_limits` in manager.py raises the charge / discharge power limit to `rate_full_kw` (Top rate) while the home battery is full / empty, and puts it back 2% away (`raised`, saved in the state); a limit changed by something else is left; skipped while paused; the rate sensors are not changed. 0.74.1 (owner): `raise_full_pct` is gone: charging is raised at `rate_full_soc_pct` (Nearly full, 95%). 0.74.2 (owner): no 2% gap: a raised limit goes back as soon as the home battery is below nearly full / above empty. 0.74.3 (owner): `car_rate_kw` is gone (`rate_kw` is used); `house_rate_kw` is kept for the rate sensors but is not on the page. 0.74.4: setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it. 0.74.5: picker option ids have dots for flow devices (fdev.0.power): CSS.escape in setActive; schedule calls check the body is an object. 0.74.6: StatsRecorder keeps stats.json.bak (as schedule.json); feed() carries a counter's last reading over a gap. 0.74.7: controller.decide wraps _decide: at FULL_PCT a start (or the wait for one) is rule car_full, unless full_try_in is 0; Manager._full_try_in works that out (inf while 100% is being reported now, else FULL_RETRY_S). tests/test_car_full.py. 0.74.8: Manager._problem_over marks the last start or stop's log entry resolved; the page's currentIssues() leaves those out. tests/test_problem_over.py. 0.75.0: Manager._car_full (each step): Decision.wanted says the charger would have started; full_runs (kept in state.json) counts the runs until the SoC drops or the car's unplugged; Runner.run_action does the service call for each domain (ACTION_DOMAINS in ha_link.py). tests/test_car_full_action.py. The state sent to the page must be valid JSON: no infinities. 0.75.1: A card on the Settings tab has to be named in setupRows() (rowList) to become a row. |
| `tigo_solar` | 0.8.4 | Tigo panel data: roof view (reclaimed in brackets), drag-to-select chart, quick-select per string, per-panel estimates every minute (system power shared by interpolated reading shares), backfill of real 15-minute per-panel readings via Tigo's `lastvalue` (`resourceId=lastValue-{date}-{pin|reclaimedPower}-{HH:MM}`, about 2 requests per slot, 3 s apart; trusted after 3 answers within 35%/30 W of system power, off after 3 misses), fixed scale, hover tooltip, reclaimed %, "By the time of day" and "Through the year" heatmap / 3D surface with Month/Year and 3D zoom. 22 tests. 0.7.1: setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it. 0.7.2: link resets its reconnect wait after a steady link (STEADY_S). 0.7.3: Store._open checks the database (PRAGMA quick_check); Collector counts failures per past month or day (HISTORY_TRIES), and a failure in the past never touches the status or the next poll. 0.8.0: Performance, shade and panel checks: weather.py reads each hour's sunshine (Open-Meteo, opt-in), sun.py turns it into light on a slope, insights.py works out each day once (expected, shade, faults, health; planes learned by learn_plane), analyst.py runs it every 10 min and puts the short of it in state.insights, alerts.py tells problems once and when they're over. The Performance, Shading and Panels tabs are static/insights.js. tests/made_up.py makes a system with known faults. Open-Meteo itself hasn't been called live from the tests or the build machine. 0.8.1: collector `_probe()` tests past readings at the brightest slot of each recent day (note panels:trusted once 3 add up; gives up for the day after 6 misses); `_ask_slot` retries a failed slot 3 times; `_recheck()` clears the panels done marks once. insights `_by_energy()` judges a panel by daily energy with under 5 days of readings; the brightness floor is 40% of the day's best, 3-12%. 0.8.2: collector `_panel_order()`: the last 14 days, then by rank of energy within blocks of 8 days; state.history.panels_hours is a rough time left. insights.js partsOf() has `unsplit` for months with no known shade days. 0.8.3: Day.total and Day.system (15-minute system power vs expected) for days without panel data; `_system_shade()` fills sky bins and months without panel readings; `_learn_whole()`/`learn_two()` fit one or two planes to the system power; `Insights.save/load` (insights.bin, a pickle keyed on a hash of insights.py and sun.py); collector rechecks days without panel energy once (note days:rechecked) and passes over days whose two brightest slots are empty. 0.8.4: insights.js s-part: a note when iv.pick is a string or a panel. |
| `neighbourhood_view` | 0.29.0 | New (26 Nov 2026): an isometric SVG drawing of the streets (150 m by default, a setting) around your home from OpenStreetMap (postcodes.io for the postcode, Overpass for buildings/roads/areas/trees and the house-number lookup), as the add-on's page and a dashboard card. See "Neighbourhood View" below. 0.27.0: drag/pinch/Ctrl+wheel to look around (no redraw: CSS slide then viewBox), instant zoom, ring grid (3.5x faster draw), sun in steps, Overview in layers, Settings regrouped. 0.28.0: roads drawn in ground metres (parked cars fix), power flow / house bubble / street names / delivery van / doorbell / room lights / rain chip / car tracker + trails / save as PNG. 0.28.1: its own icon.png and logo.png. 0.29.0: what moves is lifted out of the SVG (lift/compile) and drawn on canvases by one Stage (camera, frame loop, quality LEVELS); no SMIL in the page. |
| `house_view` | 0.27.0 | New (22 Dec 2026): the home as a 3D doll's house (own WebGL 2 engine, no library), rooms glowing with their lights; page and `custom:house-view-card`. See its section below. 0.1.1: `bin` item; the boundary fence (aWall kind 3) is low on the side nearest the camera. 0.1.2: walls split at a lean-to roof's edges; inside walls stop within the wall they meet. 0.1.3: `stairwell` cuts a real opening in the floor (`without`), with turned steps (`turn`, `wind`). 0.1.4: a covered floor keeps its inside walls low (uIn). 0.2.0: a walls button (cut away, up, down; `setWalls`, kept in localStorage `house-view-walls`), eaves drawn as insulation (`wool`), many new pieces and options (listed in DOCS), `out: 1` items belong to the shell and are cut with their wall. 0.2.1: README has a prompt for making a house file with an AI assistant; `tests/test_readme.py` checks its example and names, so update the prompt when pieces change. 0.3.0: it can control things now: `src/controls.py` lets through only a few services for the chosen lights and thermostats (`climate`, `control` settings; POST /api/control), the card calls Home Assistant itself; panel in `tell`/`press`/`expect`. New pieces: car (redrawn), cable, pier, trunking; fences gate/railings/wire. 0.4.0: site items with an `id` (cars, a cable) are parts of their own (`thing` groups) and come and go with the `cars` setting (`whatsHome`, `setHere`). 0.5.0: `pages` (room id -> path) and `tap` settings (src/pages.py lists dashboards and views); opened with pushState + `location-changed`, on `window.top` from the ingress page. 0.6.0: a `lantern` or `pendant` item with an `id` is a room of its own in the view (`out`, `shines`) and in `house.places()` (floors plus "*outside"); its lights are in the `rooms` setting. 0.6.1: outside lights are named and tapped on their own floor and with all floors, never on the whole house (owner: no names there) (`shines`). 0.7.0: `src/links.py`: `things` (entities in a room), `parts` (what moves each door, window, blind, TV, gate, bin: keyed by where it is) and `energy` settings; in the card, `readAll`, `setAll`, `link`/`moveParts` (a floor is built again as something in it moves), `watchOver` (alerts), panels in c4b (HouseView.prototype). Locks are never controlled. 0.8.0: a roof is `planes(r)` (its height is the lowest of them: `roofZ`, `roofAt`, where walls are cut); `hip` and `flat` in buildRoof; outside lights shine from `shineAt` (several places for stringlights: `glows`). 0.8.1: `HouseView.trial(house)` makes it all with a stand-in gl before it is kept; POST /api/house with {check: house} only looks; `needs` in a house file; `/api/house/previous`; `broke`, `gonePicture` (a lost graphics context: opt.onlost makes a new view), and on the page `rescue`, `drawing` (counts a browser that gave up while drawing). 0.9.0: `src/static/editor.js` (GET /editor.js, read when the Edit tab is first opened): `HousePlan`, the sums, tested by tests/plan.test.js in Node; `HouseEditor`, the plan and its panel. It edits a copy (things keep their old part key in `_k`, so `HousePlan.follow` moves the sensors chosen for them); furniture sizes come from `HouseView.foot`; the 3D beside it is a HouseView with opt.plain. 0.10.0: decorations are items (`DECOR` in the card, `DECORATIONS` in house.py) put up by date (`isUp`, `dress`, `setDecor`: the house is built again when one goes up or down); their lights are pseudo-rooms with `deco`, lit after dark if nothing is chosen; `fairyRuns` works out where lights on the house go; a tree by a window is drawn with the shell and its glass is `MAT.clear`. 0.10.1: the energy panel opens from a battery drawn (`packs`, `packAt` in the card); the Energy button is only there without one. 0.10.2: `walllight` is one of LIGHTS: outside it is `out` with an `id` (the editor gives it one; the card treats one outside every room as `out`); `links.aircon` lists rooms with a unit drawn, for Settings; `data-do=link` in the editor goes to a row of Settings. 0.11.0: outside lights and decorations with the same `id` are one light: one pseudo-room, the others in its `also` (`lamps()` gives each); `places` has it once; the editor sets it with **Switched** (`lit`, `switches`). 0.11.1: `details.howto` on the page (Settings, Rooms and lights; a light on the Edit tab), and the same in README and DOCS. 0.12.0: a battery drawn has `soc` and `charging` put on it from the energy readings (`charge` in the card) and is a part of its own, made again when they change. 0.12.1: a covered floor that can be seen into (`clear`: a tree by a window) is drawn whole, its inside walls up. 0.12.2: French and folding doors by a tree are clear too. 0.13.0: `car_stats` setting ({car: {level, charging, power, more}}, only read): `readCars`, `carAt` (the car tapped, unless the house is in front) and `carHtml` in the card, `soc` on a car as on a battery; `see_in` setting: `setGlass` puts `glass` on every floor, so its windows are `MAT.clear` and all of it is drawn. 0.13.1: no charge bar on a car; the battery has its one only while the energy readings are open (`recharge`, from `tell`); both panels have one (`fill`). 0.13.2: the bar of light on a battery drawn is gone (the owner only wants the bar in the energy and car panels, `fill`). 0.14.0: trees by kind (`TREES`, `treeNow(kind, month-day)`, `buildTree` in the card; `treesOn` previews a day; the editor turns `site.trees` into items `t: tree` with `Plan.plant`); a blind or curtains can have "sun" in `parts` (`SUN` in links.py: no entity, worked out from the light on the house in `link`); `Plan.drape` fits curtains; `drain`; roof windows cut openings in the roof when seen through (`cutRound`, `openings` in buildRoof); `unlink`. 0.15.0: `camera` and `doorbell` items (`CAMERAS`, house.py `cameras`), `cameras` setting ({id: {feed, motion, ring}}, links.py `valid_cameras`, only read); in the card `readCams`, `setCams`, `covers` (the ground each covers, blended last in draw), marks (`moveMarks`), panel `camHtml` with `watch` (a still each second from opt.picture: GET /api/camera?id= on the page, camera_proxy with the entity token on the card), opt.watch opens more-info. 0.16.0 (owner: a UX review of Settings): sorted by place (`SETS`, `showSet`, data-g on each list): Rooms has a row per room (`drawRooms`, `paintRooms`) with all of its fields (`field`, `putFields`, `wireFields`: lightsField, climateField, thingsField, partField, pageField), Outside, Whole house, Look, House and dashboard; `rowFor` maps old row ids to a room; `drawStart` is Getting started; `suggestAll`; no Cameras button on the house (owner). 0.16.1: `setupCombo` lists are position: fixed and put by `place` (`.rows` has overflow hidden, which cut them off); the other add-ons have the older one. 0.16.2 (owner): no Heating button: the whole house's thermostat is in the panel of each room with none of its own (not outbuildings). 0.17.0: card option `tablet: true` with the `tablet` setting (valid_tablet): in the card `setTablet`, `minute` (left alone), `turnOn` (about 20 pictures a second at most), `shade`, `rung` (a doorbell); `cover` on a window or glass door (blind, curtains, both, none; `Plan.cover`, `setCover`; links.py `_curtained`, a blind marked `spare` is listed only if connected); goRow waits for the rooms (`rl.goTo`). 0.18.0 (owner): a decoration indoors is part of its room: house.py `decorated` (id: rooms), sent as decorIn; `decorsIn` on the page, `lightsOf` in the card; no name of its own (`r.inn`). Its lights are still kept under its own id in `rooms`. 0.19.0 (owner): card option `rotate` (on/off/left out: as the tablet) via `_alone` in the card, which gives `setTablet` `wall: false` when it isn't a tablet; `getConfigForm` is the card's form in HA's editor; no turning while off screen; with a room open, a tap outside the house shows the whole house. 0.19.1 (owner): a tap outside the house goes room, floor, then the whole house. The card's file has the add-on's `version`; a card of another version (page open since before an update) shows `.new`, and a tablet left alone reloads itself once (`_fresh`, never in edit mode). 0.20.0 (owner): `clock` and `weather` settings and card options. Weather: src/weather.py picks the entity, `weatherId` in the card the same; `setWeather`/`setClock`; what falls is a repeated picture moved by CSS (`.wx`, `tile`), snow settles in the shader (uSnow), cloud dulls `sunNow` (grey). Car `kind: hatch` (generic, no badge). 0.19.1 could not start (a name that did not exist in run()): tests/test_names.py checks every name now, and run the add-on for real before a release. 0.20.1 (owner): tapping a decoration indoors opens its room (`m.inn` in `tap`). 0.20.2 (owner: clean up and optimise; measured, drawing checked identical): Mesh writes straight into one reused Float32Array (`put`, `done`; `T` is all the turns as one), `links.parts` keeps the last house's (by identity: never change store.house in place), page, card.js and editor.js have ETags, the template's sensor settings (ENTITY_KEYS, POST /api/sensors) and unused page helpers are gone. The seasonal eggs are left as they are, shared. 0.21.0 (owner: a five-year-old tablet lags): card option `simple: true` (HouseView opt.simple): the shader's SIMPLE parts, one dot per CSS pixel, a 1024 shadow picture, no see-through windows, `still`, nothing falls; about 4x quicker to draw. 0.21.1 (owner: switches, not lists): the card has its own editor, `CardEditor` (house-view-card-editor: an ha-form given what each switch really does; only what differs from the add-on's settings is kept), with `getConfigForm` for when ha-form can't be loaded. 0.21.2 (owner): decorations are not room lights: `lightsOf` is the room's own, `decorOf` its decorations (a heading of their own in the panel); no glow, count or all-lights switch from them. 0.22.0 (users' Raspberry Pi 4 and iPad lag): `draw` leaves the picture as it is when nothing in it changed (`sig`/`drawn`: anything new that alters the picture must be in it, or count as a mesh); dots drop by the real time a picture takes; simple mode also has Mesh.coarse, shells only, a SOLID program with no discard for closed parts, and starts at half the dots on a software renderer. 0.22.1: house.check() ends with _usable(): everything worked out from a house (places, cameras, cars, decorated, links._find_parts, links.aircon) tried once before it's accepted. 0.23.0: Site areas: slab [across, back] and from [x, y] use the paving material (uv counts slabs, set in buildSite); pebbles is an area kind and a material of its own (rounded stones, plain when far away or in Simple drawing). check() refuses a slab outside 0.1 to 3 m. 0.24.0: Drawn by PIECES in house-view-card.js (a van: buildVan), listed in editor.js (ITEMS, GARDEN); plan.test.js draws every listed one at three sizes. Clear panes use the sheer material (one dot in four) and are left out in Simple drawing. 0.25.0: src/appliances.py: machines() lists those drawn (key: where it is, units' own as .../washer-1; HousePlan.keys in editor.js must give the same), chosen() what's picked in the appliances setting, Watch what's running and finished (kept in /data/appliances.json). The card reads it from sensor.house_view_appliances' items attribute, the page from /api/state. In house-view-card.js: readMachines, moveMachines (badges), roam and drawBots (the vacuum, a shape of its own moved about without drawing its floor again). 0.26.0: HouseView.flows (what each sends the house, + in) and flowHtml in house-view-card.js. The dots' animation is given its place in time after the panel's drawn again, so a new reading doesn't start it over. 0.26.1: A canvas given a new size is empty: fitCanvas clears this.drawn, so draw() can't leave it as it is. standBack() hides another building the camera is in. 0.27.0: The energy setting: the first of each kind as before, any others in more ({t, name, power, level, flip}), the first ones' names in names. HouseView.readEnergy makes one list of them (items); flowHtml lays them out. |
| `heat_loss_calculator` | 0.10.1 | Fits daily heat (gas × boiler efficiency + other heating) against inside − outside ΔT; src/heat_loss.py (pure), src/calculator.py (days from HA history, /data/days.json). 0.8.0: gas_source manual (src/meter.py: Readings /data/readings.json, /api/readings; the fit is on the stretches between readings, x = time-weighted mean ΔT, y = heat/day, weight = days <= 7, < 20 h joined; share_out() splits each stretch over half hours by thermostat call share x ΔT for display only, est.); sun_entity (PV kWh or W/m2) as a second regressor (kept if coef < 0, >= 10 points); ± from sum of weights - 2 dof; days > 2 C off the median inside named in warnings. 0.8.1: setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it. 0.9.0 (owner: Tado X sensors): `heating_on` (entities that report the heating: heat_loss `on_series`), used for hot water "auto" instead of the floors' thermostats once they cover a day (`Calculator._heating`); `update_gap`/`earlier` allow for sensors polled every 45 min; `usual_hot_water` for days before them (only in the view, days.json keeps what was read). ha-tado-x has no hot water sensor. 0.10.0 (owner: Tado X's cloud and Matter together): heat_loss `between_looks`: slow sensors hold at each look (`looks`, `update_gap`; `companions` = Tado X's other sensors, for the beat), and climate entities that are only "worked out" (Matter: no hvac_action) say when it changed in between. 0.10.1: removed rows are redrawn (drawCalc's typing()); link resets its reconnect wait after a steady link (STEADY_S); ConnectionError in calculation() is INFO. |
| `predbat_dashboard` | 0.3.3 | Not worked on much lately. 0.3.3: link resets its reconnect wait after a steady link (STEADY_S). |
| `stellantis_ev_stats` | 0.3.4 | Not worked on much lately. 0.3.3: link resets its reconnect wait after a steady link (STEADY_S). 0.3.4: EvStats keeps evstats.json.bak (as sensors.json). |
| `addon_template` | 0.1.29 | Start new add-ons with `python scripts/new_addon.py`. 0.1.17: Settings Everyday / Advanced (foldRows), fixButton/goRow and currentIssues' 3rd item, text colour vars, focus ring, reduced motion (as OCPP 2.136.0). 0.1.18: undoToast(text, undo). 0.1.19: tabs along the bottom on a phone. 0.1.20: seasonal look on every banner (data-season-hero on each, the block loops over them, hat on the first) and the easter eggs from ocpp 2.142.0 (EGG, click .season-sprig; 5 quick clicks = big); card picture no longer covers the heading. 0.1.21: easter eggs reworked as in ocpp 2.142.2. 0.1.22: easter egg engine as ocpp 2.142.3. 0.1.23: easter eggs PACE 1.3. 0.1.24: easter eggs as ocpp 2.142.5. 0.1.25: easter eggs as ocpp 2.142.6. 0.1.26: the shared EGG block rewritten as canvas scenes (see OCPP 2.145.0). 0.1.27: shared EGG block, cheaper to draw (see OCPP 2.145.1). 0.1.28: setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it. 0.1.29: link STEADY_S; picker CSS.escape. |

## OCPP Charge Proxy: how it fits together

`ocpp_charge_proxy/src/`:

- `client.py` (OCPP 1.6 charge point talking to Octopus), `charger_sim.py`
  (simulated power; `VALID_CURRENT_SETTINGS` 6–32 A), `charging_profile.py`.
- `automation/` (2.126.0: was one 4,200-line `automation.py`): the plug-in **schedule**
  (weekly and one-off times, skips), auto re-plug, auto plug-in / Charge now / car plugged in
  charges, **off-peak times**, **saving and free sessions**, the **automatic schedule**. One
  `Automation` class made of parts (mixins): `base.py` (__init__, load/save, `set_schedule` and
  the other settings), `schedule.py` (`timeline`, `windows`, `_stretches`, blocks, auto plug-in),
  `timing.py` (`due`, `last_event`, `in_plug_window`, `next_unplug`, `next_slots`, `set_skips`,
  `cancel_charge`), `sessions.py` (`sync_saving_sessions`, `_apply_sessions`,
  `_move_for_session`, `saving_snapshot`), `auto_plan.py` (`sync_auto_schedule`,
  `set_export_rates`, `_apply_auto`), `status.py` (plan check, re-plug, `snapshot`, `publish`);
  `common.py` (constants and helpers; `__all__` = every name, private too, and each part does
  `from src.automation.common import *`); `loop.py` (`automation_loop`, `apply_ready_time`,
  `auto_plug_charge`). `src/automation/__init__.py` re-exports everything, so
  `from src.automation import X` works as before. Logger is still "src.automation". To patch a
  module-level name in a test, patch it where it's used (e.g. `src.automation.loop.asyncio`,
  `src.automation.loop.PENDING_TICK_S`), not on the package.
- `auto_schedule.py`: the planner itself, pure (no I/O). Modes:
  `cheapest` (where exporting pays least), `before` (before the high
  exports), `value` ("Where it earns the most", `best_value` dynamic
  programme).
- `saving_sessions.py`: calendar/sensor parsing (saving, free, Axle).
- `ha_link.py`: Home Assistant websocket, settings (`validate_settings`,
  `default_settings`, saved in `/data/sensors.json`), reading calendars
  (`read_saving_sessions`, `read_free_sessions`, `read_axle_sessions`).
- `__main__.py`: the loops (`saving_sessions_loop` reads the three session
  sources every 5 minutes; `auto_schedule_loop`; log notifications).
- `log_notify.py`: Settings › Notifications › "Problems in the log".
- `static/index.html`: the whole web page (one big file, about 5,500 lines).
- **Bump `AUTO_PLAN_VERSION` in `automation/common.py` (now 17) whenever the
  planner's rules change**, so existing plans are planned again.

### Recent behaviour worth knowing (2.98–2.107)

- **Saving sessions:** hatched in the supplier's colour (Octopus purple,
  EDF yellow, E.ON red, else violet). "No charging during a session" moves
  your slots before it (keeping their end); "Plug in before" adds a charge.
- **Free electricity sessions** (2.100): records are kept in
  `saving_sessions` with `"kind": "free"` and ids prefixed `free-`; always
  off-peak times. **Your slots in a session**: Before / After / **Bank it**
  (2.107: just cut the session out of the slot, nothing moved, leaving the
  time free in the 6-hour limit). The automatic schedule always plans
  around them in the next best half hours. Plugged in by hand as one
  starts, it unplugs (as at an off-peak time). Green hatching.
- **Axle Energy** (2.101): its own card. Export events = saving sessions,
  import events = free sessions (optional). Unavailable sensors keep
  already-found events (`unread` by supplier name "Axle Energy").
  Import events follow the free sessions' Before/After/Bank setting
  (2.103.1; a separate Axle setting was added in 2.103.0 and removed).
- **Where it earns the most** (value mode): every charge costs the
  cheapest import rate (right for IOG); export rates only count when the
  battery sells. Off-peak times and free sessions count as filling the
  battery (2.104). It **looks back** (setting "Look back", default 6 h,
  2.105) from empty, replaying what really ran and the best exports since,
  instead of starting empty now. It doesn't read the real SoC (on purpose:
  stable plans) and doesn't count house use unless a house load sensor is set (2.114).
- **High export half hours** are only marked where they pay more than the
  day's lowest (2.105.1). Before mode gives no charge before a run that
  straight follows an off-peak time or free session.
- **Over the daily limit** (start or end of the next slot): auto plug-in's
  setting covers auto plug-in and Charge now; the car plugged in sensor has
  its own (2.106, `plug_trim_from`).
- **Populate schedule** was renamed **Populate schedule from load**.
- **The plan as a table** (2.110; on the card from 2.112): Automations › Automatic schedule › Plan is a fold-out text table of the plan, half hour by half hour (`Automation._plan_table`, kept in `auto_plan["table"]` and saved with it in automation.json (2.112.1: before, a restart left it empty until the next plan); `GET /api/auto_table`; the page reads it again when `planned_at` changes or a minute on). It replaced the Charging / Your slots / High export / Off-peak lists. Battery % and actions come from `best_value(..., trace=True)` (value mode only). Half hours of your slots (entries with no source, skips ignored) that aren't plugged in are tagged "your slot, skipped".
- **The estimate's 23:00 gap** (2.112.2): HA's export rates for today start at midnight while Octopus's run 23:00–23:00, so a copy of the day before had nothing for 23:00–00:00. `auto_schedule._copy_of` now falls back to `_rates_seen` (yesterday's, remembered 2 days), then the half hour before's.
- **Plan again now** (2.111): a button above the automatic schedule's plan (`Automation.request_replan`, `POST /api/auto_replan`). It clears the plan key and wakes the auto loop, which reads the rates again and plans. If a block is running it waits until the block ends (the answer gives `waits_until`).
- **Tomorrow's rates from the wholesale prices** (2.109): until Octopus publishes tomorrow's export rates (~16:00), the automatic schedule estimates them from Nord Pool's N2EX UK day-ahead prices (~10:00; `src/future_rates.py`, setting `auto_future_url`, default the same URL as Predbat's `futurerate_url`, DATE = day; empty = copy of today's). `auto_schedule.fit_wholesale` fits today's real export rates to today's wholesale (a × wholesale + b, + c 16:00–19:00; needs 12+ half hours, a in 0.2–3), `estimate_wholesale` applies it; falls back to a copy. On the owner's real 22 Nov data the fit was within ~0.5p on average. The estimate is hashed into the plan key (`how["est"]`), so new wholesale prices trigger a replan. Import rates (IOG) are still copied.
- **Splits at the 12:00 reset** (2.108): with Force schedule on supplier, every slot across the limit's reset is split there (unplug and plug back in, each part with its own ready time), not only slots longer than 6 h. As one charge, Octopus planned it all in the day it started (the owner lost 30 min of 11:00–12:30 when that day had 1 h left).

- 2.148.2: the loop drops a waiting `unplug_at` once something has the car plugged in again; `_release_joins` leaves the skips of unplugs during a charge itself; `in_charge_window` only takes a charge's own kind of unplug as still to end it.

- 2.148.4 (owner's log, 1 Jan: the rates warning at a restart): `cycle_failed()` in __main__ (HA errors while `ha_link.settling` are info); auto_schedule_loop holds the plan while settling if rates that were known are gone or the supplier isn't found (`had_supplier`), keeps the last house load profile and battery size; set_ready_time returns "away" while settling: loop.py and ready_nudge.py retry each minute without counting a try.

- 2.148.3 (owner: no warnings when HA restarts): HaLink.settling (link away, or up under SETTLE_S = 5 min): notify() keeps what fails and _send_held() retries every SETTLE_RETRY_S (20 s); _find_dispatch_sensor and _setup_entities repeat as often until one runs after settling; supplier problems found early are not shown; set_ready_time is not "permanent" then.

- 2.148.1 (owner: carry on testing, release fixes as found): `_rejoin_charges` first puts back what a charge had skipped to join (`_release_joins`) and takes out leftover splits at the reset (`_drop_stray_splits`); `clear_saving_sessions` and a cancelled session call it; `_charges_on_their_own` when the schedule's turned off; `_join_charges` / `_yours_changed` don't take a slot whose unplug something else skipped as running for days.

- 2.148.0 (owner: keep running tests): random days with restarts, a real `automation_loop` on a made-up clock, and the supplier's messages in any order. `in_charge_window` ends a charge with no unplug of its own at the next unplug; a session keeps what it moved (`of`, `_moved_from`) and is worked out again when that slot changes; `_authorize_then_start` / `_starting` / `_stop_lock` in client.py keep one start and one stop at a time and check the car's still plugged in; `_apply_profile_state(answering=True)` never waits for a reply inside a handler (the OCPP library reads nothing until it returns); a charge's segments go through `_to_local`; `mend_runaway` gives the same stretch an end at most `MEND_TRIES` times. A block or a charge joined to a slot of yours always keeps its own unplug (`only_off`), and `_settle_past_ends` ends one that's been where what it had joined has gone. Tests: `test_any_order_connection.py`, `test_any_order_schedule.py`.

- 2.147.0 (owner: test every combination of settings, all add-ons, before the end of December): found with random days against `Automation` (every step: plugged in as the schedule says, limit days, all off puts it back). `_in_now` / `_note_started(yours=)` end what's going for any switch turned off, schedule on or off; `_yours_changed` (after `set_schedule`) re-does what a charge skips of your slots; `_join_charges` looks at slots that are over and ignores the automatic schedule's skips of a charge's own unplug; `mend_runaway` (each loop) is the safety net (`MEND_OVER/GAP/ALONE`); a Charge now's dry run cancels the one there first; `_estimate` returns local times. `tests/test_settings_together.py` has one test for each, `tests/test_names.py` checks every global name.

- 2.146.1 (owner: is changing the automatic schedule mid-day a problem?): `auto_done` {until, charge, ran} is saved by `clear_auto_schedule` (3 days back, AUTO_DONE_KEEP); `_done_before("charge")` joins `done` in `sync_auto_schedule`, and `_as_it_ran` replaces the past up to `until` in `_as_if_on` (its blocks are gone from the entries and your slots that gave way are back, neither being what ran). `clear_auto_schedule` calls `_note_started`, so `ended_now` unplugs.

- 2.146.0 (owner: a stop near the end needn't alert; look at the log's other warnings): `stop_watch.NEAR_END_S` (5 min) and `_charging_until` (joins slots that follow on) decide "mid-plan"; `_running_on` is unchanged for `tick`. `ha_link`: link lost is INFO until `LINK_LOST_WARN_S`, `_couldnt_read` for the three calendars/sensors (INFO while it restarts), `notify(hold=True)` keeps messages in `_held` while `_call` is None and `_send_held` sends them on connecting. `__main__.Drops` decides when a lost supplier connection is a warning. `apply_ready_time` warns when `tries > 1`.

- 2.145.3 (owner: lists cut off in House View, then here too): setupCombo lists are position: fixed, kept with their box by `place`/`step` while open (`.rows` has overflow hidden, which cut them off); the same in all the add-ons with it.

- 2.145.2 (owner's diagnostics, 23 Dec): 2.143.1's wait after the ready time is put back never ran, as __main__ only used shown_slots while nudge.active: the mapping is now ReadyNudge.shown_plan, used by __main__ and tested. "Ready time not set" is INFO on the first try, WARNING from the second (log_notify sends warnings to the phone).

- 2.145.1 (owner: not laggy on phones): EGG drawing cost (measured on a phone-sized page at a quarter speed): art() and plate() stamp still pictures (wings, bees, bells, the wood, sunbeams), the dimming is a CSS layer under the canvas, mix() is cached, canvas capped at 1.75x under 640 px, and lean/sharp step down on slow frames (never under .62) and back up.

- 2.145.0 (owner: more elaborate, like a professional designer): EGG rewritten as canvas scenes (one loop, tick(dt); particles throwOne/move/paint; art() caches painted pictures, glow/puff/halo lights, shell/rocket fireworks; PLAY[id](s) sets s.end / s.back and gives draw(t); s.on(t, fn) for beats; s.big). Eases sharpness on slow devices; a big one fades out what is playing. No literal 360. Shared verbatim: OCPP, EVDC, template. Changelogs still do not say what the eggs are.

- 2.143.0 (owner: performance pass): index served with an ETag and Cache-Control no-cache (304 when If-None-Match matches; not gzip, HA ingress already compresses); /api/events fed by src/event_hub.py EventHub (one 1 s loop while a page is open, snapshot + on_refresh once, the same compact JSON for every page; join() gives a fresh first event); jsonfile.save serialises at once and, after jsonfile.start_background() (run() start), writes in a jsonfile-writer thread, newest per path, load() waits for a queued write, sync=True for migrate's PENDING, stop_background() at shutdown and atexit. Tests: test_event_hub.py, test_jsonfile_background.py; test_api index test now expects the ETag/304 (test_api not runnable in the cloud sandbox: no aiohttp/pytest-asyncio; driven with a stub instead).

- 2.142.6 (owner): the big Christmas tree grows as one: the trunk rises, the tree grows up from the ground (backOut, then a sway), its tiers unfold bottom-up from folded (origin at each apex), the garland draws on (pathLength 100), then baubles; one big easter egg at a time (EGG counts a big one's sprites in bigLive; a 5th quick click while one is on, or about to start, plays the normal one). Shared with EVDC 0.63.7 and the template 0.1.25.

- 2.142.5 (owner): each Christmas sleigh at a random height (14%-62% of the screen); the big one's tree vanishes as the star bursts (fades over .715-.74 of its run). Shared easter egg code, also in EVDC 0.63.6 and the template 0.1.24.

- 2.142.4 (owner: clean up, then optimise): removed unused page code (mergeRuns, txt, fieldsLine, a stray DAY, .grid.tiles, #sc-provider); Python had no dead code (automation/common.py's imports are the package's shared namespace; client.py on_* are OCPP handlers). Page polling: refreshActivity is incremental (since a second before the newest, deduped; full every 5 min; no redraw when nothing new); Read only comes from SharedState.read_only (set in HaLink._reset_logic) via the event stream instead of /api/sensors every 10 s; Sessions' energy/daily (14 days of HA history + statistics) cached 5 min in the page. Easter eggs PACE = 1.3 (owner: felt rushed). Not changed: index served uncompressed (HA's ingress compresses to the browser).

- 2.142.3 (owner: animator review, all of it): EGG engine reworked: fly(fn, ms, {ease, face flip|bank|tangent, stretch, pop, fade}) samples eased paths every ~25 ms, turns by squeezing through sx 0, banks/stretches; sparks are radial-gradient dots (no box-shadow), counts x0.55 under 640 px; icon press anticipation (play() waits 85 ms); drop() squashes/bounces/rolls; Summer holidays beach is one .egg-beach strip (showBeach, prepended in the layer, kept up by each click: later clicks had hidden earlier crabs); big Christmas is now a tree growing from the bottom, baubles lighting, the star swelling until it bursts (owner didn't like the sleigh's loop-the-loop); reindeer and sleigh are separate sprites bobbing out of step.

- 2.142.2 (owner feedback on the easter eggs): sprites hidden until their own animation starts (fill forwards + .egg-sp opacity 0; Spring's petals had waited bunched at the flower); Easter clicks after the first hatch at a random place (PLAY gets the click count); Summer holidays = a crab on a beach, the big one a breaking wave that carries the crabs off (gull and small wave gone); shooting stars cross the whole page; Christmas sleigh throws presents out of the back, the big one loops the loop with snow and presents piling up (stars gone). Changelog kept vague on purpose (owner).

- 2.142.1 (owner: the changelog shouldn't say what the easter eggs are): the 2.142.0 entry rewritten to a hint (an exception to not rewriting old entries, at the owner's request). DOCS.md still describes them.

- 2.142.0 (owner idea): click a banner's .season-sprig (role=button) for an easter egg; 5 clicks within 2.5 s = the big version. EGG engine in the seasonal block (after `let ro = null, shown = null;`): sprites in a fixed .egg-layer animated with WAAPI (sprite/along/burst/rocket/drop/hatch), one PLAY function per season id; reduced motion = a nod; max 120 live sprites. Shared verbatim with EVDC. Avoid the literal 360 in the page (test_suppliers checks for a built-in 6-hour limit): spins use 1turn / 2 * 180. Card picture fix: .card.season-in::after top 3px height 20px and the first h2 padded 30px (it covered All activity). Banner only button removed (owner: same as unticking the boxes).

- 2.141.1 (owner: didn't like the one-sentence banner mockup; keep the rest of the unbuilt ideas for later): #o-soc-tile hidden when soc_percent is null (.ov-stats > .stat[hidden]); the lifetime meter dropped from the This session tile and its tooltip ('None yet' before any session).

- 2.141.0 (owner: UX review items 3-6, 10-14): Overview Current session card removed, its facts in the banner's This session tile (#o-sess, drawSessionCard; last session when none); Smart charging moved under What happens next (.un-sup, #sc-*; card shown when smart.data or automation; sensor under details.sc-from, problems in #sc-body); OCPP messages card moved to tab-debug top (o-to-logs handler gone); chart key from a `drawn` set; Sessions end column: pill only for Remote/restarts, else unpluggedBy() from plugged spans (+-2 min); fallback 'Started by <supplier>'; rowList() takes `group` per row (.rows-group) and `dots` (data-dot ok/warn/err from the summary's chips) - Automations grouped, Health Status dotted; kW/kWh to 1 decimal (house load keeps 2); season Banner only (#season-light: cards/now/scene off); phone header one line (.sc-nm hidden, #live-text hidden, title on #live).

- 2.140.0 (owner): every tab's `.bnr` has `data-season-hero`; the seasonal block loops over all of them (fx and sprig on each, one ResizeObserver with a size per banner, drawn when a hidden tab is first shown; the hat only on the first, the Overview's ring). Health banner keeps warn/err colours (excluded by the CSS).

- 2.139.2 (owner: the replans' triggers weren't recorded): `sync_auto_schedule` works out `_replan_reasons()` once the same-plan check fails (new rate days by kind, changed rates, blocks, limit, each `how` item incl. house profile average and battery size, est with 'new wholesale prices read' when future_status.read_at > planned_at, highs, v, key; key None uses auto_plan['replan_why'] set where it's cleared: Plan again, saving sessions, slot changed to going, un-skip). Held for a block going: `_replan_held` (text, kept over a preview) adds 'it waited for its block going to end (HH:MM)'. Log line 'Why now:'; activity title 'Automatic schedule planned again'.

- 2.139.1 (owner, 16 Dec: the nudge worked, Octopus stopped 10:02 and started again 10:05, but planned to the moved 11:30 and the plan check warned "past the schedule's unplug"): ReadyNudge keeps `original_at`/`set_at` and `shown_slots()` shows a slot ending in (original, moved] as ending at the original; __main__ `supplier_plan()` passes it. activity `log_title()`: a log line without "head: rest" is titled up to its first bracket, ;, ' - ', '. ' or ', ' ("Home Assistant link lost").

- 2.139.0 (owner: UX idea from a mockup): `src/activity.py` ActivityLog (activity.json, 14 days, max 3000; event {at, cat [charging|schedule|supplier|problems|other], who, level info|warn|ok, title, why, details [[k, v]], go}) and LogEvents (WARNING+ from src.* as problems, once an hour per message, `hide_secrets`; src.stop_watch / src.ready_nudge skipped: they add their own). Hooks in __main__: `note_plug` in do_plug/do_unplug (WHO by source; schedule plug-ins say whose slot from last_event's source), `ready_time_guarded(note=True)` (the nudge passes note=False and notes via `nudge_note`), `supplier_stopped`/`supplier_started` wrappers (mid-plan = warn), `automation.on_activity` from `_log_auto_plan`, a Started event. GET /api/activity (?since, ?limit), bundle part `activity`. Page: Overview card #o-act-card (latest 6, Show more) and Sessions #s-act-card, filters, click to open details + fixButton go.

- 2.138.0 (owner: UX item 1): at max-width 640px `nav` is fixed to the bottom (icons with a tinted pill for the tab you're on), body padding-bottom 70px, toasts above it, bigger .btn/.small/.fix (selectors with `body` where a later rule would win). The Overview order was left: it already leads with the charger. EVDC 0.61.0 and template 0.1.19 the same.

- 2.137.0 (owner: UX item 2): `undoToast(text, undo)` (#undo-toast, UNDO_S 10, ring via stroke-dashoffset). Editor save -> `undoEntries(entries before, skips it added)`: re-posts the entries with `seen` = now, unskips the added skips; skip / unskip / skip-this-one undone the other way (`undoSkip`); Clear the schedule too. Saved at once, not held (a slot may be about to start). A deleted automatic block isn't put back (set_schedule drops stale add-on ids): it plans again.

- 2.136.0 (owner: UX items 3-5 from a mockup): problems carry `fix` {label, go "tab:row" | post "api path" | href} (smart_charging.py, kraken.py, schedule_sensor.py, ha_link `_check_supplier`); page `fixButton`/`goRow` and a delegated click handler. `ha_link.integration_changes_seen()` + POST /api/supplier_changes/seen; `check_plan` returns `ready_fix`, POST /api/automation/ready_time -> __main__ `ready_again` (apply_ready_time, only in a plug or charge window). Settings: `rowList` returns its list, `foldRows(list, key, sum)` folds Advanced (localStorage `ocpp-settings-advanced`; search opens parent details). Text colours: `--link --ok-t --warn-t --err-t --info-t` (light: color-mix with black, so HA's theme colours too; dark: the colours), dark --text2 #a5a5a5, `:focus-visible`, prefers-reduced-motion. EVDC 0.59.0 and template 0.1.17 have the same.

- 2.135.2 (owner, 15 Dec: card said 7h 38m used, Over, really 6h): `capUse` (index.html) counts used from `sessionsData` (each finished session `round(duration_s/1800)` half hours, the current one's elapsed time), `smart.data.periods` only for what's planned (and for used before the sessions load). Octopus's completed dispatches span unplugged gaps and can miss a session.

- 2.135.1 (owner, 14 Dec: a restart at 17:49 warned "started inside a plug-in since 15:30"): `_apply_auto` (auto_plan.py) adds `dict(one_off(y, "unplug"), only_off=True)` where a block ends at an existing unplug; `in_charge_window` only looks at AUTO_SOURCES entries, so without it the 15:30 block was open-ended. Fixed at the next plan.

- 2.135.0 (owner, 14 Dec: Octopus stopped mid-plan again just after 11:00 with the ready time 11:30;
  stop days 28/29 Nov, 1/2/14 Dec, always in a slot crossing 11:00; the 6 h cap resets at 12:00, counts
  session charging time in half hours, wasn't over; 28/29 Nov billed off-peak). `src/ready_nudge.py`
  ReadyNudge: on a StopWatch mid-plan stop (__main__ wraps `cp.on_supplier_stop`), the ready time (read
  from `ha_link.ready_time_value()`, the ready entity's state) is set via `ready_time_guarded` to the
  next occurrence + 30 min (only if within 3 h; pick_ready_time takes the latest allowed, so EDF 11:00
  can't move); put back to the original's next occurrence when the plan sig (start/end/source) differs
  from the one at the nudge after >= 5 min, after 30 min, or at once when unplugged; left alone if the
  value is no longer the one set; 5 tries 60 s apart then a warning. `/data/ready_nudge.json`;
  `stop_watch.note()` adds followups `{"ready_time": ...}` to the latest stop; bundle `ready_moved`.
  The plan check sees the original while nudged (`supplier_plan` wrapper in __main__). Setting
  `nudge_ready` (on), card "Move the ready time after a stop" in place of "Stay at Finishing after a
  stop", which was removed (owner: didn't help): RemoteStop always ends in Preparing again; a saved
  `stay_finishing` is ignored. Untested against Octopus.

- 2.121.0 (owner: a search for settings, a search icon top right; then: the template too): header
  `#search-btn` + `#search-pop` (after </header>); the JS indexes the page when opened (searchIndex():
  every `details.row-item` and `.card` with an h2, and every `.row` with a `.grow` label and a control,
  with "Tab › list › card" paths), scores title > path > body, top 12; searchGo() showTab()s, opens the
  details, scrolls, flashes `.search-hit` and focuses the control. `/` and Ctrl+K open it. Self-contained
  (needs only $, esc, showTab): the same block is in addon_template 0.1.8 (scratchpad
  search/add_search.py adds it to a page). addon_template/src/static/index.html is read-only on the
  owner's PC (Windows denies writes): 0.1.8 was written as index.search.html for the owner to move over.

- 2.129.0 / Sig 0.47.0 / template 0.1.12 (owner: light/dark/auto/sunset, plus day and night theming,
  from a mockup; owner then said nothing with sunrise/sunset times: no title-bar chip, no timeline
  shading). One block in all three, `// ---------- light or dark (Settings › Appearance)` at the end
  of index.html (source scratchpad dn/block.js, put in or replaced by dn/integrate.py), plus a line
  at the top of <head> (`window.LOOK_KEY` = the page's theme-key prefix; sets data-theme and
  data-look-fixed before paint from localStorage `<key>-mode` / `<key>-sun`). Modes auto/light/dark/
  sunset; sunset reads `sun.sun` from the HA frontend (`parent.document.querySelector('home-assistant')
  .hass.states`), same-origin like applyHaTheme; not in HA: as auto (a note says so). applyHaTheme
  returns early while data-look-fixed is set; switching back to auto clears it and re-runs it.
  `<key>-daynight` off turns off the touches: `[data-daynight=day|night]` on :root, `.dn-sky` (sun, or
  moon and stars and a darkening) first in `[data-season-hero]`, the seasonal scene's sky. Fires
  `lookchange` (OCPP redraws its chart, Sig its SoC chart). Client-side only, no settings API change.
  2.130.0 / 0.48.0 / 0.1.13 (owner): the touches only with Sunset (and the sun known); the switch row
  (`#c-daynight-row`) hidden otherwise. Dark palette grey (owner): --bg #34363a, --card #2a2c30 (cards darker
  than the page), --code #222428. 2.131.0 / Sig 0.49.0: `.setbar` background var(--card) (was var(--hover),
  a lighter shade of the card; owner).

- 2.128.0 (owner): seasonal extras 2, 3, 5 from a rendered mockup (card pictures with a Christmas
  snow cap, a mark by Now on the timeline, a scene at the bottom of main), all 12 themes, each with
  its own switch: `seasons.cards/now/scene` (bool, default true; `SEASON_PARTS` in app_settings.py,
  older saved settings load with all on). In block.js: `X` (assets per theme), `extrasCss()`, a
  `<style id="season-extras">` and `.season-scene`; all under `:root:not(.basic)`. Sig 0.46.0 and
  template 0.1.11 (owner asked) have the same block and `SEASON_PARTS`, with only the cards and scene
  switches in their season card (no Now timeline there). 2.132.0 / 0.50.0 / 0.1.14: cards whose overflow
  clips (`.card.rows`, sched-card) get `.season-in` from apply(): deco top 6px, cap top 0 (inside);
  none on a card whose first child is a `.bnr` (`:has`). 2.133.0 / 0.51.0 / 0.1.15 (owner chose from a mockup):
  snow cap 20px (top -8; inside 19px, with the list card's h2 padded to 22px), and in light mode a
  drop-shadow edge (#a9bccf line + soft shadow). Owner turned down: season-specific top edges
  (blossom/bunting/leaves) and snow on roof tiles. 2.134.0 / 0.52.0 / 0.1.16 (owner, from a mockup): Christmas
  cards have a fir garland with coloured lights (`garland()`, a 96px tile, `capTile` = repeat-x, 26px)
  instead of the snow cap, and a wreath (`wreath()`, `decoMid` = centred, 42px) instead of the corner
  holly; neither on a card whose first child is a `.bnr`. The snow-cap CSS branch is kept for a
  non-tiled `cap` (no theme uses one now). Overview › Smart charging: `capUse()` /
  `capUseHtml()` in index.html, minutes of `smart.data.periods` (completed + planned, merged) since the last fixed reset (or the last N h
  rolling) used / still planned, against `limit_min`; client-side only. What happens next: supplier
  slots are an outline box (`.un-bar .sup`, border in the provider colour, dashed when planned),
  no fill, so the seasonal plugged-in stripes show (owner's screenshot).

- 2.127.0 (owner): the RemoteStop transactionId mismatch (Octopus sent 1796313615 = its clock time
  16:00:15 UTC, having given 1 at StartTransaction; the earlier 1790607644 was the same kind) is
  logger.info, not warning (log_notify sends warnings to the phone); still accepted, single
  connector; test_client asserts the level (runs on CI only). Overview "What happens next": an
  unplug step is left out when a plug-in step (or Now, while plugged in) already says "until" it
  (`covered` in drawNext); one on its own is still shown.

- 2.126.0 (owner asked for the larger refactor): src/automation.py split into the package above by
  scratchpad perf/split.py (by its section comments) plus a move of the "when" methods out of the
  auto section into timing.py and saving_snapshot/_pre_window into sessions.py. Checked: all 118
  methods, 36 functions and the class attributes are AST-identical to before; no method name is in
  two parts (so MRO order can't matter); no `global` statements; timeline fuzz (300 schedules) and
  the bundle checks identical. Tests that patched src.automation.asyncio / PENDING_TICK_S now patch
  the loop/status modules; test_suppliers' "no supplier in the code" scan now covers src/**.
  Not split (no way to run their tests here): client.py (needs the ocpp library), __main__.py
  (closures over everything in main()), static/index.html.

- 2.125.0 (owner: clean up and make efficient; chose safe/measured). Profiled with scratchpad
  perf/harness.py on the 3 Dec bundle (274 entries, 179 skips): `timeline()` was ~85% of every
  automation_loop tick (12 ms CPU/tick; now 1.8 ms). Changes: `_local` memoised per `_localize`
  (dict, reset if `_localize` changes or > 20k); `_occurrences` handles a one-off directly; skips
  looked up in a set of (entry_id, date) (2-key dicts only, as `{..} in skips` did); the same-minute
  plug/unplug drop pass indexed by time (was O(n^2)); `_parse_hhmm` cached for strings. Output checked
  identical to before over 47 start days incl. DST (perf/equiv.py). Page: sensors poll every 6 s on
  Settings/Automations (was 2), drawRowSums every 2 s on row tabs only (was 1 s everywhere).
  MessageLog saved every 300 s (was 60). `src/timeutil.py` (now_iso, iso_utc) replaces 4 copies of
  _now_iso and 2 of _iso. Left as is on purpose: index.html no-store/no ETag (test_index_is_never_cached;
  HA ingress compresses to the browser, so no gzip from the add-on); the Dockerfile is already lean
  (3 deps, alpine, --no-cache-dir, compileall); no dead functions found.

- 2.124.0 (owner: automated logging for the 10:00-12:00 stop): `src/stop_watch.py` StopWatch. Client hooks
  `on_supplier_stop({"started","energy_kwh"})` (RemoteStop) / `on_supplier_start()` (RemoteStart); a
  snapshot from __main__ (`stop_snapshot`: charger state, schedule in_plug_window/next_unplug/ready_status,
  `ha_link.dispatch_slots()` = the dispatch sensor's planned slots unmerged via
  `smart_charging.planned_slots`). Mid-plan = a slot runs on > 2 min after the stop and the schedule
  stays plugged in > 2 min: WARNING with the plan, watched (tick every 30 s in `stop_watch_loop`):
  start logged; else warnings at 5 and 15 min, outcome when the plan ends or it's unplugged. Plan
  changes (start/end/source, not kWh) logged while plugged in. `/data/supplier_stops.json` (30 stops,
  60 plan changes), `/api/supplier_stops`, bundle part `supplier_stops`. Seasonal block: styles by
  `[data-season-hero]` (Sig's renderState rewrites #o-bnr's className); drift lower. Template 0.1.10 and
  Sig 0.45.0 (seasonal look, owner asked) in the same commit.

- 2.123.0 / addon_template 0.1.9 (owner: seasonal theming, a theme for each month, the month set in
  Settings, in the template too). One self-contained block at the end of index.html (the same in
  both; source scratchpad season/block.js, put in by season/integrate.py): `SEASONS` (12: newyear,
  valentine, spring, easter, bluebells, midsummer, seaside, meteors, harvest, halloween, bonfire,
  christmas; each gradient, sprig, optional lights/hat/slot, fx(W,H,rnd) -> SVG). It fetches
  ./api/settings itself; `seasons` {on, months {id: 0-12}} validated by `valid_seasons` /
  `SEASON_DEFAULTS` in app_settings.py (both add-ons; partial months filled with defaults). It
  decorates `[data-season-hero]` (#o-bnr in both): `.season-hero` gets `--season-g` unless .warn/.err/.off
  or .basic; an SVG redrawn by ResizeObserver (`.bnr svg` is 18px: the block's rules need
  !important); chip before #search-btn (click: Settings, opens #season-card); lights at the header's
  bottom. Sets `data-season` and `--season-slot` on :root: OCPP colours `.un-bar .plug` with it. No
  "360" in page code (test_suppliers forbids it). Card "Seasonal look" in the Appearance list
  (rowList, icon `season`). Also fixed: 2.122.0's "Stay at Finishing after a stop" card wasn't in
  a rowList.

- 2.122.0 (owner, 1 and 2 Dec: Octopus stopped the 10:00-12:00 slot at about 11:00 both days, its own
  dispatch still current to 12:00; at 11:01 its planned dispatches were 10:01-11:00, 11:00-11:30,
  11:30-12:00: the plan split at 11:00, it stopped the session there and never sent a RemoteStart for
  the next part. A manual replug got a start then a stop a minute later; smart charge off in the
  Octopus app and a replug worked. Not the 6h limit, nor a rolling 24h: checked against the session
  history). After RemoteStop the add-on used to send Finishing then Preparing at once (Finishing ->
  Preparing in OCPP 1.6 = the user restarted). Now `ChargePoint.stay_finishing()` (Settings › Stay at
  Finishing after a stop, `stay_finishing` in sensors.json, on by default; wired in __main__) keeps it
  at Finishing; RemoteStart is accepted while Finishing (`_preparing_then_start`: Preparing, then
  the start); do_plug from Finishing goes to Preparing; automation_loop's re-plug counts Finishing as
  plugged in and waiting. Overview sub-line for Finishing. Untested against Octopus: if it still
  doesn't restart, the smart-charge switch toggle (switch.octopus_energy_…_intelligent_smart_charge,
  off, replug, back on at the slot's end) is the next idea. DOCS fixed: re-plug never re-plugs while
  the supplier's slot is running (slot_now counts as scheduled), the docs said it did after the next
  :00/:30. tests/test_client.py can't run in the cloud or on the owner's VM (no PyPI for `ocpp`):
  the three new/changed client tests are for CI.

- 2.121.1 (owner: after updating to 2.121.0 at 16:23 it plugged in "inside a scheduled plug-in
  (since Mon 15:30)" with the ready time 18:30, through a 17:00-18:00 saving session, though the
  15:30-16:00 block had unplugged at 16:00 and the 16:17 plan had nothing until 18:00): the schedule
  as loaded at start-up had a plug-in at 15:30 whose unplug didn't count (root cause not pinned down:
  likely a past skip/one-off from the give-way or session layering). Guard: `last_run` is saved
  (automation.json, after each scheduled unplug); `Automation.startup_plug_ok(since)` refuses the
  start-up plug-in if the last unplug was after `since`, or if `next_unplug` isn't before a coming
  saving (not free) session; logs a warning. Test
  test_startup_doesnt_plug_in_for_a_stretch_already_unplugged_or_over_a_saving_session. If it recurs,
  get a diagnostics bundle (automation.json) straight after a restart to find the stale entry.

### Known limitations (deliberate, or left for now)

- **Saving sessions vs the automatic schedule** (2.120.2): `_move_for_session` doesn't move a stretch whose plug-in has source `auto_schedule` (`replanned`): like "bank" it only takes the session's time out, adds no moved parts (no purple), and the auto plan (key reset by sync) plans again around the session. Owner had seen the hour before a session drawn purple (a moved part) with Plug in before a session off.
- **Automatic schedule card layout** (2.120): status line `#as-sum` + Plan again now, the table fold `#as-plan`, then `details.sec` sections (`#as-sec-charge`, `-batt`, `-house`, `-rates`, `-show`), each with a summary line filled by `asSummaries()` (called from `drawAutoSched`); open state in localStorage. `drawAutoSched` returns until both `sim.edit` and `auto.data` are in (2.120.1: else on page load it looked off and wrote "Off: reading the rates…" over the table); with no plan it resets `planTableAt` so the table is read again when one comes. New settings go in the matching section, with a short note and detail behind `details.more`.
- **Axle export event bonus** (2.119): setting `auto_axle_bonus_p` (default 100p/kWh) → `Automation.axle_bonus_p`; `_with_axle` adds it to the export rates (known and estimated, after the estimate is made) in Axle's export events (`saving_sessions` with supplier starting "Axle", not free). In the plan key (`how["axle"]`).
- **Slot moved to have started** (2.117): `set_schedule` / `set_skips` (un-skip) note `in_plug_window()` before the change; if after it there's a window that wasn't (`_note_started`), `started_now` is set and `automation_loop` plugs in (and sets the ready time), as `turned_on` does. The slot's plug key goes in `auto_plan["yours"]` so the automatic schedule doesn't skip it again. An edit to a slot already going doesn't trigger it (so a hand unplug stays). 2.118: the reverse, `ended_now`: a change that ends the window going (end before now, skipped, deleted) unplugs at once unless a charge window is going.
- **House load** (2.114): settings `auto_load_entity`, `auto_battery_kwh`, `auto_battery_entity` (2.115: the size from a sensor, read every 5 min via `all_states`, used while it reads, else the typed size; `house_load.battery_kwh`), `auto_load_drain`, `auto_load_kw` (2.116: an average typed in, flat all day, used without the sensor or while it can't be; `house_load.choose`). `src/house_load.py` reads 7 days of hourly statistics into 48 half-hour kW averages (every 6 h, in the auto loop); `Automation.house_profile`/`battery_kwh`/`load_drain`, hashed into the plan key (`how["house"]`). `best_value(house=, unit_kwh=, drain=)`: an empty `dear` half hour costs kWh × import p (score: ÷ kWh per unit); with drain the battery runs in quarter units and the house takes its use first. Trace rows are (t, act, %, house p); the table's row index 9 is house p. The owner earlier declined a flat "% an hour" drain; this sensor-based one was asked for.
- Value mode ties (2.113): `best_value`'s score is (earned, -half hours empty in `dear`, -charges, -separate charges); `dear` = half hours still to come that aren't forced (not off-peak/free session/plugged in). So of equal plans it keeps the battery from sitting at 0% where the house would import at the peak rate. Only a tie-break: it never costs earnings (a real house-use cost was declined earlier).
- Ties in value mode fall arbitrarily (e.g. charging 07:30 vs 05:30 earned
  the same); on a **flat export rate** slots can shift on each replan.
- Value mode cycles the battery whenever export beats about 7.8p (no
  battery wear or house use modelled).
- The planner's "Automatic schedule planned" log line doesn't say why it
  planned again (offered, not done).

## House View (new)

- **The owner's house is never in this repo** (promised: the repo can be public). The add-on ships a
  made-up one (`src/sample_house.json`); theirs is a JSON file loaded in Settings, kept in
  /data/house.json. Don't put its layout, address or photos in code, docs, tests or changelogs.
- `src/static/house-view-card.js`: everything drawn (`window.HouseView`) and the card. In order: the
  shaders, the builder (house file to triangles: `buildFloor`, `fitting`, `PIECES`, `buildRoof`,
  `buildPorch`, `buildSite`), the view (`HouseView`), `roomLights`, the card. 16 numbers a corner;
  each surface carries its room, so light never leaks through walls. Walls are cut low in the vertex
  shader by which way they face (`aWall`), not rebuilt. Drawn only when something changes; a slow
  device draws smaller while moving and sharp when still.
- `src/house.py` checks and keeps the file; `src/lights.py` the rooms' lights (kept in
  settings.json by room id, so they survive a new house file) and the suggestions.
- `src/card_data.py`: as Neighbourhood View's, a private `www/house-view/house-<token>.json`
  (`house_url` on the status sensor). `house_url` is left out of the page's state on purpose, so it
  isn't in diagnostics bundles.
- The house file format is in its DOCS.md. Render it headless with Chromium's
  `--use-angle=swiftshader`.

## Neighbourhood View (new)

`neighbourhood_view/` (from `addon_template/`). The owner asked for: Settings with postcode + house
number; an Overview drawing the surrounding streets with the house in the middle, in the style of a
low-poly isometric map; and a dashboard card that's the only card on a page and scales to any
device. Choices the owner made: OpenStreetMap data, a fixed isometric picture (not 3D/rotatable;
quarter turns are allowed), about 250 m around, add-on and card together.

- `src/scene.py` (pure): Overpass queries, projection to metres (x east, y north) around the home,
  clipping to a 500 m square, building kinds/heights (houses get a gable roof on their min-area
  rectangle), roads/rails/areas/water, synthetic trees (parks, woods, residential streets; seeded
  by position so they don't move), `find_address` (house number + postcode within 400 m),
  `pick_home`. `tests/osm_sample.py` is a made-up neighbourhood in Overpass's form.
- `src/places.py`: postcodes.io + Overpass (two servers), `SceneStore` (/data/scene.json, made
  again after 30 days, on an address change or Refresh), `picked_home` (a building clicked on the
  Overview: saved as `picked` {id, lat, lon} in app settings; the map is re-centred on it).
- `src/static/neighbourhood-view-card.js`: the renderer (`window.NeighbourhoodView.render/draw/fit`,
  axonometric: yaw 30° + quarter turns, 35° elevation, painter's order by depth) and the card
  `custom:neighbourhood-view-card`. The page loads it from `./card.js`. `fit()` zooms in around
  the pin (up to 2.4×) when the box's shape is far from the drawing's (phones upright).
- The card reads `api/scene` through ingress: `supervisor/api` websocket calls for `/addons`
  (slug ending `_neighbourhood_view`), `/addons/<slug>/info` (ingress_url) and `/ingress/session`
  (cookie `ingress_session`, path /api/hassio_ingress/), so it needs an admin user. Config
  options: `label`, `height`, `addon`, `url`. In a panel view (`isPanel`) it fills
  100vh minus the header.
- `src/card_install.py`: writes the card to `/homeassistant/www/neighbourhood-view/` (config.yaml
  maps `homeassistant_config` rw) and adds/updates the Lovelace resource
  (`/local/neighbourhood-view/neighbourhood-view-card.js?v=<version>`) over the websocket.
- Not tested against the real services (the cloud sandbox couldn't reach postcodes.io or
  Overpass); the UI was checked with a stub server and Playwright. Icons: its own since 0.28.1 (a chunk of street, a house and a pin; drawn as SVG and rendered to PNG).
- 0.2.0 ("like a video game", the owner's aim: replicate their reference image with their street):
  per-building looks seeded by OSM id in the renderer (`rnd(id, salt)`): house wall/roof palettes,
  gable or hip roofs, chimneys, windows per storey + a door; blocks with window grids, shop fronts
  (glass + coloured fascia), rooftop boxes. Python: house storeys by id hash when untagged
  (`HOUSE_STOREYS`), tree sizes 0.6-1.8, parked cars (`_cars`, `scene["cars"]`: x, y, angle, colour).
  Renderer: pavements (`PAVE` 2.8 m each side + kerb) and centre lines, three tree kinds,
  `box()` helper, zoom (+/−, `NeighbourhoodView.zoom`, steps 1-6x around the pin; the pin keeps
  its screen size).
- 0.3.0: the board is a chunk torn out of the ground: `outline(H, seed)` in the renderer (a rounded
  square, R 34 m, inset by smooth noise + jitter + the odd bite; per-point earth depth and soil
  share; seeded by the scene's lat/lon), drawn as turf/soil/rock side faces (visible ones, back
  first) under a top polygon with a turf stroke; it's also the clipPath, and buildings with any
  corner outside it (and trees/cars outside) aren't drawn (never the home).
- 0.4.0 (after the owner's first real map, RG31: terraces looked like fins, and it wanted to be
  closer): `_face_streets` turns each gable rect so the ridge runs along the nearest street
  (within 40 m, grid of 40 m cells); zoom starts at 2.6× (`ZOOM_DEFAULT`, key
  `neighbourhood-view-zoom2`, steps to 9×), and the box-shape zoom is √'d on top of it (max 10×).
- 0.5.0 ("more green"): base ground is lawn (`C.ground`), landuse retail/commercial/industrial
  etc. → area kind `yard` (hard standing); `_garden_trees` (16 m jittered grid, 33%, off roads +
  pavements, buildings, paved/yard/water/pitch areas); a grass verge on minor streets.
- 0.6.0: weather + people + night. `ha_link.ENTITY_KEYS` = `weather_entity` and `person_1`..`person_6`
  (the template's example entity is gone); `sun.sun` always watched under HA. `src/live.py`
  `compute()` → `state.live` {night, weather, people} for the page; `/api/scene` also returns
  `entities` so the card builds the same itself (`liveFrom(hass.states)`, redrawn when it changes;
  card options `weather`, `people`). Renderer: `CTX` (night, per-building lit share, smoke);
  night = regex tint of every #rrggbb except the lit-window colours `LIGHT`/`LIGHT2`; faces of
  who's home above the pin; HTML overlays (`overlays()`: rain/snow/fog/cloud/sun/flash CSS layers
  and chips). The owner's day-time idea was open: chimney smoke + faces were chosen.
- 0.7.0: map size setting `radius` (default 150 m, was 250; 50-500); `SceneStore.fits` compares
  `half`, so a saved map of another size is made again. Other places: settings `places` = up to 6
  `{zone, side (left/right/up/down), radius 30-400}`; `__main__.make_places` reads zones from HA
  states and `places.fetch_area` makes each scene (no house), kept in `/data/places.json`
  (`PlaceStore`, keyed by zone; refetched when the zone moves, its radius changes or after 30 days).
  `/api/scene` returns `places: [{zone, side, name, scene}]`; `/api/places` (POST) and `/api/zones`.
  Renderer: `island()` draws one scene, `draw()` composes home + places (left/right in columns as
  tall as home, up/down in rows as wide, scaled down to share), `whereabouts()` places people (home
  → GPS on any island → zone name = their state → away), tapping an island (`.nvisl`) focuses
  `fit()` on it. People's `lat`/`lon` added to live.
- 0.8.0: places only drawn while someone's there (`draw()` filters on `whereabouts`); `island()`
  returns `ends` (street points every 6 m on screen) and `nearestPair` + `bridge()` join home to
  each place (drawn after the islands). Focus is kept by zone (`data-k`, `el._nvFocus`), dropped
  when that island goes. Gap 0.025 × home width (was 0.06).
- 0.9.0 (owner: "as a game's graphic designer, make it look even better"): `render()` puts a CSS
  sky behind the SVG (`.nvsky` day/grey/night, `CLOUDS` puffs drifting, stars at night) and a
  vignette over it; the SVG is `position:relative`. In `island()`: shadows (`V.s` direction,
  `hull()` of footprint + shifted footprint, trees as ellipses; day only, one group at .2),
  street lamps (`lamp()`, every ~34 m on the pavement, light pools via a per-island
  radialGradient whose stops use `LIGHT` so the night tint leaves them), floating `shard()` rocks
  under the front edge (bob with animateTransform; `low` extends the box), water shimmer, a
  pulsing ring round home, pin label drop shadow.
- 0.10.0: zebra crossings (street segments intersected pairwise, with 1.5 m tolerance, so shared
  nodes, ends on another street and plain crossings all count; a junction needs 3+ legs; stripes
  w/2 + PAVE + 1.8 m back on each leg). Water areas: radialGradient fill, darker edge, animated
  ripples. Birds: two flocks in `draw()` crossing the whole box on a loop (SMIL, flapping by
  animating `d`), not at night or when wet. Seasons: `CTX.season` from the month (`opts.month`
  overrides, for tests), AUTUMN/WINTER/BLOSSOM tree palettes (conifers stay green), duller ground
  in winter; `CTX.snow` (weather snowy / snowy-rainy) whitens roofs, ground, grass areas, verges
  and trees via `snowy()`.
- 0.10.1 (owner: bridges stood out; make them S-shaped): `island().ends` carry the street's screen
  direction [x, y, dx, dy]; `bridge()` is a cubic Bézier leaving each end along its street (70%
  street, 30% towards the other end), arching 2.6 m, 3.6 m half-width, in kerb/road colours with
  slim sides and low rails.
- 0.11.0 (owner: weather on the map, e.g. puddles; autumn leaves falling): `island()` now wraps
  `islandDrawn()` and darkens `C.road/pave/kerb/path` while wet (restored in `finally`). CTX flags
  `wet`, `hail`, `windy`, `leaves` (a budget of 90 falling leaves a map). Puddles every 16-38 m by
  kerbs/pavements/paths (blobs + highlight, some with SMIL ripples); 70 splashes (or hailstones)
  over everything. `tree()`: autumn thinning (35% of turned) and winter bare (turn < .4) as branch
  paths; leaf litter; falling leaves/petals (translate + rotate SMIL). Wind: trees wrapped in
  `.nvsway` (CSS, transform-box fill-box). Shadow opacity .07 under a grey sky; none for bare trees.
- 0.11.1 (owner: road sizes should line up at both ends): `ends` carry the street's width
  [x, y, dx, dy, w]; `bridge()` tapers road half-width w/2 and kerbs (+ PAVE + .3) from one end's
  street to the other's (times each map's scale), and leaves along the street (eased towards the
  other end only when the street runs nearly across the gap).
- 0.12.0 (owner: the map as a screensaver; tap → a dashboard, theirs or one made from chosen HA
  areas, themed like the map; back to the map when idle): `src/screen.py` (pure `area_entities`,
  `build_home`, `build_map`, `tap_path`; async `apply(query, ...)` writes
  /homeassistant/themes/neighbourhood_view.yaml, calls frontend.reload_themes, checks
  frontend/get_themes, and makes/saves the `neighbourhood-map` and `neighbourhood-home` storage
  dashboards over the websocket). Settings `screen` {target none/own/ours, path, idle, areas};
  `/api/screen` GET/POST; `/api/scene` returns `screen` {tap, idle, map}. Card: a capture click
  on `.map` navigates (history.pushState + location-changed); 🖵 toolbar button enrols the device
  (localStorage `neighbourhood-view-screensaver` {map: pathname, idle}); a module-level idle watcher
  (runs on every dashboard, since the card is a global resource) navigates back after idle, not
  in edit mode or /config etc. Card options `tap_navigate`, `idle_return`. Owner's wall display
  dashboard is /wall-display-2 (uses kiosk_mode, card_mod); the map dashboard config sets
  kiosk_mode non_admin hide header/sidebar.
- 0.13.0 (owner: a kiosk / non-admin user must see the card; the wall display's user is locked to
  /wall-display-2, which will get the card as its home page): `src/card_data.py` `payload()` (also
  used by /api/scene) and `CardData` write www/neighbourhood-view/map-<token>.json every 15 s if
  changed (`card_data_loop` in __main__; token in /data/card_token, 48 hex; old map-*.json removed;
  POST /api/card/token makes a new one). The status sensor gets a `map_url` attribute
  (`ha_entities.attributes()`; the publisher compares value + attributes). The card reads
  `map_url` from hass.states (any user), fetches it with cache no-cache every 2 min and only redraws
  when the text changed; it falls back to ingress (admins) when there's no map_url or the file
  404s. /local is served without auth: the long name is the protection (documented).
- 0.14.0 (owner: screensaver global on/off, not per device; pick views from a list; group rooms by
  floor; choose each room's things and order): settings `screen` = {enabled, map ("" = the made Map
  dashboard), target own/ours, path, idle 30-3600, areas (ordered), entities {area: [ids]}}; old
  saved values migrate in `_valid` (target none → off; idle 0 → 120). `screen.saver()` →
  {tap, idle, map} goes on the status sensor's `screensaver` attribute (set at once on save, and by
  card_data_loop); the card file's module-level idle watcher reads it from
  `document.querySelector('home-assistant').hass` on every dashboard (no localStorage/🖵 any more).
  `screen.registries()` (floors optional), `views_list()` (lovelace/config of each dashboard: view
  paths or indexes), `chosen_entities()`, `floors_in_order()`; `build_home(..., floors, map_path)`
  makes a section per floor. GET /api/screen returns floors, areas with `things`, views.
- 0.14.1 (owner: tapping went to the wrong dashboard; saved path was /wall-display/home while their
  kiosk dashboard is /wall-display-2, likely two dashboards titled the same): the view pickers show
  each option's address too.
- 0.15.0 (owner asked for all 12 suggested details): scene v2 (`SCENE_V`; saved maps and places
  older than it are remade). scene.py: `_plots()` (house gardens: u along the street from the
  nearest neighbouring house, n away from the nearer street; front depth f to the pavement, back b
  to the next building (half way to a house) or street, by clipping edges to the garden's width;
  w half-width to half way to the neighbour), `landmark()` (church/school/pub from tags or an
  amenity node inside the building; a pub/chapel tagged house is drawn flat), `poi` (bus_stop,
  bench, post_box, bin nodes; Overpass query extended). Card: plotBits (paths, drives, cars,
  garages, hedges/walls, fences, patios, conservatories, sheds, trampolines, washing lines, bushes,
  flower beds, pumpkins, your car + charge glow, heat pump), roofBits (your solar panels, skylights,
  dormers, dishes, Christmas lights in rgb() so the night tint leaves them), landmarkBits, mown
  stripes, reeds, ducks, waterfall (river crossing a front-facing edge), traffic/bus/trains/people
  via SMIL animateMotion inside the ground clip (drawn before things), furniture, fireworks in
  draw(). Sun: live.sun {az, el} (rounded) → shadowVec(); golden sky/overlay when el < 10.
  Energy: settings solar_entity, car_entity, heat_pump_entity; live.energy via active() (same in
  py and js; a climate's hvac_action wins). Card options `motion: false`, `date` (testing).
- 0.15.1: config.yaml has no `options: {}` / `schema: {}` (the add-on linter fails on defaults; don't add them back).
- 0.16.0 (owner: rain stuttery; parked cars hit by traffic; gardens overlapping): rain/snow/cloud
  overlays are SVG-tile backgrounds (`fxTile`) moved with CSS transform (compositor) inside a rotated
  `.nv-tilt` (rain slant), not background-position; splashes 36 (hail 70). Parked cars at
  w/2 - 0.95 (scene.py `_cars`), traffic at max(0.8, w/4 - 0.25), sprite 1.35 wide. scene.py:
  plot half-width `pw` computed before the back-depth search (buildings within pw - 0.3, roads pw + 2);
  `_no_overlaps()` cuts the deeper of two overlapping back gardens by 25% (SAT on `_back_rect`, up to
  20 passes; < 2 m → 0). SCENE_V 3.
- 0.16.1 (owner: rain laggy on older devices; pickers cut off in Settings): fewer streaks/flakes,
  `.nv-tilt` inset -18%; `LITE` (auto: hardwareConcurrency <= 4 or deviceMemory <= 2; card option
  `effects: lite|full`): one rain/snow layer, no cloud layer, no splashes or puddle ripples, 20
  falling leaves. `.rows` is `overflow: visible` (it clipped the picker lists). addon_template and
  the other add-ons still have `.rows { overflow: hidden }` (the template file wasn't writable here).
- 0.16.2 (owner: traffic still looked to drive under parked cars): parked cars (scene.cars) are no
  longer depth-sorted with the buildings: drawn in the ground layer, far-side ones (further back than
  the nearest street point, by V.d) before the traffic, near-side ones after it. Traffic lane
  offset min(w/4, max(0.55, w/2 - 2.95)) (a car's width in from the parked line), the bus
  min(w/4, max(0.8, w/2 - 3.2)).
- 0.17.0 (owner: choose each decoration's dates; add Valentine's, Easter, Chinese New Year,
  birthdays (several dates); snowmen; frost and a gritter below 5°C): settings `occasions`
  (app_settings OCCASIONS: xmas, newyear, valentines, cny/easter with `auto`, halloween, bonfire,
  birthdays {on, dates: [{date MM-DD, name}]}), in the card payload / api scene as `occasions`.
  Card `occasion(d, cfg)`: ranges MM-DD (wrapping the year), `autoRange` (Easter by the Gregorian
  algorithm; Chinese New Year from the CNY table to 2040), exported on window.NeighbourhoodView for
  the settings page. Lanterns in roofBits; eggs, hearts, balloons, snowmen in plotBits; birthday chip
  via overlays(live, note). CTX.cold/frost from the weather entity's temperature (< 5°C or 41°F);
  frost through snowy(); gritter a mover on the second-biggest street. Settings page: day/month
  selects (`mdPick`), no year.
- 0.17.1 (owner: hedges off the island and drawn over buildings): plotBits `run()` draws fences,
  walls and hedges in pieces of up to 4 m, each depth-sorted, skipped when an end is off the island
  or its middle is in a building (`inBuilding`: a 20 m grid of footprints); hedges/walls drawn as the
  face towards you + top (no end caps, so pieces join); fences a single panel. `on()` has a fast path
  (|x|, |y| < H - 35 is always on the island): drawing ~2x faster.
- 0.18.0 (owner sent a satellite photo: gardens should fit together like the real street; then:
  houses and gardens not on roads or footpaths): scene.py `_make_room()` (before everything else uses
  the roads): a street with buildings within w/2 + PAVE + CLEAR gets narrower pavements (`pv`, down
  to PAVE_MIN 1.6) then road (down to NARROW_MIN 0.8 of w), ignoring buildings it runs into; a small
  building still on it is moved straight away from it (up to NUDGE_MAX 4 m, not into another
  building); footpaths are cut where they go through a building. Consumers of the old 2.8 use
  `r.get("pv", PAVE)` (rgrid folds pv into w). `_lots()`: a ~300-cell grid; roads + pv and paths
  + 0.4, big/other buildings, paved/yard/water/pitch/wood and grass > 2500 m² blocked; a multi-source
  Dijkstra from the house footprints (LOT_MAX 45 m) shares the rest out; edges between owners are
  chained, Douglas-Peucker'd and returned as `scene.fences` [{k side|street|edge, p, o [ids]}]; each
  plot's `b` is cut to the depth its lot mostly fills (then `_no_overlaps` again). SCENE_V 4. Card:
  `gardenFences()` draws them in 3 m depth-sorted pieces (street ones in front of a house left to
  plotBits' front hedge with gaps; open/low between front gardens; fence/hedge behind); plotBits'
  rectangle fences only for old scenes (`lots` false). `pv(r)` for pavement widths, verge only if
  pv >= 2.5. The sample's end-of-row houses touching the cross streets can't be moved (they'd go into
  the next house) and are left.
- 0.19.0 (owner: the 0.18.0 remake failed as Overpass timed out, leaving the old map; asked to keep
  OSM's data and redraw from it): places.py `OsmCache` (/data/osm/<sha1>.json.gz, {at, data}, the
  CACHE_KEEP 16 most recently used kept) wraps `overpass()` and `postcode_location()` via
  `cache.ask(key, fetch)`. offline_first (set by `_start`): a kept answer used without fetching;
  else fetched, falling back to the kept one on any error (`used_copy` = its date, used as the
  scene's `made` so it's tried again once that's 30 days old). map_maker/make_places pass
  offline_first when the saved scene fits except for SCENE_V (`fits(..., version=False)`) and it
  isn't a forced Refresh. `_why()` words errors (a timeout's str is empty). Test with a fake session
  (monkeypatches `_timeout`, as aiohttp isn't installed in the cloud test env).
- 0.19.1 (owner: the map restarted every 5-10 s, clouds resetting and cars vanishing): every new
  phone location changed the live key, so render() ran again. Card `steady(live, prev)` (exported
  on window.NeighbourhoodView, used by the card's set hass/_draw and the add-on page's
  liveNow()/drawMap) keeps a person's previous lat/lon while they've moved < STEADY_M 40 m (same
  state). Anything else new in live (weather, home/away, sun 5°, energy) still redraws.
- 0.20.0 (owner: Christmas on 1 Nov-6 Jan but nothing seen; the date logic was right, the eave
  bulbs were just too small by day): bulbs r .22 (.26 night) on a wire; `xmasTree(V, x, y, seed, s)`
  (three tiers, baubles twinkling at night, star) in front gardens of the decorated houses (same
  `rnd(id, 35) < 0.4` as roofBits, fr >= 1.6) and as furniture 'xmas_tree' (s 2.4) on the first free
  corner of the four junctions nearest the centre.
- 0.21.0 (owner: all decorations bigger, more varied, trees and scenery too, presents): roofBits'
  eave lights are `eaveLights(FP, len, id, style)`, style per house by rnd(id, 38): multi, warm,
  icicle, blue (xmas, rnd(id, 35) < 0.4), spooky (halloween, rnd(id, 39) < 0.3), love (valentines,
  < 0.22); EAVE colours (multi reads XMAS inside the function: XMAS is a later const). `treeDeco()`
  appended by tree() (40% of non-bush trees by rnd(x, y, 430)): xmas bulbs (conifer tiers + star),
  halloween swinging ghost, valentine hearts, easter eggs, cny lanterns. lamp(): xmas garland/bow/
  star, halloween bat, cny lantern. plotBits front: xmas tree + `presents()` (hex colours only:
  box()/mix() don't parse rgb()), `wreath()`, `reindeer()`, `candyCane()`; halloween 1-3 bigger
  `pumpkin(V, x, y, k)` + `gravestone()`; easter eggs .6x.8 striped + `bunny()`; birthday presents +
  `bunting()`. Helpers `star()`, `heartAt()`. shot5.py runs xmasday/xmasclose/hallday/easterday/valday.
- 0.22.0 (owner: add all 11 extras + the performance items; then: things drawn over roads/paths/
  buildings again, and the 5-second stutter): LAYERS: islandDrawn(opts.split) returns `layers`
  [still ground, moving ground (gAnim: anything with <animate, plus the near-side parked cars, under
  the island's clip; gAnim2 the waterfall), still things (still() strips SMIL except elements fx()
  marked data-nvk: smoke, leaves, hearts, TV flicker, heat pump, steam, windy washing), top (rain
  splashes, pins)]; draw() puts each in its own <svg class="nvlayer"> (0 and 2 will-change:transform;
  .up ones pointer-events:none); fit() sets every layer's viewBox; split is off in pick mode (the
  add-on page's Overview) and with card `layers: false`. P()/P2() route ground pushes; rivers are
  'still' (shimmer stripped). Trees don't sway in split. render() pauses SMIL/CSS (nv-paused) when
  hidden or off-screen (IntersectionObserver). steady(): temperature rounded, energy flags must hold
  SETTLE_MS 60 s; the card console.debug()s what changed. index.html setHTML() only writes changed
  HTML (rows every 1 s, card-file every 2 s were rewriting). GUARDS: plotBits thing(x, y, svg, rad,
  kerb) checks onRoad (grid of roads + pavements + paths) and inBuilding at rad round it; fences too.
  EXTRAS: wallTexture (BRICK colours: courses; else pebble-dash 50%), windowBits (curtains, window
  boxes, cats, TVs ≤ CTX.tv), wheelieBin (bin day from live.house.bins: src/live.py bin_day / card
  binDay), gardenTable/paddlingPool/barbecue by season/CTX.temp, road wear + give-way (legs whose ri
  is alone at the junction), scene "allot" areas and "garage" buildings (SCENE_V 5), settings
  `look` {door, plate} (app_settings DOORS; payload "look"), steam (CTX.frost, hour < 11), rainbow
  (LAST_WET within 45 min, or card `rainbow: true`), school run / milk float / dog walkers by
  CTX.hour, moon(when) by moonPhase (hidden when grey), house: door/garage/lights from
  ENTITY_KEYS bins/door/garage/garden_lights (PICKER_DOMAINS + calendar, cover, light, lock,
  input_datetime).
- 0.22.1 (owner: rotate 45° not 90°): view(rot) takes eighth turns (30 + 45 * rot). The turn is kept
  in localStorage `neighbourhood-view-rot8` (the old quarter-turn key read once, doubled); exported
  NeighbourhoodView.getRot/setRot (as wrappers: the consts are defined after the export) are what
  the add-on page uses.
- 0.22.2 (owner: a bridge set off from a cul-de-sac's end and ran back across the map): islandDrawn
  `ends` are only street points 7 m from where the street leaves the ragged edge, with the way out
  ([x, y, dx, dy, w, 1]: p[5] = keep the direction, bridge() way() won't flip it); `edgeEnds` the
  edge all round, pointing out. nearestPair(A, B, ca, cb, EA, EB) uses ends facing the other map
  (dot > 0.35), else edge ends facing it. Test page: scratchpad ux2/cul.py.
- 0.23.0 (owner: a bin calendar showing bins put out / in): src/live.py `bins(st, now)` ->
  {out (6pm the day before .. BACK_IN 7pm on the day), today, kinds (BIN_WORDS in the message,
  description, state, types, friendly_name)}; days from state / start_time / daysTo via `_when`
  (today, tomorrow, "in N days", a number, a date). house adds bin_today, bin_kinds; bin_day() kept.
  The card's bins()/binWhen() match (tested side by side). plotBits: each house's bins (general,
  recycling, garden 50%, food caddy 60%, glass 20%); only the named kinds go to the kerb. A green
  bin lorry mover on the first minor street on collection day 7-13. Test page: ux2/bins.py.
- 0.24.0 (owner: fences still over buildings and paths; most UK houses are brick: a setting for what
  houses look like, with variety): `clearPieces(a, b, ok)` samples each fence run every 0.5 m and
  keeps only clear stretches (ok: on the island, not within 0.4 m of a building (`nearBuilding`), not
  on a road/path), cut into ≤ 3 m depth-sorted pieces; used by gardenFences and plotBits run().
  settings look.houses (app_settings HOUSE_STYLES brick (default) / render / stone / mixed) ->
  CTX.houses (every island; draw() passes look.houses to the places) -> houseLook(id): BRICK_WALLS /
  RENDER_WALLS / STONE_WALLS by HOUSE_STYLES[..].walls shares, roofs from weighted ROOFS indexes.
  Brick (BRICK set): plinth, 0.45 m courses, odd bricks. With brick, 60% of flats/civic/large are
  brick (and textured).
- 0.24.1 (owner: a tree right in front of a user's house): islandDrawn `byHome(x, y, s)` (home
  island only): inside or within 4 m + crown (2.5 s) of the home footprint, or nearer the viewer
  (V.d) within 16 m + crown and across the house on the screen. Trees (and their shadows) and street
  lamps (s 0.2) there aren't drawn; done in the renderer, so it follows the rotation.
- 0.25.0 (owner sent a photo of red stretcher-bond brick: make houses look like it): wallTexture
  brick = stretcher bond, COURSE 0.4 m x BRICK_L 1.0 m (bigger than life so it reads), bed joints and
  staggered perp joints as ONE <path> per wall (perps skipped on walls with len*h >= 140), plinth,
  odd bricks; `gable` (rh) carries courses up into end-wall gables (house deco passes it for
  i % 2 === 1 when not hipped). Found: wallTexture and windowBits returned '' under LITE, which is
  on for 4-core devices (and headless Chromium), so the owner never saw 0.22's texture; both now
  always draw (still layer). HOUSE_STYLES brick 0.92 brick, mixed 0.55.
- 0.26.0 (owner: choose their own house's type): settings look.walls (app_settings HOME_WALLS; ""
  = highlighted blue, the old look) and look.roof (HOME_ROOFS). Card homeLook() -> {wall, roof,
  brick}; house() and block() use it for the home (`plain` = highlighted: no texture), brick ones get
  the brickwork. Settings › Your house: "Your house" and "Your roof" (shown once walls are chosen).
- 0.27.0 (owner: "make it run better, improve the UX"): insideRing() keeps a per-ring grid (WeakMap RINGS, after 48 calls on a
  ring of 12+ points: cells in/out/edge, edge cells exact): draw() 3.5x faster, output identical (checked on many options).
  Pins (and on-map faces) drawn at zoom 1 in <g class="nvpin" data-a="x y"> that fit() scales by 1/zoom^0.9; data-pin is
  "x y off" (the label offset, /zs in fit): zoom no longer redraws. NeighbourhoodView.zoomBy(el, d) (the buttons), recentre(el).
  gestures(el) (render opts gestures/touch/wheel): drag/pinch slide the layers by CSS transform, the viewBox set every REBASE_MS
  120 and on release (el._nvPan in drawing units, el._nvZoom continuous 1-9; totalZoom() is the old shape zoom made continuous);
  Ctrl+wheel zooms (the wheel alone on the add-on page); the click after a drag is ignored (el._nvDragged; the card's
  tap_navigate checks it too); .nvback button; IDLE_BACK_MS 2 min back home; pan reset on a turn or another scene. Card option
  pan: false; touch-action none in a panel view, pan-y elsewhere. Sun in steps (live.py sun_steps = card sunSteps, both
  floor(x + .5)): el by the degree < 9.5, 12 to 17, 5s to 30, 10s above; az 5 low / 10 high (~70 redraws a summer day, was
  ~170). The Overview renders split (pick only while picking). Settings rows: Your home / On the map (+ Occasions, Other
  places) / Screens (card, screensaver) / This page (Appearance, moved to the end); icons person, gift, monitor, dash. Phone:
  the credit and back button sit above the page's buttons. Test tools: scratchpad nvtool/ (stub.py, perf2.js, cmp.js, gest.js).
- 0.28.0 (owner: all 8 suggested features + parked cars in the middle of roads running across the screen): roads, paths,
  water and rails are stroked in ground metres inside ground(V, ...) = <g transform="V.m"> (the z 0 projection as a matrix),
  so a road across the screen is as narrow as it looks at that angle (they were screen-width strokes: everything at the kerbs
  sat inside them). Parked cars not within another street (renderer clearOfJunctions; scene _near_other_street, SCENE_V 6:
  roads keep "n" names). Movers: onStreet(V, p, sprite) scales the flat sprite by the street's on-screen length/width factors;
  laneOf(r, wid) clear of the parked row. live "now" (power kW: solar/battery/grid/car + soc, doorbell 90 s, rain from
  weather.get_forecasts hourly every 15 min: add-on live_loop / card _forecast) is left out of drawKey() and shown by
  setNow(el, live) (.nvnow: rain + doorbell chips, flowSVG) without a redraw. house.delivery (van at the kerb in front, from the
  home plot's n), house.lit (light_1..8 in quarters, homeLitShare()), car_tracker_entity (energy.car only while home), TRAILS
  (module, per person, 2 h, 25 m apart, dotted ground line via opts.trails). homeHit(el, e) from data-home (the house's screen
  box) -> .nvbubble (bubbleHTML); the card's tap_navigate skips it. look.street_names (default on): text flat on the road
  (ground() + rotate + scale(1 -1), left to right on screen). snapshot(el): the layers (no SMIL, no <image>) to a PNG; 📷 on both
  toolbars.
- Ideas not done: road names, building colours from OSM tags, live overlays (e.g. the car, the
  battery).

## Testing and environment notes

- Tests: `cd ocpp_charge_proxy && python -m pytest tests/` (about 560;
  needs `pip install -r requirements-dev.txt`: `ocpp`, `websockets`,
  `aiohttp`, `pytest-asyncio`, `pytest-aiohttp`). In the last sessions the
  cloud sandbox couldn't install `ocpp`/`websockets`, so `test_client.py`,
  `test_integration.py`, `test_api.py` and one app-settings test were not
  run; everything else passed. Run the full suite locally when you can.
- The page has no tests: check its script parses (e.g. with node, `new
  Function()` over each `<script>`), and look at it in a browser.
- Simulation scripts used to check the planner against many rate shapes
  were throwaway (not committed); `tests/test_auto_schedule.py` has the
  real-rate cases (the owner's Sunday morning, a 16:00–19:00 peak, etc.).

## Open ideas and offers (not started)

- **Cosy heat pump add-on, local control.** No documented local API. Two
  routes researched: (1) the Cosy Hub's **installer-mode web page** (could
  be driven like a browser once its requests are known: capture a HAR file
  and check whether it's reachable from the home network); (2) **read-only
  RS485 sniffing** of the Hub-to-outdoor-unit Modbus bus (19200 8N1),
  as `github.com/stuartj1-1981/CosyLocal` does. The owner has an
  **M5StickC** (ESP32) from an ESPAltherma project: add an RS485 unit on
  the Grove port (RX G33, no TX) and run ESPHome with
  `oxan/esphome-stream-server` on port 8899 as a listen-only bridge. Not
  started; waiting for the heat pump to be installed.
- Value mode: a tie-break that keeps charging out of high export half hours
  when it earns the same; a house-use drain setting.
- Log the reason for each automatic-schedule replan.
- Tigo: a "partly estimated" label, per-day backfill log lines, a faster
  backfill gap, a data retention setting.
- Sigenergy: switch the "Discharge only" quick hold to the new
  direction-only mode.
- Predbat: the owner went back to upstream Predbat (see below); possible
  upstream suggestion: an option to ignore Octopus's dispatch kWh for a car.

## Predbat fork (separate repository)

`C:\Users\Matthew\VScodeRepo\batpred` is a fork of
`springfall2008/batpred` on branch `feature/iog-pv10-dispatch-gone-switch`
(adds `switch.predbat_octopus_intelligent_pv10_dispatch_gone`; on = the
18 Oct upstream behaviour). It's about 430 commits behind upstream. The
owner now runs **upstream Predbat** with the virtual-car setup above, so
the fork is parked. Recommended Predbat settings discussed: pv_metric10
weight about 0.15, losses about 4%, metric_min_improvement 0,
car_charging_from_battery on, ignore_unplugged off; check
`car_charging_energy` sensors (a per-session Hypervolt counter caused big
negative load-forecast slots) and move plain-text keys in `apps.yaml` to
`!secret`.
