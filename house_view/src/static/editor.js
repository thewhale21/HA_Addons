/* House View's editor: the house file as a plan you can draw on (the Edit tab of the add-on's page).
 *
 * Plan: the sums (walls, rooms, doors, roofs), with nothing of the page in them: tests/plan.test.js runs
 * them on their own. HouseEditor: the plan on the page, its panel, and the house in 3D beside it.
 * It changes a copy of the house file, and only what you change: whatever else is in it stays as it was. */
(() => {
  'use strict';
  const {abs, min, max, round, hypot, PI, sin, cos} = Math, EPS = .011;
  const r2 = (v) => round(v * 1000) / 1000;
  const EXT = .13, INT = .06;   // half a wall's thickness, outside and in
  const TURN = 2 * 180, turned = (r) => { const a = r - TURN * Math.floor(r / TURN); return a > 180 ? a - TURN : a; };   // to between -180 and 180
  const copy = (x) => JSON.parse(JSON.stringify(x));

  // ---------- the sums ----------
  const Plan = {
    buildings: (H) => [H, ...(H.outbuildings || [])],
    floors: (H) => Plan.buildings(H).flatMap((B) => B.floors.map((F) => ({B, F}))),
    floor: (H, id) => Plan.floors(H).find((f) => f.F.id === id),
    area: (P) => P.reduce((t, p, i) => { const q = P[(i + 1) % P.length]; return t + p[0] * q[1] - q[0] * p[1]; }, 0) / 2,
    box: (P) => [min(...P.map((p) => p[0])), min(...P.map((p) => p[1])), max(...P.map((p) => p[0])), max(...P.map((p) => p[1]))],
    within(x, y, P) { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) c = !c; return c; },
    // somewhere inside a room to put its name: its middle, or for an L-shaped one the roomiest spot
    middle(P) { const b = Plan.box(P), m = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; if (Plan.within(...m, P)) return m; let best = m, d = -1; for (let i = 1; i < 12; i++) for (let j = 1; j < 12; j++) { const p = [b[0] + (b[2] - b[0]) * i / 12, b[1] + (b[3] - b[1]) * j / 12]; if (!Plan.within(...p, P)) continue; const e = min(...P.map((a, k) => Plan.off(p, a, P[(k + 1) % P.length]))); if (e > d) { d = e; best = p; } } return best; },
    along(p, a, b) { const L = hypot(b[0] - a[0], b[1] - a[1]) || 1; return ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L; },
    off(p, a, b) { const L = hypot(b[0] - a[0], b[1] - a[1]) || 1, s = max(0, min(L, Plan.along(p, a, b))); return hypot(p[0] - a[0] - (b[0] - a[0]) * s / L, p[1] - a[1] - (b[1] - a[1]) * s / L); },
    overlaps(P, Q) {   // (a wall's thickness of it doesn't count)
      const a = Plan.box(P), b = Plan.box(Q), x0 = max(a[0], b[0]), y0 = max(a[1], b[1]), x1 = min(a[2], b[2]), y1 = min(a[3], b[3]); if (x1 - x0 < .02 || y1 - y0 < .02) return false;
      let n = 0; const N = 14; for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) { const x = x0 + (x1 - x0) * (i + .5) / N, y = y0 + (y1 - y0) * (j + .5) / N; if (Plan.within(x, y, P) && Plan.within(x, y, Q)) n++; } return n > 2;
    },
    // the walls of a floor in pieces: [{a, b, rooms}], split wherever another room's corner meets one; two rooms: an inside wall
    walls(F) {
      const V = F.rooms.flatMap((r) => r.poly), out = [];
      for (const r of F.rooms) r.poly.forEach((a, i) => {
        const b = r.poly[(i + 1) % r.poly.length], L = hypot(b[0] - a[0], b[1] - a[1]); if (L < EPS) return;
        const S = [0, L, ...V.filter((p) => Plan.off(p, a, b) < EPS).map((p) => Plan.along(p, a, b)).filter((s) => s > EPS && s < L - EPS)].sort((p, q) => p - q).filter((s, k, A) => !k || s - A[k - 1] > EPS), at = (s) => [a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L];
        for (let k = 0; k + 1 < S.length; k++) { const p = at(S[k]), q = at(S[k + 1]), same = (v, u) => abs(v[0] - u[0]) < .02 && abs(v[1] - u[1]) < .02, w = out.find((o) => same(o.a, p) && same(o.b, q) || same(o.a, q) && same(o.b, p)); if (!w) out.push({a: p, b: q, rooms: [r]}); else if (!w.rooms.includes(r)) w.rooms.push(r); }
      });
      return out;
    },
    // the straight run of wall that has the point (at, s) on it. axis 0: x is the same all along it; 1: y is
    run(F, axis, at, s) {
      const o = 1 - axis, G = Plan.walls(F).filter((w) => abs(w.a[axis] - at) < EPS && abs(w.b[axis] - at) < EPS).map((w) => ({lo: min(w.a[o], w.b[o]), hi: max(w.a[o], w.b[o]), n: w.rooms.length})).sort((p, q) => p.lo - q.lo);
      const runs = []; for (const g of G) { const l = runs[runs.length - 1]; if (l && g.lo <= l.hi + .02) { l.hi = max(l.hi, g.hi); l.outer = l.outer && g.n === 1; } else runs.push({axis, at, lo: g.lo, hi: g.hi, outer: g.n === 1}); }
      return runs.find((r) => s >= r.lo - .02 && s <= r.hi + .02) || null;
    },
    lines: (F, axis) => [...new Set((F ? F.rooms : []).flatMap((r) => r.poly.map((p) => r2(p[axis]))))],
    // a value to the nearest of some lines, or else by whole steps from where it was
    snap(v, lines, from = 0, step = .05, near = .12) { const l = lines.reduce((b, x) => abs(x - v) < abs(b - v) ? x : b, 1e9); return abs(l - v) < near ? l : r2(from + round((v - from) / step) * step); },
    // where a piece of furniture is, all of it: [x0, y0, x1, y1]. foot: its size at r 0, the same way
    spread(it, foot) { const a = (it.r || 0) * PI / 180, c = cos(a), s = sin(a); return Plan.box([[foot[0], foot[1]], [foot[2], foot[1]], [foot[2], foot[3]], [foot[0], foot[3]]].map(([x, y]) => [it.x + x * c - y * s, it.y + x * s + y * c])); },
    // Moves a run of wall to `to`, with all that's on it or against it; the floor's changed as it is
    moveRun(B, F, g, to, foot) {
      const d = to - g.at, i = g.axis, o = 1 - i, on = (s, m = .02) => s >= g.lo - m && s <= g.hi + m; if (!d) return;
      for (const r of F.rooms) for (const p of r.poly) if (abs(p[i] - g.at) < EPS && on(p[o])) p[i] = r2(to);
      for (const q of F.openings || []) if (abs(q.at[i] - g.at) < .16 && on(q.at[o])) q.at[i] = r2(q.at[i] + d);
      for (const it of F.items || []) { const b = Plan.spread(it, foot(it)), lo = b[i], hi = b[i + 2]; if (on((b[o] + b[o + 2]) / 2) && min(abs(lo - g.at), abs(hi - g.at)) < .24) { it[i ? 'y' : 'x'] = r2(it[i ? 'y' : 'x'] + d); if (Array.isArray(it.to)) it.to[i] = r2(it.to[i] + d); } }
      for (const P of F.plates || []) for (const p of P) if (abs(p[i] - g.at) < .2 && on(p[o], .3)) p[i] = r2(p[i] + d);
      if (g.outer) for (const r of B.roofs || []) if (r.over === F.id && Array.isArray(r.rect) && r.rect[o] < g.hi && r.rect[o + 2] > g.lo) for (const k of [i, i + 2]) if (abs(r.rect[k] - g.at) < .3) r.rect[k] = r2(r.rect[k] + d);
      for (const r of F.rooms) if (r.lamps) { r.lamps = r.lamps.filter((l) => Plan.within(l[0], l[1], r.poly)); if (!r.lamps.length) delete r.lamps; }
    },
    // what's wrong with a floor's rooms, or null. was: the floor before, to see a room turned inside out
    fault(F, was) {
      for (const r of F.rooms) { const a = Plan.area(r.poly), w = was && was.rooms.find((q) => q.id === r.id), b = Plan.box(r.poly); if (abs(a) < .3 || b[2] - b[0] < .4 || b[3] - b[1] < .4 || w && a * Plan.area(w.poly) < 0) return `${r.name || r.id} would be too small`; }
      for (let i = 0; i < F.rooms.length; i++) for (let j = 0; j < i; j++) if (Plan.overlaps(F.rooms[i].poly, F.rooms[j].poly)) return `${F.rooms[i].name || F.rooms[i].id} would overlap ${F.rooms[j].name || F.rooms[j].id}`;
      return null;
    },
    // a room's size inside its walls: [across, front to back]
    size(F, r) { const b = Plan.box(r.poly), W = Plan.walls(F), t = (i, at) => { const w = W.find((q) => q.rooms.includes(r) && abs(q.a[i] - at) < EPS && abs(q.b[i] - at) < EPS); return w && w.rooms.length > 1 ? INT : EXT; }; return [0, 1].map((i) => b[i + 2] - b[i] - t(i, b[i]) - t(i, b[i + 2])); },
    // a plain rectangle, whatever corners it has along its sides
    square(P) { const b = Plan.box(P); return abs((b[2] - b[0]) * (b[3] - b[1]) - abs(Plan.area(P))) < .02; },
    id(H, name) {
      const used = new Set(['house', 'all', ...Plan.floors(H).flatMap(({F}) => [F.id, ...F.rooms.map((r) => r.id), ...(F.items || []).map((i) => i.id)]), ...((H.site || {}).items || []).map((i) => i.id)]);
      const base = String(name).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 24) || 'room'; let id = base; for (let n = 2; used.has(id); n++) id = `${base}_${n}`; return id;
    },
    // A room cut in two along x or y = at: the second half, now a room of its own; null if it can't be
    split(H, F, r, axis, at) {
      const side = (s) => { const out = []; r.poly.forEach((p, i) => { const q = r.poly[(i + 1) % r.poly.length], a = (p[axis] - at) * s, b = (q[axis] - at) * s; if (a >= -1e-6) out.push(p.slice()); if (a > 1e-6 && b < -1e-6 || a < -1e-6 && b > 1e-6) { const t = a / (a - b); const c = [r2(p[0] + (q[0] - p[0]) * t), r2(p[1] + (q[1] - p[1]) * t)]; c[axis] = at; out.push(c); } }); return out.filter((p, i, A) => { const q = A[(i + 1) % A.length]; return hypot(p[0] - q[0], p[1] - q[1]) > EPS; }); };
      const cuts = r.poly.filter((p, i) => { const q = r.poly[(i + 1) % r.poly.length]; return (p[axis] - at) * (q[axis] - at) < 0; }).length, A = side(-1), B = side(1); if (cuts !== 2 || A.length < 3 || B.length < 3) return null;
      const skins = (P) => { const s = {}; P.forEach((p, i) => { const q = P[(i + 1) % P.length], m = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], k = r.poly.findIndex((a, j) => Plan.off(m, a, r.poly[(j + 1) % r.poly.length]) < EPS); if (k >= 0 && r.skin && r.skin[k] !== undefined) s[i] = r.skin[k]; }); return Object.keys(s).length ? s : undefined; };
      const name = (/ \d+$/.test(r.name || '') ? r.name.replace(/ \d+$/, '') : r.name || r.id) + ' 2', two = {...copy(r), id: Plan.id(H, name), name, poly: B, skin: skins(B)}, one = skins(A); for (const q of [r, two]) { delete q.lamps; delete q.inlay; } r.poly = A; if (one) r.skin = one; else delete r.skin; if (!two.skin) delete two.skin;
      F.rooms.push(two); return two;
    },
    // Takes out a room, and the doors and furniture that were only its own
    drop(F, r) { const near = (W, o) => W.some((w) => Plan.off(o.at, w.a, w.b) < .2), was = Plan.walls(F); F.rooms = F.rooms.filter((q) => q !== r); const W = Plan.walls(F); if (F.openings) F.openings = F.openings.filter((o) => near(W, o) || !near(was, o)); if (F.items) F.items = F.items.filter((i) => i.out || !Plan.within(i.x, i.y, r.poly)); },
    // The nearest place for a door or window w wide: {at, w} on a wall and clear of its ends, or null
    place(F, p, w, reach = 1) {
      const L = (q) => hypot(q.b[0] - q.a[0], q.b[1] - q.a[1]), W = Plan.walls(F).filter((q) => L(q) > .55).sort((a, b) => Plan.off(p, a.a, a.b) - Plan.off(p, b.a, b.b))[0]; if (!W || Plan.off(p, W.a, W.b) > reach) return null;
      const l = L(W), n = min(w, r2(l - .3)), k = n / 2 + .15, u = [(W.b[0] - W.a[0]) / l, (W.b[1] - W.a[1]) / l]; let s = Plan.along(p, W.a, W.b);
      if (abs(u[0]) > .999 || abs(u[1]) > .999) { const i = abs(u[0]) > .5 ? 0 : 1, v = W.a[i] + u[i] * s; s = (round(v / .05) * .05 - W.a[i]) / u[i]; } s = max(k, min(l - k, s)); return {at: [r2(W.a[0] + u[0] * s), r2(W.a[1] + u[1] * s)], w: r2(n), wall: W};
    },
    // Stands a piece of furniture with its back to the nearest wall
    against(F, it, foot, reach = 9) {
      const W = Plan.walls(F).map((w) => ({w, d: Plan.off([it.x, it.y], w.a, w.b)})).sort((a, b) => a.d - b.d)[0]; if (!W || W.d > reach) return null; const {a, b, rooms} = W.w, l = hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / l, (b[1] - a[1]) / l], s = max(0, min(l, Plan.along([it.x, it.y], a, b))), q = [a[0] + u[0] * s, a[1] + u[1] * s]; let n = [-u[1], u[0]]; if ((it.x - q[0]) * n[0] + (it.y - q[1]) * n[1] < 0) n = [u[1], -u[0]];
      const gap = (rooms.length > 1 ? INT : EXT) + foot[3] + .01; it.x = r2(q[0] + n[0] * gap); it.y = r2(q[1] + n[1] * gap); it.r = round(Math.atan2(n[0], -n[1]) * 180 / PI * 10) / 10 || 0; return W.w;
    },
    // Trees listed in the house file as [x, y, height, kind], made things in the garden like the rest, so they can be changed
    plant(H) { const s = H.site; if (!s || !Array.isArray(s.trees)) return; s.items = [...(s.items || []), ...s.trees.map(([x, y, h = 4, kind = 'tree']) => ({t: 'tree', kind, x, y, h}))]; delete s.trees; },
    // Makes curtains fit the doors and windows they're in front of, those side by side as one: null if there are none
    drape(F, it, reach = .35) {
      const w = Plan.walls(F).map((q) => ({q, d: Plan.off([it.x, it.y], q.a, q.b)})).sort((a, b) => a.d - b.d)[0]; if (!w || w.d > .6) return null; const {a, b} = w.q, l = hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / l, (b[1] - a[1]) / l], s = Plan.along([it.x, it.y], a, b);
      const L = (F.openings || []).filter((o) => o.k !== 'gap' && o.k !== 'arch' && Plan.off(o.at, a, b) < .05).map((o) => { const m = Plan.along(o.at, a, b), k = o.k === 'window'; return {lo: m - o.w / 2, hi: m + o.w / 2, z0: k ? o.sill ?? .95 : 0, z1: o.head ?? 2.1}; }).sort((p, q) => p.lo - q.lo); if (!L.length) return null;
      const away = (q) => max(q.lo - s, s - q.hi, 0), near = L.reduce((p, q) => away(q) < away(p) ? q : p); if (away(near) > .8) return null; let i = L.indexOf(near), j = i; while (i > 0 && L[i].lo - L[i - 1].hi < reach) i--; while (j < L.length - 1 && L[j + 1].lo - L[j].hi < reach) j++;
      const run = L.slice(i, j + 1), lo = max(run[0].lo - .15, EXT), hi = min(run[run.length - 1].hi + .15, l - EXT), m = (lo + hi) / 2 - s, low = min(...run.map((q) => q.z0)); it.x = r2(it.x + u[0] * m); it.y = r2(it.y + u[1] * m); it.w = r2(hi - lo); it.z0 = low < .4 ? .03 : r2(low - .1); it.z1 = r2(min(max(...run.map((q) => q.z1)) + .12, (F.height || 2.45) - .06)); return run.length;
    },
    // Something hung on a wall is cut away with it: an outside one or an inside one. A wall light outside is fixed to it (out)
    hang(F, it) { const w = Plan.walls(F).map((q) => ({q, d: Plan.off([it.x, it.y], q.a, q.b)})).sort((a, b) => a.d - b.d)[0]; delete it.ext; delete it.cut; if (it.t === 'walllight') { delete it.out; if (!F.rooms.some((r) => Plan.within(it.x, it.y, r.poly))) { it.out = 1; return; } } if (w && w.d < .6) it[w.q.rooms.length > 1 ? 'cut' : 'ext'] = 1; },
    // the main roof over a floor: the one its shape can be chosen for here
    roof: (B, F) => (B.roofs || []).find((r) => r.over === F.id && ['gable', 'hip', 'flat'].includes(r.t)),
    outline(F) { const b = Plan.box(F.rooms.flatMap((r) => r.poly)); return [r2(b[0] - EXT), r2(b[1] - EXT), r2(b[2] + EXT), r2(b[3] + EXT)]; },
    setRoof(B, F, t) {
      const was = Plan.roof(B, F), top = r2((F.z || 0) + (F.height || 2.45) + .05); B.roofs = B.roofs || []; if (t === 'none') { B.roofs = B.roofs.filter((r) => r !== was && !(['solar', 'rooflight'].includes(r.t) && r.over === F.id && (!was || !r.on || r.on === was.id))); return; }
      const r = was || {over: F.id, rect: Plan.outline(F)}, eaves = was ? was.t === 'flat' ? r2(was.z - .3) : was.eaves : top, rise = was && was.t !== 'flat' ? r2(was.ridge - was.eaves) : r2(min(r.rect[2] - r.rect[0], r.rect[3] - r.rect[1]) / 2 * .7); if (!was) { r.id = ['main', 'roof'].find((i) => !B.roofs.some((q) => q.id === i)) || `roof_${F.id}`; B.roofs.push(r); }
      const from = r.t; r.t = t; if (t === 'flat') { r.z = r2(eaves + .3); for (const k of ['eaves', 'ridge', 'ends', 'axis', 'wallz']) delete r[k]; } else { delete r.z; delete r.parapet; r.eaves = eaves; r.ridge = r2(eaves + rise); if (t === 'hip') delete r.ends; else if (from !== 'gable') r.ends = [0, 1].map(() => F.skin === 'render' ? 'render' : 'brick'); if (from !== 'gable' && from !== 'hip' && r.rect[3] - r.rect[1] > r.rect[2] - r.rect[0]) r.axis = 'y'; }
    },
    lift(B, from, to, d) { for (const r of B.roofs || []) if (r.over === from) { r.over = to; for (const k of ['eaves', 'ridge', 'z0', 'z1', 'z', 'wallz']) if (typeof r[k] === 'number') r[k] = r2(r[k] + d); } },
    // Another floor on top, its rooms like those below; the roof goes up with it
    addFloor(H, B) {
      const F = B.floors.reduce((a, b) => (b.z || 0) > (a.z || 0) ? b : a), n = B.floors.length, name = ['Ground floor', 'First floor', 'Second floor', 'Third floor'][n] || `Floor ${n + 1}`, d = r2((F.height || 2.45) + .25), G = {id: Plan.id(H, name), name, z: r2((F.z || 0) + d), height: 2.45, ...(F.skin ? {skin: F.skin} : {}), rooms: [], openings: [], items: []}; B.floors.push(G);
      F.rooms.forEach((r, i) => { const nm = `Room ${i + 1}`; G.rooms.push({id: Plan.id(H, `${G.id}_${i + 1}`), name: nm, poly: copy(r.poly), ...(r.skin ? {skin: copy(r.skin)} : {}), floor: 'carpet', wall: '#efece4'}); }); Plan.lift(B, F.id, G.id, d); return G;
    },
    dropFloor(H, B, F) { if (B.floors.length === 1) { if (B === H) return false; H.outbuildings = H.outbuildings.filter((o) => o !== B); return true; } const rest = B.floors.filter((f) => f !== F), G = rest.reduce((a, b) => (b.z || 0) > (a.z || 0) ? b : a); if ((G.z || 0) > (F.z || 0)) return false; Plan.lift(B, F.id, G.id, r2((G.z || 0) + (G.height || 2.45) - (F.z || 0) - (F.height || 2.45))); B.floors = rest; return true; },
    fresh: () => ({format: 1, name: 'My house', brick: '#a8573f', tiles: '#5b4a45', facing: 180, floors: [{id: 'ground', name: 'Ground floor', z: 0, height: 2.45, skin: 'brick', rooms: [{id: 'living', name: 'Living room', poly: [[.13, .13], [7.87, .13], [7.87, 6.87], [.13, 6.87]], floor: 'oak', wall: '#efece4'}], openings: [{k: 'front', at: [4, .13], w: .95, color: '#2f5d73'}, {k: 'window', at: [1.8, .13], w: 1.6, cols: 2}, {k: 'window', at: [6.2, .13], w: 1.6, cols: 2}], items: []}],
      roofs: [{t: 'gable', id: 'main', over: 'ground', rect: [0, 0, 8, 7], eaves: 2.5, ridge: 4.9, ends: ['brick', 'brick']}], outbuildings: [], site: {rect: [-4, -7, 12, 17], areas: [{t: 'pave', rect: [3.3, -7, 4.7, 0]}, {t: 'patio', rect: [0, 7, 8, 10]}, {t: 'lawn', rect: [-4, 10, 12, 17]}, {t: 'lawn', rect: [-4, -7, 3.3, 0]}, {t: 'lawn', rect: [4.7, -7, 12, 0]}], fences: [{line: [-3.95, 1, -3.95, 16.95]}, {line: [-3.95, 16.95, 11.95, 16.95]}, {line: [11.95, 1, 11.95, 16.95]}], items: []}}),
    // a garage or a shed, to the right of the rest
    addBuilding(H) {
      const x = r2(max(...Plan.floors(H).map(({F}) => Plan.outline(F)[2])) + 1.5), n = 'Garage', id = Plan.id(H, n), B = {id: Plan.id(H, n + ' building'), name: n, floors: [{id, name: n, z: 0, height: 2.3, skin: 'brick', rooms: [{id: '', name: n, poly: [[x + .13, .13], [x + 3.13, .13], [x + 3.13, 5.63], [x + .13, 5.63]].map((p) => p.map(r2)), floor: 'concrete', wall: '#e4e1da'}], openings: [{k: 'garage', at: [r2(x + 1.63), .13], w: 2.2}], items: []}], roofs: []}; H.outbuildings = [...(H.outbuildings || []), B]; B.floors[0].rooms[0].id = Plan.id(H, 'in ' + n); Plan.setRoof(B, B.floors[0], 'gable');
      const s = H.site && H.site.rect; if (s) { s[2] = max(s[2], r2(x + 4)); s[1] = min(s[1], -.5); s[3] = max(s[3], 6.5); } return B;
    },
    // the doors and windows that aren't on a wall now
    loose: (F) => { const W = Plan.walls(F); return (F.openings || []).filter((o) => !W.some((w) => Plan.off(o.at, w.a, w.b) < .3)); },
    // How each thing that can be linked to a sensor is known (src/links.py, parts()): by where it is
    keys(H) {
      const num = (v) => { const t = abs(v * 100) % 1 === .5 ? 2 * round(v * 50) / 100 : Number(v.toFixed(2)); return String(t || 0); }, out = [];
      for (const {F} of Plan.floors(H)) { for (const o of F.openings || []) out.push([o, `${F.id}/${o.k}/${num(o.at[0])}/${num(o.at[1])}`]); for (const i of F.items || []) if (i.t === 'tv' || i.t === 'curtains') out.push([i, `${F.id}/${i.t}/${num(i.x)}/${num(i.y)}`]); }
      const S = H.site || {}; for (const w of S.fences || []) if (w.t === 'gate' && Array.isArray(w.line)) out.push([w, `*site/gate/${num(w.line[0])}/${num(w.line[1])}`]); for (const i of S.items || []) if (i.t === 'bin') out.push([i, `*site/bin/${num(i.x)}/${num(i.y)}`]); return out;
    },
    // the sensors chosen for them (settings' parts), after what they're on has moved: H's things know their old key (_k)
    follow(H, parts, old) {
      const to = new Map(Plan.keys(H).filter(([o]) => o._k).map(([o, k]) => [o._k, k])), had = new Set(old), out = {};
      for (const [k, e] of Object.entries(parts)) { const b = k.endsWith('/blind') ? '/blind' : '', base = b ? k.slice(0, -6) : k; if (to.has(base)) out[to.get(base) + b] = e; else if (!had.has(base)) out[k] = e; } return out;
    },
    clean: (H) => JSON.parse(JSON.stringify(H, (k, v) => k === '_k' ? undefined : v)),
  };
  if (typeof module !== 'undefined') { module.exports = Plan; return; }
  window.HousePlan = Plan;

  // ---------- what can be added ----------
  const OPEN = {door: ['Door', .8], front: ['Front door', .95], window: ['Window', 1.2], french: ['French doors', 1.6], folding: ['Folding doors', 2.4], garage: ['Garage door', 2.2], arch: ['Archway', 1], gap: ['Opening, no door', 1]};
  const ITEMS = {
    'Living and dining': {sofa: 'Sofa', armchair: 'Armchair', table: 'Table', chair: 'Chair', stool: 'Stool', tv: 'TV', fireplace: 'Fireplace', bookcase: 'Bookcase', cube: 'Cube shelves', rug: 'Rug', lamp: 'Lamp', plant: 'Plant', curtains: 'Curtains', picture: 'Picture', clock: 'Clock', mirror: 'Mirror', shelf: 'Shelf'},
    Bedroom: {bed: 'Bed', bedside: 'Bedside table', wardrobe: 'Wardrobe', drawers: 'Chest of drawers', desk: 'Desk', officechair: 'Office chair'},
    'Kitchen and bathroom': {units: 'Kitchen units', wallunits: 'Wall units', tall: 'Tall unit or fridge', toilet: 'Toilet', basin: 'Basin', bath: 'Bath', pedalbin: 'Pedal bin'},
    Decorations: {xmastree: 'Christmas tree', garland: 'Garland', pumpkin: 'Pumpkin'},
    Other: {stairs: 'Stairs', stairwell: 'Stairs opening', radiator: 'Radiator', aircon: 'Air con', walllight: 'Wall light (inside or out)', treadmill: 'Treadmill', rack: 'Rack', battery: 'Battery and inverter', box: 'Plain block'},
  };
  const GARDEN = {'In the garden': {tree: 'Tree', car: 'Car', bin: 'Wheelie bin', table: 'Table', chair: 'Chair', bbq: 'Barbecue', pots: 'Plant pots', steps: 'Steps', battery: 'Battery and inverter', outdoorunit: 'Outdoor unit', pier: 'Gate pier', drain: 'Drainage channel'}, 'Outside lights': {lantern: 'Wall lantern', postlight: 'Post light', spotlight: 'Spotlight', stringlights: 'String lights'}, Decorations: {fairylights: 'Lights on the house', xmastree: 'Christmas tree', garland: 'Garland', snowman: 'Snowman', pumpkin: 'Pumpkin'}};
  const KINDS = {'With the seasons': {oak: 'Oak', beech: 'Beech', maple: 'Maple', birch: 'Silver birch', cherry: 'Cherry, with blossom', apple: 'Apple, with fruit'}, 'The same all year': {tree: 'Evergreen', fir: 'Fir', spiky: 'Spiky plant', bare: 'Bare'}}, WHEN = {'': 'Now', '04-14': 'Mid April', '05-08': 'Early May', '07-15': 'July', '10-24': 'Late October', '11-12': 'Mid November', '01-20': 'January'};
  const AREAS = {lawn: ['Lawn', '#8fbf62'], patio: ['Patio', '#d9d3c6'], gravel: ['Gravel', '#d2c7b2'], drive: ['Drive', '#c3c1bd'], pave: ['Paving', '#cfcdc8'], bed: ['Flower bed', '#8d6b4d']};
  const NAMES = Object.assign({}, ...Object.values(ITEMS), ...Object.values(GARDEN), {walllight: 'Wall light', cable: 'Charging cable', charger: 'Charger', pipe: 'Pipe', trunking: 'Trunking', pendant: 'Hanging light', bins: 'Bins'});
  const FLOORING = {oak: 'Oak boards', herring: 'Herringbone', laminate: 'Laminate', tiles: 'Tiles', carpet: 'Carpet', creamcarpet: 'Cream carpet', greycarpet: 'Grey carpet', marble: 'Dark marble', stone: 'Stone', concrete: 'Concrete', white: 'White'};
  const HUNG = ['curtains', 'picture', 'clock', 'mirror', 'shelf', 'aircon', 'wallunits', 'walllight', 'radiator'], LAMPS = ['lantern', 'pendant', 'postlight', 'spotlight', 'stringlights', 'xmastree', 'garland', 'fairylights', 'pumpkin'], DECO = ['xmastree', 'garland', 'fairylights', 'snowman', 'pumpkin'],
    COLOURS = {'': ['Warm white', ''], cool: ['Cool white', ['#dfeaff']], red: ['Red and white', ['#ffe9cf', '#ff5147', '#ffe9cf', '#ffd2a8', '#ff6a55']], multi: ['Multicoloured', ['#ff4b45', '#ffd257', '#4fd06a', '#5a9bff', '#ff8fd0']]}, SEASON = {christmas: 'Christmas (1 Dec to 6 Jan)', halloween: 'Halloween (18 Oct to 2 Nov)', always: 'All year'},
    START = {fairylights: {along: ['roof']}, units: {w: 2.4}, wallunits: {w: 1.8}, curtains: {w: 1.6}, tree: {kind: 'oak', h: 5}, drain: {w: 2}, box: {w: .6, d: .6, h: .8, c: '#d9d3c8'}, bin: {c: '#4a6b4f'}, car: {c: '#7a2f35'}, rug: {w: 1.6, d: 2.2}};
  const GAR = '*garden', esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const CSS = `.ed { display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 12px; align-items: start; }
    .ed-top { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; } .ed-top select { max-width: 200px; } .ed-top .grow { flex: 1; } .ed button.btn, .ed select, .ed input { min-height: 40px; }
    .ed-plan { position: sticky; top: calc(var(--hh, 100px) + 8px); height: calc(100dvh - var(--hh, 100px) - 100px); min-height: 380px; border-radius: 14px; overflow: hidden; background: var(--card); box-shadow: 0 0 0 1px var(--divider); }
    .ed-plan svg { width: 100%; height: 100%; display: block; touch-action: none; user-select: none; -webkit-user-select: none; cursor: grab; } .ed-plan svg.draw { cursor: crosshair; } .ed-plan svg:focus { outline: none; } .ed-plan svg:focus-visible { outline: 3px solid var(--primary); outline-offset: -3px; }
    .ed-say { position: absolute; left: 10px; right: 10px; top: 10px; display: flex; justify-content: center; pointer-events: none; } .ed-say span { background: #1d2733; color: #fff; font-size: 13px; padding: 8px 14px; border-radius: 12px; } .ed-say span.bad { background: #a3261b; } .ed-say span:empty { display: none; }
    .ed-zoom { position: absolute; right: 10px; bottom: 10px; display: flex; gap: 6px; } .ed-zoom button { width: 42px; height: 42px; border-radius: 12px; border: 0; background: var(--card); color: var(--text); box-shadow: 0 1px 4px rgba(0,0,0,.3); font: 600 18px/1 system-ui; cursor: pointer; }
    .ed-side { display: grid; gap: 12px; } .ed-3d { height: 270px; border-radius: 14px; overflow: hidden; box-shadow: 0 0 0 1px var(--divider); }
    .ed-panel { background: var(--card); border-radius: 14px; box-shadow: 0 0 0 1px var(--divider); padding: 14px; } .ed-panel h2 { margin: 0 0 10px; font-size: 17px; } .ed-panel h3 { margin: 16px 0 6px; font-size: 13px; color: var(--text2); font-weight: 600; } .ed-panel p { margin: 8px 0 0; font-size: 13px; color: var(--text2); }
    .ed-f { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; } .ed-f label { font-size: 12.5px; color: var(--text2); min-width: 0; } .ed-f label.wide { grid-column: 1 / -1; } .ed-f input, .ed-f select { display: block; width: 100%; margin-top: 3px; font: inherit; font-size: 15px; box-sizing: border-box; padding: 0 10px; border: 1px solid var(--divider); border-radius: 8px; background: var(--bg); color: var(--text); } .ed-f input[type=color] { padding: 3px; }
    .ed-b { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; } .ed-list button { display: flex; width: 100%; min-height: 40px; align-items: center; justify-content: space-between; gap: 10px; border: 0; border-top: 1px solid var(--divider); background: none; color: var(--text); font: inherit; font-size: 14px; text-align: left; padding: 0 2px; cursor: pointer; } .ed-list span { color: var(--text2); font-size: 13px; }
    @media (max-width: 900px) { .ed { grid-template-columns: minmax(0, 1fr); } .ed-plan { position: relative; top: 0; height: 46dvh; min-height: 300px; } .ed-top { gap: 6px; } .ed-top select { flex: 1 1 66px; min-width: 0; width: 66px; padding: 0 4px 0 8px; } .ed-top .grow { display: none; } .ed-top button.btn { padding: 6px 8px; } .ed-side { grid-row: 3; } .ed-panel { order: -1; } }`;

  /* The editor. box: where it goes. opt: {house() the file, save(house, old keys) → true once kept, say(text)} */
  class HouseEditor {
    constructor(box, opt) {
      this.box = box; this.opt = opt; this.sel = null; this.tool = null; this.ptr = new Map(); this.feet = new Map(); this.all = true; this.un = []; this.re = [];
      box.innerHTML = `<style>${CSS}</style><div class="ed"><div class="ed-top"><select class="ed-floor" aria-label="Which floor to edit"></select><select class="ed-add" aria-label="Add something"></select><button class="btn small" data-do="undo" aria-label="Undo" title="Undo">↶</button><button class="btn small" data-do="redo" aria-label="Redo" title="Redo">↷</button><span class="grow"></span><button class="btn small" data-do="discard">Discard</button><button class="btn small primary" data-do="save">Save</button></div>
        <div class="ed-plan"><svg tabindex="0" role="application" aria-label="Plan of the floor. Pick something to move it with the arrow keys."></svg><div class="ed-say" aria-live="polite"><span></span></div><div class="ed-zoom"><button data-do="in" aria-label="Zoom in">+</button><button data-do="out" aria-label="Zoom out">−</button><button data-do="fit" aria-label="Show it all">⤢</button></div></div>
        <div class="ed-side"><div class="ed-3d"></div><div class="ed-panel"></div></div></div>`;
      const q = (s) => box.querySelector(s); this.svg = q('svg'); this.panel = q('.ed-panel'); this.fsel = q('.ed-floor'); this.asel = q('.ed-add'); this.note = q('.ed-say span');
      box.addEventListener('click', (e) => { const b = e.target.closest('[data-do]'); if (b) this.act(b.dataset.do, b.dataset.v); });
      this.fsel.addEventListener('change', () => { this.floor = this.fsel.value; this.sel = this.tool = null; this.fit(); this.draw(); this.look(true); });
      this.asel.addEventListener('change', () => { const v = this.asel.value; this.asel.value = ''; this.asel.blur(); if (v) this.start(v); });
      this.panel.addEventListener('change', (e) => { const f = e.target.dataset.f; if (f) this.set(f, e.target.type === 'number' ? Number(e.target.value) : e.target.type === 'checkbox' ? e.target.checked : e.target.value); });
      const S = this.svg; S.addEventListener('pointerdown', (e) => this.down(e)); S.addEventListener('pointermove', (e) => this.move(e)); S.addEventListener('pointerup', (e) => this.up(e)); S.addEventListener('pointercancel', (e) => this.up(e, true));
      S.addEventListener('wheel', (e) => { e.preventDefault(); this.zoomAt(this.at(e), e.deltaY > 0 ? 1.12 : 1 / 1.12); }, {passive: false}); box.addEventListener('keydown', (e) => this.key(e));
      new ResizeObserver(() => { if (S.clientWidth && this.H) { if (!this.cam) this.fit(); this.view(); } }).observe(S);
      window.addEventListener('beforeunload', (e) => { if (this.dirty) e.preventDefault(); });
      this.load();
    }
    load() {
      this.H = copy(this.opt.house()); Plan.plant(this.H); this.old = Plan.keys(this.H).map(([o, k]) => (o._k = k)); this.was = JSON.stringify(this.H); this.un = []; this.re = []; this.sel = this.tool = null; if (!this.floor || this.floor !== GAR && !Plan.floor(this.H, this.floor)) { this.floor = this.H.floors[0].id; this.cam = null; } this.cam || this.fit(); this.draw(); this.look(true);
    }
    // The house was changed elsewhere (another page, a file loaded)
    refresh() { if (!this.dirty) this.load(); }
    get dirty() { return !!this.H && JSON.stringify(this.H) !== this.was; }
    get F() { return this.floor === GAR ? null : Plan.floor(this.H, this.floor).F; }
    get B() { return this.floor === GAR ? this.H : Plan.floor(this.H, this.floor).B; }
    get items() { const F = this.F; if (F) return F.items = F.items || []; const S = this.H.site = this.H.site || {rect: [-4, -7, 12, 17]}; return S.items = S.items || []; }
    say(t, bad) { this.note.textContent = t || ''; this.note.classList.toggle('bad', !!bad); clearTimeout(this.nt); if (t && (bad || !this.tool)) this.nt = setTimeout(() => this.say(this.tool ? this.hint() : ''), 4000); }
    foot(it) { const k = JSON.stringify({...it, x: 0, y: 0, r: 0, _k: 0, to: Array.isArray(it.to) ? [it.to[0] - it.x, it.to[1] - it.y] : 0}); if (!this.feet.has(k)) this.feet.set(k, window.HouseView && HouseView.foot(it) || [-.25, -.25, .25, .25, 1]); return this.feet.get(k); }

    // ---------- changing it ----------
    // Does fn to the house, kept with Undo. If it can't be (fn says why), nothing's changed.
    change(fn, key) {
      const was = JSON.stringify(this.H), F = this.F, before = F && copy(F); let bad = null; try { bad = fn(); } catch (e) { bad = 'That can’t be done here'; console.error(e); }
      if (typeof bad !== 'string' && this.F) bad = Plan.fault(this.F, this.F.id === (before || {}).id ? before : null); if (typeof bad === 'string') { this.H = JSON.parse(was); this.say(bad, true); this.draw(); return false; }
      if (JSON.stringify(this.H) === was) return true; if (!(key && this.last === key && Date.now() - this.lastAt < 1500)) { this.un.push(was); if (this.un.length > 60) this.un.shift(); } this.last = key; this.lastAt = Date.now(); this.re = []; this.draw(); this.look(); return true;
    }
    back(from, to) { const s = from.pop(); if (!s) return; to.push(JSON.stringify(this.H)); this.H = JSON.parse(s); if (this.floor !== GAR && !Plan.floor(this.H, this.floor)) { this.floor = this.H.floors[0].id; this.fit(); } this.last = null; if (!this.thing()) this.sel = null; this.draw(); this.look(); }
    thing() { const s = this.sel, F = this.F; if (!s) return null; return s.t === 'room' ? F && F.rooms.find((r) => r.id === s.id) : s.t === 'open' ? F && (F.openings || [])[s.i] : s.t === 'item' ? this.items[s.i] : s.t === 'area' ? !F && ((this.H.site || {}).areas || [])[s.i] : s.t === 'wall' ? F && Plan.run(F, s.axis, s.at, s.s) : null; }
    pick(sel) { const near = () => (this.thing() || {}).t === 'tree', was = near(); this.sel = sel; this.draw(); if (was || near()) this.look(true); }

    async act(what, v) {
      const H = this.H, F = this.F, B = this.B, s = this.sel, it = this.thing();
      if (what === 'undo') this.back(this.un, this.re); else if (what === 'redo') this.back(this.re, this.un);
      else if (what === 'in' || what === 'out') this.zoomAt([this.cam.x, this.cam.y], what === 'in' ? 1 / 1.4 : 1.4); else if (what === 'fit') { this.fit(); this.view(); }
      else if (what === 'save') { const L = Plan.floors(H).filter(({F}) => Plan.loose(F).length); if (L.length) { this.floor = L[0].F.id; this.sel = {t: 'open', i: L[0].F.openings.indexOf(Plan.loose(L[0].F)[0])}; this.fit(); this.draw(); this.say('This isn’t on a wall: move it or delete it, then save', true); return; } const b = this.box.querySelector('[data-do=save]'); b.disabled = true; const sent = JSON.stringify(H); if (await this.opt.save(H, this.old)) { this.old = Plan.keys(this.H).map(([o, k]) => (o._k = k)); this.un = []; this.re = []; this.was = sent === JSON.stringify(Plan.clean(this.H)) ? sent : JSON.stringify(this.H); this.sel = this.thing() ? this.sel : null; } this.draw(); }
      else if (what === 'discard') { const lost = JSON.stringify(H), un = this.un; this.load(); this.opt.undo('Changes discarded', () => { this.H = JSON.parse(lost); this.un = un; this.draw(); this.look(); }); }
      else if (what === 'cancel') { this.tool = null; this.say(''); this.draw(); }
      else if (what === 'none') this.pick(null); else if (what === 'room') this.pick({t: 'room', id: v});
      else if (what === 'tool') this.start(v);
      else if (what === 'link') { if (this.dirty) this.say('Press Save first, then this takes you to its setting', true); else this.opt.go(v); }
      else if (what === 'delete') this.remove();
      else if (what === 'splitx' || what === 'splity') { const axis = what === 'splitx' ? 0 : 1, b = Plan.box(it.poly); let two = null; this.change(() => { for (const k of [.5, .35, .65, .2, .8]) if (two = Plan.split(H, F, it, axis, Plan.snap(b[axis] + (b[axis + 2] - b[axis]) * k, [], b[axis]))) return; return 'This room’s shape can’t be split that way'; }); if (two) { const at = two.poly.reduce((m, p) => min(m, p[axis]), 1e9), r = Plan.run(this.F, axis, at, Plan.middle(two.poly)[1 - axis]); if (r) this.pick({t: 'wall', axis, at, s: (r.lo + r.hi) / 2}); this.say('Drag the new wall to where it goes'); } }
      else if (what === 'turn') this.change(() => { it.r = turned((it.r || 0) + Number(v)); if (!it.r) delete it.r; }, 'turn');
      else if (what === 'alike') this.change(() => { for (const t of this.items) if (t.t === 'tree' && t.kind === v) t.kind = it.kind; });
      else if (what === 'drape') this.change(() => { if (!F || !Plan.drape(F, it)) return 'Put them by a door or window first'; this.hang(it); });
      else if (what === 'against') this.change(() => { if (!F || !Plan.against(F, it, this.foot(it))) return 'There’s no wall to put it against'; if (HUNG.includes(it.t)) this.hang(it); });
      else if (what === 'copy') { this.change(() => { const c = copy(it); delete c._k; const wall = c.out || HUNG.includes(c.t), a = (c.r || 0) * PI / 180, dx = wall ? cos(a) : .4, dy = wall ? sin(a) : -.4; c.x = r2(c.x + dx); c.y = r2(c.y + dy); if (Array.isArray(c.to)) { c.to[0] = r2(c.to[0] + dx); c.to[1] = r2(c.to[1] + dy); } if (c.id && !(LAMPS.includes(c.t) && !DECO.includes(c.t))) { c.id = Plan.id(H, c.name || c.id); if (c.name) c.name = this.fresh(c.name); } this.items.push(c); }); this.pick({t: 'item', i: this.items.length - 1}); }
      else if (what === 'addfloor') { let G; if (this.change(() => { G = Plan.addFloor(H, B); if (Plan.floors(H).length > 8) return 'Up to 8 floors'; this.floor = G.id; })) { this.sel = null; this.draw(); this.look(true); this.say('Its rooms are like those below: move, split and rename them'); } }
      else if (what === 'dropfloor') { if (this.change(() => { if (!Plan.dropFloor(H, B, F)) return 'Only the top floor can be taken off'; this.floor = B.floors.includes(F) ? H.floors[0].id : B.floors[0].id; })) { this.sel = null; this.fit(); this.draw(); this.look(true); } }
      else if (what === 'building') { let N; if (this.change(() => { N = Plan.addBuilding(H); if (Plan.floors(H).length > 8) return 'Up to 8 floors'; })) { this.floor = N.floors[0].id; this.sel = null; this.fit(); this.draw(); this.look(true); } }
      else if (what === 'fitroof') this.change(() => { Plan.roof(B, F).rect = Plan.outline(F); });
      else if (what === 'new') { this.change(() => { this.H = Plan.fresh(); this.floor = 'ground'; }); this.sel = null; this.fit(); this.draw(); this.look(true); this.say('A new house, one room to start from. Undo brings yours back'); }
    }
    // (a light on the outside of a wall gets a name, to be chosen by in Settings)
    hang(it) { Plan.hang(this.F, it); if (it.t === 'walllight' && it.out && !it.id) { const n = 'Wall light'; it.name = it.name || (Plan.floors(this.H).some(({F}) => (F.items || []).some((i) => i.name === n)) ? this.fresh(n) : n); it.id = Plan.id(this.H, it.name); } }
    // every light with a switch of its own to choose, and those another could share
    lit() { const H = this.H; return [...Plan.floors(H).flatMap(({F}) => (F.items || []).filter((i) => i.out || DECO.includes(i.t))), ...((H.site || {}).items || [])].filter((i) => i.id && LAMPS.includes(i.t)); }
    switches(it) { const out = []; for (const o of this.lit()) if (o !== it && !out.some((q) => q.id === o.id)) out.push(o); return out; }
    fresh(n) { const m = /^(.*?)(?: (\d+))?$/.exec(n), have = new Set([...this.items.map((i) => i.name), ...(this.F ? this.F.rooms.map((r) => r.name) : [])]); for (let k = +(m[2] || 1) + 1; ; k++) if (!have.has(`${m[1]} ${k}`)) return `${m[1]} ${k}`; }
    remove() {
      const s = this.sel, F = this.F, it = this.thing(); if (!it || s.t === 'wall') return; if (s.t === 'room' && F.rooms.length === 1) { this.say('A floor needs a room', true); return; }
      if (this.change(() => { if (s.t === 'room') Plan.drop(F, it); else if (s.t === 'open') F.openings.splice(s.i, 1); else if (s.t === 'item') this.items.splice(s.i, 1); else this.H.site.areas.splice(s.i, 1); })) { this.sel = null; this.draw(); }
    }
    start(v) { const [k, t] = v.split(':'); this.tool = {k, t}; this.sel = null; this.draw(); this.say(this.hint()); }
    hint() { const {k, t} = this.tool; return k === 'room' ? 'Drag from one corner of the room to the other' : k === 'area' ? 'Drag from one corner to the other' : k === 'open' ? `Tap a wall to put the ${OPEN[t][0].toLowerCase()} on it` : `Tap where the ${(NAMES[t] || t).toLowerCase()} goes${this.F ? ': near a wall, it’s stood against it' : ''}`; }
    put(p) {   // (a door or a thing, where it was tapped)
      const {k, t} = this.tool, F = this.F, H = this.H; let sel = null;
      const ok = this.change(() => {
        if (k === 'open') { const q = Plan.place(F, p, OPEN[t][1]); if (!q) return 'Tap nearer a wall'; const o = {k: t, at: q.at, w: q.w, ...(t === 'window' ? {cols: q.w > 1.5 ? 3 : 2} : t === 'front' ? {color: '#2f5d73'} : {})}; F.openings = [...(F.openings || []), o]; sel = {t: 'open', i: F.openings.length - 1}; return; }
        const it = {t, x: Plan.snap(p[0], [], 0), y: Plan.snap(p[1], [], 0), ...copy(START[t] || {})}, L = this.items;
        if (t === 'stairs') { const {B} = Plan.floor(H, this.floor), up = B.floors.filter((f) => (f.z || 0) > (F.z || 0)).sort((a, b) => a.z - b.z)[0], rise = up ? r2(up.z - (F.z || 0)) : 2.7; Object.assign(it, {w: .85, n: 13, rise, run: 2.9, to: up ? 9 : 13, rail: 'r'}); if (up) { up.items = up.items || []; if (!up.items.some((i) => i.t === 'stairwell')) up.items.push({t: 'stairwell', x: it.x, y: r2(it.y + 2), w: .85, d: 1.8, rail: 'r'}); } }
        if (t === 'stringlights') Object.assign(it, {z0: 2.3, to: [r2(it.x + 4), it.y, 2.3], posts: 1}); if (t === 'stairwell') Object.assign(it, {w: .85, d: 1.8, rail: 'r'});
        if (t === 'garland') Object.assign(it, {z0: F ? 1.2 : 2.1, to: [r2(it.x + 1.6), it.y, F ? 1.2 : 2.1]});
        if (LAMPS.includes(t) || t === 'car') { it.name = NAMES[t]; if (L.some((i) => i.name === it.name)) it.name = this.fresh(it.name); it.id = Plan.id(H, it.name); } else if (t === 'bin') { it.name = 'Bin'; if (L.some((i) => i.name === it.name)) it.name = this.fresh('Bin'); }
        if (F && !['stairs', 'stairwell', 'rug', 'chair', 'stool', 'table', 'officechair', 'xmastree', 'garland', 'pumpkin'].includes(t)) Plan.against(F, it, this.foot(it), HUNG.includes(t) ? 9 : .9); if (F && HUNG.includes(t)) this.hang(it); if (F && t === 'curtains') Plan.drape(F, it); L.push(it); sel = {t: 'item', i: L.length - 1};
      });
      if (ok) { this.tool = null; this.sel = sel; this.say(t === 'stairs' ? 'x and y are the middle of the bottom step. The opening upstairs is on the floor above' : ''); this.draw(); }
    }
    // a room or an area drawn from corner a to corner b
    drawn(a, b) {
      const {k, t} = this.tool, F = this.F, box = this.square(a, b); let sel; if (box[2] - box[0] < .6 || box[3] - box[1] < .6) { this.say('Drag further: that’s too small', true); return; }
      if (this.change(() => { if (k === 'area') { const S = this.H.site = this.H.site || {rect: [-4, -7, 12, 17]}; S.areas = [...(S.areas || []), {t, rect: box}]; sel = {t: 'area', i: S.areas.length - 1}; return; } if (Plan.floors(this.H).reduce((n, f) => n + f.F.rooms.length, 0) >= 32) return 'Up to 32 rooms'; const name = this.fresh('Room'), id = Plan.id(this.H, name); F.rooms.push({id, name, poly: [[box[0], box[1]], [box[2], box[1]], [box[2], box[3]], [box[0], box[3]]], floor: 'oak', wall: '#efece4'}); sel = {t: 'room', id}; })) { this.tool = null; this.sel = sel; this.say(''); this.draw(); const n = this.panel.querySelector('[data-f=name]'); if (n && matchMedia('(pointer: fine)').matches) { n.focus(); n.select(); } }
    }
    square(a, b) { const F = this.F, L = (i) => F ? Plan.lines(F, i) : ((this.H.site || {}).areas || []).flatMap((q) => q.rect ? [q.rect[i], q.rect[i + 2]] : []), s = (p) => [Plan.snap(p[0], L(0), 0, .1, .25), Plan.snap(p[1], L(1), 0, .1, .25)], p = s(a), q = s(b); return [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])]; }

    // A setting in the panel
    set(f, v) {
      const it = this.thing(), s = this.sel, H = this.H, F = this.F, B = this.B; if (f === 'all') { this.all = v; return; } if (f === 'ason') { this.on = v; this.draw(); this.look(); return; }
      if (typeof v === 'number' && !Number.isFinite(v)) { this.draw(); return; } const lim = (a, b) => { if (v < a || v > b) return `Between ${a} and ${b}`; return null; };
      this.change(() => {
        if (f.startsWith('f.')) { const k = f.slice(2); if (k === 'name') { if (v.trim()) F.name = v.trim().slice(0, 60); } else if (k === 'height') { const e = lim(1.8, 5); if (e) return e; const d = r2(v - (F.height || 2.45)), z = F.z || 0; F.height = v; for (const G of B.floors) if ((G.z || 0) > z) G.z = r2(G.z + d); for (const q of B.floors) if ((q.z || 0) >= z) for (const r of B.roofs || []) if (r.over === q.id) for (const k2 of ['eaves', 'ridge', 'z0', 'z1', 'z', 'wallz']) if (typeof r[k2] === 'number') r[k2] = r2(r[k2] + d); } else F[k] = v; return; }
        if (f.startsWith('h.')) { H[f.slice(2)] = v; return; }
        if (f === 'roof') { Plan.setRoof(B, F, v); return; } if (f.startsWith('r.')) { const r = Plan.roof(B, F), k = f.slice(2); if (k === 'axis') { if (v === 'x') r.axis = 'x'; else r.axis = 'y'; } else if (k === 'rise') { const e = lim(.2, 8); if (e) return e; r.ridge = r2(r.eaves + v); } else if (k === 'parapet') { const e = lim(0, 1.5); if (e) return e; if (v) r.parapet = v; else delete r.parapet; } return; }
        if (s.t === 'room' && (f === 'wide' || f === 'deep')) { const i = f === 'wide' ? 0 : 1, e = lim(.5, 40); if (e) return e; const now = Plan.size(F, it)[i], b = Plan.box(it.poly), far = Plan.run(F, i, b[i + 2], Plan.middle(it.poly)[1 - i]); return this.push(far, r2(b[i + 2] + v - now)); }
        if (s.t === 'wall') { return this.push(it, v); }
        if (s.t === 'area') { if (f === 't') { it.t = v; return; } const i = {x0: 0, y0: 1, x1: 2, y1: 3}[f], R = it.rect.slice(); R[i] = v; if (R[2] - R[0] < .1 || R[3] - R[1] < .1) return 'That would turn it inside out'; it.rect = R; return; }
        if (f === 'with') { const o = this.switches(it).find((q) => q.id === v); if (o) { it.id = o.id; it.name = o.name; } else { it.name = this.fresh(NAMES[it.t] || 'Light'); it.id = Plan.id(H, it.name); } return; }
        if (f === 'name') { const n = v.trim().slice(0, 60); if (n && s.t === 'item' && it.id && LAMPS.includes(it.t)) { for (const o of this.lit()) if (o.id === it.id) o.name = n; return; } if (n) it.name = n; else if (s.t !== 'room') delete it.name; return; }
        if (s.t === 'open') { if (f === 'k') { it.k = v; for (const k of v === 'window' ? ['hinge', 'swing', 'open'] : ['sill', 'cols', 'rows', 'head']) delete it[k]; return; } if (f === 'w') { const e = lim(.3, 8); if (e) return e; const q = Plan.place(F, it.at, v, .3); if (q) { it.at = q.at; it.w = q.w; if (q.w < v - .01) this.say(`This wall has room for ${q.w} m`); } else it.w = v; return; } if (f === 'hinge') { if (v) it.hinge = 'b'; else delete it.hinge; return; } if (f === 'swing') { if (v) it.swing = '-'; else delete it.swing; return; } if (f === 'sill' && v >= (it.head ?? 2.1) - .2 || f === 'head' && v <= (it.sill ?? .95) + .2) return 'The top has to be above the bottom'; }
        if (f.startsWith('along.')) { const k = f.slice(6), L = ['roof', 'left', 'right'].filter((q) => q === k ? v : (it.along || []).includes(q)); if (!L.length && !it.path && !it.paths) return 'They need to go somewhere: delete them instead'; it.along = L; return; }
        if (f === 'colors') { if (v === 'own') return; if (v) it.colors = copy(COLOURS[v][1]); else delete it.colors; return; } if (f === 'style') { if (v === it.t) return; const z = it.t === 'lantern' ? it.h || 1.9 : (it.z0 || 1.65) + .15; delete it.h; delete it.z0; delete it.w; delete it.d; it.t = v; if (v === 'lantern') it.h = r2(z); else it.z0 = r2(z - .15); return; } if (f === 'season') { delete it.when; it.season = v; return; } if (f === 'wreath') { if (v) it.wreath = '#8e2437'; else delete it.wreath; return; } if (f === 'z1' && it.to) { it.to[2] = v; return; } if (it.t === 'curtains' && (f === 'z0' || f === 'z1')) { const e = lim(0, F && F.height || 5); if (e) return e; if ((f === 'z0' ? (it.z1 || 2.25) - v : v - (it.z0 ?? .7)) < .2) return 'The top has to be above the bottom'; }
        if (['w', 'd', 'h'].includes(f)) { const e = lim(.05, 20); if (e) return e; } if (f === 'r') { it.r = turned(v); return; } it[f] = v;
      }, f + JSON.stringify(s));
    }
    // moves a run of wall, and if it's an outside one, the same wall on the building's other floors
    push(g, to) {
      const {B, F} = Plan.floor(this.H, this.floor), foot = (i) => this.foot(i), at = g.at, before = B.floors.map(copy); if (abs(to) > 200) return 'That’s too far';
      const more = g.outer && this.all ? B.floors.filter((f) => f !== F).map((f) => ({f, g: [0, 1, 2, 3, 4].map((k) => Plan.run(f, g.axis, at, g.lo + (g.hi - g.lo) * (k + .5) / 5)).find((q) => q && q.outer)})).filter((q) => q.g) : [];
      Plan.moveRun(B, F, g, to, foot); for (const m of more) Plan.moveRun(B, m.f, m.g, to, foot); for (const [i, f] of B.floors.entries()) if (f === F || more.some((m) => m.f === f)) { const e = Plan.fault(f, before[i]); if (e) return e; } if (this.sel && this.sel.t === 'wall') this.sel = {...this.sel, at: r2(to)};
    }

    // ---------- pointing at it ----------
    at(e) { const b = this.svg.getBoundingClientRect(), k = this.cam.w / b.width; return [this.cam.x + (e.clientX - b.left - b.width / 2) * k, this.cam.y - (e.clientY - b.top - b.height / 2) * k]; }
    zoomAt(p, k) { const w = max(2, min(80, this.cam.w * k)), f = w / this.cam.w; this.cam = {w, x: p[0] + (this.cam.x - p[0]) * f, y: p[1] + (this.cam.y - p[1]) * f}; this.draw(false); }
    fit() { const b = this.floor === GAR ? [...((this.H.site || {}).rect || [-4, -7, 12, 17])] : Plan.box(this.F.rooms.flatMap((r) => r.poly)), W = this.svg.clientWidth || 700, H = this.svg.clientHeight || 500; this.cam = {x: (b[0] + b[2]) / 2, y: (b[1] + b[3]) / 2, w: max(b[2] - b[0] + 1.6, (b[3] - b[1] + 1.6) * W / H)}; if (!this.svg.clientWidth) this.cam = null; }
    view() { const c = this.cam; if (!c || !this.svg.clientWidth) return; const h = c.w * this.svg.clientHeight / this.svg.clientWidth; this.svg.setAttribute('viewBox', `${c.x - c.w / 2} ${-c.y - h / 2} ${c.w} ${h}`); }
    hit(e) { const h = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('[data-s]'); if (!h || !this.svg.contains(h)) return null; const [t, a, b, c] = h.dataset.s.split('|'); return t === 'room' ? {t, id: a} : t === 'wall' ? {t, axis: +a, at: +b, s: +c} : t === 'slant' ? {t: 'room', id: a} : t === 'grip' ? {t, k: a, i: +b} : {t, i: +a}; }
    down(e) {
      if (e.button) return; this.svg.focus({preventScroll: true}); try { this.svg.setPointerCapture(e.pointerId); } catch (x) { /* gone already */ } this.ptr.set(e.pointerId, [e.clientX, e.clientY]);
      if (this.ptr.size === 2) { this.stop(true); this.g = null; const [a, b] = [...this.ptr.values()]; this.pinch = hypot(a[0] - b[0], a[1] - b[1]); return; } if (this.ptr.size > 2) return;
      this.g = {x: e.clientX, y: e.clientY, p: this.at(e), hit: this.hit(e), cam: {...this.cam}, touch: e.pointerType === 'touch'};
    }
    same(a, b) { return !!a && !!b && a.t === b.t && a.i === b.i && a.id === b.id && (a.t !== 'wall' || a.axis === b.axis && abs(a.at - b.at) < EPS && !!this.thing() && b.s >= this.thing().lo && b.s <= this.thing().hi || this.sel === a && a.axis === b.axis && abs(a.at - b.at) < EPS); }
    move(e) {
      if (!this.ptr.has(e.pointerId)) return; this.ptr.set(e.pointerId, [e.clientX, e.clientY]);
      if (this.ptr.size === 2 && this.pinch) { const [a, b] = [...this.ptr.values()], d = hypot(a[0] - b[0], a[1] - b[1]), m = this.at({clientX: (a[0] + b[0]) / 2, clientY: (a[1] + b[1]) / 2}); if (d > 10) { this.zoomAt(m, this.pinch / d); this.pinch = d; } return; }
      const g = this.g; if (!g) return; if (!g.on) { if (hypot(e.clientX - g.x, e.clientY - g.y) < (g.touch ? 9 : 4)) return; g.on = this.tool && (this.tool.k === 'room' || this.tool.k === 'area') ? 'draw' : !this.tool && g.hit && g.hit.t !== 'room' && (g.hit.t === 'grip' || !g.touch || this.same(this.sel, g.hit)) ? 'drag' : 'pan'; if (g.on === 'drag') { if (g.hit.t !== 'grip') this.sel = g.hit; g.base = JSON.stringify(this.H); g.sel = {...this.sel}; } }
      if (g.on === 'pan') { const k = g.cam.w / this.svg.clientWidth; this.cam = {...g.cam, x: g.cam.x - (e.clientX - g.x) * k, y: g.cam.y + (e.clientY - g.y) * k}; this.view(); return; }
      g.now = this.at(e); if (!g.raf) g.raf = requestAnimationFrame(() => { g.raf = 0; if (this.g === g) this.step(g); });
    }
    step(g) {
      if (g.on === 'draw') { this.ghost = this.square(g.p, g.now); this.draw(false); return; }
      const good = JSON.stringify(this.H), keep = this.sel; this.H = JSON.parse(g.base); this.sel = {...g.sel}; let bad = null; try { bad = this.drag(g); if (!bad && this.F) bad = Plan.fault(this.F, Plan.floor(JSON.parse(g.base), this.floor).F); } catch (x) { bad = 'That can’t go there'; }
      if (bad) { this.H = JSON.parse(good); this.sel = keep; this.say(bad, true); } else if (this.note.classList.contains('bad')) this.say(''); this.draw(false);
    }
    drag(g) {   // (from how it was at the start, so it's always one move)
      const F = this.F, d = [g.now[0] - g.p[0], g.now[1] - g.p[1]], it = this.thing(), S = this.sel;
      if (g.hit.t === 'grip') {
        const k = g.hit.k, i = g.hit.i; if (k === 'to') { it.to[0] = Plan.snap(it.to[0] + d[0], [], it.to[0]); it.to[1] = Plan.snap(it.to[1] + d[1], [], it.to[1]); return null; }
        if (k === 'area') { const L = (j) => this.H.site.areas.filter((a) => a !== it && a.rect).flatMap((a) => [a.rect[j], a.rect[j + 2]]), a = i & 1 ? 2 : 0, b = i & 2 ? 3 : 1; it.rect[a] = Plan.snap(it.rect[a] + d[0], L(0), it.rect[a]); it.rect[b] = Plan.snap(it.rect[b] + d[1], L(1), it.rect[b]); return it.rect[2] - it.rect[0] < .2 || it.rect[3] - it.rect[1] < .2 ? 'That’s as small as it goes' : null; }
        const p = it.poly[i].slice(), q = [0, 1].map((j) => Plan.snap(p[j] + d[j], [...new Set(F.rooms.flatMap((r) => r.poly.filter((v) => hypot(v[0] - p[0], v[1] - p[1]) > EPS).map((v) => v[j])))], p[j])); for (const r of F.rooms) for (const v of r.poly) if (hypot(v[0] - p[0], v[1] - p[1]) < EPS) { v[0] = q[0]; v[1] = q[1]; } return null;   // (a corner, and any room's that meets it)
      }
      if (S.t === 'wall') { const others = Plan.floors(this.H).filter((f) => f.B === this.B).flatMap((f) => Plan.lines(f.F, S.axis)).filter((v) => abs(v - it.at) > EPS); return this.push(it, Plan.snap(it.at + d[S.axis], others, it.at, .05, .1)); }
      if (S.t === 'open') { const q = Plan.place(F, [it.at[0] + d[0], it.at[1] + d[1]], it.w, 3); if (!q) return null; if (q.w < it.w - .01) return 'That wall’s too short for it'; it.at = q.at; return null; }
      if (S.t === 'area') { if (!it.rect) return 'This one’s shape is set in the house file'; const L = (j) => this.H.site.areas.filter((a) => a !== it && a.rect).flatMap((a) => [a.rect[j], a.rect[j + 2]]); for (const j of [0, 1]) { const v = Plan.snap(it.rect[j] + d[j], L(j), it.rect[j]), m = v - it.rect[j]; it.rect[j] = v; it.rect[j + 2] = r2(it.rect[j + 2] + m); } return null; }
      const x = Plan.snap(it.x + d[0], [], it.x), y = Plan.snap(it.y + d[1], [], it.y); if (Array.isArray(it.to)) { it.to[0] = r2(it.to[0] + x - it.x); it.to[1] = r2(it.to[1] + y - it.y); } it.x = x; it.y = y; if (F && (it.t === 'walllight' || it.t === 'lantern' && it.out)) { const f = this.foot(it); Plan.against(F, it, [f[0], f[1], f[2], .01], .5); } if (F && HUNG.includes(it.t) && (!it.out || it.t === 'walllight')) this.hang(it); return null;
    }
    stop(undo) { const g = this.g; if (!g) return; cancelAnimationFrame(g.raf); if (g.on === 'drag' && g.base) { if (undo) this.H = JSON.parse(g.base); else if (JSON.stringify(this.H) !== g.base) { this.un.push(g.base); this.re = []; this.last = null; this.look(); } } this.ghost = null; }
    up(e, off) {
      this.ptr.delete(e.pointerId); if (this.pinch) { if (!this.ptr.size) this.pinch = 0; return; } const g = this.g; if (!g) return; this.g = g; if (g.raf && !off) { cancelAnimationFrame(g.raf); g.raf = 0; this.step(g); } this.stop(off); this.g = null;
      if (off) { this.draw(); return; } if (g.on === 'draw') { this.drawn(g.p, g.now || g.p); this.draw(); return; } if (g.on) { this.draw(); return; }
      if (this.tool) { if (this.tool.k === 'open' || this.tool.k === 'item') this.put(g.p); return; } if (g.hit && g.hit.t === 'grip') return; this.pick(g.hit);
    }
    key(e) {
      const typing = /INPUT|SELECT|TEXTAREA/.test(e.target.tagName), k = e.key; if ((e.ctrlKey || e.metaKey) && !typing && /^[zy]$/i.test(k)) { e.preventDefault(); this.act(k.toLowerCase() === 'y' || e.shiftKey ? 'redo' : 'undo'); return; } if (typing || e.target !== this.svg) return;
      if (k === 'Escape') { if (this.tool) this.act('cancel'); else this.pick(null); } else if ((k === 'Delete' || k === 'Backspace') && this.sel) { e.preventDefault(); this.remove(); }
      else if (k.startsWith('Arrow') && this.sel && this.sel.t !== 'room') { e.preventDefault(); const s = e.shiftKey ? .25 : .05, d = {ArrowLeft: [-s, 0], ArrowRight: [s, 0], ArrowUp: [0, s], ArrowDown: [0, -s]}[k]; this.change(() => { const it = this.thing(); if (this.sel.t === 'wall') return d[it.axis] ? this.push(it, r2(it.at + d[it.axis])) : undefined; return this.drag({hit: this.sel, p: [0, 0], now: d}) || undefined; }, 'key'); }
    }

    // ---------- drawing it ----------
    draw(panel = true) {
      if (!this.H) return; if (!this.cam) this.fit(); this.view(); const F = this.F, px = this.cam ? this.cam.w / (this.svg.clientWidth || 700) : .01, S = this.sel, on = (t, i) => S && S.t === t && (S.i === i || S.id === i && t === 'room'), P = (p) => `${r2(p[0])},${r2(-p[1])}`, pts = (L) => L.map(P).join(' '), out = [], B = '#1f6fd1';
      const step = this.cam && this.cam.w > 30 ? 5 : 1; out.push(`<defs><pattern id="ed-g" width="${step}" height="${step}" patternUnits="userSpaceOnUse"><path d="M${step} 0H0V${step}" fill="none" stroke="var(--text)" stroke-opacity=".13" stroke-width="${px}"/></pattern></defs><rect x="-300" y="-300" width="600" height="600" fill="url(#ed-g)"/>`);
      const text = (x, y, t, o = '') => `<text x="${r2(x)}" y="${r2(-y)}" font-size="${px * 13}" text-anchor="middle" fill="#1c2530" paint-order="stroke" stroke="#fff" stroke-width="${px * 3}" stroke-linejoin="round" font-family="system-ui" pointer-events="none" ${o}>${esc(t)}</text>`;
      const furn = (it, i) => { const sel = on('item', i); if (it.t === 'tree') { const r = (it.h || 4) * (it.kind === 'fir' ? .2 : .28); return {a: r * r * 4, s: `<g data-s="item|${i}" transform="translate(${it.x} ${r2(-it.y)})" style="cursor:move"><circle r="${r2(max(r, px * 11))}" fill="#4f7b3d" fill-opacity=".5" stroke="${sel ? B : '#33552a'}" stroke-width="${px * (sel ? 3 : 1)}"/><circle r="${r2(max(.07, px * 2))}" fill="#5b4330"/></g>`}; } const f = this.foot(it), c = /^#[0-9a-f]{6}$/i.test(it.c || '') ? it.c : it.t === 'rug' ? '#c9b79f' : '#b9c3cd', flat = it.t === 'rug' || it.t === 'stairwell'; return {a: (f[2] - f[0]) * (f[3] - f[1]) + (flat ? 99 : 0), s: `<g data-s="item|${i}" transform="translate(${it.x} ${r2(-it.y)}) rotate(${-(it.r || 0)})" style="cursor:move"><rect x="${f[0]}" y="${-f[3]}" width="${r2(f[2] - f[0])}" height="${r2(f[3] - f[1])}" rx=".04" fill="${c}" fill-opacity="${flat ? .45 : .85}" stroke="${sel ? B : '#3b4754'}" stroke-width="${px * (sel ? 3 : 1)}"/>${flat || Array.isArray(it.to) ? '' : `<path d="M${f[0]} ${-f[3] + px * 3}H${f[2]}" stroke="#1c2530" stroke-opacity=".55" stroke-width="${px * 3}"/>`}<rect x="${(f[0] + f[2]) / 2 - max(px * 11, (f[2] - f[0]) / 2)}" y="${-(f[1] + f[3]) / 2 - max(px * 11, (f[3] - f[1]) / 2)}" width="${max(px * 22, f[2] - f[0])}" height="${max(px * 22, f[3] - f[1])}" fill="transparent"/></g>`}; };
      const things = () => { const L = this.items.map(furn).sort((p, q) => q.a - p.a); out.push(...L.map((l) => l.s)); const it = S && S.t === 'item' && this.thing(); if (it) { out.push(text(it.x, it.y, it.name || NAMES[it.t] || it.t, `dy="${px * 4}"`)); if (Array.isArray(it.to)) out.push(this.grip(it.to, 'to', 0, px)); } };
      if (!F) {
        const s = this.H.site || {}, R = s.rect; if (R) out.push(`<rect x="${R[0]}" y="${-R[3]}" width="${R[2] - R[0]}" height="${R[3] - R[1]}" fill="#a9c987" fill-opacity=".45" stroke="#5d7a45" stroke-width="${px * 1.5}"/>`);
        (s.areas || []).forEach((a, i) => { const L = a.poly || a.rect && [[a.rect[0], a.rect[1]], [a.rect[2], a.rect[1]], [a.rect[2], a.rect[3]], [a.rect[0], a.rect[3]]]; if (!L) return; out.push(`<polygon data-s="area|${i}" points="${pts(L)}" fill="${a.c || (AREAS[a.t] || AREAS.lawn)[1]}" stroke="${on('area', i) ? B : '#6b6b60'}" stroke-width="${px * (on('area', i) ? 3 : 1)}"/>`); });
        for (const w of s.fences || []) if (Array.isArray(w.line)) out.push(`<path d="M${P(w.line.slice(0, 2))}L${P(w.line.slice(2))}" stroke="${w.t === 'wall' ? '#9a5a43' : '#7d5a36'}" stroke-width="${max(.08, px * 3)}" pointer-events="none"/>`); for (const h of s.hedges || []) out.push(`<path d="M${P(h)}L${P(h.slice(2))}" stroke="#4f7b3d" stroke-opacity=".7" stroke-width="${h[5] || .8}" stroke-linecap="round" pointer-events="none"/>`);
        for (const b of Plan.buildings(this.H)) for (const r of b.floors[0].rooms) out.push(`<polygon points="${pts(r.poly)}" fill="#8c96a1" stroke="#8c96a1" stroke-width=".26" pointer-events="none"/>`); out.push(text(...Plan.middle(this.H.floors[0].rooms.flatMap((r) => r.poly).length ? this.box4(this.H.floors[0]) : [[0, 0]]), this.H.name || 'House')); things();
        const a = S && S.t === 'area' && this.thing(); if (a && a.rect) for (let i = 0; i < 4; i++) out.push(this.grip([a.rect[i & 1 ? 2 : 0], a.rect[i & 2 ? 3 : 1]], 'area', i, px));
      } else {
        const tone = (window.HouseView && HouseView.floors) || {}; for (const r of F.rooms) out.push(`<polygon data-s="room|${r.id}" points="${pts(r.poly)}" fill="${r.floorColor || tone[r.floor] || '#dcd6cb'}" fill-opacity="${on('room', r.id) ? 1 : .75}"/>`); things();
        const W = Plan.walls(F); for (const w of W) { const inn = w.rooms.length > 1; out.push(`<path d="M${P(w.a)}L${P(w.b)}" stroke="#3d4855" stroke-width="${inn ? .12 : .26}" stroke-linecap="square" pointer-events="none"/>`); }
        const run = S && S.t === 'wall' && this.thing(); if (run) { const a = run.axis ? [run.lo, run.at] : [run.at, run.lo], b = run.axis ? [run.hi, run.at] : [run.at, run.hi]; out.push(`<path d="M${P(a)}L${P(b)}" stroke="${B}" stroke-width="${max(.2, px * 6)}" stroke-linecap="square" pointer-events="none"/>`); }
        for (const w of W) { const ax = abs(w.a[0] - w.b[0]) < EPS ? 0 : abs(w.a[1] - w.b[1]) < EPS ? 1 : -1, m = [(w.a[0] + w.b[0]) / 2, (w.a[1] + w.b[1]) / 2]; out.push(`<path data-s="${ax < 0 ? `slant|${w.rooms[0].id}` : `wall|${ax}|${w.a[ax]}|${m[1 - ax]}`}" d="M${P(w.a)}L${P(w.b)}" stroke="transparent" stroke-width="${max(.26, px * 22)}" style="cursor:${ax === 0 ? 'ew-resize' : ax === 1 ? 'ns-resize' : 'pointer'}"/>`); }
        const loose = new Set(Plan.loose(F)); (F.openings || []).forEach((o, i) => { const w = W.slice().sort((a, b) => Plan.off(o.at, a.a, a.b) - Plan.off(o.at, b.a, b.b))[0]; if (!w) return; const l = hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]), u = [(w.b[0] - w.a[0]) / l, (w.b[1] - w.a[1]) / l], a = [o.at[0] - u[0] * o.w / 2, o.at[1] - u[1] * o.w / 2], b = [o.at[0] + u[0] * o.w / 2, o.at[1] + u[1] * o.w / 2], t = w.rooms.length > 1 ? .12 : .26, c = loose.has(o) ? '#d3362a' : on('open', i) ? B : o.k === 'window' ? '#5aa5e0' : ['gap', 'arch'].includes(o.k) ? '#ece9e2' : '#c98a4b'; out.push(`<g data-s="open|${i}" style="cursor:move"><path d="M${P(a)}L${P(b)}" stroke="#fff" stroke-width="${t + .02}"/><path d="M${P(a)}L${P(b)}" stroke="${c}" stroke-width="${o.k === 'window' ? t * .5 : t * .75}"/><path d="M${P(a)}L${P(b)}" stroke="transparent" stroke-width="${max(.3, px * 26)}"/></g>`); });
        for (const r of F.rooms) { const m = Plan.middle(r.poly), z = Plan.size(F, r), b = Plan.box(r.poly); if (S && S.t === 'item' && this.thing() && hypot(this.thing().x - m[0], this.thing().y - m[1]) < px * 40) continue; out.push(text(m[0], m[1], (r.name || r.id).length * px * 7 > b[2] - b[0] ? (r.name || r.id).slice(0, max(3, round((b[2] - b[0]) / px / 7) - 1)) + '…' : r.name || r.id, 'font-weight="600"')); if (b[2] - b[0] > px * 84 && b[3] - b[1] > px * 44) out.push(text(m[0], m[1] - px * 17, Plan.square(r.poly) ? `${z[0].toFixed(2)} × ${z[1].toFixed(2)} m` : `${(abs(Plan.area(r.poly)) * .92).toFixed(1)} m²`)); }
        const room = S && S.t === 'room' && this.thing(); if (room) { out.push(`<polygon points="${pts(room.poly)}" fill="none" stroke="${B}" stroke-width="${px * 3}" pointer-events="none"/>`); room.poly.forEach((p, i) => out.push(this.grip(p, 'corner', i, px))); }
      }
      if (this.ghost) { const g = this.ghost; out.push(`<rect x="${g[0]}" y="${-g[3]}" width="${g[2] - g[0]}" height="${g[3] - g[1]}" fill="${B}" fill-opacity=".25" stroke="${B}" stroke-width="${px * 2}"/>`, text((g[0] + g[2]) / 2, (g[1] + g[3]) / 2, `${(g[2] - g[0]).toFixed(1)} × ${(g[3] - g[1]).toFixed(1)} m`)); }
      this.svg.innerHTML = out.join(''); this.svg.classList.toggle('draw', !!this.tool); if (panel) this.side();
    }
    box4(F) { const b = Plan.box(F.rooms.flatMap((r) => r.poly)); return [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]]; }
    grip(p, k, i, px) { return `<g data-s="grip|${k}|${i}" style="cursor:move"><circle cx="${p[0]}" cy="${r2(-p[1])}" r="${px * 15}" fill="transparent"/><circle cx="${p[0]}" cy="${r2(-p[1])}" r="${px * 6}" fill="#fff" stroke="#1f6fd1" stroke-width="${px * 2.5}"/></g>`; }

    // ---------- the panel ----------
    side() {
      const H = this.H, F = this.F, s = this.sel, it = this.thing(), opts = (O, v) => Object.entries(O).map(([k, n]) => `<option value="${esc(k)}"${String(v) === k ? ' selected' : ''}>${esc(Array.isArray(n) ? n[0] : n)}</option>`).join('');
      const list = [...Plan.floors(H).map(({B, F}) => [F.id, (F.name || F.id) + (B !== H && B.floors.length > 1 && B.name ? ` (${B.name})` : '')]), [GAR, 'Garden']]; this.fsel.innerHTML = list.map(([k, n]) => `<option value="${k}"${k === this.floor ? ' selected' : ''}>${esc(n)}</option>`).join('');
      const grp = (n, L, k) => `<optgroup label="${n}">${Object.entries(L).map(([t, v]) => `<option value="${k}:${t}">${esc(Array.isArray(v) ? v[0] : v)}</option>`).join('')}</optgroup>`, add = '<option value="">Add…</option>' + (F ? '<option value="room">Room</option>' + grp('Doors and windows', OPEN, 'open') + Object.entries(ITEMS).map(([n, L]) => grp(n, L, 'item')).join('') : grp('Ground', AREAS, 'area') + Object.entries(GARDEN).map(([n, L]) => grp(n, L, 'item')).join('')); if (this.asel._was !== add) { this.asel._was = add; this.asel.innerHTML = add; }
      const dis = (d, off) => { this.box.querySelector(`[data-do=${d}]`).disabled = off; }, dirty = this.dirty; dis('undo', !this.un.length); dis('redo', !this.re.length); dis('save', !dirty); dis('discard', !dirty);
      const num = (f, n, v, o = '') => `<label>${n}<input type="number" step="0.05" data-f="${f}" value="${v === undefined ? '' : r2(v)}" ${o}></label>`, txt = (f, n, v, o = '') => `<label class="wide">${n}<input type="text" maxlength="60" data-f="${f}" value="${esc(v)}" ${o}></label>`, col = (f, n, v) => `<label>${n}<input type="color" data-f="${f}" value="${/^#[0-9a-f]{6}$/i.test(v || '') ? v : '#cccccc'}"></label>`, pick = (f, n, O, v, c = '') => `<label class="${c}">${n}<select data-f="${f}">${opts(O, v)}</select></label>`, tick = (f, n, v) => `<label class="wide" style="display:flex;gap:9px;align-items:center;font-size:14px;color:var(--text)"><input type="checkbox" data-f="${f}" ${v ? 'checked' : ''} style="width:20px;min-height:20px;height:20px;margin:0;padding:0;flex:none">${n}</label>`, btn = (d, n, v = '', c = '') => `<button class="btn small ${c}" data-do="${d}" data-v="${esc(v)}">${n}</button>`;
      let h; if (this.tool) h = `<h2>${this.tool.k === 'room' ? 'New room' : esc(this.tool.k === 'open' ? OPEN[this.tool.t][0] : this.tool.k === 'area' ? AREAS[this.tool.t][0] : NAMES[this.tool.t])}</h2><p>${this.hint()}.${this.tool.k === 'room' ? ' Its corners jump to the walls nearby, so the rooms join up.' : ''}</p><div class="ed-b">${btn('cancel', 'Cancel')}</div>`;
      else if (it && s.t === 'room') { const z = Plan.size(F, it); h = `<h2>Room</h2><div class="ed-f">${txt('name', 'Name', it.name || it.id)}${Plan.square(it.poly) ? num('wide', 'Width inside, m', z[0], 'min="0.5"') + num('deep', 'Depth inside, m', z[1], 'min="0.5"') : ''}${pick('floor', 'Floor', FLOORING, it.floor || 'oak')}${col('wall', 'Walls', it.wall || '#efece4')}</div><p>${Plan.square(it.poly) ? 'A new width moves its right wall, a new depth its back wall. Or drag' : 'Drag'} a wall or a corner.</p><div class="ed-b">${btn('splitx', 'Split left and right')}${btn('splity', 'Split front and back')}${btn('link', 'Choose its lights', 'rooms')}${btn('delete', 'Delete')}${btn('none', 'Done')}</div>`; }
      else if (it && s.t === 'wall') h = `<h2>${it.outer ? 'Outside wall' : 'Wall'}</h2><p style="margin-top:0">${(it.hi - it.lo).toFixed(2)} m long. Drag it, or move it with the arrow keys: its doors and what stands against it go too.</p><div class="ed-f" style="margin-top:10px">${num('at', it.axis ? 'From the front, m' : 'From the left, m', it.at)}${it.outer && this.B.floors.length > 1 ? tick('all', 'Move it on every floor', this.all) : ''}</div><div class="ed-b">${btn('tool', 'Add a window', 'open:window')}${btn('tool', 'Add a door', 'open:door')}${btn('none', 'Done')}</div>`;
      else if (it && s.t === 'open') h = `<h2>${esc(it.name || OPEN[it.k]?.[0] || it.k)}</h2><div class="ed-f">${pick('k', 'Kind', OPEN, it.k)}${num('w', 'Width, m', it.w, 'min="0.3"')}${it.k === 'window' ? num('sill', 'Bottom, m up', it.sill ?? .95) + num('head', 'Top, m up', it.head ?? 2.1) + num('cols', 'Panes across', it.cols || 1, 'min="1" max="8" style="--s:1"').replace('step="0.05"', 'step="1"') : ''}${['door', 'front'].includes(it.k) ? pick('hinge', 'Hinges', {'': 'One side', b: 'The other side'}, it.hinge || '') + pick('swing', 'Opens', {'': 'One way', '-': 'The other way'}, it.swing || '') : ''}${['door', 'front', 'garage'].includes(it.k) ? col('color', 'Colour', it.color || '#f4f2ec') : ''}${['door', 'front'].includes(it.k) ? tick('wreath', 'A wreath on it at Christmas', !!it.wreath) : ''}${txt('name', 'Name (if you like)', it.name || '', 'placeholder="As its room and side"')}</div><p>Drag it along the wall, or to another.</p><div class="ed-b">${['gap', 'arch'].includes(it.k) ? '' : btn('link', it.k === 'window' ? 'Choose its sensor or blind' : 'Choose its sensor', 'parts')}${btn('delete', 'Delete')}${btn('none', 'Done')}</div>`;
      else if (it && s.t === 'item' && it.t === 'tree') { const k = it.kind || 'oak', bare = this.items.filter((t) => t.t === 'tree' && t !== it && t.kind === 'bare').length, some = KINDS['With the seasons']; h = `<h2>${esc(some[k] ? some[k].split(',')[0] : KINDS['The same all year'][k] || 'Tree')}</h2><div class="ed-f"><label class="wide">Kind<select data-f="kind">${Object.entries(KINDS).map(([n, O]) => `<optgroup label="${n}">${opts(O, k)}</optgroup>`).join('')}</select></label>${num('h', 'Height, m', it.h || 4)}${pick('ason', 'Show the trees in', WHEN, this.on || '')}</div><p>${some[k] ? 'Its leaves come out, turn and fall by the date, by themselves.' : 'It looks the same all year.'}</p><div class="ed-b">${bare && some[k] ? btn('alike', bare === 1 ? 'Change the other bare tree to this' : `Change the other ${bare} bare trees to this`, 'bare', 'primary') : ''}${btn('copy', 'Copy')}${btn('delete', 'Delete')}${btn('none', 'Done')}</div>`; }
      else if (it && s.t === 'item') { const f = this.foot(it), link = it.t === 'aircon' ? ['climate', 'Choose its thermostat'] : ['tv', 'curtains', 'bin'].includes(it.t) ? ['parts', 'Choose what works it'] : it.t === 'battery' ? ['energy', 'Choose its readings'] : it.t === 'car' && it.id ? ['cars', 'Choose its sensors'] : it.id && LAMPS.includes(it.t) || it.id && it.out ? ['rooms', 'Choose what works it'] : null, mates = it.id && LAMPS.includes(it.t) ? this.lit().filter((o) => o.id === it.id).length : 0, share = mates && this.switches(it).length ? this.switches(it) : null, tones = !it.colors ? '' : Object.keys(COLOURS).find((k) => k && JSON.stringify(COLOURS[k][1]) === JSON.stringify(it.colors)) || 'own', own = it.id || it.name || ['bin', 'tv', 'curtains'].includes(it.t); h = `<h2>${esc(it.name || NAMES[it.t] || it.t)}</h2><div class="ed-f">${own ? txt('name', 'Name', it.name || '') : ''}${share ? pick('with', 'Switched', {'': 'On its own', ...Object.fromEntries(share.map((o) => [o.id, `With ${o.name || o.id}`]))}, share.some((o) => o.id === it.id) ? it.id : '', 'wide') : ''}${F && it.out && ['walllight', 'lantern'].includes(it.t) ? pick('style', 'Style', {lantern: 'Lantern', walllight: 'Two small shades'}, it.t, 'wide') : ''}${it.t === 'stairs' ? num('w', 'Width, m', it.w || .85) + num('run', 'Length, m', it.run) : it.t === 'stringlights' ? num('z0', 'Height, m', it.z0 ?? 2.3) : it.t === 'fairylights' ? tick('along.roof', 'Along the roof', (it.along || []).includes('roof')) + tick('along.left', 'Down the left corner', (it.along || []).includes('left')) + tick('along.right', 'Down the right corner', (it.along || []).includes('right')) : it.t === 'garland' ? num('z0', 'Height here, m', it.z0 ?? 1.2) + num('z1', 'Height at its end, m', (it.to || [])[2] ?? it.z0 ?? 1.2) + num('sag', 'Droops, m', it.sag ?? .12) : it.t === 'curtains' ? num('w', 'Width, m', it.w || 1.8) + num('z0', 'Bottom, m up', it.z0 ?? .7) + num('z1', 'Top, m up', it.z1 || 2.25) : it.t === 'walllight' ? num('z0', 'Height, m', it.z0 || 1.65) : ['postlight', 'lantern'].includes(it.t) ? num('h', 'Height, m', it.h || (it.t === 'lantern' ? 1.9 : .9)) : num('w', 'Width, m', it.w || f[2] - f[0]) + num('d', 'Depth, m', it.d || f[3] - f[1]) + num('h', 'Height, m', it.h || f[4])}${['stringlights', 'garland', 'fairylights', 'xmastree'].includes(it.t) ? '' : num('r', 'Turned, degrees', it.r || 0).replace('step="0.05"', 'step="5"')}${it.t === 'fairylights' ? '' : col('c', 'Colour', it.c || {xmastree: '#2f5c3a', garland: '#33603d', pumpkin: '#d9731f', snowman: '#b3262e'}[it.t])}${['xmastree', 'garland', 'fairylights'].includes(it.t) ? pick('colors', 'Bulbs', {...COLOURS, ...(tones === 'own' ? {own: 'As the house file has them'} : {})}, tones) : ''}${DECO.includes(it.t) ? pick('season', 'Up at', it.when ? {'': `${it.when.join(' to ')}`, ...SEASON} : SEASON, it.when ? '' : it.season || (it.t === 'pumpkin' ? 'halloween' : 'christmas'), 'wide') : ''}</div><div class="ed-b">${['stringlights', 'garland', 'fairylights', 'xmastree'].includes(it.t) ? '' : btn('turn', 'Turn left', 90) + btn('turn', 'Turn right', -90)}${F && (!it.out || it.t === 'walllight') && !['stairs', 'stairwell', 'rug', 'garland'].includes(it.t) ? btn('against', 'Against the wall') : ''}${F && it.t === 'curtains' ? btn('drape', 'Fit the doors and windows') : ''}${btn('copy', 'Copy')}${btn('delete', 'Delete')}${btn('none', 'Done')}${link ? btn('link', link[1], link[0], 'primary') : ''}</div>${mates && !DECO.includes(it.t) ? '<details class="howto"><summary>How to connect it</summary><dl><dt>To a switch</dt><dd>Name it, press <b>Save</b>, then <b>Choose what works it</b>.</dd><dt>More on the same switch</dt><dd>Press <b>Copy</b> for another beside it, or tap a light that’s there and set <b>Switched</b> to go with this one.</dd><dt>On a different switch</dt><dd>Set <b>Switched</b> to <b>On its own</b> and give it a name. Others can then go with it.</dd></dl></details>' : ''}${mates > 1 ? `<p>${mates} lights on one switch: they share a name, and are chosen once in Settings.</p>` : ''}${it.id ? `<p>${DECO.includes(it.t) ? 'It’s always shown here. With nothing chosen to switch its lights, they’re lit after dark.' : ''}</p>` : ''}`; }
      else if (it && s.t === 'area') h = `<h2>${esc((AREAS[it.t] || ['Ground'])[0])}</h2><div class="ed-f">${pick('t', 'Kind', AREAS, it.t, 'wide')}${it.rect ? num('x0', 'Left, m', it.rect[0]) + num('x1', 'Right, m', it.rect[2]) + num('y0', 'Front, m', it.rect[1]) + num('y1', 'Back, m', it.rect[3]) : ''}</div><p>Drag it, or its corners.</p><div class="ed-b">${btn('delete', 'Delete')}${btn('none', 'Done')}</div>`;
      else if (F) {
        const B = this.B, r = Plan.roof(B, F), top = !B.floors.some((f) => (f.z || 0) > (F.z || 0)), more = (B.roofs || []).filter((q) => q.over === F.id && q !== r && ['lean', 'frontgable'].includes(q.t)).length;
        h = `<h2>${esc(F.name || F.id)}</h2><p style="margin:0 0 10px">Tap a room, a wall, a door or a piece of furniture to change it.</p><div class="ed-list">${F.rooms.map((q) => { const z = Plan.size(F, q); return `<button data-do="room" data-v="${q.id}">${esc(q.name || q.id)}<span>${Plan.square(q.poly) ? `${z[0].toFixed(2)} × ${z[1].toFixed(2)} m` : `${(abs(Plan.area(q.poly)) * .92).toFixed(1)} m²`}</span></button>`; }).join('')}</div><div class="ed-b">${btn('tool', 'Add a room', 'room', 'primary')}</div>
          <h3>This floor</h3><div class="ed-f">${txt('f.name', 'Name', F.name || F.id)}${num('f.height', 'Ceiling, m', F.height || 2.45)}${pick('f.skin', 'Outside walls', {brick: 'Brick', render: 'Render', timber: 'Timber', plain: 'Plain'}, F.skin || 'brick')}</div>
          ${top || r ? `<h3>Roof${top ? '' : ' over it'}</h3><div class="ed-f">${pick('roof', 'Shape', {gable: 'Gable', hip: 'Hipped', flat: 'Flat', none: more ? 'As the house file has it' : 'None'}, r ? r.t : 'none')}${r ? r.t === 'flat' ? num('r.parapet', 'Parapet, m', r.parapet || 0, 'min="0"') : num('r.rise', 'Rises, m', r.ridge - r.eaves) + pick('r.axis', 'Ridge runs', {x: 'Left to right', y: 'Front to back'}, r.axis || (r.t === 'hip' && r.rect[3] - r.rect[1] > r.rect[2] - r.rect[0] ? 'y' : 'x')) : ''}</div>${r ? `<div class="ed-b">${btn('fitroof', 'Fit it to the walls')}</div>` : ''}` : ''}
          <h3>The house</h3><div class="ed-f">${col('h.brick', 'Brick', H.brick || '#b4573c')}${col('h.tiles', 'Roof tiles', H.tiles || '#6a4a3c')}</div><div class="ed-b">${top && !F.attic && B === H ? btn('addfloor', 'Add a floor on top') : ''}${top && (B !== H || B.floors.length > 1) ? btn('dropfloor', B === H ? 'Take this floor off' : 'Delete this building') : ''}${btn('building', 'Add a garage or shed')}${btn('new', 'Start a new house')}</div>`;
      } else h = `<h2>Garden</h2><p style="margin-top:0">Tap something to move or change it, or pick what to add at the top. Fences and hedges are as the house file has them.</p>`;
      if (this.panel._was !== h) { this.panel._was = h; this.panel.innerHTML = h; }
    }
    // The house in 3D, a moment after a change
    look(now) {
      clearTimeout(this.lt); this.lt = setTimeout(() => {
        const at = this.box.querySelector('.ed-3d'); if (!window.HouseView || !at.clientWidth) return; const v = this.v3 = this.v3 || new HouseView(at, {plain: true, decor: 'on', onlost: () => { v.destroy(); this.v3 = null; this.look(true); }}), id = this.floor === GAR ? 'house' : this.floor, was = v.house && v.view === id ? {yaw: v.to.yaw, pitch: v.to.pitch, zoom: v.zoom, pan: v.pan.slice()} : null;
        v.setSun({mode: 'day', facing: 0}); v.treesOn(this.on); try { v.setHouse(Plan.clean(this.H)); } catch (e) { console.error(e); return; } if (!was) v.show(id, null, true); else { v.zoom = was.zoom; v.pan = was.pan; v.to.yaw = was.yaw; v.to.pitch = was.pitch; v.aim(); v.cam = {...v.to}; v.wake(); }
        const it = this.floor === GAR && this.thing(); if (it && it.t === 'tree') { const h = it.h || 4; Object.assign(v.to, {x: it.x, y: it.y, z: h * .45, dist: h * 1.7 + 3, pitch: .3}); v.cam = {...v.to}; v.wake(); }   // (a close look at the tree chosen)
      }, now ? 30 : 350);
    }
  }
  window.HouseEditor = HouseEditor;
})();
