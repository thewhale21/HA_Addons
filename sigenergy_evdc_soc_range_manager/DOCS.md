# SigEnergy DC Charger

Keeps your car's state of charge (SoC) between a low and a high limit while
a Sigenergy DC charger (EVDC) is in V2X mode. It does this by pressing the
charger's **Start** and **Stop** buttons. On its page the limits are called
**Keep at least** (the low limit) and **Maximum charge** (the high limit). Once the charger is started,
Sigenergy decides whether the car charges or discharges; this add-on only
decides when it may run.

## What it does

It only acts while the car is plugged in, the V2X mode entity says V2X (or
is on) and the car's SoC is known. Then, in this order:

| | When | It |
| --- | --- | --- |
| 1 | The house needs power (home battery discharging, or importing from the grid while the home battery isn't charging and no charge signal is on) and the car is above the low limit | starts the charger, so the car can discharge |
| 2 | There's spare power (exporting, or a charge signal such as Predbat charging) and the car is below the high limit | starts the charger, so the car can charge |
| 3 | The car is at or above the high limit and has been charging for a minute, or isn't discharging and the house doesn't need power | stops the charger |
| 4 | The car is at or below the low limit and is discharging (and no charge signal is on) | stops the charger |
| 5 | The car is between the limits | starts the charger |

So between the limits the charger always runs. At the high limit it only
runs to discharge, and at the low limit only to charge.

If the car charges at or above the high limit for a minute, it's stopped
whatever the grid is doing: the import that charging causes doesn't count
as the house needing power. (A minute, so a moment's "Charging" as the
charger starts isn't stopped.) It then isn't started for the house above
the high limit again until the house has stopped needing power (e.g. it's
exporting) and needs it again, or the **house retry wait** (30 minutes) is
over. So if your system swings between importing and exporting, each new
spell of importing can still start the car to discharge, but one long spell
doesn't start, charge and stop it every few minutes.

If the charger doesn't respond to 3 presses of the same button in a row
(e.g. the car won't start), it's only pressed every 15 minutes until it
does, and it's noted under **Problems** in the history.

At 100% the charger can't start a charge or a discharge, so it isn't
started: the Overview says **Car full**, and it carries on once the SoC
drops. The charger may stop reporting the SoC while it's stopped; if so,
it's tried once an hour, without a notification, in case it has dropped.

**Settings › When the car's full** can bring it down for you: in V2X mode
only, with the car at 100%, it runs something of yours, such as the button
or switch that starts preconditioning the car. A button is pressed, a
switch, helper or climate turned on, a script or scene run, an automation
triggered. By default only once the charger would have been started for a
minute (the house needs power, say); turn off **Only when it's needed** to
run it whenever the car's full. It's run again every 30 minutes while the
car's still at 100%, up to 6 times (0: just once). **Then, once it's below
100%** ends it: a switch, helper or climate is turned off, anything else is
run. It isn't if the car's been unplugged or isn't in V2X mode. If the
charger isn't reporting the SoC, it's tried 10 minutes after each run rather
than once an hour. Both are in the history; Watch only just notes them.

After the charger stops, for whatever reason, it isn't started again for
the **restart wait** (3 minutes). Some cars stop discharging now and then;
this stops the add-on restarting it over and over. While it waits, the
status shows "Reconnecting car in … s" if it will start again once the wait
is over. It also never presses the same button again within a minute (the other
button goes straight away, e.g. Stop at the low limit just after a Start).

**If the charger's sensor goes unavailable** (e.g. the Sigenergy integration
restarting) that isn't taken as the car being unplugged: the status says "No
reading from the charger", nothing's pressed, a pause goes on, and Predbat keeps
seeing the virtual battery as it was for up to 5 minutes. After that it isn't
offered until the sensor's back.

**Pause with the power limits** (Settings › Timing and levels, off by
default): instead of pressing Stop, it sets the charger's charging and
discharging power limits (`number.sigen_inverter_dc_charger_max_charging_power_limit`
and `..._max_discharging_power_limit`, picked on the Settings tab) to 0 kW,
and to resume it puts them back to what they were (the **Rate** under
Battery rates, if that isn't known), so
there's no restart wait and no reconnecting: it resumes as soon as it's
wanted (after the minute between presses). The history shows "Paused" and
"Resumed". If the car's unplugged or the charger stops while it's paused,
the limits go back at once and the restart wait applies as before; they also
go back when the add-on stops. If the car keeps charging or discharging (over
0.3 kW) for the **pause check** time (60 s) with its limits at 0, it presses
Stop instead and tells you. It uses Stop until the charger has stopped (or
the car's unplugged); the next time it stops the charger it tries pausing
again, and the warning goes once a pause works. Watch only
doesn't touch the limits. A pause also ends, with the limits put back, if the
charger's V2X mode is turned off (left to you); turning the setting off or
clearing a limit entity while paused presses Stop, then puts the limits back.

**Use the top rate when the home battery is nearly full or empty** (Settings ›
Battery rates, off by default): the same two power limits are raised to the
**Top rate** (12.5 kW). The charging one while the home battery is at
**Nearly full** (95%, the same setting the battery rate sensors use) or above,
as it needs little of the power itself; the discharging one while it's at
**empty** (0%), as the car then has the house to itself. Set empty to your
reserve if the battery never goes below one. Each goes back to what it was as
soon as the home battery is below nearly full (or above empty), the car's unplugged, the mode isn't V2X
or Solar Surplus any more, or the add-on stops. They're limits: the inverter
still decides how much flows. It only ever raises: a limit already at the top
rate or above, or at 0, is left alone. If something else changes a limit while
it's raised, that's kept, and it isn't raised again until the next time the
battery's nearly full (or empty). Works with Pause with the power limits (a pause is
still 0 kW). Watch only doesn't touch the limits. The battery rate sensors
aren't changed by it.

It looks whenever one of your entities changes, and every few seconds anyway.

### Compared with the "V2X SOC Range Manager" automation

The rules are the automation's, in its order, with the same thresholds.
The differences:

- It doesn't press Start while the charger is already running, or Stop
  while it's already stopped (the automation's rules 2 and 3 can; the
  press does nothing).
- If the charge signal (e.g. Predbat) is unavailable, the low-limit stop
  still happens (the automation's needs it to be "off").
- A charger alarm leaves the charger alone, and the limits stay between
  20% and 99%.
- It checks every few seconds as well as on changes, so it can act a
  little sooner than the automation's triggers would.

## Getting started

1. Install the add-on and start it, then open it from the sidebar. A
   **Getting started** card at the top of the Overview takes you through the
   rest: the charger found (from the Sigenergy integration), the car's battery
   size, then **Watch only** off. A new install starts in Watch only: it shows
   what it would do, but presses nothing until you turn it off (Settings ›
   Watch only and notifications). The card goes once it's all done, or with
   **Hide**.
2. **Settings** shows the entities it uses. They start as the Sigenergy
   integration's own, so most need no change. The ones it set up itself
   are hidden while they're working (any with a problem stay shown);
   turn on **Show the ones set up automatically** to see or change them.
3. The first time it connects to Home Assistant it makes helpers for
   anything left empty (**Settings › Devices & services › Helpers**):
   - **SigEnergy DC Charger High Limit** and **SigEnergy DC Charger Low Limit**
     (`input_number.sigen_dc_charger_high_limit` / `..._low_limit`, %).
     If you already have `input_number.v2x_cut_off_threshold_high` and
     `input_number.v2x_cut_off_threshold`, they start at the same values.
   - **SigEnergy DC Charger Vehicle Battery Capacity**
     (`input_number.sigen_dc_charger_vehicle_battery_capacity`, kWh), for the energy sensors. It
     starts at your `input_number.vehicle_max_capacity` if you have one,
     otherwise 0 (set it to see the energy sensors).
   - **SigEnergy DC Charger Charging Mode** (`input_select.sigen_dc_charger_charging_mode`:
     V2X, Solar Surplus, Fast Charging), unless you already have it (e.g. in
     your YAML), or the charger's real mode is there from the
     [mySigen integration](https://github.com/TypQxQ/Sigenergy-Local-Modbus-mySigen)
     (below). It only manages the charger in V2X.

   **The mySigen integration's charging mode:** with it installed, its **DC
   charging mode (mySigen)** select (`select.…_dc_charging_mode_mysigen`; it's
   disabled until you turn it on), or else its **Current DC charging mode
   (mySigen)** sensor, is found and used for the charging mode, in place of the
   add-on's helper (an empty picker, or the add-on's own helper, is moved to it
   when the add-on connects to Home Assistant; one you picked yourself is left).
   Its modes are read as the add-on's own: *Charge and let the car supply power
   (V2X)* as V2X, *Charge on solar surplus only* as Solar Surplus and *Charge
   now at full power* as Fast Charging, so the `<mode>` binary sensors below
   keep their names. These are in **Settings › Advanced › Charging mode names**:
   a row for each state of the charging mode entity and the name it's read as
   (V2X, Solar Surplus or Fast Charging). If mySigen renames a mode, it shows
   there in amber (not named: read as it is); add a row for it with the name it
   had, and the charger is managed and its sensors kept as before. **Back to the
   defaults** puts mySigen's three back. The add-on's old helper isn't used then, and can be
   deleted. **Mode** on the Overview opens the mySigen select, to change the
   charger's real mode.

   The two limits are the add-on's own helpers, so you can change them
   anywhere in Home Assistant (a dashboard, an automation). It checks for
   them each time it connects, and if one is deleted it's made again within
   a few seconds (at your
   `v2x_cut_off_threshold` helpers' values, if you have them). If one with
   the add-on's name is defined in YAML, it's used, and the Overview says to
   remove it from your YAML and restart Home Assistant, so the add-on can
   make it as its own.

   You can point any of these at a helper you already have instead; the
   add-on then leaves it alone.

   Before 0.23.0 they were called **EVDC SoC High Limit**, **EVDC SoC Low
   Limit** and **EVDC Vehicle Battery Capacity**. If one of those is picked,
   it's moved to the new name at its value, and the old helper is removed
   (unless it's from YAML). Update any dashboard or automation that used the
   old entity IDs.
4. Optional: a **charge signal**, e.g. `binary_sensor.predbat_charging`.
   While it's on, the car is charged if there's room, and isn't stopped at
   the low limit.
5. If you've been doing this with an automation, turn **Watch only** on
   (Settings) at first: the add-on logs what it would do without pressing
   anything, so you can compare. Then turn your automation off and Watch
   only off.

The **Overview** opens with **Right now**: what it's doing and why (the ring's
colour shows it: green charging, blue discharging, grey idle, red for a problem), the
car's SoC against the limits (set on the Schedule tab) and Start or Stop under it
(only the one that applies).
Below are the power flow (a still line or device is faded; grid and
battery show one value with an arrow for which way), the virtual battery
(the details of it under **Details**), the
car's SoC over time (drag across it or scroll over it to zoom in; double-click
to go back; on a phone, tap for the reading, move a finger across it to go
back or forward, pinch to zoom, double tap to go back; zoomed, it can go
anywhere in the last 48 hours, whatever period is picked; the key lists only what's drawn) and
**What it did and why**: the latest 3 things it did, with **All history** for the
rest on the Schedule tab. Power is shown in kW to 1 decimal, "—" only when unknown. Each tab has a banner like this at the top;
Settings › **Appearance** switches them to plain cards (**Basic**), and has **Light or dark**: **Auto** (Home Assistant's theme, or the device's when opened on its own, the default), **Light**, **Dark** or **Sunset** (light by day, dark after sunset, from Home Assistant's sun; opened on its own, as Auto), saved in each browser; with Sunset, **Day and night touches** (on): a sun on the banner by day, a moon and stars at night, and the seasonal scene's sky to match.
Settings › **Seasonal look** (on) gives every tab's banner a theme for each
month (New Year, Valentine's Day, Spring, Easter, Bluebells, Midsummer, Summer
holidays, Shooting stars, Harvest, Halloween, Bonfire Night, Christmas), with
a chip in the title bar (it opens the setting) and lights under it for some.
Two extras, each with its own switch: a picture on each card's top edge (at Christmas, a garland of coloured
lights with a wreath in the middle) and a scene at the bottom of the page.
Click the seasonal icon on a banner for a little animation, and click it 5 times
quickly for a bigger one: New Year fireworks (and midnight over a city, with the year in lights), Valentine's hearts
(and an arrow), Spring petals on the wind (and a meadow in flower), an Easter egg hatching
(and a rabbit leaving a row of them), a Bluebells bee (and a bluebell wood), a Midsummer
butterfly (and a sunrise full of them), a crab on a Summer holidays beach (and a great wave),
shooting stars (and a constellation), Harvest apples and leaves (and a whirlwind under the
harvest moon), a Halloween ghost and bats (and a haunted house), Bonfire Night rockets and
Catherine wheels (and the bonfire), and Santa's sleigh dropping presents (and a Christmas
tree). Some dim the page while they play; the page can still be used meanwhile. With reduced motion on the device, the icon just nods. Each one's month
can be changed, or turned Off; **Preview** shows one now in
this browser. Saved with the add-on, so every browser shows the same. Static
pictures, nothing moves. A banner showing an alarm keeps its red; with Basic
only the chip shows.

The **Power** card's diagram shows where the power is going: solar,
the grid, the home battery, the house and the car, with dots moving along
each flow (faster for more power). As in the Power Flow Card Plus, the
grid shows ← sent to the grid and → taken from it (with the grid's phase A
voltage above its icon, e.g. 241 V), the home battery ↓ in
and ↑ out, and the car (above the house) ↓ discharging into the house and
↑ charging. Solar is shared out to the house
first, then the home battery, then the grid; the car hangs off the house.
The car is only drawn while it's plugged into the EVDC: unplugged, it's left
off the diagram (on the page and the dashboard card).

Click a circle, or the reading above its icon (the grid voltage, the home
battery's or the car's SoC), to open that entity in Home Assistant: its
more-info dialog, with its history. The same works on the dashboard card. It
opens the sensor the diagram is drawn from (the card's own one when picked
under Settings › Power flow card). Opened on its own (outside Home Assistant's
sidebar), the add-on's page opens the entity's history page instead.
**Mode** beside the status opens the charging mode entity the same way, so
you can change the mode there (V2X, Solar Surplus, Fast Charging).
The house's use comes from `sensor.sigen_plant_consumed_power` (or is
worked out from the others if that isn't set).

**Quick hold** (in the Schedule tab's **Limits now** banner) holds the car for a while, from now:
**No discharging** puts the low limit at its SoC now, **Discharge only**
puts the high limit at its SoC now (so it can discharge, down to the low
limit, but isn't charged), **Hold here** keeps
it where it is, and **Keep at least** sets a low limit you choose, for 1
to 8 hours or until a time. Each is a one-off schedule entry, so it ends
by itself; the ✕ on its chip ends it early.

The **Car SoC** chart shows the last 1, 3, 6, 12, 24 or 48 hours: the SoC (with a
break while the car was unplugged, starting again at the first reading after
it's plugged in), the limits as dashed lines (with
scheduled changes), a strip along the bottom while the schedule had it
**charge only** (in the charging colour) or **discharge only** (in the
discharging colour), the background shaded for charging, discharging and
unplugged, and markers for starts, stops (hollow while watching only),
dropouts and starts or stops by something else. Hover over it for the
details.

The limits always stay between **20% and 99%**, whatever the helpers, the
schedule or a hold say.

The **virtual battery** is the car between its limits seen as one
battery, the way Predbat sees it through the available energy, window and
battery rate sensors: how full it is, kWh stored of the window, what it's
doing now and roughly when it'll be full or empty at that rate, its
maximum rate, today's kWh in and out, and the car's capacity and health. **Start charger** and
**Stop charger** press the buttons by hand.

## Settings

The Settings tab is two lists. **Everyday**: Watch only and notifications,
Timing and levels, Battery rates and Appearance. **Advanced** (folded; click
it to open, and search opens it for you): your Home Assistant entities, the
charger's states, the power flow card's devices, the statistics settings and
the seasonal look. A problem on **Diagnostics › Health** with a fix has a
button next to it that opens the setting (e.g. **Turn it off** for Watch
only, **Pause settings** after a pause didn't work). With your device's
**Reduce motion** on, nothing pulses or slides and the power flow diagram's
moving dots are hidden. On a phone (up to 640 px wide) the tabs are in a bar
along the bottom.

| Setting | Default | What it does |
| --- | --- | --- |
| Restart wait | 180 s | After the charger stops, how long before it may be started again |
| House needs power: battery | 0.1 kW | Home battery discharging faster than this |
| House needs power: grid | 0.1 kW | Importing more than this |
| Spare power: export | 0.5 kW | Exporting more than this… |
| Margin | 0% | Starts need the SoC this far inside the limits (stops are at the limits). 1 or 2 stops it bouncing at a limit |
| Charging above the maximum | 60 s | Charging at or above the maximum charge this long: stopped |
| House retry wait | 1800 s | After that, the longest before it's started for the house above the maximum charge again (sooner once the house stops needing power and needs it again) |
| Between button presses | 60 s | At least this long before pressing the same button again |
| Pause with the power limits | off | Stop by setting the charger's power limits to 0, resume by putting them back to what they were (see above) |
| Pause check | 60 s | Paused but still charging or discharging this long: Stop is pressed instead |
| Use the top rate when the home battery is nearly full or empty | off | Raise the charger's power limits to the top rate (see above) |
| Home battery empty at | 0% | Discharging is raised at or below this. Charging is raised at **Nearly full** (Battery rates, 95%) or above |
| Watch only | off (on for a new install) | Decide and log, but don't press anything |
| Notify service | none | e.g. `notify.mobile_app_your_phone`, suggested from Home Assistant's notify services as you type; **Test** sends one |
| What to send | Everything | **Everything** (each start and stop too), **Warnings and errors** (the dropout alert, charger alarms and warnings or errors in the add-on's log), **Errors only** (charger alarms and errors in the log) or **None**. Log problems a few seconds apart come in one notification, the same one at most once an hour, with anything like a password or token hidden |
| Battery rates | 8 and 12.5 kW, 95% | See [Battery rates](#battery-rates) |

**Advanced** has the words the charger uses for its running states (which
mean plugged in, running, charging and discharging), the V2X mode states, and
the EMS modes in which exporting isn't spare power (Command Discharging). Only
change these if your set-up reports different words: if the Sigenergy
integration renames a running state, add the new word to each list the old one
was in. **Charging** (default `Charging`) is what tells charging apart from just
running (preparing): it drives the "Charging" status, the stop for charging
above the high limit, the "<mode> Charging" sensors and the charge colour on
the SoC chart.

Power sensors can be in W or kW.

## Its own entities

Before 0.40.0 these were named `sensor.evdc_soc_range_...` (and **EVDC SoC
Range ...**). The helpers were renamed in 0.41.0 (below).

| Entity | |
| --- | --- |
| `sensor.sigen_dc_charger_status` | What it's doing, with the reason as an attribute |
| `sensor.sigen_dc_charger_last_action` | Started, Stopped, Would start (watch only) or Failed to…, with when, why and the SoC |
| `sensor.sigen_dc_charger_vehicle_soc` | The car's last known SoC (kept while the charger reports 0 or nothing, and after a restart) |
| `binary_sensor.sigen_dc_charger_plugged_in` | Car plugged in |
| `binary_sensor.sigen_dc_charger_charger_running` | Charger running (charging, discharging or preparing) |
| `binary_sensor.sigen_dc_charger_<mode>_plugged_in` | One for each charging mode (e.g. `..._v2x_plugged_in`, `..._solar_surplus_plugged_in`, `..._fast_charging_plugged_in`): on while the car's plugged in with that mode selected |
| `binary_sensor.sigen_dc_charger_<mode>_charging` | One for each charging mode (e.g. `..._fast_charging_charging`): on while the car's charging (not discharging) in that mode |

The `<mode>` sensors are made from the charging mode's options, so a mode
you add to it gets its two sensors, and one you take away goes unavailable.
| `sensor.sigen_dc_charger_virtual_battery_soc` | The virtual battery's SoC: how full the window between the limits is (%) |
| `sensor.sigen_dc_charger_virtual_battery_usable_energy` | Its usable energy: kWh the car can give before the low limit |
| `sensor.sigen_dc_charger_virtual_battery_max_energy` | Its size: kWh between the low and high limits |
| `sensor.sigen_dc_charger_virtual_battery_time_to_full` | While charging: minutes until the car reaches the high limit, at the rate it's charging now. Unknown while it isn't charging |
| `sensor.sigen_dc_charger_virtual_battery_time_to_empty` | While discharging: minutes until the car reaches the low limit, at the rate it's discharging now. Unknown while it isn't discharging |
| `sensor.sigen_dc_charger_combined_battery_soc` | The virtual battery and the home battery together: how full the two are (%), weighted by their size, with the kWh in each as attributes |
| `sensor.sigen_dc_charger_battery_rate` | The plant's charge/discharge rate with the car plugged in (kW) |
| `sensor.sigen_dc_charger_battery_rate_car` | The car's share of it (kW) |
| `sensor.sigen_dc_charger_battery_rate_house` | The home battery's share of it (kW) |
| `sensor.sigen_dc_charger_presses_today` | Button presses today |
| `sensor.sigen_dc_charger_solar_power` | The solar power (kW): your Statistics sensors › Solar power ones added together (the ones that report). Each one's kW by name (`strings`) and how many report (`reporting`) as attributes. Kept in the long-term statistics, so it works in history graphs, statistics cards and a Riemann sum (integral) helper for kWh |
| `sensor.sigen_dc_charger_power_flow` | The house's use (kW), with each reading, the kW along each line and the entity behind each reading (`entities`) as attributes, for the power flow card (below) |

The time to full and to empty (on the Overview too, with the time of day it
comes to) are to the limits in force now, not to 100% or 0%. The rate is
averaged over about a minute, as it moves all the time while the car follows
the house, and a limit the schedule changes later isn't allowed for. They
need the charger power sensor and the car's battery capacity, and are unknown
when the virtual battery isn't in use (e.g. in Fast Charging mode).

The combined battery SoC adds the kWh in the virtual battery to the kWh in
the home battery (its SoC × **Home battery capacity**), over the two sizes:
e.g. the window 12.8 of 25.6 kWh and the home battery 80% of 10 kWh is
20.8 of 35.6 kWh, 58.4%. While the virtual battery isn't in use it's just
the home battery's SoC. It's unknown without the home battery's SoC and
capacity (Settings › Home battery).

The virtual battery sensors read 0.01 kWh (and 0%) when the car isn't
plugged in or isn't in V2X or Solar Surplus mode, as the V2X SoC template
sensors did; their attributes give the limits, the car's capacity and
whether it's in use. All of them show as unavailable while the add-on is
stopped.

### Battery rates

For Predbat or similar. With the car plugged in and in V2X or Solar
Surplus mode, the rate is the plant's available power, capped at
**Rate** (8 kW), or **Top rate** (12.5 kW) once the home battery is
**Nearly full** (95%). In Fast Charging it's the top rate; otherwise 0.

That's shared between the home battery and the car in proportion to their
sizes (the home battery's rated capacity, and the car's kWh between its
limits), the car up to **Rate** and the home battery up to 4.5 kW, and scaled
down together if that's more than the plant can do. Without the car it's
all the home battery's (up to 4.5 kW, or what you'd set before 0.74.3: it's
not on the Settings tab any more, as nothing here controls the home
battery). The plant entities default to Sigenergy's
(`sensor.sigen_plant_available_max_active_power`,
`sensor.sigen_plant_battery_state_of_charge`,
`sensor.sigen_inverter_rated_battery_capacity`).

## The power flow card

The Overview's power flow diagram (solar, the grid, the home battery, the
house and the car), as a card for any of your dashboards. Edit a
dashboard, **Add card**, and pick **SigEnergy DC Charger Power Flow**, or in YAML:

```yaml
type: custom:evdc-power-flow-card
title: Power  # optional
```

### Devices off the house

**Settings › Advanced › Devices and sensors** adds things with their own power sensor,
e.g. a car charger (a Hypervolt, say) or a heat pump: each is drawn as a
circle coming off the house, in its own colour, and the house then shows
what's left ("4.2 kW of 12.6 kW"); turn **Take them off the house** off to
show its whole use instead. It starts with a **Car charger**
and a **Heat pump**; **+ Add a device** adds more (up to 6), and × removes
one. For each:

- **Name** and **icon** (car, heat pump, plug, electric, hot water).
- **Power**: its sensor, W or kW. Without one it isn't drawn.
- **Plugged in** (optional): only drawn while this is on (on, home,
  connected, plugged in, charging, or a number above 0), e.g. your
  charger's plugged-in sensor. Without one it's drawn whenever it has a
  reading.

The car on the DC charger is always first in that column, in blue, with
its SoC and whether it's charging or discharging into the house.

### Solar power

**Settings › Statistics sensors › Solar power** is one list used for everything: the
statistics (the losses), the power flow's solar circle and
`sensor.sigen_dc_charger_solar_power`.

- **One sensor** for the whole array (to start with, the Sigenergy plant's PV
  power), W or kW.
- **+ Add a solar sensor** for more, up to 4, e.g. each string (MPPT) when the
  inverter's own total drops out while its strings still report. Each one gets
  a name (up to 16 letters), and **×** removes it. They're added together:
  the ones that report, the total shown at the top right.
- **Show each one on the power flow** (with 2 or more): each one's name and
  power to the left of the solar circle, on the Overview and the dashboard card,
  e.g. **East 2.1 kW** (click one to open its sensor). Off: just the total.
- **Clicking the total** (the solar circle, or "Together" here) opens
  `sensor.sigen_dc_charger_solar_power` with 2 or more, or your one sensor.

Upgrading from 0.67.0-0.69.x: if you'd picked solar strings, they become the
list (in the same order, with their names), replacing the total they were
added up instead of.

### Grid voltage

The grid circle shows the grid's phase A voltage above its icon (e.g.
241 V). It starts with the Sigenergy inverter's
`sensor.sigen_inverter_phase_a_voltage`; **Settings › Power flow card ›
Grid voltage (phase A)** picks another sensor, or **None** to leave it off.
Without a reading it isn't shown.

The same card can point the drawing at other sensors for the **grid**, the
**home battery**, the **house** (its whole use, your devices included) and
the **car** than the ones the add-on decides from (Home power, Statistics);
only the drawing changes. Solar always comes from **Statistics sensors › Solar
power** (above).

The add-on installs it itself each time it starts: it copies the card into
Home Assistant's `www` folder (so it has access to the config folder) and
adds `/local/evdc-power-flow-card.js` to the dashboards' resources.
**Diagnostics › Health** says whether that worked. Two things can need a
hand:

- If Home Assistant had no `www` folder yet, restart Home Assistant once
  so it serves it.
- If your dashboards are in YAML mode, add the resource yourself:
  `/local/evdc-power-flow-card.js` as a JavaScript module.

It draws `sensor.sigen_dc_charger_power_flow` (`entity:` picks another),
which the add-on posts as the readings change (about a second after your
sensors, at most once a second), so the card is as live as your Sigenergy
sensors are: if they only update every few seconds, so does the card.
That sensor has no state class, so it isn't kept in the long-term
statistics; to keep it out of the history altogether (it changes often),
exclude it in `recorder:`:

```yaml
recorder:
  exclude:
    entities:
      - sensor.sigen_dc_charger_power_flow
```

## Limit schedule

The **Schedule** tab sets the limits. **Limits now** at the top shows the
limits in force and where they come from. On a touch screen a tap on a day of
the week grid adds an entry there (an hour) and a tap on an entry opens it; there's
no dragging across to choose the times, or to resize an entry, so the page scrolls
(the grid's times are every 6 hours on a phone). **Default limits** below it (a
slider with a handle for each, or type the numbers) are
used whenever the schedule doesn't set a limit, and whenever nothing's
on; they're the limit helpers, so a dashboard or automation can change
them too. **Car battery capacity** beside them is the car's usable kWh for
the virtual battery sensors (the capacity helper picked on the Settings
tab). If the capacity comes from a sensor, or nothing's picked, entering a
value makes the **SigEnergy DC Charger Vehicle Battery Capacity** helper (or finds it) and
uses that instead. **Now** shows the limits in use and where each comes from.
On the page the high limit is called **Maximum charge** and the low limit
**Keep at least**.

Each change to the schedule (an entry added, saved, deleted or skipped, or
a hold ended) is saved straight away, and the message at the bottom has
**Undo** for 10 seconds (the ring counts down), which puts it back as it
was.

The schedule below changes the high and/or low limit for a while, every
week or once, or makes the charger work one way only. Each entry is one
of **Maximum charge**, **Keep at least**, **Both**, or:

- **Charge only**: the charger is only started when there's spare power to
  charge from (exporting, or a charge signal such as Predbat charging),
  never for the house or just for being between the limits, and it's
  stopped if the car discharges;
- **Discharge only**: only started when the house needs power, and stopped
  if the car charges for a minute (then not started for the house again
  until the house stops needing power and needs it again, or the house
  retry wait is over) or sits doing neither while the house doesn't need
  power.

Either way the limits still hold: it's stopped charging at the maximum
charge and discharging at the keep-at-least. A limit entry and a charge or
discharge only entry can overlap (e.g. keep at least 50% all day, and
charge only from 10:00 to 16:00): each does its part. Where charge only
and discharge only entries overlap, the one that started last wins.

The same start and end time (e.g. 00:00–00:00) is 24 hours.

Its week view shows today and the next 6 days, each in three lanes:
maximum charge entries on top, charge or discharge only in the middle (in
purple) and keep-at-least ones below:
click an entry to change, pause or delete it, drag either end of it to
change when it starts or ends (in half hours, saved straight away; an
every-week entry changes every week), or click or drag across a day (or
**+ Add**) to add one.

- Every week: e.g. Tue and Thu 23:00–08:00, high 50% (an entry can run
  past midnight).
- Once: e.g. tomorrow 06:00–10:00, low 95% (the car isn't discharged
  below 95% that morning). One-off entries are removed once they've
  finished.
- Skip once: an every-week entry can be left out for one day only (this
  Thursday, say), with **Skip next** (or **Skip this one** while it's on)
  in the list, **Skip** in the editor when you click that day's slot in the
  week view, or the ✕ on its chip on the Overview. The defaults are used
  instead for that one; it shows struck through in the week view, and
  **undo** in the list puts it back.

The defaults aren't changed by the schedule; while an
entry is on, its limits are used instead (the Car card says so). Where
entries overlap, the one that started last wins. If a scheduled limit
crosses the other one, the other moves out of its way (between two
entries, the one that started later stays) (a scheduled low of
95% with an default high of 80% makes the high 96%). The energy and rate
sensors use the scheduled limits too, so Predbat sees the change.

**History** (at the bottom of the Schedule tab) lists every start and
stop, what it would have done while Watch only was on, dropouts,
failures, and each time scheduled limits came on or went back to the
defaults, with the limits in use and the car's SoC at the time. When the
charger starts or stops without this add-on (another automation, the
Sigenergy app, Predbat or the charger itself) it says so: "Started
elsewhere" or "Stopped elsewhere". It keeps the last 500.

**Charger alarms.** When the charger's running state is an alarm
(`Alarm` or `Fault`: an error with the charger), the add-on leaves the charger alone
until it clears. The status and the health dot say so, the History notes
when it started and cleared, your notify service (if set, and What to send isn't None) is told, the
Car SoC chart shades it red, and `binary_sensor.sigen_dc_charger_charger_alarm`
turns on (and `binary_sensor.sigen_dc_charger_plugged_in` reads off). Which
states count is under Settings › Advanced.

## Statistics

The **Statistics** tab is about the car's battery. Until the capacity and the
round trip are known, **Still learning your car** at the top shows how far each
figure has got. Each card's explanation is under **How it's worked out**.

**Usable capacity.** Each charge or discharge that moves the SoC at least
10% gives an estimate: the kWh at the charger divided by the SoC moved.
It's measured between the moments the SoC ticks over, since it's only a
whole number. The figure shown is the median of the last 10, against your
battery capacity helper, and after 6 estimates over 2 months there's a
trend in kWh (and %) a year. It's a guess at degradation: the energy is
measured at the charger, so it includes the car's own charging losses,
and the car's SoC reading has its own quirks. Watch the trend rather than
any one figure. Fast charges from low to high give the best estimates.

**Battery size.** 100% of the battery itself: between the kWh it takes to
fill it (with the charging losses on top) and the kWh you get back out of
it, from the round trip below, taking the losses as about even each way.

**Round trip.** The kWh per 1% of SoC each way: say 0.60 kWh to put 1% in,
but only 0.54 kWh back for 1% out, a 90% round trip. Every charge and
discharge counts, short ones too (a discharge cut short by a dropout after
3%): the SoC moved and its kWh, measured between the SoC's tick-overs, are
added up over the latest sessions until there's at least 10% each way (up
to 60%, over the last 30 days). The last 30 days' losses are the kWh out of the car × (1 ÷ round trip
− 1). This covers the charger and the car; the inverter's own AC ↔ DC
loss is on top.

**Is it paying?** With your import and export rate sensors set (the
Octopus Energy integration's current rate sensors are picked up by
themselves), every kWh into the car is priced at the import rate when
you're importing, otherwise at the export rate you gave up; every kWh out
at the import rate it saves, or the export rate when exporting. Over 30
days it shows what charging cost, what discharging was worth, the margin
on each kWh out after the losses, the break-even price a kWh out must be
worth, and what the losses cost. The charger counts DC energy and sits on
the inverter's DC side with the solar and the home battery, so only the
energy that crossed between AC and DC has the **Inverter AC ↔ DC
efficiency** (96%, each way): charging from the grid, and discharging to
the house or the grid. Charging from solar or the home battery, and
discharging into the home battery, stay DC. The share is worked out every
few seconds from the inverter's AC power (or, without it, the grid import
and the home battery) and shown under Charging and Discharging. The round
trip itself is all DC (the charger's counters), with no conversion. Prices
are recorded from when they're set.

**Discharge dropouts.** Each time the car stops discharging by itself
(not a stop from here, and not unplugging) is logged on the Overview and
counted by day. **Dropout alert** (Settings) sends a notification after
so many in a day.

**Inverter losses.** Every few seconds it also compares the inverter's DC
side (solar in, home battery in or out, car in or out) with its AC side;
what goes in and doesn't come out is lost. The car is given its share of
that by its share of the DC flow at the time. Sessions with little solar
or home battery going at the same time ("clean" ones) give a straight
efficiency for charging (AC → car) and discharging (car → AC). If the
losses read large and negative, turn on **Flip the inverter's power**
(Settings): your inverter's power sensor reads the other way round.

It reads `sensor.sigen_inverter_dc_charger_total_charging_capacity` and
`..._total_discharging_capacity` (the car's energy),
`sensor.sigen_inverter_dc_charger_output_power`, `sensor.sigen_plant_pv_power`,
`sensor.sigen_inverter_active_power` and the home battery power. Change
any of them on the Settings tab. The first time it connects it reads the
last 30 days of these from Home Assistant's history for the sessions and
capacity estimates; the losses are recorded from then on.

| Entity | |
| --- | --- |
| `sensor.sigen_dc_charger_capacity_estimate` | The car's usable capacity estimate (kWh) |
| `sensor.sigen_dc_charger_battery_health` | ...as a % of the capacity helper |
| `sensor.sigen_dc_charger_charge_efficiency` | AC → car (%) |
| `sensor.sigen_dc_charger_discharge_efficiency` | Car → AC (%) |
| `sensor.sigen_dc_charger_conversion_loss_today` | The car's share of today's inverter loss (kWh) |
| `sensor.sigen_dc_charger_round_trip_efficiency` | kWh out per 1% ÷ kWh in per 1% (%) |
| `sensor.sigen_dc_charger_dropouts_today` | Times the car stopped discharging by itself today |

## Diagnostics

**Diagnostics › Health** shows the link to Home Assistant and anything
needing attention (also the coloured dot by the title). It also lists the
helpers in use (the limits, battery capacity and charging mode, and whether
each is the add-on's own or yours) and the add-on's own sensors. **Diagnostics ›
Debug** has the log level, recent log lines, a diagnostics bundle to
download and a restart button.

The log (Info level) explains each decision with what it was based on:

- Every start and stop, and each new decision when nothing's pressed (e.g.
  "Held at the high limit"), ends with what the add-on saw in brackets: the
  car's SoC and the direction it's going (e.g. `rising +4.0%/h`, worked out
  over the last 30 minutes), where it is against the limits, the charger's
  state, the home battery and grid power, export, the charge signal and the
  EMS mode.
- A start for the house says what showed the house needing power (the home
  battery discharging, or importing from the grid) and where the car is
  against both limits.
- Each change in the car's SoC is logged, e.g. `Car SoC 98% → 99% (rising
  +4.0%/h; charger charging)`.

## For developers

Started from the repository's add-on template. The decision is in
`src/controller.py` (no I/O, fully tested), the reading of Home Assistant
and the button presses in `src/manager.py`, the helpers in `src/helpers.py`
and the sensors in `src/ha_entities.py`. The dashboard card is
`src/static/evdc-power-flow-card.js`, installed by `src/card.py`. Tests: `python -m pytest tests/`.

The web page is kept by the browser but checked each time it's opened (an
ETag: unchanged, a short "not modified"). Open pages share one live update
(`src/event_hub.py`): what's changed is worked out once a second and the same
update sent to each.

To release a change: bump `version` in `config.yaml`, add a `CHANGELOG.md`
entry, commit, tag `sigenergy_evdc_soc_range_manager-X.Y.Z` and push the
branch and the tag.
