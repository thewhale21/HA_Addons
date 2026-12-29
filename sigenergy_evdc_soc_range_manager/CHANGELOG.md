# Changelog

## 0.75.1 — The car-full settings, in their place

- **Fix:** **Settings › When the car's full** was a loose card under the others. It's now a row under
  **Everyday** like the rest: folded, with a line saying what it runs.

## 0.75.0 — When the car's full

- **Feature:** with the car at 100% in V2X mode, something of yours can be run to bring the SoC down, such
  as preconditioning the car, so it can then supply the house: **Settings › When the car's full**. Pick a
  button, switch, climate, script, scene or automation, and optionally another to end it once the car's
  below 100%. It's run when the charger would have been started (or whenever the car's full), again every
  30 minutes while it still is, up to 6 times. Only in V2X mode.
- **Fix:** (from 0.74.7) with the car at 100% the page couldn't read the add-on's state, so it stopped
  updating.

## 0.74.8 — A problem that's over goes

- **Fix:** "Couldn't start the charger" stayed under **Needs attention** (and the red dot with it) after the
  charger had started, until the next time a button was pressed, even over a restart. It goes as soon as
  the charger's running (or stopped, for a stop), the car's unplugged, or the car's at 100%. The history
  still shows what happened.

## 0.74.7 — The car at 100%

- **Fix:** with the car at 100% the charger can't start a charge or a discharge, but it was still started
  whenever the house needed power, and you were sent "Couldn't start the charger" when it didn't
  respond. It isn't started at 100% now: the Overview says **Car full**, and it carries on by itself once
  the SoC drops.
- **Improvement:** if the charger has stopped reporting the SoC, it's tried once an hour in case it's dropped, without a
  notification. **Start** on the page still tries it straight away.

## 0.74.6 — Statistics kept safer

- **Fix:** energy used while the charger's energy counters had no reading for a moment (such as when the
  Sigenergy integration reloads) was left out of the statistics and costs. It counts once they're back.
- **Improvement:** the statistics are kept twice, so if the file is ever damaged (a power cut, a failing SD
  card) they're read from the copy, not started again.

## 0.74.5 — Picking sensors for the power flow's devices

- **Fix:** in the power flow's car charger, heat pump and other devices, the list of sensors didn't
  work with the arrow keys, or mark the one that's chosen.

## 0.74.4 — Drop-down lists in full

- **Fix:** drop-down lists of entities in Settings could be cut off at the bottom of
  their card. They open over the page now, upwards where there isn't room below.

## 0.74.3 — One top rate

- **Change:** Settings › Battery rates has one **Rate** and one **Top rate**. **Car
  top rate** is gone: it was the same figure as **Rate**, which is used instead (if
  you'd set the two differently, check Rate). **Home battery top rate** is gone from
  the page too, as the add-on doesn't control the home battery, and so is its rate
  on the Overview. The sensors stay, so Predbat sees no change.

## 0.74.2 — Back to normal straight away

- **Change:** the car's raised charging power limit goes back as soon as the home
  battery is below **Nearly full** (95%), rather than 2% below it. The discharging
  one likewise, as soon as it's above **Home battery empty at**.

## 0.74.1 — One setting for nearly full

- **Change:** the car's charging power limit is raised to the top rate at **Nearly
  full** (95%), the setting that was already there, instead of a separate "Home
  battery full at" (100%), which is gone. For only when it's completely full, set
  Nearly full to 100%: the battery rate sensors use it too.

## 0.74.0 — Top rate when the home battery is full or empty

- **Feature:** Settings › Battery rates › **Use the top rate when the home battery
  is full or empty** (off to start with). While the home battery is at 100% the
  charger's charging power limit is raised to the **Top rate** (12.5 kW unless
  you've changed it), and while it's at 0% its discharging power limit is. Each
  goes back to what it was once the home battery is 2% away, the car's unplugged,
  the mode is changed or the add-on stops. What counts as full and empty can be
  changed there too, e.g. 5% if your battery stops at a reserve.
- **Feature:** the Overview says when a limit is raised and why, and Health says if
  one couldn't be.

## 0.73.1 — Seasonal surprises, smoother on phones

- **Improvement:** the seasonal surprises take much less work to draw, so they run more
  smoothly on phones and tablets and stay sharper on slower ones.

## 0.73.0 — Seasonal surprises, redrawn

- **Improvement:** the seasonal surprises have been redrawn from scratch: all twelve, and
  their big versions, which are now little shows of their own. (What they are is
  still for you to find.) They adjust themselves to phones and slower devices, and
  with **Reduce motion** on, the page still keeps still.

## 0.72.0 — Easier to start with, and calmer when a sensor drops out

- **Fix:** the charger's sensor going unavailable for a moment (e.g. the Sigenergy
  integration restarting) was taken as the car being unplugged: Predbat saw the
  virtual battery vanish, "started elsewhere" was noted when it came back, and a
  pause was ended with its power limits put back. Everything now stays as it was
  for up to 5 minutes, and nothing's made up after that.
- **Fix:** reconnecting to Home Assistant took a minute each time after a few lost
  links: the wait starts from 2 seconds again once a link has been working.
- **Fix:** after a pause, the charger's power limits go back to what they were, not
  to the car's top rate.
- **Fix:** with no charger found, the page said everything was working and Start
  charger seemed to. It says what's missing, and pressing a button that isn't in
  Home Assistant is an error.
- **Feature:** a **Getting started** card on the Overview for a new install. New
  installs start in **Watch only**, so nothing's pressed until you've seen what
  it'd do. Yours doesn't change.
- **Improvement:** the limits have one name each on the page, in the reasons and in
  the history: **Keep at least** and **Maximum charge** (their helpers and entity
  IDs are the same). In Watch only the status says "Would start the charger".
- **Improvement:** Settings has **Your sensors** on show rather than under Advanced;
  its Statistics row is **Statistics sensors**, apart from **Statistics settings**.
- **Improvement:** the schedule is kept with a backup, used if its file can't be read.

## 0.71.0 — Time to full and time to empty

- **Feature:** the virtual battery's time to full (while charging) and time to
  empty (while discharging), at the rate it's going now: on the Overview, with
  the time of day it comes to, and as sensors (minutes):
  `sensor.sigen_dc_charger_virtual_battery_time_to_full` and
  `sensor.sigen_dc_charger_virtual_battery_time_to_empty`.
- **Improvement:** they use the rate averaged over about a minute, so they don't
  jump about while the car follows the house (they replace the Overview's "Full
  in about").

## 0.70.1 — Click the solar total

- **Improvement:** with 2 or more solar sensors, clicking the solar circle's
  total (the Overview and the dashboard card) or "Together" in Settings ›
  Statistics › Solar power opens `sensor.sigen_dc_charger_solar_power`.

## 0.70.0 — One solar list

- **Change:** Settings › Statistics › Solar power is now one list for
  everything (the statistics, the power flow and the solar power sensor): one
  sensor for the whole array, or **+ Add a solar sensor** for each string, up to
  4, added together. Each one has a name and a × to remove it. The separate
  Solar strings section and the power flow card's own solar sensor are gone;
  strings picked in 0.67.0-0.69.x become the list by themselves.
- **Feature:** "Show each one on the power flow" (2 or more): each one's name
  and power beside the solar circle, or off for just the total.
- **Change:** `sensor.sigen_dc_charger_solar_power`'s `source` attribute is now
  `reporting` (how many of your solar sensors have a reading).

## 0.69.1 — Solar power shows the strings' total

- **Improvement:** Settings › Statistics › Solar power says when your solar
  strings are used instead, with their total now ("Using your 2 solar strings
  added together: 3.4 kW"), rather than only showing its own sensor's reading.

## 0.69.0 — Solar power sensor

- **Feature:** `sensor.sigen_dc_charger_solar_power`: the solar power (kW), your
  solar strings added together (else the inverter's own total), with each
  string's kW and where it came from as attributes, for use elsewhere in Home
  Assistant (long-term statistics kept).

## 0.68.0 — Up to 4 solar strings, added together

- **Feature:** up to 4 solar strings, now under Settings › Statistics › Solar
  strings. With any picked, the solar power is the strings added together, for
  the statistics and the power flow (the inverter's own total can drop out while
  its strings still report); the total is used only when none report.
- **Fix:** the strings didn't show: the Overview's diagram didn't draw them, and
  the dashboard card's sensor didn't pass them on.

## 0.67.0 — Solar strings

- **Feature:** two solar strings on the power flow (the Overview and the
  dashboard card): each one's name and power beside the solar circle, e.g.
  "East 2.1 kW" and "West 1.3 kW". Settings › Power flow card › Solar string
  1 and 2: a power sensor and a name for each.

## 0.66.0 — Faster under the hood

- **Improvement:** the web page opens faster: your browser keeps it and only checks whether it
  changed (a short "not modified" instead of the whole 330 KB page each time), and the add-on keeps
  it in memory instead of reading it from disk for every visit. After an update you still always
  get the new page.
- **Improvement:** open pages (two tabs and a phone, say) share one live update, worked out once a
  second, instead of each copying the whole state every second.

## 0.65.1 — Charging states

- **Improvement:** Settings › Advanced › **Charging**: the charger's running states that mean the
  car is charging (default `Charging`). It was a fixed word, so if the Sigenergy integration renamed
  it, the "Charging" status, the stop for charging above the high limit, the "<mode> Charging"
  sensors and the SoC chart's charging colour would have quietly stopped working; now it's another
  list you can change, like the plugged in, running and discharging ones.

## 0.65.0 — Charging mode names

- **Feature:** Settings › Advanced › **Charging mode names**: what your charging mode entity's states
  are read as (V2X, Solar Surplus or Fast Charging), a row each, with + Add, ✕ and **Back to the
  defaults** (the mySigen integration's three modes). Your charging mode's options are shown above
  them, one with no name in amber, so if mySigen renames a mode you can give it its old name there:
  the charger's managed and its "<mode> Plugged In" / "<mode> Charging" sensors keep their entity
  IDs, without an update.

## 0.64.1 — The week grid back on a phone

- **Change:** on a phone the Schedule tab shows the week grid again (as before 0.62.0), and the day
  by day list is gone. Touching the grid still doesn't start selecting a stretch of time: a tap on
  a day adds an entry there, a tap on an entry opens it.
- **Fix:** the grid's times no longer overlap on a phone (every 6 hours there).

## 0.64.0 — The charger's real charging mode, from mySigen

- **Feature:** with the [mySigen integration](https://github.com/TypQxQ/Sigenergy-Local-Modbus-mySigen)
  installed, its DC charging mode select (or, if that's turned off, its Current DC charging mode
  sensor) is found and used as the charging mode, instead of the add-on's own Charging Mode helper.
  An empty picker, or the add-on's own helper, is moved to it when the add-on connects to Home
  Assistant; one you picked yourself is left as it is.
- **Improvement:** mySigen's modes are read as the add-on's own (V2X, Solar Surplus, Fast Charging),
  so the battery rate sensors and the "<mode> Plugged In" / "<mode> Charging" binary sensors carry
  on with the same entity IDs. The charging mode picker also takes a sensor now.

## 0.63.7 — Seasonal touches

- **Improvement:** one of the seasonal surprises grows more naturally, and only one of the big
  versions plays at a time.

## 0.63.6 — Seasonal touches

- **Improvement:** a couple of the seasonal surprises tweaked.

## 0.63.5 — Phone schedule and a lighter page

- **Change:** on a phone the schedule is just the list (today as a timeline, a line for each other
  day): the week grid isn't shown there any more.
- **Fix:** on a touch screen, touching the week grid no longer starts selecting a stretch of time
  (it couldn't be dragged with a finger and stopped the page scrolling); a tap on a day still adds
  an entry there, and resizing an entry's ends is left to a mouse or pen.
- **Improvement:** the page asks for less: the Schedule tab's history now fetches only what's new
  every 10 seconds (all of it every 5 minutes) instead of all 500 entries each time, and redraws
  only when something changed; the live state carries the latest 5 starts and stops instead of 30.
- **Change:** code no longer used taken out.

## 0.63.4 — A little slower

- **Improvement:** the seasonal surprises take their time a little more.

## 0.63.3 — Smoother seasonal surprises

- **Improvement:** the seasonal surprises move more smoothly and naturally, the icon reacts when you
  press it, and they're lighter on a phone.
- **Fix:** clicking the Summer holidays one several times no longer hides what the earlier clicks
  started.

## 0.63.2 — Seasonal touches

- **Improvement:** a few of the seasonal surprises have been reworked, and they're smoother.

## 0.63.1 — Keeping the surprise

- **Docs:** the 0.63.0 changelog entry no longer says what happens.

## 0.63.0 — Seasonal easter eggs

- **Feature:** try clicking the seasonal icon on a banner. And then a few times quickly.
- **Fix:** the picture on a card's top edge no longer covers what's at the right of its heading.
- **Change:** Settings › Seasonal look's **Banner only** button is gone: it was the same as unticking
  the extras.

## 0.62.0 — A calmer, clearer page

- **Improvement:** Right now says the status once and colours its ring by it (green charging, blue
  discharging, grey idle, red for a problem); only Start or Stop is shown, under the status. The
  "Charger:" chip only shows for an alarm.
- **Improvement:** the power flow shows grid and battery as one value with an arrow for which way,
  and fades devices with nothing moving, like the still lines.
- **Improvement:** the virtual battery's details (max rate, today, spare power, EMS mode) are under
  **Details**; the SoC chart's key lists only what's drawn.
- **Improvement:** **What it did and why** on the Overview (the latest 3, each with its reason)
  replaces Recent starts and stops, with **All history** to the full list.
- **Improvement:** on a phone the schedule is a list first: today as a timeline, a line for each
  other day, tap to change. The week grid below scrolls sideways at a readable width.
- **Improvement:** the week grid is calmer: lighter bars with a coloured edge, and an entry's name
  shown once a week, not every day.
- **Improvement:** the default limits are one slider with a handle for each (or type the numbers).
- **Improvement:** Statistics shows **Still learning your car** with how far each figure has got
  until they're known; the explanations are folded under **How it's worked out**.
- **Improvement:** the seasonal look is on every tab's banner, not just the Overview's; **Banner
  only** in Settings › Seasonal look turns the card pictures and the scene off.
- **Change:** power is in kW to 1 decimal everywhere, "—" only when it isn't known.

## 0.61.0 — Tabs along the bottom on a phone

- **Improvement:** on a phone (up to 640 px wide, as in the Home Assistant app) the tabs are in a
  bar along the bottom of the screen, within reach of your thumb, the tab you're on picked out
  behind its icon; buttons are bigger to tap, and messages sit above the bar. Wider screens keep the
  tabs at the top.

## 0.60.0 — Undo for schedule changes

- **Feature:** a change to the limit schedule (an entry added, saved, deleted or skipped, or a hold
  ended from the Overview) is saved straight away as before, and the message at the bottom has
  **Undo** for 10 seconds, with a ring counting down. Undo puts it back as it was.

## 0.59.0 — A tidier Settings tab, fix buttons and easier to read

- **Change:** the Settings tab is two lists: **Everyday** (Watch only and notifications, Timing
  and levels, Battery rates, Appearance) and **Advanced**, folded (your Home Assistant entities,
  the charger's states, the power flow card's devices, the statistics settings, the seasonal
  look). Search opens it for you.
- **Feature:** problems on Diagnostics › Health with a fix have a button next to them: **Turn it
  off** (Watch only), **Pause settings** (a pause that didn't stop the charger) and **Your
  entities** (a problem making the helpers) open that setting.
- **Improvement:** easier to read: in light mode, blue, green, orange and red text is a darker
  shade of its colour (Home Assistant's theme's too); in the grey dark mode, grey text is a little
  lighter. A keyboard shows where it is, and with your device's **Reduce motion** on nothing
  pulses or slides.

## 0.58.0 — Pausing tried again after it didn't work

- **Improvement:** when a pause with the power limits didn't stop the charger (it kept going at
  0.4 kW with its limits at 0), it pressed Stop and used Stop until the add-on restarted. Now it
  uses Stop only until the charger has stopped (or the car's unplugged); the next time it stops
  the charger it tries pausing with the limits again, and the warning goes once a pause works.

## 0.57.0 — Car and home battery switches removed

- **Change:** Settings › Car and home battery is gone, with its two switches ("The car can
  charge the home battery", "The home battery can charge the car") and their levels. The add-on
  can only stop the charger, so stopping the car filling the home battery also stopped it
  supplying the house. Sigenergy decides again, as before 0.53.0. Saved values for them are
  ignored; older history entries still read as before.

## 0.56.0 — Changing a schedule entry's kind

- **Fix:** changing a schedule entry from charge only (or discharge only) to a limit, e.g. keep
  at least, kept the charge only as well, so it was both. Picking a different kind in the editor
  now drops the old one. (An older entry with both a limit and a one way still keeps its one way
  when only its limit is changed.)

## 0.55.0 — Pause fixes

- **Fix:** a pause now ends, with the power limits put back, when the charger's V2X mode is
  turned off (it's left to you, nothing pressed). Before, the car stayed at 0 kW with nothing
  managing it.
- **Fix:** turning Pause with the power limits off while paused, or clearing a power limit
  entity, presses Stop and then puts the limits back. Before, it stayed paused.
- **Fix:** if setting the second power limit to 0 failed, the first was left at 0 with nothing
  to put it back; now both go back and Stop is pressed instead.
- **Fix:** while paused, the Overview said the charger had stopped about 31 years ago; it now
  says how long it's been paused.
- **Improvement:** if the power limits can't be put back (e.g. Home Assistant isn't
  reachable), the warning is logged once, not every few seconds, while it keeps trying.

## 0.54.0 — Pause with the power limits

- **Feature:** Settings › Timing and levels › **Pause with the power limits** (off by default):
  instead of pressing Stop, the charger's charging and discharging power limits are set to
  0 kW, and put back to the car's top rate to resume, so there's no restart wait or
  reconnecting. The limits go back at once if the car's unplugged or the charger stops while
  paused, and when the add-on stops. If the car keeps going (over 0.3 kW) for the pause check
  time with its limits at 0, Stop is pressed instead and you're told. Two new entity pickers
  (Settings › The charger): the charging and discharging power limits.

## 0.53.0 — Car and home battery

- **Feature:** Settings › **Car and home battery**: "The car can charge the home battery" and
  "The home battery can charge the car", both on by default (as before). Sigenergy fills the
  higher-priority battery from the other one; with one turned off, once it's happened for a
  minute (over 0.3 kW, from the power flow, the house's own use first) the charger is stopped,
  and it isn't started for the house or for being between the limits for the house retry wait
  (spare power can still start it). Shown in the history as its own reason.

## 0.52.0 — A garland and a wreath for Christmas

- **Change:** at Christmas the cards have a fir garland with coloured lights along the top edge
  instead of snow, and a wreath in the middle of the edge instead of holly in the corner. A card
  with its own themed banner (Automations › Schedule) has neither.

## 0.51.0 — Snow you can see on a white card

- **Improvement:** the Christmas snow on the cards is deeper and, in light mode, has a soft
  blue-grey edge and shadow under it, so it shows up on a white card. Dark mode is unchanged.

## 0.50.0 — Seasonal pictures on every card

- **Fix:** on cards that trim anything outside their edges (the Settings and Diagnostics lists),
  the seasonal picture and the Christmas snow were cut off at the top; they now sit just inside
  the card's top edge. A card with its own themed banner (Automations › Schedule) has none.

## 0.49.0 — Settings strip the same colour as its card

- **Fix:** the strip at the top of the Settings tab's sensors card ("The sensors it reads...")
  is the card's own colour, not a lighter shade of it (most noticeable in the grey dark mode).

## 0.48.0 — A grey dark mode, and sun and moon with Sunset only

- **Change:** the day and night touches (the sun or moon on the banner, the stars, the seasonal
  scene's sky) show only with Light or dark set to **Sunset**; their switch shows only then too.
- **Change:** dark is grey rather than near-black: a grey page with the cards a shade darker
  (Home Assistant's own colours are still used with Auto inside Home Assistant).

## 0.47.0 — Light or dark

- **Feature:** Settings › Appearance › **Light or dark**: Auto (Home Assistant's theme, or this
  device's when the page is opened on its own; as before), Light, Dark, or Sunset: light while
  Home Assistant's sun is up, dark after sunset (read from the Home Assistant page it's open in;
  opened on its own, as Auto). Saved in each browser, and set before the page is drawn, so it
  doesn't flash the wrong colours.
- **Feature:** **Day and night touches** (on): a sun on the banner by day, a moon and stars at
  night, and the seasonal scene's sky to match. No sunrise or sunset times are shown.

## 0.46.0 — Seasonal extras

- **Feature:** Settings › Seasonal look has two extras, as in OCPP Charge Proxy 2.128.0, each
  with its own switch: a picture on each card's top edge (and snow on them at Christmas), and a
  scene at the bottom of the page, for all 12 themes. None with Basic.

## 0.45.0 — A seasonal look for each month

- **Feature:** **Settings › Seasonal look** (on), as in OCPP Charge Proxy: a theme for each
  month on the Overview's banner (New Year to Christmas), a chip in the title bar and, for some,
  lights under it. Each one's month can be changed or turned off; **Preview** shows one now.

## 0.44.0 — Choose which notifications you get

- **Feature:** Settings › Watch only and notifications › **What to send**:
  **Everything** (as until now: each start and stop of the charger too),
  **Warnings and errors**, **Errors only** or **None**.
- **Feature:** warnings and errors in the add-on's log are sent too (with
  Everything or Warnings and errors; errors only with Errors only): lines a
  few seconds apart in one notification, the same one at most once an hour,
  anything like a password or token hidden.
- **Improvement:** the **Notify service** box suggests Home Assistant's
  notify services as you type, and **Test** sends a test notification.

## 0.43.0 — Charge and discharge only on the Car SoC chart

- **Feature:** the Overview's **Car SoC** chart shows when the schedule had
  the charger work one way only: a strip along the bottom in the charging
  colour for **Charge only** and the discharging colour for **Discharge
  only**, in the key and in the hover details, as the limits are shown.
  Recorded from this version on.

## 0.42.1 — Charge and discharge only as entries of their own

- **Change:** in the schedule editor an entry is now one of **Maximum
  charge**, **Keep at least**, **Both**, **Charge only** or **Discharge
  only** (no more **Neither** or **Both ways**). A limit and a charge or
  discharge only entry are separate and can overlap, e.g. keep at least
  50% all day with charge only from 10:00 to 16:00.
- **Change:** the week view has a middle lane for charge and discharge
  only, between the maximum charge (top) and keep at least (bottom), so
  overlapping entries all show.

## 0.42.0 — Charge only and discharge only, and the limits renamed

- **Feature:** a schedule entry can make the charger work one way only,
  with or without changing a limit: **Charge only** (it's only started
  when there's spare power to charge from, never for the house or just
  for being between the limits, and stopped if it discharges) or
  **Discharge only** (only started when the house needs power, and
  stopped if it charges for a minute, or sits doing neither while the
  house doesn't need power). Either way it stays between the limits.
  Shown across the day's row in the week view, in purple.
- **Change:** the limits are called **Maximum charge** (the high limit)
  and **Keep at least** (the low limit) on the page. The helpers keep
  their names.
- **Fix:** a schedule entry can run for 24 hours: the same start and end
  time (e.g. 00:00–00:00) is the whole day, not refused.

## 0.41.1 — Old sensor names no longer posted

- **Change:** the sensors' old names (`sensor.evdc_soc_range_...`, shown
  as "… (renamed)") are no longer posted as unavailable each time the
  add-on starts. After this update they're gone once Home Assistant
  restarts.

## 0.41.0 — Helpers renamed too

- **Change:** the helpers are renamed like the sensors (0.40.0):
  - `input_number.evdc_soc_range_high_limit` → `input_number.sigen_dc_charger_high_limit`
    (**SigEnergy DC Charger High Limit**), and the same for the low limit;
  - `input_number.evdc_soc_range_vehicle_battery_capacity` →
    `input_number.sigen_dc_charger_vehicle_battery_capacity`;
  - `input_select.sigenergy_evdc_charging_mode` →
    `input_select.sigen_dc_charger_charging_mode` (**SigEnergy DC Charger
    Charging Mode**), when it's the add-on's own helper; one from YAML is
    yours and stays as it is.
  When the add-on starts it makes the new ones at the old ones' values (and
  the charging mode's options and the mode it's in), picks them on the
  Settings tab and removes the old ones. Update anything that uses them
  (e.g. Predbat's `car_charging_battery_size` and `car_charging_limit`).

## 0.40.1 — Overview: no "In use while…" note

- **Change:** the Overview's virtual battery no longer says "In use while
  plugged in and in V2X or Solar Surplus mode" when it isn't in use: it
  read as if the add-on managed the charger in Solar Surplus (it only
  does in V2X). It just shows — then.

## 0.40.0 — Renamed SigEnergy DC Charger

- **Change:** the add-on is now **SigEnergy DC Charger** (it was the
  SigEnergy EVDC SoC Range Manager), in the add-on store, the sidebar and
  its page. Its settings, history and schedule are kept.
- **Change:** its sensors are renamed from `sensor.evdc_soc_range_...` to
  `sensor.sigen_dc_charger_...` (and **EVDC SoC Range ...** to **SigEnergy
  DC Charger ...**), e.g. `sensor.sigen_dc_charger_virtual_battery_soc`.
  Update anything that uses them: Predbat's `apps.yaml`, dashboards,
  automations and the power flow card's `entity:` if you set one. The old
  ones read unavailable (saying what they're now called) until Home
  Assistant restarts. Home Assistant starts the new ones' history afresh.
  The helpers (the limits, capacity and charging mode) keep their names.
- **Change:** the power flow card is **SigEnergy DC Charger Power Flow** in
  the card picker (its type, `custom:evdc-power-flow-card`, is the same).

## 0.39.0 — Plugged in and charging sensors for each charging mode

- **Feature:** two binary sensors for each of the charging mode's options:
  **<mode> Plugged In** (e.g. `binary_sensor.evdc_soc_range_fast_charging_plugged_in`),
  on while the car's plugged in with that mode selected, like the
  "SigEnergy EVDC … Plugged In" template sensors, and **<mode> Charging**
  (e.g. `..._fast_charging_charging`), on while it's charging (not
  discharging) in that mode. They follow the mode's options: a mode you add
  gets its own, and one you take away goes unavailable.

## 0.38.2 — Change the mode from the Overview

- **Improvement:** clicking **Mode** beside the status on the Overview
  opens the charging mode entity in Home Assistant (its more-info dialog),
  so you can change the mode there. Opened outside Home Assistant, it
  opens the entity's history page, as the power flow's readings do.

## 0.38.1 — Back to 0.35.1

- **Change:** back to 0.35.1, as asked: Report as unplugged (0.36.0 to
  0.38.0) has been taken out, in Quick hold, the schedule and the Overview.
  The add-on no longer reads or makes its two helpers (**EVDC SoC Range
  Report As Unplugged** and **…Until**); they stay in Home Assistant until
  you delete them (Settings › Devices & services › Helpers). A schedule
  entry set to **Unplugged** (with no limits) is dropped; one that also
  changed a limit keeps the limit. Numbered 0.38.1 so Home Assistant
  offers it as an update.

## 0.38.0 — Report as unplugged in Quick hold

- **Change:** **Report as unplugged** is now one of the Quick hold options,
  for the same times as the others (1 to 8 hours, or until a time): a
  one-off schedule entry, ended early with the ✕ on its chip. Its own
  section (with a date and time to pick) has gone.
- **Change:** in a schedule entry, **Neither** is now **Unplugged**, and
  the Report as unplugged tick box has gone: an entry either changes the
  limits or reports the car as unplugged. (One saved with both still does
  both, until it's next saved.)
- **Improvement:** while the car's reported as unplugged, the Overview's
  status says so ("Reported as unplugged until …"), next to Plugged in.
- The two Home Assistant helpers still turn it on from a dashboard or an
  automation.

## 0.37.0 — Report as unplugged on the schedule

- **Feature:** a schedule entry can report the car as unplugged while it's
  on (**Report as unplugged** in the entry's editor), with or without
  changing a limit (**Neither**), every week or once: e.g. every weekday
  15:00–19:00, so Predbat plans without the car. Shown as a striped purple
  bar.
- **Change:** **Report as unplugged** (until a time) has moved from the
  Overview to the Schedule tab, under Quick hold.

## 0.36.0 — Report as unplugged

- **Feature:** **Report as unplugged** (Overview, under the car): until a
  time you pick, the add-on's sensors show the car as unplugged (the
  plugged in sensor off, the virtual battery at 0.01 kWh, the combined SoC
  the home battery's alone, the battery rates without the car), e.g. so
  Predbat plans without it when you'll be taking it out later, while the
  add-on still manages the charger. It ends by itself at that time, or when
  the car is really unplugged.
- **Feature:** two new helpers the add-on makes, **EVDC SoC Range Report As
  Unplugged** and **…Until**, so it can be turned on and off from a
  dashboard or an automation too.

## 0.35.1 — Running states written with underscores

- **Fix:** the Sigenergy integration now writes the charger's running state
  as e.g. `preparing_comm` (it was `Preparing Comm`), which didn't match, so
  each time the charger started again the car read as unplugged for the
  minute or so it takes. Meanwhile the combined battery SoC fell back to the
  home battery's alone (spikes up while the home battery was fuller, down to
  0% once it was empty), and the virtual battery and battery rate sensors
  dropped out. States now match whatever the case, and with underscores or
  dashes between the words as spaces (Settings › Advanced lists too).

## 0.35.0 — Combined battery SoC

- **Feature:** a new sensor, `sensor.evdc_soc_range_combined_battery_soc`:
  the virtual battery (the car between its limits) and the home battery
  together, how full the two are (%) weighted by their size. Its attributes
  give the kWh stored and the size of each and of both. While the virtual
  battery isn't in use it's the home battery's SoC.

## 0.34.0 — Click a reading to open its entity

- **Feature:** on the power flow diagram (the Overview and the dashboard
  card), clicking a circle, or the reading above its icon (grid voltage,
  home battery SoC, car SoC), opens that entity's more-info dialog in Home
  Assistant, with its history. The add-on's page, opened outside Home
  Assistant, opens the entity's history page instead.
- **Change:** the power flow sensor has an `entities` attribute (the entity
  behind each reading), and each device off the house its `entity`.

## 0.33.0 — Grid voltage on the power flow

- **Feature:** the grid circle on the power flow diagram (the Overview and
  the dashboard card) shows the grid's phase A voltage above its icon,
  e.g. 241 V. It starts with the Sigenergy inverter's
  `sensor.sigen_inverter_phase_a_voltage`; **Settings › Power flow card ›
  Grid voltage (phase A)** picks another, or None. The power flow sensor
  has it as a `grid_v` attribute.

## 0.32.2 — Settings and Diagnostics as lists

- **Improvement:** the Settings and Diagnostics tabs are now lists, as in
  OCPP Charge Proxy: each card is a row with an icon, its title and a
  one-line summary kept up to date (e.g. "Rate 8 kW · Top rate 12.5 kW ·
  Nearly full 95%", or "Working · 4 entities"). Click a row to open it in
  place. Which rows are open is remembered on each device.
- **Change:** a group of Home Assistant entities all set up automatically
  and working now keeps its row (rather than being hidden), and says so
  when opened; its summary says if one has a problem.

## 0.32.1 — SoC chart: pinch properly, and further back

- **Fix:** pinching the car SoC chart only zoomed a little (the chart redrew
  under the fingers and lost the gesture after the first step); it now
  follows the fingers all the way
- **Change:** zoomed in (by touch, dragging or scrolling) the chart can go
  anywhere in the last 48 hours, not only the period picked: moving or
  zooming out past it fetches the rest. Double tap or **Reset zoom** goes
  back to the period picked
- **Fix:** **Reset zoom** now sits over the chart's top right corner instead
  of in its heading, where (on a phone) showing it pushed the chart down

## 0.32.0 — SoC chart on a phone

- **Feature:** the Overview's car SoC chart works by touch: move a finger across it
  to go back or forward in time, pinch to zoom in and out, double tap to go
  back to the whole period, and tap for the reading at that time. A finger
  moving up or down still scrolls the page

## 0.31.0 — Drag to change

- **Feature:** drag either end of an entry in the schedule's week view to
  change when it starts or ends (in half hours), saved straight away. An
  every-week entry changes every week; one that runs past midnight has its
  end on the next day

## 0.30.1 — No car when it's unplugged

- **Change:** the power flow (the Overview and the dashboard card) leaves the
  car off while it isn't plugged into the EVDC; it comes back when it's
  plugged in. The power flow sensor has a new `car_plugged` attribute

## 0.30.0 — Discharge only

- **New:** a **Discharge only** quick hold (Schedule tab › Limits now): the
  high limit at the car's SoC now, for 1 to 8 hours or until a time, so the
  car can discharge (down to the low limit) but isn't charged. Like the other
  holds it's a one-off schedule entry, so it ends by itself.

## 0.29.0 — The house's whole use, if you like

- **New:** Settings › Power flow card › **Take them off the house**: on
  (the default), the house on the power flow shows what's left after its
  devices ("4.2 kW of 12.6 kW"); off, its whole use, the devices included.

## 0.28.3 — Each tab from the top

- **Change:** switching tab goes back to the top of the page, instead of
  staying as far down as you'd scrolled on the last one.

## 0.28.2 — Bigger on a phone

- **Change:** with the car and one device (e.g. a Hypervolt), the power
  flow stays in the usual square, the car above the house and the device
  below it, so it isn't squeezed narrow and small on a phone. With more
  devices they go in a column to the right as before.

## 0.28.1 — Every circle the same size

- **Change:** on the power flow, the car and your devices off the house
  are the same size as solar, the grid, the house and the battery. Up to 3
  sit in a column; with more they zigzag between two. The car's SoC is in
  its circle, above its icon, with ← while it discharges into the house and
  → while it charges.

## 0.28.0 — The car off the house like the rest

- **Change:** on the power flow (the Overview and the dashboard card) the
  car on the DC charger is drawn like your devices off the house: first in
  the column to the right of the house, in blue, with its power, its SoC
  and whether it's charging or discharging (the dots run into the house
  while it discharges).
- **New:** Settings › Power flow card can give the drawing its own
  **house** and **car** sensors too, alongside solar, the grid and the home
  battery; only the drawing changes.
- **Change:** the first device's colour is pink, so it isn't mistaken for
  the car.

## 0.27.0 — Devices off the house on the power flow

- **New:** Settings › **Power flow card**: devices off the house, e.g. a
  car charger and a heat pump (there from the start; **+ Add a device** for
  more, up to 6). Pick a device's power sensor and it's drawn coming off
  the house, in its own colour with its name and icon, and the house shows
  what's left of its use. Pick a **plugged in** entity and it's only drawn
  while that's on. Nothing picked: nothing drawn.
- **New:** the same card can give the power flow its own **solar**,
  **grid** and **home battery** sensors; what the add-on decides from
  doesn't change.
- Both the Overview's diagram and the dashboard card (EVDC Power Flow)
  draw them, the same way.

## 0.26.0 — Zoom into the car's SoC

- **New:** the Overview's **Car SoC** chart zooms: drag across a stretch
  of it, or scroll over it (in and out around the pointer, down to 10
  minutes). **Reset zoom** or a double-click goes back to the whole period;
  picking another period does too. The time labels follow what's shown.

## 0.25.0 — The page redesigned

- **Improvement:** each tab opens with a banner that answers its main
  question first, the detail below:
  - **Overview:** **Right now**: what it's doing and why, the car's SoC
    against the limits, and Start/Stop. Blue normally, green while
    charging, grey when unplugged, red on a charger alarm.
  - **Schedule:** **Limits now** (the limits in force and where they come
    from) with **Quick hold** beside them; the default limits as three
    fields side by side.
  - **Statistics:** the four headline numbers (usable capacity, round-trip
    losses, is it paying, dropouts), with the cards below for the detail.
  - **Diagnostics:** the health: green **All good**, orange or red when
    something needs attention.
- **Improvement:** shorter pages: **Recent starts and stops** shows the
  latest 6 (**Show all** for the rest) and **History** 15 at a time; cards
  side by side no longer leave gaps under the shorter one.
- **Improvement:** Settings puts **How it runs** first and the entities
  after it, with both "show" switches together; each entity's reading
  stays on its label's line. Schedule entries' Skip, Pause and Delete are
  quieter, Delete in red. Long log lines wrap on the Debug tab.
- **Change:** Spare power on the Overview reads **None (not exporting)**
  instead of 0.00 kW.
- **New:** Settings › **Appearance**: **Colourful** (the banners, the
  default) or **Basic** (plain cards). Saved in each browser.

## 0.24.0 — The schedule redesigned

- **Improvement:** the Schedule tab's week view is easier to read: taller
  rows with the day and date, each split into a tinted high-limit lane on
  top and low-limit lane below, gridlines and times every 3 hours, entries
  as rounded blocks labelled with the limit (and the entry's label when it
  fits), the past of today dimmed, a marker for now, and the picked entry
  outlined.
- **Improvement:** All entries is a row per entry instead of a table: its
  times (and "next day"), label, the days it runs as Mo–Su dots (or the
  date, for a one-off), its limits with their colours, a status label (On
  now, Next…, Paused) with any skipped days, and its buttons. A coloured
  edge shows which limits it sets. Click a row to open it in the week, as
  before.

## 0.23.1 — Chart markers on the SoC line

- **Fix:** on the SoC chart, a start or stop just after plugging in was
  drawn at the SoC from before the car was unplugged (e.g. at the top of the
  chart) instead of on the line. Markers now sit on the SoC line where it
  is at that time, and where the line starts again after plugging in.

## 0.23.0 — Helpers named like the sensors

- **Change:** the helpers the add-on makes are named like its sensors:
  **EVDC SoC Range High Limit** (`input_number.evdc_soc_range_high_limit`),
  **EVDC SoC Range Low Limit** (`input_number.evdc_soc_range_low_limit`) and
  **EVDC SoC Range Vehicle Battery Capacity**
  (`input_number.evdc_soc_range_vehicle_battery_capacity`). The charging
  mode select keeps its name.
- **Change:** if a helper with an old name is picked on the Settings tab,
  it's moved to the new name at its value, and the old one is removed
  (unless it's from YAML). Update any dashboard or automation that used the
  old entity IDs.

## 0.22.2 — Limit helpers made again straight away

- **Fix:** deleting the add-on's **EVDC SoC High Limit** or **Low Limit**
  helper in Home Assistant now makes it again within a few seconds, not
  only when the add-on next restarts or reconnects.

## 0.22.1 — Says why a limit helper isn't made

- **Improvement:** when a limit picker on the Settings tab names a helper
  of your own (e.g. `input_number.v2x_cut_off_threshold_high`), the log says
  so each time it connects, and that clearing the picker and restarting
  the add-on makes the add-on's own **EVDC SoC High Limit** / **Low Limit**
  helper instead.

## 0.22.0 — The add-on's own limit helpers

- **Feature:** the high and low limits are the add-on's own Home Assistant
  helpers (**EVDC SoC High Limit** and **EVDC SoC Low Limit**), which you
  can change from any dashboard or automation. Each time it connects it
  checks for them, and makes any that have gone again, even if the
  Settings tab still names them (at your `v2x_cut_off_threshold` helpers'
  values, if you have them).
- **Improvement:** if a limit helper with the add-on's name is defined in
  YAML, it's still used, and the Overview says to remove it from your YAML
  and restart Home Assistant so the add-on can make it as its own.
- **Improvement:** **Diagnostics › Health** lists the helpers in use (the
  limits, battery capacity and charging mode) above the sensors, and whether
  each is the add-on's own or yours.
- **Change:** limit helpers you've picked yourself on the Settings tab, and
  the charging mode select (e.g. kept in your YAML), are left alone, as
  before.

## 0.21.0 — Battery capacity on the Schedule tab

- **Feature:** the car's battery capacity (usable kWh, for the virtual
  battery sensors) can be set under **Default limits** on the Schedule tab,
  next to the limits. It shows which entity it comes from.
- **Feature:** if the capacity comes from a sensor (e.g. the capacity
  estimate), or nothing's picked, entering a value makes the **EVDC Vehicle
  Battery Capacity** helper (or finds it), picks it on the Settings tab and
  sets it, so the virtual battery's size is one fixed number you control.
- **Docs:** the Schedule tab's battery capacity.

## 0.20.7 — Clearer logging

- **Improvement:** each start and stop in the log ends with what the add-on
  saw: the car's SoC, which way it's going (rising or falling, %/h over the
  last 30 minutes), where it is against the high and low limits, the
  charger's state, the home battery and grid power, export, the charge
  signal and the EMS mode. The same is saved with each start and stop in
  the add-on's history.
- **Improvement:** a start for the house now says what showed the house
  needing power and where the car is against both limits (e.g. "at or above
  the high limit (90%)"), not only that it's above the low limit.
- **Improvement:** each new decision is logged once at Info (e.g. "Held at
  the high limit"), with the same details, and each change in the car's SoC
  is logged with its direction.
- **Docs:** Diagnostics explains the new log lines. Logging only: no change
  to when the charger is started or stopped.

## 0.20.6 — A fresh try for each spell of importing

- **Improvement:** after a stop for charging above the high limit, the car
  can be started for the house again as soon as the house has stopped
  needing power (e.g. exported) and needs it again, not only after the
  30-minute house retry wait. For plants that swing between importing and
  exporting, each spell of importing can still start the car to discharge.

## 0.20.5 — No start-stop cycles

- **Improvement:** charging at or above the high limit is stopped after a
  minute of charging, not at once, so a moment's "Charging" as the charger
  starts (before it discharges) isn't stopped.
- **Fix:** after a stop for charging above the high limit, it isn't started
  for the house above the high limit again for 30 minutes (the **House
  retry wait**), so it doesn't start, charge and stop every few minutes.
- **Fix:** if the charger doesn't respond to 3 presses of the same button
  in a row (e.g. the car won't start), it's only pressed every 15 minutes
  until it does, instead of every minute, and it's shown under Problems.
- **Change:** the two new timings are on the Settings tab.

## 0.20.4 — Stops charging above the high limit

- **Fix:** a car charging at or above the high limit wasn't stopped while
  the grid was importing, because the import (much of it the car's own
  charging, and the home battery charging overnight) counted as the house
  needing power. Charging at or above the high limit is now stopped
  straight away.
- **Fix:** importing while the home battery charges, or while a charge
  signal is on, no longer counts as the house needing power, so the
  charger isn't started again above the high limit during a grid charge.

## 0.20.3 — A how-to README

- **Docs:** a new README (the add-on's Info page in Home Assistant): what
  it does, what you need, installing, setting it up (the entities, the
  helpers it makes, Watch only), how it decides, everyday use, Predbat, the
  power flow card and troubleshooting.

## 0.20.2 — The SoC chart starts at the new reading

- **Fix:** plugging a car in drew a jump on the Car SoC chart: from the last
  SoC the add-on knew (the car's, or another car's, from before it was
  unplugged) down or up to the new reading. Now the line starts at the
  first reading after plugging in, and a start or stop before that reading
  is marked there too.

## 0.20.1 — A live power flow card

- **Improvement:** the power flow card follows the readings live: its
  sensor is posted about a second after your sensors change (at most once a
  second), not every 5 seconds.

## 0.20.0 — The power flow as a dashboard card

- **Feature:** the Overview's power flow diagram as a card for any
  dashboard: **EVDC Power Flow** in the card picker (or `type:
  custom:evdc-power-flow-card`). The add-on installs it itself (into Home
  Assistant's www folder and the dashboards' resources); Diagnostics ›
  Health says whether that worked.
- **Feature:** `sensor.evdc_soc_range_power_flow`: the house's use, with
  every reading and flow as attributes (posted at most every 5 seconds, not
  kept in the long-term statistics). The card draws it.
- **Change:** the add-on now has write access to Home Assistant's config
  folder (to copy the card into its www folder).

## 0.19.0 — Skip a scheduled slot

- **Feature:** an every-week schedule entry can be skipped once, e.g. this
  Thursday's high of 50% when you're not going in: **Skip next** (or **Skip
  this one** while it's on) in the list, **Skip** in the week view's editor
  for the day you clicked, or the ✕ on its chip on the Overview. The
  default limits are used instead for that one; every other week stays.
  Skipped ones show struck through in the week view, with **undo** in the
  list, and are forgotten once they're over.

## 0.18.0 — Conversion loss only where it happens

- **Fix:** "Is it paying?" applied the inverter's AC ↔ DC efficiency to
  every kWh into and out of the car. The DC charger is on the inverter's DC
  side, so charging from solar or the home battery, and discharging into the
  home battery, have no conversion. Now only the share that crossed between
  AC and DC (charging from the grid, discharging to the house or the grid)
  has it, worked out every few seconds from the inverter's AC power (or the
  grid import and the home battery without it). The shares are shown under
  Charging and Discharging. Days recorded before this are counted as before
  (all crossing).
- **Docs:** the round trip is all DC (the charger's counters), with no
  conversion.

## 0.17.1 — Tidy up

- **Change:** removed code nothing used any more: the capacity chart's
  drawing code and styles, an unused entity helper and styles on the web
  page, and two figures the Statistics tab never showed.

## 0.17.0 — Round trip from short sessions, battery size

- **Fix:** the round trip never came out because it only used charges and
  discharges that moved the SoC 10% or more, and discharges cut short by
  dropouts never do. Now it adds up the SoC moved (and its kWh, measured
  between the SoC's tick-overs) over the latest sessions, short ones
  included, until there's 10% each way (up to 60%, last 30 days). The
  first time it connects, sessions already recorded get their figures from
  Home Assistant's history.
- **Feature:** a Battery size chip on the Statistics tab: 100% of the car's
  battery itself, between the kWh to fill it and the kWh back out of it.
- **Change:** the usable capacity chart is gone.

## 0.16.0 — Exporting is enough

- **Change:** spare power from exporting only needs the export above the
  export level (0.5 kW) when it decides, as in the automation's
  condition; it no longer has to have been for 10 s. The "Spare power:
  for" setting is gone (a saved value is ignored).

## 0.15.3 — Checked against the automation

- **Fix:** the minute between button presses only applies to pressing the
  same button again. Before, a stop at the low limit within a minute of a
  start (or at the high limit within a minute of a start) waited out the
  minute, so the car could discharge below the low limit for up to a
  minute; the "V2X SOC Range Manager" automation stops it straight away.
- **Docs:** the decisions were checked against the automation, rule by
  rule; the remaining differences are listed in DOCS.md.

## 0.15.2 — Alarms on the SoC chart

- **Fix:** alarms recorded before 0.13.0 showed on the Car SoC chart as
  unplugged. The next time it connects, the add-on checks those against
  Home Assistant's history (once) and marks them as alarms, shaded red.
- **Change:** Plugged in (Settings › Advanced) no longer lists `#Alarm`,
  which the Sigenergy integration never reports (it says `Alarm`). During
  an alarm `binary_sensor.evdc_soc_range_plugged_in` reads off, as a
  plugged-in template that treats an alarm as unplugged does.

## 0.15.1 — Clearer status after a stop and a start

- **Change:** during the restart wait the status reads "Reconnecting car
  in 80 s" (counting down), with why it will start in the reason. If the
  car won't be started once the wait's over (e.g. it's held at a limit),
  the status says that instead.
- **Fix:** for the few seconds after it presses Start (or Stop), while
  the charger responds, the status stays "Starting" (or "Stopping")
  rather than flicking to "Waiting to retry". "Waiting to retry" is now
  only shown when a press failed or something else needs doing.

## 0.15.0 — Virtual battery sensors

- **Change:** the energy sensors are now named for the virtual battery:
  `sensor.evdc_soc_range_virtual_battery_soc` (%),
  `..._virtual_battery_usable_energy` (kWh) and
  `..._virtual_battery_max_energy` (kWh), with the limits, the car's
  capacity and whether it's in use as attributes. They replace
  `..._window_percent`, `..._available_energy` and `..._window_energy`
  (which go when Home Assistant next restarts): update anything that
  used those.

## 0.14.0 — Tidier Settings

- **Feature:** the Settings tab hides the entities the add-on set up
  itself (the Sigenergy integration's, the helpers it made or found, the
  Octopus rate sensors) while they're working. Any with a problem, or
  that you picked yourself, stay shown. **Show the ones set up
  automatically** shows them all (remembered in this browser).

## 0.13.0 — Charger alarms

- **Feature:** when the charger's running state is an alarm (`#Alarm`,
  i.e. an error with the charger), the add-on leaves it alone (no button
  presses) until it clears, and says so: the status, the health dot, a
  red chip, a History entry when it starts and when it clears (with how
  long it lasted), a notification through your notify service, and
  `binary_sensor.evdc_soc_range_charger_alarm`.
- **Feature:** the Car SoC chart shades alarms red, with a ! where each
  one began.
- **Change:** the History's "Dropouts and failures" filter is now
  "Problems" and includes alarms. Which running states count as an alarm
  is under Settings › Advanced.

## 0.12.0 — More chart periods

- **Feature:** the Car SoC chart shows the last 1, 3, 6, 12, 24 or 48
  hours, with the time axis spaced to suit (every 10 minutes for 1 hour,
  up to every 12 hours for 48).

## 0.11.2 — Crossing limits from two entries

- **Fix:** when two schedule entries that are on at once cross (e.g. one
  sets the high to 50% and a later one the low to 60%), the one that
  started later now stays and the other moves out of its way, as the
  schedule says. Before, the high always won.

## 0.11.1 — Car arrow

- **Fix:** the power flow's car shows ↓ while discharging (down into the
  house below it) and ↑ while charging.

## 0.11.0 — Who started it, and Quick hold on the Schedule tab

- **Feature:** when the charger starts or stops without this add-on
  (another automation, the Sigenergy app, Predbat or the charger itself),
  the history and the Overview say so ("Started elsewhere" / "Stopped
  elsewhere"), and the SoC chart marks it. While watching only, a restart
  by your own automation shows up this way, so you can see why there was
  no "Would start".
- **Fix:** while watching only, a stop by something else just after a
  "Would stop" (e.g. your automation at the low limit) is no longer
  counted as a dropout.
- **Change:** the restart wait counts from when Home Assistant saw the
  charger stop, not from when the add-on next looked.
- **Change:** Quick hold is on the Schedule tab, with the holds that are
  on (✕ to end one early). The Overview's Car card still shows them.
- **Change:** the Car SoC chart shades the whole height behind the line
  for charging (green), discharging (blue) and unplugged (hatched), shows
  the limits as dashed lines, and the SoC line breaks while the car is
  unplugged.

## 0.10.0 — Quick holds, SoC chart and limit bounds

- **Feature:** Quick hold on the Overview's Car card: No discharging (the
  low limit at the SoC now), Hold here (stays where it is) or Keep at
  least a level, for 1–8 hours or until a time. Each is a one-off
  schedule entry that ends by itself; end it early with the ✕ on its chip.
- **Feature:** a Car SoC chart on the Overview for the last 24 or 48
  hours: the SoC with the limits band behind it (scheduled changes
  included), a strip for charging, discharging and unplugged, and markers
  for starts, stops (hollow while watching only) and dropouts. Hover for
  the details. The first time it connects it fills in from Home
  Assistant's history.
- **Feature:** a schedule entry sets the High limit, the Low limit or
  Both, picked in its editor.
- **Change:** the limits can't go below 20% or above 99%, whatever the
  helpers, the schedule or a hold say; the add-on's new limit helpers are
  made with those bounds.

## 0.9.0 — History on the Schedule tab

- **Feature:** a History card on the Schedule tab: every start and stop,
  what it would have done while Watch only was on, dropouts, failures and
  each time scheduled limits came on or went back to the defaults, by
  day, with the limits in use and the car's SoC at the time. Filter to
  starts and stops, watch only, limits, or dropouts and failures. The
  last 500 are kept (up from 100).

## 0.8.0 — Schedule week view, power flow fixes

- **Feature:** a week view on the Schedule tab, like the OCPP Charge
  Proxy's: today and the next 6 days, high limits in the top half of each
  day and low limits in the bottom half. Click an entry to change, pause
  or delete it; click or drag across a day (or + Add) to add one. The list
  of entries is below it.
- **Fix:** the power flow diagram reads the way the Power Flow Card Plus
  does: the grid shows ← sent to the grid and → taken from it, the home
  battery and the car ↓ in and ↑ out (both always shown for the battery),
  with the SoC above the icon.
- **Fix:** the moving dots go the right way in every browser (a flow
  against a line's drawn direction now follows a reversed copy of it).

## 0.7.0 — Power flow

- **Feature:** the Overview's Power and Virtual battery cards are one
  Power card: a power flow diagram (solar, grid, home battery, house and
  car, with moving dots along each flow, faster for more power) beside
  the virtual battery and what it's doing.
- **Feature:** a house power picker
  (`sensor.sigen_plant_consumed_power` by default); without it the house
  is worked out from the others.

## 0.6.0 — Schedule on its own tab, with default limits

- **Change:** the limit schedule has its own Schedule tab, with the
  default limits (the limit helpers) at the top: used whenever the
  schedule doesn't set a limit, and whenever nothing's on. A Now card
  shows the limits in use and where each comes from.
- **Change:** the Overview's Car card no longer has the limit boxes; it
  shows any scheduled limit and links to the Schedule tab.

## 0.5.0 — Limit schedule, round trip, costs and dropouts

- **Feature:** a limit schedule on the Overview: change the high and/or
  low limit for a while, every week (e.g. Tue and Thu 23:00–08:00 high
  50%) or once (e.g. tomorrow 06:00–10:00 low 95%). The everyday limits
  (the helpers) come back afterwards; one-off entries tidy themselves
  away. Pause, resume or delete entries.
- **Feature:** the round trip from the SoC: the kWh it takes to put 1%
  into the car against the kWh back for 1% out, from each charge and
  discharge (the median of the last 10 of each). The Statistics tab's
  losses now come from this, with the inverter's measured figures beside
  it when its sensors are there.
- **Feature:** Is it paying? Import and export rate pickers (the Octopus
  Energy integration's current rate sensors are found by themselves); what
  charging cost and discharging was worth over 30 days, the margin on each
  kWh out after the losses, the break-even price and what the losses cost.
  An inverter AC ↔ DC efficiency setting (96%) covers the charger counting
  DC.
- **Feature:** discharge dropouts: each time the car stops discharging by
  itself (not a stop from here, not unplugging) is logged on the Overview
  and counted on the Statistics tab, with a sensor and an optional
  notification after so many in a day.
- **Fix:** the loss chart's axis showed 0.0 for small values.

## 0.4.0 — Virtual battery on the Overview

- **Feature:** a Virtual battery card on the Overview: the car between its
  limits as one battery (as Predbat sees it), with how full it is, kWh
  stored of the window, what it's doing now and roughly when it'll be
  full or empty, its maximum rate (and the home battery's and plant's),
  today's kWh in and out, and the car's battery capacity and health. It
  replaces the Energy in the car card.

## 0.3.0 — Battery statistics

- **Feature:** a Statistics tab for the car's battery:
  - **Usable capacity:** each charge or discharge that moves the SoC 10% or
    more gives an estimate (kWh at the charger ÷ SoC moved, measured
    between the SoC's tick-overs). The latest is the median of the last
    10, compared with the capacity helper, with a trend (kWh and % a year)
    once there are 6 estimates over 2 months.
  - **Conversion losses:** the inverter's DC side (solar, home battery,
    car) against its AC side, every few seconds; the car gets its share of
    the loss by its share of the DC flow. The last 30 days by day, and the
    charging (AC → car) and discharging (car → AC) efficiency from clean
    sessions.
  - **Sessions:** every charge and discharge with its SoC, energy,
    capacity estimate, efficiency and loss.
- **Feature:** the last 30 days of Home Assistant's history are read once,
  so the capacity estimates and sessions start with something in them
  (losses are recorded from now on).
- **Feature:** sensors for the capacity estimate, battery health, charge
  and discharge efficiency and today's conversion loss.
- **Feature:** pickers for the charger's power and total charged and
  discharged energy, solar power and the inverter's AC power (Sigenergy's
  by default), and settings for the capacity span, what counts as a clean
  session, and flipping the inverter power's sign.

## 0.2.0 — Charging mode select and battery rate sensors

- **Feature:** battery rate sensors, as the "V2X Battery Rate", "Rate Car"
  and "Rate House" template sensors did:
  `sensor.evdc_soc_range_battery_rate`, `..._battery_rate_car` and
  `..._battery_rate_house`. Their fixed figures (8 and 12.5 kW, 95%, the
  4.5 kW home battery and 8 kW car top rates) are settings, and they read
  the Sigenergy plant's available power, battery SoC and rated capacity.
- **Change:** without a charging mode select, it now makes
  `input_select.sigenergy_evdc_charging_mode` (V2X, Solar Surplus, Fast
  Charging) rather than an on/off switch. It manages the charger only in
  V2X.
- **Change:** the energy sensors also count Solar Surplus mode, as the
  V2X SoC template sensors did.

## 0.1.0 — First version

- **Feature:** keeps the car's SoC between a low and a high limit in V2X
  mode by starting and stopping a Sigenergy DC charger, following the
  "V2X SOC Range Manager" automation's rules: start when the house needs
  power (above the low limit), when there's spare power (below the high
  limit) or when between the limits; stop at the high limit when not
  discharging and at the low limit when discharging.
- **Feature:** a restart wait (3 minutes) after the charger stops for any
  reason, and at least a minute between button presses.
- **Feature:** works out "plugged in", "running" and "discharging" from
  the charger's running state, and keeps the car's last known SoC itself
  (also after a restart).
- **Feature:** makes its high and low limit, battery capacity and V2X mode
  helpers when they aren't set, starting from existing V2X helpers'
  values; uses `input_select.sigenergy_evdc_charging_mode` as the V2X mode
  if it's there.
- **Feature:** an optional charge signal (e.g. Predbat charging), an
  optional notify service, a margin to stop it bouncing at a limit, and
  Watch only (decides and logs, presses nothing).
- **Feature:** sensors for its status, last action, the car's SoC,
  plugged in, charger running, the energy above the low limit and between
  the limits, and button presses today.
- **Feature:** a web page: status and reason, the SoC against the limits
  (set them there), power readings, energy, recent starts and stops,
  Start/Stop buttons, the entity pickers and settings, and diagnostics.
