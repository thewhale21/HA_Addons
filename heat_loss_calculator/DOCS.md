# Heat Loss Calculator

Works out your home's heat loss from what your gas boiler actually uses:
how many watts it takes to keep your home each degree warmer than outside
(**W/K**), and so the heat loss at your **design temperatures** (kW), the
figure a heat pump survey quotes. Measured from your own home, it's a
check on the surveys, which work room by room from standard figures and
usually come out high.

## How it works

1. **Each day** (midnight to midnight) is read from Home Assistant's
   history once it's over, and **today so far** is read on every refresh
   (every 30 minutes):
   - **Gas:** each half hour's gas. Octopus Energy's accumulative
     consumption sensors list every half hour, which the add-on takes
     whenever it arrives (Octopus's data comes in batches, often hours
     later), and the *previous accumulative consumption* sensor fills in
     any half hours the current one missed. A day is used once all its
     half hours are in. With another gas sensor, the changes in its
     reading are used; it can start again at midnight (a drop is taken as
     a new day starting).
   - **Temperatures:** the day's average outside, inside and flow
     temperatures, each reading counting for as long as it held. **Inside**
     is your floors' thermostats averaged by floor area, so a bigger floor
     counts for more.
2. **Gas to heat:** each half hour's gas times the boiler's efficiency at
   that flow temperature. A condensing boiler is about 97% efficient at
   35 °C flow, falling to about 87% at 70 °C (its return water is warmer,
   so less of its exhaust condenses). Or set an efficiency you know.
3. **Other heating** (**Settings › Other heating**), e.g. air con units or
   electric heaters: the electricity each uses that day (from its energy
   sensor, kWh, which may start again at midnight) × its COP (the heat out
   for each kWh in: about 3 to 4 for air con heating, 1 for a plain
   electric heater) is added to the boiler's heat. Leave it out and the
   heat loss reads low.
4. **The fit:** a straight line through each day's heat against how much
   warmer it was inside than out (ΔT). Its slope ÷ 24 hours is the heat
   loss in W/K.
   **Today so far** joins the fit: its heat is scaled up to a whole day
   (the early hours are treated like the rest of the day) and it pulls on
   the line by the part of the day that has passed — half a day counts as
   half a day — so a cold morning starts helping straight away without a
   few hours counting as a whole day. It joins once at least 10% of the
   day has passed and its data is sound; its ΔT is the average over the
   part of the day read. A whole day replaces it once it's over.
5. **Hot water** (showers, taps) isn't heat for the house
   (**Settings › Hot water**):
   - **Leave it in** (the default, and best for most): it's about the same
     every day, so it doesn't change the heat loss (the slope), only where
     the line crosses ΔT 0, shown as *hot water and cooking*.
   - **When the heating's off** (on a combi, only if your thermostats
     follow the boiler closely): gas burnt in a half hour when
     none of your thermostats was calling for heat is hot water. Calling:
     its `hvac_action` is *heating*, or, for a thermostat without one (most
     don't have it), it's on heat and more than 0.3 °C under what it's set
     to. Showers while the heating's on can't be
     told apart; they're about the same every day, so they don't change
     the slope, only where the line crosses ΔT 0. If your thermostats
     report neither, it's left in.
     **Better with sensors that report your heating** (below): then it's known,
     not worked out.
   - **A set amount** a day (kWh of gas), e.g. about 1.5 kWh a shower.
6. **Design heat loss:** the heat loss × (design inside − design outside),
   e.g. × (21 − (−3)) = × 24 K.

**From one day:** until there are 5 days at different temperatures for
the line, the heat loss is an **estimate**: the heat over the ΔT of the
days there are (a line through 0, as if hot water and the free heat cancel
out). It's labelled as one, with ± once there are two days, and becomes
the full fit by itself.

**R²** (the Fit tile) is how closely the days sit on the line, from 0 (no
pattern) to 1 (every day exactly on it): over 0.85 the heat loss is well
measured. Days well off the line usually had something else going on
(other heat, away, a big change to the thermostats): leave them out on the
Days tab.

**±** is how sure the fit is (95%). It narrows with more days, and with
days at more different temperatures: a cold snap helps most.

Each day is read once and kept by the add-on (in its own storage), so it
isn't limited to the 10 days of history Home Assistant keeps by default;
today's totals are refreshed each time. The half hours of each day are
kept for 45 days (for the day chart), then just its totals.

## No smart meter: meter readings

Settings › Gas › **Meter readings I take**, then enter each reading on the
**Days** tab with when you read it (it starts at now). Set **Your meter**:
cubic metres (most meters), an imperial meter's hundreds of cubic feet,
or kWh, and the **calorific value** from your bill (about 39.5 MJ/m³): the
meter's units become kWh as your bill works it out (m³ × 1.02264 × the
calorific value ÷ 3.6).

- **The fit uses the readings themselves.** Each stretch between two
  readings is one point: the heat a day over it (its gas at the boiler's
  efficiency, plus any other heating) against how much warmer it was
  inside than out on average over the same time, from Home Assistant's
  history, counting for as many days as it lasted (up to 7). A stretch
  shorter than 20 hours is joined to the next. Nothing is guessed, so the
  heat loss is as accurate as with a smart meter, given enough stretches.
- **Best: once a day at about the same time** (e.g. each morning). The
  house warming up and cooling down over the day then evens out. Every few
  days works too; it just takes longer to get 5 stretches at different
  temperatures.
- **Each day's gas, half hour by half hour** (the Days tab and the day
  chart, marked *estimated*) is each stretch's gas shared out by how much
  heat each half hour was likely to need: how much of it your thermostats
  were calling for heat (when they say; otherwise all of it) times how much
  warmer it was inside than out. Hot water you set (Settings › Hot water ›
  A set amount) goes over the waking hours first. This is only for
  showing; the fit never uses it, as days made up that way would only show
  the model back.
- Readings must go up (a meter only counts up), and Home Assistant needs
  the temperatures for the time between them: it keeps about 10 days of
  history, so enter readings within a few days of taking them.
- **Hot water › When the heating's off** needs half hourly gas, so with
  meter readings it's taken as **Leave it in**.

## Sensors that report your heating (e.g. Tado X)

Settings › Hot water › **When the heating's off** › **What says your heating's on**.
Pick whatever reports it:

- the [Tado X integration](https://github.com/exabird/ha-tado-x)'s **Heating** for each room
  (`binary_sensor.<room>_heating`), or its **Heating power** (%): on while it's over 0;
- a thermostat whose `hvac_action` says *heating*;
- a boiler's or relay's own sensor or switch.

**Add the … found** adds every sensor Home Assistant marks as heat. The heating is on while any
of them is, so add **every room** with a radiator valve: gas burnt for a room that's missing
looks like hot water. They're used instead of the floors' thermostats, which only have to guess
(their temperature against what they're set to). The Tado X integration has no hot water sensor
of its own: hot water is the gas burnt while no room is heating.

- The Overview shows whether the heating's on now and in which rooms, and the day chart when it
  was (the band along the bottom) and for how long.
- **From when:** each day they cover (Home Assistant keeps about 10 days). Once there are three
  whole days, the days from before have the usual day's hot water taken out (marked **u** on the
  Days tab), so old and new days sit beside each other fairly.
- **Updating slowly:** without a Tado subscription (Auto-Assist) that integration only looks every
  45 minutes, so it can say the heating came on up to 45 minutes late. The add-on notices, says so,
  and takes it as on up to that much sooner. A shower in that time counts as heating, so hot water
  reads a little low; the heat loss is much less affected.
- **With the same thermostats through Matter too (best):** Matter ones are up to date, but only have
  the temperature and what it's set to, not whether they're heating. The two are put together: what
  Tado X says holds each time it looks, and in between the Matter ones say *when* it came on or went
  off, and catch a short spell Tado X missed. If they want heat but Tado X says it's off, it's off.
  Your **floors'** thermostats are used for this already, so keep the Matter ones there (the
  temperatures are more up to date too). Add any others under **What says your heating's on**.
- With meter readings, they decide how each stretch's gas is shared out over the day.
- Its **maximum flow temperature** (OpenTherm boilers) can be picked as the flow temperature
  sensor, but it's the most the boiler may use, not what it's at: with weather compensation the
  real one is often lower.

## Sunshine (optional)

Settings › **Sunshine**: your solar panels' generation (an energy sensor,
kWh) or an irradiance sensor (W/m²). The sun warms the house, so a sunny
day needs less gas, and in winter the sunny days are often the cold ones:
without this the line comes out flatter and the heat loss reads low,
most of all in spring and autumn. With it, the fit measures the sun's part
(heat = heat loss × ΔT × 24 h + the sun's effect × sunshine + baseline)
and takes it out, once there are 10 days (or stretches) with sunshine.
It's only kept when the sun shows as saving heat; the Overview says what
each kWh of sunshine saves, and what the heat loss would be without it.
The chart then shows each day as if it had the average sunshine.

## Getting it accurate

- **More days at more different temperatures** narrow the ± most: a cold
  snap helps more than many mild days. The design ΔT (e.g. 24 °C) is
  usually beyond your coldest day, so the line is carried on to it.
- **Every heated room's temperature** (Settings › Floors, with their
  areas): a thermostat in the warmest room makes the house look leakier.
- **Odd days:** a day whose inside temperature was over 2 °C off your
  usual is named in the fit's warnings: if the heating wasn't as normal
  (away, a party, the thermostat turned up), leave it out on the Days tab.
- **Other heat** (a wood burner, an electric heater) not set under Other
  heating makes the heat loss read low: add it, or leave those days out.
- **Sunshine:** set it (above), especially outside midwinter.
- **±** is from the days' worth the fit rests on (today so far counts as
  the part of the day that's passed; a stretch between readings as the
  days it lasted), so it's honest about how little a few part-days say.

## Setting it up

Everything is on the **Settings** tab and saved as you change it.

| Setting | What to put |
| --- | --- |
| **Gas** | An accumulating gas sensor in kWh. Octopus Energy's *current accumulative consumption (kWh)* is found for you. The *previous accumulative consumption* sensor works too, a day later. No smart meter: **Meter readings I take** (above) |
| **Sunshine** | Optional: solar generation (kWh) or irradiance (W/m²), for the fit to take the sun into account (above) |
| **Outside temperature** | A temperature sensor outside (out of the sun), or a weather entity |
| **Flow temperature** | **I set it:** the flow temperature you set on the boiler (37.5 °C to start). **A sensor:** the boiler's flow temperature sensor; each half hour then uses its own |
| **Floors** | For each floor: a name, its thermostat (a climate entity's current temperature, or a temperature sensor) and its floor area (m²) |
| **Design temperatures** | Inside (21 °C) and outside (−3 °C): use your surveys' figures, so they compare. **Floor area:** empty adds up the floors' |
| **Other heating** | Each air con unit or heater: a name, its energy sensor (kWh) and its COP (3.5 to start) |
| **Your boiler** | Efficiency from the flow temperature, or a fixed one |
| **Weather compensation** | Two points on your weather compensation curve: the outside temperature and flow temperature for a **colder** day and a **milder** day. The add-on works out the flow temperature along the line between them, shows the target flow at the **current outside temperature** and at **12 °C outside** (Octopus's low point), and draws the curve. Leave all four empty to hide it |
| **Your heat pump surveys** | Each survey's heat loss (kW at the design temperatures), shown next to the measured one |
| **Smallest ΔT** | Milder days than this are left out (5 °C): the heating's barely on, so they say little |
| **Hot water** | Left in (the default), a set amount a day, or when the heating's off (from sensors that report your heating, or your thermostats) |

Changing the gas, outside or flow sensor, the floors or the efficiency
reads again the days Home Assistant still has; older days keep what they
were read with. **Days › Read the days again** does it by hand.

## The tabs

- **Overview:** **Days used** (the last 7, 14, 30 or 60 days, all of
  them, or between two dates); the heat loss and design heat loss with how sure they
  are, the hot water baseline, the boiler's efficiency and how well the
  line fits; the temperatures now (each floor's too, and the **weather
  compensation** target flow at the current outside temperature and at
  12 °C when set); heat against ΔT for
  each day with the line through them (click a dot to see that day); your
  surveys next to the measured heat loss, with the assumptions behind it
  (design temperatures, the days and temperatures it's measured over,
  efficiency, hot water, floor area); and a day half hour by half hour
  (the gas as bars, outside, inside and flow as lines).
- **Days:** each day's temperatures (each floor's too), gas, efficiency
  and heat, and whether it's used. Today shows **Used so far**: the heat
  measured up to now, and the whole-day figure the fit scales it to.
  **Click a day to leave it out** (you
  were away, a party, the oven on all day), and again to put it back.
- **Settings:** above.
- **Diagnostics:** health, the log, and a diagnostics bundle to download.

## Its Home Assistant entities

The add-on posts these itself; they're unavailable while it's stopped.

| Entity | |
| --- | --- |
| `sensor.heat_loss_calculator_heat_loss` | Heat loss (W/K). Attributes: days used (and days counted, where today so far counts as the part of the day covered), R², ±, the hot water baseline, ΔT range, W/K per m² |
| `sensor.heat_loss_calculator_design_heat_loss` | At the design temperatures (kW). Attributes: ±, the design temperatures, W/m², floor area |
| `sensor.heat_loss_calculator_heat_yesterday` | The heat the boiler put in on the latest whole day (kWh), with its gas and temperatures |
| `sensor.heat_loss_calculator_status` | Working, Collecting days or Needs setting up |

They read *unknown* until there's enough of a day (at least 10% of it)
over the smallest ΔT; until there are 5, spanning at least 3 °C, they're
an estimate (the heat loss sensor's `method` attribute: `estimate` or
`fit`).

## Good to know

- **A day is left out** when any of its half hours of gas are missing
  (it's tried again for 3 days, as Octopus's data can come late), or, with
  a gas sensor that has no half hours, its readings have a gap of over 3 hours,
  start or stop more than 90 minutes from midnight, or a temperature is
  missing for more than a fifth of the day. The Days tab says which. A
  half hour missing from Octopus's list can be filled from the gas
  readings when two nearby readings bracket it; otherwise it's named.
- **Today so far** is still in the fit unless its data has a problem or
  less than 10% of the day has passed; it never makes a day incomplete
  for the days around it.
- **Other heat** not added under Other heating (a wood burner, lots of
  sun) isn't counted, so it makes the house look better insulated than it
  is. Leave those days out.
- **The house warming up or cooling down** (e.g. a setback overnight) evens
  out over a day, but the first day after you change the thermostats can
  be off: leave it out.
- **Gas in m³:** use a sensor in kWh (the Octopus Energy integration gives
  both).

## Fit quality and validation

**Overview › Heat pump sizing** helps you check the result against your surveys:

- **Fit quality:** labelled **Strong**, **OK**, **Weak** or **Estimate**, with R², how many days were used, the measured ΔT range, and whether the **design ΔT** is **extrapolated** beyond your coldest measured days (a common reason measured and survey figures differ). Warnings point out what to improve (more cold days, high scatter, large extrapolation). Days are counted by how much of each is covered, so today so far counts as the part of the day that has passed.
- **Measured range and surveys:** the measured heat loss is shown as a value and a **± range** (from the fit). Each survey is marked **within the measured range** or how far above/below it sits.
- **Measured validation (per day):** open **Measured validation (per day)** to see, for each fitted day, the **implied** heat loss from that day’s space heat and ΔT (W/K and kW at the design temperatures), the range across days, and the **residual** (actual heat − the fit’s prediction). This shows whether the house consistently runs above/below the fitted line and how the day-by-day implied values compare to surveys. A **so far** day uses the whole-day heat the fit uses (the actual heat measured so far is in its tooltip). DHW handling and any **Other heating** affect these figures, so they are shown per day.

For the most representative inside temperature (and a fair survey comparison), add all your temperature points as **Floors** (Settings › Floors) with their areas — for example a ground-floor thermostat and first/second-floor temperature sensors — so the inside temperature is area-weighted across the whole home.
