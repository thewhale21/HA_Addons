// The editor's sums (src/static/editor.js), run by test_editor.py: node tests/plan.test.js
const P = require('../src/static/editor.js'), A = require('assert'), fs = require('fs'), path = require('path');
const sample = () => JSON.parse(fs.readFileSync(path.join(__dirname, '../src/sample_house.json'), 'utf8')), foot = () => [-.5, -.4, .5, .4];
const T = {
  'a wall moves with what is on it, on both sides'() {
    const H = P.fresh(), F = H.floors[0], two = P.split(H, F, F.rooms[0], 0, 4.5); two.name = 'Kitchen'; F.openings.push({k: 'door', at: [4.5, 3], w: .8}); F.items.push({t: 'sofa', x: 4.94, y: 5, r: 90}, {t: 'bed', x: 7, y: 5});
    const g = P.run(F, 0, 4.5, 3); A(!g.outer); P.moveRun(H, F, g, 5, foot);
    A.deepEqual(F.rooms.map((r) => P.box(r.poly)), [[.13, .13, 5, 6.87], [5, .13, 7.87, 6.87]]); A.deepEqual(F.openings.pop().at, [5, 3]); A.equal(F.items[0].x, 5.44); A.equal(F.items[1].x, 7); A.deepEqual(H.roofs[0].rect, [0, 0, 8, 7]); A.equal(P.fault(F), null);
  },
  'an outside wall takes the roof with it'() { const H = P.fresh(), F = H.floors[0]; P.moveRun(H, F, P.run(F, 1, 6.87, 2), 8.87, foot); A.deepEqual(H.roofs[0].rect, [0, 0, 8, 9]); A.deepEqual(P.size(F, F.rooms[0]).map((v) => Math.round(v * 100)), [748, 848]); },
  'a wall that ends on another keeps meeting it'() {
    const H = P.fresh(), F = H.floors[0], b = P.split(H, F, F.rooms[0], 0, 4), c = P.split(H, F, b, 1, 3); A.equal(F.rooms.length, 3); P.moveRun(H, F, P.run(F, 0, 4, 1), 3, foot); A(P.walls(F).filter((w) => w.rooms.length === 2).length === 3); A.equal(P.box(c.poly)[0], 3); A.equal(new Set(F.rooms.map((r) => r.id)).size, 3);
  },
  'rooms cannot overlap or vanish'() { const H = P.fresh(), F = H.floors[0], was = P.fresh().floors[0]; P.split(H, F, F.rooms[0], 0, 4); F.rooms[1].poly[0][0] = 3; A.match(P.fault(F), /overlap/); const G = P.fresh().floors[0]; P.moveRun(P.fresh(), G, P.run(G, 0, 7.87, 1), .2, foot); A.match(P.fault(G, was), /small/); },
  'an L-shaped room is split where it can be, and its party wall stays one'() {
    const H = P.fresh(), F = H.floors[0], r = F.rooms[0]; r.poly = [[0, 0], [6, 0], [6, 3], [3, 3], [3, 6], [0, 6]]; r.skin = {0: 'render', 5: 'party'}; const two = P.split(H, F, r, 1, 2); A(two); A.equal(Math.round((P.area(r.poly) + P.area(two.poly)) * 100), 2700);
    for (const q of [r, two]) { const [k] = Object.entries(q.skin).find(([, v]) => v === 'party'); A.equal(q.poly[k][0], 0); A.equal(q.poly[(+k + 1) % q.poly.length][0], 0); } A.equal(two.skin[0] === 'render' && two.poly[0][1] === 0, false);
    const U = P.fresh(); U.floors[0].rooms[0].poly = [[0, 0], [6, 0], [6, 6], [4, 6], [4, 2], [2, 2], [2, 6], [0, 6]]; A.equal(P.split(U, U.floors[0], U.floors[0].rooms[0], 1, 4), null);
  },
  'a door goes on the nearest wall, clear of its ends'() { const F = P.fresh().floors[0]; A.deepEqual(P.place(F, [.3, .5], 1).at, [.13, .78]); A.deepEqual(P.place(F, [5.02, 6.7], 1.2).at, [5, 6.87]); A.equal(P.place(F, [4, 3.5], 1), null); A.equal(P.place(F, [4, 0], 20).w, 7.44); },
  'what hangs at a window'() {
    const F = P.fresh().floors[0], foot = () => [-.8, -.05, .8, .05, 2]; F.openings = [{k: 'window', at: [2, 6.87], w: 1}, {k: 'window', at: [3.2, 6.87], w: 1}, {k: 'window', at: [6, 6.87], w: 1}]; F.items = []; const [a, b, c] = F.openings;
    A.equal(P.cover(F, c), 'blind'); P.setCover(F, c, 'curtains', foot); A.equal(F.items.length, 1); A.equal(F.items[0].x, 6); A.equal(P.cover(F, c), 'curtains'); P.setCover(F, c, 'both', foot); A.equal(F.items.length, 1); A.equal(P.cover(F, c), 'both'); P.setCover(F, c, 'none', foot); A.equal(F.items.length, 0); A.equal(P.cover(F, c), 'none');
    P.setCover(F, a, 'curtains', foot); A.equal(P.cover(F, b), 'curtains'); A.match(P.setCover(F, a, 'none', foot), /beside it/); A.equal(F.items.length, 1);
  },
  'trees follow the year'() {
    const vm = require('vm'), w = {HTMLElement: class {}, customElements: {define() {}, get() {}}, document: {createElement: () => ({getContext: () => null, style: {}})}, matchMedia: () => ({matches: false}), console, performance}; w.window = w; vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/static/house-view-card.js'), 'utf8'), w); const on = w.HouseView.treeNow;
    for (const k of ['oak', 'beech', 'maple', 'birch', 'cherry', 'apple']) { A.equal(on(k, '01-15').out, 0, k); A.equal(on(k, '07-01').out, 1, k); A.equal(on(k, '07-01').turned, 0); A.equal(on(k, '12-31').out, 0); A(on(k, '11-05').turned > .7, k); A.equal(on(k, '02-29').out, 0); }
    A.equal(on('cherry', '04-10').bloom, 1); A.equal(on('cherry', '07-01').bloom, 0); A.equal(on('apple', '09-15').fruit, 1); A(on('maple', '11-12').down > .5 && !on('maple', '07-01').down && on('maple', '02-01').down === 0);
  },
  'appliances keep their sensors as they move'() {
    const H = P.fresh(), F = H.floors[0]; F.items.push({t: 'units', x: 2, y: 3, w: 2, has: [['washer', -.3], ['washer', .3]]}, {t: 'vacuum', x: 1, y: 1}, {t: 'units', x: 5, y: 3, w: 2}); const old = P.keys(H).map(([o, k]) => (o._k = k)); A.deepEqual(old.slice(-2), ['ground/units/2/3', 'ground/vacuum/1/1']);
    const N = JSON.parse(JSON.stringify(H)); N.floors[0].items[0].x = 2.5; N.floors[0].items.splice(1, 1); A.deepEqual(P.follow(N, {'ground/units/2/3/washer-1': {run: 'a'}, 'ground/units/2/3/washer-2': {run: 'b'}, 'ground/vacuum/1/1': {robot: 'v'}}, old), {'ground/units/2.5/3/washer-1': {run: 'a'}, 'ground/units/2.5/3/washer-2': {run: 'b'}});
  },
  'how long is left, whatever its sensor says'() {
    const vm = require('vm'), w = {HTMLElement: class {}, customElements: {define() {}, get() {}}, document: {createElement: () => ({getContext: () => null, style: {}})}, matchMedia: () => ({matches: false}), console, performance}; w.window = w; vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/static/house-view-card.js'), 'utf8'), w);
    const left = (state, unit) => { const [m] = w.HouseView.readMachines([{key: 'k', t: 'washer', e: {run: 'sensor.r', left: 'sensor.l'}}], {'sensor.l': {state, attributes: {unit_of_measurement: unit}}}, {k: {run: true, since: 1, done: null}}); return m.end === null ? null : Math.round((m.end - Date.now()) / 6e4); };
    A.equal(left('42', 'min'), 42); A.equal(left('42'), 42); A.equal(left('1.5', 'h'), 90); A.equal(left('600', 's'), 10); A.equal(left('1:23'), 83); A.equal(left('01:23:30'), 83); A.equal(left(new Date(Date.now() + 36e5).toISOString()), 60); A.equal(left('2020-01-01T00:00:00Z'), null); for (const s of ['unknown', 'unavailable', '', '-', 'soon']) A.equal(left(s), null);
    const [v] = w.HouseView.readMachines([{key: 'v', t: 'vacuum', e: {robot: 'vacuum.d'}}], {'vacuum.d': {state: 'cleaning', attributes: {battery_level: 71}}}, undefined); A.deepEqual([v.state, v.battery, v.missing, v.run], ['cleaning', 71, false, null]); A.equal(w.HouseView.readMachines([{key: 'v', t: 'vacuum', e: {room: 'sensor.x'}}], {})[0].missing, true); A.equal(w.HouseView.readMachines(undefined, {}).length, 0);
  },
  'everything in the Add list can be drawn, at any size'() {
    const vm = require('vm'), w = {HTMLElement: class {}, customElements: {define() {}, get() {}}, document: {createElement: () => ({getContext: () => null, style: {}})}, matchMedia: () => ({matches: false}), console, performance}; w.window = w; vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/static/house-view-card.js'), 'utf8'), w); const foot = w.HouseView.foot;
    const src = fs.readFileSync(path.join(__dirname, '../src/static/editor.js'), 'utf8'), list = (n) => Object.values(vm.runInNewContext('(' + src.match(new RegExp('const ' + n + ' = ({[\\s\\S]*?});'))[1] + ')')).flatMap((g) => Object.keys(g)), all = [...new Set([...list('ITEMS'), ...list('GARDEN')])]; A(all.length > 60);
    const needs = {units: {w: 2}, wallunits: {w: 2}, stairs: {run: 3, rise: 2.6, n: 13}, stairwell: {w: .9, d: 2}, fairylights: {along: []}};
    for (const t of all) for (const o of [{}, {w: .4, d: .4, h: .5}, {w: 4, d: 3, h: 3}]) { if (['stairs', 'stairwell'].includes(t) && o.w) continue; const f = foot({t, x: 3, y: 2, ...needs[t], ...o}); A(f && [...f].every(Number.isFinite), t + JSON.stringify(o)); }
    for (const o of [{t: 'car', kind: 'van', windows: 1}, {t: 'shower', side: 'r', w: 1.5}, {t: 'gardensofa', chaise: 'r'}, {t: 'hottub', cover: 1}, {t: 'trampoline', net: 0}, {t: 'bench', back: 1}, {t: 'pergola', plants: 1}]) A([...foot({x: 0, y: 0, ...o})].every(Number.isFinite), o.t);
  },
  'trees in the house file can be changed'() { const H = {site: {trees: [[1, 2, 5, 'bare'], [3, 4]], items: [{t: 'bbq', x: 0, y: 0}]}}; P.plant(H); A.deepEqual(H.site, {items: [{t: 'bbq', x: 0, y: 0}, {t: 'tree', kind: 'bare', x: 1, y: 2, h: 5}, {t: 'tree', kind: 'tree', x: 3, y: 4, h: 4}]}); P.plant(H); A.equal(H.site.items.length, 3); P.plant({}); },
  'curtains go across doors and windows side by side'() {
    const F = P.fresh().floors[0]; F.openings = [{k: 'window', at: [2.2, 6.87], w: .5, sill: .2, head: 2.08}, {k: 'french', at: [3.4, 6.87], w: 1.75}, {k: 'window', at: [4.5, 6.87], w: .36, sill: .2, head: 2.08}, {k: 'window', at: [6.5, 6.87], w: 1}];
    const c = {t: 'curtains', x: 3, y: 6.6, w: 1.6}; A.equal(P.drape(F, c), 3); A(Math.abs(c.x - 3.315) < .006); A.deepEqual([c.y, c.w, c.z0, c.z1], [6.6, 3.03, .03, 2.22]);
    const d = {t: 'curtains', x: 6.4, y: 6.6}; A.equal(P.drape(F, d), 1); A.deepEqual([d.x, d.w, d.z0], [6.5, 1.3, .85]); A.equal(P.drape(F, {x: 4, y: 3}), null); A.equal(P.drape(F, {x: .3, y: 3}), null);
  },
  'furniture stands with its back to a wall'() { const F = P.fresh().floors[0]; for (const [x, y, r, at] of [[1, 3, 90, [.67, 3]], [4, 6, 0, [4, 6.33]], [4, 1, 180, [4, .67]], [7, 3, -90, [7.33, 3]]]) { const it = {t: 'sofa', x, y}; P.against(F, it, [-.5, -.4, .5, .4]); A.equal(Math.abs(it.r), Math.abs(r)); A.deepEqual([it.x, it.y], at); if (Math.abs(r) === 90) A.equal(it.r, r); } const c = {t: 'curtains', x: 2, y: .3}; P.hang(F, c); A.equal(c.ext, 1); },
  'a wall light outside is fixed to the wall, one inside is hung on it'() { const F = P.fresh().floors[0], f = [-.12, -.13, .12, 0], o = {t: 'walllight', x: 8.3, y: 3}, i = {t: 'walllight', x: 7.5, y: 3}; for (const l of [o, i]) { P.against(F, l, f); P.hang(F, l); } A.deepEqual([o.out, o.ext, o.x, o.r], [1, undefined, 8.01, 90]); A.deepEqual([i.out, i.ext, i.r], [undefined, 1, -90]); o.x = 7.5; P.hang(F, o); A.deepEqual([o.out, o.ext], [undefined, 1]); },
  'taking out a room takes what was only its own'() { const H = P.fresh(), F = H.floors[0], b = P.split(H, F, F.rooms[0], 0, 5); F.openings.push({k: 'door', at: [5, 3], w: .8}); F.items.push({t: 'bed', x: 6, y: 3}, {t: 'sofa', x: 2, y: 3}); P.drop(F, b); A.deepEqual(F.openings.map((o) => o.at[0]), [4, 1.8, 5]); A.deepEqual(F.items.map((i) => i.t), ['sofa']); },
  'a floor on top lifts the roof, and taking it off puts it back'() { const H = P.fresh(), G = P.addFloor(H, H), r = H.roofs[0]; A.deepEqual([r.over, r.eaves, r.ridge, G.z, G.id], [G.id, 5.2, 7.6, 2.7, 'first_floor']); A(P.dropFloor(H, H, G)); A.deepEqual([r.over, r.eaves, r.ridge], ['ground', 2.5, 4.9]); A.equal(P.dropFloor(H, H, H.floors[0]), false); },
  'roof shapes'() { const H = P.fresh(), F = H.floors[0]; P.setRoof(H, F, 'hip'); A.deepEqual([H.roofs[0].t, H.roofs[0].ends, H.roofs[0].ridge], ['hip', undefined, 4.9]); P.setRoof(H, F, 'flat'); A.deepEqual([H.roofs[0].z, H.roofs[0].ridge], [2.8, undefined]); P.setRoof(H, F, 'gable'); A(H.roofs[0].ridge > 4 && H.roofs[0].ends.length === 2); P.setRoof(H, F, 'none'); A.equal(H.roofs.length, 0); P.setRoof(H, F, 'hip'); A.equal(H.roofs[0].eaves, 2.5); },
  'nothing changes unless it is changed'() { const H = sample(), was = JSON.stringify(H); for (const {F} of P.floors(H)) { P.walls(F); A.equal(P.fault(F), null); A.deepEqual(P.loose(F), []); } P.keys(H); A.equal(JSON.stringify(P.clean(H)), was); },
  'sensors stay with what they are on'() {
    const H = P.fresh(), F = H.floors[0]; F.items.push({t: 'tv', x: 2, y: 3}); const old = P.keys(H).map(([o, k]) => (o._k = k)); A.deepEqual(old, ['ground/front/4/0.13', 'ground/window/1.8/0.13', 'ground/window/6.2/0.13', 'ground/tv/2/3']);
    const N = JSON.parse(JSON.stringify(H)), G = N.floors[0]; G.openings[1].at = [2.05, .13]; G.openings.splice(2, 1); G.items[0].x = 2.5;
    A.deepEqual(P.follow(N, {'ground/window/1.8/0.13': 'a', 'ground/window/1.8/0.13/blind': 'b', 'ground/window/6.2/0.13': 'gone', 'ground/tv/2/3': 'c', '*site/gate/1/1': 'kept'}, old), {'ground/window/2.05/0.13': 'a', 'ground/window/2.05/0.13/blind': 'b', 'ground/tv/2.5/3': 'c', '*site/gate/1/1': 'kept'}); A(!JSON.stringify(P.clean(N)).includes('_k'));
  },
};
if (process.argv[2] === 'houses') { const H = P.fresh(); P.split(H, H.floors[0], H.floors[0].rooms[0], 0, 5); P.addFloor(H, H); P.addBuilding(H); P.addBuilding(H); P.setRoof(H, H.floors[1], 'hip'); console.log(JSON.stringify([P.fresh(), H, P.clean(sample())])); } else if (process.argv[2] === 'keys') console.log(JSON.stringify(P.keys(sample()).map(([, k]) => k)));
else { let bad = 0; for (const [n, f] of Object.entries(T)) try { f(); } catch (e) { bad++; console.log('FAILED', n, '\n', e.stack.slice(0, 700)); } console.log(`${Object.keys(T).length - bad} passed, ${bad} failed`); process.exit(bad ? 1 : 0); }
