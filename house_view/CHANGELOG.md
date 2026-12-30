# Changelog

## 0.27.0 — More than one battery

- **Feature:** any number of batteries, solar inverters and car chargers, each with a name, its own sensors
  and its own line in the energy panel: **Settings › Whole house › Energy › Add another**. The power flow
  picture shows each one, up to three of a kind and any more together.
- **Feature:** what above zero means can be set for a car charger too, and for each battery.
- **Improvement:** on a slow device the house gets to where it's going in fewer steps.

## 0.26.1 — The house that vanished

- **Fix:** (from 0.22.0) on a device that draws with fewer dots while the house moves, the house could
  disappear once it stopped, leaving only the names, until it was turned again.
- **Fix:** from low down, the camera could end up inside a garage or other building beside the one
  you're looking at. That building now fades away while the camera's that close.

## 0.26.0 — Where the power's going

- **Feature:** a power flow picture at the bottom of the panel you get by tapping the battery: solar,
  grid, battery and car round the house, with dots running the way the power's going, faster for more.
  It shows the readings chosen in **Settings › Whole house › Energy**; with no house reading, that's
  worked out from the others. In **Simple drawing** it stands still, with arrows.

## 0.25.0 — What's running, and the robot vacuum

- **Feature:** washing machines, dishwashers, ovens and cookers show when they're running, with the time
  left, and a green tick when they've finished, on the floor they're on and only while you're looking
  at it. Tap one for more. In **Settings › Whole house › Appliances and vacuums** pick its state, an
  on/off sensor, or a plug that measures its power.
- **Feature:** a robot vacuum: its dock on the floor plan, and the vacuum going round the room it's
  cleaning while that floor's open. Tap it to start, pause or send it back, and for its battery.
- **Feature:** `sensor.house_view_appliances` says what's running and what's finished, for your own
  automations.
- **Improvement:** a robot vacuum and a dishwasher to put in the house (**Edit › Add**).

## 0.24.0 — Lots more to put in your house

- **Feature:** indoors: a shower (corner or walk-in), a cooker or range, a washing machine or dryer by
  itself, a double basin, a towel rail, a cot, bunk beds, a dining bench and a pet bed.
- **Feature:** in the garden: a garden sofa (straight or corner), bench, parasol, pergola, raised bed, pond,
  water butt, washing line, trampoline, hot tub, shed and greenhouse.
- **Feature:** on the drive: a van (a car's **Shape**), a motorbike, which can come and go like a car, and
  a bike.
- **Improvement:** they are all in **Edit › Add**, with sizes and colours, and what suits each one: a cover for the hot tub,
  a net for the trampoline, climbing plants on the pergola.

## 0.23.0 — Slabs your size, and pebbles

- **Feature:** a patio or paving can say how big its slabs are, such as 0.9 × 0.6 m: pick it in
  **Edit › Garden**, or `slab` in the house file. They're laid like bricks, every other row half a
  slab along; `from` lines the joints up. Without a size they're 0.6 m square, as before.
- **Feature:** white pebbles, a new kind of ground (**Edit › Garden › Add › White pebbles**), for a
  border beside a patio.

## 0.22.1 — A house file with a mistake in it

- **Fix:** a mistake deep in a house file edited by hand (e.g. an empty fence or a misspelt item) could
  be saved, and then the page and the card couldn't open. It's refused now, with a message, and the
  house you have stays.

## 0.22.0 — Much lighter on slow devices

- **Fix:** the whole house was drawn again each time any connected sensor changed, a power
  reading say, even with nothing different to see. Now it's only drawn when the picture
  changes, on every card.
- **Improvement:** **Simple drawing** is a good deal lighter: half the shapes, and nothing
  worked out that's hidden behind something else. On a computer with no graphics chip,
  the house turned about seven times more smoothly.
- **Improvement:** a slow device notices sooner, and draws with fewer dots while the house
  moves. It's sharp again once it stops.

## 0.21.2 — A tree isn't a light

- **Fix:** a Christmas tree or garland that's on no longer makes its room look lit, or
  counts among the room's lights. In the room's panel it's under **Decorations**, and the
  switch for all the room's lights leaves it alone.

## 0.21.1 — Switches in the card's settings

- **Improvement:** in the card's editor, turning by itself, the time and date, and the live
  weather are switches, not lists. One you haven't touched shows what the add-on's
  settings do, and goes on following them. What you've already chosen stays.

## 0.21.0 — Simple drawing for older tablets

- **Feature:** **Simple drawing** on the dashboard card (`simple: true`), for an older phone
  or tablet that's slow. It has less detail and changes at once instead of gliding, and is
  about four times quicker to draw. Everything still works by tapping, and it's only
  for that card.

## 0.20.2 — A tidy-up

- **Improvement:** the house opens in about a third less time, and is drawn again in
  about half (when a blind moves, or on the Edit tab). It looks the same.
- **Improvement:** the page's files are only sent to your browser again when they've
  changed, so it opens faster, most of all away from home.
- **Improvement:** less work for the add-on each time a sensor changes.
- **Change:** code that nothing used any more is gone. Nothing you can see or set has changed.

## 0.20.1 — A tree is part of its room

- **Change:** tapping a Christmas tree, garland or pumpkin indoors opens its room's panel,
  where its switch is with the room's other lights, not a panel of its own. Those
  outside still have their own.

## 0.20.0 — Time, weather and hatchbacks

- **Fix:** 0.19.1 couldn't start: its page didn't open, and the card stopped being kept
  up to date.
- **Feature:** the time and date over the picture. Turn them on in Settings › Look ›
  Time and weather.
- **Feature:** live weather on the house, from Home Assistant: rain, snow that settles,
  sleet, hail, fog, cloud and lightning, with the temperature. It can be turned off
  in the same place.
- **Feature:** `clock` and `weather` on the dashboard card, for one that differs.
- **Feature:** a car can be a small hatchback: pick its **Shape** on the Edit tab, or
  `"kind": "hatch"` in the house file.

## 0.19.1 — Back in two taps, and no more old cards

- **Change:** tapping outside the house goes back a step at a time: from a room to its
  floor, then to the whole house.
- **Improvement:** a dashboard that was open while the add-on updated kept the old card
  until the page was refreshed, so new options did nothing. It now says so, with a
  button to refresh. A wall tablet refreshes itself when it's been left alone.

## 0.19.0 — Turn by itself, on any card

- **Feature:** `rotate` on the dashboard card. **On**, the house turns slowly once the
  card's been left alone for a minute, on any dashboard; **off**, it never does, on a
  wall tablet too. Left out, only a wall tablet turns, as its settings say.
- **Feature:** the card's options are in Home Assistant's own card editor, so there's
  no need for YAML.
- **Improvement:** with a room open, tapping outside the house goes back to the whole
  house. Tapping the room again still goes back to its floor.
- **Improvement:** the house doesn't turn while its card is scrolled out of sight.

## 0.18.0 — Decorations in their rooms

- **Change:** a Christmas tree, garland or pumpkin indoors belongs to the room it's
  in. Its lights are in that room's row in Settings and in the room's panel with the
  other lights, and it has no name of its own on the floor. Tapping the tree itself
  still works just the tree. What you've already chosen stays.

## 0.17.0 — A tablet on the wall

- **Feature:** wall tablet mode, for a card with `tablet: true`. Left alone, it goes
  back to the whole house and turns slowly, dims at night until it's touched, and
  shows the doorbell's camera when it's pressed. Each can be turned off, and the
  times changed, in **Settings › House and dashboard › Wall tablet**, where you can
  try it too.
- **Feature:** say what's at each window and glass door to outside on the **Edit**
  tab: a blind, curtains, both or nothing. Settings only offers those to connect, and
  **Same for this room's others** does a whole room at once. Picking curtains hangs a
  pair that fits.
- **Improvement:** a window with curtains drawn at it no longer has a blind to
  connect as well, unless you've connected one or say it has both.
- **Fix:** **Choose its sensor** for a door or window on the **Edit** tab goes to its
  room in Settings.

## 0.16.2 — No Heating button on the house

- **Change:** no **Heating** button on the house. The whole house's thermostat is in
  the panel of each room that has none of its own: tap the room.
- **Improvement:** a drop-down list in Settings stays with its box while the page
  moves.

## 0.16.1 — Drop-down lists in full

- **Fix:** drop-down lists in Settings were cut off at the bottom of their card. They
  open over the page now, upwards where there isn't room below.

## 0.16.0 — Settings you can find your way around

- **Improvement:** each room has one row in Settings, with everything in it: its
  lights, heating and air con, sensors and devices, doors, windows, blinds and TV,
  and its dashboard. They were in five different lists.
- **Improvement:** the rest is sorted by where it is: **Outside** (lights, cars,
  cameras, gates and bins), **Whole house** (heating, energy, what tapping does),
  **Look**, and **House and dashboard**. Everything you've chosen stays as it was.
- **Improvement:** a room's row says what's connected, whether a light is on and its
  temperature. **Suggest for all rooms** adds lights and sensors in one go.
- **Feature:** **Getting started** at the top of Settings, for a new house: make it
  yours, connect your lights, put it on a dashboard.
- **Improvement:** a door, blind or TV is there to be connected in its own room,
  rather than picked from one long list. From the **Edit** tab, **Choose what works
  it** goes to that room.
- **Change:** no **Cameras** button on the house: tap a camera, its mark or its alert.

## 0.15.0 — Cameras and doorbells

- **Feature:** put your cameras and doorbells on the house. While one's motion
  sensor is on, the ground it covers glows and there's a mark over it; a doorbell's
  press shows in red.
- **Feature:** tap a camera, its mark or the alert for its picture (a new one about
  each second) and when there was last motion. **Watch live** opens Home
  Assistant's own view of it. The **Cameras** button lists them all.
- **Feature:** add them on the **Edit** tab, on a wall inside or out or on a post in
  the garden, and say which way they point and how far they see. Pick each one's
  camera, motion sensors and doorbell press in **Settings › Cameras and doorbells**.

## 0.14.0 — Trees through the year, and blinds at sunset

- **Feature:** trees that change with the seasons by themselves: oak, beech, maple,
  silver birch, cherry and apple. Leaves come out in spring, after blossom on the
  cherry and apple, turn in autumn, fall and lie on the ground. Pick each tree's
  kind on the **Edit** tab, in the garden, where trees can now be added, moved and
  changed too; it can show you them at another time of year.
- **Feature:** a blind or curtains can shut at sunset and open at sunrise in the
  picture: pick **Sunset and sunrise** for it in **Settings › Doors, windows,
  blinds, TVs and bins**, instead of a cover.
- **Feature:** curtains added on the **Edit** tab fit the doors and windows they're
  put by, side by side ones as one pair, so one can go across a back door and its
  windows. Their width, bottom and top can be set.
- **Feature:** folding doors to outside can have a blind, as windows and French
  doors can.
- **Feature:** a drainage channel to set in the paving (**Add… › Drainage channel**
  in the garden).
- **Fix:** taking away what moves a door, blind, TV or bin left it as it last was
  until the page was reloaded.
- **Fix:** with see-through windows, roof windows showed the roof's tiles: there's
  an opening under each one now, and you can see into the room.

## 0.13.2 — A plain battery

- **Change:** no bar of light on the house battery in the picture. Its charge is
  in the energy panel, as a car's is in its own.

## 0.13.1 — Charge only when it's asked for

- **Change:** no bar on the car's roof: tap the car, and its panel has it.
- **Change:** the bar of light on the house battery is only there while the
  energy readings are open. They have a charge bar too.

## 0.13.0 — Tap the car, and see in through the windows

- **Feature:** an electric car on the drive has a bar on its roof showing how
  full its battery is, like the house battery's.
- **Feature:** tap a car for its charge, whether it's charging and how fast,
  and anything else you pick: range, mileage, doors, tyres, charge finish time.
  While it's out, tap it in the energy readings instead.
- **Feature:** choose them in **Settings › Cars**. Pick the battery, and **Add
  its other sensors** finds the rest.
- **Feature:** see into the rooms through every window and glass door, on the
  whole house. **Settings › See-through windows** turns it off, for a phone or
  tablet that finds it slow.

## 0.12.2 — A tree by the back door

- **Fix:** a Christmas tree by French or folding doors can be seen through them
  from outside, as it can through a window.

## 0.12.1 — Looking in through the window

- **Fix:** looking in past a Christmas tree in a window, the walls inside were
  half height and the furniture was missing.

## 0.12.0 — The battery's charge

- **Feature:** a bar of light up the side of the battery shows how full it is:
  green, amber under 20% and red under 10%, with a pale tip while it's
  charging. It uses the battery charge picked in **Settings › Energy**.

## 0.11.1 — How to connect your lights

- **Docs:** a how-to for connecting lights: in **Settings › Rooms and lights**,
  on a light's panel on the **Edit** tab, in the README and in the
  documentation.

## 0.11.0 — Lights on one switch

- **Feature:** outside lights and decorations can share a switch. On the
  **Edit** tab, choose what a light is **Switched** with: they have one name,
  are chosen once in **Settings › Rooms and lights**, and tapping any of them
  works them all.
- **Improvement:** **Copy** on an outside light adds another on the same
  switch, further along the wall.

## 0.10.2 — From the plan to Settings

- **Fix:** wall lights put on the outside of a wall on the **Edit** tab stayed
  in the air when the wall was cut away, and weren't there on the whole house.
  They're part of the wall now.
- **Feature:** a wall light outside can be switched, like a porch light: it has
  a name, and is under Outside in **Settings › Rooms and lights**. Move or add
  one on the **Edit** tab and it's given one. **Style** makes it a lantern.
- **Feature:** an air con unit on the plan is listed in **Settings › Heating and
  air con**, to pick its thermostat.
- **Improvement:** a room, door, window, TV, curtains, bin, car, battery, light
  or air con on the **Edit** tab has a button to its place in Settings.

## 0.10.1 — Tap the battery

- **Change:** tap the battery on the house for the energy readings, instead of
  a button at the bottom left. E on a keyboard does the same. The button's
  still there if your house has no battery drawn.
- **Improvement:** a battery can be put indoors too, on the **Edit** tab.

## 0.10.0 — Decorations

- **Feature:** Christmas trees, garlands, a wreath on the door, lights along
  the roof and down the corners of the house, a snowman, and pumpkins. Add them
  on the **Edit** tab.
- **Feature:** they go up and come down by themselves: Christmas from
  1 December to 6 January, Halloween from 18 October to 2 November.
  **Settings › Decorations** keeps them up or puts them away.
- **Feature:** pick the light or smart plug for each one's lights in **Rooms
  and lights**, and tap it to switch it. One with nothing chosen is lit after
  dark.
- **Feature:** a tree in a window can be seen from outside.
- **Improvement:** the rooms lit sensor has a `decorations` attribute.
- **Docs:** decorations are in the README and the AI prompt.

## 0.9.0 — Draw your house

- **Feature:** an **Edit** tab: your house as a plan you can change, with the
  house in 3D beside it. Drag walls and corners, or type a room's size; add,
  split, name and delete rooms; put in doors, windows and furniture.
- **Feature:** add a floor on top, a garage or a shed, choose the roof's shape,
  and move or add what's in the garden, lights included. Or start a new house
  from one room.
- **Feature:** nothing changes until you press **Save**. Undo as much as you
  like, and whatever you don't touch in your house file stays as it was. The
  sensors chosen for a door, window, blind, TV or bin stay with it as it moves.
- **Docs:** the README and the AI prompt say what to leave for the Edit tab.

## 0.8.1 — A house file is checked first

- **Feature:** a house file is checked, and drawn out of sight, before it's
  kept. If it isn't valid JSON, can't be drawn or needs a newer version of the
  add-on, it says why and your house stays as it was. What this version can't
  draw is listed.
- **Feature:** if the house in use can't be shown, there's a message with
  **Put back the last one** instead of an empty page.
- **Fix:** the 3D picture stayed blank when the device had taken its graphics
  back, e.g. on a phone after choosing a file. It comes back by itself now, on
  the page and the dashboard card.

## 0.8.0 — More roofs, and garden lights

- **Feature:** hipped roofs, with one end or both sloping, and flat roofs, with
  or without a parapet. Solar panels and rooflights sit on them too.
- **Feature:** post lights, spotlights and string lights for the garden. Give
  one an `id` in the house file and it's a light you can choose and control,
  like the porch light.
- **Improvement:** the sample house has patio string lights and a path light.
- **Docs:** the AI prompt knows about all of these.

## 0.7.0 — The house comes alive

- **Feature:** doors, windows and gates that open in the picture with their
  sensors, blinds and curtains that draw, a TV that lights up while it's on,
  and a ring round the bin that's due out. Pick what moves each in **Settings ›
  Doors, windows, blinds, TVs and bins**.
- **Feature:** what else is in a room, in its panel: temperature, humidity,
  motion, smoke and leak sensors, blinds, TVs and speakers, fans, scenes and
  locks (shown only). Its temperature is by its name, with a green dot while
  someone's moving. **Settings › Room sensors and more**, where **Suggest**
  finds most of them.
- **Feature:** alerts over the house: smoke, gas, a leak, a low battery, a
  door, window or gate open after dark, and bins to put out.
- **Feature:** an **Energy** button: solar, battery, grid, house and car
  charger, from your own sensors (**Settings › Energy**).
- **Feature:** a light's colour and warmth, and an air conditioner's fan,
  swing and presets, in the room's panel.
- **Improvement:** a garage door or gate needs a second tap to open.
- **Fix:** the rooms lit sensor counted outside lights as rooms. They're in its
  `outside` attribute instead.

## 0.6.1 — Outside lights on their own floor

- **Fix:** an outside light could only be tapped with the whole house in view.
  It's now with its own floor (a porch light on the ground floor), and with
  all the floors side by side. Its name is easier to tap.
- **Change:** no names on the whole house: outside lights still glow there, and
  a tap opens the floor, as it does anywhere else on the house.

## 0.6.0 — Outside lights

- **Feature:** a porch light, or any other outside light in your house file.
  Choose what works it in **Settings › Rooms and lights**, under Outside. It
  glows while it's on and lights up what's round it after dark; tap it (or its
  name) for its switch and brightness.
- **Feature:** for house files: give a `lantern` an `id` and a `name` to make
  it an outside light. And `pendant`, a lantern hung on a chain in a porch.

## 0.5.0 — Room dashboards

- **Feature:** open a dashboard from a room, for its other sensors. Pick one
  for each room in **Settings › Room dashboards** (a dashboard, a view in it,
  or a pasted address), and its panel gets a **More on this room** button.
- **Feature:** or skip the panel: set **Tapping a room** to **Opens its
  dashboard**. Rooms without one still show their panel.

## 0.4.0 — Who's home

- **Feature:** cars that come and go. In **Settings › Cars**, pick what says
  each one is home (a device tracker, a person, a binary sensor or a helper),
  and it drives in and out as that changes. With nothing picked, it's always
  there.
- **Feature:** a charging cable goes with its car, and can have a sensor of
  its own, to show only while the car's plugged in.
- **Feature:** for house files: give a car an `id` and a `name` and it's
  listed in Settings › Cars.

## 0.3.0 — Lights and heating

- **Feature:** turn lights on and off from the house. Tap a room for a switch
  for each light, a brightness slider for those that dim, and one switch for
  the whole room.
- **Feature:** heating and air con. A **Heating** button on the house opens
  your main thermostat; a room with its own air con or thermostat has it in
  its panel, and its temperature by its name. Say where each one is in
  **Settings › Heating and air con**.
- **Change:** until now the add-on only showed things. It can now change the
  lights and thermostats you've chosen, and nothing else. To go back, turn off
  **Settings › Control from the house**, or add `control: false` to one card.
- **Improvement:** on a phone, the room you tap now sits below its panel
  instead of behind it.
- **Improvement:** a better car, with its size and the colour of its roof up
  to you.
- **Feature:** for house files: boarded side gates, railings on a low wall,
  post and wire fences, brick gate piers, charging cables, air con trunking,
  spiky plants, coloured hedges, and `z` for an area laid over another.

## 0.2.1 — Make your own house

- **Docs:** the README has how to make your own house file: what to
  photograph, a prompt to give an AI assistant with the pictures, and how to
  load the result and put it right.

## 0.2.0 — Walls up, and more to furnish with

- **Feature:** a walls button on every floor: cut away (so you can see in, as
  before), up, or down. W does it on a keyboard. Each browser keeps your
  choice, and a card can start with `walls: up` or `walls: down`.
- **Change:** the space under the eaves is drawn as what it is: insulation
  between the joists, in the dark. For a boarded one, give the floor
  `"eaves": "boards"`.
- **Improvement:** with the walls cut away, the ones behind the rooms stand
  taller, so more of what's on them shows.
- **Feature:** new pieces for house files: office chair, curtains, clock,
  mirror, shelf, treadmill, pedal bin, shoe rack, wall light and car charger.
- **Feature:** more ways to draw what was there: herringbone floors with an
  inlaid line, boarded doors, front doors with glazed strips and a light
  above, closed glazed doors, padded headboards, panelled and louvred
  wardrobes, round tables, washing machines, glass cupboards, bare trees, and
  a dado that climbs with the stairs.
- **Feature:** `out: 1` on a pipe, lantern or charger fixes it to the outside
  of a wall, so it's cut away with it instead of left standing.

## 0.1.4 — Clear stairs

- **Fix:** walls on the floor below no longer come up through the stairs.

## 0.1.3 — Stairs that turn

- **Improvement:** where stairs come up, there's now an opening in the floor
  with the steps going down it.
- **Feature:** stairs that curve at the top: a house file can say which way
  they turn (`turn`), and the banister stops where they do.
- **Fix:** the panel under the stairs was drawn skewed when you looked in.

## 0.1.2 — Lean-to walls

- **Fix:** a wall running on from the house under a lean-to roof now follows
  the roof's slope, instead of leaving a gap under it.
- **Fix:** a thick inside wall no longer shows through the outside wall it
  meets.

## 0.1.1 — Bins, and seeing over the fence

- **Feature:** wheelie bins in any colour, and a food waste caddy, for the
  garden in a house file (`bin`).
- **Improvement:** the garden's fence is drawn low on the side nearest you,
  so what's behind it can be seen, and full height as you turn past it.
- **Improvement:** solar panels no longer look white from some angles.
- **Fix:** gaps and stray white edges where a lean-to roof meets a taller
  wall.

## 0.1.0 — First version

- **Feature:** your home as a 3D doll's house, on its own page: the whole
  house and garden, all its floors side by side, or one floor with the rest
  lifted off. Drag, pinch and zoom, and tap a room to go to it.
- **Feature:** a room glows while any of its lights is on, in the light's own
  colour and brightness, and shines out of its windows after dark. Choose
  each room's lights in Settings, or have them suggested by area and name.
- **Feature:** daylight as it is outside, always day or always evening.
- **Feature:** a dashboard card (`custom:house-view-card`), set up by itself.
- **Feature:** `sensor.house_view_rooms_lit`: how many rooms have a light on,
  and which.
- **Docs:** how to describe your own house in a file, loaded in Settings and
  kept in your Home Assistant. A sample house is included.
