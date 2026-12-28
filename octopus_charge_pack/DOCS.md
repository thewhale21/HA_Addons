# Octopus Charge Pack

A working add-on to build a new one from. It has a web page in the Home
Assistant sidebar, a live link to Home Assistant, its own sensors, saved
settings and diagnostics, so a new add-on only needs its own work adding.

## Using it

See the README (the add-on's **Info** tab) for setting it up, its options
and its sensors. In short: enter your Octopus API key on the
**Configuration** tab and start it.

1. **Overview** shows its status and what it's doing now, a **Power flow**
   card (solar, the grid, your home and the battery around the inverter,
   from the battery's live readings, with the readings beside it), a timeline of
   today and tomorrow (charges and discharges, idle time, completed ones
   ticked), then the next discharge (with its local date, start and end as
   the date and time sensors give them) and next charge, each with its own
   planned dispatches.
2. **History** has a chart of the last 7 days (kWh discharged to the left,
   charged to the right; click a day to show its sessions) and the
   completed sessions of the last 30 days (with
   totals, and with your home battery's SoC sensor picked on the Settings
   tab, its SoC from the start to the end of each and whether it really
   charged or discharged) and the plan's changes of the last 7.
3. **Settings** has the device and read interval (both drop-downs, applied
   at once), your home battery's SoC sensor and the calendar switch.
4. **Diagnostics** has its health, the sensors it posts, the log
   and a diagnostics bundle (the API key is always hidden).

## How it works

- `src/octopus.py`: the Octopus GraphQL API. A Kraken token from the API key
  (renewed every 45 minutes, and at once if Octopus says it's expired), then
  `flexPlannedDispatches(deviceId)`. The account's devices
  (`viewer.accounts`, then `devices(accountNumber)`) are read at start and
  every 6 hours, for the Settings tab's drop-down.
- `src/app_settings.py`: the settings made on the page (device, read
  interval, log level), kept in `/data/settings.json`. A change wakes the
  reader at once. Pre-0.3.0 `device_id` / `poll_seconds` options are copied
  over once, then dropped from the add-on's options (through the
  Supervisor), so it stops warning that they aren't in the schema.
- `src/reader.py`: at the read interval, reads the dispatches and works out
  the sensors' values. The last discharge start time is kept in
  `/data/state.json`, as the template sensor kept its state (and the
  last charge start time, the same way).
- Completed sessions: Octopus changes its planned dispatches a lot, but one
  that actually happens stays in the list until its end time. So each
  dispatch that has started is followed (by its start: one whose end moves
  later is the same session), and once its end has passed it counts as
  completed if it was still listed within two reads (and a minute) of that
  end. One taken off the plan earlier didn't happen. Completed sessions are
  kept by the half hour, as Octopus plans, bills and credits them: a charge
  from 04:00 to 05:30 is three sessions, each with its share of the energy
  (by time). The parts of a half hour Octopus split up (e.g. 05:00–05:01,
  05:01–05:19 and 05:19–05:30) are one session; where it re-planned the rest
  of a session as a new dispatch (they overlap), the later one counts for the
  time they share. Kept in
  `/data/state.json` for 30 days; one ending while the add-on is stopped
  isn't counted.
- Plan changes: each read is compared with the last (dispatches matched by
  their start): one that's new, gone or has another end or energy is a
  change. One that has ended dropping off isn't, nor are idle ones (0 kWh).
  Logged at Debug (Diagnostics › Debug › Log level), and kept for 7 days in
  the diagnostics bundle.
- `src/calendar_sync.py`: the calendars. The first time, it makes two Local
  Calendars, Octopus Charge Pack Charge (`calendar.octopus_charge_pack_charge`)
  and Octopus Charge Pack Discharge (`calendar.octopus_charge_pack_discharge`),
  then after each read adds the charges (or discharges) still to come and
  removes any of its own that Octopus dropped before they started (ones that
  have started stay, as a history; one planned again while it's under way
  stays one event, with its end put right). Idle dispatches aren't added; events it
  didn't add are never touched. Checked against the calendars when the plan
  changes, and every 10 minutes.
- `src/soc_check.py`: with a SoC sensor picked, each completed session's
  SoC at its start and end is read back from Home Assistant's history
  (`history/history_during_period`). A discharge that took it down by 2% or
  more counts as discharged, a charge that took it up as charged; no
  readings then: "No SoC reading". Checked once per session (when it
  completes, and for earlier ones when the sensor is picked, as far back as
  HA keeps history: 10 days by default) and kept with it.
- `src/dispatches.py`: the logic of the old template sensors, with no I/O:
  the next charge (energyAddedKwh < 0) and discharge (> 0) that hasn't
  ended, and each one's local date and times.
- `src/ha_entities.py`: the sensors, posted through the Supervisor. If a
  read fails they keep their last values (so a short Octopus outage doesn't
  change Predbat's plan), and the status sensor says what went wrong.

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
3. Commit, tag it `octopus_charge_pack-X.Y.Z` (the add-on's folder name and
   the version, as other add-ons share this repository), and push the
   branch and the tag. The Builder workflow builds and publishes the image;
   Home Assistant then offers the update.
