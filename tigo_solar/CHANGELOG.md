# Changelog

## 0.8.4 — Shading: what a string or a panel can show

- **Improvement:** with one string or panel chosen on the **Shading** tab, the page says why it covers fewer
  days than **All panels**: only the days with each panel's own readings can be split up.

## 0.8.3 — Every month since the start, and quick after a restart

- **Fix:** days that Tigo has no figures of each panel for (it can keep them for a couple of months only) were
  left out of everything. The **Performance** tab uses the whole system's energy for those now, so it goes
  back to the first day.
- **Feature:** **Where it comes from** and **When it falls** on the **Shading** tab use the whole system's
  power against the weather for the days without each panel's readings, so they cover the whole year. That's
  coarser, and the page says so.
- **Improvement:** which way your strings face is learned from the system's power since the first day, not only
  the last weeks, so the performance is right sooner.
- **Improvement:** what's been worked out is kept over a restart, so the pages are there within seconds, not
  minutes. While it is working things out, the page says how far it's got.
- **Improvement:** days without each panel's energy are asked for once more, in case Tigo has it after all; and
  days it has no readings of each panel for are passed over quickly.

## 0.8.2 — The whole year's shade in hours, not days

- **Improvement:** each panel's past readings were read newest first, so the summer's shade came last, a day
  or more later. After the last two weeks, the sunniest day of each week or so is read first, all the way
  back, so the **Shading** tab and which way your strings face cover the whole year within a few hours.
- **Improvement:** the **Shading** tab says how far it's got, and about how long is left.
- **Fix:** on the **Performance** tab, **Lost to shade** took the months read so far (winter, with the most shade)
  as the same for the whole year. It's only for the months read so far now, and says how many.
- **Fix:** months whose shade isn't known yet showed all their losses as **Other**. They show as not split up yet.

## 0.8.1 — Your history from the start

- **Fix:** each panel's past readings might never be read from Tigo: the first ones tried were often at
  dawn or dusk, which Tigo has nothing for, and after three of those the add-on took it that Tigo doesn't
  keep any, again after each restart. It tries the brightest time of several days now, and again the
  next day if that fails.
- **Fix:** a past reading Tigo failed to send was left out for good. It's asked for again, and the days
  already read are looked through once for any that are missing.
- **Fix:** the **Panels** tab said **Not enough readings yet** with months of history. Until each panel's
  readings through the day are in, it goes by each day's energy, which Tigo has from the start; and dull
  winter days count too.
- **Improvement:** the **Panels** and **Shading** tabs say how many days have been read so far.

## 0.8.0 — How well your panels perform, where shade falls, and warnings

- **Feature:** a **Performance** tab: what the panels made as a share of what the
  weather allowed, month by month, day by day and year by year, with what was lost to
  shade, to a failing panel and to everything else. The days can be downloaded as a
  spreadsheet, and **Settings › What a kWh is worth** shows money too.
- **Feature:** a **Shading** tab: how much is lost to shade, on which panels, which part
  of the sky it comes from, and in which months and at what time of day.
- **Feature:** a **Panels** tab with each panel's health, and a warning in Home Assistant
  (and on your phone, if you choose it in **Settings › Warnings**) when a panel stops, goes
  weak or sends nothing, when a string or the whole system makes far less than it should,
  or when Tigo goes quiet in daylight. You're told again when it's over. Shade isn't taken
  for a fault. A message with each month's figures can be switched on.
- **Feature:** the next 7 days' forecast on the Overview, going by how your panels usually do.
- **Feature:** new sensors: each panel's health, a problem sensor, the performance, the
  share lost to shade, and the forecast for today and tomorrow.
- **Change:** the performance and the forecast need the weather, which is off until you turn
  it on (on the Overview or in Settings). It's read from Open-Meteo, which is sent your
  home's position to about a kilometre. Shading and the panel checks work without it.

## 0.7.3 — When the history or one of its days is damaged

- **Fix:** a damaged history file (a failing SD card, say) stopped the add-on starting at all. The damaged one
  is kept to one side as `tigo.db.damaged`, and the history is read from Tigo again.
- **Fix:** one past day that Tigo couldn't send held up all the days before it, and was asked for again every
  minute. After 3 tries it's left out until the add-on next starts, and today's readings carry on meanwhile.

## 0.7.2 — Back sooner after a restart

- **Fix:** after Home Assistant had restarted a few times, the add-on took up to a minute to reconnect
  each time. It's back within a few seconds again, however often that's happened.

## 0.7.1 — Drop-down lists in full

- **Fix:** drop-down lists of entities in Settings could be cut off at the bottom of
  their card. They open over the page now, upwards where there isn't room below.

## 0.7.0 — By the time of day: a month too, and zoom in 3D

- **Feature:** the time-of-day chart (now **By the time of day**) shows a
  **Month** as well as a **Year**: each day of the month across, every 15
  minutes up (a year: every 30). ‹ and › go a month or a year.
- **Feature:** zoom in on the **3D** chart: scroll, pinch, or the + and −
  buttons; shift-drag (or two fingers) moves it, and **Reset** puts it
  back as it was.

## 0.6.0 — Through the year: each day by the time of day

- **Feature:** a **Through the year** chart under **Production**: each day
  of the year across, the time of day up, and the average power in each
  half hour as the colour (**Heatmap**, hover for the values) or as the
  height of a surface you can turn by dragging (**3D**). Show what was
  **Made**, **Reclaimed**, or **Reclaimed %** (of what was made), for the
  panels chosen on the roof; ‹ and › change the year. Your east and west
  strings, sunrise and sunset through the seasons, and when the
  optimisers win most all show at a glance.

## 0.5.1 — Reclaimed as a percentage

- **Improvement:** wherever reclaimed is shown it now has its share of
  what was made, as a percentage: hovering over the chart (each minute,
  day or month), a point clicked on it, the banner's power and today's
  energy. (The totals under the chart and a highlighted time had it
  already.)

## 0.5.0 — Values on hover, and one scale for all the panels

- **Feature:** hover over the chart for the values there in a box by the
  pointer, as on the Sigenergy charger's charts: the time, what was made
  and reclaimed, and with **By panel** each panel's power (reclaimed in
  brackets) or energy, in its colour. A line and a dot mark the point.
- **Change:** the chart's scale is always the one for all the panels over
  the time shown, so choosing fewer panels shows them as less, not
  stretched to fill the chart.

## 0.4.1 — Each panel every minute, from its 15-minute readings

- **Fix:** a day with each panel's readings (every 15 minutes) was drawn
  at those 15 minutes, while the whole system is drawn every minute, so
  choosing some panels or all of them changed the shape a lot. Each panel
  is now drawn every minute: the system's power then, shared out by the
  panels' readings (going smoothly from one reading to the next), so the
  panels always add up to the system and the shape is the same, just
  smaller. Reclaimed power the same way.

## 0.4.0 — Each panel through every past day, from Tigo

- **Feature:** Tigo keeps each panel's power and reclaimed power every 15
  minutes (the time slider in the Tigo app), so once the rest of the
  history is read, the add-on reads them back for every earlier day,
  newest first, gently (about 70 requests a day of history). Past days
  then show each panel's own power and reclaimed power through the day,
  not an estimate; so does any time the add-on was stopped. The first few
  answers are checked against the system's power before the rest are
  trusted; if they don't add up, it stops and those days stay estimated.
- **Improvement:** **History** shows how far back each panel's power has
  been read, and whether it's still reading.

## 0.3.3 — Some panels chosen look like the whole system

- **Fix:** on a day's chart, with some panels chosen (not all), the
  estimated power was drawn every 5 minutes, while the whole system is
  drawn every minute, so the two looked quite different (smoothed peaks
  and dips, and a different end of the day). Each panel's estimate is now
  every minute too, so the shape is the same, just smaller.

## 0.3.2 — Choose a string's panels in one click

- **Feature:** under the roof, next to **All panels** and **None**, a
  button for each string (**String A**, **String B**…) chooses just that
  string's panels, with a swatch of its colour on the charts. The button
  for what's chosen is highlighted.

## 0.3.1 — The whole day by panel, and the chart's colours after a restart

- **Fix:** **By panel** on a day's chart showed only the time since the
  add-on started recording each panel (e.g. from 9am after a restart).
  Before that, and in any gap while the add-on was stopped, each panel is
  now estimated from the system's power, as on earlier days, and the note
  under the chart says the day is partly estimated.
- **Fix:** the chart was grey after the add-on restarted, until you
  switched to **Reclaimed** and back: it was drawn before the add-on had
  read your panels from Tigo. It's drawn again in their colours as soon as
  they come.

## 0.3.0 — Highlight a time on the chart, and reclaimed on the roof

- **Feature:** drag across the chart to highlight a time (part of a day,
  or a run of days or months). Under the chart: what was made and
  reclaimed over it, the peak and average power (or the average a day or
  month), and each panel's energy, share, reclaimed energy and peak. The
  roof colours each panel by its energy over that time. A click still
  picks a single point.
- **Feature:** each panel on the roof shows its reclaimed power in
  brackets under its number (or its reclaimed energy, for a point or a
  time picked on a day's chart). Not shown with **Energy**: Tigo keeps
  each panel's reclaimed energy only through the day.
- **Improvement:** small amounts of energy are shown in Wh, not as
  0.00 kWh.

## 0.2.1 — Each panel outlined in its chart colour

- **Improvement:** each panel on the roof is outlined in its colour on the
  charts, so you can tell which is which. The chart colours are now blues,
  purples and pinks (a hue per string, lighter along it), not the greens
  and yellows a panel is filled with for its power or energy.
- **Change:** chosen panels are no longer outlined in blue: the ones left
  out are faded instead.

## 0.2.0 — Each panel stacked on the charts, and each panel at any point

- **Fix:** with a panel left out, a day's chart was empty for every day
  before the add-on started (Tigo keeps only each panel's latest reading).
  Those days now estimate each panel's power from the system's power by
  the minute and the panel's share of the day's energy, and say so.
- **Feature:** the charts stack each panel in its own colour (a colour per
  string), by day, week, month and year (**By panel**); **Reclaimed**
  shows what the panels made on their own and what the optimisers
  reclaimed, as before.
- **Feature:** click a point on the chart to see each panel's power and
  reclaimed power at that time (or its energy that day or month), with the
  total; the roof shows each panel then too. **Show this day** opens a
  week's or month's day.
- **Docs:** both.

## 0.1.0 — First version

- **Feature:** reads your Tigo system from the Tigo portal with your login
  (the free plan is enough): each panel's power, reclaimed power and
  energy, and the system's power by the minute and energy by the day,
  every 5 minutes (every minute on the premium plan), and all your history
  from the day the system started, in the background.
- **Feature:** a view of your roof from Tigo's layout, coloured by each
  panel's power now or its energy over the chart's time. Click panels to
  choose which are in the charts; drag them to where they really are.
- **Feature:** production charts by day (power), week, month and year
  (energy), split into what the panels made on their own and what the
  optimisers reclaimed, for the whole system or the panels you choose.
- **Feature:** Home Assistant sensors for the system (power, reclaimed
  power, energy today, this month, this year and ever, reclaimed energy
  today) and each panel (power, reclaimed power, energy today).
