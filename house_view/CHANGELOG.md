# Changelog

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
