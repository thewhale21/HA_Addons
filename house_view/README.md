# Home Assistant Add-on: House View

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Your home as a 3D doll's house, as a page and a dashboard card. Take the
roof off, slide the floors apart, and see which rooms have a light on: each
room glows in its lights' own colour and brightness. Tap a room to control its
lights, heating, blinds and TV and see its sensors.

- Doors and windows open in the picture as they do in your house, blinds draw,
  cars come and go, and the bin that's due out is ringed.
- Alerts for smoke, leaks and low batteries, and anything left open after dark.
- Cameras and doorbells: the ground one covers glows when there's motion, and a tap
  shows its picture.
- Solar, battery, grid and car charger at a glance.
- What's running and what's finished in the kitchen, and the robot vacuum on its rounds, when you open their floor.
- Your Christmas decorations, up and down by themselves and lit when yours are.
- On a wall tablet it turns slowly, dims at night and shows who's at the door.
- Live weather on it: rain, snow, fog and cloud as outside, and the time and date if you like.
- Trees that blossom, turn and lose their leaves with the seasons.
- Works for any house: draw yours on a plan, or have an AI assistant make it
  from your photos ([how](#make-your-own-house)).

[Full documentation][docs] (also the add-on's **Documentation** tab).

---

## What you need

- Home Assistant OS or Supervised (add-ons need the Supervisor).
- Lights in Home Assistant (or switches or helpers that work one).
- A browser with WebGL 2: any phone, tablet or computer from the last few
  years.
- To see your own house instead of the sample one, draw it on the **Edit** tab,
  or have an AI assistant write its file from your photos: see [Make your own
  house](#make-your-own-house).

## Install

1. Add this repository to Home Assistant:
   **Settings › Add-ons › Add-on store › ⋮ › Repositories**, and add
   `https://github.com/thewhale21/HA_Addons`.
2. Find **House View** in the store and click **Install**.
3. **Start** it, turn on **Show in sidebar**, and open it.

It has no add-on options: everything is set on its web page and saved as you
change it.

## Set it up

1. **Your house:** draw it on the **Edit** tab, or load a house file in
   **Settings › House file** ([both ways](#make-your-own-house)). Or skip this
   and use the sample house.
2. **Settings › Rooms:** press **Suggest for all rooms** to match your lights and
   sensors to rooms by their area and name. Then open each room to check them, and
   add its heating, doors, windows, blinds, TV and, if you like, a dashboard to open.
   Blinds and curtains can follow **Sunset and sunrise**.
3. **Settings › Outside:** what works each outside light, says each car is home, and
   says a gate's open or a bin's due. For an electric car, pick its battery and other
   sensors too, and tap it for its charge, range and mileage. Add cameras and
   doorbells on the **Edit** tab, then pick each one's camera and motion sensors here.
4. **Settings › Whole house:** the thermostat for the whole house, and your solar,
   battery, grid and charger sensors.
5. **Settings › Look:** say which way the front of the house faces, so the sun's on
   the right side. Add your tree, garland, wreath and outdoor lights on the **Edit**
   tab, then pick what switches them: in their room under **Rooms**, or for those
   outside in **Decorations**.
6. **On a dashboard:** add a **Manual** card with
   `type: custom:house-view-card`. Its options are in the card's editor: turn on
   **Turn slowly by itself**, **Wall tablet** for one on the wall, or **Simple drawing** for an old one that's slow.

Only the house file is needed; the rest is up to you. It can only change what
you've chosen, and never a lock. To have it just show things, turn off
**Settings › Whole house › Tapping the house**.

## Connect your lights

**A light in a room:** in **Settings › Rooms**, open the room and pick its
lights, or press **Suggest for all rooms**. All the lamps in a room go there
together.

**A light outside, or a decoration:**

1. On the **Edit** tab, choose the floor it's on (or **Garden**), then
   **Add…**, and tap where it goes.
2. Give it a name and press **Save**.
3. Press **Choose what works it**, and pick its light, smart switch or plug.

| How yours are wired | What to do |
| --- | --- |
| Several lights on one switch | **Copy** the first, or tap another and set **Switched** to go with it. Pick the switch once. |
| Two switches, each with its own lights | Make two groups: set one light of the second to **On its own**, name it, and set the others in it to go with that one. Pick a switch for each group. |
| Two switches for the same lights | Keep one group. If Home Assistant has one light for them, pick that; if it has two, add both. |

Tapping any light in a group works the whole group. Whatever you pick has to be
in Home Assistant first.

## Make your own house

Your house is one file: a list of its rooms, windows, doors, roof and
furniture, in metres. There are two ways to make it, and they work together:

- **Draw it.** On the **Edit** tab, choose **Start a new house** and draw its
  rooms on a plan, with the house in 3D beside it. Good for a simple house, or
  when you've room sizes and not many photos.
- **Have an AI assistant make it** from your photos, with the prompt below,
  then put the last things right on the **Edit** tab. Best for getting its
  looks right: brick, floors, furniture, garden. It needs to be one that can
  look at pictures (Claude, ChatGPT, Gemini and so on).

The rest of this is the second way.

### 1. Collect some pictures

- **A floor plan**, if you can find one: it makes the biggest difference. Try
  the estate agent's listing from when you moved in. Without one, measure each
  room's length and width, and sketch how they join.
- **Two photos of each room**, from opposite corners, so every wall is in one
  of them. Say which room each is.
- **The outside:** front, back and any side you can see, and one from further
  away that shows the roof. A satellite view helps with the garden.
- **Which way the front faces**, for the sun.

The pictures go to whichever AI service you use, so check you're happy with
its privacy terms, and leave out anything with your address, post, number
plate or people in it. The add-on itself never sees the photos, and doesn't
send your house anywhere.

### 2. Give the AI this prompt

Start a new chat, attach the pictures, and paste all of this (the copy button
is at its top right on GitHub). With a lot of photos, send them a few at a
time, and paste the prompt with the first ones.

```text
Make a "house file" of my home for the House View add-on for Home Assistant: a JSON file it draws as a 3D doll's house. I'm attaching photos, and a floor plan or room sizes if I have them.

HOW TO WORK
1. First look at everything and reply with only: the floors and rooms you can see, each with its size in metres and whether that's measured or a guess; which photo shows which room; and up to 8 questions about what matters most (sizes, how rooms join, which wall a door or window is on, which way the front faces). Wait for my answers.
2. I can move walls, doors and furniture and type in room sizes myself afterwards, so spend your effort on what's hard to do by hand: which rooms there are, how they join, their colours and floors, the stairs, the roof and the garden. If I give you a file back, I've changed it: keep my changes and every id.
3. Then make the shell: floors, rooms, openings, stairs, roofs. Give me the whole file so I can load it and check it.
4. Then add colours, floors, furniture and the garden from the photos, one floor at a time. Always give me the whole file again, never only the changed part.
Work from what the pictures show. Tell me what you guessed; don't invent rooms. Leave out people, and anything private: no address, house number, names or number plates.

THE RULES OF THE FILE
- Plain JSON: no comments, no trailing commas. If you can make files, give me my_house.json; if not, one code block.
- Everything is in metres. x goes left to right across the front, as seen from the street. y goes from the front (0) to the back. z is up from the ground. The house's outside front left corner is 0, 0.
- Colours are "#rrggbb" only. Ids use a-z, 0-9 and _ only, and no two floors or rooms anywhere share one ("house" and "all" are taken). Up to 32 rooms and 8 floors, outbuildings included. No text over 80 characters.

- At the top level: format (1), name, brick and tiles (the colours of the walls and roof), facing (the compass direction the front looks, in degrees: 90 east, 180 south), floors, roofs, outbuildings, site.

ROOMS
- "poly" is the room's outline along the MIDDLE of its walls, corners in order. Outside walls are 0.26 thick and inside walls 0.12. So from a plan's inside sizes, add 0.13 for each outside wall and 0.06 for each inside one, and an outside wall's middle is 0.13 in from the house's outside face.
- A wall between two rooms must have exactly the same x or y in both. A gap or overlap, even of 0.05, makes it two outside walls. Leave no gaps inside the house: landings, halls and cupboards are rooms too.
- Fields: id, name, poly, floor (oak, herring, laminate, tiles, carpet, creamcarpet, greycarpet, marble, stone, concrete), floorColor, wall (colour), walls (one side's colour: {"n": "#..."}, n = back, s = front, w = left, e = right), dado ({"h": 0.95, "color": "#..."}), lamps ([[x, y]], where its light comes from).
- A bay window is part of its room's outline: add its corners.
- "skin" on a floor is what its outside walls are: brick, render, timber, plain. "skin" on a room changes single edges by number, from 0: {"2": "party"} for a wall joined to next door.

FLOORS
- z is the floor's height (0, then about 2.7, then about 5.4), height the ceiling's (about 2.45).
- A room in the roof: "attic": true on its floor, so its walls follow the roof's slope. The rooms are only the part you can stand in; "plates": [[[x, y], ...]] is the outline of the whole roof space, for the eaves around them.

OPENINGS, in the floor's "openings"
- {"k": kind, "at": [x, y], "w": width}. "at" is the middle of the opening and must be on a wall's middle line, clear of the corners.
- Kinds: window, door (inside or back door), front (front door), french, folding, garage, arch, gap (no door).
- Windows: sill and head (heights of the bottom and top), cols and rows (panes). For one to outside, "cover": "none" if nothing hangs there, or "both" for a blind as well as curtains. Doors: color, hinge "b" for the other side, swing "-" to open the other way, open (degrees), boards 1 for a boarded door.
- Put in every outside door and window you can see, each in its right place: they can open and close with sensors, and are listed by room and side ("Kitchen window (left)"). Give one a "name" if that wouldn't be clear.

ITEMS, in the floor's "items"
- {"t": type, "x": x, "y": y, "r": degrees}, x and y its middle. r turns it: 0 = its back to the back of the house, 180 = its back to the front, 90 = its back to the left side, -90 = its back to the right side. A sofa against the left wall is r 90.
- w is its width along its own back, d its depth, h its height, c its colour. To stand against a wall, its middle is the wall's middle line, plus half the wall's thickness, plus half of d.
- Types: sofa (chaise "l" or "r"), armchair, table (round 1 with wire 1), chair, stool, bed (frame colour, padded = headboard colour), bedside, wardrobe, drawers, desk, officechair, bookcase, cube, tv (wallz = height, if on the wall), fireplace, radiator (column 1), rug, plant, lamp, box (any plain block), picture, clock, mirror, shelf, rack, curtains, aircon, treadmill, pedalbin, toilet, basin, doublebasin, bath, shower (side "r" if its wall is the right one), towelrail, cooker, washer (a washing machine or dryer by itself), cot, bunkbed, bench, petbed, dishwasher, vacuum (a robot vacuum on its dock).
- Kitchen: units (w needed; top = worktop colour; has = [["sink", x], ["hob", x], ["washer", x], ["dishwasher", x]], x along it from its middle), wallunits (w needed), tall (a tall unit or fridge freezer; oven 1).
- Curtains, and anything high on an OUTSIDE wall, also need "ext": 1. Put in each TV and pair of curtains: a TV lights up while it's on, and curtains can draw. One pair can go right across a back door and the windows beside it (w; z0 0.03 to reach the floor).
- Inside walls are drawn cut at 1.15 m, so leave out what hangs higher on them, or place it lower.
- Keep doorways and the way through each room clear, and don't let things overlap.

STAIRS
- On the lower floor: {"t": "stairs", "x", "y", "r", "w": 0.85, "n": 13, "rise": the next floor's z less this one's, "run": length, "to": 9, "rail": "l" or "r"}. Here x, y is the middle of the BOTTOM edge, and they climb towards the back at r 0, the left at 90, the front at 180, the right at -90. "to" is how many steps are drawn.
- On the upper floor, over the top of them: {"t": "stairwell", "x", "y", "r": the same, "w": the same, "d": about 1.8, "rail"}. Here x, y is its middle; it ends where the stairs end, and is all inside one room (the landing).

ROOFS, a list beside "floors". Heights are from the ground. "over" is the id of the floor it sits on.
- {"t": "gable", "id", "over", "rect": [left, front, right, back], "eaves", "ridge", "ends": ["brick", "brick"]}: its ridge runs left to right, or front to back with "axis": "y". Eaves are about the top floor's z + height (lower for an attic).
- {"t": "lean", "id", "over", "rect", "z0": height at its front, "z1": at its back}: a single slope, e.g. on a rear extension.
- {"t": "frontgable", "over", "x0", "x1", "y", "eaves", "ridge", "back", "backlow"}: a small gable over a bay; back and backlow are the y where its ridge and its eaves meet the main roof.
- {"t": "chimney", "over", "x", "y", "z0", "z1", "w", "d", "pots"}; {"t": "rooflight" or "solar", "over", "on": the id of the roof it's on (any kind), "x", "y", "w", "l", "n": how many}.
- {"t": "hip", "id", "over", "rect", "eaves", "ridge"}: a hipped roof, sloping on all four sides. Its ridge runs along the longer side, or the way "axis" says. For a semi-detached house with one hipped end, "ends": ["hip", "brick"] (left or front, then right or back) keeps one end upright.
- {"t": "flat", "id", "over", "rect", "z": the height of its top}: a flat roof, e.g. on an extension or a garage: z is about the floor's z + height + 0.35. "parapet": how far its walls rise above it, if they do.

OUTSIDE
- "outbuildings": [{"id", "name", "floors", "roofs"}] for a garage or shed: the same format and the same x and y.
- "site": {"rect": [left, front, right, back], "areas": [{"t": lawn, patio, gravel, drive, pave, pebbles or bed, "rect"}] (a patio's or paving's "slab": [across, front to back] is the size of its slabs, such as [0.9, 0.6]; pebbles are white), "fences": [{"line": [x0, y0, x1, y1], "h": 1.8}] ("t": "wall" for brick, "railings" for black railings on a low wall, "wire" for posts and wire, "gate" for a boarded gate between panels, with "gate": [from, to] in metres along the line, and a "name"), "hedges": [[x0, y0, x1, y1, height, width, colour]], "trees": [[x, y, height, kind]] (kind: "oak", "beech", "maple", "birch", "cherry" or "apple", whose leaves change with the seasons by themselves, "tree" for an evergreen, "fir" or "spiky"), "items": []}. In front of the house y is negative. Areas shouldn't overlap.
- Cameras: {"t": "camera" or "doorbell", "id", "name"} for each one I tell you about. On an outside wall it goes in the floor's items with "out": 1, its back to the wall like furniture but on the outside (on the front wall r 0, back wall r 180, left wall r -90, right wall r 90); inside, as furniture with "ext": 1 on an outside wall; on a post, in the site's items with "post": 1. z0 = its height, see = how many metres it sees, fov = how wide in degrees, aim = degrees turned from straight out, "look": "dome" for a dome.
- Items for the site: car, motorbike, bike, bin, drain, gardensofa, bench, parasol, pergola, raisedbed, pond, waterbutt, washingline, trampoline, hottub, shed, greenhouse, bbq, pots, table, chair, steps, battery, outdoorunit, pier, postlight, spotlight, stringlights. The sheds and the rest take w, d and h, with a shed's or greenhouse's door at its front, and a gardensofa chaise "l" or "r" for a corner one. The car takes c, roof (colour), l (length) and "kind": "hatch" for a small hatchback or "van" for a van (a saloon without it), and faces the street at r 0; give each car an "id" and a "name" ("Blue car"), so it can be shown only while it's home; battery is the home battery or inverter (tapped, it shows the energy readings), and goes against its wall like furniture; pier is a brick gate pier; drain is a slotted drainage channel in the paving, w its length, along its own x. One bin for each real one, with its colour (c) and a "name" ("Green bin"), so the one that's due out can be picked out. Fixed to an outside wall, put pipe, lantern, walllight and charger in the floor's items with "out": 1, and a hanging porch light as pendant (z0 = its height). In the garden, postlight has h (0.9 beside a path, 2.2 for a lamp post), spotlight shines towards its back, and stringlights go from x, y at height z0 to "to": [x, y, z] ("posts": 1 for a post at each end). Give each outside light an "id" and a "name" ("Porch light"), so it can be controlled; lights on one switch share the same id and name.

DECORATIONS, only if I ask for them or send photos of them. They show at Christmas (pumpkins at Halloween) and are put away by themselves; "season": "always", or "when": ["12-01", "01-06"] (month-day), changes that.
- In a floor's items or the site's: {"t": "xmastree", "x", "y", "w", "h"}; {"t": "garland", "x", "y", "z0", "to": [x, y, z], "n": how many loops, "sag"} along a mantelpiece, a banister or a fence; {"t": "pumpkin", "x", "y"}. In the site's: {"t": "snowman", "x", "y"}.
- Lights on the outside of the house, in the site's items: {"t": "fairylights", "x", "y" (a spot in front of the house), "along": any of ["roof", "left", "right"]} for the front edge of the roof (and up over a gable there) and down the front's corners; "path": [[x, y, z], ...] for anywhere else, z from the ground.
- Give each an "id" and a "name", so its lights can be switched. "colors": a list of its bulbs' colours. A wreath goes on a door: "wreath": its colour, in the opening.

A SMALL WORKING EXAMPLE
{"format": 1, "name": "Example", "brick": "#a8573f", "tiles": "#5b4a45", "facing": 180,
 "floors": [
  {"id": "ground", "name": "Ground floor", "z": 0, "height": 2.45, "skin": "brick",
   "rooms": [
    {"id": "hall", "name": "Hall", "poly": [[0.13, 0.13], [2.2, 0.13], [2.2, 5], [0.13, 5]], "floor": "tiles", "wall": "#efece4"},
    {"id": "living", "name": "Living room", "poly": [[2.2, 0.13], [6.87, 0.13], [6.87, 5], [2.2, 5]], "floor": "oak", "wall": "#dfe3da"},
    {"id": "kitchen", "name": "Kitchen", "poly": [[0.13, 5], [6.87, 5], [6.87, 7.87], [0.13, 7.87]], "floor": "laminate", "wall": "#f1efe8", "lamps": [[1.8, 6.4], [5, 6.4]]}],
   "openings": [
    {"k": "front", "at": [1.5, 0.13], "w": 0.95, "color": "#2f5d73"},
    {"k": "window", "at": [4.5, 0.13], "w": 2.1, "sill": 0.8, "head": 2.1, "cols": 3},
    {"k": "door", "at": [2.2, 4.3], "w": 0.8}, {"k": "door", "at": [1.6, 5], "w": 0.8},
    {"k": "window", "at": [1.7, 7.87], "w": 1.4, "sill": 1.1, "head": 2.1, "cols": 2}, {"k": "french", "at": [5, 7.87], "w": 1.7}],
   "items": [
    {"t": "stairs", "x": 0.7, "y": 1.1, "w": 0.85, "n": 13, "rise": 2.7, "run": 2.9, "to": 9, "rail": "r"},
    {"t": "sofa", "x": 2.75, "y": 2.2, "r": 90, "w": 2.1, "c": "#6b7f93"}, {"t": "tv", "x": 6.5, "y": 2.2, "r": -90},
    {"t": "rug", "x": 4.5, "y": 2.2, "w": 1.6, "d": 2.2, "c": "#b9a58c"},
    {"t": "units", "x": 1.9, "y": 7.44, "w": 3, "c": "#3f5a4c", "has": [["sink", -0.2], ["hob", 0.9]]},
    {"t": "table", "x": 5, "y": 6.3, "w": 1.4, "d": 0.85}, {"t": "chair", "x": 4.7, "y": 5.7, "r": 180}, {"t": "chair", "x": 5.3, "y": 5.7, "r": 180}]},
  {"id": "first", "name": "First floor", "z": 2.7, "height": 2.45, "skin": "render",
   "rooms": [
    {"id": "office", "name": "Office", "poly": [[0.13, 0.13], [2.2, 0.13], [2.2, 2], [0.13, 2]], "floor": "laminate", "wall": "#dbe4ea"},
    {"id": "landing", "name": "Landing", "poly": [[0.13, 2], [2.2, 2], [2.2, 5], [0.13, 5]], "floor": "greycarpet", "wall": "#efece4"},
    {"id": "bed1", "name": "Main bedroom", "poly": [[2.2, 0.13], [6.87, 0.13], [6.87, 5], [2.2, 5]], "floor": "carpet", "wall": "#d9d2c6"},
    {"id": "bathroom", "name": "Bathroom", "poly": [[0.13, 5], [1.4, 5], [1.4, 7.87], [0.13, 7.87]], "floor": "marble", "wall": "#f4f5f5"},
    {"id": "bed2", "name": "Bedroom 2", "poly": [[1.4, 5], [6.87, 5], [6.87, 7.87], [1.4, 7.87]], "floor": "carpet", "wall": "#cfd9c9"}],
   "openings": [
    {"k": "window", "at": [1.2, 0.13], "w": 1}, {"k": "window", "at": [4.5, 0.13], "w": 1.8, "cols": 3}, {"k": "window", "at": [0.75, 7.87], "w": 0.6, "sill": 1.2, "cols": 1}, {"k": "window", "at": [4.2, 7.87], "w": 1.6, "cols": 2},
    {"k": "door", "at": [1.7, 2], "w": 0.75}, {"k": "door", "at": [2.2, 4.3], "w": 0.8}, {"k": "door", "at": [0.75, 5], "w": 0.7}, {"k": "door", "at": [1.85, 5], "w": 0.65}],
   "items": [
    {"t": "stairwell", "x": 0.7, "y": 3.1, "w": 0.85, "d": 1.8, "rail": "r"},
    {"t": "desk", "x": 1.1, "y": 0.6, "r": 180, "w": 1.3},
    {"t": "bed", "x": 5.7, "y": 2.4, "r": -90, "w": 1.5}, {"t": "bed", "x": 5.7, "y": 6.6, "r": -90, "w": 1},
    {"t": "bath", "x": 0.63, "y": 6.9, "r": 90, "w": 1.6}, {"t": "toilet", "x": 0.55, "y": 5.75, "r": 90}]}],
 "roofs": [{"t": "gable", "id": "main", "over": "first", "rect": [0, 0, 7, 8], "eaves": 5.2, "ridge": 7.6, "ends": ["render", "render"]},
  {"t": "chimney", "over": "first", "x": 6.6, "y": 4, "z0": 6.6, "z1": 8.4, "w": 0.6, "d": 0.9, "pots": 2}],
 "site": {"rect": [-2, -6.5, 9, 16], "areas": [{"t": "drive", "rect": [-2, -6.5, 3, 0]}, {"t": "lawn", "rect": [3, -6.5, 9, 0]}, {"t": "patio", "rect": [0, 8, 7, 10.5]}, {"t": "lawn", "rect": [-2, 10.5, 9, 16]}],
  "fences": [{"line": [-2, 16, 9, 16]}, {"line": [9, 3, 9, 16]}, {"line": [-2, 3, -2, 16]}], "trees": [[7, 13.5, 4]], "items": [{"t": "car", "x": 0.3, "y": -3.4}]}}

BEFORE YOU GIVE ME A FILE, check that:
- it's valid JSON and follows the rules above;
- every wall two rooms share is at exactly the same x or y in both, and the rooms fill each floor with no gaps;
- every opening is on a wall, and every room can be reached through one;
- upper floors sit over the ones below, and the stairs and stairwell line up;
- furniture is inside its room, turned the right way, and clear of the doors;
- every "over" and "on" is an id that's in the file.
```

### 3. Load it

1. Answer the AI's questions, then save what it gives you as `my_house.json`.
2. In House View, go to **Settings › House file** and load it. If there's a
   mistake in the file, it isn't loaded and a message says what's wrong: paste
   that message to the AI and ask it to fix the file.
3. Look at each floor, and at the outside from every side.

### 4. Put it right

The first try is usually close rather than right. Take a screenshot, give it
to the AI, and say what's wrong in plain words, a few things at a time:

- "The kitchen door should be on the hall side, nearer the back."
- "The sofa's facing the wall: turn it round."
- "There's a thick double wall between the bathroom and the landing." (Their
  edges don't quite match.)
- "Here's my living room and here's yours. What's different? Fix those."

For anything small, the **Edit** tab is quicker than asking: drag the wall,
door or sofa to where it goes and press **Save**. If you go back to the AI
afterwards, give it the file from **Download**, so it has your changes.

Get the rooms right before the furniture. Keep a copy of each version that works. Loading a new one
keeps the lights you've chosen, as long as the rooms' ids stay the same, so
ask the AI not to change them.

To change it by hand, open the file in any text editor: the
[documentation][docs] describes the whole format. To see a finished one, use
**Download** in Settings › House file while the sample house is showing.

## Its Home Assistant entities

| Entity | |
| --- | --- |
| `sensor.house_view_status` | What it's doing |
| `sensor.house_view_appliances` | How many appliances and vacuums are running (its `running` and `finished` attributes say which) |
| `sensor.house_view_rooms_lit` | How many rooms have a light on (which ones: its `rooms` attribute) |

## Troubleshooting

- **"This browser can't show 3D":** its WebGL 2 is off or missing. Turn on
  hardware acceleration in the browser's settings, or try another browser.
- **A room doesn't glow:** open it (tap it): the panel lists its lights and
  whether each is on. Add missing ones in Settings › Rooms.
- **The card says "Custom element doesn't exist":** reload the page. With
  dashboards in YAML mode, add the resource by hand: Settings › Dashboard
  card says which.
- **The card says it's waiting for the add-on:** start the add-on.
- **Asking for help:** **Diagnostics › Debug** has the log and a
  diagnostics bundle to download (your house isn't in it). Attach it to a
  [GitHub issue](https://github.com/thewhale21/HA_Addons/issues).

[docs]: https://github.com/thewhale21/HA_Addons/blob/main/house_view/DOCS.md
[aarch64-shield]: https://img.shields.io/badge/aarch64-yes-green.svg
[amd64-shield]: https://img.shields.io/badge/amd64-yes-green.svg
