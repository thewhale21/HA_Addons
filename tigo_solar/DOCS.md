# Tigo Solar

Your Tigo solar panels in Home Assistant: a view of your roof, charts of
what they make and what the Tigo optimisers reclaim, and sensors for each
panel and the whole system.

## Setting it up

1. In the add-on's **Configuration** tab, fill in your Tigo **username**
   (the email you log in to ei.tigoenergy.com with), **password** and
   **system ID** (the number after `system_id=` in the portal's address when
   you look at your system, or in the Tigo integration's settings). Save,
   then start the add-on.
2. Open it from the sidebar. Within a minute it has your panels and today's
   readings; then it reads your history from Tigo in the background (a few
   requests a minute, so a year takes about half an hour). **History** on
   the Overview shows how far it's got.

It reads the Tigo portal the way its web pages do, so the **free plan** is
enough: it has each panel's power, reclaimed power and energy, and the
system's power by the minute and energy by the day, month and year. The
free plan's data changes about every 15 minutes, so the add-on reads it
every 5 (every minute on the premium plan). The premium plan's extra
readings (voltages, current, temperature) aren't used.

## The Overview

- **Right now:** the system's power, how much of it the optimisers
  reclaimed, today's energy, this month's, this year's and the lifetime
  total, and the time of Tigo's latest reading.
- **Needs looking at**, when something does, and **How they're doing**: the
  last 30 days' performance and shade, and the next 7 days' forecast (going
  by how your panels usually do).
- **Your roof:** your panels where Tigo's layout puts them (the one in the
  Tigo portal). **Power now** colours each by its power at the latest
  reading; **Energy** by what it made over the time the chart below shows,
  dark to yellow. Hover over a panel for its details. In brackets under
  each panel's number: what its optimiser reclaimed (not with **Energy**:
  Tigo keeps each panel's reclaimed energy only through the day).
  - **Click a panel** to take it out of the charts or put it back in (the
    ones left out are faded);
    **All panels** and **None** choose all or none, and a button for each
    string (**String A**, **String B**…) just that string's panels. The choice is kept in
    this browser.
  - **Move panels** lets you drag them to where they really are on your
    roof (saved as you drop each one; kept across updates).
    **Put back Tigo's layout** undoes all your moves.
- **Production:** the chart for a **Day** (power through the day), a
  **Week** (the 7 days to the day shown), a **Month** or a **Year** (energy
  by the day or month). ‹ and › go back and forward, **Today** comes back
  to today. Below it: what was made then and what was reclaimed.
  - **By panel:** each chosen panel stacked in its own colour (a colour per
    string, lighter along it), so you see each panel's part and the total.
    On the roof each panel is outlined in its colour, so you can tell which
    is which (the colours are blues, purples and pinks, never the greens and
    yellows a panel is filled with for its power).
  - **Reclaimed:** what the panels made on their own (dark green) and what
    the optimisers reclaimed (light green). By the day, Tigo has that only
    for the whole system, so with some panels chosen the bars are their
    total.
  - **Hover** over the chart for the values there: what was made and
    reclaimed, and with **By panel** each panel's figure in its colour.
    The scale is always the one for all the panels over the time shown, so
    fewer panels show as less.
  - **Click a point** on the chart: each panel's power and reclaimed power
    then (or its energy that day or month) in a table under the chart, with
    the total, and the roof colours each panel by it. **Show this day**
    opens that day of a week or month; **Close** puts the roof back.
  - **Drag across the chart** to highlight a time: part of a day, or a run
    of days or months. Under the chart: what was made and reclaimed over
    it, the peak and average power (or the average a day or month), and
    each panel's energy, share of it, reclaimed energy and peak. The roof
    colours each panel by its energy then. **Close** clears it.
  - **Each panel's power through a day:** Tigo keeps each panel's power
    and reclaimed power every 15 minutes. The add-on reads them as they
    come, and once the rest of the history is read, reads them back for
    every earlier day, newest first: about 70 requests a day of history,
    gently, so it takes a while (see **History**). Until a day is read, and
    if Tigo ever doesn't send them, each panel's power that day is
    estimated: the system's power by the minute (which Tigo keeps) times
    the panel's share of that day's energy (which Tigo has for every day).
    The chart says when it's estimated. Energy by the day is always exact.
    On the chart each panel is drawn every minute, as the whole system: the
    system's power then, shared out by the panels' readings (going
    smoothly from one 15-minute reading to the next).

- **By the time of day:** each day across (of a **Month** or a **Year**)
  and the time of day up, with the average power in each 15 minutes (a
  month) or half hour (a year) as the colour (**Heatmap**; hover for the
  day, time and values) or as the height of a surface (**3D**: drag to turn
  it; scroll, pinch or + and − to zoom; shift-drag or two fingers to move
  it; **Reset** puts it back). **Made**, **Reclaimed** or **Reclaimed %**
  (of what was made; the scale leaves out the top 2%, so a few dawn and
  dusk spikes don't wash out the rest), for the panels chosen on the roof.
  ‹ and › go a month or a year.
- **History:** how much of your history has been read from Tigo, how far
  back each panel's power through the day has been read (and whether it's
  still reading), and your Tigo plan.

## Turning on the weather

To say how *well* the panels do, the add-on has to know how sunny it was.
Turn it on with the card on the **Overview**, or in **Settings › Weather**.
It reads each hour's sunshine from
[Open-Meteo](https://open-meteo.com/) (free for private use, no account),
back to your system's first day: measured by satellite where there is any,
else from the weather models. Open-Meteo is sent your home's position,
rounded to about a kilometre, and nothing else. The position is Home
Assistant's, unless you put another in **Settings › Weather** (panels
somewhere else). Weather data by Open-Meteo.com, CC BY 4.0.

It also needs to know which way each string faces. It learns that from the
strings' readings on clear days; **Settings › Which way they face** shows
what it found, and lets you set it if you know better. Until it's known,
the performance and the forecast are left empty. A string over two sides of
a roof is taken as two.

Without the weather the add-on still finds shade and failing panels, by
comparing the panels of each string with each other.

## Performance

For the last 30 days or 12 months, a year, or all of it:

- **Performance:** what the panels made as a share of what they'd have made
  in that weather by their rated watts, the way they face, allowing for heat,
  with nothing in the way. 75–90% is usual for a healthy system.
- **Month by month:** what was made, and what was lost to shade, to a
  failing panel, and to everything else (dirt, the inverter, wiring, and
  how good the weather figures are). **As a table** has the numbers.
- **Is it changing?** Each day's performance and the line it usually keeps
  to. A slow fall can be dirt; a sudden one is worth looking into.
- **Year by year:** each year adding up, and once two years can be compared,
  the change allowing for how sunny each was.
- The days, or each panel by the day, can be downloaded as a spreadsheet
  (CSV). **Settings › What a kWh is worth** shows money too.

## Shading

How much is lost to shade, on which panels, **where it comes from** (a map
of the sky, with the sun's way across it in June, March/September and
December: a tree or chimney shows as a patch) and **when it falls** (by the
month and the time of day). Click a panel or a string for just its shade.

It's worked out from each panel's readings every 15 minutes: how far a panel
is below what the best of its string make just then. Shade on a whole
string at once is found from the places in the sky where it never makes what
clear weather should give, so that needs the weather. Losses under about 1%
are no more than the readings' own scatter. The past readings are read from
Tigo a bit at a time: the last two weeks, then the sunniest day of each week or
so all the way back, then the rest. The whole year shows in a few hours, and
is complete in a day or two; the page says how far it's got.

Tigo may have each panel's figures only for the last couple of months, and
the whole system's from the first day. For the days without, the two maps go
by the system's power against the weather on clear days. That's coarser: it
shows where and when a good part of the system is in shade, not which panels,
and leaves out losses under 15%. The page says how many days that is. With one
string or panel chosen, only the days with each panel's own readings show, as
the system's power can't be split between them.

## Panels, and the warnings

Each panel is compared with the others in its string in the *best* part of
its day. Shade comes and goes, so it doesn't count against a panel; one
that's failing is low all day. **At its best** is how it does now, **Usually**
how it did when it was well. Until a panel's readings through the day are in,
it's judged by each day's energy, which Tigo has from the start: a stopped
panel shows straight away, but a weak one can't be told from shade yet.

| | |
| --- | --- |
| **Working** | As it should be |
| **Weak** | Even at its best well below its usual, and in cloudy weather too |
| **Stopped** | Next to nothing while the panels beside it make power |
| **No data** | Tigo has no readings for it |
| **In shade** | Low for most of the day, or more than it was, but nothing's wrong with the panel |
| **Watching** | Low lately, and not clear yet whether it's the panel or shade (it takes some cloudy weather to tell) |

You're warned, once, when a panel is **Weak**, **Stopped** or has **No
data**; when a string or the whole system makes under 60% of its usual for
the weather on 3 bright days; and when Tigo sends nothing for 4 hours of
daylight. When it's been over for a day, you're told that too. A stopped
panel is found within hours; a weak one after a few days to two weeks, so
that shade isn't taken for a fault.

**Settings › Warnings:** they show in Home Assistant's notifications; switch
on your phone (or any of its other notify services) to have them there too,
and **Send a test** to try it. **How easily** sets how far a panel has to
drop. **A message each month** sends the month's figures. On the **Panels**
tab, **Warn me** leaves out a panel you know about.

## Its Home Assistant sensors

The add-on posts them itself (no integration needed). They show as
unavailable while it's stopped.

| Entity | |
| --- | --- |
| `sensor.tigo_solar_power` | The system's power at Tigo's latest reading (W) |
| `sensor.tigo_solar_reclaimed_power` | Of which reclaimed by the optimisers (W) |
| `sensor.tigo_solar_energy_today` | Energy today (kWh; for the Energy dashboard's solar production) |
| `sensor.tigo_solar_reclaimed_energy_today` | Reclaimed energy today (kWh) |
| `sensor.tigo_solar_energy_month` | Energy this month (kWh) |
| `sensor.tigo_solar_energy_year` | Energy this year (kWh) |
| `sensor.tigo_solar_energy_lifetime` | Energy ever (kWh) |
| `sensor.tigo_solar_panel_<label>_power` | Each panel's power (W), named after its label on Tigo (e.g. `..._panel_a1_power`) |
| `sensor.tigo_solar_panel_<label>_reclaimed_power` | Each panel's reclaimed power (W) |
| `sensor.tigo_solar_panel_<label>_energy_today` | Each panel's energy today (kWh) |
| `sensor.tigo_solar_panel_<label>_health` | Each panel's health: `ok`, `weak`, `stopped`, `silent` (no data), `shade`, `watch` or `unknown` |
| `binary_sensor.tigo_solar_problem` | On when something needs looking at; its `problems` say what |
| `sensor.tigo_solar_shading_loss` | The share lost to shade over the last 30 days (%) |
| `sensor.tigo_solar_performance` | The performance over the last 30 days (%), with the weather on |
| `sensor.tigo_solar_forecast_today` | What today should come to (kWh), with the weather on; its `days` have the next 7 |
| `sensor.tigo_solar_forecast_tomorrow` | What tomorrow should come to (kWh), with the weather on |
| `sensor.tigo_solar_status` | What the add-on is doing |

Moving from the Tigo integration: these replace its sensors, so you can
remove it once you've pointed your dashboards and the Energy dashboard at
these.

## Where it keeps things

In the add-on's own folder (kept across updates and in backups):
`tigo.db` (the history, and the weather), `layout.json` (where you've moved
panels), `alerts.json` (the warnings given),
`insights.bin` (what's been worked out) and `settings.json` (what you
set in Settings). Your Tigo password is only in the add-on's
options and only sent to Tigo.

## Troubleshooting

- **"Tigo refused the login"** (the dot by the title turns red): check the
  username and password in the Configuration tab, and that you can log in
  to ei.tigoenergy.com with them.
- **"Can't reach Tigo":** Tigo's servers often fail for a minute; the
  add-on tries again after 1, 2, 5 and then 10 minutes, and the history
  carries on where it stopped. A past day it fails on 3 times is left out
  until the add-on next starts.
- **Slow after an update:** what's been worked out is kept over a restart, but an
  update that changes how it's worked out does it all again, which can take a
  few minutes. The page says how far it's got.
- **A damaged history** (a failing SD card, say) is kept as
  `tigo.db.damaged` and read from Tigo again.
- **No performance or forecast:** the weather is off, it's still learning
  which way your panels face (set it in **Settings › Which way they face** to
  skip the wait), or Open-Meteo can't be reached (**Diagnostics › Health**
  says so; it's tried again every half hour).
- **A panel shows —:** Tigo hasn't sent a reading for it yet (e.g. before
  sunrise).
- **Asking for help:** **Diagnostics › Debug** has the log level, recent log
  lines and a diagnostics bundle to download (your password is hidden).

## Thanks

The Tigo login is based on the Tigo integration for Home Assistant by
Martin Stoffel ([MartinStoffel/tigo](https://github.com/MartinStoffel/tigo),
MIT licence).
