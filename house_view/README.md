# Home Assistant Add-on: House View

![Supports aarch64 Architecture][aarch64-shield]
![Supports amd64 Architecture][amd64-shield]

Your home as a 3D doll's house, as a page and a dashboard card. Take the
roof off, slide the floors apart, and see which rooms have a light on: each
room glows in its lights' own colour and brightness.

[Full documentation][docs] (also the add-on's **Documentation** tab).

---

## What you need

- Home Assistant OS or Supervised (add-ons need the Supervisor).
- Lights in Home Assistant (or switches or helpers that work one).
- A browser with WebGL 2: any phone, tablet or computer from the last few
  years.
- A house file, to see your own house instead of the sample one: a JSON
  file saying where its rooms, windows and roof are (see the
  [documentation][docs]).

## Install

1. Add this repository to Home Assistant:
   **Settings › Add-ons › Add-on store › ⋮ › Repositories**, and add
   `https://github.com/thewhale21/HA_Addons`.
2. Find **House View** in the store and click **Install**.
3. **Start** it, turn on **Show in sidebar**, and open it.

It has no add-on options: everything is set on its web page and saved as you
change it.

## Set it up

1. **Settings › House file:** load your house file (or skip this and use the
   sample house).
2. **Settings › Rooms and lights:** press **Suggest lights** to match your
   lights to rooms by their area and name, then add or remove any.
3. **Settings › Daylight:** say which way the front of the house faces.
4. **On a dashboard:** add a **Manual** card with
   `type: custom:house-view-card`.

It only shows your lights: it never turns anything on or off.

## Its Home Assistant entities

| Entity | |
| --- | --- |
| `sensor.house_view_status` | What it's doing |
| `sensor.house_view_rooms_lit` | How many rooms have a light on (which ones: its `rooms` attribute) |

## Troubleshooting

- **"This browser can't show 3D":** its WebGL 2 is off or missing. Turn on
  hardware acceleration in the browser's settings, or try another browser.
- **A room doesn't glow:** open it (tap it): the panel lists its lights and
  whether each is on. Add missing ones in Settings › Rooms and lights.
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
