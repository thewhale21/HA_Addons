/* Neighbourhood View: the drawing of the streets around your home (an isometric picture, as SVG),
 * used by the add-on's own page (window.NeighbourhoodView.render) and as a dashboard card
 * (custom:neighbourhood-view-card), which reads the map from the add-on through Home Assistant's
 * ingress, as the add-on's page does.
 *
 * The scene it draws is made by the add-on (src/scene.py): metres from your home, x east, y north.
 */
(() => {
  const VERSION = '__VERSION__';

  // ---------- colours ----------
  const C = {
    ground: '#c4dfa0', yard: '#dcd9cf', verge: '#9fcf78', turf: '#86bf5f', turfDark: '#5f9a43',
    soil: '#a8703f', soilDark: '#7d5130', rock: '#8a7d6e', rockDark: '#625849',
    grass: '#9ed37c', wood: '#7dbf63', pitch: '#8cc96f', water: '#8fc6ec', paved: '#cdd1d7',
    road: '#62666e', roadLine: '#f5f5f5', pave: '#d9dbdf', kerb: '#b9bdc4', path: '#f2ede1', pathEdge: '#d6cfbd',
    rail: '#b2aca2', railLine: '#6f6a63', railTie: '#8d877e',
    allot: '#b7c78a', bed: '#8d6a48',
    trunk: '#8c6a48', glass: '#4f6f92', glassLit: '#7fa3c9', door: '#7a5238',
    pin: '#2196f3', pinText: '#ffffff', text: '#6b6b6b',
  };
  // a house's walls (render, brick, stone...) and roofs ([lit, shaded]: tiles, slate...)
  const HOUSE_WALLS = ['#f4ead2', '#f8f6f0', '#ead0a8', '#c9765a', '#b9876a', '#e8dcc2', '#dfe2e6', '#d7a184'];
  const ROOFS = [['#ea8253', '#c8643c'], ['#ea8253', '#c8643c'], ['#7d8996', '#5f6a77'], ['#a3694c', '#83513b'],
    ['#d65a4c', '#ae4339'], ['#5f646b', '#474b51'], ['#e39a5c', '#c27d43']];
  // other buildings: walls [lit, shaded], roof
  const KIND = {
    flats: [['#f3f4f6', '#d1d5db', '#c3c8d0'], ['#efe6d6', '#d4c7b0', '#b9b1a3'], ['#e9eef3', '#c7d0da', '#aab4c0'], ['#d9a98c', '#b98a6e', '#9aa1a9']],
    commercial: [['#f4f4f2', '#d3d5d8', '#b7bdc6'], ['#f2ece1', '#d6cdbd', '#b5aea3'], ['#e6edf2', '#c6d0d8', '#a9b3bd']],
    industrial: [['#e3e7ed', '#c1c7d0', '#a8b0bc'], ['#dfe6dc', '#bfcabb', '#a3ad9f'], ['#e9e2d3', '#cbc2ae', '#aaa293'], ['#d8e2ee', '#b5c3d3', '#97a6b8']],
    small: [['#e8e3d8', '#c9c2b4', '#a9a8a4'], ['#d9cfc0', '#b8ad9c', '#8f8a84']],
    garage: [['#e4ddd0', '#c4bcae', '#8f939a'], ['#d8cdbd', '#b7ab98', '#7d8188'], ['#dfe2e6', '#bfc4ca', '#888d94']],
    civic: [['#f3ede1', '#d9ceb8', '#bba98f'], ['#e9d6c4', '#cbb39d', '#a4927f']],
    large: [['#eef0f2', '#cfd3d9', '#bcc2cb'], ['#f1ebe0', '#d4cab9', '#b8b0a3']],
  };
  // walls drawn as brick (mortar lines); the others rendered (a pebble-dash speckle on some)
  const BRICK_WALLS = ['#b5583c', '#a5523a', '#c06a4a', '#9c4a35', '#b96f52', '#a8614a', '#8f4a36', '#c4785a', '#d4b07a', '#c9a06a'];
  const RENDER_WALLS = ['#f4ead2', '#f8f6f0', '#efe8dc', '#e8dcc2', '#dfe2e6', '#f1e3c4'];
  const STONE_WALLS = ['#d8c79f', '#cdb98d', '#c2ae84', '#b0a595', '#a9a39a'];
  const BRICK = new Set(['#c9765a', '#b9876a', '#d7a184', ...BRICK_WALLS]);
  /* The houses round here (Settings › Your house › Houses round here): how many of each kind of
   * wall, [brick, render, stone] out of 1, and the roofs (indexes into ROOFS: some more than once)
   * — each still varies house to house. */
  const HOUSE_STYLES = {
    brick: {walls: [0.92, 0.07, 0.01], roofs: [2, 2, 5, 5, 3, 0, 4, 6]},
    render: {walls: [0.2, 0.78, 0.02], roofs: [0, 1, 2, 5, 3, 6]},
    stone: {walls: [0.15, 0.1, 0.75], roofs: [2, 5, 5, 3, 2]},
    mixed: {walls: [0.55, 0.35, 0.1], roofs: [0, 1, 2, 3, 4, 5, 6]},
  };
  /* Your house's own look (Settings › Your house › Your house): highlighted (the default: light blue,
   * a blue roof, so it stands out), or as built: its walls and roof. */
  const HOME_WALLS = {red_brick: '#b5583c', brown_brick: '#8f4a36', buff_brick: '#d4b07a', white_render: '#f6f4ee', cream_render: '#f1e3c4', stone: '#d8c79f', grey_stone: '#b0a595'};
  const HOME_ROOFS = {slate: ['#5f646b', '#474b51'], grey_tile: ['#7d8996', '#5f6a77'], red_tile: ['#d65a4c', '#ae4339'], brown_tile: ['#a3694c', '#83513b'], orange_tile: ['#ea8253', '#c8643c']};
  function homeLook() {
    const lk = CTX.look || {}, w = HOME_WALLS[lk.walls];
    if (!w) return null;
    return {wall: w, roof: HOME_ROOFS[lk.roof] || HOME_ROOFS.slate, brick: /brick/.test(lk.walls)};
  }
  function houseLook(id) {
    const st = HOUSE_STYLES[CTX.houses] || HOUSE_STYLES.brick, k = rnd(id, 1);
    const set = k < st.walls[0] ? BRICK_WALLS : k < st.walls[0] + st.walls[1] ? RENDER_WALLS : STONE_WALLS;
    return {wall: pick(set, rnd(id, 11)), roof: ROOFS[st.roofs[Math.floor(rnd(id, 2) * st.roofs.length) % st.roofs.length]]};
  }
  const CURTAINS = ['#c0392b', '#2e86c1', '#f4d03f', '#7d3c98', '#e8daef', '#d35400', '#1e8449', '#f5f5f5'];
  const DOOR_COLS = {red: '#b3261e', blue: '#1f4e8c', green: '#1e5b3a', black: '#1d1f22', white: '#f2f2f2', yellow: '#e3b505', grey: '#5f666d', wood: '#8a5a33', purple: '#5b2a6e'};
  const GARAGE_DOORS = ['#f2f2f2', '#e7e3da', '#2f5d3a', '#244a7a', '#8a8f96', '#7a5238'];
  const HOME = {walls: ['#e3f1fd', '#b7d8f5'], roof: ['#42a5f5', '#1e88e5'], flat: '#64b5f6'};
  const SHOPS = ['#e53935', '#1e88e5', '#43a047', '#fdd835', '#8e24aa', '#fb8c00', '#00897b', '#d81b60'];
  const CARS = ['#e53935', '#f5f5f5', '#212121', '#1e88e5', '#9e9e9e', '#fdd835', '#43a047', '#3949ab', '#fb8c00', '#cfd8dc'];
  const GREENS = [['#5fb04d', '#3e8b39', '#8fd170'], ['#4e9f43', '#357a31', '#7cc461'], ['#72bb57', '#4f9a3f', '#a3dc84'],
    ['#3f8f3d', '#2b6b2b', '#62b058'], ['#8cc04e', '#6a9a37', '#b5dc7c']];
  const ELEV = 35 * Math.PI / 180;  // how high above the ground it's looked at from
  const SE = Math.sin(ELEV), CE = Math.cos(ELEV);
  const PAVE = 2.8;  // the pavement each side of a street, m (narrower on a street with houses close: its "pv")
  const pv = (r) => r.pv || PAVE;

  function view(rot) {
    const a = (30 + 45 * ((rot || 0) % 8)) * Math.PI / 180, ca = Math.cos(a), sa = Math.sin(a);  // (rot: eighth turns)
    return {
      // screen x, y (y down) of a point x, y metres at height z
      p: (x, y, z = 0) => [x * ca - y * sa, -(x * sa + y * ca) * SE - z * CE],
      // how far away (bigger: further back, drawn first)
      d: (x, y) => x * sa + y * ca,
      // a direction turned to the screen: [across, away]
      n: (nx, ny) => [nx * ca - ny * sa, nx * sa + ny * ca],
      // which way shadows fall on the ground, per metre of height (the sun's behind, to the left)
      s: [(ca - 0.55 * sa) * 0.75, (-sa - 0.55 * ca) * 0.75],
      // the ground (z 0) to the screen, as an SVG transform: a road drawn in it with its width in
      // metres comes out as wide as it is across, seen at the angle (narrower running across the
      // screen than up it), so what's at its kerbs (parked cars, lamps, gardens) is at its kerbs
      m: `matrix(${ca.toFixed(5)} ${(-sa * SE).toFixed(5)} ${(-sa).toFixed(5)} ${(-ca * SE).toFixed(5)} 0 0)`,
    };
  }

  const f = (v) => (Math.round(v * 10) / 10).toString();
  const pts = (arr) => arr.map(([x, y]) => f(x) + ',' + f(y)).join(' ');
  const poly = (arr, fill, extra = '') => `<polygon points="${pts(arr)}" fill="${fill}"${extra}/>`;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  // a repeatable 0..1 for a building or place (so it looks the same every time)
  function rnd(a, b = 0, salt = 0) {
    let h = (Math.imul(Math.floor(a * 13) | 0, 73856093) ^ Math.imul(Math.floor(b * 17) | 0, 19349663) ^ Math.imul(salt + 1, 83492791)) >>> 0;
    h = Math.imul(h ^ (h >>> 15), 2246822519) >>> 0;
    h = Math.imul(h ^ (h >>> 13), 3266489917) >>> 0;
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }
  const pick = (arr, r) => arr[Math.floor(r * arr.length) % arr.length];

  /* The torn edge of the chunk: points every few metres round a rounded square, pulled in by a
   * wavy, jagged amount with the odd bite out of it, anticlockwise: [x, y, how deep the earth goes
   * there, how much of that is soil (the rest rock)]. The same for the same place. */
  function outline(H, seed) {
    const R = 34, step = 4, L = 2 * H - 2 * R, perim = 4 * L + 2 * Math.PI * R;
    const ph = [1, 2, 3, 4].map((i) => rnd(seed, i, 30 + i) * 6.28);
    // the rounded square's point and inward direction, s metres round it (anticlockwise from the bottom left)
    const at = (s) => {
      const seg = L + Math.PI * R / 2;
      const k = Math.floor(s / seg) % 4, t = s - k * seg;
      const c = [[-H + R, -H], [H, -H + R], [H - R, H], [-H, H - R]][k];  // where side k starts
      const d = [[1, 0], [0, 1], [-1, 0], [0, -1]][k];
      const inw = [-d[1], d[0]];  // (left of the way round: inwards)
      if (t <= L) return [c[0] + d[0] * t, c[1] + d[1] * t, inw[0], inw[1]];
      // the corner after side k: a quarter circle round its centre
      const cx = c[0] + d[0] * L + inw[0] * R, cy = c[1] + d[1] * L + inw[1] * R;
      const a0 = Math.atan2(-inw[1], -inw[0]), a = a0 + (t - L) / R;
      return [cx + Math.cos(a) * R, cy + Math.sin(a) * R, -Math.cos(a), -Math.sin(a)];
    };
    const out = [];
    for (let s = 0; s < perim - step / 2; s += step) {
      const [x, y, nx, ny] = at(s);
      const n = 0.5 + 0.24 * Math.sin(s / 43 + ph[0]) + 0.16 * Math.sin(s / 15 + ph[1]);
      let inset = 1.5 + 13 * Math.pow(Math.max(0, n), 1.6) + 2.6 * rnd(s, seed, 35);  // (jagged)
      const bite = Math.floor(s / 26);
      if (rnd(bite, seed, 36) < 0.1) inset += 7 * Math.sin(Math.PI * (s - bite * 26) / 26);
      const depth = 13 + 5 * Math.sin(s / 23 + ph[2]) + 7 * rnd(s, seed, 37);  // (a ragged underside)
      out.push([x + nx * inset, y + ny * inset, depth, 0.45 + 0.2 * Math.sin(s / 29 + ph[3])]);
    }
    return out;
  }

  function insideRingExact(x, y, ring) {
    let hit = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) hit = !hit;
    }
    return hit;
  }
  /* Whether a point's inside a ring. The island's edge (hundreds of points) is asked tens of
   * thousands of times a drawing, so a ring asked often enough gets a grid: each cell inside,
   * outside, or on the edge (only those are worked out exactly), the same answers, much sooner.
   * Kept per ring (a scene's own arrays, which are never changed), so it lasts between drawings. */
  const RINGS = new WeakMap();
  function insideRing(x, y, ring) {
    if (ring.length < 12) return insideRingExact(x, y, ring);
    let t = RINGS.get(ring);
    if (!t) RINGS.set(ring, t = {n: 0, g: null});
    if (!t.g && ++t.n > 48) t.g = ringGrid(ring);
    if (t.g) {
      const g = t.g, cx = Math.floor((x - g.x0) / g.c), cy = Math.floor((y - g.y0) / g.c);
      if (cx < 0 || cy < 0 || cx >= g.nx || cy >= g.ny) return false;
      const v = g.cells[cy * g.nx + cx];
      if (v !== 2) return v === 1;
    }
    return insideRingExact(x, y, ring);
  }
  function ringGrid(ring) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of ring) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
    const c = Math.max(0.5, Math.sqrt(((x1 - x0) * (y1 - y0)) / 160000)), nx = Math.ceil((x1 - x0) / c) + 1, ny = Math.ceil((y1 - y0) / c) + 1;
    const cells = new Uint8Array(nx * ny);
    // (the cells an edge passes through, or near: worked out exactly)
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [ax, ay] = ring[j], [bx, by] = ring[i];
      const steps = Math.max(1, Math.ceil(Math.hypot(bx - ax, by - ay) / (c * 0.5)));
      for (let k = 0; k <= steps; k++) {
        const px = ax + (bx - ax) * k / steps, py = ay + (by - ay) * k / steps;
        const gx = Math.floor((px - x0) / c), gy = Math.floor((py - y0) / c);
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const ux = gx + dx, uy = gy + dy;
          if (ux >= 0 && uy >= 0 && ux < nx && uy < ny) cells[uy * nx + ux] = 2;
        }
      }
    }
    // (the rest: one line across each row of cells, inside between its crossings)
    const xs = [];
    for (let gy = 0; gy < ny; gy++) {
      const y = y0 + (gy + 0.5) * c;
      xs.length = 0;
      for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const [xi, yi] = ring[i], [xj, yj] = ring[j];
        if ((yi > y) !== (yj > y)) xs.push((xj - xi) * (y - yi) / (yj - yi) + xi);
      }
      xs.sort((p, q) => p - q);
      for (let gx = 0, k = 0; gx < nx; gx++) {
        const x = x0 + (gx + 0.5) * c;
        while (k < xs.length && xs[k] <= x) k++;
        // (inside: an odd number of crossings to the right, as insideRingExact counts them)
        if (cells[gy * nx + gx] !== 2 && (xs.length - k) % 2 === 1) cells[gy * nx + gx] = 1;
      }
    }
    return {x0, y0, c, nx, ny, cells};
  }

  // a colour between two (t 0..1)
  function mix(a, b, t) {
    const pa = [1, 3, 5].map((i) => parseInt(a.slice(i, i + 2), 16));
    const pb = [1, 3, 5].map((i) => parseInt(b.slice(i, i + 2), 16));
    return '#' + pa.map((v, i) => Math.round(v + (pb[i] - v) * t).toString(16).padStart(2, '0')).join('');
  }

  function centroid(p) {
    let a = 0, x = 0, y = 0;
    for (let i = 0; i < p.length; i++) {
      const [x1, y1] = p[i], [x2, y2] = p[(i + 1) % p.length], c = x1 * y2 - x2 * y1;
      a += c; x += (x1 + x2) * c; y += (y1 + y2) * c;
    }
    if (Math.abs(a) < 1e-6) return [p.reduce((s, q) => s + q[0], 0) / p.length, p.reduce((s, q) => s + q[1], 0) / p.length];
    return [x / (3 * a), y / (3 * a)];
  }

  // How lit a face is from its outward direction (0 lit .. 1 shaded): light from the left
  function shadeOf(V, nx, ny) {
    const [ax, aw] = V.n(nx, ny), len = Math.hypot(ax, aw) || 1;
    return Math.max(0, Math.min(1, (ax / len + 1) / 2));
  }

  /* The walls of a footprint (anticlockwise) that face the viewer, back ones first:
   * [{d, svg, p, q, len}]. extraTop[i]: a point above edge i's top (a gable). deco(p, q, len, lit)
   * adds windows and doors on a wall. */
  function walls(V, ring, z0, z1, cols, extraTop, deco) {
    const out = [];
    for (let i = 0; i < ring.length; i++) {
      const p = ring[i], q = ring[(i + 1) % ring.length];
      const [, aw] = V.n(q[1] - p[1], -(q[0] - p[0]));
      if (aw >= -1e-6) continue;  // facing away
      const t = shadeOf(V, q[1] - p[1], -(q[0] - p[0]));
      const shade = mix(cols[0], cols[1], t);
      const face = [V.p(p[0], p[1], z0), V.p(q[0], q[1], z0), V.p(q[0], q[1], z1), V.p(p[0], p[1], z1)];
      if (extraTop && extraTop[i]) face.splice(3, 0, extraTop[i]);
      let svg = poly(face, shade, ` stroke="${mix(shade, '#000000', 0.1)}" stroke-width=".25" stroke-linejoin="round"`);
      const len = Math.hypot(q[0] - p[0], q[1] - p[1]);
      if (deco) svg += deco(p, q, len, t, i);
      out.push({d: V.d((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), svg});
    }
    return out.sort((a, b) => b.d - a.d).map((w) => w.svg).join('');
  }

  // A rectangle on a wall, from along a to b (0..1) and z0 to z1, in a colour
  function onWall(V, p, q, a, b, z0, z1, fill) {
    const at = (t, z) => V.p(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, z);
    return poly([at(a, z0), at(b, z0), at(b, z1), at(a, z1)], fill);
  }

  // Windows on a wall: rows (one a storey from z0, each storey sh high), every `every` m
  /* What's being drawn now: night (lights on in windows), how likely a window in the building
   * being drawn is lit (CTX.lit: 0..1), and whether your house's chimney smokes (someone's home). */
  const CTX = {night: false, lit: 0, smoke: false, seed: 0, season: 'summer', snow: false, wet: false, windy: false, hail: false, leaves: 0,
    house: false, hour: 12, weekday: true, temp: null, look: null, number: '', home: null, steam: 0};
  // (ids for the gradients and clips: the same each time it's drawn, so a layer that hasn't changed is left alone)
  let IDS = 0;
  const uid = (k) => k + (++IDS).toString(36);
  const SNOW = '#f2f5f9';
  // (snow whitens things; a frost, below 5°C, just rimes them)
  const snowy = (c, k = 0.8) => (CTX.snow ? mix(c, SNOW, k) : CTX.frost ? mix(c, '#e3edf2', k * 0.5) : c);
  // the season, from the month (Northern Hemisphere): trees turn in autumn, go bare-ish in winter,
  // and some blossom in spring
  function season(month) {
    return [2, 3, 4].includes(month) ? 'spring' : [5, 6, 7].includes(month) ? 'summer' : [8, 9, 10].includes(month) ? 'autumn' : 'winter';
  }
  const AUTUMN = [['#e8a33c', '#c27a22', '#f6c768'], ['#d9672e', '#a84a1f', '#f08f55'], ['#c9442f', '#94301f', '#e56a52'], ['#d8b43a', '#a8891f', '#f0d46a']];
  const WINTER = [['#8f8a6c', '#6e6a52', '#a8a386'], ['#7f7a63', '#615d4a', '#9a957b']];
  const BLOSSOM = [['#f4b6cf', '#d98aac', '#fbd6e4'], ['#f7f1f4', '#dcc9d2', '#ffffff']];
  const LIGHT = '#ffd36b', LIGHT2 = '#ffe9a8';  // (kept bright at night: see nightTint)

  function windows(V, p, q, len, z0, storeys, sh, ww, wh, every, lit, skipMid) {
    const n = Math.floor((len - 0.8) / every);
    if (n < 1 || len < 2.2) return '';
    const glass = mix(C.glassLit, C.glass, lit);
    let svg = '';
    for (let s = 0; s < storeys; s++) {
      const zb = z0 + s * sh + (sh - wh) * 0.55;
      for (let j = 0; j < n; j++) {
        if (skipMid && s === 0 && j === Math.floor(n / 2)) continue;
        const c = (j + 0.5) / n, half = ww / 2 / len;
        const on = CTX.night && CTX.lit > 0 && rnd(p[0] + c * 7, p[1] + s * 3, CTX.seed + j) < CTX.lit;
        svg += onWall(V, p, q, c - half, c + half, zb, zb + wh, on ? (lit > 0.5 ? LIGHT : LIGHT2) : glass);
        if (CTX.house) svg += windowBits(V, p, q, c, half, zb, wh, s, on, rnd(p[0] + c * 11, p[1] + s * 5, CTX.seed + j + 500));
      }
    }
    return svg;
  }

  // A house's window's odds and ends: curtains half drawn, a window box of flowers under some on
  // the ground floor, the odd cat on a sill, and at night a TV flickering in a few lit rooms
  function windowBits(V, p, q, c, half, zb, wh, storey, lit, k) {
    let s = '';
    const at = (t, z) => V.p(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, z);
    if (k < 0.32) {
      const col = CURTAINS[Math.floor(k * 100) % CURTAINS.length], w = half * 0.42;
      s += onWall(V, p, q, c - half, c - half + w, zb, zb + wh, col) + onWall(V, p, q, c + half - w, c + half, zb, zb + wh, col);
    }
    if (storey === 0 && k > 0.86 && !CTX.snow) {
      s += onWall(V, p, q, c - half - 0.02, c + half + 0.02, zb - 0.28, zb, '#7a5a3a');
      if (CTX.season !== 'winter') for (let i = 0; i < 4; i++) { const pt = at(c - half * 0.75 + half * 0.5 * i, zb + 0.02); s += `<circle cx="${f(pt[0])}" cy="${f(pt[1])}" r=".14" fill="${FLOWERS[(i + Math.floor(k * 50)) % FLOWERS.length]}"/>`; }
    }
    if (k > 0.5 && k < 0.53) {
      const b = at(c, zb + 0.02), col = k < 0.515 ? '#2f2f33' : '#d99a4e';
      s += `<ellipse cx="${f(b[0])}" cy="${f(b[1] - 0.16)}" rx=".2" ry=".16" fill="${col}"/><circle cx="${f(b[0] + 0.14)}" cy="${f(b[1] - 0.36)}" r=".12" fill="${col}"/>`
        + `<path d="M${f(b[0] + 0.05)} ${f(b[1] - 0.42)}l.04 -.12l.05 .09zM${f(b[0] + 0.16)} ${f(b[1] - 0.45)}l.06 -.11l.03 .1z" fill="${col}"/>`;
    }
    if (lit && k > 0.7 && k < 0.8 && CTX.tv-- > 0) {
      const pts = [at(c - half * 0.8, zb + wh * 0.1), at(c + half * 0.8, zb + wh * 0.1), at(c + half * 0.8, zb + wh * 0.9), at(c - half * 0.8, zb + wh * 0.9)];
      s += (`<polygon points="${pts.map((q2) => f(q2[0]) + ',' + f(q2[1])).join(' ')}" fill="rgb(140,180,255)" opacity=".15"><animate attributeName="opacity" values=".1;.45;.2;.5;.15;.35" dur="${(2 + k * 3).toFixed(1)}s" repeatCount="indefinite"/></polygon>`);
    }
    return s;
  }

  // Brick (mortar lines) or render (a pebble-dash speckle) on a wall, faintly
  /* Brickwork in stretcher bond, as British houses are: courses of bricks with light mortar between,
   * each course's joints half a brick along from the last, a darker plinth at the bottom, and the
   * odd brick a shade off. (Bricks drawn bigger than life, so they read on the map: 1 m by 0.4 m.)
   * gable: the height of a gable over the wall (an end wall), so the brickwork goes up into it.
   * All the mortar as one path, so a wall is a few shapes, not hundreds. */
  const COURSE = 0.4, BRICK_L = 1.0;
  function wallTexture(V, p, q, len, h, shade, brick, seed, gable = 0) {
    if (len < 1.5) return '';  // (drawn once, in a still layer: kept in lite mode too)
    const at = (t, z) => V.p(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, z);
    const top = (t) => (gable ? h + gable * (1 - Math.abs(2 * t - 1)) : h);
    let s = '';
    if (brick) {
      const mortar = mix(shade, '#efe6d8', 0.6), joints = len * h < 140;  // (a big block: courses only)
      s += poly([at(0, 0), at(1, 0), at(1, COURSE), at(0, COURSE)], mix(shade, '#000000', 0.14));
      // (the odd brick a shade darker or lighter)
      for (let i = 0, n = Math.min(16, Math.round(len * h * 0.3)); i < n; i++) {
        const row = 1 + Math.floor(rnd(i, seed, 66) * Math.max(1, (h - COURSE * 2) / COURSE)), off = row % 2 ? BRICK_L / 2 : 0;
        const j = Math.floor(rnd(seed, i, 65) * len / BRICK_L), t0 = (off + j * BRICK_L) / len, t1 = Math.min(1, t0 + BRICK_L / len), z = row * COURSE;
        if (t0 >= 1 || z + COURSE > h) continue;
        s += poly([at(t0, z), at(t1, z), at(t1, z + COURSE), at(t0, z + COURSE)], mix(shade, rnd(seed, i, 67) < 0.5 ? '#000000' : '#ffffff', 0.1));
      }
      let d = '';
      for (let row = 1, z = COURSE; z < h + gable - 0.15; row++, z += COURSE) {
        // (a course's bed joint: across the wall, or the part of the gable this high)
        const k = gable && z > h ? (z - h) / gable : 0, t0 = k / 2, t1 = 1 - k / 2;
        if (t1 - t0 < 0.02) break;
        const a = at(t0 + 0.004, z), b = at(t1 - 0.004, z);
        d += `M${f(a[0])} ${f(a[1])}L${f(b[0])} ${f(b[1])}`;
        if (!joints) continue;
        // (and the joints between the bricks in the course below it, staggered)
        for (let u = (row % 2 ? BRICK_L / 2 : 0) + BRICK_L; u < len - 0.15; u += BRICK_L) {
          const tt = u / len;
          if (top(tt) < z) continue;
          const b0 = at(tt, z - COURSE);
          d += `M${f(b0[0])} ${f(b0[1])}v${f(-COURSE * CE)}`;
        }
      }
      if (d) s += `<path d="${d}" fill="none" stroke="${mortar}" stroke-width=".08" stroke-linecap="butt"/>`;
    } else if (rnd(seed, 1, 62) < 0.5) {
      const col = mix(shade, '#000000', 0.16), n = Math.min(24, Math.round(len * h * 0.35));
      for (let i = 0; i < n; i++) { const a = at(0.04 + 0.92 * rnd(seed, i, 63), 0.2 + (h - 0.4) * rnd(i, seed, 64)); s += `<circle cx="${f(a[0])}" cy="${f(a[1])}" r=".07" fill="${col}"/>`; }
    }
    return s;
  }

  function gableRoof(V, rect, h, rh, roof, hip) {
    const [A, B, Cc, D] = rect, top = h + rh;
    const lng = Math.hypot(B[0] - A[0], B[1] - A[1]), sh = Math.hypot(Cc[0] - B[0], Cc[1] - B[1]);
    const ux = (B[0] - A[0]) / lng, uy = (B[1] - A[1]) / lng;
    let Ra = [(D[0] + A[0]) / 2, (D[1] + A[1]) / 2], Rb = [(B[0] + Cc[0]) / 2, (B[1] + Cc[1]) / 2];
    if (hip) {
      const inset = Math.min(sh / 2, lng / 2 - 0.3);
      Ra = [Ra[0] + ux * inset, Ra[1] + uy * inset]; Rb = [Rb[0] - ux * inset, Rb[1] - uy * inset];
    }
    const faces = [[A, B, Rb, Ra], [Cc, D, Ra, Rb]];
    if (hip) faces.push([B, Cc, Rb], [D, A, Ra]);
    const svg = faces.map((s) => {
      const t = shadeOf(V, s[1][1] - s[0][1], -(s[1][0] - s[0][0]));
      const [, aw] = V.n(s[1][1] - s[0][1], -(s[1][0] - s[0][0]));
      const col = mix(roof[0], roof[1], Math.min(1, t * 0.6 + (aw > 0 ? 0.4 : 0)));
      const face = s.map((pt, i) => V.p(pt[0], pt[1], i < 2 ? h : top));
      return [V.d((s[0][0] + s[1][0]) / 2, (s[0][1] + s[1][1]) / 2), poly(face, col, ` stroke="${mix(col, '#000000', 0.15)}" stroke-width=".3" stroke-linejoin="round"`)];
    }).sort((a, b) => b[0] - a[0]).map((x) => x[1]).join('');
    const r1 = V.p(Ra[0], Ra[1], top), r2 = V.p(Rb[0], Rb[1], top);
    return {svg: svg + `<line x1="${f(r1[0])}" y1="${f(r1[1])}" x2="${f(r2[0])}" y2="${f(r2[1])}" stroke="${roof[1]}" stroke-width=".5"/>`,
      top: [(r1[0] + r2[0]) / 2, Math.min(r1[1], r2[1])], Ra, Rb, ux, uy, sh};
  }

  // A box: centre, angle (radians), length, width, from z0 to z1, walls [lit, shaded], top colour
  function box(V, cx, cy, ang, L, W, z0, z1, cols, topCol) {
    const ux = Math.cos(ang), uy = Math.sin(ang), vx = -uy, vy = ux;
    const ring = [[cx - ux * L / 2 - vx * W / 2, cy - uy * L / 2 - vy * W / 2], [cx + ux * L / 2 - vx * W / 2, cy + uy * L / 2 - vy * W / 2],
      [cx + ux * L / 2 + vx * W / 2, cy + uy * L / 2 + vy * W / 2], [cx - ux * L / 2 + vx * W / 2, cy - uy * L / 2 + vy * W / 2]];
    return walls(V, ring, z0, z1, cols) + poly(ring.map(([x, y]) => V.p(x, y, z1)), topCol, ` stroke="${mix(topCol, '#000000', 0.12)}" stroke-width=".2"`);
  }

  // (your windows at night: as many lit as your rooms' lights are on, when they're set; else lit while someone's home)
  const homeLitShare = () => ((CTX.home || {}).lit != null ? CTX.home.lit : CTX.homeLit ? 0.85 : 0);

  function house(V, b, isHome) {
    const id = b.id || 0, h = b.h || 5.8;
    // (at night: your house lit if someone's home, dark if not; about a third of the others lit)
    CTX.lit = isHome ? homeLitShare() : (rnd(id, 40) < 0.55 ? 0.45 : 0);
    CTX.seed = id % 997;
    const storeys = Math.max(1, Math.round(h / 2.9)), sh = h / storeys;
    const own = isHome ? homeLook() : null, plain = isHome && !own;  // (plain: your house highlighted)
    const lk = own || houseLook(id), wall = plain ? HOME.walls[0] : lk.wall;
    const cols = plain ? HOME.walls : [wall, mix(wall, '#000000', 0.16)];
    const roof = (plain ? HOME.roof : lk.roof).map((c) => snowy(c, isHome ? 0.6 : 0.8));
    const hip = rnd(id, 3) < 0.38;
    const rect = b.rect, [A, B, Cc] = rect;
    const lng = Math.hypot(B[0] - A[0], B[1] - A[1]), short = Math.hypot(Cc[0] - B[0], Cc[1] - B[1]);
    const rh = b.rh || Math.min(4.5, Math.max(1.5, short * 0.38));
    const Ra = [(rect[3][0] + A[0]) / 2, (rect[3][1] + A[1]) / 2], Rb = [(B[0] + Cc[0]) / 2, (B[1] + Cc[1]) / 2];
    const gables = hip ? null : [null, V.p(Rb[0], Rb[1], h + rh), null, V.p(Ra[0], Ra[1], h + rh)];
    let doorDone = false;
    const brick = !plain && (own ? own.brick : BRICK.has(wall)), hh = CTX.home || {};
    const deco = (p, q, len, lit, i) => {
      const tex = plain ? '' : wallTexture(V, p, q, len, h, mix(cols[0], cols[1], lit), brick, id + i, gables && i % 2 === 1 ? rh : 0);
      CTX.house = true;
      try {
        if (i % 2 === 1) return tex + (len > 4.5 ? windows(V, p, q, len, 0, storeys, sh, 1.0, 1.15, 3.4, lit) : '');  // (the ends)
        let s = tex + windows(V, p, q, len, 0, storeys, sh, 1.15, 1.25, 3.0, lit, !doorDone);
        if (!doorDone) {
          const half = 0.5 / len, look = isHome ? (CTX.look || {}) : {};
          // (your door: your colour; open while your door sensor says so, lit inside at night)
          const open = isHome && hh.door;
          const col = open ? (CTX.night ? LIGHT : '#2a211b') : look.door && DOOR_COLS[look.door] ? DOOR_COLS[look.door] : C.door;
          s += onWall(V, p, q, 0.5 - half, 0.5 + half, 0, 2.1, col);
          if (isHome && look.plate !== false && CTX.number) {
            // (its number on a plate beside it)
            const a = V.p(p[0] + (q[0] - p[0]) * (0.5 + half + 0.35 / len), p[1] + (q[1] - p[1]) * (0.5 + half + 0.35 / len), 1.7);
            s += `<rect x="${f(a[0] - 0.32)}" y="${f(a[1] - 0.2)}" width=".64" height=".4" rx=".06" fill="#fafafa" stroke="#37474f" stroke-width=".04"/>`
              + `<text x="${f(a[0])}" y="${f(a[1] + 0.12)}" font-size=".32" font-family="sans-serif" font-weight="700" fill="#263238" text-anchor="middle">${esc(String(CTX.number).slice(0, 4))}</text>`;
          }
          doorDone = true;
        }
        return s;
      } finally { CTX.house = false; }
    };
    let svg = walls(V, rect, 0, h, cols, gables, deco);
    const r = gableRoof(V, rect, h, rh, roof, hip);
    // a chimney on some, near one end of the ridge
    let chim = '';
    if ((isHome || rnd(id, 4) < 0.45) && lng > 5) {
      const e = rnd(id, 5) < 0.5 ? 1 : -1, t = 0.3;
      const cx = (r.Ra[0] + r.Rb[0]) / 2 + r.ux * e * lng * t, cy = (r.Ra[1] + r.Rb[1]) / 2 + r.uy * e * lng * t;
      chim = box(V, cx, cy, Math.atan2(r.uy, r.ux), 0.8, 0.6, h + rh * 0.4, h + rh + 0.8, [mix(cols[0], '#9a6b55', 0.5), mix(cols[1], '#6f4b3c', 0.5)], '#6d5a50');
      // someone's home: smoke from the chimney (by day; at night the lights say so)
      if (isHome && CTX.smoke) {
        const t = V.p(cx, cy, h + rh + 1);
        let sm = '';
        for (let k = 0; k < 3; k++) {
          sm += `<circle cx="${f(t[0])}" cy="${f(t[1])}" r="1" fill="#f2f2f2" opacity="0">`
            + `<animate attributeName="cy" from="${f(t[1])}" to="${f(t[1] - 9)}" dur="3.6s" begin="${k * 1.2}s" repeatCount="indefinite"/>`
            + `<animate attributeName="cx" from="${f(t[0])}" to="${f(t[0] + 2.5)}" dur="3.6s" begin="${k * 1.2}s" repeatCount="indefinite"/>`
            + `<animate attributeName="r" from=".7" to="2.6" dur="3.6s" begin="${k * 1.2}s" repeatCount="indefinite"/>`
            + `<animate attributeName="opacity" values="0;.85;0" dur="3.6s" begin="${k * 1.2}s" repeatCount="indefinite"/></circle>`;
        }
        chim += sm;
      }
    }
    // a frosty morning: steam from a vent on some roofs (the boilers going)
    if (CTX.frost && !CTX.night && CTX.hour < 11 && CTX.steam > 0 && !isHome && rnd(id, 61) < 0.3) {
      CTX.steam--;
      const vx = (r.Ra[0] + r.Rb[0]) / 2 - r.ux * lng * 0.2, vy = (r.Ra[1] + r.Rb[1]) / 2 - r.uy * lng * 0.2, t = V.p(vx, vy, h + rh * 0.7 + 0.4);
      let st = `<line x1="${f(t[0])}" y1="${f(t[1] + 0.4)}" x2="${f(t[0])}" y2="${f(t[1])}" stroke="#7d848c" stroke-width=".18"/>`, puff = '';
      for (let k = 0; k < 2; k++) {
        puff += `<circle cx="${f(t[0])}" cy="${f(t[1])}" r=".5" fill="#ffffff" opacity="0"><animate attributeName="cy" from="${f(t[1])}" to="${f(t[1] - 5)}" dur="4s" begin="${k * 2}s" repeatCount="indefinite"/>`
          + `<animate attributeName="r" from=".4" to="1.8" dur="4s" begin="${k * 2}s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;.7;0" dur="4s" begin="${k * 2}s" repeatCount="indefinite"/></circle>`;
      }
      chim += st + puff;
    }
    // (the chimney drawn before the roof if it's behind the ridge from here, after it if in front)
    svg += r.svg + roofBits(V, b, rect, h, rh, r, isHome, cols, roof) + chim;
    return {svg, top: r.top};
  }

  /* On the roof face that faces you: your solar panels (glinting while they produce), others'
   * skylights, dormers and satellite dishes; Christmas lights along the eaves in December */
  function roofBits(V, b, rect, h, rh, r, isHome, cols, roof) {
    const [A, B, Cc, D] = rect, id = b.id || 0;
    const [, aw] = V.n(B[1] - A[1], -(B[0] - A[0]));
    // (the face's eave P0→P1 and its ridge Q0→Q1)
    const [P0, P1, Q0, Q1] = aw < 0 ? [A, B, r.Ra, r.Rb] : [Cc, D, r.Rb, r.Ra];
    const FP = (tt, u, dz = 0) => {
      const ex = P0[0] + (P1[0] - P0[0]) * tt, ey = P0[1] + (P1[1] - P0[1]) * tt, rx = Q0[0] + (Q1[0] - Q0[0]) * tt, ry = Q0[1] + (Q1[1] - Q0[1]) * tt;
      return V.p(ex + (rx - ex) * u, ey + (ry - ey) * u, h + rh * u + dz);
    };
    const quad = (t0, t1, u0, u1, dz = 0.05) => [FP(t0, u0, dz), FP(t1, u0, dz), FP(t1, u1, dz), FP(t0, u1, dz)];
    const len = Math.hypot(P1[0] - P0[0], P1[1] - P0[1]);
    let s = '';
    if (isHome && CTX.energy && CTX.energy.solar !== null && CTX.energy.solar !== undefined) {
      s += poly(quad(0.1, 0.9, 0.12, 0.8), '#1f3558', ' stroke="#9bb6d8" stroke-width=".12"');
      for (let k = 1; k < 5; k++) { const a = FP(0.1 + 0.16 * k, 0.12, 0.06), c = FP(0.1 + 0.16 * k, 0.8, 0.06); s += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(c[0])}" y2="${f(c[1])}" stroke="#5c7fa8" stroke-width=".06"/>`; }
      { const a = FP(0.1, 0.46, 0.06), c = FP(0.9, 0.46, 0.06); s += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(c[0])}" y2="${f(c[1])}" stroke="#5c7fa8" stroke-width=".06"/>`; }
      if (CTX.energy.solar && !CTX.night) s += poly(quad(0.1, 0.9, 0.12, 0.8, 0.07), '#ffffff', ' opacity="0"').replace('/>', '><animate attributeName="opacity" values="0;0;.55;0" keyTimes="0;.6;.75;1" dur="4s" repeatCount="indefinite"/></polygon>');
    } else if (!isHome) {
      if (rnd(id, 31) < 0.22) s += poly(quad(0.28, 0.4, 0.3, 0.62), '#3d5a78', ' stroke="#e0e0e0" stroke-width=".1"');
      if (rnd(id, 32) < 0.14 && rh >= 2.2 && len > 6) {
        // a dormer: a little wall with a window, and its roof back to the slope
        const zt = h + rh * 0.78, base = (tt) => FP(tt, 0.18), up = (tt) => { const q = base(tt); return [q[0], q[1] - (zt - (h + rh * 0.18)) * CE]; };
        s += poly([base(0.4), base(0.6), up(0.6), up(0.4)], cols[0], ` stroke="${mix(cols[0], '#000000', 0.15)}" stroke-width=".1"`);
        const wi = (tt, k) => { const a = base(tt), c = up(tt); return [a[0] + (c[0] - a[0]) * k, a[1] + (c[1] - a[1]) * k]; };
        s += poly([wi(0.44, 0.2), wi(0.56, 0.2), wi(0.56, 0.75), wi(0.44, 0.75)], CTX.night && rnd(id, 33) < 0.5 ? LIGHT : C.glass);
        s += poly([up(0.38), up(0.62), FP(0.62, 0.78), FP(0.38, 0.78)], roof[1]);
      }
      if (rnd(id, 34) < 0.1) {
        const a = FP(0.86, 0.5, 0.3), c = FP(0.86, 0.5);
        s += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(c[0])}" y2="${f(c[1])}" stroke="#9aa0a6" stroke-width=".08"/><ellipse cx="${f(a[0])}" cy="${f(a[1])}" rx=".45" ry=".38" fill="#d3d7db" stroke="#9aa0a6" stroke-width=".06"/>`;
      }
    }
    if (CTX.occ && CTX.occ.cny && (isHome || rnd(id, 37) < 0.35)) {
      // red lanterns hanging from the eaves (lit at night)
      const n = Math.max(2, Math.min(4, Math.floor(len / 3)));
      for (let k = 1; k <= n; k++) {
        const q = FP(k / (n + 1), 0, -0.2), cy = q[1] + 1.1;
        s += `<line x1="${f(q[0])}" y1="${f(q[1])}" x2="${f(q[0])}" y2="${f(cy - 0.45)}" stroke="#5d4037" stroke-width=".06"/>`
          + (CTX.night ? `<circle cx="${f(q[0])}" cy="${f(cy)}" r="1.1" fill="rgb(255,90,60)" opacity=".25"/>` : '')
          + `<ellipse cx="${f(q[0])}" cy="${f(cy)}" rx=".62" ry=".7" fill="${CTX.night ? 'rgb(255,70,50)' : 'rgb(214,40,40)'}"/>`
          + `<rect x="${f(q[0] - 0.22)}" y="${f(cy - 0.54)}" width=".44" height=".1" fill="rgb(240,190,60)"/><rect x="${f(q[0] - 0.22)}" y="${f(cy + 0.44)}" width=".44" height=".1" fill="rgb(240,190,60)"/>`
          + `<line x1="${f(q[0])}" y1="${f(cy + 0.54)}" x2="${f(q[0])}" y2="${f(cy + 0.85)}" stroke="rgb(240,190,60)" stroke-width=".08"/>`;
      }
    }
    // lights along the eaves: Christmas (each house its own: colours, warm white, icicles, blue
    // and white), Halloween (orange and purple) and Valentine's (pink and red hearts)
    const o = CTX.occ || {};
    const style = o.xmas && (isHome || rnd(id, 35) < 0.4) ? ['multi', 'warm', 'icicle', 'blue'][Math.floor(rnd(id, 38) * 4)]
      : o.halloween && (isHome || rnd(id, 39) < 0.3) ? 'spooky' : o.valentines && (isHome || rnd(id, 39) < 0.22) ? 'love' : null;
    if (style) s += eaveLights(FP, len, id, style);
    return s;
  }

  const EAVE = {warm: ['rgb(255,226,150)'], icicle: ['rgb(235,245,255)'], blue: ['rgb(90,160,255)', 'rgb(235,245,255)'],
    spooky: ['rgb(255,140,30)', 'rgb(170,90,230)'], love: ['rgb(255,80,140)', 'rgb(230,40,60)', 'rgb(255,170,200)']};
  function eaveLights(FP, len, id, style) {
    const cols = style === 'multi' ? XMAS : EAVE[style], n = Math.max(3, Math.floor(len / 0.55)), night = CTX.night;
    const w0 = FP(0, 0, -0.1), w1 = FP(1, 0, -0.1);
    let s = `<line x1="${f(w0[0])}" y1="${f(w0[1])}" x2="${f(w1[0])}" y2="${f(w1[1])}" stroke="#2e3b2f" stroke-width=".05" opacity=".7"/>`;
    for (let k = 0; k <= n; k++) {
      const q = FP(k / n, 0, -0.1), col = cols[(k + id) % cols.length];
      const tw = night && k % 3 === 0 ? `><animate attributeName="opacity" values="1;.25;1" dur="${(1 + rnd(id, k, 36)).toFixed(1)}s" repeatCount="indefinite"/></` : null;
      if (style === 'icicle') {
        // (strands hanging down, longer and shorter)
        const L = 0.4 + ((k * 7 + id) % 3) * 0.35;
        s += `<line x1="${f(q[0])}" y1="${f(q[1])}" x2="${f(q[0])}" y2="${f(q[1] + L)}" stroke="${col}" stroke-width=".13" stroke-linecap="round"${tw ? tw + 'line>' : '/>'}`;
      } else if (style === 'love') {
        const hx = q[0], hy = q[1] + 0.15;
        s += `<path d="M${f(hx)} ${f(hy + 0.22)}c-.35 -.26 -.5 -.42 -.5 -.6c0 -.17 .14 -.28 .28 -.28c.11 0 .19 .06 .22 .14c.03 -.08 .11 -.14 .22 -.14c.14 0 .28 .11 .28 .28c0 .18 -.15 .34 -.5 .6z" fill="${col}"${tw ? tw + 'path>' : '/>'}`;
      } else {
        s += `<circle cx="${f(q[0])}" cy="${f(q[1])}" r="${night ? '.26' : '.22'}" fill="${col}"${tw ? tw + 'circle>' : '/>'}`;
      }
    }
    if (night) {
      const m = FP(0.5, 0, -0.1), glow = style === 'spooky' ? 'rgb(255,150,60)' : style === 'love' ? 'rgb(255,110,170)' : style === 'blue' || style === 'icicle' ? 'rgb(170,210,255)' : 'rgb(255,200,120)';
      s += `<ellipse cx="${f(m[0])}" cy="${f(m[1])}" rx="${f(len * 0.6)}" ry="1.4" fill="${glow}" opacity=".14"/>`;
    }
    return s;
  }

  function block(V, b, isHome) {
    const id = b.id || 0, h = b.h || 8, k = b.k;
    CTX.lit = isHome ? homeLitShare() : k === 'industrial' ? 0.1 : k === 'flats' ? 0.5 : 0.3;
    CTX.seed = id % 997;
    const lm = isHome ? null : b.lm;
    const own = isHome ? homeLook() : null;
    const set = own ? [own.wall, mix(own.wall, '#000000', 0.16), own.roof[1]] : isHome ? [HOME.walls[0], HOME.walls[1], HOME.flat] : lm === 'church' ? ['#e2d8c6', '#bfb29c', '#6b6f75']
      : lm === 'school' ? ['#f0dcc4', '#d1b99f', '#8b9196'] : lm === 'pub' ? ['#f3ead6', '#d7c8a8', '#5f646b']
      : ['flats', 'civic', 'large'].includes(k) && (CTX.houses || 'brick') === 'brick' && rnd(id, 3) < 0.6 ? (() => { const w = pick(BRICK_WALLS.slice(0, 8), rnd(id, 4)); return [w, mix(w, '#000000', 0.16), pick(['#7d8996', '#5f646b', '#8f939a'], rnd(id, 5))]; })()
      : pick(KIND[k] || KIND.large, rnd(id, 1));
    const cols = [set[0], set[1]];
    const storeys = Math.max(1, Math.round(h / 3.1)), sh = h / storeys;
    const shop = lm === 'pub' ? '#2e5d3a' : k === 'commercial' && !lm ? pick(SHOPS, rnd(id, 6)) : null;
    const deco = (p, q, len, lit) => {
      if (k === 'small') return '';
      if (k === 'garage') {
        // lock-ups: a row of up-and-over doors
        const n = Math.floor(len / 2.8);
        let s = '';
        for (let j = 0; j < n; j++) {
          const c = (j + 0.5) / n, hw = 1.15 / len, col = pick(GARAGE_DOORS, rnd(id, j, 66));
          s += onWall(V, p, q, c - hw, c + hw, 0, Math.min(2.05, h - 0.3), col);
          for (let z = 0.4; z < Math.min(2.05, h - 0.3); z += 0.45) s += onWall(V, p, q, c - hw, c + hw, z, z + 0.04, mix(col, '#000000', 0.15));
        }
        return s;
      }
      if (k === 'industrial') return windows(V, p, q, len, h * 0.62, 1, h * 0.3, 2.4, 0.9, 6, lit);
      if (shop) {
        // a shop front: glass below, a coloured fascia, then windows above
        let s = onWall(V, p, q, 0.04, 0.96, 0.3, 2.6, mix(C.glassLit, C.glass, lit)) + onWall(V, p, q, 0, 1, 2.6, 3.3, mix(shop, '#000000', lit * 0.2));
        if (storeys > 1) s += windows(V, p, q, len, 3.3, storeys - 1, (h - 3.3) / (storeys - 1), 1.4, 1.4, 3.2, lit);
        return s;
      }
      return ((own ? own.brick : BRICK.has(set[0]) && !isHome) ? wallTexture(V, p, q, len, h, mix(cols[0], cols[1], lit), true, id) : '')
        + windows(V, p, q, len, 0, storeys, sh, k === 'flats' ? 1.4 : 1.6, 1.45, k === 'flats' ? 3.0 : 3.6, lit);
    };
    let svg = walls(V, b.p, 0, h, cols, null, deco);
    const roofCol = snowy(set[2]);
    svg += poly(b.p.map(([x, y]) => V.p(x, y, h)), roofCol, ` stroke="${mix(roofCol, '#000000', 0.22)}" stroke-width=".9" stroke-linejoin="round"`);
    // things on the roof: an air conditioning unit or a stair tower on some bigger ones
    const [cx, cy] = centroid(b.p);
    if (lm) svg += landmarkBits(V, b, h, lm, cx, cy);
    else if (k !== 'small' && k !== 'garage' && Math.abs(b.p.length) && rnd(id, 7) < 0.55) {
      const ang = Math.atan2(b.p[1][1] - b.p[0][1], b.p[1][0] - b.p[0][0]);
      svg += box(V, cx + (rnd(id, 8) - 0.5) * 3, cy + (rnd(id, 9) - 0.5) * 3, ang, 2.6, 1.8, h, h + 1.3, ['#e9ecef', '#c3c8ce'], '#d5d9de');
    }
    return {svg, top: V.p(cx, cy, h + 1.3)};
  }

  /* A church's tower and spire, a school's flag, a pub's hanging sign and picnic benches */
  function landmarkBits(V, b, h, lm, cx, cy) {
    const [vx, vy] = b.p[0], [wx, wy] = b.p[1];
    let s = '';
    if (lm === 'church') {
      const tx = cx + (vx - cx) * 0.62, ty = cy + (vy - cy) * 0.62, ang = Math.atan2(wy - vy, wx - vx), T = 4.2, tz = h + 6, sz = tz + 11;
      s += box(V, tx, ty, ang, T, T, 0, tz, ['#e2d8c6', '#bfb29c'], '#c9bda8');
      const c = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, bb]) => [tx + (Math.cos(ang) * a - Math.sin(ang) * bb) * T / 2, ty + (Math.sin(ang) * a + Math.cos(ang) * bb) * T / 2]);
      const apex = V.p(tx, ty, sz), faces = [];
      for (let i = 0; i < 4; i++) {
        const p = c[i], q = c[(i + 1) % 4], [, aw] = V.n(q[1] - p[1], -(q[0] - p[0]));
        if (aw < 0) faces.push(poly([V.p(p[0], p[1], tz), V.p(q[0], q[1], tz), apex], mix('#6b6f75', '#3e4248', shadeOf(V, q[1] - p[1], -(q[0] - p[0])))));
      }
      s += faces.join('') + `<line x1="${f(apex[0])}" y1="${f(apex[1])}" x2="${f(apex[0])}" y2="${f(apex[1] - 2.2)}" stroke="#d4af37" stroke-width=".22"/><line x1="${f(apex[0] - 0.7)}" y1="${f(apex[1] - 1.5)}" x2="${f(apex[0] + 0.7)}" y2="${f(apex[1] - 1.5)}" stroke="#d4af37" stroke-width=".22"/>`;
      const cl = V.p(tx, ty, tz - 1.6);
      s += `<circle cx="${f(cl[0])}" cy="${f(cl[1])}" r=".75" fill="#f5f0e0" stroke="#3e4248" stroke-width=".1"/>`;
    } else if (lm === 'school') {
      const a = V.p(wx, wy, h), top = V.p(wx, wy, h + 6);
      const flag = (k) => `M${f(top[0])} ${f(top[1])}q1.2 ${k} 2.6 0v1.6q-1.4 ${-k} -2.6 0z`;
      s += `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(top[0])}" y2="${f(top[1])}" stroke="#9aa0a6" stroke-width=".14"/>`
        + `<path d="${flag(0.5)}" fill="#1e88e5"><animate attributeName="d" values="${flag(0.5)};${flag(-0.5)};${flag(0.5)}" dur="1.6s" repeatCount="indefinite"/></path>`;
    } else if (lm === 'pub') {
      // the sign, on a bracket off the corner
      const L = Math.hypot(wx - vx, wy - vy) || 1, nx = (wy - vy) / L, ny = -(wx - vx) / L;
      const bx = vx + (wx - vx) / L * 1.2 + nx * 1.1, by = vy + (wy - vy) / L * 1.2 + ny * 1.1;
      const w0 = V.p(vx + (wx - vx) / L * 1.2, vy + (wy - vy) / L * 1.2, 4.2), arm = V.p(bx, by, 4.2), b0 = V.p(bx, by, 4.1), b1 = V.p(bx, by, 2.9);
      s += `<line x1="${f(w0[0])}" y1="${f(w0[1])}" x2="${f(arm[0])}" y2="${f(arm[1])}" stroke="#2b2b2b" stroke-width=".14"/>`
        + `<rect x="${f(b0[0] - 0.55)}" y="${f(b0[1])}" width="1.1" height="${f(b1[1] - b0[1])}" fill="#7a1f1f" stroke="#e2b547" stroke-width=".12"/>`
        + `<circle cx="${f(b0[0])}" cy="${f((b0[1] + b1[1]) / 2)}" r=".25" fill="#e2b547"/>`;
      for (let k = 0; k < 2; k++) {
        const px = vx + (wx - vx) / L * (3 + k * 3.2) + nx * 3, py = vy + (wy - vy) / L * (3 + k * 3.2) + ny * 3, ang = Math.atan2(wy - vy, wx - vx);
        s += box(V, px, py, ang, 1.8, 0.8, 0.65, 0.75, ['#a07a52', '#7b5c3e'], '#b08a5f') + box(V, px + nx * 0.75, py + ny * 0.75, ang, 1.8, 0.3, 0.38, 0.45, ['#a07a52', '#7b5c3e'], '#b08a5f')
          + box(V, px - nx * 0.75, py - ny * 0.75, ang, 1.8, 0.3, 0.38, 0.45, ['#a07a52', '#7b5c3e'], '#b08a5f');
      }
    }
    return s;
  }

  function building(V, b, isHome) {
    return b.r === 'gable' && b.rect ? house(V, b, isHome) : block(V, b, isHome);
  }

  // Trees: round (low-poly, two-tone), pointed (stacked cones) or a bush; size from s
  function tree(V, [x, y, s]) {
    s = s || 1;
    const kind = rnd(x, y, 11), turn = rnd(x, y, 13);
    let g = pick(GREENS, rnd(x, y, 12));
    if (kind >= 0.12 && kind < 0.36) { /* (conifers stay green) */ } else if (CTX.season === 'autumn' && turn < 0.6) g = pick(AUTUMN, rnd(x, y, 14));
    else if (CTX.season === 'winter' && turn < 0.65) g = pick(WINTER, rnd(x, y, 14));
    else if (CTX.season === 'spring' && turn < 0.16) g = pick(BLOSSOM, rnd(x, y, 14));
    if (CTX.snow) g = g.map((c) => mix(c, SNOW, 0.45));
    else if (CTX.frost) g = g.map((c) => mix(c, '#e3edf2', 0.15));
    if (kind < 0.12) {  // a bush
      const r = 1.3 * s, c = V.p(x, y, r * 0.7);
      return `<circle cx="${f(c[0])}" cy="${f(c[1])}" r="${f(r)}" fill="${g[1]}"/><circle cx="${f(c[0] - r * 0.2)}" cy="${f(c[1] - r * 0.25)}" r="${f(r * 0.7)}" fill="${g[0]}"/>`;
    }
    const base = V.p(x, y, 0);
    if (kind < 0.36) {  // a conifer
      const ht = 7 * s, r = 1.9 * s, t0 = V.p(x, y, ht * 0.15);
      let svg = `<line x1="${f(base[0])}" y1="${f(base[1])}" x2="${f(t0[0])}" y2="${f(t0[1])}" stroke="${C.trunk}" stroke-width="${f(r * 0.35)}"/>`;
      for (let i = 0; i < 3; i++) {
        const zb = ht * (0.15 + i * 0.24), zt = zb + ht * 0.45, w = r * (1 - i * 0.22);
        const b0 = V.p(x, y, zb), tp = V.p(x, y, zt);
        svg += poly([[b0[0] - w, b0[1]], [tp[0], tp[1]], [b0[0], b0[1] + w * 0.35]], mix(g[1], '#2c662c', 0.15))
          + poly([[b0[0], b0[1] + w * 0.35], [tp[0], tp[1]], [b0[0] + w, b0[1]]], mix(g[1], '#163b16', 0.45));
      }
      return svg;
    }
    // a round tree: in full leaf, turning and thinning (autumn), bare (winter) or in blossom
    const r = 2.5 * s, trunkTop = 2.4 * s, t = V.p(x, y, trunkTop), c = V.p(x, y, trunkTop + r * 0.9);
    const autumn = CTX.season === 'autumn' && turn < 0.6, bare = CTX.season === 'winter' && turn < 0.4;
    const thin = autumn && rnd(x, y, 15) < 0.35, bloom = CTX.season === 'spring' && turn < 0.16;
    let svg = '';
    // (leaves fallen round it, on the grass)
    if (autumn && !CTX.snow) {
      for (let i = 0, n = thin ? 11 : 6; i < n; i++) {
        const a = rnd(x, y, 90 + i) * 6.283, d = r * (0.3 + rnd(y, x, 110 + i) * 1.1), q = V.p(x + Math.cos(a) * d, y + Math.sin(a) * d, 0);
        svg += `<ellipse cx="${f(q[0])}" cy="${f(q[1])}" rx=".42" ry="${f(0.42 * SE)}" fill="${g[i % 3]}"/>`;
      }
    }
    svg += `<line x1="${f(base[0])}" y1="${f(base[1])}" x2="${f(t[0])}" y2="${f(t[1])}" stroke="${C.trunk}" stroke-width="${f(Math.max(0.35, r * 0.24))}"/>`;
    if (bare || thin) {
      // branches (and, thinning, a few clumps of leaves left on them)
      for (let i = 0; i < 5; i++) {
        const a = rnd(x, y, 120 + i) * 6.283, e = V.p(x + Math.cos(a) * r * 0.75, y + Math.sin(a) * r * 0.75, trunkTop + r * (0.8 + rnd(x, y, 130 + i) * 0.9));
        const m = V.p(x + Math.cos(a) * r * 0.3, y + Math.sin(a) * r * 0.3, trunkTop + r * 0.45);
        svg += `<path d="M${f(t[0])} ${f(t[1])}Q${f(m[0])} ${f(m[1])} ${f(e[0])} ${f(e[1])}" fill="none" stroke="${mix(C.trunk, '#3d2c1e', 0.25)}" stroke-width="${f(Math.max(0.18, r * 0.09))}" stroke-linecap="round"/>`;
        if (thin && i % 2 === 0) svg += `<circle cx="${f(e[0])}" cy="${f(e[1])}" r="${f(r * 0.38)}" fill="${g[i % 3]}"/>`;
        if (bare && CTX.snow) svg += `<circle cx="${f(e[0])}" cy="${f(e[1])}" r="${f(r * 0.12)}" fill="${SNOW}"/>`;
      }
      const top = V.p(x, y, trunkTop + r * 1.6);
      svg += `<line x1="${f(t[0])}" y1="${f(t[1])}" x2="${f(top[0])}" y2="${f(top[1])}" stroke="${mix(C.trunk, '#3d2c1e', 0.25)}" stroke-width="${f(Math.max(0.2, r * 0.12))}" stroke-linecap="round"/>`;
    } else {
      svg += `<circle cx="${f(c[0])}" cy="${f(c[1])}" r="${f(r)}" fill="${g[1]}"/>`
        + `<path d="M${f(c[0] - r)} ${f(c[1])}A${f(r)} ${f(r)} 0 0 1 ${f(c[0] + r * 0.6)} ${f(c[1] - r * 0.8)}L${f(c[0] - r * 0.1)} ${f(c[1] + r * 0.2)}Z" fill="${g[0]}"/>`
        + `<circle cx="${f(c[0] - r * 0.42)}" cy="${f(c[1] - r * 0.4)}" r="${f(r * 0.28)}" fill="${g[2]}"/>`;
    }
    // leaves (or petals) falling now and then: more on a windy day, blown further
    if ((autumn || bloom) && !CTX.snow && CTX.leaves > 0 && rnd(x, y, 140) < (CTX.windy ? 0.7 : 0.4)) {
      const drop = base[1] - c[1] + r * 0.6;
      for (let i = 0, n = CTX.windy ? 3 : 2; i < n && CTX.leaves > 0; i++, CTX.leaves--) {
        const sx = c[0] + (rnd(x, y, 150 + i) - 0.5) * r * 1.4, sy = c[1] + (rnd(y, x, 160 + i) - 0.5) * r;
        const dx = (CTX.windy ? 9 : 2.5) * (0.5 + rnd(x, y, 170 + i)), dur = (4 + rnd(x, y, 180 + i) * 4).toFixed(1), begin = (rnd(x, y, 190 + i) * 8).toFixed(1);
        const col = bloom ? g[2] : g[i % 3];
        svg += (`<g opacity="0"><animateTransform attributeName="transform" type="translate" values="0 0;${f(dx * 0.4)} ${f(drop * 0.45)};${f(dx * 0.7)} ${f(drop * 0.75)};${f(dx)} ${f(drop)}" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.1;.85;1" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<path d="M${f(sx - 0.35)} ${f(sy)}Q${f(sx)} ${f(sy - 0.3)} ${f(sx + 0.35)} ${f(sy)}Q${f(sx)} ${f(sy + 0.3)} ${f(sx - 0.35)} ${f(sy)}Z" fill="${col}">`
          + `<animateTransform attributeName="transform" type="rotate" values="0 ${f(sx)} ${f(sy)};180 ${f(sx)} ${f(sy)};360 ${f(sx)} ${f(sy)}" dur="${(1.6 + rnd(x, y, 200 + i)).toFixed(1)}s" repeatCount="indefinite"/></path></g>`);
      }
    }
    return svg + treeDeco(V, x, y, kind, bare || thin ? null : c, r, trunkTop);
  }

  /* An occasion's decorations on some of the trees: Christmas lights wound round (a conifer's in
   * tiers), a ghost hanging from a branch at Halloween, hearts at Valentine's, painted eggs at
   * Easter, red lanterns at Chinese New Year. c: the crown's middle (null: bare branches). */
  function treeDeco(V, x, y, kind, c, r, trunkTop) {
    const o = CTX.occ;
    if (!o || kind < 0.12 || rnd(x, y, 430) > (LITE ? 0.15 : 0.4)) return '';
    const night = CTX.night, conifer = kind < 0.36;
    // (where things hang: round the crown, or up a conifer)
    const spots = (n) => {
      const out = [];
      for (let i = 0; i < n; i++) {
        if (conifer) {
          const z = (1.4 + 4.4 * (i + 0.5) / n) * (r / 1.9), p = V.p(x, y, z);
          out.push([p[0] + ((i % 2) * 2 - 1) * r * 0.6 * (1 - (i + 0.5) / n), p[1]]);
        } else {
          // (spread over the crown, a little more round its edge)
          const cc = c || V.p(x, y, trunkTop + r * 0.9), a = (i * 2.4 + rnd(x, y, 431) * 6.283), d = r * (0.3 + 0.62 * Math.sqrt(rnd(x, i, 434)));
          out.push([cc[0] + Math.cos(a) * d, cc[1] + Math.sin(a) * d * 0.85]);
        }
      }
      return out;
    };
    let s = '';
    if (o.xmas) {
      const pal = rnd(x, y, 432) < 0.5 ? XMAS : ['rgb(255,226,150)'];
      spots(conifer ? 12 : 14).forEach(([px, py], i) => {
        if (night) s += `<circle cx="${f(px)}" cy="${f(py)}" r=".55" fill="${pal[i % pal.length]}" opacity=".3"/>`;
        s += `<circle cx="${f(px)}" cy="${f(py)}" r=".24" fill="${pal[i % pal.length]}"${night && i % 3 === 0 ? `><animate attributeName="opacity" values="1;.3;1" dur="${(1.1 + rnd(x, i, 433)).toFixed(1)}s" repeatCount="indefinite"/></circle>` : '/>'}`;
      });
      if (conifer) { const tp = V.p(x, y, 7 * (r / 1.9) * 1.05); s += star(tp[0], tp[1], 0.5); }
    } else if (o.halloween && !conifer) {
      const [px, py] = spots(3)[1];
      s += `<line x1="${f(px)}" y1="${f(py - 0.9)}" x2="${f(px)}" y2="${f(py)}" stroke="#5d4037" stroke-width=".05"/>`
        + `<g><animateTransform attributeName="transform" type="rotate" values="-8 ${f(px)} ${f(py - 0.9)};8 ${f(px)} ${f(py - 0.9)};-8 ${f(px)} ${f(py - 0.9)}" dur="3s" repeatCount="indefinite"/>`
        + `<path d="M${f(px - 0.5)} ${f(py + 1.3)}q0 -1.6 .5 -1.6q.5 0 .5 1.6l-.17 -.22l-.16 .22l-.17 -.22l-.17 .22l-.16 -.22z" fill="#f5f5f5" opacity="${night ? 0.95 : 0.9}"/>`
        + `<circle cx="${f(px - 0.17)}" cy="${f(py + 0.15)}" r=".07" fill="#212121"/><circle cx="${f(px + 0.17)}" cy="${f(py + 0.15)}" r=".07" fill="#212121"/></g>`;
    } else if (o.valentines) {
      spots(5).forEach(([px, py], i) => { s += heartAt(px, py, 0.45, ['rgb(236,64,122)', 'rgb(229,57,53)', 'rgb(244,143,177)'][i % 3]); });
    } else if (o.easter && !conifer) {
      const cols = ['rgb(255,138,128)', 'rgb(255,213,79)', 'rgb(129,212,250)', 'rgb(174,213,129)', 'rgb(206,147,216)'];
      spots(7).forEach(([px, py], i) => {
        s += `<line x1="${f(px)}" y1="${f(py - 0.4)}" x2="${f(px)}" y2="${f(py - 0.2)}" stroke="#795548" stroke-width=".04"/><ellipse cx="${f(px)}" cy="${f(py)}" rx=".22" ry=".3" fill="${cols[i % 5]}" stroke="#ffffff" stroke-width=".04"/>`;
      });
    } else if (o.cny && !conifer) {
      spots(4).forEach(([px, py]) => {
        if (night) s += `<circle cx="${f(px)}" cy="${f(py + 0.3)}" r=".9" fill="rgb(255,90,60)" opacity=".25"/>`;
        s += `<line x1="${f(px)}" y1="${f(py - 0.3)}" x2="${f(px)}" y2="${f(py)}" stroke="#5d4037" stroke-width=".05"/><ellipse cx="${f(px)}" cy="${f(py + 0.3)}" rx=".38" ry=".42" fill="rgb(214,40,40)"/><rect x="${f(px - 0.2)}" y="${f(py - 0.08)}" width=".4" height=".08" fill="rgb(240,190,60)"/>`;
      });
    }
    return s;
  }

  // A five-pointed star (gold), and a heart, at a point on the screen
  function star(cx, cy, R) {
    const pts = [];
    for (let k = 0; k < 10; k++) { const a = -Math.PI / 2 + k * Math.PI / 5, rr = k % 2 ? R * 0.45 : R; pts.push(`${f(cx + Math.cos(a) * rr)},${f(cy + Math.sin(a) * rr)}`); }
    return (CTX.night ? `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(R * 2.4)}" fill="rgb(255,220,120)" opacity=".25"/>` : '') + `<polygon points="${pts.join(' ')}" fill="rgb(255,213,79)"/>`;
  }
  function heartAt(hx, hy, k, col) {
    return `<path transform="translate(${f(hx)} ${f(hy)}) scale(${f(k * 1.6)})" d="M0 .35c-.6 -.45 -.9 -.75 -.9 -1.05c0 -.3 .25 -.5 .5 -.5c.2 0 .35 .1 .4 .25c.05 -.15 .2 -.25 .4 -.25c.25 0 .5 .2 .5 .5c0 .3 -.3 .6 -.9 1.05z" fill="${col}"/>`;
  }

  // A parked car: a body and a cabin, as boxes
  function car(V, [x, y, ang, ci]) {
    const a = ang * Math.PI / 180, col = CARS[ci % CARS.length];
    return box(V, x, y, a, 4.2, 1.8, 0.25, 1.0, [col, mix(col, '#000000', 0.3)], mix(col, '#ffffff', 0.12))
      + box(V, x - Math.cos(a) * 0.2, y - Math.sin(a) * 0.2, a, 2.2, 1.6, 1.0, 1.55, ['#7d9fc4', '#4d6b8c'], mix(col, '#ffffff', 0.2));
  }

  // A line on the ground in metres, for drawing inside a <g transform="V.m"> (ground())
  const gline = (p) => 'M' + p.map(([x, y]) => f(x) + ' ' + f(y)).join('L');
  const ground = (V, s) => `<g transform="${V.m}">${s}</g>`;

  function line(V, p, z = 0) {
    return 'M' + p.map(([x, y]) => { const q = V.p(x, y, z); return f(q[0]) + ' ' + f(q[1]); }).join('L');
  }

  // The outline round a set of points (convex hull, anticlockwise)
  function hull(P) {
    const p = P.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (p.length < 3) return p;
    const cr = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lo = [], hi = [];
    for (const q of p) { while (lo.length > 1 && cr(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
    for (const q of p.slice().reverse()) { while (hi.length > 1 && cr(hi[hi.length - 2], hi[hi.length - 1], q) <= 0) hi.pop(); hi.push(q); }
    return lo.slice(0, -1).concat(hi.slice(0, -1));
  }

  // A street lamp (lit at night)
  function lamp(V, [x, y]) {
    const b = V.p(x, y, 0), t = V.p(x, y, 4.8);
    let s = `<line x1="${f(b[0])}" y1="${f(b[1])}" x2="${f(t[0])}" y2="${f(t[1])}" stroke="#454a52" stroke-width=".34"/>`
      + `<rect x="${f(t[0] - 0.5)}" y="${f(t[1] - 0.45)}" width="1" height=".55" rx=".18" fill="#383c44"/>`;
    if (CTX.night) s += `<circle cx="${f(t[0])}" cy="${f(t[1] + 0.3)}" r="1.6" fill="${LIGHT}" opacity=".35"/><circle cx="${f(t[0])}" cy="${f(t[1] + 0.25)}" r=".45" fill="${LIGHT2}"/>`;
    const o = CTX.occ || {};
    if (o.xmas) {
      // (a garland wound up the post, a bow and a star on top)
      for (let k = 0; k < 5; k++) { const p = V.p(x, y, 0.6 + k * 0.75); s += `<ellipse cx="${f(p[0])}" cy="${f(p[1])}" rx=".3" ry=".14" fill="none" stroke="#2e7d32" stroke-width=".14"/>`; }
      const bw = V.p(x, y, 3.9);
      s += `<path d="M${f(bw[0])} ${f(bw[1])}l-.4 -.25v.5zM${f(bw[0])} ${f(bw[1])}l.4 -.25v.5z" fill="rgb(229,57,53)"/>` + star(t[0], t[1] - 0.8, 0.45);
    } else if (o.halloween) {
      const p = V.p(x, y, 4.2);
      s += `<path d="M${f(p[0] - 0.6)} ${f(p[1])}q.3 -.35 .6 0q.3 -.35 .6 0l-.6 .25z" fill="#311b4a"/>`;  // (a bat on the lamp)
    } else if (o.cny) {
      const p = V.p(x, y, 4.1);
      s += `<line x1="${f(p[0] + 0.45)}" y1="${f(p[1])}" x2="${f(p[0] + 0.45)}" y2="${f(p[1] + 0.35)}" stroke="#5d4037" stroke-width=".05"/><ellipse cx="${f(p[0] + 0.45)}" cy="${f(p[1] + 0.75)}" rx=".38" ry=".42" fill="rgb(214,40,40)"/>`;
    }
    return s;
  }

  // A chunk of rock floating under the map: a low-poly shard with a turf top, bobbing
  function shard(V, x, y, z, s, seed) {
    const a = rnd(seed, 1, 70) * Math.PI / 2, ring = [0, 1, 2, 3].map((i) => [x + Math.cos(a + i * Math.PI / 2) * s * (0.8 + 0.4 * rnd(seed, i, 71)), y + Math.sin(a + i * Math.PI / 2) * s * (0.8 + 0.4 * rnd(seed, i, 72))]);
    const tip = V.p(x + (rnd(seed, 2, 73) - 0.5) * s, y, z - s * (1.6 + rnd(seed, 3, 74)));
    const faces = [];
    for (let i = 0; i < 4; i++) {
      const p = ring[i], q = ring[(i + 1) % 4], tt = shadeOf(V, q[1] - p[1], -(q[0] - p[0]));
      faces.push([V.d((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), poly([V.p(p[0], p[1], z), V.p(q[0], q[1], z), tip], mix(C.rock, C.rockDark, tt))]);
    }
    faces.sort((m, n) => m[0] - n[0]);  // (the near ones last... drawn after the far)
    faces.reverse();
    const top = poly(ring.map(([u, v]) => V.p(u, v, z)), C.turf, ` stroke="${C.turfDark}" stroke-width=".3"`);
    const d = (4 + rnd(seed, 5, 75) * 3).toFixed(1), amp = (0.8 + rnd(seed, 6, 76)).toFixed(2);
    return {svg: `<g><animateTransform attributeName="transform" type="translate" values="0 0;0 -${amp};0 0" dur="${d}s" repeatCount="indefinite"/>${faces.map((x) => x[1]).join('')}${top}</g>`, low: tip[1]};
  }

  // ---------- the details: gardens, street life, landmarks, your house's energy, occasions ----------
  // (bright colours as rgb(): the night tint only darkens #rrggbb ones, so these stay lit)
  const XMAS = ['rgb(255,70,70)', 'rgb(80,220,110)', 'rgb(90,150,255)', 'rgb(255,210,80)'];
  const FLOWERS = ['#e84a6f', '#f6c945', '#ffffff', '#b46ee0', '#ff8c42', '#e8566c'];
  const CLOTHES = ['#e53935', '#1e88e5', '#fdd835', '#ffffff', '#43a047', '#8e24aa'];
  const SKIN = ['#f1c27d', '#e0ac69', '#c68642', '#8d5524', '#ffdbac'];
  const TOPS = ['#e53935', '#1e88e5', '#43a047', '#fdd835', '#6d4c41', '#37474f', '#eeeeee', '#8e24aa', '#ff7043'];

  /* What's on today, by the add-on's Settings › Occasions (each on between two days of the year;
   * Easter and Chinese New Year by the calendar unless set): Christmas lights, New Year and
   * Bonfire Night fireworks, Valentine's hearts, Chinese New Year lanterns, Easter eggs, Halloween
   * pumpkins, and balloons for a birthday. No settings (an older add-on): the defaults. */
  const OCC_DEFAULTS = {xmas: {on: true, from: '12-01', to: '01-06'}, newyear: {on: true, from: '12-31', to: '01-01'},
    valentines: {on: true, from: '02-14', to: '02-14'}, cny: {on: true, auto: true}, easter: {on: true, auto: true},
    halloween: {on: true, from: '10-24', to: '10-31'}, bonfire: {on: true, from: '11-04', to: '11-06'}, birthdays: {on: true, dates: []}};
  // Chinese New Year's day (the first of the first lunar month), by year
  const CNY = {2025: '01-29', 2026: '02-17', 2027: '02-06', 2028: '01-26', 2029: '02-13', 2030: '02-03', 2031: '01-23',
    2032: '02-11', 2033: '01-31', 2034: '02-19', 2035: '02-08', 2036: '01-28', 2037: '02-15', 2038: '02-04', 2039: '01-24', 2040: '02-12'};
  function easterSunday(y) {  // (the Gregorian calendar's, by the anonymous algorithm)
    const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f2 = Math.floor((b + 8) / 25);
    const g = Math.floor((b - f2 + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
    const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
    return new Date(y, month - 1, day);
  }
  const mdOf = (d) => String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  const between = (md, a, b) => !!a && !!b && (a <= b ? md >= a && md <= b : md >= a || md <= b);
  // (the calendar's dates for Easter and Chinese New Year, this year: [first day, last day] as MM-DD)
  function autoRange(k, y) {
    const add = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
    if (k === 'easter') { const e = easterSunday(y); return [mdOf(add(e, -2)), mdOf(add(e, 1))]; }
    if (k === 'cny' && CNY[y]) { const [mm, dd] = CNY[y].split('-').map(Number), c = new Date(y, mm - 1, dd); return [mdOf(add(c, -1)), mdOf(add(c, 14))]; }
    return [null, null];
  }
  function occasion(d, cfg) {
    const md = mdOf(d), y = d.getFullYear(), c = {...OCC_DEFAULTS, ...(cfg || {})};
    const on = (k) => {
      const o = c[k] || {};
      if (!o.on) return false;
      const [a, b] = o.auto ? autoRange(k, y) : [o.from, o.to];
      return between(md, a, b);
    };
    const bd = (c.birthdays || {}).on ? ((c.birthdays || {}).dates || []).filter((x) => (x.date || x) === md).map((x) => x.name || '') : [];
    return {xmas: on('xmas'), halloween: on('halloween'), valentines: on('valentines'), easter: on('easter'), cny: on('cny'),
      fireworks: on('newyear') || on('bonfire'), birthday: bd.length ? bd : null};
  }

  // Where shadows fall from the real sun (Home Assistant's sun: azimuth, elevation), per metre of height
  function shadowVec(sun) {
    if (!sun || sun.el == null || sun.az == null || sun.el < 1) return null;
    const az = sun.az * Math.PI / 180, k = Math.min(3.5, 1 / Math.tan(Math.max(sun.el, 4) * Math.PI / 180));
    return [-Math.sin(az) * k, -Math.cos(az) * k];
  }

  const plen = (p) => p.reduce((s, q, i) => (i ? s + Math.hypot(q[0] - p[i - 1][0], q[1] - p[i - 1][1]) : 0), 0);
  // A polyline moved sideways by d metres (+: to the left of its way)
  function offsetLine(p, d) {
    return p.map((q, i) => {
      const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      return [q[0] - (b[1] - a[1]) / L * d, q[1] + (b[0] - a[0]) / L * d];
    });
  }
  // The stretch of a polyline from s0 to s1 metres along it
  function stretch(p, s0, s1) {
    const out = [];
    let acc = 0;
    for (let i = 0; i < p.length - 1; i++) {
      const [ax, ay] = p[i], [bx, by] = p[i + 1], L = Math.hypot(bx - ax, by - ay);
      const at = (s) => [ax + (bx - ax) * (s - acc) / L, ay + (by - ay) * (s - acc) / L];
      if (L && acc + L >= s0 && acc <= s1) {
        if (!out.length) out.push(at(Math.max(s0, acc)));
        out.push(at(Math.min(s1, acc + L)));
      }
      acc += L;
    }
    return out;
  }
  const spath = (V, p) => line(V, p);

  // A point in a house's plot: s metres from its middle away from the street, l along the street
  const PW = (P, s, l) => [P.c[0] + P.n[0] * s + P.u[0] * l, P.c[1] + P.n[1] * s + P.u[1] * l];
  const plotQuad = (V, P, s0, s1, l0, l1) => [PW(P, s0, l0), PW(P, s0, l1), PW(P, s1, l1), PW(P, s1, l0)].map(([x, y]) => V.p(x, y, 0));

  // A run of fence, low wall or hedge from a to b
  function boundary(V, a, b, kind) {
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (L < 0.5) return '';
    const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), cx = (a[0] + b[0]) / 2, cy = (a[1] + b[1]) / 2;
    if (kind === 'hedge' || kind === 'wall') {
      // (its side facing you and its top: no ends, so the pieces of a long one run on as one)
      const W = kind === 'hedge' ? 0.4 : 0.15, Z = kind === 'hedge' ? 1.15 : 0.7, nx = -(b[1] - a[1]) / L * W, ny = (b[0] - a[0]) / L * W;
      const [, aw] = V.n(-nx, -ny), s = aw < 0 ? -1 : 1;  // (the side whose outward way faces the viewer)
      const fa = [a[0] + nx * s, a[1] + ny * s], fb = [b[0] + nx * s, b[1] + ny * s], ba = [a[0] - nx * s, a[1] - ny * s], bb = [b[0] - nx * s, b[1] - ny * s];
      const cols = kind === 'hedge' ? [snowy('#4f8f3a', 0.7), snowy('#3b6f2c', 0.7), snowy('#5fa344', 0.85)] : ['#b5654a', '#8f4e3a', snowy('#c9b9a5', 0.85)];
      const side = mix(cols[0], cols[1], shadeOf(V, nx * s, ny * s));
      return poly([V.p(fa[0], fa[1], 0), V.p(fb[0], fb[1], 0), V.p(fb[0], fb[1], Z), V.p(fa[0], fa[1], Z)], side)
        + poly([V.p(fa[0], fa[1], Z), V.p(fb[0], fb[1], Z), V.p(bb[0], bb[1], Z), V.p(ba[0], ba[1], Z)], cols[2]);
    }
    // (a thin fence: one panel, shaded by which way it faces, with a top rail)
    const p0 = V.p(a[0], a[1], 0), p1 = V.p(b[0], b[1], 0), q1 = V.p(b[0], b[1], 1.3), q0 = V.p(a[0], a[1], 1.3);
    const col = mix('#b48d63', '#94704c', shadeOf(V, b[1] - a[1], -(b[0] - a[0])));
    return poly([p0, p1, q1, q0], col) + `<line x1="${f(q0[0])}" y1="${f(q0[1])}" x2="${f(q1[0])}" y2="${f(q1[1])}" stroke="${snowy('#86653f', 0.85)}" stroke-width=".14"/>`;
  }

  /* A run of fence from a to b cut into pieces (each up to `most` m, so it's drawn in its place among
   * the buildings), leaving out the bits that aren't ok(x, y) (in or right up against a building, on
   * a street or path, off the island), looked at every half metre: [[p, q], ...]. */
  function clearPieces(a, b, ok, most = 3) {
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.ceil(L / 0.5)), at = (t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    const out = [];
    let s = null;
    const close = (k) => {
      if (s === null) return;
      const m = Math.max(1, Math.ceil((k - s) * 0.5 / most));
      for (let j = 0; j < m; j++) out.push([at((s + (k - s) * j / m) / n), at((s + (k - s) * (j + 1) / m) / n)]);
      s = null;
    };
    for (let k = 0; k < n; k++) {
      const [mx, my] = at((k + 0.5) / n);
      if (ok(mx, my)) { if (s === null) s = k; } else close(k);
    }
    close(n);
    return out.filter(([p, q]) => Math.hypot(q[0] - p[0], q[1] - p[1]) > 0.3);
  }
  const nearBuilding = (inBuilding, x, y, pad = 0.4) => inBuilding(x, y) || inBuilding(x + pad, y) || inBuilding(x - pad, y) || inBuilding(x, y + pad) || inBuilding(x, y - pad);

  // The gardens' boundaries (scene.fences: each house's whole plot, worked out by the add-on):
  // between back gardens a fence (some a hedge), a fence or wall where one backs onto a street,
  // footpath, park..., and between front gardens a low hedge or wall or nothing (many are open).
  // Along the pavement in front of a house it's left to the garden's own (with gaps for its path
  // and drive). In short pieces, each drawn in its place among the buildings, as plotBits' are.
  function gardenFences(V, scene, on, inBuilding, onRoad = () => false) {
    const out = [], plots = new Map((scene.plots || []).map((P) => [P.id, P]));
    // (how far in front of (-) or behind (+) its house's front a point in a garden is)
    const depth = (id, x, y) => { const P = plots.get(id); return P ? (x - P.c[0]) * P.n[0] + (y - P.c[1]) * P.n[1] + P.hf : 1; };
    for (const F of scene.fences || []) {
      const [a, b] = F.o, h = rnd(a || 0, b || 0, 340);
      const ok = (x, y) => on(x, y) && !nearBuilding(inBuilding, x, y) && !onRoad(x, y, 0.1);
      for (let i = 0; i < F.p.length - 1; i++) {
        for (const [p, q] of clearPieces(F.p[i], F.p[i + 1], ok)) {
          const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2;
          const front = F.o.every((id) => depth(id, mx, my) < 0.3);
          let kind;
          if (F.k === 'street') {
            if (front) continue;  // (the garden's own, along the pavement)
            kind = h < 0.3 ? 'hedge' : h < 0.55 ? 'wall' : 'fence';
          } else if (front) {
            if (h < 0.45) continue;  // (open fronts)
            kind = h < 0.75 ? 'wall' : 'hedge';
          } else kind = F.k === 'side' && h < 0.22 ? 'hedge' : 'fence';
          out.push([V.d(mx, my), boundary(V, p, q, kind)]);
        }
      }
    }
    return out;
  }

  // A bed of flowers (bare soil in winter) on the quad q (world points)
  function flowerBed(V, q, seed) {
    let s = poly(q.map(([x, y]) => V.p(x, y, 0)), snowy('#8a6a4a', 0.85));
    if (CTX.season === 'winter' || CTX.snow) return s;
    const n = CTX.season === 'autumn' ? 4 : 10;
    for (let i = 0; i < n; i++) {
      const a = rnd(seed, i, 320), b = rnd(i, seed, 321);
      const x = q[0][0] + (q[1][0] - q[0][0]) * a + (q[3][0] - q[0][0]) * b, y = q[0][1] + (q[1][1] - q[0][1]) * a + (q[3][1] - q[0][1]) * b;
      const p = V.p(x, y, 0.25);
      s += `<circle cx="${f(p[0])}" cy="${f(p[1])}" r=".28" fill="${pick(FLOWERS, rnd(seed, i, 322))}"/>`;
    }
    return s;
  }

  function bush(V, x, y, s, seed) {
    const g = pick(GREENS, rnd(x, y, 330)).map((c) => snowy(c, 0.45)), r = 0.9 * s, c = V.p(x, y, r * 0.7);
    return `<circle cx="${f(c[0])}" cy="${f(c[1])}" r="${f(r)}" fill="${g[1]}"/><circle cx="${f(c[0] - r * 0.25)}" cy="${f(c[1] - r * 0.25)}" r="${f(r * 0.65)}" fill="${g[0]}"/>`;
  }

  function trampoline(V, x, y) {
    const g = V.p(x, y, 0), t = V.p(x, y, 0.8);
    return `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="1.9" ry="${f(1.9 * SE)}" fill="#000000" opacity=".15"/>`
      + `<line x1="${f(g[0] - 1.4)}" y1="${f(g[1])}" x2="${f(t[0] - 1.4)}" y2="${f(t[1])}" stroke="#5f6670" stroke-width=".15"/><line x1="${f(g[0] + 1.4)}" y1="${f(g[1])}" x2="${f(t[0] + 1.4)}" y2="${f(t[1])}" stroke="#5f6670" stroke-width=".15"/>`
      + `<ellipse cx="${f(t[0])}" cy="${f(t[1])}" rx="1.8" ry="${f(1.8 * SE)}" fill="#2f7de1"/><ellipse cx="${f(t[0])}" cy="${f(t[1])}" rx="1.45" ry="${f(1.45 * SE)}" fill="#22252b"/>`;
  }

  function washingLine(V, a, b, seed) {
    const a0 = V.p(a[0], a[1], 0), a1 = V.p(a[0], a[1], 1.9), b0 = V.p(b[0], b[1], 0), b1 = V.p(b[0], b[1], 1.9);
    let s = `<line x1="${f(a0[0])}" y1="${f(a0[1])}" x2="${f(a1[0])}" y2="${f(a1[1])}" stroke="#8d939b" stroke-width=".14"/><line x1="${f(b0[0])}" y1="${f(b0[1])}" x2="${f(b1[0])}" y2="${f(b1[1])}" stroke="#8d939b" stroke-width=".14"/>`
      + `<line x1="${f(a1[0])}" y1="${f(a1[1])}" x2="${f(b1[0])}" y2="${f(b1[1])}" stroke="#e0e0e0" stroke-width=".06"/>`;
    if (CTX.wet || CTX.night) return s;  // (brought in)
    let cl = '';
    for (let i = 1; i <= 4; i++) {
      const t = i / 5, x = a1[0] + (b1[0] - a1[0]) * t, y = a1[1] + (b1[1] - a1[1]) * t, r = `<rect x="${f(x - 0.28)}" y="${f(y)}" width=".56" height="${f(0.55 + rnd(seed, i, 340) * 0.35)}" fill="${pick(CLOTHES, rnd(seed, i, 341))}"/>`;
      // (on a windy day, blowing about)
      cl += CTX.windy ? `<g>${r}<animateTransform attributeName="transform" type="rotate" values="-6 ${f(x)} ${f(y)};22 ${f(x)} ${f(y)};4 ${f(x)} ${f(y)};-6 ${f(x)} ${f(y)}" dur="${(1.1 + rnd(seed, i, 342) * 0.6).toFixed(2)}s" repeatCount="indefinite"/></g>` : r;
    }
    return s + cl;
  }

  function snowman(V, x, y, seed) {
    return `<g transform="translate(${f(V.p(x, y, 0)[0] * -0.5)} ${f(V.p(x, y, 0)[1] * -0.5)}) scale(1.5)">${snowmanAt(V, x, y, seed)}</g>`;
  }
  function snowmanAt(V, x, y, seed) {
    const b = V.p(x, y, 0.55), h = V.p(x, y, 1.35), g = V.p(x, y, 0);
    const scarf = pick(['rgb(229,57,53)', 'rgb(30,136,229)', 'rgb(67,160,71)', 'rgb(253,216,53)'], rnd(seed, 1, 410));
    return `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx=".8" ry="${f(0.8 * SE)}" fill="#c9d6de" opacity=".6"/>`
      + `<circle cx="${f(b[0])}" cy="${f(b[1])}" r=".62" fill="#fbfdff" stroke="#d5dee5" stroke-width=".05"/>`
      + `<circle cx="${f(h[0])}" cy="${f(h[1])}" r=".4" fill="#fbfdff" stroke="#d5dee5" stroke-width=".05"/>`
      + `<path d="M${f(h[0] - 0.4)} ${f(h[1] + 0.3)}q.4 .15 .8 0" stroke="${scarf}" stroke-width=".16" fill="none"/>`
      + `<rect x="${f(h[0] - 0.28)}" y="${f(h[1] - 0.82)}" width=".56" height=".42" fill="#263238"/><rect x="${f(h[0] - 0.4)}" y="${f(h[1] - 0.42)}" width=".8" height=".08" fill="#263238"/>`
      + `<circle cx="${f(h[0] - 0.13)}" cy="${f(h[1] - 0.08)}" r=".05" fill="#263238"/><circle cx="${f(h[0] + 0.13)}" cy="${f(h[1] - 0.08)}" r=".05" fill="#263238"/>`
      + `<path d="M${f(h[0])} ${f(h[1] + 0.03)}l.32 .06l-.32 .07z" fill="rgb(251,140,0)"/>`
      + `<line x1="${f(b[0] - 0.55)}" y1="${f(b[1] - 0.15)}" x2="${f(b[0] - 1)}" y2="${f(b[1] - 0.55)}" stroke="#6d4c41" stroke-width=".06"/><line x1="${f(b[0] + 0.55)}" y1="${f(b[1] - 0.15)}" x2="${f(b[0] + 1)}" y2="${f(b[1] - 0.55)}" stroke="#6d4c41" stroke-width=".06"/>`;
  }

  // The gritter: an orange lorry spreading salt behind it, its beacon flashing (on its path, facing along it)
  function gritterSprite() {
    let s = `<rect x="-3.2" y="-1.55" width="4.6" height="2.3" rx=".2" fill="#f57c00"/><rect x="-3" y="-1.35" width="4.2" height="1.9" fill="#ef6c00"/>`
      + `<rect x="1.45" y="-1.55" width="1.9" height="2.3" rx=".35" fill="#fb8c00"/><rect x="2.4" y="-1.3" width=".8" height="1.8" rx=".2" fill="#cfe3ee"/>`
      + `<circle cx="1.9" cy="-.4" r=".32" fill="rgb(255,193,7)"><animate attributeName="opacity" values="1;.2;1" dur=".7s" repeatCount="indefinite"/></circle>`
      + `<path d="M-3.4 -1.2l-.4 -.2v2l.4 -.2z" fill="#424242"/>`;
    for (let k = 0; k < 8; k++) {
      const a = (k / 7 - 0.5) * 2.2, dx = -4 - Math.cos(a) * 2.2, dy = -0.4 + Math.sin(a) * 2.2;
      s += `<circle cx="-3.8" cy="-.4" r=".12" fill="#ffffff" opacity="0"><animate attributeName="cx" values="-3.8;${f(dx)}" dur=".6s" begin="${(k * 0.07).toFixed(2)}s" repeatCount="indefinite"/>`
        + `<animate attributeName="cy" values="-.4;${f(dy)}" dur=".6s" begin="${(k * 0.07).toFixed(2)}s" repeatCount="indefinite"/><animate attributeName="opacity" values=".95;0" dur=".6s" begin="${(k * 0.07).toFixed(2)}s" repeatCount="indefinite"/></circle>`;
    }
    return s;
  }

  // A Christmas tree in a front garden: tiers of green, baubles, a star on top (lit at night)
  function xmasTree(V, x, y, seed, s = 1) {
    const g = V.p(x, y, 0), top = V.p(x, y, 2.6 * s), night = CTX.night;
    let out = `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="${f(0.9 * s)}" ry="${f(0.9 * s * SE)}" fill="#000000" opacity=".18"/>`
      + `<rect x="${f(g[0] - 0.12 * s)}" y="${f(g[1] - 0.45 * s)}" width="${f(0.24 * s)}" height="${f(0.45 * s)}" fill="#6d4c41"/>`;
    const tiers = [[0.35, 1.25, 0.95], [0.95, 1.85, 0.75], [1.5, 2.6, 0.5]];
    for (const [z0, z1, r] of tiers) {
      const b = V.p(x, y, z0 * s), a = V.p(x, y, z1 * s), R = r * s;
      out += `<path d="M${f(b[0] - R)} ${f(b[1])}L${f(a[0])} ${f(a[1])}L${f(b[0] + R)} ${f(b[1])}Q${f(b[0])} ${f(b[1] + 0.25 * s)} ${f(b[0] - R)} ${f(b[1])}z" fill="${snowy('#2e7d32', 0.7)}"/>`
        + `<path d="M${f(a[0])} ${f(a[1])}L${f(b[0] + R)} ${f(b[1])}Q${f(b[0] + R * 0.4)} ${f(b[1] + 0.15 * s)} ${f(b[0])} ${f(b[1] + 0.12 * s)}z" fill="${snowy('#1b5e20', 0.7)}"/>`;
    }
    for (let k = 0; k < 9; k++) {
      const z = (0.5 + rnd(seed, k, 420) * 1.75) * s, wid = (1.25 - (z / s) * 0.42) * s * 0.75, c = V.p(x, y, z);
      const bx = c[0] + (rnd(seed, k, 421) * 2 - 1) * wid, col = XMAS[(k + seed) % 4];
      out += night ? `<circle cx="${f(bx)}" cy="${f(c[1])}" r="${f(0.32 * s)}" fill="${col}" opacity=".3"/>` : '';
      out += `<circle cx="${f(bx)}" cy="${f(c[1])}" r="${f(0.13 * s)}" fill="${col}"${night && k % 2 ? `><animate attributeName="opacity" values="1;.3;1" dur="${(1.2 + rnd(seed, k, 422)).toFixed(1)}s" repeatCount="indefinite"/></circle>` : '/>'}`;
    }
    const st = 0.28 * s, pts = [];
    for (let k = 0; k < 10; k++) { const a = -Math.PI / 2 + k * Math.PI / 5, rr = k % 2 ? st * 0.45 : st; pts.push(`${f(top[0] + Math.cos(a) * rr)},${f(top[1] + Math.sin(a) * rr)}`); }
    if (night) out += `<circle cx="${f(top[0])}" cy="${f(top[1])}" r="${f(0.9 * s)}" fill="rgb(255,220,120)" opacity=".25"/>`;
    return out + `<polygon points="${pts.join(' ')}" fill="rgb(255,213,79)"/>`;
  }

  function pumpkin(V, x, y, k = 1.6) {
    const c = V.p(x, y, 0.35 * k);
    let s = `<g transform="translate(${f(c[0])} ${f(c[1])}) scale(${f(k)})">`
      + `<ellipse cx="0" cy="0" rx=".5" ry=".4" fill="#f28c28"/><ellipse cx="0" cy="0" rx=".22" ry=".4" fill="#f7a046" opacity=".6"/><rect x="-.06" y="-.55" width=".12" height=".2" fill="#4e7a2a"/>`;
    // (its face lit at night)
    const lit = CTX.night ? 'rgb(255,220,90)' : '#5a3410';
    s += `<path d="M-.3 -.08l.12 -.12l.1 .12zM.1 -.08l.12 -.12l.1 .12zM-.25 .1h.5l-.1 .12h-.3z" fill="${lit}"/></g>`;
    if (CTX.night) s += `<circle cx="${f(c[0])}" cy="${f(c[1])}" r="${f(1.3 * k)}" fill="rgb(255,170,60)" opacity=".25"/>`;
    return s;
  }

  // A wheelie bin: grey (rubbish), green (garden), blue (recycling), black...
  function wheelieBin(V, x, y, ang, col) {
    return box(V, x, y, ang, 0.62, 0.72, 0.05, 1.05, [col, mix(col, '#000000', 0.3)], mix(col, '#000000', 0.15))
      + (() => { const w = V.p(x, y, 0.08); return `<circle cx="${f(w[0])}" cy="${f(w[1])}" r=".14" fill="#1c1c1c"/>`; })();
  }
  // (each house's: general and recycling, some a garden bin, a food caddy, a glass box)
  const BIN_COLS = {general: '#3a3d42', recycling: '#2f6db3', garden: '#3f7d3a', food: '#6d4c41', glass: '#7b1fa2'};

  // A garden table under a parasol (summer), or just table and chairs
  function gardenTable(V, x, y, ang, parasol, seed) {
    let s = box(V, x, y, ang, 1.2, 1.2, 0.68, 0.75, ['#e6e2da', '#c6c1b6'], '#efece6');
    for (const [a, b] of [[-0.95, 0], [0.95, 0], [0, -0.95], [0, 0.95]]) s += box(V, x + Math.cos(ang) * a - Math.sin(ang) * b, y + Math.sin(ang) * a + Math.cos(ang) * b, ang, 0.45, 0.45, 0.4, 0.46, ['#5d636b', '#43484f'], '#6b7179');
    if (parasol) {
      const b = V.p(x, y, 0.75), t = V.p(x, y, 2.4), col = pick(['#e53935', '#f5f5f5', '#1e88e5', '#fdd835', '#43a047'], rnd(seed, 1, 470));
      s += `<line x1="${f(b[0])}" y1="${f(b[1])}" x2="${f(t[0])}" y2="${f(t[1])}" stroke="#7d848c" stroke-width=".08"/>`
        + `<path d="M${f(t[0] - 1.5)} ${f(t[1] + 0.55)}Q${f(t[0])} ${f(t[1] - 0.6)} ${f(t[0] + 1.5)} ${f(t[1] + 0.55)}Z" fill="${col}" stroke="${mix(col, '#000000', 0.2)}" stroke-width=".05"/>`;
    }
    return s;
  }
  function paddlingPool(V, x, y) {
    const c = V.p(x, y, 0.25);
    return `<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx="1.3" ry="${f(1.3 * SE)}" fill="#4fc3f7" stroke="#e3f2fd" stroke-width=".22"/><ellipse cx="${f(c[0] - 0.3)}" cy="${f(c[1] - 0.1)}" rx=".5" ry="${f(0.5 * SE)}" fill="#b3e5fc" opacity=".7"/>`;
  }
  function barbecue(V, x, y) {
    const g = V.p(x, y, 0), c = V.p(x, y, 0.9);
    return `<line x1="${f(g[0] - 0.3)}" y1="${f(g[1])}" x2="${f(c[0])}" y2="${f(c[1])}" stroke="#2b2b2b" stroke-width=".07"/><line x1="${f(g[0] + 0.3)}" y1="${f(g[1])}" x2="${f(c[0])}" y2="${f(c[1])}" stroke="#2b2b2b" stroke-width=".07"/>`
      + `<path d="M${f(c[0] - 0.45)} ${f(c[1])}a.45 .4 0 0 0 .9 0z" fill="#262626"/><path d="M${f(c[0] - 0.45)} ${f(c[1] - 0.02)}a.45 .35 0 0 1 .9 0z" fill="#3a3a3a"/>`
      + `<circle cx="${f(c[0] + 0.2)}" cy="${f(c[1] - 0.7)}" r=".35" fill="#eeeeee" opacity=".45"/><circle cx="${f(c[0] + 0.45)}" cy="${f(c[1] - 1.3)}" r=".5" fill="#eeeeee" opacity=".3"/>`;
  }
  function gardenLight(V, x, y) {
    const g = V.p(x, y, 0), t = V.p(x, y, 0.75);
    return (CTX.night ? `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="2.2" ry="${f(2.2 * SE)}" fill="${LIGHT}" opacity=".3"/><circle cx="${f(t[0])}" cy="${f(t[1])}" r=".7" fill="${LIGHT}" opacity=".35"/>` : '')
      + `<line x1="${f(g[0])}" y1="${f(g[1])}" x2="${f(t[0])}" y2="${f(t[1])}" stroke="#3b3f45" stroke-width=".1"/><circle cx="${f(t[0])}" cy="${f(t[1])}" r=".16" fill="${CTX.night ? LIGHT2 : '#e8e3c8'}"/>`;
  }

  // Presents, wrapped, piled up (under a tree, or by the door on your birthday)
  function presents(V, x, y, seed, n = 3) {
    const wraps = [['#e53935', '#ffd54f'], ['#1e88e5', '#ffffff'], ['#43a047', '#e53935'], ['#ffd54f', '#8e24aa'], ['#8e24aa', '#ffd54f'], ['#f5f5f5', '#e53935']];
    let s = '';
    for (let k = 0; k < n; k++) {
      const [a, b] = wraps[(seed + k * 2) % wraps.length], sz = 0.55 + rnd(seed, k, 440) * 0.35;
      const px = x + (k - (n - 1) / 2) * 0.75, py = y + (k % 2) * 0.45, ang = rnd(seed, k, 441);
      s += box(V, px, py, ang, sz, sz, 0, sz * (0.7 + rnd(seed, k, 442) * 0.5), [a, mix(a, '#000000', 0.25)], mix(a, '#ffffff', 0.15));
      const tp = V.p(px, py, sz * 1.25);
      s += `<path d="M${f(tp[0])} ${f(tp[1])}c-.25 -.25 -.45 -.05 -.2 .1M${f(tp[0])} ${f(tp[1])}c.25 -.25 .45 -.05 .2 .1" stroke="${b}" stroke-width=".1" fill="none"/>`;
    }
    return s;
  }

  // A reindeer of white wire and lights (in a front garden at Christmas), facing ang
  function reindeer(V, x, y, ang, seed) {
    const col = rnd(seed, 1, 450) < 0.5 ? 'rgb(255,236,179)' : 'rgb(235,245,255)', u = [Math.cos(ang), Math.sin(ang)];
    const P = (a, z) => V.p(x + u[0] * a, y + u[1] * a, z);
    const seg = (p, q, w = 0.13) => `<line x1="${f(p[0])}" y1="${f(p[1])}" x2="${f(q[0])}" y2="${f(q[1])}" stroke="${col}" stroke-width="${w}" stroke-linecap="round"/>`;
    let s = CTX.night ? `<ellipse cx="${f(P(0, 0.9)[0])}" cy="${f(P(0, 0.9)[1])}" rx="1.6" ry="1.2" fill="${col}" opacity=".22"/>` : '';
    s += seg(P(-0.5, 0), P(-0.5, 0.75)) + seg(P(0.5, 0), P(0.5, 0.75)) + seg(P(-0.6, 0.8), P(0.6, 0.8), 0.35)
      + seg(P(0.6, 0.85), P(0.85, 1.45)) + `<circle cx="${f(P(0.95, 1.5)[0])}" cy="${f(P(0.95, 1.5)[1])}" r=".2" fill="${col}"/>`
      + seg(P(0.85, 1.6), P(0.7, 2.05), 0.07) + seg(P(0.78, 1.85), P(0.55, 1.95), 0.07) + seg(P(1.0, 1.6), P(1.15, 2.05), 0.07)
      + `<circle cx="${f(P(1.12, 1.48)[0])}" cy="${f(P(1.12, 1.48)[1])}" r=".08" fill="rgb(229,57,53)"/>`;
    return s;
  }

  function candyCane(V, x, y) {
    const b = V.p(x, y, 0), t = V.p(x, y, 0.85);
    return `<path d="M${f(b[0])} ${f(b[1])}L${f(t[0])} ${f(t[1])}q0 -.32 .25 -.32q.25 0 .25 .25" fill="none" stroke="#ffffff" stroke-width=".16" stroke-linecap="round"/>`
      + `<path d="M${f(b[0])} ${f(b[1])}L${f(t[0])} ${f(t[1])}q0 -.32 .25 -.32q.25 0 .25 .25" fill="none" stroke="rgb(229,57,53)" stroke-width=".16" stroke-dasharray=".12 .12" stroke-linecap="round"/>`;
  }

  // A wreath on the front door (x, y: the front wall)
  function wreath(V, x, y) {
    const c = V.p(x, y, 1.6);
    return `<circle cx="${f(c[0])}" cy="${f(c[1])}" r=".45" fill="none" stroke="#2e7d32" stroke-width=".26"/>`
      + `<circle cx="${f(c[0] - 0.2)}" cy="${f(c[1] - 0.2)}" r=".06" fill="rgb(229,57,53)"/><circle cx="${f(c[0] + 0.25)}" cy="${f(c[1] + 0.05)}" r=".06" fill="rgb(229,57,53)"/>`
      + `<path d="M${f(c[0])} ${f(c[1] + 0.34)}l-.18 -.12v.24zM${f(c[0])} ${f(c[1] + 0.34)}l.18 -.12v.24z" fill="rgb(229,57,53)"/>`;
  }

  function gravestone(V, x, y, ang, seed) {
    const u = [Math.cos(ang), Math.sin(ang)], a = V.p(x - u[0] * 0.35, y - u[1] * 0.35, 0), b = V.p(x + u[0] * 0.35, y + u[1] * 0.35, 0), h = 0.75 + rnd(seed, 1, 452) * 0.3;
    const at = V.p(x - u[0] * 0.35, y - u[1] * 0.35, h), bt = V.p(x + u[0] * 0.35, y + u[1] * 0.35, h), m = V.p(x, y, h * 0.6);
    return `<path d="M${f(a[0])} ${f(a[1])}L${f(at[0])} ${f(at[1])}Q${f((at[0] + bt[0]) / 2)} ${f(Math.min(at[1], bt[1]) - 0.45)} ${f(bt[0])} ${f(bt[1])}L${f(b[0])} ${f(b[1])}z" fill="#9ea4aa" stroke="#6f767d" stroke-width=".06"/>`
      + `<text x="${f(m[0])}" y="${f(m[1])}" font-size=".32" font-family="sans-serif" font-weight="700" fill="#5b6168" text-anchor="middle">RIP</text>`;
  }

  // An Easter bunny sitting in a garden
  function bunny(V, x, y) {
    const b = V.p(x, y, 0.4), h = V.p(x + 0.3, y, 0.85), col = '#f3ece4';
    return `<ellipse cx="${f(b[0])}" cy="${f(b[1] + 0.3)}" rx=".6" ry=".2" fill="#000000" opacity=".15"/><ellipse cx="${f(b[0])}" cy="${f(b[1])}" rx=".5" ry=".42" fill="${col}"/>`
      + `<circle cx="${f(b[0] - 0.48)}" cy="${f(b[1])}" r=".15" fill="#ffffff"/><circle cx="${f(h[0])}" cy="${f(h[1])}" r=".3" fill="${col}"/>`
      + `<ellipse cx="${f(h[0] - 0.1)}" cy="${f(h[1] - 0.45)}" rx=".08" ry=".3" fill="${col}"/><ellipse cx="${f(h[0] + 0.1)}" cy="${f(h[1] - 0.47)}" rx=".08" ry=".3" fill="${col}"/>`
      + `<ellipse cx="${f(h[0] + 0.1)}" cy="${f(h[1] - 0.45)}" rx=".04" ry=".2" fill="rgb(244,143,177)"/><circle cx="${f(h[0] + 0.12)}" cy="${f(h[1] - 0.03)}" r=".045" fill="#3e2723"/>`;
  }

  // Bunting: little flags on a string from a to b, z up
  function bunting(V, a, b, z, cols) {
    const p = V.p(a[0], a[1], z), q = V.p(b[0], b[1], z), n = Math.max(3, Math.round(Math.hypot(q[0] - p[0], q[1] - p[1]) / 0.6));
    let s = `<path d="M${f(p[0])} ${f(p[1])}Q${f((p[0] + q[0]) / 2)} ${f((p[1] + q[1]) / 2 + 0.6)} ${f(q[0])} ${f(q[1])}" fill="none" stroke="#5d4037" stroke-width=".04"/>`;
    for (let k = 0; k < n; k++) {
      const t0 = (k + 0.2) / n, t1 = (k + 0.8) / n, sag = (t) => 4 * t * (1 - t) * 0.3;
      const x0 = p[0] + (q[0] - p[0]) * t0, y0 = p[1] + (q[1] - p[1]) * t0 + sag(t0), x1 = p[0] + (q[0] - p[0]) * t1, y1 = p[1] + (q[1] - p[1]) * t1 + sag(t1);
      s += `<path d="M${f(x0)} ${f(y0)}L${f(x1)} ${f(y1)}L${f((x0 + x1) / 2)} ${f((y0 + y1) / 2 + 0.4)}z" fill="${cols[k % cols.length]}"/>`;
    }
    return s;
  }

  // Your house's energy: the car charging (a glow and a bolt), the heat pump (puffs when running)
  function chargeGlow(V, x, y) {
    const g = V.p(x, y, 0), t = V.p(x, y, 3.2);
    return `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="3.6" ry="${f(3.6 * SE)}" fill="rgb(80,200,255)" opacity=".3"><animate attributeName="opacity" values=".15;.45;.15" dur="2s" repeatCount="indefinite"/></ellipse>`
      + `<path d="M${f(t[0] + 0.2)} ${f(t[1] - 1)}l-.75 1.05h.55l-.3 .95l.95 -1.25h-.6z" fill="rgb(120,235,255)" stroke="rgb(20,90,140)" stroke-width=".08"><animate attributeName="opacity" values=".5;1;.5" dur="2s" repeatCount="indefinite"/></path>`;
  }

  function heatPump(V, x, y, ang, running) {
    let s = box(V, x, y, ang, 1.1, 0.45, 0, 0.95, ['#eceef1', '#c4c9cf'], '#dde1e5');
    const c = V.p(x, y, 0.5);
    s += `<circle cx="${f(c[0])}" cy="${f(c[1])}" r=".32" fill="#5d636b"/>`;
    if (running) {
      let m = '';
      m += `<g><animateTransform attributeName="transform" type="rotate" from="0 ${f(c[0])} ${f(c[1])}" to="360 ${f(c[0])} ${f(c[1])}" dur=".8s" repeatCount="indefinite"/>`
        + `<line x1="${f(c[0] - 0.28)}" y1="${f(c[1])}" x2="${f(c[0] + 0.28)}" y2="${f(c[1])}" stroke="#c9ced4" stroke-width=".1"/><line x1="${f(c[0])}" y1="${f(c[1] - 0.28)}" x2="${f(c[0])}" y2="${f(c[1] + 0.28)}" stroke="#c9ced4" stroke-width=".1"/></g>`;
      const t = V.p(x, y, 1.1);
      for (let k = 0; k < 3; k++) {
        m += `<circle cx="${f(t[0])}" cy="${f(t[1])}" r=".4" fill="#f4f7fa" opacity="0">`
          + `<animate attributeName="cy" from="${f(t[1])}" to="${f(t[1] - 4)}" dur="3s" begin="${k}s" repeatCount="indefinite"/>`
          + `<animate attributeName="r" from=".3" to="1.4" dur="3s" begin="${k}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values="0;.8;0" dur="3s" begin="${k}s" repeatCount="indefinite"/></circle>`;
      }
      s += m;
    }
    return s;
  }

  /* A house's garden (scene.plots, from src/scene.py _plots): {ground: [svg] (drawn on the ground),
   * things: [[depth, svg]] (with the buildings and trees)}. Front: a path to the door, a driveway
   * (some with a car, or a garage), a hedge or low wall; back: fences or hedges, a patio or a
   * conservatory, a shed, a trampoline, a washing line, bushes, flower beds. Your house: your car on
   * the drive (glowing while charging) and the heat pump. */
  function plotBits(V, P, on, isHome, inBuilding = () => false, lots = false, onRoad = () => false) {
    const ground = [], things = [], id = P.id || 0, r = (k) => rnd(id, k, 300), energy = isHome ? (CTX.energy || {}) : {};
    // (kept to the island, out of buildings (e.g. a garden running into the house next door), and
    // off the streets, pavements and footpaths, all round it, rad m; kerb: only off the road itself)
    const clear = (x, y, rad, kerb) => on(x, y) && !onRoad(x, y, rad, kerb)
      && !inBuilding(x, y) && (!rad || [[1, 0], [-1, 0], [0, 1], [0, -1]].every(([a, b]) => !inBuilding(x + a * rad, y + b * rad)));
    const thing = (x, y, svg, rad = 0.5, kerb = false) => { if (svg && clear(x, y, rad, kerb)) things.push([V.d(x, y), svg]); };
    // A fence, wall or hedge in short pieces, each drawn in its place among the buildings (in front of
    // one, behind another), and none off the island's edge or through a building
    const run = (a, b, kind) => {  // (the front hedge; the gardens' own boundaries: see gardenFences)
      const ok = (x, y) => on(x, y) && !nearBuilding(inBuilding, x, y) && !onRoad(x, y, 0.1);
      for (const [p, q] of clearPieces(a, b, ok)) {
        const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2;
        things.push([V.d(mx, my), boundary(V, p, q, kind)]);
      }
    };
    const angU = Math.atan2(P.u[1], P.u[0]), angN = Math.atan2(P.n[1], P.n[0]);
    const {hl, hf, hb} = P, fr = P.f || 0, bk = P.b || 0, w = Math.max(P.w || hl + 1, hl);
    const sd = r(2) < 0.5 ? 1 : -1;
    // the front
    const drive = fr >= 4.2 && (isHome || r(1) < 0.5), dl = sd * Math.max(0, Math.min(hl * 0.5, w - 1.8));
    const pl = drive ? -sd * Math.min(hl * 0.4, 1.6) : 0;
    if (fr >= 0.8) ground.push(poly(plotQuad(V, P, -hf - fr, -hf, pl - 0.55, pl + 0.55), snowy('#d8d0c0', 0.6)));
    if (drive) {
      ground.push(poly(plotQuad(V, P, -hf - fr, -hf - 0.2, dl - 1.5, dl + 1.5), snowy(r(5) < 0.5 ? '#bdb6aa' : '#d3c7ad', 0.5), ' stroke="#a59e92" stroke-width=".15"'));
      const carHere = isHome ? !!energy.car : r(3) < 0.55;
      if (carHere) {
        const [x, y] = PW(P, -hf - Math.min(fr / 2, 3.2), dl);
        thing(x, y, car(V, [x, y, angN * 180 / Math.PI, Math.floor(r(4) * 10)]) + (isHome && energy.charging ? chargeGlow(V, x, y) : ''));
      }
    } else if (isHome && energy.car) {
      // (no room for a drive: your car at the kerb outside)
      const [x, y] = PW(P, -hf - fr - PAVE - 0.95, 0);
      thing(x, y, car(V, [x, y, angU * 180 / Math.PI, 3]) + (energy.charging ? chargeGlow(V, x, y) : ''));
    }
    // (a garage beside a detached house, at the end of the drive)
    if (!isHome && drive && w - hl >= 3.2 && r(17) < 0.4) {
      const [x, y] = PW(P, -hf + 3, sd * (hl + 1.6));
      thing(x, y, box(V, x, y, angN, 5.6, 2.8, 0, 2.4, ['#ebe5da', '#c9c1b2'], snowy('#8a8f96', 0.8)));
    }
    if (fr >= 1.5 && r(6) < 0.45) {
      // a hedge or low wall along the pavement, with gaps for the path and the drive
      const kind = r(7) < 0.6 ? 'hedge' : 'wall', s = -hf - fr + 0.4, gaps = [[pl - 0.8, pl + 0.8]].concat(drive ? [[dl - 1.7, dl + 1.7]] : []);
      let l0 = -w;
      for (const [g0, g1] of gaps.sort((a, b) => a[0] - b[0]).concat([[w, w]])) {
        if (g0 - l0 > 0.6) run(PW(P, s, l0), PW(P, s, g0), kind);
        l0 = Math.max(l0, g1);
      }
    }
    if (fr >= 1.6 && r(8) < 0.35) {
      // flowers under the front window
      const l0 = -sd * 0.9, l1 = -sd * Math.max(1.2, hl * 0.9);
      ground.push(flowerBed(V, [PW(P, -hf - 1.1, l0), PW(P, -hf - 1.1, l1), PW(P, -hf - 0.2, l1), PW(P, -hf - 0.2, l0)], id + 1));
    }
    // wheelie bins beside the house (or by the front door), out at the kerb on bin day (your bin
    // sensor: yours, and most of the street's)
    const hs = CTX.home || {};
    // (only the bins being collected go out: those the calendar or sensor names, else all of them)
    const binDay = hs.bins === true && (isHome || r(56) < 0.75);
    if (fr >= 1 || binDay) {
      const mine = ['general', 'recycling'].concat(r(57) < 0.5 ? ['garden'] : [], r(58) < 0.6 ? ['food'] : [], r(59) < 0.2 ? ['glass'] : []);
      const kinds = hs.bin_kinds || [], side2 = -sd, beside = w - hl >= 1.2;
      let kIn = 0, kOut = 0;
      for (const kind of mine) {
        const out = binDay && (!kinds.length || kinds.includes(kind)), small = kind === 'food' || kind === 'glass';
        const k = out ? kOut++ : kIn++;
        const [x, y] = out ? PW(P, -hf - fr - 0.75, side2 * (hl * 0.6 + k * 0.8)) : beside ? PW(P, -hf + 0.5 + k * 0.8, side2 * (hl + 0.55)) : PW(P, -hf - 0.55, side2 * Math.max(0.3, hl - 0.5 - k * 0.75));
        const col = BIN_COLS[kind];
        thing(x, y, small ? box(V, x, y, angU, 0.4, 0.34, 0, 0.42, [col, mix(col, '#000000', 0.3)], mix(col, '#000000', 0.15)) : wheelieBin(V, x, y, angU, col), 0.3, out);
      }
    }
    // your garage, beside the house: its door up while your garage sensor says it's open
    if (isHome && hs.garage != null && w - hl >= 3) {
      const [x, y] = PW(P, -hf + 3, sd * (hl + 1.6));
      let g = box(V, x, y, angN, 5.6, 2.8, 0, 2.4, ['#ebe5da', '#c9c1b2'], snowy('#8a8f96', 0.8));
      const [, aw] = V.n(-P.n[0], -P.n[1]);
      if (aw < 0) {
        const a = PW(P, -hf + 0.2, sd * (hl + 1.6) - 1.15), b = PW(P, -hf + 0.2, sd * (hl + 1.6) + 1.15);
        g += poly([V.p(a[0], a[1], 0), V.p(b[0], b[1], 0), V.p(b[0], b[1], 2.05), V.p(a[0], a[1], 2.05)], hs.garage ? (CTX.night ? LIGHT2 : '#2a2a2a') : '#f0f0f0', ' stroke="#9aa0a6" stroke-width=".06"');
      }
      thing(x, y, g, 0);
    }
    // the back garden through the year: a table and parasol in summer (a paddling pool in some, a
    // barbecue on a warm day), a table and chairs in spring and autumn, all put away in winter
    if (bk >= 4 && !CTX.snow && CTX.season !== 'winter') {
      const sdx = r(11) < 0.5 ? 1 : -1, pd2 = Math.min(3, bk * 0.35);
      const summer = CTX.season === 'summer', warm = CTX.temp != null && CTX.temp >= 18;
      if (r(60) < (summer ? 0.22 : 0.12)) { const [x, y] = PW(P, hb + pd2 * 0.55, sdx * Math.max(0, hl * 0.4)); thing(x, y, gardenTable(V, x, y, angU, summer && !CTX.wet, id), 1.2); }
      if (summer && !CTX.wet && !CTX.cold && bk >= 7 && r(61) < 0.07) { const [x, y] = PW(P, hb + bk * 0.6, -sdx * Math.max(0, w - 2.2)); thing(x, y, paddlingPool(V, x, y), 1.3); }
      if (warm && !CTX.wet && !CTX.night && r(62) < 0.15) { const [x, y] = PW(P, hb + pd2 + 0.6, -sdx * Math.max(0, w - 1.5)); thing(x, y, barbecue(V, x, y), 0.5); }
    }
    // your garden lights, round the back garden, while they're on
    if (isHome && hs.lights && bk >= 2) {
      for (const [s0, l0] of [[0.35, 1], [0.35, -1], [0.85, 1], [0.85, -1]]) {
        const [x, y] = PW(P, hb + bk * s0, l0 * Math.max(0.5, w - 0.5));
        thing(x, y, gardenLight(V, x, y), 0.2);
      }
    }
    // Christmas, at the houses with lights up (and yours), each its own way: a tree with presents
    // under it, a wreath on the door, a light-up reindeer, candy canes along the path
    const O = CTX.occ || {};
    if (O.xmas && (isHome || rnd(id, 35) < 0.4)) {
      const side = -sd * Math.max(1.2, Math.min(hl * 0.6, w - 1));
      if (fr >= 1.6 && (isHome || r(43) < 0.75)) {
        const [x, y] = PW(P, -hf - Math.min(fr * 0.5, 1.6), side);
        thing(x, y, xmasTree(V, x, y, id, isHome ? 1.4 : 1.1 + r(37) * 0.3));
        const [gx, gy] = PW(P, -hf - Math.max(0.6, Math.min(fr * 0.5, 1.6) - 0.6), side + sd * 1.1);
        thing(gx, gy, presents(V, gx, gy, id, isHome ? 3 : 2), 0.4);
      }
      if (isHome || r(44) < 0.6) { const [x, y] = PW(P, -hf - 0.05, pl); thing(x, y, wreath(V, x, y), 0); }
      if (fr >= 3 && (isHome || r(45) < 0.3)) {
        const [x, y] = PW(P, -hf - fr * 0.55, -side * 0.9);
        thing(x, y, reindeer(V, x, y, angU + (r(46) < 0.5 ? 0 : Math.PI), id));
      }
      if (fr >= 2 && r(47) < 0.3) {
        for (let s0 = -hf - 0.8; s0 > -hf - fr + 0.4; s0 -= 1.1) for (const d of [-0.75, 0.75]) { const [x, y] = PW(P, s0, pl + d); thing(x, y, candyCane(V, x, y)); }
      }
    }
    // Halloween: pumpkins by the path (lit at night), and gravestones in some front gardens
    if (O.halloween && (isHome || r(16) < 0.4) && fr >= 0.8) {
      for (let k = 0, n = 1 + Math.floor(r(48) * 3); k < n; k++) {
        const [x, y] = PW(P, -hf - 0.7 - k * 0.15, pl + 1.0 + k * 0.85);
        thing(x, y, pumpkin(V, x, y, 1.3 + r(49 + k) * 0.6));
      }
      if (fr >= 3 && r(52) < 0.45) {
        for (let k = 0; k < 2 + Math.floor(r(53) * 2); k++) {
          const [x, y] = PW(P, -hf - 1.2 - (k % 2) * 1.1, -sd * (1 + k * 1.0));
          thing(x, y, gravestone(V, x, y, angU, id + k));
        }
      }
    }
    // the back
    if (bk >= 2) {
      const kind = r(9) < 0.25 ? 'hedge' : 'fence', sd2 = r(11) < 0.5 ? 1 : -1;
      if (!lots) {
        // (an older map, without the gardens' own boundaries: a rectangle behind the house)
        for (const l of [w, -w]) run(PW(P, hb, l), PW(P, hb + bk, l), kind);
        run(PW(P, hb + bk, -w), PW(P, hb + bk, w), kind);
      }
      const cons = !isHome && bk >= 6 && r(12) < 0.1, pd = Math.min(3, bk * 0.35);
      if (cons) {
        const [x, y] = PW(P, hb + 1.5, 0);
        thing(x, y, box(V, x, y, angU, Math.max(2.5, hl * 1.1), 3, 0, 2.6, ['#d6ebf5', '#a9c9dc'], snowy('#eef6fa', 0.5)));
      } else if (r(13) < 0.6) {
        ground.push(poly(plotQuad(V, P, hb, hb + pd, -hl * 0.85, hl * 0.85), snowy('#d9d1c1', 0.6), ' stroke="#c4baa6" stroke-width=".12"'));
      }
      if (bk >= 5 && r(15) < 0.4) {
        const s0 = hb + pd + 0.5, s1 = hb + bk - 1.2, l1 = -sd2 * (w - 0.25), l0 = -sd2 * (w - 1.0);
        if (s1 - s0 > 1.5) ground.push(flowerBed(V, [PW(P, s0, l0), PW(P, s0, l1), PW(P, s1, l1), PW(P, s1, l0)], id + 2));
      }
      if (bk >= 7 && r(10) < 0.45) {
        const [x, y] = PW(P, hb + bk - 1.5, sd2 * Math.max(0, w - 1.4));
        thing(x, y, box(V, x, y, angU, 2.2, 1.8, 0, 2.1, ['#9b7a55', '#7d5f40'], snowy('#5d4a3a', 0.85)));
      }
      if (bk >= 8 && r(14) < 0.09) { const [x, y] = PW(P, hb + bk * 0.55, -sd2 * w * 0.35); thing(x, y, trampoline(V, x, y)); }
      if (bk >= 6 && r(18) < 0.08) {
        const a = PW(P, hb + pd + 0.8, -sd2 * Math.max(0, w - 1)), b = PW(P, hb + bk - 1.2, -sd2 * Math.max(0, w - 1)), m = PW(P, hb + bk / 2, -sd2 * (w - 1));
        thing(m[0], m[1], washingLine(V, a, b, id));
      }
      if (r(19) < 0.35) {
        for (let k = 0; k < 2 + Math.floor(r(20) * 2); k++) {
          const [x, y] = PW(P, hb + bk - 1.1, -sd2 * (w - 1.1 - k * 1.3));
          thing(x, y, bush(V, x, y, 0.8 + r(21 + k) * 0.5, id + k));
        }
      }
    }
    // snow: a snowman in some gardens (and yours)
    if (CTX.snow && (isHome || r(40) < 0.15)) {
      const [x, y] = bk >= 4 ? PW(P, hb + bk * 0.5, (r(41) * 2 - 1) * (w - 1.5)) : fr >= 3 ? PW(P, -hf - fr * 0.5, -sd * Math.max(0.8, hl * 0.6)) : [null, null];
      if (x !== null) thing(x, y, snowman(V, x, y, id));
    }
    // Easter: eggs hidden about the back garden
    if (CTX.occ && CTX.occ.easter && !CTX.snow && bk >= 3 && (isHome || r(22) < 0.35)) {
      const cols = ['rgb(255,138,128)', 'rgb(255,213,79)', 'rgb(129,212,250)', 'rgb(174,213,129)', 'rgb(206,147,216)'];
      for (let k = 0; k < 3 + Math.floor(r(23) * 3); k++) {
        const [x, y] = PW(P, hb + 1 + r(24 + k) * (bk - 2), (r(30 + k) * 2 - 1) * (w - 0.8)), c = V.p(x, y, 0.2);
        ground.push(`<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx=".6" ry=".8" fill="${cols[(k + id) % cols.length]}" stroke="#ffffff" stroke-width=".08"/>`
          + `<path d="M${f(c[0] - 0.55)} ${f(c[1])}q.28 -.2 .55 0t.55 0" fill="none" stroke="#ffffff" stroke-width=".1"/>`);
      }
      if (isHome || r(54) < 0.4) { const [x, y] = PW(P, hb + bk * 0.45, (r(55) * 2 - 1) * (w - 1.2)); thing(x, y, bunny(V, x, y)); }
    }
    // Valentine's: a heart floating up from some houses (and yours) now and then
    if (CTX.occ && CTX.occ.valentines && (isHome || r(25) < 0.12)) {
      const [x, y] = PW(P, 0, 0), t0 = V.p(x, y, 9);
      for (let k = 0; k < (isHome ? 3 : 1); k++) {
        const dur = (4 + r(26 + k) * 2).toFixed(1), begin = (r(28 + k) * 4 + k * 1.4).toFixed(1), hx = t0[0] + (k - 1) * 1.2, hy = t0[1];
        const heart = `M${f(hx)} ${f(hy + 0.35)}c-.6 -.45 -.9 -.75 -.9 -1.05c0 -.3 .25 -.5 .5 -.5c.2 0 .35 .1 .4 .25c.05 -.15 .2 -.25 .4 -.25c.25 0 .5 .2 .5 .5c0 .3 -.3 .6 -.9 1.05z`;
        things.push([V.d(x, y) - 0.01, (`<path d="${heart}" fill="rgb(236,64,122)" opacity="0"><animateTransform attributeName="transform" type="translate" values="0 0;.6 -5" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.15;.7;1" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/></path>`)]);
      }
    }
    // a birthday: balloons tied up by your front door
    if (isHome && CTX.occ && CTX.occ.birthday) {
      const [x, y] = PW(P, -hf - 0.5, Math.min(hl - 0.6, 1.6)), g = V.p(x, y, 0), cols = ['rgb(239,83,80)', 'rgb(66,165,245)', 'rgb(255,202,40)', 'rgb(171,71,188)', 'rgb(102,187,106)'];
      let s = '';
      cols.forEach((col, k) => {
        const bx = g[0] + (k - 2) * 0.55, by = g[1] - 5 - (k % 2) * 0.8, dur = (2.4 + k * 0.3).toFixed(1);
        s += `<g><animateTransform attributeName="transform" type="translate" values="0 0;${(k % 2 ? 0.25 : -0.25)} -.35;0 0" dur="${dur}s" repeatCount="indefinite"/>`
          + `<path d="M${f(g[0])} ${f(g[1])}Q${f((g[0] + bx) / 2 + 0.3)} ${f((g[1] + by) / 2)} ${f(bx)} ${f(by + 0.7)}" fill="none" stroke="#9e9e9e" stroke-width=".05"/>`
          + `<ellipse cx="${f(bx)}" cy="${f(by)}" rx=".55" ry=".7" fill="${col}"/><ellipse cx="${f(bx - 0.18)}" cy="${f(by - 0.25)}" rx=".12" ry=".2" fill="#ffffff" opacity=".6"/></g>`;
      });
      thing(x, y, s);
      const [gx, gy] = PW(P, -hf - 1.1, Math.min(hl - 0.6, 1.6) - 1.2);
      thing(gx, gy, presents(V, gx, gy, id + 7, 3));
      const a = PW(P, -hf - 0.1, -hl * 0.95), b = PW(P, -hf - 0.1, hl * 0.95), m = PW(P, -hf - 0.2, 0);
      thing(m[0], m[1], bunting(V, a, b, 2.6, ['rgb(239,83,80)', 'rgb(66,165,245)', 'rgb(255,202,40)', 'rgb(102,187,106)', 'rgb(171,71,188)']));
    }
    // your heat pump, beside the house at the back
    if (isHome && energy.heat !== null && energy.heat !== undefined) {
      const [x, y] = w - hl > 1.2 ? PW(P, hb - 1.2, hl + 0.55) : PW(P, hb + 0.6, hl * 0.55);
      thing(x, y, heatPump(V, x, y, w - hl > 1.2 ? angN : angU, !!energy.heat));
    }
    return {ground, things};
  }

  // Street furniture: a bench, a post box, a bin, a bus stop (a shelter and its sign)
  function furniture(V, x, y, kind, ang) {
    if (kind === 'bench') {
      const bx = x - Math.sin(ang) * 0.25, by = y + Math.cos(ang) * 0.25;
      return box(V, x, y, ang, 1.7, 0.5, 0.35, 0.47, ['#9c7650', '#7b5c3e'], snowy('#b08a5f', 0.8)) + box(V, bx, by, ang, 1.7, 0.08, 0.47, 0.95, ['#9c7650', '#7b5c3e'], '#8a6a46');
    }
    if (kind === 'xmas_tree') return xmasTree(V, x, y, Math.round(x * 7 + y), 2.4);
    if (kind === 'post_box') return box(V, x, y, 0, 0.55, 0.55, 0, 1.15, ['#d32f2f', '#a52323'], '#2b2b2b');
    if (kind === 'bin') return box(V, x, y, 0, 0.45, 0.45, 0, 0.9, ['#2e7d32', '#1f5f24'], '#1b1b1b');
    if (kind === 'bus_stop') {
      const px = x + Math.cos(ang) * 2, py = y + Math.sin(ang) * 2, a = V.p(px, py, 0), b = V.p(px, py, 2.9);
      return box(V, x, y, ang, 3, 1.2, 0, 2.4, ['#d7e8f2', '#a9c4d4'], snowy('#4a5560', 0.8))
        + `<line x1="${f(a[0])}" y1="${f(a[1])}" x2="${f(b[0])}" y2="${f(b[1])}" stroke="#5f6670" stroke-width=".14"/><circle cx="${f(b[0])}" cy="${f(b[1])}" r=".42" fill="#d32f2f" stroke="#ffffff" stroke-width=".1"/>`;
    }
    return '';
  }

  // Moving things: a car or a bus along a path, people walking, ducks paddling, a train
  /* A vehicle's sprite as it looks on a street at the angle seen (it's drawn flat and turned to the
   * way it's going): shorter and narrower where the street runs across the screen, as the street
   * is, so it stays in its lane. From the street's stretches, by length. */
  function onStreet(V, p, sprite) {
    let kl = 0, kw = 0, tot = 0;
    for (let i = 0; i < p.length - 1; i++) {
      const dx = p[i + 1][0] - p[i][0], dy = p[i + 1][1] - p[i][1], l = Math.hypot(dx, dy);
      if (!l) continue;
      const a = V.p(0, 0, 0), u = V.p(dx / l, dy / l, 0), v = V.p(-dy / l, dx / l, 0);
      const ux = u[0] - a[0], uy = u[1] - a[1], ul = Math.hypot(ux, uy) || 1, vx = v[0] - a[0], vy = v[1] - a[1];
      kl += ul * l; kw += Math.abs(ux * vy - uy * vx) / ul * l; tot += l;
    }
    return tot ? `<g transform="scale(${(kl / tot).toFixed(3)} ${(kw / tot).toFixed(3)})">${sprite}</g>` : sprite;
  }
  // (a vehicle's lane: on the left, clear of the cars parked at the kerb, not over the middle)
  const laneOf = (r, wid = 1.35) => Math.max(wid / 2 - 0.1, Math.min(r.w / 4, r.w / 2 - 1.9 - wid / 2));
  function mover(path, dur, begin, sprite, opts2 = '') {
    return `<g>${sprite}<animateMotion path="${path}" dur="${dur.toFixed(1)}s" begin="${begin.toFixed(1)}s" repeatCount="indefinite"${opts2}/></g>`;
  }
  // (as seen from above at an angle: a little flatter than it's long)
  function carSprite(col, len = 4.2, wid = 1.35, glass = '#7d9fc4') {
    const night = CTX.night;
    return `<rect x="${f(-len / 2)}" y="${f(-wid / 2 - 0.4)}" width="${f(len)}" height="${f(wid)}" rx=".45" fill="${col}"/>`
      + `<rect x="${f(-len * 0.24)}" y="${f(-wid / 2 - 0.25)}" width="${f(len * 0.48)}" height="${f(wid - 0.3)}" rx=".3" fill="${glass}"/>`
      + (night ? `<circle cx="${f(len / 2)}" cy="${f(-0.4 - wid * 0.25)}" r=".3" fill="${LIGHT2}"/><circle cx="${f(len / 2)}" cy="${f(-0.4 + wid * 0.25)}" r=".3" fill="${LIGHT2}"/><ellipse cx="${f(len / 2 + 2)}" cy="-.4" rx="2" ry="1" fill="${LIGHT}" opacity=".25"/>` : '');
  }
  function walker(seed, withDog = false) {
    const top = pick(TOPS, rnd(seed, 1, 350)), skin = pick(SKIN, rnd(seed, 2, 351)), dog = withDog || rnd(seed, 3, 352) < 0.3;
    const step = (0.85 + rnd(seed, 5, 354) * 0.25).toFixed(2);
    const leg = (a) => `<line x1="${a}" y1="0" x2="0" y2="-.8" stroke="#37474f" stroke-width=".2"><animate attributeName="x1" values="${a};${-a};${a}" dur="${step}s" repeatCount="indefinite"/></line>`;
    return leg(-0.3) + leg(0.3)
      + `<g><rect x="-.32" y="-1.65" width=".64" height=".95" rx=".2" fill="${top}"/><circle cx="0" cy="-1.95" r=".3" fill="${skin}"/>`
      + (dog ? `<ellipse cx=".95" cy="-.32" rx=".45" ry=".22" fill="${pick(['#8d6e4c', '#3e2723', '#d7ccc8', '#f5f5f5'], rnd(seed, 4, 353))}"/><circle cx="1.38" cy="-.48" r=".16" fill="#5d4037"/><line x1=".25" y1="-1.1" x2="1.2" y2="-.5" stroke="#555555" stroke-width=".04"/>` : '') + '</g>';
  }
  function duck(seed) {
    const brown = rnd(seed, 1, 360) < 0.5;
    return `<ellipse cx="0" cy="0" rx=".55" ry=".3" fill="${brown ? '#8d6e4c' : '#f5f5f0'}"/><circle cx=".42" cy="-.28" r=".2" fill="${brown ? '#2e7d32' : '#f5f5f0'}"/><path d="M.58 -.3l.22 .05l-.22 .07z" fill="#ff9800"/>`;
  }

  /* A school's playground: tarmac with a court and a hopscotch, beside its first wall */
  function playground(V, b) {
    const [p0, p1] = b.p, L = Math.hypot(p1[0] - p0[0], p1[1] - p0[1]);
    if (L < 6) return '';
    const ux = (p1[0] - p0[0]) / L, uy = (p1[1] - p0[1]) / L, nx = uy, ny = -ux;  // (outwards: the right of an anticlockwise wall)
    const at = (t, d) => V.p(p0[0] + ux * L * t + nx * d, p0[1] + uy * L * t + ny * d, 0);
    let s = poly([at(0.08, 1), at(0.92, 1), at(0.92, 14), at(0.08, 14)], snowy('#7f8790', 0.6));
    s += `<polygon points="${pts([at(0.2, 3), at(0.8, 3), at(0.8, 12), at(0.2, 12)])}" fill="none" stroke="#ffffff" stroke-width=".25" opacity=".85"/>`
      + `<path d="M${pts([at(0.5, 3), at(0.5, 12)]).replace(' ', 'L')}" stroke="#ffffff" stroke-width=".2" opacity=".85"/>`;
    const cols = ['#ffd54f', '#4fc3f7', '#e57373', '#81c784'];
    for (let i = 0; i < 4; i++) s += poly([at(0.84, 2 + i * 1.5), at(0.89, 2 + i * 1.5), at(0.89, 3.2 + i * 1.5), at(0.84, 3.2 + i * 1.5)], cols[i]);
    return s;
  }

  /* Fireworks over the map (Bonfire Night, New Year, at night): bursts of sparks, again and again */
  function fireworks(x0, y0, w, h) {
    let s = '';
    for (let i = 0; i < 7; i++) {
      const cx = x0 + w * (0.15 + 0.7 * rnd(i, 1, 370)), cy = y0 + h * (0.06 + 0.3 * rnd(i, 2, 371)), R = Math.min(w, h) * (0.06 + 0.05 * rnd(i, 3, 372));
      const col = pick(['rgb(255,80,80)', 'rgb(255,215,90)', 'rgb(120,200,255)', 'rgb(160,255,140)', 'rgb(255,130,240)', 'rgb(255,255,255)'], rnd(i, 4, 373));
      const dur = 4 + rnd(i, 5, 374) * 2, begin = rnd(i, 6, 375) * 5, kt = 'keyTimes="0;.35;.8;1"';
      const an = (attr, vals) => `<animate attributeName="${attr}" values="${vals}" ${kt} dur="${dur.toFixed(1)}s" begin="${begin.toFixed(1)}s" repeatCount="indefinite"/>`;
      // (the rocket going up, then the burst)
      s += `<circle cx="${f(cx)}" cy="${f(cy + R * 3)}" r="${f(R * 0.04)}" fill="${col}" opacity="0">${an('cy', `${f(cy + R * 3)};${f(cy)};${f(cy)};${f(cy)}`)}${an('opacity', '1;1;0;0')}</circle>`;
      for (let k = 0; k < 14; k++) {
        const a = k / 14 * 6.283, ex = cx + Math.cos(a) * R, ey = cy + Math.sin(a) * R + R * 0.25;
        s += `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(R * 0.075)}" fill="${col}" opacity="0">${an('cx', `${f(cx)};${f(cx)};${f(ex)};${f(ex)}`)}${an('cy', `${f(cy)};${f(cy)};${f(ey)};${f(ey)}`)}${an('opacity', '0;1;0;0')}</circle>`;
      }
    }
    return `<g class="nvfireworks">${s}</g>`;
  }

  // ---------- motion: what moves, played on a canvas ----------
  /* The drawing says what moves in SVG's own words (<animate>, <animateTransform>, <animateMotion>),
   * but the browser never plays them: a moving part inside a picture of 17,000 shapes makes it
   * paint the picture again every frame. lift() takes the moving parts out of the drawing, compile()
   * turns them into shapes a canvas can draw, and each map's Stage draws them, one frame at a
   * time, all by one clock (so nothing jumps back to its start when the map's drawn again). */
  const ANIMATED = /<animate/;
  const ANIM_TAGS = /<animate(?:Transform|Motion)?\b[^>]*\/>/g;
  /* The drawing `s` without its moving parts, each given to take(svg) with the groups it's in; one
   * it answers false for (or take null: all of them) stays where it is, still. */
  function lift(s, take) {
    if (!ANIMATED.test(s)) return s;
    if (!take) return s.replace(ANIM_TAGS, '');
    const re = /<(\/?)([a-zA-Z]+)[^>]*?(\/?)>/g, open = [];
    let found = [], m;
    while ((m = re.exec(s))) {
      const [tag, close, name, self] = m;
      if (!close && name.startsWith('animate')) { if (open.length) open[open.length - 1].moves = true; continue; }
      if (!close && !self) { open.push({at: m.index, tag, name}); continue; }
      if (!close) continue;
      const el = open.pop();
      if (!el || !el.moves) continue;
      // (a moving part inside a moving part goes with it)
      found = found.filter((q) => q.a < el.at);
      found.push({a: el.at, b: re.lastIndex, inside: open.filter((o) => o.name === 'g' && /transform|opacity/.test(o.tag)).map((o) => o.tag)});
    }
    let out = '', at = 0;
    for (const q of found) {
      const bit = s.slice(q.a, q.b), whole = q.inside.join('') + bit + '</g>'.repeat(q.inside.length);
      out += s.slice(at, q.a) + (take(whole) === false ? bit.replace(ANIM_TAGS, '') : '');
      at = q.b;
    }
    return out + s.slice(at);
  }
  // Roughly where a drawing is: its first point
  function firstPoint(s) {
    const m = /\bcx="([-\d.]+)" cy="([-\d.]+)"|\bpoints="([-\d.]+),([-\d.]+)|\bd="M([-\d.]+)[ ,]?([-\d.]+)|\bx1?="([-\d.]+)" y1?="([-\d.]+)"/.exec(s);
    if (!m) return null;
    const v = m.slice(1).filter((x) => x !== undefined).map(Number);
    return [v[0], v[1]];
  }

  // Matrices as [a, b, c, d, e, f], as SVG and canvas have them
  const ID = [1, 0, 0, 1, 0, 0];
  const mul = (p, q) => [p[0] * q[0] + p[2] * q[1], p[1] * q[0] + p[3] * q[1], p[0] * q[2] + p[2] * q[3], p[1] * q[2] + p[3] * q[3],
    p[0] * q[4] + p[2] * q[5] + p[4], p[1] * q[4] + p[3] * q[5] + p[5]];
  const rotation = (deg, x = 0, y = 0) => {
    const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    return [c, s, -s, c, x - x * c + y * s, y - x * s - y * c];
  };
  const NUM = /-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?/gi;
  const nums = (s) => (String(s).match(NUM) || []).map(Number);
  function matrixOf(str) {
    let m = ID;
    for (const [, k, a] of String(str || '').matchAll(/(\w+)\(([^)]*)\)/g)) {
      const v = nums(a);
      m = mul(m, k === 'translate' ? [1, 0, 0, 1, v[0], v[1] || 0] : k === 'scale' ? [v[0], 0, 0, v[1] === undefined ? v[0] : v[1], 0, 0]
        : k === 'rotate' ? rotation(v[0], v[1], v[2]) : k === 'matrix' ? v : ID);
    }
    return m;
  }
  // The box round a path (its points and, for curves, their handles; an arc: its ends and radii)
  const ARGS = {m: 2, l: 2, h: 1, v: 1, c: 6, s: 4, q: 4, t: 2, a: 7, z: 0};
  function pathBox(d) {
    const b = [Infinity, Infinity, -Infinity, -Infinity];
    let x = 0, y = 0, sx = 0, sy = 0;
    const to = (u, v, r = 0) => { b[0] = Math.min(b[0], u - r); b[1] = Math.min(b[1], v - r); b[2] = Math.max(b[2], u + r); b[3] = Math.max(b[3], v + r); };
    for (const [, c, a] of d.matchAll(/([a-z])([^a-z]*)/gi)) {
      const k = c.toLowerCase(), rel = c === k, n = ARGS[k], v = nums(a);
      if (k === 'z') { x = sx; y = sy; continue; }
      for (let i = 0; i + n <= v.length; i += n) {
        const q = v.slice(i, i + n), ox = rel ? x : 0, oy = rel ? y : 0;
        if (k === 'h') x = ox + q[0]; else if (k === 'v') y = oy + q[0];
        else if (k === 'a') { x = ox + q[5]; y = oy + q[6]; to(x, y, Math.max(q[0], q[1])); }
        else { for (let j = 0; j < n; j += 2) to(ox + q[j], oy + q[j + 1]); x = ox + q[n - 2]; y = oy + q[n - 1]; }
        to(x, y);
        if (k === 'm' && !i) { sx = x; sy = y; }
      }
    }
    return b;
  }

  // An <animate…>'s value at time t (s): its steps, how far through, eased straight between them
  function timed(el) {
    const a = (k) => el.getAttribute(k);
    const o = {attr: a('attributeName'), type: a('type'), dur: parseFloat(a('dur')) || 1, begin: parseFloat(a('begin')) || 0};
    o.vals = (a('values') ? a('values').split(';') : a('from') != null ? [a('from'), a('to')] : []).map((v) => v.trim()).filter(Boolean);
    const kt = a('keyTimes');
    o.at = kt ? kt.split(';').map(Number) : o.vals.map((v, i) => i / (o.vals.length - 1));
    o.v = o.vals.map(nums);
    return o;
  }
  function through(o, t) { const p = ((t - o.begin) / o.dur) % 1; return p < 0 ? p + 1 : p; }
  function step(o, p) {
    let i = 0;
    while (i < o.at.length - 2 && p >= o.at[i + 1]) i++;
    const w = o.at[i + 1] - o.at[i];
    return [i, w > 0 ? Math.min(1, Math.max(0, (p - o.at[i]) / w)) : 1];
  }
  function valueAt(o, t, k = 0) { const [i, u] = step(o, through(o, t)); return o.v[i][k] + (o.v[i + 1][k] - o.v[i][k]) * u; }

  // The way something goes (<animateMotion>): its line, by length
  function routeOf(el) {
    const o = timed(el), d = el.getAttribute('path') || '', v = nums(d), P = [];
    for (let i = 0; i + 1 < v.length; i += 2) if (!P.length || v[i] !== P[P.length - 1][0] || v[i + 1] !== P[P.length - 1][1]) P.push([v[i], v[i + 1]]);
    o.loop = /z\s*$/i.test(d);
    if (o.loop && P.length) P.push(P[0]);
    o.P = P; o.L = [0];
    for (let i = 1; i < P.length; i++) o.L.push(o.L[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]));
    o.len = o.L[o.L.length - 1];
    o.turns = el.getAttribute('rotate') === 'auto';
    const kp = el.getAttribute('keyPoints');
    o.v = (kp ? kp.split(';') : ['0', '1']).map((x) => [Number(x)]);
    o.at = kp ? el.getAttribute('keyTimes').split(';').map(Number) : [0, 1];
    return o;
  }
  function along(o, s) {
    if (o.loop) s = ((s % o.len) + o.len) % o.len; else s = Math.max(0, Math.min(o.len, s));
    let lo = 0, hi = o.L.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (o.L[m] <= s) lo = m; else hi = m; }
    const w = o.L[hi] - o.L[lo] || 1, u = (s - o.L[lo]) / w;
    return [o.P[lo][0] + (o.P[hi][0] - o.P[lo][0]) * u, o.P[lo][1] + (o.P[hi][1] - o.P[lo][1]) * u];
  }
  /* Where it is at time t: [x, y, cos, sin, opacity]. A vehicle turns into a bend over its own
   * length, rather than snapping round at it, and comes and goes gently at its street's ends;
   * a person or a duck faces the way it's going. */
  const HALF_CAR = 1.6, FADE = 5;
  function placeOn(o, t) {
    const [i, u] = step(o, through(o, t)), k = o.v[i][0] + (o.v[i + 1][0] - o.v[i][0]) * u, s = k * o.len, [x, y] = along(o, s);
    const a = along(o, s - HALF_CAR), b = along(o, s + HALF_CAR), dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1;
    if (!o.turns) return [x, y, (o.v[i + 1][0] < o.v[i][0] ? -dx : dx) < 0 ? -1 : 1, 0, 1];
    return [x, y, dx / l, dy / l, o.loop ? 1 : Math.max(0, Math.min(1, s / FADE, (o.len - s) / FADE))];
  }

  // Shapes from the moving parts' SVG: {m, op, kids} or {m, op, path, fill, stroke...}, and what changes
  function compile(svg, base = ID) {
    const holder = document.createElement('template');
    holder.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg">${svg}</svg>`;
    return [...holder.content.firstChild.children].map((el) => shapeOf(el, {})).filter(Boolean).map((n) => {
      const b = boxOf(n), route = n.route;
      const item = {n, base, route, seed: 0};
      if (route) {
        const r = Math.max(Math.abs(b[0]), Math.abs(b[1]), Math.abs(b[2]), Math.abs(b[3]));
        item.r = r;
        const q = [Infinity, Infinity, -Infinity, -Infinity];
        for (const [x, y] of route.P) { q[0] = Math.min(q[0], x - r); q[1] = Math.min(q[1], y - r); q[2] = Math.max(q[2], x + r); q[3] = Math.max(q[3], y + r); }
        item.box = moved(q, base);
      } else item.box = moved(b, base);
      return item;
    });
  }
  const INHERIT = ['fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-dasharray', 'fill-opacity', 'stroke-opacity'];
  function shapeOf(el, from) {
    const tag = el.tagName.toLowerCase(), a = (k) => el.getAttribute(k);
    if (/^(animate|title|defs|clippath)/.test(tag)) return null;
    const st = {...from};
    for (const k of INHERIT) if (a(k) != null) st[k] = a(k);
    const n = {m: a('transform') ? matrixOf(a('transform')) : null, op: a('opacity') != null ? Number(a('opacity')) : 1, ch: {}};
    for (const c of el.children) {
      const k = c.tagName.toLowerCase();
      if (k === 'animatemotion') n.route = routeOf(c);
      else if (k === 'animatetransform') { n.tf = timed(c); n.m = null; }
      else if (k === 'animate') { const o = timed(c); if (o.vals.length > 1) n.ch[o.attr] = o; }
    }
    n.moves = !!(n.route || n.tf || Object.keys(n.ch).length);
    if (tag === 'g') {
      n.kids = [...el.children].map((c) => shapeOf(c, st)).filter(Boolean);
      n.live = n.moves || n.kids.some((k) => k.live);
      return n;
    }
    n.live = n.moves;
    n.tag = tag; n.a = {};
    for (const k of ['cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'width', 'height', 'x1', 'y1', 'x2', 'y2']) if (a(k) != null) n.a[k] = Number(a(k));
    n.d = tag === 'path' ? a('d') : null;
    if (tag === 'polygon' || tag === 'polyline') { n.pts = nums(a('points')); n.shut = tag === 'polygon'; }
    if (n.ch.d) n.cmds = n.ch.d.vals.map((d) => [...d.matchAll(/([a-z])([^a-z]*)/gi)].map(([, c, v]) => [c, nums(v)]));
    if (tag === 'text') { n.text = el.textContent; n.size = Number(a('font-size')) || 1; n.anchor = a('text-anchor'); }
    const col = (v) => (v && v !== 'none' && !v.startsWith('url(') ? v : null);
    n.fill = tag === 'line' ? null : st.fill === undefined ? '#000' : col(st.fill);
    n.stroke = col(st.stroke); n.sw = st['stroke-width'] !== undefined ? Number(st['stroke-width']) : 1;
    n.cap = st['stroke-linecap'] || 'butt'; n.join = st['stroke-linejoin'] || 'miter';
    n.dash = st['stroke-dasharray'] ? nums(st['stroke-dasharray']) : null;
    n.fo = st['fill-opacity'] !== undefined ? Number(st['fill-opacity']) : 1; n.so = st['stroke-opacity'] !== undefined ? Number(st['stroke-opacity']) : 1;
    if (!n.ch.d && !Object.keys(n.ch).some((k) => k in n.a)) { n.path = new Path2D(); trace(n.path, n, 0); }
    return n;
  }
  // Its outline at time t, on to a canvas's path or a Path2D
  function trace(c, n, t) {
    const v = (k, d = 0) => (n.ch[k] ? valueAt(n.ch[k], t) : n.a[k] === undefined ? d : n.a[k]);
    if (n.tag === 'circle') { const x = v('cx'), y = v('cy'), r = Math.max(0, v('r')); c.moveTo(x + r, y); c.arc(x, y, r, 0, 6.2832); } else if (n.tag === 'ellipse') {
      const x = v('cx'), y = v('cy'), rx = Math.max(0, v('rx')), ry = Math.max(0, v('ry')); c.moveTo(x + rx, y); c.ellipse(x, y, rx, ry, 0, 0, 6.2832);
    } else if (n.tag === 'line') { c.moveTo(v('x1'), v('y1')); c.lineTo(v('x2'), v('y2')); } else if (n.tag === 'rect') {
      const x = v('x'), y = v('y'), w = v('width'), h = v('height'), r = Math.min(v('rx'), w / 2, h / 2);
      if (!r) { c.rect(x, y, w, h); return; }
      c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
    } else if (n.pts) {
      for (let i = 0; i + 1 < n.pts.length; i += 2) if (i) c.lineTo(n.pts[i], n.pts[i + 1]); else c.moveTo(n.pts[0], n.pts[1]);
      if (n.shut) c.closePath();
    } else if (n.cmds) {
      // (a flag, a bird's wings: the same commands, their numbers between one shape and the next)
      const [i, u] = step(n.ch.d, through(n.ch.d, t)), A = n.cmds[i], B = n.cmds[i + 1];
      let x = 0, y = 0;
      A.forEach(([k, q], j) => {
        const w = q.map((z, m) => z + (B[j][1][m] - z) * u), rel = k === k.toLowerCase(), K = k.toUpperCase();
        if (K === 'Z') { c.closePath(); return; }
        for (let m = 0; m < w.length; m += ARGS[K.toLowerCase()]) {
          const e = w.slice(m, m + ARGS[K.toLowerCase()]).map((z, g) => (rel ? z + (g % 2 ? y : x) : z));
          if (K === 'M' && !m) c.moveTo(e[0], e[1]); else if (K === 'L' || K === 'M') c.lineTo(e[0], e[1]);
          else if (K === 'Q') c.quadraticCurveTo(...e); else if (K === 'C') c.bezierCurveTo(...e);
          [x, y] = e.slice(-2);
        }
      });
    } else if (n.d && c.addPath) c.addPath(new Path2D(n.d));
  }
  const moved = (b, m) => {
    const P = [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]].map(([x, y]) => [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]);
    return [Math.min(...P.map((p) => p[0])), Math.min(...P.map((p) => p[1])), Math.max(...P.map((p) => p[0])), Math.max(...P.map((p) => p[1]))];
  };
  // The box it's ever in (so what's out of sight isn't drawn)
  function boxOf(n) {
    let b;
    const all = (k, d = 0) => (n.ch[k] ? n.ch[k].v.map((v) => v[0]) : [n.a[k] === undefined ? d : n.a[k]]);
    if (n.kids) {
      b = [Infinity, Infinity, -Infinity, -Infinity];
      for (const k of n.kids) { const q = boxOf(k); b = [Math.min(b[0], q[0]), Math.min(b[1], q[1]), Math.max(b[2], q[2]), Math.max(b[3], q[3])]; }
    } else {
      const sw = n.stroke ? n.sw / 2 : 0;
      if (n.tag === 'circle' || n.tag === 'ellipse') {
        const rx = Math.max(...all(n.tag === 'circle' ? 'r' : 'rx')), ry = Math.max(...all(n.tag === 'circle' ? 'r' : 'ry'));
        b = [Math.min(...all('cx')) - rx, Math.min(...all('cy')) - ry, Math.max(...all('cx')) + rx, Math.max(...all('cy')) + ry];
      } else if (n.tag === 'line') b = [Math.min(...all('x1'), ...all('x2')), Math.min(...all('y1'), ...all('y2')), Math.max(...all('x1'), ...all('x2')), Math.max(...all('y1'), ...all('y2'))];
      else if (n.pts) { const X = n.pts.filter((v, i) => !(i % 2)), Y = n.pts.filter((v, i) => i % 2); b = [Math.min(...X), Math.min(...Y), Math.max(...X), Math.max(...Y)]; } else if (n.tag === 'path') {
        b = (n.ch.d ? n.ch.d.vals : [n.d]).map(pathBox).reduce((p, q) => [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[2], q[2]), Math.max(p[3], q[3])]);
      } else if (n.text) { const w = n.size * n.text.length; b = [n.a.x - w, n.a.y - n.size, n.a.x + w, n.a.y + n.size]; } else b = [n.a.x || 0, n.a.y || 0, (n.a.x || 0) + (n.a.width || 0), (n.a.y || 0) + (n.a.height || 0)];
      b = [b[0] - sw, b[1] - sw, b[2] + sw, b[3] + sw];
    }
    if (n.m) b = moved(b, n.m);
    if (n.tf && n.tf.type === 'translate') { const X = n.tf.v.map((v) => v[0]), Y = n.tf.v.map((v) => v[1] || 0); b = [b[0] + Math.min(...X), b[1] + Math.min(...Y), b[2] + Math.max(...X), b[3] + Math.max(...Y)]; }
    if (n.tf && n.tf.type === 'rotate') {
      const [, x = 0, y = 0] = n.tf.v[0], r = Math.max(...[[b[0], b[1]], [b[2], b[1]], [b[0], b[3]], [b[2], b[3]]].map(([u, v]) => Math.hypot(u - x, v - y)));
      b = [x - r, y - r, x + r, y + r];
    }
    return b;
  }

  /* Draws one shape (and those in it) at time t, with matrix m. A vehicle or a person that doesn't
   * change in itself is drawn once, to a small picture of its own, and that's drawn each frame. */
  function paintShape(c, n, m, op, t, sprites) {
    if (n.ch.opacity) op *= valueAt(n.ch.opacity, t); else op *= n.op;
    if (op < 0.01) return;
    if (n.tf) {
      const [i, u] = step(n.tf, through(n.tf, t)), A = n.tf.v[i], B = n.tf.v[i + 1], at = (k) => (A[k] || 0) + ((B[k] || 0) - (A[k] || 0)) * u;
      m = mul(m, n.tf.type === 'rotate' ? rotation(at(0), at(1), at(2)) : n.tf.type === 'scale' ? [at(0), 0, 0, A.length > 1 ? at(1) : at(0), 0, 0] : [1, 0, 0, 1, at(0), at(1)]);
    } else if (n.m) m = mul(m, n.m);
    if (n.kids) {
      if (sprites && !n.kids.some((k) => k.live) && n.kids.length > 1) { const s = sprites(n); if (s) { c.globalAlpha = op; c.setTransform(m[0] / s.k, m[1] / s.k, m[2] / s.k, m[3] / s.k, m[4] + (m[0] * s.x + m[2] * s.y), m[5] + (m[1] * s.x + m[3] * s.y)); c.drawImage(s.cv, 0, 0); return; } }
      for (const k of n.kids) paintShape(c, k, m, op, t, sprites);
      return;
    }
    c.setTransform(m[0], m[1], m[2], m[3], m[4], m[5]);
    if (n.text) { c.globalAlpha = op; c.fillStyle = n.fill || '#000'; c.font = `${n.size}px sans-serif`; c.textAlign = n.anchor === 'middle' ? 'center' : 'left'; c.fillText(n.text, n.a.x || 0, n.a.y || 0); return; }
    if (!n.path) { c.beginPath(); trace(c, n, t); }
    if (n.fill) { c.globalAlpha = op * n.fo; c.fillStyle = n.fill; if (n.path) c.fill(n.path); else c.fill(); }
    if (n.stroke) {
      c.globalAlpha = op * n.so; c.strokeStyle = n.stroke; c.lineWidth = n.sw; c.lineCap = n.cap; c.lineJoin = n.join;
      if (n.dash) { c.setLineDash(n.dash); c.lineDashOffset = n.ch['stroke-dashoffset'] ? valueAt(n.ch['stroke-dashoffset'], t) : 0; }
      if (n.path) c.stroke(n.path); else c.stroke();
      if (n.dash) c.setLineDash([]);
    }
  }
  // (a few sizes kept, by the zoom: a new one's made when it's come to rest)
  function spriteMaker(k) {
    return (n) => {
      if (n.sprite && n.sprite.k === k) return n.sprite;
      const b = n.spriteBox || (n.spriteBox = boxOf({...n, m: null, tf: null, ch: {}}));
      const w = Math.ceil((b[2] - b[0]) * k) + 4, h = Math.ceil((b[3] - b[1]) * k) + 4;
      if (!(w > 4 && h > 4) || w * h > 400000) return null;
      const cv = document.createElement('canvas');
      cv.width = w; cv.height = h;
      const c = cv.getContext('2d'), m = [k, 0, 0, k, 2 - b[0] * k, 2 - b[1] * k];
      for (const q of n.kids) paintShape(c, q, m, 1, 0, null);
      n.sprite = {cv, k, x: b[0] - 2 / k, y: b[1] - 2 / k};
      return n.sprite;
    };
  }

  const PIN_H = 250;  // (pins and faces sized as on a 250 m map, whatever the map's size)

  // A person's face (their picture, else their initials on their colour), at cx, cy
  function avatar(cx, cy, r, fs, p, title) {
    const col = personColour(p.entity_id || p.name), clip = uid('nvp');
    return `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(r + fs * 0.12)}" fill="#ffffff"/>`
      + `<circle cx="${f(cx)}" cy="${f(cy)}" r="${f(r)}" fill="${col}"/>`
      + `<text x="${f(cx)}" y="${f(cy)}" fill="#ffffff" font-size="${f(r * 0.8)}" font-family="sans-serif" font-weight="700" text-anchor="middle" dominant-baseline="central">${esc(p.initials || '?')}</text>`
      + (p.picture ? `<clipPath id="${clip}"><circle cx="${f(cx)}" cy="${f(cy)}" r="${f(r)}"/></clipPath><image href="${esc(p.picture)}" x="${f(cx - r)}" y="${f(cy - r)}" width="${f(r * 2)}" height="${f(r * 2)}" clip-path="url(#${clip})" preserveAspectRatio="xMidYMid slice"/>` : '')
      + `<title>${esc(title)}</title>`;
  }

  /* One chunk of map (your home's, or another place's), in its own coordinates: {svg, box: [x0, y0,
   * w, h], pin: [x, y] (over the house or the middle)}. opts: rot, zoom, label, pick (buildings can
   * be clicked: data-id), hideLabel, live (night...), isHome, pinColour, atPin: people shown over the
   * pin, onMap: [{p, x, y}] people drawn where they are. */
  function island(scene, opts = {}) {
    // (wet: the roads and pavements darker, with a blue sheen; put back after)
    const wx = ((opts.live || {}).weather || {}).state || '', keep = {road: C.road, pave: C.pave, kerb: C.kerb, path: C.path};
    if (['rainy', 'pouring', 'lightning-rainy', 'hail', 'snowy-rainy'].includes(wx)) {
      C.road = mix(C.road, '#2b3542', 0.4); C.pave = mix(C.pave, '#8e9aa8', 0.35); C.kerb = mix(C.kerb, '#7d8896', 0.3); C.path = mix(C.path, '#a9a59a', 0.35);
    }
    try { return islandDrawn(scene, opts); } finally { Object.assign(C, keep); }
  }

  function islandDrawn(scene, opts = {}) {
    const V = view(opts.rot || 0), H = scene.half || 250, home = scene.home || {};
    const live = opts.live || {}, people = live.people || [];
    const anyHome = people.some((p) => p.home);
    CTX.night = !!live.night;
    CTX.homeLit = opts.isHome ? (people.length ? anyHome : true) : false;  // (no people set: your house lit at night as any)
    CTX.smoke = !!opts.isHome && !live.night && anyHome;
    CTX.season = season(opts.month != null ? opts.month : (opts.date ? new Date(opts.date) : new Date()).getMonth());
    const wx = (live.weather || {}).state || '';
    CTX.snow = ['snowy', 'snowy-rainy'].includes(wx);
    CTX.wet = ['rainy', 'pouring', 'lightning-rainy', 'hail', 'snowy-rainy'].includes(wx);
    CTX.hail = wx === 'hail';
    // cold: below 5°C (41°F) by the weather entity: a frost (not when it's snowing or raining) and a gritter out
    const temp = Number((live.weather || {}).temperature), fahr = /F/i.test((live.weather || {}).unit || '');
    CTX.cold = (live.weather || {}).temperature != null && !Number.isNaN(temp) && temp < (fahr ? 41 : 5);
    CTX.frost = CTX.cold && !CTX.snow && !CTX.wet;
    CTX.windy = ['windy', 'windy-variant', 'pouring', 'lightning-rainy'].includes(wx);
    CTX.leaves = LITE ? 20 : 50;  // (falling leaves on this map, at most)
    CTX.occ = occasion(opts.date ? new Date(opts.date) : new Date(), opts.occasions);
    CTX.energy = opts.isHome ? (live.energy || null) : null;
    CTX.home = opts.isHome ? (live.house || {}) : {};
    CTX.look = opts.isHome ? (opts.look || null) : null;
    CTX.houses = (opts.look || {}).houses || 'brick';
    CTX.number = opts.isHome ? (scene.number || '') : '';
    CTX.temp = (live.weather || {}).temperature != null && !Number.isNaN(temp) ? (fahr ? (temp - 32) * 5 / 9 : temp) : null;
    const now = opts.date ? new Date(opts.date) : new Date();
    CTX.hour = now.getHours() + now.getMinutes() / 60;
    CTX.weekday = now.getDay() >= 1 && now.getDay() <= 5;
    CTX.steam = 12; CTX.tv = LITE ? 3 : 8;
    const motion = opts.motion !== false;
    const out = [];
    /* Drawn in still layers (the ground; the buildings, trees and gardens; the pins), each its own
     * picture, with what moves lifted out of them (lift) and played on a canvas under, between or
     * over them (see Stage): so a moving car never makes the browser draw the map again. */
    const gUnder = [], gAnim = [], gAnim2 = [], gTop = [];
    // (on the ground; `mode` 'still': kept in place and not moving)
    const P = (s, mode) => { out.push(lift(s, mode === 'still' ? null : (a) => gAnim.push(a))); };
    const P2 = (s) => { out.push(lift(s, (a) => gAnim2.push(a))); };
    // the chunk of ground, torn out: its earth sides (those facing the viewer, back ones first),
    // then its top, with a lip of turf
    const edge = outline(H, (scene.lat || 0) * 1000 + (scene.lon || 0) * 7000);
    const sides = [], front = [];
    for (let i = 0; i < edge.length; i++) {
      const p = edge[i], q = edge[(i + 1) % edge.length];
      const [, aw] = V.n(q[1] - p[1], -(q[0] - p[0]));
      if (aw >= 0) continue;
      front.push([p[0], p[1], p[2]]);
      const t = shadeOf(V, q[1] - p[1], -(q[0] - p[0]));
      const turf = 0.9, mid = (p[2] + q[2]) / 2;
      const quad = (z0p, z0q, z1p, z1q, col) => poly([V.p(p[0], p[1], z0p), V.p(q[0], q[1], z0q), V.p(q[0], q[1], z1q), V.p(p[0], p[1], z1p)], col, ` stroke="${col}" stroke-width=".4" stroke-linejoin="round"`);
      sides.push([V.d((p[0] + q[0]) / 2, (p[1] + q[1]) / 2),
        quad(-turf, -turf, -p[2], -q[2], mix(C.rock, C.rockDark, t))
        + quad(-turf, -turf, -p[2] * p[3], -q[2] * q[3], mix(C.soil, C.soilDark, t))
        + quad(0, 0, -turf, -turf, mix(C.turf, C.turfDark, t))
        + (mid > 10 && rnd(p[0], p[1], 21) < 0.35 ? (() => {
          // a stone in the earth
          const a = V.p((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, -mid * (0.55 + 0.35 * rnd(p[0], p[1], 23))), r = 0.6 + rnd(p[0], p[1], 22) * 1.2;
          return `<ellipse cx="${f(a[0])}" cy="${f(a[1])}" rx="${f(r)}" ry="${f(r * 0.7)}" fill="${mix(C.rockDark, '#000000', 0.15)}"/>`;
        })() : '')]);
    }
    sides.sort((a, b) => b[0] - a[0]);
    // (a few rocks floating under the front edge, drawn behind it)
    let low = -Infinity;
    const seed0 = Math.round((scene.lat || 1) * 1e4 + (scene.lon || 1) * 3e4);
    for (let k = 0; k < 4 && front.length; k++) {
      const [x, y, dp] = front[Math.floor(rnd(seed0, k, 77) * front.length)];
      const r = shard(V, x * 0.92, y * 0.92, -dp - 7 - rnd(seed0, k, 78) * 12, 2 + rnd(seed0, k, 79) * 3.5, seed0 + k);
      gUnder.push(r.svg); low = Math.max(low, r.low);
    }
    for (const sd of sides) out.push(sd[1]);
    const topPts = edge.map(([x, y]) => V.p(x, y, 0));
    const groundCol = CTX.season === 'winter' ? mix(C.ground, '#b9c2a4', 0.35) : CTX.season === 'autumn' ? mix(C.ground, '#cfd39a', 0.25) : C.ground;
    out.push(poly(topPts, snowy(groundCol, 0.85), ` stroke="${snowy(C.turf, 0.7)}" stroke-width="1.6" stroke-linejoin="round"`));
    // the ground: areas, water, roads, railways (kept to the board: a road's end doesn't stick out)
    const clip = uid('nvclip');
    out.push(`<clipPath id="${clip}"><polygon points="${pts(topPts)}"/></clipPath><g clip-path="url(#${clip})">`);
    const wid = uid('nvw');
    P(`<defs><radialGradient id="${wid}"><stop offset="0" stop-color="#b4def6"/><stop offset=".7" stop-color="${C.water}"/><stop offset="1" stop-color="#6eaedb"/></radialGradient></defs>`);
    for (const a of scene.areas || []) {
      const Q = a.p.map(([x, y]) => V.p(x, y, 0));
      if (a.k !== 'water') { P(poly(Q, ['paved', 'yard'].includes(a.k) ? (C[a.k]) : snowy(C[a.k] || C.grass, 0.85))); continue; }
      // ponds and lakes: a darker edge, lighter in the middle, and ripples spreading now and then
      P(poly(Q, `url(#${wid})`, ` stroke="#4e8dbf" stroke-width="1.1" stroke-linejoin="round"`));
      const xs = a.p.map((q) => q[0]), ys = a.p.map((q) => q[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const n = Math.min(4, Math.max(1, Math.round((x1 - x0) * (y1 - y0) / 500)));
      for (let k = 0, tries = 0; k < n && tries < 20; tries++) {
        const x = x0 + (x1 - x0) * rnd(x0, tries, 80), y = y0 + (y1 - y0) * rnd(y0, tries, 81);
        if (!insideRing(x, y, a.p) || !insideRing(x, y, edge)) continue;
        const c = V.p(x, y, 0), dur = (3 + rnd(x, y, 82) * 3).toFixed(1), begin = (rnd(x, y, 83) * 4).toFixed(1);
        P(`<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx=".5" ry="${f(0.5 * SE)}" fill="none" stroke="#ffffff" stroke-width=".3" opacity="0">`
          + `<animate attributeName="rx" values=".5;4" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/><animate attributeName="ry" values="${f(0.5 * SE)};${f(4 * SE)}" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values=".8;0" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/></ellipse>`);
        k++;
      }
    }
    // parks and playing fields mown in stripes; reeds round ponds, and ducks on them
    const allotSheds = [];
    for (const a of scene.areas || []) {
      if (a.k !== 'allot') continue;
      // allotments: rows of beds (bare in winter), a path down the middle of each plot, the odd shed
      const xs = a.p.map((q) => q[0]), ys = a.p.map((q) => q[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const cid = uid('nva'), along = x1 - x0 >= y1 - y0, st = [];
      for (let k = (along ? y0 : x0) + 0.8; k < (along ? y1 : x1); k += 2.6) {
        const q = along ? [[x0, k], [x1, k], [x1, k + 1.5], [x0, k + 1.5]] : [[k, y0], [k + 1.5, y0], [k + 1.5, y1], [k, y1]];
        st.push(poly(q.map(([x, y]) => V.p(x, y, 0)), snowy(C.bed, 0.85)));
        if (CTX.season !== 'winter' && !CTX.snow) {
          const g = along ? [[x0, k + 0.5], [x1, k + 0.5], [x1, k + 1.0], [x0, k + 1.0]] : [[k + 0.5, y0], [k + 1.0, y0], [k + 1.0, y1], [k + 0.5, y1]];
          st.push(poly(g.map(([x, y]) => V.p(x, y, 0)), pick(['#5fa143', '#7bb85a', '#4e8f37'], rnd(k, x0, 480)), ' opacity=".9"'));
        }
      }
      P(`<clipPath id="${cid}"><polygon points="${pts(a.p.map(([x, y]) => V.p(x, y, 0)))}"/></clipPath><g clip-path="url(#${cid})">${st.join('')}</g>`);
      for (let k = 0, tries = 0; k < 3 && tries < 12; tries++) {
        const x = x0 + 2 + (x1 - x0 - 4) * rnd(x0, tries, 481), y = y0 + 2 + (y1 - y0 - 4) * rnd(y0, tries, 482);
        if (insideRing(x, y, a.p) && insideRing(x + 1.5, y + 1.5, a.p) && insideRing(x - 1.5, y - 1.5, a.p)) {
          allotSheds.push([x, y, rnd(x, y, 483) < 0.5 ? ['#6f8f4e', '#55703a'] : ['#9b7a55', '#7d5f40']]); k++;
        }
      }
    }
    for (const a of scene.areas || []) {
      if (!['grass', 'pitch', 'water'].includes(a.k)) continue;
      const xs = a.p.map((q) => q[0]), ys = a.p.map((q) => q[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      if (a.k !== 'water') {
        if (CTX.snow || (x1 - x0) * (y1 - y0) < 900) continue;
        const cid = uid('nvm'), ang = rnd(x0, y0, 380) * Math.PI, ca = Math.cos(ang), sa = Math.sin(ang);
        const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, R = Math.hypot(x1 - x0, y1 - y0) / 2, st = [];
        for (let k = -R; k < R; k += 8) {
          const q = [[k, -R], [k + 4, -R], [k + 4, R], [k, R]].map(([u, v]) => V.p(cx + u * ca - v * sa, cy + u * sa + v * ca, 0));
          st.push(poly(q, mix(C[a.k] || C.grass, '#ffffff', 0.12)));
        }
        P(`<clipPath id="${cid}"><polygon points="${pts(a.p.map(([x, y]) => V.p(x, y, 0)))}"/></clipPath><g clip-path="url(#${cid})" opacity=".55">${st.join('')}</g>`);
        continue;
      }
      // reeds along the edge here and there
      let rs = '';
      for (let i = 0; i < a.p.length; i++) {
        const p = a.p[i], q = a.p[(i + 1) % a.p.length], L = Math.hypot(q[0] - p[0], q[1] - p[1]);
        for (let s = 1; s < L; s += 2.2) {
          const x = p[0] + (q[0] - p[0]) * s / L, y = p[1] + (q[1] - p[1]) * s / L;
          if (rnd(x, y, 381) > 0.5 || !insideRing(x, y, edge)) continue;
          for (let k = 0; k < 3; k++) {
            const b0 = V.p(x + (k - 1) * 0.25, y, 0), tp = V.p(x + (k - 1) * 0.45, y + (rnd(x, k, 382) - 0.5) * 0.4, 1.1 + rnd(y, k, 383) * 0.6);
            rs += `<line x1="${f(b0[0])}" y1="${f(b0[1])}" x2="${f(tp[0])}" y2="${f(tp[1])}" stroke="${snowy('#6f8f3c', 0.5)}" stroke-width=".14"/>`;
            if (k === 1 && CTX.season !== 'spring') rs += `<ellipse cx="${f(tp[0])}" cy="${f(tp[1] + 0.25)}" rx=".1" ry=".3" fill="#7a5a3a"/>`;
          }
        }
      }
      P(rs);
      if (motion && !CTX.snow && (x1 - x0) * (y1 - y0) > 150) {
        for (let k = 0, tries = 0; k < 3 && tries < 20; tries++) {
          const cx = x0 + (x1 - x0) * rnd(x0, tries, 384), cy = y0 + (y1 - y0) * rnd(y0, tries, 385), rr = 1.5 + rnd(cx, cy, 386) * 2;
          if (!insideRing(cx, cy, a.p) || !insideRing(cx, cy, edge)) continue;
          const loop = [];
          for (let j = 0; j <= 16; j++) loop.push([cx + Math.cos(j / 16 * 6.283) * rr, cy + Math.sin(j / 16 * 6.283) * rr]);
          if (!loop.every(([x, y]) => insideRing(x, y, a.p))) continue;
          P(mover(spath(V, loop) + 'Z', 25 + rnd(cx, cy, 387) * 20, -rnd(cy, cx, 388) * 40, duck(cx + cy)));
          k++;
        }
      }
    }
    for (const w of scene.water || []) P(ground(V, `<path d="${gline(w.p)}" fill="none" stroke="${C.water}" stroke-width="${f(w.w)}" stroke-linecap="round" stroke-linejoin="round"/>`
      + `<path d="${gline(w.p)}" fill="none" stroke="#ffffff" stroke-opacity=".45" stroke-width="${f(Math.max(0.3, w.w * 0.12))}" stroke-dasharray="1.5 5" stroke-linecap="round"><animate attributeName="stroke-dashoffset" from="0" to="-13" dur="4s" repeatCount="indefinite"/></path>`), 'still');
    const roads = scene.roads || [];
    const paths = roads.filter((r) => r.k === 'path'), cars = roads.filter((r) => r.k !== 'path');
    for (const r of paths) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.pathEdge}" stroke-width="${f(r.w + 0.8)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    for (const r of paths) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.path}" stroke-width="${f(r.w)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    // streets: a pavement each side (with its kerb), the road, its markings
    const streets = cars.filter((r) => r.k !== 'service');
    for (const r of streets) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.kerb}" stroke-width="${f(r.w + pv(r) * 2 + 0.6)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    for (const r of streets) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.pave}" stroke-width="${f(r.w + pv(r) * 2)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    // (a grass verge between the pavement and the kerb on residential streets)
    for (const r of streets.filter((r) => r.k === 'minor' && pv(r) >= 2.5)) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${snowy(C.verge, 0.85)}" stroke-width="${f(r.w + 2.4)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    for (const r of cars) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${mix(C.road, '#ffffff', 0.35)}" stroke-width="${f(r.w + 0.5)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    for (const r of cars) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.road}" stroke-width="${f(r.w)}" stroke-linecap="round" stroke-linejoin="round"/>`));
    for (const r of streets) P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.roadLine}" stroke-width="${r.k === 'major' ? '.45' : '.3'}" stroke-dasharray="${r.k === 'major' ? '4 3' : '2.5 4'}" opacity=".85"/>`));
    // their names along them, flat on the road (Settings › Your house › Street names): each once, on its
    // longest straight stretch, reading left to right however it's turned
    if (!opts.look || opts.look.street_names !== false) {
      const named = new Set();
      for (const r of streets.slice().sort((a, b) => plen(b.p) - plen(a.p))) {
        if (!r.n || named.has(r.n)) continue;
        let best = null;
        for (let i = 0; i < r.p.length - 1; i++) {
          const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], l = Math.hypot(bx - ax, by - ay), mx = (ax + bx) / 2, my = (ay + by) / 2;
          const onIt = (Math.abs(mx) < H - 35 && Math.abs(my) < H - 35) || insideRing(mx, my, edge);  // (on() isn't made yet)
          if (onIt && (!best || l > best[0])) best = [l, ax, ay, bx, by];
        }
        const fs = r.k === 'major' ? 2.4 : 1.9;
        if (!best || best[0] < r.n.length * fs * 0.62 + 6) continue;
        named.add(r.n);
        let [, ax, ay, bx, by] = best;
        const sa = V.p(ax, ay, 0), sb = V.p(bx, by, 0);
        if (sb[0] < sa[0]) [ax, ay, bx, by] = [bx, by, ax, ay];  // (left to right on the screen)
        const deg = Math.atan2(by - ay, bx - ax) * 180 / Math.PI;
        P(ground(V, `<text transform="translate(${f((ax + bx) / 2)} ${f((ay + by) / 2)}) rotate(${deg.toFixed(1)}) scale(1 -1)" font-size="${fs}" font-family="sans-serif" font-weight="600" letter-spacing=".08" text-anchor="middle" dominant-baseline="central" fill="#eef2f6" fill-opacity=".8" pointer-events="none">${esc(r.n)}</text>`), 'still');
      }
    }
    // zebra crossings on each street just back from where streets meet (a shared point, one
    // street's end on another, or two crossing)
    const segs = [];
    streets.forEach((r, ri) => { for (let i = 0; i < r.p.length - 1; i++) segs.push([ri, r.p[i], r.p[i + 1], r.w]); });
    const joins = new Map();
    const leg = (P, ri, a, b, t, w) => {
      const L = Math.hypot(b[0] - a[0], b[1] - a[1]), k = Math.round(P[0]) + ',' + Math.round(P[1]);
      if (!joins.has(k)) joins.set(k, {P, legs: [], w: 0});
      const J = joins.get(k);
      J.w = Math.max(J.w, w);
      for (const [len, dx, dy] of [[t * L, a[0] - b[0], a[1] - b[1]], [(1 - t) * L, b[0] - a[0], b[1] - a[1]]]) {
        const ux = dx / L, uy = dy / L;
        if (len > 1 && !J.legs.some((g) => g.ri === ri && g.ux * ux + g.uy * uy > 0.9)) J.legs.push({ri, ux, uy, len, w});
      }
    };
    for (let i = 0; i < segs.length; i++) {
      const [ri, a, b, wa] = segs[i], La = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (!La) continue;
      for (let j = i + 1; j < segs.length; j++) {
        const [rj, c, d, wc] = segs[j];
        if (ri === rj) continue;
        if (Math.max(c[0], d[0]) < Math.min(a[0], b[0]) - 2 || Math.min(c[0], d[0]) > Math.max(a[0], b[0]) + 2
          || Math.max(c[1], d[1]) < Math.min(a[1], b[1]) - 2 || Math.min(c[1], d[1]) > Math.max(a[1], b[1]) + 2) continue;
        const Lc = Math.hypot(d[0] - c[0], d[1] - c[1]), rx = b[0] - a[0], ry = b[1] - a[1], sx = d[0] - c[0], sy = d[1] - c[1];
        const den = rx * sy - ry * sx;
        if (!Lc || Math.abs(den) < 1e-9) continue;
        const t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den, u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den;
        const ta = 1.5 / La, tc = 1.5 / Lc;
        if (t < -ta || t > 1 + ta || u < -tc || u > 1 + tc) continue;
        const tt = Math.max(0, Math.min(1, t)), uu = Math.max(0, Math.min(1, u)), P = [a[0] + rx * tt, a[1] + ry * tt];
        leg(P, ri, a, b, tt, wa);
        leg(P, rj, c, d, uu, wc);
      }
    }
    const zebra = [];
    for (const {P, legs, w} of joins.values()) {
      if (legs.length < 3) continue;  // (a bend, not a junction)
      const dd = w / 2 + PAVE + 1.8;
      for (const g of legs) {
        if (g.len < dd + 5) continue;
        const ux = g.ux, uy = g.uy, vx = -uy, vy = ux, cx = P[0] + ux * dd, cy = P[1] + uy * dd;
        if (!insideRing(cx, cy, edge)) continue;
        for (let o = -g.w / 2 + 0.55; o <= g.w / 2 - 0.5; o += 1.05) {
          const at = (s, e) => V.p(cx + ux * s + vx * (o + e), cy + uy * s + vy * (o + e), 0);
          zebra.push(poly([at(-1.2, 0), at(1.2, 0), at(1.2, 0.5), at(-1.2, 0.5)], C.roadLine));
        }
      }
    }
    if (zebra.length) P(`<g opacity=".9">${zebra.join('')}</g>`);
    // wear on the roads: patched tarmac now and then, drain covers by the kerbs, and faded give-way
    // lines where a side street meets another
    {
      const wear = [];
      for (const r of streets) {
        let acc = 8 + rnd(r.p[0][0], r.p[0][1], 490) * 16, dacc = 5 + rnd(r.p[0][1], r.p[0][0], 491) * 10, side = 1;
        for (let i = 0; i < r.p.length - 1; i++) {
          const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], L = Math.hypot(bx - ax, by - ay);
          if (!L) continue;
          const ux = (bx - ax) / L, uy = (by - ay) / L, vx = -uy, vy = ux;
          while (acc < L) {
            const k = rnd(ax + acc, ay, 492), ln = 1.6 + k * 2.6, wd = 1.1 + rnd(ay, acc, 493) * 1.2, off = (rnd(acc, ax, 494) - 0.5) * Math.max(0, r.w - wd - 0.6);
            const cx = ax + ux * acc + vx * off, cy = ay + uy * acc + vy * off;
            if (insideRing(cx, cy, edge)) {
              const q = [[-ln / 2, -wd / 2], [ln / 2, -wd / 2], [ln / 2, wd / 2], [-ln / 2, wd / 2]].map(([s, o]) => V.p(cx + ux * s + vx * o, cy + uy * s + vy * o, 0));
              wear.push(poly(q, k < 0.5 ? mix(C.road, '#000000', 0.12) : mix(C.road, '#ffffff', 0.08)));
            }
            acc += 18 + rnd(ax, acc, 495) * 22;
          }
          while (dacc < L) {
            const o = side * (r.w / 2 - 0.35), cx = ax + ux * dacc + vx * o, cy = ay + uy * dacc + vy * o;
            if (insideRing(cx, cy, edge)) {
              const q = [[-0.25, -0.18], [0.25, -0.18], [0.25, 0.18], [-0.25, 0.18]].map(([s, o2]) => V.p(cx + ux * s + vx * o2, cy + uy * s + vy * o2, 0));
              wear.push(poly(q, '#3c4047', ' stroke="#7d828a" stroke-width=".05"'));
            }
            side = -side; dacc += 16 + rnd(ay, dacc, 496) * 10;
          }
          acc -= L; dacc -= L;
        }
      }
      for (const {P: J, legs, w} of joins.values()) {
        if (legs.length < 3) continue;
        for (const g of legs) {
          if (legs.filter((o) => o.ri === g.ri).length > 1 || g.len < w / 2 + 4) continue;  // (the road through: no lines)
          const d = w / 2 + 0.5, vx = -g.uy, vy = g.ux;
          for (const e of [0, 0.4]) {
            const a = [J[0] + g.ux * (d + e) - vx * g.w / 2 * 0.95, J[1] + g.uy * (d + e) - vy * g.w / 2 * 0.95], b = [J[0] + g.ux * (d + e) + vx * g.w / 2 * 0.95, J[1] + g.uy * (d + e) + vy * g.w / 2 * 0.95];
            if (!insideRing(a[0], a[1], edge) || !insideRing(b[0], b[1], edge)) continue;
            const pa = V.p(a[0], a[1], 0), pb = V.p(b[0], b[1], 0);
            wear.push(`<line x1="${f(pa[0])}" y1="${f(pa[1])}" x2="${f(pb[0])}" y2="${f(pb[1])}" stroke="${C.roadLine}" stroke-width=".18" stroke-dasharray=".6 .45" opacity=".55"/>`);
          }
        }
      }
      if (wear.length) P(wear.join(''));
    }
    // wet: puddles by the kerbs and on the pavements, raindrops rippling some of them
    if (CTX.wet) {
      const pud = [];
      for (const r of cars.concat(paths)) {
        let acc = 6 + rnd(r.p[0][0], r.p[0][1], 220) * 14;
        for (let i = 0; i < r.p.length - 1; i++) {
          const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], L = Math.hypot(bx - ax, by - ay);
          if (!L) continue;
          const ux = (bx - ax) / L, uy = (by - ay) / L;
          while (acc < L) {
            const k = rnd(ax + acc, ay, 221), side = k < 0.5 ? 1 : -1;
            const off = r.k === 'path' ? (rnd(ax, acc, 222) - 0.5) * r.w * 0.5 : r.w / 2 - 0.9 + (k > 0.8 ? pv(r) * 0.9 : 0);
            const x = ax + ux * acc - uy * off * side, y = ay + uy * acc + ux * off * side;
            if (insideRing(x, y, edge)) {
              const L2 = 1.2 + rnd(x, y, 223) * 2.2, W2 = L2 * (0.45 + rnd(x, y, 224) * 0.25), ang = Math.atan2(uy, ux);
              const blob = (cx0, cy0, l, w, col, op) => {
                const P = [];
                for (let j = 0; j < 10; j++) {
                  const a = j / 10 * 6.283, rr = 1 + (rnd(cx0 + j, cy0, 225) - 0.5) * 0.35;
                  const lx = Math.cos(a) * l * rr, ly = Math.sin(a) * w * rr;
                  P.push(V.p(cx0 + lx * Math.cos(ang) - ly * Math.sin(ang), cy0 + lx * Math.sin(ang) + ly * Math.cos(ang), 0));
                }
                return `<polygon points="${pts(P)}" fill="${col}" opacity="${op}" stroke-linejoin="round"/>`;
              };
              let s = blob(x, y, L2, W2, '#7f97ab', '.75') + blob(x - ux * L2 * 0.2, y - uy * L2 * 0.2, L2 * 0.45, W2 * 0.35, '#dbe8f2', '.7');
              if (!LITE && rnd(x, y, 226) < 0.3) {
                const c = V.p(x, y, 0), dur = (1.2 + rnd(x, y, 227)).toFixed(2), begin = (rnd(x, y, 228) * 2).toFixed(2);
                s += `<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx=".2" ry="${f(0.2 * SE)}" fill="none" stroke="#ffffff" stroke-width=".15" opacity="0">`
                  + `<animate attributeName="rx" values=".2;${f(W2 * 0.8)}" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/><animate attributeName="ry" values="${f(0.2 * SE)};${f(W2 * 0.8 * SE)}" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
                  + `<animate attributeName="opacity" values=".9;0" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/></ellipse>`;
              }
              pud.push(s);
            }
            acc += 16 + rnd(ax, acc, 229) * 22;
          }
          acc -= L;
        }
      }
      P(pud.join(''));
    }
    for (const r of scene.rails || []) {
      P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.rail}" stroke-width="${f(r.w)}" stroke-linecap="butt" stroke-linejoin="round"/>`));
      P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.railTie}" stroke-width="${f(r.w * 0.55)}" stroke-dasharray=".6 1.4"/>`));
      P(ground(V, `<path d="${gline(r.p)}" fill="none" stroke="${C.railLine}" stroke-width=".35"/>`));
    }
    // (on the island: well inside it for sure, else by its torn edge; the edge is never more than
    // about 25 m in, and its corners are rounded 34 m)
    const safe = H - 35, on = (x, y) => (Math.abs(x) < safe && Math.abs(y) < safe) || insideRing(x, y, edge);
    // (no tree right by your house, or in front of it from where it's looked at: it'd hide it)
    const homeB = opts.isHome && home.id != null ? (scene.buildings || []).find((b) => b.id === home.id) : null;
    const homeD = homeB ? V.d(...centroid(homeB.p)) : 0, homeX = homeB ? homeB.p.map(([x, y]) => V.p(x, y, 0)[0]) : [];
    const byHome = (x, y, s = 1) => {
      if (!homeB) return false;
      if (insideRing(x, y, homeB.p)) return true;
      let d = Infinity;
      for (let i = 0; i < homeB.p.length; i++) {
        const [ax, ay] = homeB.p[i], [bx, by] = homeB.p[(i + 1) % homeB.p.length], vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
        const tt = Math.max(0, Math.min(1, ((x - ax) * vx + (y - ay) * vy) / l2));
        d = Math.min(d, Math.hypot(ax + vx * tt - x, ay + vy * tt - y));
      }
      const crown = 2.5 * (s || 1);
      if (d < 4 + crown) return true;
      // (nearer the viewer than the house, and across it on the screen)
      const sx = V.p(x, y, 0)[0];
      return V.d(x, y) < homeD && d < 16 + crown && sx > Math.min(...homeX) - crown && sx < Math.max(...homeX) + crown;
    };
    // (whether a point's in a building: a grid of their boxes, then the footprint)
    const bcell = 20, bgrid = new Map();
    for (const b of scene.buildings || []) {
      const xs = b.p.map((q) => q[0]), ys = b.p.map((q) => q[1]), box2 = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
      for (let gx = Math.floor(box2[0] / bcell); gx <= Math.floor(box2[2] / bcell); gx++)
        for (let gy = Math.floor(box2[1] / bcell); gy <= Math.floor(box2[3] / bcell); gy++) {
          const k = gx + ',' + gy;
          if (!bgrid.has(k)) bgrid.set(k, []);
          bgrid.get(k).push([box2, b.p]);
        }
    }
    const inBuilding = (x, y) => (bgrid.get(Math.floor(x / bcell) + ',' + Math.floor(y / bcell)) || [])
      .some(([bx, p]) => x >= bx[0] - 0.3 && x <= bx[2] + 0.3 && y >= bx[1] - 0.3 && y <= bx[3] + 0.3 && insideRing(x, y, p));
    // gardens: their paths, drives, patios and flower beds now; fences, sheds... with the buildings
    // (whether a point's on a street, its pavements or a footpath, within pad m; kerb: the road only)
    const rcell = 20, rgrid = new Map();
    for (const r of roads) {
      const half = r.w / 2, pave = r.k === 'path' || r.k === 'service' ? 0 : pv(r);
      for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], m = half + pave + 2;
        for (let gx = Math.floor((Math.min(ax, bx) - m) / rcell); gx <= Math.floor((Math.max(ax, bx) + m) / rcell); gx++)
          for (let gy = Math.floor((Math.min(ay, by) - m) / rcell); gy <= Math.floor((Math.max(ay, by) + m) / rcell); gy++) {
            const k = gx + ',' + gy;
            if (!rgrid.has(k)) rgrid.set(k, []);
            rgrid.get(k).push([ax, ay, bx, by, half, pave]);
          }
      }
    }
    const onRoad = (x, y, pad = 0, kerb = false) => (rgrid.get(Math.floor(x / rcell) + ',' + Math.floor(y / rcell)) || []).some(([ax, ay, bx, by, half, pave]) => {
      const vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1, tt = Math.max(0, Math.min(1, ((x - ax) * vx + (y - ay) * vy) / l2));
      return Math.hypot(ax + vx * tt - x, ay + vy * tt - y) < half + (kerb ? 0 : pave) + pad;
    });
    const plotThings = [];
    for (const Pl of scene.plots || []) {
      if (!on(Pl.c[0], Pl.c[1])) continue;
      const bits = plotBits(V, Pl, on, !!opts.isHome && Pl.id === home.id, inBuilding, !!scene.fences, onRoad);
      P(bits.ground.join(''));
      plotThings.push(...bits.things);
    }
    if (scene.fences) plotThings.push(...gardenFences(V, scene, on, inBuilding, onRoad));
    // schools' playgrounds
    for (const b of scene.buildings || []) if (b.lm === 'school' && b.p.every(([x, y]) => on(x, y))) P(playground(V, b));
    // the cars parked at the kerbs, on the road, so the traffic drives past them: those on the far
    // side of their street drawn before it, those on the near side after (in front of it)
    // (not where another street crosses or joins: a car there would be in the middle of it)
    const segDist = (c, r) => {
      let d = Infinity;
      for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
        const tt = Math.max(0, Math.min(1, ((c[0] - ax) * vx + (c[1] - ay) * vy) / l2));
        d = Math.min(d, Math.hypot(ax + vx * tt - c[0], ay + vy * tt - c[1]));
      }
      return d;
    };
    const clearOfJunctions = (c) => {
      const ds = cars.map((r) => [segDist(c, r), r]).sort((p, q) => p[0] - q[0]);
      return ds.slice(1).every(([d, r]) => d > r.w / 2 + (r.k === 'service' ? 0 : pv(r)) + 2.5);
    };
    const parked = (scene.cars || []).filter((c) => on(c[0], c[1]) && clearOfJunctions(c)).sort((a, b) => V.d(b[0], b[1]) - V.d(a[0], a[1]));
    const nearSide = (c) => {
      let best = [Infinity, 0];
      for (const r of cars) for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
        const tt = Math.max(0, Math.min(1, ((c[0] - ax) * vx + (c[1] - ay) * vy) / l2)), qx = ax + vx * tt, qy = ay + vy * tt, d = Math.hypot(qx - c[0], qy - c[1]);
        if (d < best[0]) best = [d, V.d(qx, qy)];
      }
      return V.d(c[0], c[1]) < best[1];
    };
    const nearCars = [];
    P(parked.filter((c) => (nearSide(c) ? (nearCars.push(c), false) : true)).map((c) => car(V, c)).join(''));
    if (motion) {
      // traffic: a few cars (and a bus) driving on the left, a train now and then, people walking
      const drives = streets.filter((r) => plen(r.p) >= 50);
      // (busier on a school run, weekdays about 8:15 to 9 and 3 to 3:45)
      const schoolRun = CTX.weekday && ((CTX.hour >= 8.25 && CTX.hour < 9) || (CTX.hour >= 15 && CTX.hour < 15.75));
      const nCars = Math.min(drives.length * (schoolRun ? 3 : 2), CTX.night ? 3 : schoolRun ? 12 : 7);
      for (let i = 0; i < nCars && drives.length; i++) {
        const r = drives[Math.floor(rnd(i, H, 310) * drives.length)], back = rnd(i, H, 311) < 0.5;
        // (on the left, between the middle and the cars parked at the kerb)
        // (clear of the parked cars: a car's width and a bit in from them, but not over the middle)
        const p = offsetLine(back ? r.p.slice().reverse() : r.p, laneOf(r)), L = plen(p);
        P(mover(spath(V, p), L / 9, -rnd(i, H, 312) * L / 9, onStreet(V, p, carSprite(CARS[Math.floor(rnd(i, H, 313) * 10) % 10])), ' rotate="auto"'));
      }
      if (drives.length && !CTX.night) {
        const r = drives.slice().sort((a, b) => b.w - a.w || plen(b.p) - plen(a.p))[0], p = offsetLine(r.p, laneOf(r, 2.1)), L = plen(p);
        P(mover(spath(V, p), L / 7 + 20, -rnd(H, 1, 314) * L / 7, onStreet(V, p, carSprite('#c62828', 10, 2.1, '#cfe3ee')), ` rotate="auto" keyPoints="0;1;1" keyTimes="0;${(L / 7 / (L / 7 + 20)).toFixed(3)};1" calcMode="linear"`));
      }
      if (CTX.cold && drives.length) {
        // below 5°C: the gritter out on the biggest street (then round again a while later)
        const r = drives.slice().sort((a, b) => b.w - a.w || plen(b.p) - plen(a.p))[Math.min(1, drives.length - 1)], back = rnd(H, 3, 317) < 0.5;
        const p = offsetLine(back ? r.p.slice().reverse() : r.p, laneOf(r, 2.3)), L = plen(p), run = L / 6;
        P(mover(spath(V, p), run + 40, -rnd(H, 4, 318) * run, onStreet(V, p, gritterSprite()), ` rotate="auto" keyPoints="0;1;1" keyTimes="0;${(run / (run + 40)).toFixed(3)};1" calcMode="linear"`));
      }
      for (const r of scene.rails || []) {
        const L = plen(r.p);
        if (L < 80) continue;
        const run = L / 16, dur = run * 2 + 30, back = rnd(L, 1, 315) < 0.5, p = back ? r.p.slice().reverse() : r.p;
        for (let k = 0; k < 4; k++) {
          P(mover(spath(V, p), dur, k * 13 / 16 - rnd(L, 2, 316) * dur, onStreet(V, p, carSprite(k ? '#3f51b5' : '#283593', 12, 2.6, '#cfe3ee')),
            ` rotate="auto" keyPoints="0;1;1" keyTimes="0;${(run / dur).toFixed(3)};1" calcMode="linear"`));
        }
      }
      // collection day (your bin sensor or calendar), 7am to 1pm: the bin lorry doing the rounds
      if (drives.length && (CTX.home || {}).bin_today && CTX.hour >= 7 && CTX.hour < 13) {
        const r = drives.filter((d) => d.k === 'minor')[0] || drives[0], p = offsetLine(r.p, laneOf(r, 2.4)), L = plen(p);
        P(mover(spath(V, p), L / 2.5 + 20, -rnd(H, 9, 500) * L / 2.5, onStreet(V, p, carSprite('#2e7d32', 8.5, 2.4, '#e8f5e9')), ` rotate="auto" keyPoints="0;1;1" keyTimes="0;${(L / 2.5 / (L / 2.5 + 20)).toFixed(3)};1" calcMode="linear"`));
      }
      // early morning (5 to 8): a milk float or a delivery van doing the rounds
      if (drives.length && CTX.hour >= 5 && CTX.hour < 8) {
        const r = drives[Math.floor(rnd(H, 7, 497) * drives.length)], p = offsetLine(r.p, laneOf(r, 1.9)), L = plen(p);
        const sprite = onStreet(V, p, rnd(H, now.getDate(), 498) < 0.5 ? carSprite('#f5f5f5', 3.6, 1.5, '#7ec8a0') : carSprite('#eceff1', 5, 1.9, '#90a4ae'));
        P(mover(spath(V, p), L / 4 + 15, -rnd(H, 8, 499) * L / 4, sprite, ` rotate="auto" keyPoints="0;1;1" keyTimes="0;${(L / 4 / (L / 4 + 15)).toFixed(3)};1" calcMode="linear"`));
      }
      const walks = streets.filter((r) => plen(r.p) >= 30), nPeople = Math.min(walks.length * 3, CTX.night ? 4 : CTX.wet ? 6 : (schoolRun ? 20 : 14) - (LITE ? 6 : 0));
      // (evenings, 5 to 9, when it's dry: people out walking their dogs)
      const dogs = !CTX.wet && CTX.hour >= 17 && CTX.hour < 21 ? 4 : 0;
      for (let i = 0; i < nPeople && walks.length; i++) {
        const r = walks[Math.floor(rnd(i, H, 320) * walks.length)], side = rnd(i, H, 321) < 0.5 ? 1 : -1;
        const p = offsetLine(r.p, side * (r.w / 2 + pv(r) * 0.5)), L = plen(p), s0 = rnd(i, H, 322) * Math.max(0, L - 30);
        const bit = stretch(p, s0, Math.min(L, s0 + 30));
        if (bit.length < 2) continue;
        const walk = plen(bit) / 1.3;
        P(mover(spath(V, bit), walk * 2, -rnd(i, H, 323) * walk * 2, walker(i + H, i < dogs), ' keyPoints="0;1;0" keyTimes="0;.5;1" calcMode="linear"'));
      }
    }
    // shadows: each building's and tree's, cast on the ground (soft by day; none at night)
    if (!CTX.night) {
      // (from the real sun when Home Assistant says where it is, else from behind on the left)
      const sh = [], [sx, sy] = shadowVec(live.sun) || V.s;
      for (const b of scene.buildings || []) {
        const hh = (b.h || 6) + (b.r === 'gable' ? (b.rh || 2.5) * 0.6 : 0);
        sh.push(poly(hull(b.p.concat(b.p.map(([x, y]) => [x + sx * hh, y + sy * hh]))).map(([x, y]) => V.p(x, y, 0)), '#24401f'));
      }
      for (const [x, y, s] of scene.trees || []) {
        if (!on(x, y) || byHome(x, y, s)) continue;
        // (a bare tree's is next to nothing, a thinning one's smaller)
        const round = rnd(x, y, 11) >= 0.36, turn = rnd(x, y, 13);
        if (round && CTX.season === 'winter' && turn < 0.4) continue;
        const thinning = round && CTX.season === 'autumn' && turn < 0.6 && rnd(x, y, 15) < 0.35;
        const r = 2.3 * (s || 1) * (thinning ? 0.55 : 1), k = 3.2 * (s || 1), c = V.p(x + sx * k, y + sy * k, 0);
        sh.push(`<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx="${f(r)}" ry="${f(r * SE)}" fill="#24401f"/>`);
      }
      // (faint under a grey sky)
      P(`<g opacity="${/rain|pour|cloudy$|fog|snow|hail|lightning/.test(wx) && wx !== 'partlycloudy' ? '.07' : '.2'}">${sh.join('')}</g>`);
    }
    // street lamps along the bigger streets, every 34 m or so, either side in turn
    const lamps = [];
    for (const r of streets) {
      let acc = 10 + rnd(r.p[0][0], r.p[0][1], 60) * 20, side = 1;
      for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], L = Math.hypot(bx - ax, by - ay);
        if (!L) continue;
        const ux = (bx - ax) / L, uy = (by - ay) / L, off = r.w / 2 + pv(r) * 0.8;
        while (acc < L) {
          const x = ax + ux * acc - uy * off * side, y = ay + uy * acc + ux * off * side;
          if (on(x, y) && !lamps.some(([u, v]) => Math.hypot(u - x, v - y) < 14)) lamps.push([x, y]);
          side = -side; acc += 34;
        }
        acc -= L;
      }
    }
    const gid = uid('nvg');
    P(`<defs><radialGradient id="${gid}"><stop offset="0" stop-color="${LIGHT}" stop-opacity=".6"/><stop offset=".55" stop-color="${LIGHT}" stop-opacity=".22"/><stop offset="1" stop-color="${LIGHT}" stop-opacity="0"/></radialGradient></defs>`);
    if (CTX.night) for (const [x, y] of lamps) { const g = V.p(x, y, 0); P(`<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="8" ry="${f(8 * SE)}" fill="url(#${gid})"/>`); }
    // your house: a ring pulsing out on the ground round it, so it's easy to spot
    if (opts.isHome) {
      const g = V.p(home.x || 0, home.y || 0, 0), pc0 = opts.pinColour || C.pin;
      for (const k of [0, 1.6]) {
        P(`<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="6" ry="${f(6 * SE)}" fill="none" stroke="${pc0}" stroke-width=".9" opacity="0">`
          + `<animate attributeName="rx" values="6;17" dur="3.2s" begin="${k}s" repeatCount="indefinite"/><animate attributeName="ry" values="${f(6 * SE)};${f(17 * SE)}" dur="3.2s" begin="${k}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values=".8;0" dur="3.2s" begin="${k}s" repeatCount="indefinite"/></ellipse>`);
      }
    }
    out.push('</g>');
    // a waterfall where a river runs off the front edge
    for (const wv of scene.water || []) {
      for (let i = 0; i < wv.p.length - 1; i++) {
        const [ax, ay] = wv.p[i], [bx, by] = wv.p[i + 1], L = Math.hypot(bx - ax, by - ay);
        let prev = null;
        for (let s = 0; s <= L; s += 1) {
          const x = ax + (bx - ax) * s / (L || 1), y = ay + (by - ay) * s / (L || 1), inn = insideRing(x, y, edge);
          if (prev && prev[2] !== inn) {
            const E = inn ? [x, y] : [prev[0], prev[1]];
            let ei = 0, bd = Infinity;
            edge.forEach((q, j) => { const d = Math.hypot(q[0] - E[0], q[1] - E[1]); if (d < bd) { bd = d; ei = j; } });
            const p0 = edge[ei], q0 = edge[(ei + 1) % edge.length], [, aw] = V.n(q0[1] - p0[1], -(q0[0] - p0[0]));
            if (aw < 0) {
              const top = V.p(E[0], E[1], -0.3), bot = V.p(E[0], E[1], -p0[2] - 16), ww = Math.max(1.2, wv.w * 0.45), wid = uid('nvf');
              let s2 = `<defs><linearGradient id="${wid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${C.water}"/><stop offset=".75" stop-color="#d6ecfa" stop-opacity=".85"/><stop offset="1" stop-color="#ffffff" stop-opacity="0"/></linearGradient></defs>`
                + poly([[top[0] - ww, top[1]], [top[0] + ww, top[1]], [bot[0] + ww * 1.4, bot[1]], [bot[0] - ww * 1.4, bot[1]]], `url(#${wid})`);
              for (let k = -1; k <= 1; k++) {
                s2 += `<line x1="${f(top[0] + k * ww * 0.5)}" y1="${f(top[1])}" x2="${f(bot[0] + k * ww * 0.7)}" y2="${f(bot[1])}" stroke="#ffffff" stroke-width=".25" stroke-dasharray="1.5 2.5" opacity=".7">`
                  + `<animate attributeName="stroke-dashoffset" from="0" to="-8" dur="${(0.6 + k * 0.08 + 0.1).toFixed(2)}s" repeatCount="indefinite"/></line>`;
              }
              for (let k = 0; k < 3; k++) {
                s2 += `<circle cx="${f(bot[0] + (k - 1) * ww)}" cy="${f(bot[1] - 1)}" r="${f(ww)}" fill="#ffffff" opacity=".3"><animate attributeName="r" values="${f(ww * 0.8)};${f(ww * 1.6)};${f(ww * 0.8)}" dur="${2 + k * 0.4}s" repeatCount="indefinite"/></circle>`;
              }
              P2(s2);
            }
          }
          prev = [x, y, inn];
        }
      }
    }
    // (points along the streets, on the screen: where a bridge to another map can start)
    // (only where a street runs off the edge, leaving it the way it's going: not a cul-de-sac's end
    // or a street in the middle, so a bridge never runs back across the map)
    const ends = [];
    for (const r of streets) {
      for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], L = Math.hypot(bx - ax, by - ay), n = Math.max(1, Math.ceil(L / 3));
        if (!L) continue;
        const ux = (bx - ax) / L, uy = (by - ay) / L;
        // (with the street's way on the screen, so a bridge can leave along it)
        const sa = V.p(ax, ay, 0), sb = V.p(bx, by, 0), sl = Math.hypot(sb[0] - sa[0], sb[1] - sa[1]) || 1;
        const ddx = (sb[0] - sa[0]) / sl, ddy = (sb[1] - sa[1]) / sl;
        for (let k = 0; k <= n; k++) {
          const x = ax + (bx - ax) * k / n, y = ay + (by - ay) * k / n;
          if (!insideRing(x, y, edge)) continue;
          for (const sg of [1, -1]) {
            if (!insideRing(x + ux * sg * 7, y + uy * sg * 7, edge)) ends.push(V.p(x, y, 0).concat([ddx * sg, ddy * sg, r.w, 1]));
          }
        }
      }
    }
    // (and the edge all round: where a bridge lands on the grass, leaving straight out, when no
    // street runs off the side facing the other map)
    const edgeEnds = [], c0 = V.p(0, 0, 0);
    for (const [x, y] of edge) {
      const q = V.p(x * 0.97, y * 0.97, 0), l = Math.hypot(q[0] - c0[0], q[1] - c0[1]) || 1;
      edgeEnds.push(q.concat([(q[0] - c0[0]) / l, (q[1] - c0[1]) / l, 6, 1]));
    }
    // (at night, with someone home: a warm glow on the ground round your house)
    if (opts.isHome && CTX.night && CTX.homeLit && people.length) {
      const g = V.p(home.x || 0, home.y || 0, 0);
      out.push(`<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="18" ry="${f(18 * SE)}" fill="url(#${gid})"/>`);
    }
    const cut1 = out.length;
    // (the cars parked on the near side: over the traffic going past behind them)
    out.push(nearCars.map((c) => car(V, c)).join(''));
    // the buildings and trees, back to front
    const things = [];
    let pin = null, homeBox = null;
    // a delivery on its way: a van pulled up at your kerb (Settings › Your house › Deliveries)
    if (opts.isHome && (CTX.home || {}).delivery && home.id != null) {
      const hb = (scene.buildings || []).find((b) => b.id === home.id);
      let best = null;
      if (hb) {
        // (the street in front of it: its garden's front, else the nearest)
        const plot = (scene.plots || []).find((q) => q.id === home.id), [cx0, cy0] = centroid(hb.p);
        const [hx, hy] = plot && plot.n ? [plot.c[0] - plot.n[0] * 10, plot.c[1] - plot.n[1] * 10] : [cx0, cy0];
        for (const r of streets) for (let i = 0; i < r.p.length - 1; i++) {
          const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
          const tt = Math.max(0.1, Math.min(0.9, ((hx - ax) * vx + (hy - ay) * vy) / l2)), qx = ax + vx * tt, qy = ay + vy * tt, dd = Math.hypot(hx - qx, hy - qy);
          if (!best || dd < best[0]) best = [dd, qx, qy, vx, vy, r, hx, hy];
        }
      }
      if (best) {
        const [, qx, qy, vx, vy, rd, hx, hy] = best, l = Math.hypot(vx, vy) || 1, ux = vx / l, uy = vy / l;
        const side = (hx - qx) * -uy + (hy - qy) * ux > 0 ? 1 : -1, off = rd.w / 2 - 1.15;
        const x = qx - uy * off * side, y = qy + ux * off * side, a = Math.atan2(uy, ux);
        const van = box(V, x, y, a, 5.2, 2.0, 0.3, 2.3, ['#f4f4f2', '#c9cbc8'], '#ffffff')
          + box(V, x + ux * 2.05, y + uy * 2.05, a, 1.1, 1.9, 0.3, 1.5, ['#d7dbe0', '#a9aeb5'], '#7d9fc4');
        const mid = V.p(x, y, 2.6);
        things.push([V.d(x, y), van + `<text x="${f(mid[0])}" y="${f(mid[1])}" font-size="1.6" text-anchor="middle" pointer-events="none">\u{1F4E6}</text>`]);
      }
    }
    // where someone's been lately (their tracker, the last 2 hours): a dotted line on the ground
    for (const tr of opts.trails || []) {
      const pts = tr.pts.filter(([x, y]) => on(x, y));
      if (pts.length >= 2) P(ground(V, `<path d="${gline(pts)}" fill="none" stroke="${tr.col}" stroke-width=".7" stroke-dasharray="1.2 1.6" stroke-linecap="round" stroke-linejoin="round" opacity=".85"/>`), 'still');
    }
    // (only what's on the chunk: a building the torn edge cuts through isn't drawn)
    for (const b of scene.buildings || []) {
      const [cx, cy] = centroid(b.p), isHome = !!opts.isHome && home.id != null && b.id === home.id;
      if (!isHome && !b.p.every(([x, y]) => on(x, y))) continue;
      const d = building(V, b, isHome);
      if (isHome) {
        pin = d.top;
        // (where your house is on the screen: tapping it shows what's happening there)
        const sp = b.p.flatMap(([x, y]) => [V.p(x, y, 0), V.p(x, y, (b.h || 6) + 3)]);
        homeBox = [Math.min(...sp.map((q) => q[0])), Math.min(...sp.map((q) => q[1])), Math.max(...sp.map((q) => q[0])), Math.max(...sp.map((q) => q[1]))];
      }
      const attrs = opts.pick && opts.isHome ? ` data-id="${b.id}" class="bld"` : '';
      const hh = (b.h || 6) + (b.r === 'gable' ? (b.rh || 2.5) * 0.6 : 0);
      things.push([V.d(cx, cy), `<g${attrs}>${d.svg}</g>`, hull(b.p.flatMap(([x, y]) => [V.p(x, y, 0), V.p(x, y, hh)]))]);
    }
    for (const t of scene.trees || []) {
      if (!on(t[0], t[1]) || byHome(t[0], t[1], t[2])) continue;
      const s = tree(V, t);
      const c = V.p(t[0], t[1], 4 * (t[2] || 1)), r = 2 * (t[2] || 1);
      things.push([V.d(t[0], t[1]), s, [[c[0] - r, c[1]], [c[0], c[1] - r], [c[0] + r, c[1]], [c[0], c[1] + r]]]);
    }
    for (const L of lamps) if (!byHome(L[0], L[1], 0.2)) things.push([V.d(L[0], L[1]), lamp(V, L)]);
    for (const [x, y, cols] of allotSheds) if (on(x, y)) things.push([V.d(x, y), box(V, x, y, 0, 2, 1.6, 0, 2, cols, snowy('#5d4a3a', 0.85))]);
    things.push(...plotThings);
    // street furniture: OpenStreetMap's bus stops, benches, post boxes and bins, and more besides:
    // benches along footpaths (some with a bin), post boxes at some street corners
    const nearAng = (x, y) => {
      let best = [Infinity, 0];
      for (const r of roads) for (let i = 0; i < r.p.length - 1; i++) {
        const [ax, ay] = r.p[i], [bx, by] = r.p[i + 1], vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
        const tt = Math.max(0, Math.min(1, ((x - ax) * vx + (y - ay) * vy) / l2)), d = Math.hypot(ax + vx * tt - x, ay + vy * tt - y);
        if (d < best[0]) best = [d, Math.atan2(vy, vx)];
      }
      return best[1];
    };
    const furn = (scene.poi || []).map(([x, y, k]) => [x, y, k]);
    for (const r of paths) {
      let acc = 20;
      const L = plen(r.p);
      while (acc < L) {
        const [q] = stretch(r.p, acc, acc + 1), q2 = stretch(r.p, acc, acc + 1)[1] || q, ang = Math.atan2(q2[1] - q[1], q2[0] - q[0]);
        if (q && rnd(q[0], q[1], 390) < 0.35) {
          const x = q[0] - Math.sin(ang) * 1.6, y = q[1] + Math.cos(ang) * 1.6;
          furn.push([x, y, 'bench', ang]);
          if (rnd(x, y, 391) < 0.5) furn.push([x + Math.cos(ang) * 1.4, y + Math.sin(ang) * 1.4, 'bin']);
        }
        acc += 45;
      }
    }
    for (const {P, legs, w: jw} of joins.values()) {
      if (legs.length < 3 || rnd(P[0], P[1], 392) > 0.3) continue;
      const a = legs[0], b = legs[1], bx = a.ux + b.ux, by = a.uy + b.uy, bl = Math.hypot(bx, by) || 1, d = (jw / 2 + PAVE * 0.75) * 1.45;
      furn.push([P[0] + bx / bl * d, P[1] + by / bl * d, 'post_box']);
    }
    // Christmas: a big tree on a corner of the junction nearest the middle of the map
    if (CTX.occ && CTX.occ.xmas) {
      const js = [...joins.values()].filter((j) => j.legs.length >= 3).sort((a, b) => Math.hypot(...a.P) - Math.hypot(...b.P));
      found: for (const {P, legs, w: jw} of js.slice(0, 4)) {
        for (let i = 0; i < legs.length; i++) {
          const a = legs[i], b = legs[(i + 1) % legs.length], bx = a.ux + b.ux, by = a.uy + b.uy, bl = Math.hypot(bx, by);
          if (bl < 0.3) continue;
          const d = (jw / 2 + PAVE) * 1.45 + 1.5, x = P[0] + bx / bl * d, y = P[1] + by / bl * d;
          if (on(x, y) && !inBuilding(x, y) && !inBuilding(x + 1.5, y) && !inBuilding(x - 1.5, y) && !inBuilding(x, y + 1.5) && !inBuilding(x, y - 1.5)
              && !furn.some(([u, v]) => Math.hypot(u - x, v - y) < 3)) { furn.push([x, y, 'xmas_tree', 0]); break found; }
        }
      }
    }
    for (const [x, y, k, ang] of furn) if (on(x, y)) things.push([V.d(x, y), furniture(V, x, y, k, ang ?? nearAng(x, y))]);
    things.sort((a, b) => b[0] - a[0]);
    const from = out.length;
    for (const t of things) out.push(t[1]);
    // rain splashing on the ground all over (or hailstones lying about)
    if ((CTX.wet && !LITE) || CTX.hail) {
            for (let i = 0; i < (CTX.hail ? 50 : 18); i++) {
        const x = (rnd(i, H, 230) - 0.5) * 2 * H, y = (rnd(H, i, 231) - 0.5) * 2 * H;
        if (!on(x, y)) continue;
        const c = V.p(x, y, 0);
        if (CTX.hail) { out.push(`<circle cx="${f(c[0])}" cy="${f(c[1])}" r=".22" fill="#ffffff" opacity=".9"/>`); continue; }
        const dur = (0.7 + rnd(i, 1, 232) * 0.6).toFixed(2), begin = (rnd(i, 2, 233) * 1.5).toFixed(2);
        gTop.push(`<ellipse cx="${f(c[0])}" cy="${f(c[1])}" rx=".1" ry=".06" fill="none" stroke="#e8f2fa" stroke-width=".18" opacity="0">`
          + `<animate attributeName="rx" values=".1;.9" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/><animate attributeName="ry" values=".06;${f(0.9 * SE)}" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values=".85;0" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/></ellipse>`);
      }
    }
    const cut2 = out.length;
    // night: everything darker and bluer, but the lit windows
    if (CTX.night) {
      const cache = {};
      for (const L of [out, gUnder, gAnim, gAnim2, gTop]) {
        for (let i = 0; i < L.length; i++) L[i] = L[i].replace(/#[0-9a-f]{6}/gi, (c) => (c === LIGHT || c === LIGHT2 ? c : (cache[c] = cache[c] || mix(c, '#0b1736', 0.6))));
      }
    }
    // what moves on the buildings and in the gardens (smoke, washing, lights...), lifted out of them
    // to play over them; one behind something nearer stays where it is, still
    things.forEach((th, i) => {
      if (!ANIMATED.test(out[from + i])) return;
      out[from + i] = lift(out[from + i], (a) => {
        const c = firstPoint(a);
        for (let j = i + 1; c && j < things.length; j++) if (things[j][2] && insideRing(c[0], c[1], things[j][2])) return false;
        gTop.push(a);
        return true;
      });
    });
    // the pin over your home (or the place's middle), and who's there over it
    if (!pin) pin = V.p(home.x || 0, home.y || 0, 0);
    // (drawn at the size for zoom 1, in a group fit() shrinks round where it stands, so it's the
    // same size on the screen however far it's zoomed in, without drawing the map again)
    const zs = 1, fs = PIN_H * 0.034 / zs, pc = opts.pinColour || C.pin;
    const pinG = (x, y, body) => `<g class="nvpin" data-a="${f(x)} ${f(y)}">${body}</g>`;
    let top = pin[1];
    if (!opts.hideLabel) {
      const pinOut = out.length;
      const label = esc(opts.label || 'HOME'), w = label.length * fs * 0.66 + fs * 1.6, ph = fs * 1.9;
      top = pin[1] - PIN_H * 0.13 / zs;
      out.push(`<line x1="${f(pin[0])}" y1="${f(pin[1])}" x2="${f(pin[0])}" y2="${f(top)}" stroke="${pc}" stroke-width="${f(fs * 0.14)}"/>`
        + `<circle cx="${f(pin[0])}" cy="${f(pin[1])}" r="${f(fs * 0.3)}" fill="${pc}"/>`
        + `<rect x="${f(pin[0] - w / 2)}" y="${f(top - ph + fs * 0.28)}" width="${f(w)}" height="${f(ph)}" rx="${f(ph / 2)}" fill="#000000" opacity=".25"/>`
        + `<rect x="${f(pin[0] - w / 2)}" y="${f(top - ph)}" width="${f(w)}" height="${f(ph)}" rx="${f(ph / 2)}" fill="${pc}" stroke="#ffffff" stroke-width="${f(fs * 0.12)}"/>`
        + `<text x="${f(pin[0])}" y="${f(top - ph / 2)}" fill="${C.pinText}" font-size="${f(fs)}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-weight="700" letter-spacing="${f(fs * 0.08)}" text-anchor="middle" dominant-baseline="central">${label}</text>`);
      top -= ph;
      const here = opts.atPin || [], r = fs * 1.05;
      here.forEach((p, i) => {
        out.push(avatar(pin[0] + (i - (here.length - 1) / 2) * r * 2.3, top - r * 1.45, r, fs, p, `${p.name}: ${opts.isHome ? 'home' : opts.label}`));
      });
      out.push(pinG(pin[0], pin[1], out.splice(pinOut).join('')));
    }
    // people out and about on this map: their face on a stalk where they are
    for (const {p, x, y} of opts.onMap || []) {
      const g = V.p(x, y, 0), r = fs * 0.85, ty = g[1] - PIN_H * 0.07 / zs;
      out.push(pinG(g[0], g[1], `<ellipse cx="${f(g[0])}" cy="${f(g[1])}" rx="${f(r * 0.6)}" ry="${f(r * 0.6 * SE)}" fill="#000000" opacity=".25"/>`
        + `<line x1="${f(g[0])}" y1="${f(g[1])}" x2="${f(g[0])}" y2="${f(ty)}" stroke="#ffffff" stroke-width="${f(fs * 0.16)}"/>`
        + avatar(g[0], ty - r, r, fs, p, `${p.name}: here`)));
    }
    // the box around it all (for the viewBox)
    const corners = [];
    for (const [x, y, dp] of edge) corners.push(V.p(x, y, 0), V.p(x, y, -dp));
    const xs = corners.map((c) => c[0]), ys = corners.map((c) => c[1]).concat([top - fs * 3.5, pin[1] - PIN_H * 0.2 / zs], low > -Infinity ? [low + 2] : []);
    const m = H * 0.04, x0 = Math.min(...xs) - m, y0 = Math.min(...ys) - m, w = Math.max(...xs) - x0 + m, h = Math.max(...ys) - y0 + m * 2.2;
    const layers = [out.slice(0, cut1).join(''), out.slice(cut1, cut2).join(''), out.slice(cut2).join('')];
    // (what moves: [where it's drawn, the outline it's kept in, the drawings])
    const anim = [['under', null, gUnder], ['mid', topPts, gAnim], ['mid', null, gAnim2], ['top', null, gTop]].filter((a) => a[2].length);
    // (pin: where to centre on, and how far above that its label's middle is at zoom 1)
    return {layers, anim, box: [x0, y0, w, h], pin: [pin[0], pin[1], PIN_H * 0.06], ends, edgeEnds, homeBox};
  }

  /* Where each person's tracker has been in the last 2 hours (seen by this page, a point every
   * 25 m or more), for the dotted line behind them on the map. */
  const TRAILS = {};
  function noteTrails(people) {
    const now = Date.now();
    for (const p of people) {
      if (p.lat == null || p.lon == null || p.home) { if (p.home) delete TRAILS[p.entity_id]; continue; }
      const t = (TRAILS[p.entity_id] = (TRAILS[p.entity_id] || []).filter((q) => now - q[2] < 2 * 3600000)), last = t[t.length - 1];
      const moved = !last || Math.hypot((p.lat - last[0]) * 111320, (p.lon - last[1]) * 111320 * Math.cos(p.lat * Math.PI / 180)) >= 25;
      if (moved) t.push([p.lat, p.lon, now]);
      if (t.length > 120) t.shift();
    }
  }

  // A point's place on a map (metres from its middle), from latitude and longitude
  function onScene(sc, lat, lon) {
    const R = 6371008.8, rad = Math.PI / 180;
    return [(lon - sc.lon) * rad * R * Math.cos(sc.lat * rad), (lat - sc.lat) * rad * R];
  }

  /* Where everyone is: over your house (home), on a map where their tracker puts them, over a
   * place they're at (their zone's name), or away (just their chip). */
  function whereabouts(scene, places, people) {
    const out = {home: [], homeMap: [], places: places.map(() => ({at: [], map: []})), away: []};
    for (const p of people) {
      if (p.home) { out.home.push(p); continue; }
      let done = false;
      if (p.lat != null && p.lon != null) {
        const maps = [[scene, out.homeMap], ...places.map((pl, i) => [pl.scene, out.places[i].map])];
        for (const [sc, list] of maps) {
          if (!sc || sc.lat == null) continue;
          const [x, y] = onScene(sc, Number(p.lat), Number(p.lon)), lim = (sc.half || 150) * 0.94;
          if (Math.abs(x) <= lim && Math.abs(y) <= lim) { list.push({p, x, y}); done = true; break; }
        }
      }
      if (!done && p.state) {
        const i = places.findIndex((pl) => String(pl.name || '').toLowerCase() === String(p.state).toLowerCase());
        if (i >= 0) { out.places[i].at.push(p); done = true; }
      }
      if (!done) out.away.push(p);
    }
    return out;
  }

  /* A bridge from a on your map to b on another's (screen points at ground level, with their
   * street's way on the screen [x, y, dx, dy]), sa and sb their scales: an S-shaped road that
   * leaves each map along its street and arches gently over the gap, in the roads' own colours,
   * with a slim side and low rails so it doesn't shout. */
  function bridge(a, b, sa, sb, night) {
    const col = (c) => (night ? mix(c, '#0b1736', 0.6) : c);
    const cx = b[0] - a[0], cy = b[1] - a[1], dist = Math.hypot(cx, cy) || 1, ux = cx / dist, uy = cy / dist;
    // (each end's way out: along its street, towards the other end, eased a little towards it)
    const way = (p, tx, ty) => {
      let dx = p[2] || 0, dy = p[3] || 0;
      if (!dx && !dy) { dx = tx; dy = ty; }
      if (!p[5] && dx * tx + dy * ty < 0) { dx = -dx; dy = -dy; }  // (p[5]: it leaves the edge this way: kept)
      // (straight on from the street, so its kerbs carry on; eased towards the other end only
      // when the street runs nearly across the gap)
      const along = dx * tx + dy * ty;
      if (along < 0.35) { const k2 = (0.35 - along) * 1.2; dx += tx * k2; dy += ty * k2; }
      const l = Math.hypot(dx, dy) || 1;
      return [dx / l, dy / l];
    };
    const ta = way(a, ux, uy), tb = way(b, -ux, -uy), k = dist * 0.45;
    const P1 = [a[0] + ta[0] * k, a[1] + ta[1] * k], P2 = [b[0] + tb[0] * k, b[1] + tb[1] * k];
    const N = 36, mid = [], L = [], R = [], Ld = [], Rd = [], Lr = [], Rr = [];
    const wa = a[4] || 6, wb = b[4] || 6, rise = 2.6, thick = 1.3, rail = 0.9, RW = [];
    for (let i = 0; i <= N; i++) {
      const t = i / N, u = 1 - t, s = sa + (sb - sa) * t;
      // (each end as wide as the street it carries on: the road, then a pavement each side)
      const rw = (wa + (wb - wa) * t) / 2, W = rw + PAVE + 0.3;
      RW.push(rw / W);
      const x = u * u * u * a[0] + 3 * u * u * t * P1[0] + 3 * u * t * t * P2[0] + t * t * t * b[0];
      const y0 = u * u * u * a[1] + 3 * u * u * t * P1[1] + 3 * u * t * t * P2[1] + t * t * t * b[1];
      const dx = 3 * u * u * (P1[0] - a[0]) + 6 * u * t * (P2[0] - P1[0]) + 3 * t * t * (b[0] - P2[0]);
      const dy = 3 * u * u * (P1[1] - a[1]) + 6 * u * t * (P2[1] - P1[1]) + 3 * t * t * (b[1] - P2[1]);
      // (across it, flat on the ground, a metre long at this scale)
      const gl = Math.hypot(dx, dy / SE) || 1, px = (dy / SE) / gl * s, py = (-dx * SE) / gl * s;
      const y = y0 - rise * Math.sin(Math.PI * t) * CE * s;
      mid.push([x, y]);
      L.push([x + px * W, y + py * W]); R.push([x - px * W, y - py * W]);
      Ld.push([x + px * W, y + py * W + thick * CE * s]); Rd.push([x - px * W, y - py * W + thick * CE * s]);
      Lr.push([x + px * W, y + py * W - rail * CE * s]); Rr.push([x - px * W, y - py * W - rail * CE * s]);
    }
    const side = (top, down) => poly(top.concat(down.slice().reverse()), col('#8c8173'));
    const inner = () => mid.map(([x, y], i) => [x + (L[i][0] - x) * RW[i], y + (L[i][1] - y) * RW[i]]).concat(mid.map(([x, y], i) => [x + (R[i][0] - x) * RW[i], y + (R[i][1] - y) * RW[i]]).reverse());
    return `<g class="nvbridge">`
      // its slim sides (both: an S shows each in turn), then the deck: kerbs, the road, its line
      + side(L, Ld) + side(R, Rd)
      + poly(L.concat(R.slice().reverse()), col(C.kerb))
      + poly(inner(), col(C.road))
      + `<polyline points="${pts(mid)}" fill="none" stroke="${col(C.roadLine)}" stroke-width=".3" stroke-dasharray="2.5 4" opacity=".85"/>`
      // low rails
      + `<polyline points="${pts(Lr)}" fill="none" stroke="${col('#f1ece2')}" stroke-width=".35" opacity=".8" stroke-linejoin="round"/>`
      + `<polyline points="${pts(Rr)}" fill="none" stroke="${col('#f1ece2')}" stroke-width=".35" opacity=".8" stroke-linejoin="round"/>`
      + Lr.filter((q, i) => i % 3 === 0).map((q, i) => `<line x1="${f(q[0])}" y1="${f(q[1])}" x2="${f(L[i * 3][0])}" y2="${f(L[i * 3][1])}" stroke="${col('#cfc6b6')}" stroke-width=".2"/>`).join('')
      + Rr.filter((q, i) => i % 3 === 0).map((q, i) => `<line x1="${f(q[0])}" y1="${f(q[1])}" x2="${f(R[i * 3][0])}" y2="${f(R[i * 3][1])}" stroke="${col('#cfc6b6')}" stroke-width=".2"/>`).join('')
      + '</g>';
  }

  /* The nearest pair of points between two sets (a bridge's ends): each cut to those nearest the
   * other's middle first, so it's quick. */
  function nearestPair(A, B, ca, cb, EA = [], EB = []) {
    // (streets that run off their map on the side facing the other one; none: its edge there, so
    // a bridge never sets off away from the other map and back across its own)
    const facing = (list, edges, from, to) => {
      const ux = to[0] - from[0], uy = to[1] - from[1], l = Math.hypot(ux, uy) || 1;
      const ok = (p) => (p[2] * ux + p[3] * uy) / l > 0.35;
      const f2 = list.filter(ok);
      if (f2.length) return f2;
      const e2 = edges.filter(ok);
      return e2.length ? e2 : edges.length ? edges : list;
    };
    A = facing(A, EA, ca, cb); B = facing(B, EB, cb, ca);
    const near = (list, c) => list.map((p) => [Math.hypot(p[0] - c[0], p[1] - c[1]), p]).sort((x, y) => x[0] - y[0]).slice(0, 160).map((x) => x[1]);
    const a = near(A, cb), b = near(B, ca);
    let best = null, bd = Infinity;
    for (const p of a) for (const q of b) {
      const d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2;
      if (d < bd) { bd = d; best = [p, q]; }
    }
    return best;
  }

  /**
   * The drawing as SVG text: your home's map, with the other places' maps beside it (left, right,
   * above, below; several on one side share it). opts: {rot: 0-7 (eighth turns, 45° each), zoom, label: the
   * pin's text, pick: true (your map's buildings can be clicked: data-id), hideLabel, live,
   * places: [{name, side, scene}]}
   */
  function draw(scene, opts = {}) {
    IDS = 0;
    const live = opts.live || {}, all = (opts.places || []).filter((pl) => pl && pl.scene);
    const whoAll = whereabouts(scene, all, live.people || []);
    // (another place's map only shows while someone's there)
    const keep = all.map((pl, i) => whoAll.places[i].at.length + whoAll.places[i].map.length > 0);
    const places = all.filter((pl, i) => keep[i]);
    const who = {...whoAll, places: whoAll.places.filter((x, i) => keep[i])};
    const trailsFor = (sc) => (live.people || []).map((p) => ({col: personColour(p.entity_id || p.name), pts: (TRAILS[p.entity_id] || []).map(([la, lo]) => onScene(sc, la, lo))}))
      .filter((t) => t.pts.length >= 2);
    noteTrails(live.people || []);
    const homeI = island(scene, {...opts, isHome: true, atPin: who.home, onMap: who.homeMap, trails: trailsFor(scene)});
    const [hx, hy, hw, hh] = homeI.box;
    const gap = hw * 0.025;
    // (each map's layers, in the page's layers: see islandDrawn)
    const groups = [[], [], []], bridges = [], anim = [];
    const addIsl = (I, attrs, tf = [1, 0, 0]) => {
      I.layers.forEach((s, L) => { if (s || !L) groups[L].push(`<g class="nvisl"${attrs}>${s}</g>`); });
      for (const [slot, clip, list] of I.anim) anim.push({slot, clip, tf, svg: list.join('')});
    };
    addIsl(homeI, ' data-f="" data-k=""');
    const hc = [hx + hw / 2, hy + hh / 2];
    const boxes = [[hx, hy, hx + hw, hy + hh]];
    const PLACE_PINS = ['#7e57c2', '#00897b', '#f4511e', '#6d4c41', '#c2185b', '#3949ab'];
    const bySide = {left: [], right: [], up: [], down: []};
    places.forEach((pl, i) => {
      const I = island(pl.scene, {trails: trailsFor(pl.scene), look: opts.look ? {houses: opts.look.houses, street_names: opts.look.street_names} : null, rot: opts.rot, zoom: opts.zoom, live, month: opts.month, date: opts.date, motion: opts.motion, occasions: opts.occasions, isHome: false, label: String(pl.name || 'PLACE').toUpperCase(),
        pinColour: PLACE_PINS[i % PLACE_PINS.length], atPin: who.places[i].at, onMap: who.places[i].map});
      I.key = String(pl.zone || pl.name || i);
      (bySide[pl.side] || bySide.left).push(I);
    });
    const place = (I, tx, ty, sc) => {
      const [bx, by, bw, bh] = I.box;
      const dx = tx - bx * sc, dy = ty - by * sc;
      addIsl(I, ` data-k="${esc(I.key)}" data-f="${f(dx + I.pin[0] * sc)} ${f(dy + I.pin[1] * sc)} ${f(I.pin[2] * sc)}" transform="translate(${f(dx)} ${f(dy)}) scale(${sc.toFixed(4)})"`, [sc, dx, dy]);
      boxes.push([tx, ty, tx + bw * sc, ty + bh * sc]);
      // a bridge from the nearest of your streets to the nearest of its
      const ends = I.ends.map((p) => [dx + p[0] * sc, dy + p[1] * sc, p[2], p[3], p[4], p[5]]);
      const edges = I.edgeEnds.map((p) => [dx + p[0] * sc, dy + p[1] * sc, p[2], p[3], p[4], p[5]]);
      const pair = nearestPair(homeI.ends, ends, hc, [tx + bw * sc / 2, ty + bh * sc / 2], homeI.edgeEnds, edges);
      if (pair) bridges.push(bridge(pair[0], pair[1], 1, sc, !!live.night));
    };
    // (left and right: a column as tall as your map, shared; above and below: a row as wide)
    for (const side of ['left', 'right']) {
      const list = bySide[side];
      if (!list.length) continue;
      const need = list.reduce((t, I) => t + I.box[3], 0) + gap * (list.length - 1);
      const sc = Math.min(1, hh / need), colW = Math.max(...list.map((I) => I.box[2])) * sc;
      let ty = hy + hh / 2 - (need * sc) / 2;
      for (const I of list) {
        const x = side === 'left' ? hx - gap - colW / 2 - (I.box[2] * sc) / 2 : hx + hw + gap + colW / 2 - (I.box[2] * sc) / 2;
        place(I, x, ty, sc);
        ty += I.box[3] * sc + gap * sc;
      }
    }
    for (const side of ['up', 'down']) {
      const list = bySide[side];
      if (!list.length) continue;
      const need = list.reduce((t, I) => t + I.box[2], 0) + gap * (list.length - 1);
      const sc = Math.min(1, hw / need), rowH = Math.max(...list.map((I) => I.box[3])) * sc;
      let tx = hx + hw / 2 - (need * sc) / 2;
      for (const I of list) {
        const y = side === 'up' ? hy - gap - rowH / 2 - (I.box[3] * sc) / 2 : hy + hh + gap + rowH / 2 - (I.box[3] * sc) / 2;
        place(I, tx, y, sc);
        tx += I.box[2] * sc + gap * sc;
      }
    }
    const x0 = Math.min(...boxes.map((b) => b[0])), y0 = Math.min(...boxes.map((b) => b[1]));
    const w = Math.max(...boxes.map((b) => b[2])) - x0, h = Math.max(...boxes.map((b) => b[3])) - y0;
    const pin = homeI.pin;
    // now and then a few birds fly over (by day, when it's not wet)
    let birds = '';
    const wx = (live.weather || {}).state || '';
    if (!live.night && !/rain|pour|snow|hail|lightning|fog/.test(wx)) {
      const flock = (n, y, dur, begin, dir) => {
        const ya = y0 + h * y, yb = ya - h * 0.12, xa = dir > 0 ? x0 - 30 : x0 + w + 30, xb = dir > 0 ? x0 + w + 30 : x0 - 30;
        let s = '';
        for (let i = 0; i < n; i++) {
          const ox = -dir * Math.ceil(i / 2) * 5.5, oy = (i % 2 ? 1 : -1) * Math.ceil(i / 2) * 3, sz = 2.4 + (i % 3) * 0.3;
          const up = `M${f(ox - sz)} ${f(oy - sz * 0.5)}Q${f(ox - sz * 0.4)} ${f(oy - sz * 0.6)} ${f(ox)} ${f(oy)}Q${f(ox + sz * 0.4)} ${f(oy - sz * 0.6)} ${f(ox + sz)} ${f(oy - sz * 0.5)}`;
          const dn = `M${f(ox - sz)} ${f(oy + sz * 0.3)}Q${f(ox - sz * 0.4)} ${f(oy - sz * 0.1)} ${f(ox)} ${f(oy)}Q${f(ox + sz * 0.4)} ${f(oy - sz * 0.1)} ${f(ox + sz)} ${f(oy + sz * 0.3)}`;
          s += `<path d="${up}" fill="none" stroke="#2c3440" stroke-width=".35" stroke-linecap="round"><animate attributeName="d" values="${up};${dn};${up}" dur="${(0.5 + i * 0.07).toFixed(2)}s" repeatCount="indefinite"/></path>`;
        }
        return `<g opacity="0"><animateTransform attributeName="transform" type="translate" values="${f(xa)} ${f(ya)};${f(xb)} ${f(yb)};${f(xb)} ${f(yb)}" keyTimes="0;.55;1" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>`
          + `<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.55;.56;1" dur="${dur}s" begin="${begin}s" repeatCount="indefinite"/>${s}</g>`;
      };
      birds = `<g class="nvbirds">${flock(5, 0.3, 40, 3, 1)}${flock(3, 0.62, 55, 24, -1)}</g>`;
    }
    const fw = live.night && occasion(opts.date ? new Date(opts.date) : new Date(), opts.occasions).fireworks ? fireworks(x0, y0, w, h) : '';
    if (birds || fw) anim.push({slot: 'top', clip: null, tf: [1, 0, 0], svg: birds + fw});
    return {layers: [groups[0].join(''), groups[1].join('') + bridges.join(''), groups[2].join('')], anim, box: [x0, y0, w, h], pin, home: homeI.homeBox, away: who.away};
  }

  // ---------- the stage: the still layers, the canvases between them, the camera ----------
  /* How much is drawn each frame, stepped down where a device can't keep up and back up where it
   * can (by the frames it's managing, not by what it says it is): the canvases' sharpness, how many
   * frames a second (0: as many as the screen shows), how much of the rain or snow, and whether the clouds drift. */
  const LEVELS = [{dpr: 2, px: 3.2e6, gap: 0, wx: 1, sky: true}, {dpr: 1.5, px: 2e6, gap: 0, wx: 0.7, sky: true},
    {dpr: 1.25, px: 1.2e6, gap: 30, wx: 0.45, sky: false}, {dpr: 1, px: 0.8e6, gap: 47, wx: 0.3, sky: false}];
  const MARGIN = 0.3;   // the still layers reach this much past the box each side, ready to be dragged into sight
  const REST_MS = 180, REDRAW_MS = 260;  // at rest this long: the layers drawn sharp where they are; at most this often while moving
  const CALM = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : {matches: false};
  const RAINS = {rainy: 1, pouring: 2, 'lightning-rainy': 2, 'snowy-rainy': 1, hail: 1}, SNOWS = {snowy: 1, 'snowy-rainy': 0.7};
  const MAX_ZOOM = 2.4, MAX_TOTAL = 10, ZOOM_MIN = 1, ZOOM_MAX = 9;
  // (how far in, from the zoom chosen: the box's shape adds up to √MAX_ZOOM from 1.6× in)
  const totalZoom = (uz, shapeZ) => (uz <= 1 ? 1 : Math.min(MAX_TOTAL, uz * shapeZ ** (0.5 * Math.min(1, (uz - 1) / 0.6))));
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  class Stage {
    constructor(el) {
      this.el = el;
      this.level = 0; this.floor = 0; this.auto = true;
      this.good = 0; this.bad = 0; this.wait = 15;
      this.seen = true; this.vel = null; this.tau = 0;
      // (its own clock, carrying on from where it was after a redraw or being out of sight: nothing jumps)
      this.clock = Date.now() / 1000 % 86400;
      this.frame = this.frame.bind(this);
      this.root = null;
      new ResizeObserver(() => this.resize()).observe(el);
      const wake = () => this.wake();
      document.addEventListener('visibilitychange', wake);
      // (nothing's drawn while it's out of sight: scrolled off, another tab, the screen off)
      if (window.IntersectionObserver) new IntersectionObserver((es) => { this.seen = es[es.length - 1].isIntersecting; wake(); }).observe(el);
      if (CALM.addEventListener) CALM.addEventListener('change', () => { this.setStill(this.asked); this.wake(); });
    }

    // Moving at all: not where the device asks for less motion, or the card's told not to
    setStill(asked) {
      this.asked = asked;
      this.still = !!(asked || CALM.matches);
      this.el.classList.toggle('nv-still', this.still);
    }

    // A new drawing: only the layers that have changed are put in, faded over the old ones if `fade`
    show(d, opts) {
      const el = this.el;
      this.pick = !!opts.pick; this.box = d.box; this.pin = d.pin; this.home = d.home; this.uzoom = opts.zoom || 1;
      this.setStill(opts.motion === false);
      const old = this.root, sig = d.layers, same = old && old.isConnected && old.classList.contains('nvpick') === this.pick;
      const fade = same && opts.fade && !this.still && this.level < 3 && sig[0] !== this.sig[0];
      if (!same || fade) {
        const root = document.createElement('div');
        root.className = 'nvstage' + (this.pick ? ' nvpick' : '');
        const svg = (L, more = '') => `<svg xmlns="http://www.w3.org/2000/svg" class="nvlayer nvl${L}" ${more} preserveAspectRatio="xMidYMid meet"></svg>`;
        root.innerHTML = '<canvas class="nvc"></canvas><div class="nvslide">' + svg(0, 'role="img" aria-label="The streets around your home"') + '</div><canvas class="nvc"></canvas><div class="nvslide up">'
          + svg(1, 'aria-hidden="true"') + '</div><canvas class="nvc"></canvas><div class="nvslide up">' + svg(2, 'aria-hidden="true"') + '</div>';
        if (old && old.isConnected) old.parentNode.insertBefore(root, old); else el.querySelector('.nvroots').appendChild(root);
        if (fade) {
          for (const o of el.querySelectorAll('.nvstage.nvout')) if (o !== old) o.remove();
          old.classList.add('nvout');
          setTimeout(() => old.remove(), 420);
        } else if (old) old.remove();
        this.root = root; this.sig = [null, null, null];
        [this.under, this.mid, this.top] = [...root.querySelectorAll('canvas')].map((cv) => ({cv, c: cv.getContext('2d'), on: true}));
        this.svgs = [...root.querySelectorAll('svg.nvlayer')];
        this.slides = [...root.querySelectorAll('.nvslide')];
        this.base = null;
      }
      sig.forEach((s, L) => { if (this.sig[L] !== s) this.svgs[L].innerHTML = s; });
      this.sig = sig;
      this.pins = [...this.svgs[2].querySelectorAll('.nvpin')].map((g) => ({g, a: g.dataset.a.split(' ').map(Number)}));
      this.items = {under: [], mid: [], top: []};
      this.clips = [];
      for (const {slot, clip, tf, svg} of d.anim) {
        const m = [tf[0], 0, 0, tf[0], tf[1], tf[2]], list = compile(svg, m);
        if (clip) {
          // (kept to the board: only what goes over its edge needs cutting off at it)
          const path = new Path2D();
          clip.forEach(([x, y], i) => (i ? path.lineTo(x, y) : path.moveTo(x, y)));
          path.closePath();
          const k = this.clips.push({path, m}) - 1;
          for (const it of list) {
            const P = it.route ? it.route.P : [[it.n.a ? it.n.a.cx : 0, it.n.a ? it.n.a.cy : 0]];
            if (P.some(([x, y]) => !insideRing(x, y, clip)) || !this.wellIn(it, clip)) it.clip = k;
          }
        }
        this.items[slot].push(...list);
      }
      this.items.mid.sort((a, b) => (a.clip === undefined ? -1 : a.clip) - (b.clip === undefined ? -1 : b.clip));
      this.weather = this.still ? null : opts.weather;
      this.measure();
      this.calmUntil = performance.now() + 1500;
      this.dirty = true;
      this.wake();
    }

    // (a path within the board, but near its edge: a car's half over it)
    wellIn(it, clip) {
      const r = it.r || 0, P = it.route ? it.route.P : null;
      if (!P) return true;
      return P.every(([x, y]) => insideRing(x - r, y, clip) && insideRing(x + r, y, clip) && insideRing(x, y - r, clip) && insideRing(x, y + r, clip));
    }

    // The box, the canvases' size and the sizes of what's beside the map
    measure() {
      const r = this.el.getBoundingClientRect();
      this.rect = r; this.W = this.el.clientWidth || r.width; this.H = this.el.clientHeight || r.height;
      if (!this.W || !this.H) return false;
      const L = LEVELS[this.level];
      this.dpr = Math.min(window.devicePixelRatio || 1, L.dpr, Math.sqrt(L.px / (this.W * this.H)));
      const w = Math.round(this.W * this.dpr), h = Math.round(this.H * this.dpr);
      for (const l of this.root ? [this.under, this.mid, this.top] : []) if (l.cv.width !== w || l.cv.height !== h) { l.cv.width = w; l.cv.height = h; l.on = null; }
      const c = this.el.classList;
      c.toggle('nv-small', this.W < 560 || this.H < 420); c.toggle('nv-short', this.H < 420); c.toggle('nv-narrow', this.W < 480); c.toggle('nv-big', this.W >= 1700 && this.H >= 900);
      this.dirty = true;
      return true;
    }

    resize() {
      if (!this.root) return;
      if (this.measure()) this.aim(true);
      this.draw(performance.now());
      this.wake();
    }

    // ---------- the camera: {x, y} the middle of the view, w how much of the map's across it ----------
    /* Where it should be: all of the map where the box is about its shape; in a much narrower (or
     * flatter) box, e.g. a phone held upright, closer in around your home (up to MAX_ZOOM), rather
     * than tiny in the middle; then the zoom chosen, and where it's been dragged (el._nvZoom, _nvPan). */
    goalNow() {
      const el = this.el, [x0, y0, w, h] = this.box, ar = w / h, boxAr = this.W / this.H;
      const fg = el._nvFocus ? [...this.svgs[0].querySelectorAll('.nvisl')].find((g) => g.dataset.k === el._nvFocus) : null;
      if (el._nvFocus && !fg) el._nvFocus = null;
      const [px, py0, off = 0] = fg ? fg.dataset.f.split(' ').map(Number) : this.pin;
      const shapeZ = this.shapeZ = Math.min(MAX_ZOOM, Math.max(1, boxAr < ar ? ar / boxAr : boxAr / ar) ** 0.75);
      const uz = el._nvZoom || this.uzoom, z = totalZoom(uz, shapeZ), py = py0 - off / Math.pow(uz, 0.9);
      this.full = boxAr < ar ? w : h * boxAr;
      const vw = this.full / z, vh = vw / boxAr, pan = el._nvPan || [0, 0];
      const x = this.within(px + pan[0], vw, x0, w), y = this.within(py + pan[1], vh, y0, h);
      // (dragged past an edge: it stays at the edge, rather than having to be dragged back)
      if (el._nvPan) el._nvPan = [x - px, y - py];
      this.anchor = [px, py];
      return {x, y, w: vw};
    }
    within(c, size, lo, full) { return size >= full ? lo + full / 2 : clamp(c, lo + size / 2, lo + full - size / 2); }

    // Off to where it should be: gently, or (now) at once ('hand': dragged there, the layers slid along with it)
    aim(now, tau = 110) {
      if (!this.box || !this.W || !this.H) return;
      this.goal = this.goalNow();
      this.vel = null;
      if (now || this.still || !this.cam) { this.cam = {...this.goal}; if (now !== 'hand') this.base = this.pinBase = null; } else this.tau = tau;
      this.moved = performance.now(); this.dirty = true;
      const el = this.el, back = el.querySelector('.nvback'), p = el._nvPan;
      if (back) back.hidden = !((p && Math.hypot(p[0], p[1]) > this.goal.w * 0.04) || (el._nvZoom && Math.abs(el._nvZoom - this.uzoom) > 0.01));
      this.wake();
    }

    /* Moved by hand: the map under the box's point (ox, oy) slid by (tx, ty) and scaled s, from
     * camera `from`; the zoom chosen worked back from it. */
    grab(from, s, tx, ty, ox, oy, tau) {
      const el = this.el, k = from.w / this.W;
      // (only as far as it goes: past that, it doesn't slide off instead)
      if (Math.abs(s - 1) > 0.0005) { el._nvZoom = this.zoomFor(this.full / from.w * s); s = totalZoom(el._nvZoom, this.shapeZ) / (this.full / from.w); }
      const cx = from.x + (ox + (this.W / 2 - tx - ox) / s - this.W / 2) * k, cy = from.y + (oy + (this.H / 2 - ty - oy) / s - this.H / 2) * k;
      const a = this.goalNow() && this.anchor;
      el._nvPan = [cx - a[0], cy - a[1]];
      this.aim(tau ? false : 'hand', tau);
      if (!tau) this.hold = true;
    }
    // (the zoom, as the buttons count it, that shows this much)
    zoomFor(total) {
      let lo = ZOOM_MIN, hi = ZOOM_MAX;
      for (let i = 0; i < 26; i++) { const m = (lo + hi) / 2; if (totalZoom(m, this.shapeZ) < total) lo = m; else hi = m; }
      return (lo + hi) / 2;
    }

    // One step nearer the goal, dt ms on. (A zoom's middle moves in step with its size, so the
    // point it's zooming round stays where it is on the screen.)
    travel(dt) {
      const g = this.goal, c = this.cam;
      if (this.vel) {
        const v = this.vel, el = this.el, k = c.w / this.W;
        el._nvPan = [c.x - v.x * dt * k - this.anchor[0], c.y - v.y * dt * k - this.anchor[1]];
        const q = this.goalNow(), slow = Math.exp(-dt / 260);
        if (Math.hypot(q.x - c.x, q.y - c.y) < k * 0.05 || Math.hypot(v.x, v.y) < 0.02) this.vel = null; else this.vel = {x: v.x * slow, y: v.y * slow};
        this.goal = q; this.cam = {...q};
        return true;
      }
      if (!g || (c.x === g.x && c.y === g.y && c.w === g.w)) return false;
      const u = 1 - Math.exp(-dt / (this.tau || 1)), near = Math.hypot(g.x - c.x, g.y - c.y) < c.w / this.W * 0.3 && Math.abs(Math.log(g.w / c.w)) < 0.0008;
      if (near || !this.tau) { this.cam = {...g}; return true; }
      const w = c.w * Math.pow(g.w / c.w, u), part = Math.abs(Math.log(g.w / c.w)) > 0.01 ? (w - c.w) / (g.w - c.w) : u;
      this.cam = {x: c.x + (g.x - c.x) * part, y: c.y + (g.y - c.y) * part, w};
      return true;
    }

    /* The still layers follow the camera by being slid and scaled (the graphics chip's work, however
     * much is in them), and are only drawn again, sharp, once it's come to rest, or when it's gone
     * past what they have. */
    place(now) {
      const c = this.cam, W = this.W, H = this.H;
      let b = this.base;
      const rest = !this.hold && now - this.moved > REST_MS;
      if (b && (b.x !== c.x || b.y !== c.y || b.w !== c.w)) {
        const reach = b.w * (0.5 + MARGIN), out = Math.abs(c.x - b.x) + c.w / 2 > reach || Math.abs(c.y - b.y) + c.w / 2 * H / W > reach * H / W;
        if (rest || (out && now - this.drawnAt > (this.level > 1 ? 2 : 1) * REDRAW_MS && this.lacks(c, b))) b = null;
      }
      if (!b) {
        b = this.base = {...c};
        this.drawnAt = now; this.calmUntil = Math.max(this.calmUntil || 0, now + 700);
        this.look(this.svgs[0], c); this.look(this.svgs[1], c);
      }
      const tf = this.slideFor(b, c);
      if (tf !== this.tf || this.tfOf !== this.root) { this.tf = tf; this.tfOf = this.root; this.slides[0].style.transform = this.slides[1].style.transform = tf; }
      // (the pins the same size on the screen however far in, each shrunk round where it stands:
      // only put in again when that changes, or they've been slid past what's there)
      let q = this.pinBase;
      if (!q || q.of !== this.pins || q.w !== c.w || Math.abs(c.x - q.x) > c.w * MARGIN || Math.abs(c.y - q.y) > c.w * H / W * MARGIN || (rest && (q.x !== c.x || q.y !== c.y))) {
        q = this.pinBase = {...c, of: this.pins};
        this.look(this.svgs[2], c);
        const z = (1 / Math.pow(this.zoomFor(this.full / c.w), 0.9)).toFixed(4);
        for (const {g, a: [x, y]} of this.pins) g.setAttribute('transform', `translate(${x} ${y}) scale(${z}) translate(${-x} ${-y})`);
      }
      const at = this.slideFor(q, c);
      if (at !== this.pinTf || this.pinOf !== this.root) { this.pinTf = at; this.pinOf = this.root; this.slides[2].style.transform = at; }
    }
    // (a layer drawn for a camera, with a margin all round)
    look(svg, c) {
      const w = c.w * (1 + 2 * MARGIN), h = w * this.H / this.W;
      svg.setAttribute('viewBox', `${(c.x - w / 2).toFixed(2)} ${(c.y - h / 2).toFixed(2)} ${w.toFixed(2)} ${h.toFixed(2)}`);
    }
    // (how a layer drawn for camera b is slid and scaled to be seen from c; sliding only: by whole pixels, so it stays sharp)
    slideFor(b, c) {
      const s = b.w / c.w, k = this.W / c.w, px = s === 1 ? window.devicePixelRatio || 1 : 64, r = (v) => +(Math.round(v * px) / px).toFixed(3);
      return `translate3d(${r((b.x - c.x) * k)}px,${r((b.y - c.y) * k)}px,0)${s === 1 ? '' : ` scale(${s.toFixed(5)})`}`;
    }
    // (whether there's any map in the part it's missing: past the map's own edge there's only sky)
    lacks(c, b) {
      const [x0, y0, w, h] = this.box, q = this.H / this.W, r = b.w * (0.5 + MARGIN);
      return Math.max(x0, c.x - c.w / 2) < b.x - r - 1 || Math.min(x0 + w, c.x + c.w / 2) > b.x + r + 1
        || Math.max(y0, c.y - c.w * q / 2) < b.y - r * q - 1 || Math.min(y0 + h, c.y + c.w * q / 2) > b.y + r * q + 1;
    }

    // ---------- each frame ----------
    wake() {
      this.el.classList.toggle('nv-paused', document.hidden || !this.seen);
      if (!this.raf && this.root && !document.hidden && this.seen) { this.last = this.drew = 0; this.raf = requestAnimationFrame(this.frame); }
    }
    get lively() { return !this.still && (this.weather || this.items.under.length + this.items.mid.length + this.items.top.length > 0); }

    frame(now) {
      this.raf = 0;
      if (document.hidden || !this.seen || !this.root) return;
      if (!this.root.isConnected) { this.root = null; return; }
      const dt = this.last ? Math.min(100, now - this.last) : 16, real = this.last ? now - this.last : 0;
      this.last = now;
      this.clock += dt / 1000;
      if (this.cam) {
        const going = this.travel(dt);
        if (going) this.moved = now;
        const busy = going || this.hold || now - this.moved < REST_MS * 2;
        // (while it's being moved, every frame; else as often as the level says, and never more than 60 or so a second)
        const gap = busy ? 0 : Math.max(LEVELS[this.level].gap, 10);
        if (busy || this.dirty || now - this.drew >= gap) this.draw(now);
        if (real && !this.still) this.judge(real, now);
        if (!this.lively && !busy && !this.dirty) return;  // (nothing to do till it's woken)
      }
      this.raf = requestAnimationFrame(this.frame);
    }

    // Keeping up? A second and a half of slow frames: a level down; a good while of quick ones: back up
    // (and longer before trying again, each time that turns out too much)
    judge(ms, now) {
      if (!this.auto || now < (this.calmUntil || 0) || ms > 700) { this.good = this.bad = 0; this.n = 0; return; }
      const work = this.level >= 2 ? LEVELS[this.level].gap : 0, slow = ms > Math.max(25, work * 1.25);
      this.good += slow ? 0 : ms; this.bad += slow ? ms : 0;
      if (this.good + this.bad < 1500) return;
      const share = this.bad / (this.good + this.bad);
      this.good = this.bad = 0;
      if (share > 0.45 && this.level < LEVELS.length - 1) {
        if (now - (this.upAt || -1e9) < 8000) this.wait = Math.min(600, this.wait * 3);
        this.setLevel(this.level + 1); this.fine = 0;
      } else if (share < 0.05 && this.level > this.floor) {
        this.fine = (this.fine || 0) + 1.5;
        if (this.fine > this.wait) { this.fine = 0; this.upAt = now; this.setLevel(this.level - 1); }
      } else this.fine = 0;
    }
    setLevel(n) {
      this.level = n;
      this.el.classList.toggle('nv-plain', !LEVELS[n].sky);
      this.calmUntil = performance.now() + 700;
      if (this.root) this.measure();
    }

    draw(now) {
      if (!this.root || !this.cam || !this.W) return;
      this.dirty = false; this.drew = now;
      this.place(now);
      const t = this.still ? 1.3 : this.clock, k = this.W * this.dpr / this.cam.w;
      // (small pictures of the cars and people, made again at the new size once a zoom's over)
      const size = Math.min(48, Math.pow(2, Math.ceil(Math.log2(k * 1.2) * 2) / 2));
      if (!this.sprites || (size !== this.spriteK && this.base && this.base.w === this.cam.w)) { this.spriteK = size; this.sprites = spriteMaker(size); }
      const {x, y, w} = this.cam, view = [k, 0, 0, k, -(x - w / 2) * k, -(y - w * this.H / this.W / 2) * k];
      this.paint(this.under, view, 'under', t); this.paint(this.mid, view, 'mid', t);
      this.paint(this.top, view, 'top', t, this.weather);
    }

    paint(layer, view, slot, t, weather) {
      const {cv, c} = layer, seen = this.inSight(slot, view, cv.width, cv.height, t), on = seen.length > 0 || !!weather;
      if (on !== layer.on) { layer.on = on; cv.style.display = on ? '' : 'none'; }
      if (!on) return;
      c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1;
      c.clearRect(0, 0, cv.width, cv.height);
      this.paintItems(c, seen, view, t, this.sprites);
      if (weather) { c.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); this.paintWeather(c, weather, t); }
    }
    inSight(slot, view, w, h, t) {
      const [k, , , , e, g] = view, out = [];
      for (const it of this.items[slot]) {
        const b = it.box;
        if (b[2] * k + e < 0 || b[0] * k + e > w || b[3] * k + g < 0 || b[1] * k + g > h) continue;
        if (it.route) {
          const p = it.at = placeOn(it.route, t), m = it.base, px = (m[0] * p[0] + m[4]) * k + e, py = (m[3] * p[1] + m[5]) * k + g, r = it.r * m[0] * k;
          if (p[4] < 0.01 || px + r < 0 || px - r > w || py + r < 0 || py - r > h) continue;
        }
        out.push(it);
      }
      return out;
    }
    paintItems(c, list, view, t, sprites) {
      let clip;
      for (const it of list) {
        if (it.clip !== clip) {
          if (clip !== undefined) c.restore();
          clip = it.clip;
          if (clip !== undefined) { const q = this.clips[clip]; c.save(); c.setTransform(...mul(view, q.m)); c.clip(q.path); }
        }
        let m = mul(view, it.base), op = 1;
        if (it.route) { const p = it.at; m = mul(m, it.route.turns ? [p[2], p[3], -p[3], p[2], p[0], p[1]] : [p[2], 0, 0, 1, p[0], p[1]]); op = p[4]; }
        paintShape(c, it.n, m, op, t, sprites);
      }
      if (clip !== undefined) c.restore();
    }

    /* Rain and snow, over everything: each drop and flake falling at its own pace, nearer ones
     * bigger and faster, as many as the box is big (fewer where the device is slower). */
    paintWeather(c, wx, t) {
      const W = this.W, H = this.H, share = LEVELS[this.level].wx, area = Math.min(2.4e6, W * H) / 1e6 * share;
      if (wx.rain) {
        const slant = 0.21, span = W + H * slant;
        const fall = (n, seed, len, speed, width, col) => {
          c.beginPath();
          for (let i = 0; i < n; i++) {
            const a = rnd(seed, i, 400), z = rnd(i, seed, 401), l = len * (0.7 + 0.6 * a), v = speed * (0.85 + 0.3 * rnd(seed, i, 403));
            const run = H + l * 2, down = z * run + v * t, turn = Math.floor(down / run), y = down % run - l, x = rnd(i, turn % 97, seed + 404) * span - y * slant;
            c.moveTo(x, y); c.lineTo(x - l * slant, y + l);
          }
          c.strokeStyle = col; c.lineWidth = width; c.stroke();
        };
        c.globalAlpha = 1; c.lineCap = 'round';
        if (share > 0.5) fall(Math.round(210 * area), 1, 12, 320, 1, 'rgba(205,225,255,.3)');
        fall(Math.round(140 * area), 2, 22, 560, 1.6, 'rgba(205,225,255,.5)');
        if (wx.rain > 1) fall(Math.round(240 * area), 3, 26, 720, 1.8, 'rgba(205,225,255,.55)');
      }
      if (wx.snow) {
        const drift = (n, seed, r, speed, alpha) => {
          c.beginPath();
          for (let i = 0; i < n; i++) {
            const a = rnd(seed, i, 410), q = r * (0.6 + 0.8 * a), v = speed * (0.7 + 0.6 * rnd(i, seed, 411)), run = H + q * 4, down = rnd(seed, i, 412) * run + v * t;
            const turn = Math.floor(down / run), y = down % run - q * 2, x = rnd(i, turn % 89, seed + 413) * (W + 40) - 20 + Math.sin(t * (0.5 + 0.5 * a) + i) * (8 + 12 * a);
            c.moveTo(x + q, y); c.arc(x, y, q, 0, 6.2832);
          }
          c.fillStyle = `rgba(255,255,255,${alpha})`; c.fill();
        };
        c.globalAlpha = 1;
        if (share > 0.5) drift(Math.round(180 * area * wx.snow), 4, 1.3, 26, 0.75);
        drift(Math.round(130 * area * wx.snow), 5, 2.4, 46, 0.95);
      }
    }

    // Where a tap is on the map
    mapPoint(e) {
      const r = this.el.getBoundingClientRect(), c = this.cam, k = c.w / r.width;
      return [c.x - c.w / 2 + (e.clientX - r.left) * k, c.y - c.w * r.height / r.width / 2 + (e.clientY - r.top) * k];
    }
  }
  const stageOf = (el) => el._nvStage && el._nvStage.root && el._nvStage.root.isConnected ? el._nvStage : null;

  // The view put where it should be, as its box, zoom or place changes: at once, or (gently) on its way there
  function fit(el, gently) { const s = stageOf(el); if (s) s.aim(!gently); }
  // Whether a tap's on your house (its box on the screen, kept by draw() in data-home)
  function homeHit(el, e) {
    const s = stageOf(el);
    if (!s || !s.home || !s.cam || el._nvPick) return false;
    // (a little round it as well, for a finger)
    const [x, y] = s.mapPoint(e), [x0, y0, x1, y1] = s.home, m = (e.pointerType === 'mouse' ? 0 : 8) * s.cam.w / s.W;
    return x >= x0 - m && x <= x1 + m && y >= y0 - m && y <= y1 + m;
  }
  function hideBubble(el) { const b = el.querySelector('.nvbubble'); if (b) b.hidden = true; }
  // What's happening at your house: power, battery, bins, door, who's home
  function bubbleHTML(live) {
    const rows = [], now = live.now || {}, pw = now.power || {}, h = live.house || {}, en = live.energy || {};
    const kw = (v) => (v == null ? '—' : `${Math.abs(v) < 0.05 ? '0' : Math.abs(v).toFixed(1)} kW`);
    if (pw.solar != null) rows.push(['\u2600\uFE0F', 'Solar', kw(pw.solar)]);
    if (pw.battery != null || pw.soc != null) rows.push(['\u{1F50B}', 'Battery', [pw.soc != null ? `${pw.soc}%` : '', pw.battery != null ? (Math.abs(pw.battery) < 0.05 ? 'idle' : `${pw.battery > 0 ? 'charging' : 'giving'} ${kw(pw.battery)}`) : ''].filter(Boolean).join(' · ')]);
    if (pw.grid != null) rows.push(['\u26A1', 'Grid', Math.abs(pw.grid) < 0.05 ? 'nothing' : `${pw.grid > 0 ? 'importing' : 'exporting'} ${kw(pw.grid)}`]);
    if (en.car || pw.car != null) rows.push(['\u{1F697}', 'Car', [en.car === false ? 'out' : 'on the drive', en.charging || (pw.car || 0) > 0.05 ? `charging${pw.car != null ? ' ' + kw(pw.car) : ''}` : ''].filter(Boolean).join(' · ')]);
    if (en.heat != null) rows.push(['\u2668\uFE0F', 'Heat pump', en.heat ? 'running' : 'off']);
    if (h.bins != null) rows.push(['\u{1F5D1}\uFE0F', 'Bins', h.bins ? (h.bin_today ? 'collection today' : 'out for tomorrow') : 'in']);
    rows.push(['\u{1F6AA}', 'Front door', h.door ? 'open' : 'shut']);
    if (h.delivery) rows.push(['\u{1F4E6}', 'Delivery', 'on its way today']);
    if (h.lit != null) rows.push(['\u{1F4A1}', 'Lights', `${Math.round(h.lit * 100)}% on`]);
    const home = (live.people || []).filter((p) => p.home).map((p) => p.name);
    if ((live.people || []).length) rows.push(['\u{1F3E0}', 'Home', home.length ? home.join(', ') : 'nobody']);
    return `<div class="t">Your house</div>` + rows.map(([i, n, v]) => `<div class="r"><span class="i">${i}</span><span class="n">${esc(n)}</span><span class="v">${esc(v)}</span></div>`).join('');
  }
  function showBubble(el, e) {
    const b = el.querySelector('.nvbubble');
    if (!b) return;
    b.innerHTML = bubbleHTML(el._nvLive || {});
    b.hidden = false;
    const r = el.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    b.style.left = Math.max(8, Math.min(r.width - b.offsetWidth - 8, x - b.offsetWidth / 2)) + 'px';
    b.style.top = Math.max(8, y - b.offsetHeight - 14 < 8 ? y + 14 : y - b.offsetHeight - 14) + 'px';
    clearTimeout(el._nvBubbleT);
    el._nvBubbleT = setTimeout(() => hideBubble(el), 12000);
  }
  /* Beside the map, updated in place as it changes (the map isn't drawn again for it): your power
   * flowing (solar, battery, grid, car), someone at the door, and rain on its way. */
  function setNow(el, live) {
    const box = el.querySelector('.nvnow');
    if (!box) return;
    el._nvLive = live || {};
    const now = (live && live.now) || {}, pw = now.power || {};
    let html = '';
    if (now.rain) html += `<div class="nvchip wx">\u{1F327}\uFE0F ${now.rain.in_min ? `Rain in about ${now.rain.in_min} min` : 'Rain about now'}${now.rain.prob != null ? ` <span class="st">${now.rain.prob}%</span>` : ''}</div>`;
    if (now.doorbell) html += '<div class="nvchip wx ring">\u{1F514} Someone\'s at the door</div>';
    if (Object.keys(pw).length) html += flowSVG(pw);
    if (box._nvHTML !== html) { box._nvHTML = html; box.innerHTML = html; }
    const sky = el.querySelector('.nvsky');
    if (sky) sky.classList.toggle('soon', !!(now.rain && now.rain.in_min <= 60));
    if (!el.querySelector('.nvbubble[hidden]') && el.querySelector('.nvbubble')) el.querySelector('.nvbubble').innerHTML = bubbleHTML(el._nvLive);
  }
  // A small power flow: the sun, the battery, the grid and the car round your house, the dots
  // running the way the power goes
  function flowSVG(pw) {
    const node = (x, y, icon, v, label) => `<g><circle cx="${x}" cy="${y}" r="13" fill="rgba(255,255,255,.12)" stroke="rgba(255,255,255,.35)"/><text x="${x}" y="${y + 5}" font-size="14" text-anchor="middle">${icon}</text>`
      + `<text x="${x}" y="${y + (y > 62 ? 26 : -17)}" font-size="9.5" text-anchor="middle" fill="#fff">${label}</text></g>`;
    const kw = (v) => (v == null ? '—' : `${Math.abs(v) < 0.05 ? '0' : Math.abs(v).toFixed(1)} kW`);
    // (a line between a node and the house; dir 1: into the house, -1: out of it, 0: nothing)
    const link = (x, y, dir) => `<line x1="${x}" y1="${y}" x2="80" y2="62" stroke="rgba(255,255,255,.25)" stroke-width="2"/>`
      + (dir ? `<line x1="${x}" y1="${y}" x2="80" y2="62" stroke="#ffd54f" stroke-width="2.4" stroke-dasharray="3 6" stroke-linecap="round" class="nvflow${dir < 0 ? ' out' : ''}"/>` : '');
    const has = (k) => pw[k] !== undefined, on = (v) => v != null && Math.abs(v) >= 0.05;
    let s = '';
    if (has('solar')) s += link(28, 30, on(pw.solar) ? 1 : 0);
    if (has('grid')) s += link(132, 30, on(pw.grid) ? (pw.grid > 0 ? 1 : -1) : 0);
    if (has('battery') || has('soc')) s += link(28, 94, on(pw.battery) ? (pw.battery > 0 ? -1 : 1) : 0);
    if (has('car')) s += link(132, 94, on(pw.car) ? -1 : 0);
    s += '<circle cx="80" cy="62" r="15" fill="#2196f3" stroke="#fff" stroke-width="1.5"/><text x="80" y="67" font-size="15" text-anchor="middle">\u{1F3E0}</text>';
    if (has('solar')) s += node(28, 30, '\u2600\uFE0F', pw.solar, kw(pw.solar));
    if (has('grid')) s += node(132, 30, '\u26A1', pw.grid, kw(pw.grid));
    if (has('battery') || has('soc')) s += node(28, 94, '\u{1F50B}', pw.battery, [pw.soc != null ? `${pw.soc}%` : '', has('battery') ? kw(pw.battery) : ''].filter(Boolean).join(' '));
    if (has('car')) s += node(132, 94, '\u{1F697}', pw.car, kw(pw.car));
    return `<svg class="nvflowbox" viewBox="0 0 160 124" aria-label="Your power now">${s}</svg>`;
  }

  /* The map as a picture (the toolbar's camera): what's on the screen now, with the traffic and
   * the weather where they are, but not people's photos (another site's pictures can't go in a
   * saved one), as a PNG. */
  async function snapshot(el, name = 'neighbourhood') {
    const s = stageOf(el);
    if (!s || !s.cam) return false;
    const W = s.W, H = s.H, k = Math.min(3, Math.max(2, 1600 / W)), cam = {...s.cam}, vh = cam.w * H / W;
    const vb = `${cam.x - cam.w / 2} ${cam.y - vh / 2} ${cam.w} ${vh}`, w = Math.round(W * k), h = Math.round(H * k);
    const sky = el.querySelector('.nvsky'), cls = sky ? sky.className : '';
    const bg = /night/.test(cls) ? ['#050c20', '#17284d'] : /grey/.test(cls) ? ['#8f9eab', '#d6dcdf'] : /golden/.test(cls) ? ['#e9876a', '#fbe0b0'] : ['#78c3ec', '#dcf1f0'];
    const pictures = await Promise.all(s.svgs.map(async (L) => {
      const img = new Image();
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}" width="${w}" height="${h}">${L.innerHTML.replace(/<image\b[^>]*\/?>(<\/image>)?/g, '')}</svg>`);
      await img.decode();
      return img;
    }));
    const cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    const c = cv.getContext('2d'), fill = c.createLinearGradient(0, 0, 0, h);
    fill.addColorStop(0, bg[0]); fill.addColorStop(1, bg[1]);
    c.fillStyle = fill; c.fillRect(0, 0, w, h);
    const t = s.still ? 1.3 : s.clock, q = w / cam.w, view = [q, 0, 0, q, -(cam.x - cam.w / 2) * q, -(cam.y - vh / 2) * q];
    const still = (i) => { c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.drawImage(pictures[i], 0, 0, w, h); };
    const moving = (slot) => s.paintItems(c, s.inSight(slot, view, w, h, t), view, t, null);
    moving('under'); still(0); moving('mid'); still(1); moving('top');
    if (s.weather) { c.setTransform(k, 0, 0, k, 0, 0); s.paintWeather(c, s.weather, t); }
    still(2);
    const blob = await new Promise((res) => cv.toBlob(res, 'image/png'));
    if (!blob) return false;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${name}-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-')}.png`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    return true;
  }

  // Back to how it was: round your home, at the zoom chosen with + and −
  function recentre(el) {
    el._nvPan = null;
    el._nvZoom = null;
    el._nvFocus = null;
    const s = stageOf(el);
    if (s) { s.uzoom = zoomStep(0); s.aim(false, 160); }
  }
  // The zoom buttons: a step in or out from where it is now (kept on the device), without drawing again
  function zoomBy(el, delta) {
    const cur = el._nvZoom || zoomStep(0);
    let i = 0;
    for (let j = 0; j < ZOOMS.length; j++) if (Math.abs(ZOOMS[j] - cur) < Math.abs(ZOOMS[i] - cur)) i = j;
    if (delta > 0 && ZOOMS[i] <= cur + 0.01) i++;
    if (delta < 0 && ZOOMS[i] >= cur - 0.01) i--;
    i = Math.max(0, Math.min(ZOOMS.length - 1, i));
    try { localStorage.setItem(ZOOM_KEY, String(i)); } catch (e) { /* (not kept) */ }
    const s = stageOf(el);
    if (s) s.uzoom = ZOOMS[i];
    el._nvZoom = ZOOMS[i];
    if (i === 0) el._nvPan = null;
    fit(el, true);
  }

  /* Dragging and pinching the map (it glides on when it's let go), Ctrl + the scroll wheel (or a
   * trackpad's pinch) to zoom round the pointer (the add-on's page zooms with the wheel alone), and
   * the arrow keys, + and − and Home with it in focus. A drag isn't a tap: the click after it is
   * ignored. Left alone for IDLE_BACK_MS after moving it, it goes back round your home. */
  const IDLE_BACK_MS = 120000, DRAG_PX = 6;
  function gestures(el) {
    const pts = new Map(), st = () => stageOf(el);
    let g = null;
    const idle = () => {
      clearTimeout(el._nvIdle);
      el._nvIdle = setTimeout(() => { if (el._nvPan || el._nvZoom) recentre(el); }, IDLE_BACK_MS);
    };
    const local = (e) => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    // (one finger: a drag; two: a pinch round the point between them; each from where the map is now)
    const start = () => {
      const s = st(), [a, b] = [...pts.values()];
      if (!s || !s.cam || !a) { g = null; return; }
      const was = g && g.moved;
      g = b ? {pinch: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2} : {x: a[0], y: a[1]};
      g.from = {...s.cam}; g.moved = !!b || !!was; g.trail = [];
      if (s.vel || b) { s.vel = null; s.goal = {...s.cam}; }
    };
    el.addEventListener('pointerdown', (e) => {
      if ((e.pointerType === 'mouse' && e.button !== 0) || (e.target.closest && e.target.closest('button, .nvbubble')) || pts.size > 1) return;
      const s = st(), gliding = s && s.vel;
      pts.set(e.pointerId, local(e));
      start();
      // (a finger put down to stop it gliding isn't a tap)
      if (gliding) el._nvDragged = Date.now();
      if (pts.size > 1) for (const id of pts.keys()) try { el.setPointerCapture(id); } catch (err) { /* (gone) */ }
    });
    el.addEventListener('pointermove', (e) => {
      if (!g || !pts.has(e.pointerId)) return;
      pts.set(e.pointerId, local(e));
      const s = st(), [a, b] = [...pts.values()];
      if (!s) return;
      const x = b ? (a[0] + b[0]) / 2 : a[0], y = b ? (a[1] + b[1]) / 2 : a[1], tx = x - g.x, ty = y - g.y;
      if (!g.moved) {
        if (Math.hypot(tx, ty) <= DRAG_PX) return;
        g.moved = true; hideBubble(el); el.classList.add('nv-drag');
        // (from here, so it doesn't jump the first few pixels)
        g.x = x; g.y = y; g.from = {...s.cam};
        try { el.setPointerCapture(e.pointerId); } catch (err) { /* (gone) */ }
        return;
      }
      s.grab(g.from, g.pinch && b ? Math.hypot(a[0] - b[0], a[1] - b[1]) / g.pinch : 1, tx, ty, g.x, g.y);
      const now = performance.now();
      g.trail.push([now, x, y]);
      while (g.trail.length > 2 && now - g.trail[0][0] > 90) g.trail.shift();
    });
    const up = (e) => {
      if (!pts.has(e.pointerId)) return;
      pts.delete(e.pointerId);
      const s = st(), was = g;
      if (pts.size) { start(); return; }  // (one finger left after a pinch: a drag from there)
      g = null;
      el.classList.remove('nv-drag');
      if (!was || !was.moved || !s) return;
      s.hold = false; s.moved = performance.now();
      el._nvDragged = Date.now();
      idle();
      // (let go while it's moving: it glides on, slowing)
      const T = was.trail, p = T[0], q = T[T.length - 1];
      if (!s.still && !was.pinch && e.type === 'pointerup' && q && performance.now() - q[0] < 60 && q[0] - p[0] > 15) {
        const v = {x: (q[1] - p[1]) / (q[0] - p[0]), y: (q[2] - p[2]) / (q[0] - p[0])};
        if (Math.hypot(v.x, v.y) > 0.15) s.vel = v;
      }
      s.wake();
    };
    el.addEventListener('pointerup', up);
    el.addEventListener('pointercancel', up);
    // (a drag or pinch isn't a tap: the click that follows it does nothing)
    el.addEventListener('click', (e) => {
      if (Date.now() - (el._nvDragged || 0) < 400) { e.stopImmediatePropagation(); e.preventDefault(); }
    }, true);
    const zoomAt = (s, k, x, y) => { hideBubble(el); s.grab(s.goal, k, 0, 0, x, y, 70); idle(); };
    el.addEventListener('wheel', (e) => {
      const s = st();
      if ((!e.ctrlKey && !el._nvWheel) || !s || !s.goal) return;
      e.preventDefault();
      const [x, y] = local(e), d = e.deltaY * (e.deltaMode === 1 ? 20 : 1);
      zoomAt(s, Math.exp(-clamp(d, -60, 60) * (e.ctrlKey ? 0.01 : 0.004)), x, y);
    }, {passive: false});
    el.addEventListener('keydown', (e) => {
      const s = st(), way = {ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1]}[e.key];
      if (!s || !s.goal || e.target !== el || e.ctrlKey || e.metaKey || e.altKey) return;
      if (way) s.grab(s.goal, 1, way[0] * s.W * 0.15, way[1] * s.H * 0.15, 0, 0, 110);
      else if (e.key === '+' || e.key === '=') zoomBy(el, 1); else if (e.key === '-') zoomBy(el, -1);
      else if (e.key === 'Home' || e.key === 'Escape') recentre(el); else return;
      e.preventDefault(); idle();
    });
  }

  function personColour(key) {
    return pick(['#e53935', '#8e24aa', '#3949ab', '#00897b', '#f4511e', '#6d4c41', '#c2185b', '#2e7d32'], rnd(String(key).length, String(key).charCodeAt(0) + String(key).charCodeAt(String(key).length - 1), 50));
  }

  // The weather over the map (rain, snow, fog, cloud shadows, a flash of lightning): HTML layers
  // over the drawing, the same whatever the zoom
  const WEATHER = {
    'sunny': ['☀', 'Sunny'], 'clear-night': ['☾', 'Clear'], 'partlycloudy': ['⛅', 'Partly cloudy'], 'cloudy': ['☁', 'Cloudy'],
    'fog': ['🌫', 'Fog'], 'rainy': ['🌧', 'Rain'], 'pouring': ['🌧', 'Heavy rain'], 'snowy': ['❄', 'Snow'], 'snowy-rainy': ['🌨', 'Sleet'],
    'hail': ['🌨', 'Hail'], 'lightning': ['⚡', 'Thunder'], 'lightning-rainy': ['⛈', 'Thunderstorms'], 'windy': ['💨', 'Windy'],
    'windy-variant': ['💨', 'Windy'], 'exceptional': ['⚠', 'Severe weather'],
  };
  // puffy clouds drifting behind the maps: each a few soft circles
  const CLOUDS = [[6, 72], [17, 24], [29, 58], [41, 14], [53, 84], [64, 36], [77, 66], [89, 18]].map(([x, y], i) =>
    [[0, 6, 26], [26, -8, 34], [56, 0, 28], [80, 8, 20], [38, 12, 26]].map(([dx, dy, r]) => {
      const k = 0.75 + (i % 3) * 0.2;
      return `radial-gradient(circle ${Math.round(r * k)}px at calc(${x}% + ${Math.round(dx * k)}px) calc(${y}% + ${Math.round(dy * k)}px),rgba(255,255,255,.88) 0 70%,rgba(255,255,255,0) 100%)`;
    }).join(',')).join(',');
  // A slower device by what it says (4 cores or fewer, or 2 GB or less): drawn with fewer falling
  // leaves, splashes and people, and a level down to start with (see LEVELS), whatever it then
  // manages. The card's option effects: lite / full says which instead (LITE_SET: true / false).
  const SLOW = (navigator.hardwareConcurrency || 8) <= 4 || (navigator.deviceMemory || 8) <= 2;
  let LITE = SLOW, LITE_SET = null;
  const FX_CSS = `
    .nvmap{overflow:hidden;-webkit-tap-highlight-color:transparent;-webkit-user-select:none;user-select:none}
    .nvmap:focus{outline:none}.nvmap:focus-visible{outline:2px solid #2196f3;outline-offset:-2px}
    .nvbehind,.nvroots,.nvstage,.nvover{position:absolute;inset:0;overflow:hidden}
    .nvbehind,.nvover{pointer-events:none}
    .nvlayer{position:absolute;display:block}
    .nvslide{position:absolute;left:-30%;top:-30%;width:160%;height:160%;will-change:transform;transform-origin:50% 50%}
    .nvlayer{left:0;top:0;width:100%;height:100%}
    .nvslide.up,.nvl2,.nvc{pointer-events:none}
    .nvpick .nvl1{pointer-events:auto}
    .nvc{position:absolute;left:0;top:0;width:100%;height:100%}
    .nvout{pointer-events:none;animation:nvout .4s ease-out forwards}
    @keyframes nvout{to{opacity:0}}
    .nvfx{position:absolute;inset:0;pointer-events:none;overflow:hidden}
    .nv-fog{background:linear-gradient(180deg,rgba(235,240,245,.55),rgba(235,240,245,.25) 60%,rgba(235,240,245,.45));animation:nvfog 12s ease-in-out infinite alternate}
    @keyframes nvfog{to{opacity:.6}}
    .nv-cloud{position:absolute;top:0;bottom:0;left:0;width:200%;will-change:transform;animation:nvcloud 70s linear infinite;background-repeat:repeat-x;background-size:50% 100%;
      background-image:radial-gradient(ellipse 22% 14% at 20% 30%,rgba(20,30,50,.20),transparent 70%),radial-gradient(ellipse 26% 16% at 70% 60%,rgba(20,30,50,.18),transparent 70%),radial-gradient(ellipse 18% 12% at 45% 85%,rgba(20,30,50,.16),transparent 70%)}
    .nv-cloud.light{opacity:.55}
    @keyframes nvcloud{from{transform:translate3d(0,0,0)}to{transform:translate3d(-50%,0,0)}}
    .nv-grey{background:rgba(70,80,95,.16)}
    .nv-sun{background:radial-gradient(ellipse at 15% 0%,rgba(255,220,130,.22),transparent 60%)}
    .nv-flash{background:#fff;opacity:0;animation:nvflash 7s infinite}
    @keyframes nvflash{0%,90%,94%,100%{opacity:0}91%{opacity:.55}92.5%{opacity:.1}93%{opacity:.45}}
    .nvchips{position:absolute;right:10px;top:10px;display:flex;flex-direction:column;align-items:flex-end;gap:6px;pointer-events:none;font:13px/1.2 sans-serif}
    .nvchip{display:flex;align-items:center;gap:6px;padding:4px 10px 4px 4px;border-radius:999px;background:rgba(18,22,30,.78);color:#fff;box-shadow:0 1px 4px rgba(0,0,0,.35)}
    .nvchip.wx{padding:5px 12px;font-size:14px}
    .nvchip .av{width:22px;height:22px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;background-size:cover;background-position:center}
    .nvchip.away{opacity:.72}
    .nvchip .st{color:rgba(255,255,255,.7)}
    .nvsky{position:absolute;inset:0;overflow:hidden;pointer-events:none;background:linear-gradient(180deg,#78c3ec 0%,#acdcf3 50%,#dcf1f0 100%)}
    .nvsky.grey{background:linear-gradient(180deg,#8f9eab 0%,#b8c2ca 55%,#d6dcdf 100%)}
    .nvsky.golden{background:linear-gradient(180deg,#e9876a 0%,#f6b77e 40%,#fbe0b0 75%,#cfe0ea 100%)}
    .nv-golden{background:linear-gradient(200deg,rgba(255,150,70,.42),rgba(255,190,120,.22) 55%,rgba(170,110,190,.22));mix-blend-mode:multiply}
    .nvsky.night{background:linear-gradient(180deg,#050c20 0%,#0c1a3b 55%,#17284d 100%)}
    .nvsky .cl{position:absolute;top:0;bottom:0;left:-100%;width:300%;animation:nvdrift 160s linear infinite;background-image:${CLOUDS}}
    .nvsky .cl.b{animation-duration:90s;opacity:.55;transform:scale(1.3);top:10%}
    .nvsky.grey .cl{opacity:.6}
    .nvsky.night .cl{opacity:.06}
    .nvsky .st{position:absolute;inset:0;display:none;background-image:radial-gradient(circle,#fff 0 1px,transparent 1.5px),radial-gradient(circle,rgba(255,255,255,.7) 0 .8px,transparent 1.3px),radial-gradient(circle,rgba(200,220,255,.8) 0 1.2px,transparent 1.8px);
      background-size:137px 129px,83px 97px,211px 173px;background-position:0 0,40px 61px,90px 20px;animation:nvtwinkle 5s ease-in-out infinite alternate}
    .nvsky.night .st{display:block}
    @keyframes nvdrift{from{transform:translateX(0)}to{transform:translateX(33.3%)}}
    @keyframes nvtwinkle{from{opacity:.55}to{opacity:1}}
    .nv-paused *{animation-play-state:paused!important}
    .nvmoon{position:absolute;left:9%;top:7%;width:46px;height:46px}
    .nvbow{position:absolute;inset:0;pointer-events:none;background:radial-gradient(circle at 78% 105%,transparent 55%,rgba(255,0,0,.13) 57%,rgba(255,165,0,.13) 59%,rgba(255,255,0,.13) 61%,rgba(0,200,0,.12) 63%,rgba(0,120,255,.12) 65%,rgba(120,0,200,.1) 67%,transparent 69%)}
    .nvvig{position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse 75% 70% at 50% 48%,transparent 60%,rgba(8,16,36,.26) 100%)}
    .nvcredit{position:absolute;left:10px;bottom:6px;font:11px/1.2 sans-serif;color:rgba(20,40,60,.6);pointer-events:none}
    .nvcredit.dark{color:rgba(255,255,255,.55)}
    .nvback{position:absolute;left:10px;bottom:26px;width:38px;height:38px;border-radius:50%;border:1px solid rgba(255,255,255,.18);cursor:pointer;
      background:rgba(18,22,30,.82);color:#fff;font-size:20px;line-height:1;box-shadow:0 2px 8px rgba(0,0,0,.4);padding:0}
    .nvback:hover{background:rgba(40,46,58,.9)}
    .nvback[hidden]{display:none}
    .nvnow{position:absolute;left:10px;bottom:72px;display:flex;flex-direction:column;align-items:flex-start;gap:6px;pointer-events:none;font:13px/1.2 sans-serif}
    .nvflowbox{width:150px;height:116px;border-radius:14px;background:rgba(18,22,30,.72);box-shadow:0 1px 4px rgba(0,0,0,.35)}
    .nvflow{animation:nvflow 1s linear infinite}.nvflow.out{animation-direction:reverse}
    @keyframes nvflow{from{stroke-dashoffset:9}to{stroke-dashoffset:0}}
    .nvchip.ring{background:#e65100;animation:nvring 1.2s ease-in-out infinite}
    @keyframes nvring{50%{transform:scale(1.06)}}
    .nvsky.soon::after{content:'';position:absolute;inset:0;background:rgba(40,55,75,.22)}
    .nvbubble{position:absolute;z-index:5;min-width:190px;max-width:260px;padding:10px 12px;border-radius:12px;background:rgba(18,22,30,.92);color:#fff;
      font:13px/1.35 sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.45)}
    .nvbubble[hidden]{display:none}
    .nvbubble .t{font-weight:700;margin-bottom:4px}
    .nvbubble .r{display:flex;gap:8px;align-items:baseline}.nvbubble .i{width:18px}.nvbubble .n{opacity:.7;flex:1}.nvbubble .v{font-weight:600;text-align:right}
    /* a small box (a phone, a small card), and a big one (a wall screen, a television) */
    .nv-small .nvchips{right:8px;top:8px;gap:4px;font-size:12px}.nv-small .nvchip{padding:3px 8px 3px 3px}.nv-small .nvchip.wx{padding:4px 10px;font-size:12.5px}
    .nv-small .nvflowbox{width:120px;height:93px}.nv-small .nvbubble{max-width:min(260px,calc(100% - 16px))}
    .nv-short .nvchips{flex-direction:row;flex-wrap:wrap;justify-content:flex-end;left:35%}
    .nv-short .nvnow{bottom:64px}.nv-short .nvflowbox{width:104px;height:80px}
    /* (the credit and what's above it clear of the buttons across the bottom) */
    .nv-narrow .nvcredit{bottom:64px}.nv-narrow .nvback{bottom:82px}.nv-narrow .nvnow{bottom:136px}.nv-narrow.nv-short .nvchips{left:25%}
    .nv-big .nvchips,.nv-big .nvnow,.nv-big .nvbubble{font-size:17px}.nv-big .nvchip.wx{font-size:19px;padding:8px 16px}
    .nv-big .nvchip .av{width:30px;height:30px;font-size:14px}.nv-big .nvflowbox{width:210px;height:163px}.nv-big .nvbubble{max-width:340px}
    @media (pointer:coarse){.nvback{width:46px;height:46px;font-size:23px}}
    /* a device that's struggling: no drifting clouds, and a plain tint for the golden light */
    .nv-plain .nvsky .cl{animation:none}.nv-plain .nvsky .cl.b,.nv-plain .nv-cloud{display:none}.nv-plain .nvsky .st{animation:none}
    .nv-plain .nv-golden{mix-blend-mode:normal;opacity:.35!important}
    .nv-still .nvfx,.nv-still .nvfx *,.nv-still .nvsky *,.nv-still .nvflow,.nv-still .nvchip,.nv-still .nvout{animation:none!important}`;

  function overlays(live, note) {
    const w = (live && live.weather) || null, st = w && w.state;
    let fx = '';
    const cloud = (light) => `<div class="nvfx"><div class="nv-cloud${light ? ' light' : ''}"></div></div>`;
    // (the rain and snow themselves are drawn on the canvas over the map: Stage.paintWeather)
    if (RAINS[st]) fx += `<div class="nvfx nv-grey"></div>${LITE ? '' : cloud()}`;
    if (st === 'fog') fx += '<div class="nvfx nv-fog"></div>';
    if (st === 'cloudy') fx += '<div class="nvfx nv-grey"></div>' + cloud();
    if (st === 'partlycloudy') fx += cloud(true);
    if (st === 'sunny' && !(live && live.night)) fx += '<div class="nvfx nv-sun"></div>';
    if (['lightning', 'lightning-rainy'].includes(st)) fx += '<div class="nvfx nv-flash"></div>';
    let chips = note ? `<div class="nvchip wx">${note}</div>` : '';
    if (w && st && st !== 'unavailable' && st !== 'unknown') {
      const [icon, text] = WEATHER[st] || ['', st];
      const t = w.temperature != null && w.temperature !== '' ? ` ${Math.round(Number(w.temperature))}${esc(w.unit || '°C')}` : '';
      chips += `<div class="nvchip wx" title="${esc(text)}">${icon} ${esc(text)}${t}</div>`;
    }
    for (const p of (live && live.people) || []) {
      const col = personColour(p.entity_id || p.name);
      const where = p.home ? 'Home' : !p.state || p.state === 'not_home' ? 'Away' : p.state === 'unknown' || p.state === 'unavailable' ? '—' : p.state;
      chips += `<div class="nvchip${p.home ? '' : ' away'}"><span class="av" style="background-color:${col}${p.picture ? `;background-image:url('${esc(p.picture)}')` : ''}">${p.picture ? '' : esc(p.initials || '?')}</span>${esc(p.name)} <span class="st">${esc(where)}</span></div>`;
    }
    return `${fx}${chips ? `<div class="nvchips">${chips}</div>` : ''}`;
  }

  function render(el, scene, opts) {
    opts = opts || {};
    const live = opts.live || {}, st = (live.weather || {}).state || '';
    const turn = `${opts.rot || 0}|${scene.lat},${scene.lon}`, turned = el._nvTurn !== undefined && el._nvTurn !== turn;
    const d = draw(scene, opts);
    // (the first time, or after it's been emptied: what stays put between drawings)
    if (!el.querySelector('.nvroots')) {
      el.innerHTML = `<style>${FX_CSS}</style><div class="nvbehind"></div><div class="nvroots"></div><div class="nvover"></div>`
        // (OpenStreetMap's credit, as its licence asks: in a corner of the box, whatever the zoom)
        + '<div class="nvcredit">\u00a9 OpenStreetMap contributors</div>'
        + '<button class="nvback" hidden title="Back to your home" aria-label="Back to your home">\u2316</button>'
        + '<div class="nvnow"></div><div class="nvbubble" hidden></div>';
      el.querySelector('.nvback').addEventListener('click', (e) => { e.stopPropagation(); recentre(el); });
      el.classList.add('nvmap');
      if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    }
    // (only what's changed is put in again, so the clouds drift on and the chips don't flicker)
    const put = (sel, html) => { const q = el.querySelector(sel); if (q._nvHTML !== html) { q._nvHTML = html; q.innerHTML = html; } };
    // (behind it: the sky, by day or night, greyer when it's wet; over it: a soft vignette)
    const grey = /rain|pour|cloudy$|fog|snow|hail|lightning/.test(st) && st !== 'partlycloudy';
    // (near sunrise and sunset, by the real sun: a golden light)
    const golden = !live.night && live.sun && live.sun.el != null && live.sun.el < 10 && live.sun.el > -4 && !grey;
    const sky = live.night ? 'night' : grey ? 'grey' : golden ? 'golden' : '';
    const glow = golden ? `<div class="nvfx nv-golden" style="opacity:${Math.max(0.25, Math.min(1, 1 - live.sun.el / 10)).toFixed(2)}"></div>` : '';
    // (a rainbow when the sun comes out after rain, for up to 45 minutes)
    const when = opts.date ? new Date(opts.date) : new Date();
    if (/rain|pour|lightning|hail/.test(st)) LAST_WET = when.getTime();
    const bow = !live.night && /sunny|partlycloudy|clear/.test(st) && (opts.rainbow || (LAST_WET && when.getTime() - LAST_WET < 45 * 60000)) ? '<div class="nvbow"></div>' : '';
    put('.nvbehind', `<div class="nvsky ${sky}"><div class="st"></div>${live.night && !grey ? moon(when) : ''}<div class="cl b"></div><div class="cl"></div></div>` + bow);
    const b = occasion(when, opts.occasions).birthday;  // (a birthday today: a chip saying so)
    put('.nvover', glow + '<div class="nvvig"></div>' + overlays(live, b ? '\u{1F382} Happy birthday' + (b.filter(Boolean).length ? ', ' + esc(b.filter(Boolean).join(' & ')) : '') + '!' : ''));
    el.querySelector('.nvcredit').classList.toggle('dark', !!live.night);

    // (turned, or another map: dragged from where it was no longer means anything)
    if (turned) { el._nvPan = null; hideBubble(el); }
    el._nvTurn = turn;
    el._nvWheel = !!opts.wheel;
    el._nvPick = !!opts.pick;
    const s = el._nvStage || (el._nvStage = new Stage(el));
    if (s.lite !== LITE_SET) { s.lite = LITE_SET; s.auto = LITE_SET !== false; s.floor = LITE_SET ? 1 : 0; s.setLevel(LITE_SET === false ? 0 : LITE ? 1 : 0); }
    s.show(d, {pick: opts.pick, zoom: opts.zoom, motion: opts.motion, fade: true, weather: RAINS[st] || SNOWS[st] ? {rain: RAINS[st], snow: SNOWS[st]} : null});
    s.aim(true);
    s.draw(performance.now());
    if (opts.gestures !== false) {
      if (!el._nvGest) {
        el._nvGest = true; gestures(el);
        if (!el.hasAttribute('tabindex')) el.tabIndex = 0;
      }
      el.style.touchAction = opts.touch || 'none';
    }
    el._nvLive = live;
    setNow(el, live);
    if (!el._nvTap) {
      // tap your house: what's happening there, in a bubble by it
      el._nvTap = (e) => {
        if (Date.now() - (el._nvDragged || 0) < 400 || (e.target.closest && e.target.closest('button, .nvbubble'))) return;
        if (homeHit(el, e)) { e.stopPropagation(); showBubble(el, e); } else hideBubble(el);
      };
      el.addEventListener('click', el._nvTap);
      // tap another place's map to zoom round it; tap yours to come back
      el.addEventListener('click', (e) => {
        const g = e.target.closest && e.target.closest('.nvisl');
        if (!g || el._nvPick || (el._nvFocus || '') === (g.dataset.k || '')) return;
        el._nvFocus = g.dataset.k || null; el._nvPan = null;
        fit(el, true);
      });
    }
  }

  // The moon at night, in its phase (from the date: a new moon on 6 January 2000, every 29.53 days)
  let LAST_WET = 0;
  function moonPhase(d) {
    const p = ((d.getTime() / 86400000 - 10962.76) / 29.530588853) % 1;
    return p < 0 ? p + 1 : p;
  }
  function moon(d) {
    const p = moonPhase(d), r = 20, k = Math.cos(2 * Math.PI * p);
    if (p < 0.03 || p > 0.97) return '';
    // (the dark side: the half away from the sun, then the terminator back as an ellipse)
    const dark = `M0 ${-r}A${r} ${r} 0 0 0 0 ${r}A${f(Math.abs(k) * r)} ${r} 0 0 ${k > 0 ? 0 : 1} 0 ${-r}Z`;
    return `<svg class="nvmoon" viewBox="-24 -24 48 48" aria-hidden="true"><circle r="${r + 3}" fill="rgba(255,250,220,.12)"/><circle r="${r}" fill="#f3efd6"/>`
      + `<circle cx="-6" cy="-5" r="4" fill="#e2dcbf"/><circle cx="7" cy="6" r="3" fill="#e2dcbf"/><circle cx="3" cy="-9" r="2" fill="#e2dcbf"/>`
      + `<path d="${dark}" fill="#0c1a3b" opacity=".92"${p > 0.5 ? ' transform="scale(-1 1)"' : ''}/></svg>`;
  }

  // Zoom (the + and − buttons): steps in from the whole square, remembered on each device
  // (starting at 2.6×: your street and the ones round it, as close as in a game; − shows the whole square)
  const ZOOMS = [1, 1.6, 2.6, 4, 6, 9];
  const ZOOM_DEFAULT = 2;
  const ZOOM_KEY = 'neighbourhood-view-zoom2';
  function zoomStep(delta) {
    let i = ZOOM_DEFAULT;
    try { const v = localStorage.getItem(ZOOM_KEY); if (v !== null && v !== '') i = Number(v) || 0; } catch (e) { /* (not kept) */ }
    if (delta) {
      i = Math.max(0, Math.min(ZOOMS.length - 1, i + delta));
      try { localStorage.setItem(ZOOM_KEY, String(i)); } catch (e) { /* (not kept) */ }
    }
    return ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, i))];
  }

  /* What's happening now, from Home Assistant's states (the card; the add-on's page gets the same
   * from the add-on, src/live.py): ents = {weather, people: [...], sun}. */
  function liveFrom(states, ents) {
    if (!ents) return null;
    const sun = states[ents.sun || 'sun.sun'];
    const out = {night: sun ? sun.state === 'below_horizon' : null, weather: null, people: []};
    if (ents.weather) {
      const st = states[ents.weather] || {}, a = st.attributes || {};
      out.weather = {entity: ents.weather, state: st.state, temperature: a.temperature, unit: a.temperature_unit || '°C'};
    }
    for (const e of ents.people || []) {
      const st = states[e] || {}, a = st.attributes || {};
      const name = a.friendly_name || e.split('.').pop().replace(/_/g, ' ');
      const initials = (name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('') || '?').toUpperCase();
      out.people.push({entity_id: e, name, initials, picture: a.entity_picture || null, state: st.state, home: st.state === 'home',
        lat: a.latitude ?? null, lon: a.longitude ?? null});
    }
    // the sun's place (rounded, so the map's only drawn again every few minutes), and your house's energy
    const sa = (sun && sun.attributes) || {};
    out.sun = sa.azimuth != null && sa.elevation != null ? sunSteps(Number(sa.azimuth), Number(sa.elevation)) : null;
    const en = ents.energy || {};
    out.energy = {solar: en.solar ? active(states[en.solar]) : null, car: !!en.car, charging: en.car ? active(states[en.car]) : false,
      heat: en.heat ? active(states[en.heat]) : null};
    const ho = ents.house || {}, open = (e) => ['on', 'open', 'opening', 'unlocked', 'unlocking', 'true'].includes(String((states[e] || {}).state || '').toLowerCase());
    const bi = ho.bins ? bins(states[ho.bins]) : null;
    out.house = {bins: bi ? bi.out : null, bin_today: !!(bi && bi.today), bin_kinds: bi ? bi.kinds : [], door: ho.door ? open(ho.door) : false, garage: ho.garage ? open(ho.garage) : null, lights: ho.lights ? open(ho.lights) : false,
      delivery: ho.delivery ? delivering(states[ho.delivery]) : false};
    if (ho.car_tracker && en.car) out.energy.car = ['home', 'on', 'true'].includes(String((states[ho.car_tracker] || {}).state || '').toLowerCase());
    const rooms = ents.rooms || [];
    if (rooms.length) out.house.lit = Math.round(rooms.filter((e) => open(e)).length / rooms.length * 4) / 4;
    // (what's happening now: beside the map, updated without drawing it again: setNow())
    const pw = ents.power || {}, power = {};
    for (const k of ['solar', 'battery', 'grid', 'car']) if (pw[k]) power[k] = kwOf(states[pw[k]]);
    if (pw.soc) { const v = Number((states[pw.soc] || {}).state); power.soc = Number.isFinite(v) && (states[pw.soc] || {}).state !== '' ? Math.round(v) : null; }
    out.now = {power: Object.keys(power).length ? power : null, doorbell: ho.doorbell ? ringing(states[ho.doorbell], Date.now() / 1000) : false, rain: null};
    return out;
  }

  // A power sensor in kW, to 0.1 (as src/live.py _kw)
  function kwOf(st) {
    if (!st || st.state == null || st.state === '') return null;
    const v = Number(st.state);
    if (!Number.isFinite(v)) return null;
    const u = String((st.attributes || {}).unit_of_measurement || 'kW').trim().toLowerCase();
    return Math.round((u === 'w' ? v / 1000 : u === 'mw' ? v * 1000 : v) * 10) / 10 + 0;
  }
  // The doorbell rang in the last 90 s (as src/live.py ringing)
  function ringing(st, now) {
    if (!st) return false;
    const s2 = String(st.state || '');
    if (s2 === 'on' || s2 === 'true') return true;
    const t = Date.parse(s2) / 1000;
    return Number.isFinite(t) && now - t >= 0 && now - t < 90;
  }
  // A delivery on its way today (as src/live.py delivering)
  function delivering(st) {
    if (!st) return false;
    const s2 = String(st.state || '').trim().toLowerCase(), v = Number(s2);
    if (s2 !== '' && Number.isFinite(v)) return v > 0;
    return ['on', 'true', 'yes'].includes(s2) || ['out for delivery', 'arriving', 'on its way', 'today'].some((w) => s2.includes(w));
  }
  // Rain in the next few hours from an hourly forecast (as src/live.py rain_soon): {in_min, prob} or null
  function rainSoon(fc, now, withinH = 3) {
    for (const f of fc || []) {
      const t = Date.parse(f.datetime) / 1000;
      if (!Number.isFinite(t) || t + 3600 < now || t > now + withinH * 3600) continue;
      const prob = f.precipitation_probability;
      if (['rainy', 'pouring', 'lightning-rainy', 'snowy-rainy', 'hail'].includes(String(f.condition || '')) || (prob != null && prob >= 60) || (f.precipitation || 0) >= 0.3) {
        return {in_min: Math.max(0, Math.round((t - now) / 600) * 10), prob: prob ?? null};
      }
    }
    return null;
  }
  // What draws the map again: everything that's happening but what's shown beside it (now)
  const drawKey = (live) => JSON.stringify(live ? {...live, now: undefined} : {});

  // Whether it's bin day (the same as src/live.py bin_day()): today, or tomorrow from 6pm
  // A bin collection sensor's or calendar's say (the same as src/live.py bins()): {out (from 6pm
  // the day before until 7pm on the day), today (collection day: the lorry's about), kinds}
  const BIN_WORDS = {recycling: ['recycl', 'blue', 'paper', 'card', 'plastic', 'tins', 'cans', 'mixed dry'], garden: ['garden', 'green waste', 'green bin', 'brown bin', 'compost'],
    food: ['food', 'caddy'], glass: ['glass', 'bottle'], general: ['general', 'rubbish', 'refuse', 'residual', 'landfill', 'black', 'grey', 'household']};
  function binWhen(text, now) {
    const s = String(text || '').trim().toLowerCase();
    if (!s) return null;
    if (['on', 'true'].includes(s) || s.includes('today')) return 0;
    if (s.includes('tomorrow')) return 1;
    let m = s.match(/\bin (\d+) days?\b|^(\d+)(?:\.0+)?$/);
    if (m) return Number(m[1] || m[2]);
    m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) return Math.round((new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000);
    return null;
  }
  function bins(st, now = new Date()) {
    const out = {out: false, today: false, kinds: []};
    if (!st) return out;
    const a = st.attributes || {};
    let days = null;
    for (const v of [st.state, a.start_time, a.daysTo]) { days = binWhen(v == null ? '' : v, now); if (days !== null) break; }
    if (days === 0 && now.getHours() < 19) { out.out = true; out.today = true; } else if (days === 1 && now.getHours() >= 18) out.out = true;
    const words = [a.message, a.description, st.state, a.types, a.friendly_name].filter(Boolean).map(String).join(' ').toLowerCase();
    out.kinds = Object.keys(BIN_WORDS).filter((k) => BIN_WORDS[k].some((w) => words.includes(w)));
    return out;
  }
  const binDay = (st, now) => bins(st, now).out;

  /* live, steadied against what was last drawn (prev): a phone's location wanders by a few metres
   * every few seconds, and each change would draw the whole map again (clouds and traffic starting
   * over), so someone who's moved less than STEADY_M keeps the place they were drawn at. */
  const STEADY_M = 40, SETTLE_MS = 60000, SEEN = {};
  function steady(live, prev) {
    if (!live) return live;
    // (the temperature to the degree it's shown at; your solar, car and heat pump changed only once
    // they've said so for a minute, so a power hovering near the line doesn't draw it all again)
    if (live.weather && live.weather.temperature != null && !Number.isNaN(Number(live.weather.temperature))) live = {...live, weather: {...live.weather, temperature: Math.round(Number(live.weather.temperature))}};
    if (prev && prev.energy && live.energy) {
      const e = {...live.energy}, now = Date.now();
      for (const k of ['solar', 'charging', 'heat']) {
        if (e[k] === prev.energy[k]) { delete SEEN[k]; continue; }
        if (!SEEN[k] || SEEN[k][0] !== e[k]) SEEN[k] = [e[k], now];
        if (now - SEEN[k][1] < SETTLE_MS) e[k] = prev.energy[k];
      }
      live = {...live, energy: e};
    }
    if (!prev || !live.people) return live;
    const was = new Map((prev.people || []).map((p) => [p.entity_id, p]));
    return {...live, people: live.people.map((p) => {
      const o = was.get(p.entity_id);
      if (!o || p.lat == null || o.lat == null || p.state !== o.state) return p;
      const dy = (p.lat - o.lat) * 111320, dx = (p.lon - o.lon) * 111320 * Math.cos(p.lat * Math.PI / 180);
      return Math.hypot(dx, dy) < STEADY_M ? {...p, lat: o.lat, lon: o.lon} : p;
    })};
  }

  /* The sun's place in the steps the map's drawn again at (the same as src/live.py sun_steps()): by
   * the degree while it's low (the golden light), once while the shadows are at their longest (up to
   * 17°: capped), every 5° to 30° and every 10° above; its direction every 5° while low, else 10°. */
  function sunSteps(az, el) {
    const r = (v) => Math.floor(v + 0.5);
    const e = el < 9.5 ? r(el) : el < 17 ? 12 : el < 30 ? Math.max(20, r(el / 5) * 5) : r(el / 10) * 10, step = e < 17 ? 5 : 10;
    return {az: r(az / step) * step, el: e};
  }

  // Whether an energy entity says it's going (the same as src/live.py active())
  const ON_WORDS = ['on', 'charging', 'heating', 'heat', 'cooling', 'cool', 'running', 'true', 'active', 'producing', 'heat_pump', 'eco', 'performance'];
  function active(st) {
    if (!st) return false;
    const a = st.attributes || {};
    if (a.hvac_action != null) return ['heating', 'cooling', 'defrosting', 'preheating'].includes(String(a.hvac_action).toLowerCase());
    const s = String(st.state || '').toLowerCase();
    if (ON_WORDS.includes(s)) return true;
    const v = Number(s);
    if (s === '' || Number.isNaN(v)) return false;
    return v > (['kw', 'kwh'].includes(String(a.unit_of_measurement || '').toLowerCase()) ? 0.02 : 20);
  }

  window.NeighbourhoodView = {draw, render, fit, zoom: zoomStep, liveFrom, occasion, autoRange, steady, binDay, bins, moonPhase, sunSteps, zoomBy, recentre, setNow, drawKey, snapshot, rainSoon, getRot: () => getRot(), setRot: (r) => setRot(r), version: VERSION};

  // ---------- the dashboard card ----------
  if (!window.customElements || customElements.get('neighbourhood-view-card')) return;

  // (turned in eighths, 45° each; kept as before 0.23.0 in quarters, under the old name: turned to eighths)
  const ROT_KEY = 'neighbourhood-view-rot8', OLD_ROT_KEY = 'neighbourhood-view-rot';
  const getRot = () => {
    try {
      const v = localStorage.getItem(ROT_KEY);
      if (v != null) return (Number(v) || 0) % 8;
      return ((Number(localStorage.getItem(OLD_ROT_KEY)) || 0) * 2) % 8;
    } catch (e) { return 0; }
  };
  const setRot = (r) => { try { localStorage.setItem(ROT_KEY, String(r)); } catch (e) { /* (not kept) */ } };

  /* The map as a screensaver (the add-on's Settings › Screensaver, for every screen): tapping it
   * goes to another dashboard, and any screen left alone on another dashboard comes back to it.
   * This file's loaded on every dashboard (it's one of your dashboards' resources), so the watcher
   * below runs wherever the screen is. The settings are on the add-on's status sensor
   * (screensaver: {tap, idle, map}). Anything done on the screen (a touch, a tap, a scroll, a key,
   * the mouse) starts the wait again; a dialog left open goes too, after the wait. */
  const STATUS = 'sensor.neighbourhood_view_status';
  function haNow() { const ha = document.querySelector('home-assistant'); return ha && ha.hass; }
  function saverOf(hass) {
    const st = hass && hass.states && hass.states[STATUS];
    return (st && st.attributes && st.attributes.screensaver) || null;
  }
  function navigate(path) {
    history.pushState(null, '', path);
    window.dispatchEvent(new CustomEvent('location-changed', {detail: {replace: false}}));
  }
  if (!window.__neighbourhoodViewIdle) {
    window.__neighbourhoodViewIdle = true;
    let last = Date.now();
    const poke = () => { last = Date.now(); };
    for (const ev of ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart', 'scroll']) window.addEventListener(ev, poke, {capture: true, passive: true});
    setInterval(() => {
      const s = saverOf(haNow());
      if (!s || !s.idle || !s.map) { last = Date.now(); return; }
      const here = location.pathname.replace(/\/$/, ''), map = String(s.map).replace(/\/$/, '');
      // (not on the map itself, editing a dashboard, Home Assistant's settings, or an add-on's page)
      if (here === map || /[?&]edit=1/.test(location.search)
        || /^\/(config|developer-tools|hassio|profile|history|logbook|media-browser|api)(\/|$)/.test(here) || /_neighbourhood_view$|ingress/.test(here)) { last = Date.now(); return; }
      if (Date.now() - last > s.idle * 1000) { last = Date.now(); navigate(s.map); }
    }, 5000);
  }

  class NeighbourhoodViewCard extends HTMLElement {
    setConfig(config) {
      this._config = {...(config || {})};
      if (this._root) this._size();
    }

    static getStubConfig() { return {}; }

    getCardSize() { return 10; }

    getGridOptions() { return {columns: 'full', rows: 8, min_rows: 4}; }

    set isPanel(v) { this._panel = !!v; if (this._root) this._size(); }

    set hass(hass) {
      this._hass = hass;
      if (!this._root) this._build();
      // (drawn again when the weather, someone's home/away or day/night changes)
      if (this._scene && this._ents) {
        const live = this._liveNow(), key = drawKey(live);
        // (what's shown beside the map, e.g. your power, changes without drawing it again)
        if (key !== this._liveKey) this._draw(live); else setNow(this._root.querySelector('.map'), live);
        this._forecast();
      }
      if (this._root) this._root.querySelector('.map').classList.toggle('tap', !!this._tap());
      // (the add-on's map file renamed or first written: read it again)
      if (this._started && this._mapUrl() !== this._fileUrl) this._load();
      if (!this._started && hass) {
        this._started = true;
        this._load();
        this._timer = setInterval(() => this._load(), 2 * 60000);  // (a new map, places or settings)
      }
    }

    disconnectedCallback() { clearInterval(this._timer); this._started = false; }

    connectedCallback() { if (this._hass && !this._started) this.hass = this._hass; }

    _build() {
      this._root = this.attachShadow({mode: 'open'});
      this._root.innerHTML = `<style>
        :host { display: block; }
        ha-card { display: block; position: relative; overflow: hidden; height: 100%; box-sizing: border-box;
          background: var(--nv-background, var(--ha-card-background, var(--card-background-color, #111))); }
        .map { position: absolute; inset: 0; }
        .msg { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; text-align: center;
          padding: 24px; color: var(--secondary-text-color, #999); font: 14px/1.4 var(--paper-font-body1_-_font-family, sans-serif); }
        .tools { position: absolute; right: 10px; bottom: 10px; display: flex; gap: 2px; padding: 3px; border-radius: 999px;
          background: rgba(18,22,30,.82); box-shadow: 0 2px 8px rgba(0,0,0,.4); border: 1px solid rgba(255,255,255,.18); }
        .tools button { width: 34px; height: 34px; border-radius: 50%; border: none; cursor: pointer; font-size: 17px; line-height: 1;
          background: transparent; color: #fff; }
        .tools button:hover { background: rgba(255,255,255,.16); }
        .map.tap { cursor: pointer; }
        @media (pointer: coarse) { .tools button { width: 44px; height: 44px; font-size: 20px; } }
        @media (hover: none) { .tools button:hover { background: transparent; } }
        .tools button:active { background: rgba(255,255,255,.28); }
      </style><ha-card><div class="map"></div><div class="msg">Reading the map…</div>
        <div class="tools"><button data-z="-1" title="Zoom out" aria-label="Zoom out">−</button><button data-z="1" title="Zoom in" aria-label="Zoom in">+</button><button data-r="-1" title="Turn left" aria-label="Turn left">⟲</button><button data-r="1" title="Turn right" aria-label="Turn right">⟳</button><button data-snap="1" title="Save as a picture" aria-label="Save as a picture">\u{1F4F7}</button></div></ha-card>`;
      this._root.querySelector('.tools').addEventListener('click', (e) => {
        const btn = e.target && e.target.closest ? e.target.closest('button') : null;
        const d = (btn && btn.dataset) || {}, r = Number(d.r), z = Number(d.z);
        if (r) { setRot((getRot() + r + 8) % 8); this._draw(); } else if (z) zoomBy(this._root.querySelector('.map'), z);
        else if (d.snap) snapshot(this._root.querySelector('.map'));
      });
      // tapping the map goes to the dashboard set (Settings › Screensaver, or the card's tap_navigate)
      this._root.querySelector('.map').addEventListener('click', (e) => {
        const to = this._tap(), map = this._root.querySelector('.map');
        // (not after dragging or pinching the map, or on its back-home button)
        if (!to || Date.now() - (map._nvDragged || 0) < 400 || (e.target.closest && e.target.closest('.nvback, .nvbubble')) || homeHit(map, e)) return;
        e.stopPropagation();
        navigate(to);
      }, true);
      this._size();
    }

    // Where tapping the map goes: the card's own tap_navigate, else the add-on's screensaver
    _tap() {
      if (this._config.tap_navigate !== undefined) return this._config.tap_navigate || '';
      const s = saverOf(this._hass) || this._screen || {};
      return s.tap || '';
    }

    // As tall as the screen (less the header) in a panel view, else config.height or 4:3
    _size() {
      const card = this._root.querySelector('ha-card');
      const h = this._config && this._config.height;
      if (h) { this.style.height = ''; card.style.height = /^\d+$/.test(String(h)) ? h + 'px' : h; card.style.aspectRatio = ''; return; }
      if (this._panel) { this.style.height = 'calc(100vh - var(--header-height, 56px))'; if (window.CSS && CSS.supports('height', '100dvh')) this.style.height = 'calc(100dvh - var(--header-height, 56px))'; card.style.height = '100%'; card.style.aspectRatio = ''; card.style.borderRadius = '0'; return; }
      this.style.height = '100%';
      card.style.height = '100%';
      card.style.minHeight = '240px';
      card.style.aspectRatio = '4 / 3';
    }

    _msg(text) {
      const m = this._root.querySelector('.msg');
      m.textContent = text || '';
      m.style.display = text ? 'flex' : 'none';
    }

    // The add-on's address through ingress (as its own page in the sidebar), or config.url
    async _base() {
      if (this._config.url) return this._config.url.replace(/\/?$/, '/');
      if (this._ingress && Date.now() - this._ingressAt < 10 * 60000) return this._ingress;
      const ws = (endpoint, method = 'get') => this._hass.callWS({type: 'supervisor/api', endpoint, method});
      let slug = this._config.addon;
      if (!slug) {
        const list = await ws('/addons');
        const a = ((list && list.addons) || []).find((x) => /(^|_)neighbourhood_view$/.test(x.slug));
        if (!a) throw new Error("The Neighbourhood View add-on isn't installed.");
        slug = a.slug;
      }
      const info = await ws(`/addons/${slug}/info`);
      if (info.state !== 'started') throw new Error('The Neighbourhood View add-on isn\'t running.');
      const session = await ws('/ingress/session', 'post');
      document.cookie = `ingress_session=${session.session};path=/api/hassio_ingress/;SameSite=Strict${location.protocol === 'https:' ? ';Secure' : ''}`;
      this._ingress = info.ingress_url.replace(/\/?$/, '/');
      this._ingressAt = Date.now();
      return this._ingress;
    }

    // Where the add-on keeps the map for the card: a private file any signed-in user can read
    // (its name's on the add-on's status sensor), so kiosk and other non-admin users see it too
    _mapUrl() {
      if (this._config.url) return null;  // (the add-on's own address, given: read from it)
      const st = this._hass && this._hass.states && this._hass.states[this._config.status_entity || 'sensor.neighbourhood_view_status'];
      return (st && st.attributes && st.attributes.map_url) || null;
    }

    async _fetchData() {
      const file = this._mapUrl();
      if (file) {
        // (checked with the server each time, so it's only downloaded again when it's changed)
        const r = await fetch(file, {credentials: 'same-origin', cache: 'no-cache'});
        if (r.ok) {
          const text = await r.text();
          if (text === this._lastText && this._scene) return null;  // (the same: nothing to draw again)
          this._lastText = text;
          return JSON.parse(text);
        }
        // (not there yet, e.g. just renamed: through the add-on, for administrators)
        if (!(this._hass.user && this._hass.user.is_admin)) throw new Error(`The map couldn't be read (${r.status}): is the Neighbourhood View add-on running?`);
      } else if (this._hass.user && this._hass.user.is_admin === false) {
        throw new Error('Waiting for the Neighbourhood View add-on (update and start it).');
      }
      const base = await this._base();
      const r = await fetch(base + 'api/scene', {credentials: 'same-origin', cache: 'no-store'});
      if (!r.ok) throw new Error(`The add-on answered ${r.status}`);
      return r.json();
    }

    async _load() {
      try {
        this._fileUrl = this._mapUrl();
        const d = await this._fetchData();
        if (!d) return;
        if (!d.scene) { this._scene = null; this._msg(d.message || 'Set your postcode and house number in the Neighbourhood View add-on.'); return; }
        this._scene = d.scene;
        this._places = d.places || [];
        this._occasions = d.occasions || null;
        this._look = d.look || null;
        this._screen = d.screen || null;  // (the screensaver, if the status sensor's not there)
        this._root.querySelector('.map').classList.toggle('tap', !!this._tap());
        // (the entities to follow: the card's own weather / people, else the add-on's Settings)
        const c = this._config;
        this._ents = {...(d.entities || {}), ...(c.weather ? {weather: c.weather} : {}), ...(c.people ? {people: [].concat(c.people)} : {})};
        this._liveKey = null;
        this._draw();
      } catch (e) {
        this._msg(e && e.message ? e.message : String(e));
      }
    }

    // What's happening, steadied against what was drawn, with the rain on its way
    _liveNow() {
      const live = steady(liveFrom(this._hass.states || {}, this._ents), this._live);
      if (live && live.now) live.now.rain = this._fc ? rainSoon(this._fc, Date.now() / 1000) : null;
      return live;
    }

    // The weather's hourly forecast, every 15 minutes, for the rain coming chip
    async _forecast() {
      const w = this._ents && this._ents.weather;
      if (!w || !this._hass || !this._hass.callWS || Date.now() - (this._fcAt || 0) < 900000) return;
      this._fcAt = Date.now();
      try {
        const res = await this._hass.callWS({type: 'call_service', domain: 'weather', service: 'get_forecasts', service_data: {type: 'hourly'},
          target: {entity_id: w}, return_response: true});
        this._fc = (((res || {}).response || {})[w] || {}).forecast || null;
      } catch (e) { this._fc = null; }
    }

    _draw(now) {
      if (!this._scene) return;
      const s = this._scene, label = this._config.label || (s.number ? `NO. ${s.number}` : 'HOME');
      const live = now || (this._ents && this._hass ? this._liveNow() : null);
      // (what made it draw again, in the browser's console with its "Verbose" level on)
      if (this._live && live) console.debug('neighbourhood-view-card: drawn again for', Object.keys(live).filter((k) => JSON.stringify(live[k]) !== JSON.stringify(this._live[k])).join(', ') || 'the map');
      this._live = live;
      this._liveKey = drawKey(live);
      LITE_SET = this._config.effects === 'lite' ? true : this._config.effects === 'full' ? false : null;
      LITE = LITE_SET === null ? SLOW : LITE_SET;
      render(this._root.querySelector('.map'), s, {rot: getRot(), zoom: zoomStep(0), label: String(label).toUpperCase(), live, places: this._places,
        motion: this._config.motion !== false, date: this._config.date || undefined, occasions: this._occasions, look: this._look,
        rainbow: !!this._config.rainbow,
        // (dragged and pinched: in a panel view the whole screen; else a swipe up or down still
        // scrolls the dashboard; card option pan: false for none)
        gestures: this._config.pan !== false, touch: this._panel ? 'none' : 'pan-y'});
      this._msg('');
    }
  }

  customElements.define('neighbourhood-view-card', NeighbourhoodViewCard);
  window.customCards = window.customCards || [];
  window.customCards.push({type: 'neighbourhood-view-card', name: 'Neighbourhood View',
    description: 'An isometric drawing of the streets around your home (from the Neighbourhood View add-on)', preview: false});
  console.info(`%c NEIGHBOURHOOD-VIEW-CARD %c ${VERSION} `, 'background:#2196f3;color:#fff', 'background:#eee;color:#333');
})();
