'use strict';
// The Performance, Shading and Panels tabs, the Overview's cards about them, and their settings.
// Loaded after index.html's own script, whose helpers it uses ($, esc, num, kwh, api, post...).
// The figures come from /api/insights/... (src/insights.py), asked for again when state.insights.version changes.
const ins = () => (state && state.insights) || {};
const iv = {span: '12m', perf: null, perfKey: '', shade: null, shadeKey: '', pick: 'all', panels: null, panelsKey: '', settings: null, services: null, strings: null, home: true, table: false};
try { const o = JSON.parse(localStorage.getItem('tigo-solar-insights') || '{}'); if (typeof o.span === 'string') iv.span = o.span; } catch (e) {}
const keepIv = () => { try { localStorage.setItem('tigo-solar-insights', JSON.stringify({span: iv.span})); } catch (e) {} };
const pct = (v, d = 0) => v === null || v === undefined ? '—' : `${num(v * 100, d)}%`;
const isoShift = (iso, n) => { const d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const COMPASS = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west'];
const compass = (a) => COMPASS[Math.round(a / 45) % 8];
const dayShort = (iso) => `${+iso.slice(8)} ${MONTHS[+iso.slice(5, 7) - 1]}`;
const dayYear = (iso) => iso ? `${dayShort(iso)} ${iso.slice(0, 4)}` : '—';
function money(wh) {
  const p = ins().price; if (!p || wh === null || wh === undefined) return '';
  const v = wh / 1000 * p, c = ins().currency;
  try { return c ? v.toLocaleString(undefined, {style: 'currency', currency: c, maximumFractionDigits: v < 100 ? 2 : 0}) : num(v, 2); } catch (e) { return num(v, 2); }
}
const panelName = (id) => panelLabel(id);
const STATUS = {ok: ['ok', 'Working'], weak: ['warn', 'Weak'], stopped: ['err', 'Stopped'], silent: ['err', 'No data'], shade: ['info', 'In shade'], watch: ['info', 'Watching'], unknown: ['', 'Not known']};

const readingPast = () => { const h = (state && state.history) || {}; return h.panels_off ? ' Tigo isn\'t sending the past readings of each panel, so this builds up from now on.' : h.panels_running ? ` Reading each panel's past from Tigo, the last weeks and then the sunniest days first: ${h.panels_done || 0} of ${h.days || '?'} days so far${h.panels_hours >= 1 ? `, about ${Math.round(h.panels_hours)} hours to go` : ''}.` : ''; };

// ---------- the time looked at (Performance and Shading share it) ----------
function spanDates() {
  const today = systemToday(), y = today.slice(0, 4);
  if (iv.span === '30d') return [isoShift(today, -30), isoShift(today, -1)];
  if (iv.span === '12m') return [isoShift(today, -365), isoShift(today, -1)];
  if (/^\d{4}$/.test(iv.span)) return [iv.span + '-01-01', iv.span + '-12-31'];
  return iv.span === 'all' ? ['2000-01-01', isoShift(today, -1)] : [y + '-01-01', y + '-12-31'];
}
function drawSpans() {
  const first = (iv.perf && iv.perf.first) || ((state && state.history) || {}).from || systemToday(), now = +systemToday().slice(0, 4);
  const opts = [['30d', '30 days'], ['12m', '12 months']];
  for (let y = now; y >= Math.max(+first.slice(0, 4), now - 9); y--) opts.push([String(y), String(y)]);
  opts.push(['all', 'All']);
  if (!opts.some((o) => o[0] === iv.span)) iv.span = '12m';
  const html = opts.map(([v, t]) => `<button data-span="${v}" aria-pressed="${v === iv.span}">${t}</button>`).join('');
  document.querySelectorAll('.i-span').forEach((el) => { if (el.dataset.html !== html) { el.innerHTML = html; el.dataset.html = html; } });
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('.i-span button'); if (!b) return;
  iv.span = b.dataset.span; keepIv(); drawSpans(); refreshInsights();
});

// ---------- drawing ----------
function tipAt(box, html, x, y) {
  let t = box.querySelector('.tip'); if (!t) { t = document.createElement('div'); t.className = 'tip'; box.appendChild(t); }
  if (!html) { t.hidden = true; return; }
  t.innerHTML = html; t.hidden = false;
  const w = t.offsetWidth, h = t.offsetHeight, W = box.clientWidth;
  t.style.left = Math.max(0, Math.min(W - w, x + 14 + w > W ? x - w - 14 : x + 14)) + 'px';
  t.style.top = Math.max(0, y - h - 8) + 'px';
}
// Shows html(datum) for the nearest thing under the pointer: find(x, y) -> html or null
function hover(box, find) {
  const go = (e) => { const r = box.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; tipAt(box, find(x, y), x, y); };
  box.onpointermove = go; box.onpointerdown = go; box.onpointerleave = () => tipAt(box, null);
}
function frame(box, H) {  // an svg as wide as its box
  const W = Math.max(260, box.clientWidth);
  return {W, H, L: 44, R: W - 8, T: 10, B: H - 24};
}
const svgOf = (f, inner, label) => `<svg class="ich" viewBox="0 0 ${f.W} ${f.H}" width="${f.W}" height="${f.H}" role="img" aria-label="${esc(label)}">${inner}</svg>`;
function gridY(f, max, fmt, n = 4) {
  const step = niceStep(max / n); let s = '';
  for (let v = 0; v <= max * 1.0001; v += step) { const y = f.B - v / max * (f.B - f.T); s += `<line class="gl" x1="${f.L}" x2="${f.R}" y1="${y}" y2="${y}"/><text x="${f.L - 6}" y="${y + 4}" text-anchor="end">${fmt(v)}</text>`; }
  return s;
}
const nothing = (box, text) => { box.innerHTML = `<div class="empty">${text}</div>`; box.onpointermove = null; };
const PARTS = [['made', 'Made', 'var(--i-made)'], ['shade', 'Lost to shade', 'var(--i-shade)'], ['fault', 'Lost to a failing panel', 'var(--i-fault)'], ['other', 'Other (dirt, the inverter, wiring, the weather figures)', 'var(--i-other)'], ['unsplit', 'Lost, not split up yet (still reading that month from Tigo)', 'color-mix(in srgb, var(--i-other) 45%, var(--card))']];

function partsOf(m) {  // a month (or a total) split up: Wh
  if (!m.expected) return {made: m.made, shade: m.shade || 0, fault: m.fault || 0, other: 0, unsplit: 0};
  if (!m.known_expected) return {made: m.made, shade: 0, fault: 0, other: 0, unsplit: Math.max(0, m.expected - (m.performance || 0) * m.expected)};
  const k = m.expected / m.known_expected;  // (the days known, taken for all of them)
  const shade = (m.shade || 0) * k, fault = (m.fault || 0) * k;
  return {made: m.made, shade, fault, other: Math.max(0, m.expected - (m.performance || 0) * m.expected - shade - fault), unsplit: 0};
}
function drawMonths(p) {
  const box = $('p-months'); if (!p.months.length) return nothing(box, 'Nothing yet for this time.');
  const f = frame(box, 260), ms = p.months, max = Math.max(...ms.map((m) => { const q = partsOf(m); return q.made + q.shade + q.fault + q.other + q.unsplit; }), 1) / 1000 * 1.08;
  const cw = (f.R - f.L) / ms.length, bw = Math.min(44, cw * 0.68), y = (v) => (f.B - f.T) * v / 1000 / max;
  let s = gridY(f, max, (v) => num(v, max < 5 ? 1 : 0), 6);
  ms.forEach((m, i) => {
    const q = partsOf(m), x = f.L + cw * (i + 0.5) - bw / 2; let at = f.B;
    PARTS.forEach(([k, , c]) => { const h = y(q[k]); if (h < 0.7) return; s += `<rect x="${x}" y="${at - h}" width="${bw}" height="${Math.max(0.7, h - (h > 4 ? 2 : 0))}" fill="${c}" rx="${h > 8 ? 2 : 0}"/>`; at -= h; });
    if (m.performance && bw > 26) s += `<text x="${x + bw / 2}" y="${at - 4}" text-anchor="middle">${pct(m.performance)}</text>`;
    const every = Math.ceil(ms.length / Math.max(1, Math.floor((f.R - f.L) / 34)));
    if (i % every === 0) s += `<text x="${x + bw / 2}" y="${f.H - 8}" text-anchor="middle">${MONTHS[+m.month.slice(5) - 1]}${ms.length > 13 && m.month.endsWith('-01') ? ' ' + m.month.slice(2, 4) : ''}</text>`;
  });
  box.innerHTML = svgOf(f, s, 'Each month: made, and what was lost to what');
  hover(box, (x) => {
    const m = ms[Math.floor((x - f.L) / cw)]; if (!m || x < f.L) return null; const q = partsOf(m);
    return `<b>${MONTHS[+m.month.slice(5) - 1]} ${m.month.slice(0, 4)}</b>${m.performance ? ` · ${pct(m.performance)} of what the weather allowed` : ''}` + PARTS.filter(([k]) => q[k] > 0 || k === 'made').map(([k, t, c]) => `<br><i style="background:${c}"></i>${esc(t.replace(/ \(.*/, ''))}: ${kwh(q[k], 1)}`).join('') + (m.days ? `<br><span class="muted">${m.days} day${m.days === 1 ? '' : 's'} · ${num(m.yield, 0)} kWh per kWp</span>` : '');
  });
}
function drawDays(p) {
  const box = $('p-days'), pts = p.days.filter((d) => d.expected > 500 * p.kwp).map((d) => ({...d, v: d.made / d.expected}));
  if (pts.length < 3) return nothing(box, ins().weather && ins().weather.on ? ins().learning ? 'Nothing yet: it needs to know which way your panels face (Settings).' : 'Nothing yet: it needs some days with the weather known.' : 'This needs the weather: turn it on in Settings.');
  const f = frame(box, 220), t0 = Date.parse(pts[0].day), t1 = Date.parse(pts[pts.length - 1].day), X = (d) => f.L + (f.R - f.L) * (t1 > t0 ? (Date.parse(d) - t0) / (t1 - t0) : 0.5);
  const max = Math.max(1, Math.min(1.4, Math.max(...pts.map((q) => q.v)))), Y = (v) => f.B - Math.min(v, max) / max * (f.B - f.T);
  let s = gridY(f, max, (v) => `${Math.round(v * 100)}%`);
  s += pts.map((q) => `<circle cx="${X(q.day).toFixed(1)}" cy="${Y(q.v).toFixed(1)}" r="2.2" class="pd"/>`).join('');
  const mid = pts.map((q, i) => { const w = pts.slice(Math.max(0, i - 10), i + 11).map((r) => r.v).sort((a, b) => a - b); return w[Math.floor(w.length / 2)]; });
  s += `<path class="pl" d="${pts.map((q, i) => `${i ? 'L' : 'M'}${X(q.day).toFixed(1)} ${Y(mid[i]).toFixed(1)}`).join('')}"/>`;
  const n = Math.max(2, Math.floor((f.R - f.L) / 80));
  for (let i = 0; i <= n; i++) { const d = new Date(t0 + (t1 - t0) * i / n).toISOString().slice(0, 10); s += `<text x="${X(d)}" y="${f.H - 8}" text-anchor="${i === 0 ? 'start' : i === n ? 'end' : 'middle'}">${dayShort(d)}</text>`; }
  box.innerHTML = svgOf(f, s, 'Performance by the day');
  hover(box, (x) => {
    let k = 0, b = 1e9; pts.forEach((q, i) => { const g = Math.abs(X(q.day) - x); if (g < b) { b = g; k = i; } });
    const q = pts[k]; return b > 30 ? null : `<b>${dayYear(q.day)}</b><br>${pct(q.v)} of what the weather allowed<br>${kwh(q.made)} of ${kwh(q.expected)}<br><span class="muted">Usual around then: ${pct(mid[k])}</span>`;
  });
}
const YEAR_COL = ['var(--i-y1)', 'var(--i-y2)', 'var(--i-y3)', 'var(--i-y4)', 'var(--i-y5)'];
function drawYears(p) {
  const card = $('p-years-card'), ys = (p.years || []).filter((y) => y.days).slice(-5); card.hidden = !ys.length; if (card.hidden) return;
  const box = $('p-years'), f = frame(box, 240), doy = (md) => (Date.UTC(2000, +md.slice(0, 2) - 1, +md.slice(3)) - Date.UTC(2000, 0, 1)) / 864e5;
  const max = Math.max(...ys.map((y) => y.made)) / 1000, X = (md) => f.L + (f.R - f.L) * doy(md) / 366, Y = (v) => f.B - v / 1000 / max * (f.B - f.T);
  let s = gridY(f, max, (v) => num(v, 0));
  MONTHS.forEach((m, i) => { if (f.W > 480 || i % 2 === 0) s += `<text x="${X(`${String(i + 1).padStart(2, '0')}-15`)}" y="${f.H - 8}" text-anchor="middle">${m}</text>`; });
  ys.forEach((y, i) => { const c = YEAR_COL[(+y.year) % 5], last = i === ys.length - 1; s += `<path fill="none" stroke="${c}" stroke-width="${last ? 2.6 : 1.8}" d="${y.line.map((q, j) => `${j ? 'L' : 'M'}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join('')}"/>`; });
  box.innerHTML = svgOf(f, s, 'Each year, added up day by day');
  $('p-years-legend').innerHTML = ys.length > 1 ? ys.map((y) => `<span><i style="background:${YEAR_COL[(+y.year) % 5]}"></i>${y.year}: ${kwh(y.made, 0)}</span>`).join('') : '';
  const cur = ys[ys.length - 1];
  $('p-years-note').textContent = cur.change !== null ? `Allowing for the weather, ${cur.year} is ${Math.abs(cur.change) < 0.01 ? 'the same as' : `${pct(Math.abs(cur.change), 1)} ${cur.change < 0 ? 'down on' : 'up on'}`} the year before, over the same ${cur.same_days} days. Panels lose about half a percent a year as they age.`
    : ys.length > 1 ? 'With the weather on, this will also say how the years compare allowing for how sunny each was.' : 'Next year\'s line will be drawn beside this one, and compared allowing for the weather.';
  hover(box, (x) => {
    const want = (x - f.L) / (f.R - f.L) * 366; if (want < 0 || want > 366) return null;
    const rows = ys.map((y) => { let r = null; for (const q of y.line) { if (doy(q[0]) > want) break; r = q; } return r && [y, r]; }).filter(Boolean); if (!rows.length) return null;
    const d = new Date(Date.UTC(2000, 0, 1) + want * 864e5);
    return `<b>To ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}</b>` + rows.map(([y, r]) => `<br><i style="background:${YEAR_COL[(+y.year) % 5]}"></i>${y.year}: ${kwh(r[1], 0)}`).join('');
  });
}
function drawPerformance() {
  const p = iv.perf; if (!p) return;
  // (shade is only taken as the same for the rest of a month, not for months without readings: it's worst in winter)
  const known = p.months.filter((m) => m.shade_days), q = known.map(partsOf).reduce((a, b) => ({made: a.made + b.made, shade: a.shade + b.shade}), {made: 0, shade: 0}), part = known.length < p.months.length;
  const t = p.total, w = ins().weather || {};
  $('p-pct').textContent = t.performance === null ? '—' : pct(t.performance);
  $('p-sub').textContent = t.performance !== null ? `of what the weather allowed${t.compared < t.days ? ` (over the ${t.compared} of ${t.days} days with the weather known)` : ''}` : w.on ? (w.error ? `The weather can't be read: ${w.error}` : ins().learning ? 'Working out which way your panels face, from their readings on clear days. It can take a few weeks of them: or set it yourself in Settings' : 'Reading the weather…') : 'Turn on the weather in Settings to see how much the panels should have made';
  $('p-made').textContent = kwh(t.made, 0); $('p-made-sub').textContent = [money(t.made), `${t.days} days`].filter(Boolean).join(' · ');
  $('p-yield').textContent = t.yield === null ? '—' : num(t.yield, 0); $('p-yield-sub').textContent = `kWh for each kWp (you have ${num(p.kwp, 2)})`;
  $('p-lost').textContent = t.shade === null ? '—' : q.made + q.shade > 0 ? pct(q.shade / (q.made + q.shade), 1) : '—'; $('p-lost-sub').textContent = t.shade === null ? 'Not enough readings yet' : [kwh(q.shade, 0), money(q.shade), part ? `${known.length} of ${p.months.length} months so far` : ''].filter(Boolean).join(' · ');
  $('p-best').textContent = p.best_day ? kwh(p.best_day.made, 1) : '—'; $('p-best-sub').textContent = p.best_day ? dayYear(p.best_day.day) : '';
  drawMonths(p); drawDays(p); drawYears(p);
  $('p-legend').innerHTML = PARTS.filter(([k]) => p.months.some((m) => partsOf(m)[k] > 0)).map(([, n, c]) => `<span><i style="background:${c}"></i>${esc(n)}</span>`).join('');
  $('p-table').hidden = !iv.table; $('p-table-btn').textContent = iv.table ? 'Hide the table' : 'As a table';
  if (iv.table) $('p-table').innerHTML = `<table><thead><tr><th>Month</th><th class="num">Made</th><th class="num">Weather allowed</th><th class="num">Performance</th><th class="num">Shade</th><th class="num">Failing panel</th><th class="num">kWh per kWp</th></tr></thead><tbody>${p.months.map((m) => { const x = partsOf(m); return `<tr><td>${MONTHS[+m.month.slice(5) - 1]} ${m.month.slice(0, 4)}</td><td class="num">${kwh(m.made, 1)}</td><td class="num">${kwh(m.expected, 1)}</td><td class="num">${pct(m.performance)}</td><td class="num">${m.shade === null ? '—' : kwh(x.shade, 1)}</td><td class="num">${m.fault === null ? '—' : kwh(x.fault, 1)}</td><td class="num">${num(m.yield, 0)}</td></tr>`; }).join('')}</tbody></table>`;
  const [a, b] = spanDates(); $('p-csv').href = `./api/export?kind=days&start=${a}&end=${b}`; $('p-csv2').href = `./api/export?kind=panels&start=${a}&end=${b}`;
}

// ---------- shading ----------
const shadeCol = (v) => `color-mix(in srgb, var(--i-shade) ${Math.round(Math.min(1, Math.max(0, v) / 0.6) * 92 + 5)}%, var(--card))`;
function roofSvg(svg, fill, text, title, on) {
  const panels = (state && state.panels) || []; if (!panels.length) { svg.innerHTML = ''; return; }
  const {w, h} = panelSize(panels), xs = panels.map((p) => p.left), ys = panels.map((p) => p.top), x0 = Math.min(...xs) - 12, y0 = Math.min(...ys) - 12, x1 = Math.max(...xs) + w + 12, y1 = Math.max(...ys) + h + 12;
  svg.setAttribute('viewBox', `${x0} ${y0} ${x1 - x0} ${y1 - y0}`);
  const fs = Math.min(w * 0.28, Math.max(w * 0.2, 13 / ((svg.clientWidth || 600) / (x1 - x0))));
  svg.innerHTML = panels.map((p) => `<g class="pnl ${on(p) ? '' : 'off'}" data-id="${p.id}" transform="translate(${p.left},${p.top})" tabindex="0" role="button" aria-label="${esc(title(p))}"><rect class="f" width="${w}" height="${h}" rx="5" fill="${fill(p)}" stroke="var(--divider)" stroke-width="1.5"><title>${esc(title(p))}</title></rect>`
    + `<text x="${w / 2}" y="${h / 2 - fs * 0.2}" text-anchor="middle" style="font-size:${fs}px">${esc(p.label)}</text><text class="v" x="${w / 2}" y="${h / 2 + fs}" text-anchor="middle" style="font-size:${fs * 0.85}px">${esc(text(p))}</text></g>`).join('');
}
const insBusy = () => { const p = ins().progress; return `Working it out${p !== null && p !== undefined ? `: ${pct(p)}` : ''}. After an update this can take a few minutes.`; };
function shadeWords(s) {
  if (!s.days && !s.coarse) return ins().version ? 'No days with each panel\'s readings in this time yet: they\'re read from Tigo a bit at a time.' : insBusy();
  if (s.share !== null && s.share < 0.01) return 'Hardly any shade: less than 1% lost.';
  const out = [], heavy = s.sky.filter((b) => b[2] >= 0.25).sort((x, y) => x[0] - y[0]), places = [];
  heavy.forEach((b) => { const p = places[places.length - 1]; if (p && b[0] - p[p.length - 1][0] <= 15) p.push(b); else places.push([b]); });
  const weight = (p) => p.reduce((a, b) => a + b[2] * b[3], 0), all0 = weight(heavy);
  const said = places.filter((p) => p.length >= 2 && weight(p) >= 0.15 * all0).sort((x, y) => weight(y) - weight(x)).slice(0, 2).map((p) => {
    const mid = p.reduce((a, b) => a + (b[0] + 2.5) * b[2] * b[3], 0) / weight(p);
    return `in the ${compass(mid)} (${p[0][0]}–${p[p.length - 1][0] + 5}°) and below about ${Math.max(...p.map((b) => b[1])) + 5}°`;
  });
  if (said.length) out.push(`Most of it falls with the sun ${said.join(', then ')}`);
  const by = {}; s.grid.forEach((g) => { by[g[1]] = (by[g[1]] || 0) + g[3]; });
  const all = Object.values(by).reduce((a, b) => a + b, 0), slots = Object.keys(by).map(Number).sort((a, b) => a - b);
  let best = null;  // the shortest time of the day with 60% of it
  for (let i = 0; i < slots.length; i++) { let sum = 0; for (let j = i; j < slots.length; j++) { sum += by[slots[j]]; if (sum >= 0.6 * all) { if (!best || slots[j] - slots[i] < best[1] - best[0]) best = [slots[i], slots[j]]; break; } } }
  if (best && all > 0 && said.length < 2 && best[1] - best[0] <= 300) out.push(`${out.length ? 'm' : 'M'}ostly between ${hhmm(best[0])} and ${hhmm(best[1] + 30)}`);
  return out.length ? out.join(', ') + '.' : 'It\'s spread through the day, without one place in the sky it comes from.';
}
function drawSky(s) {
  const box = $('s-sky');
  if (!s.sky.length) return nothing(box, !(ins().weather || {}).on ? 'This needs the weather: turn it on in Settings.' : 'Nothing yet: it needs some clear days with each panel\'s readings.');
  const f = {...frame(box, 270), L: 34}, all = s.paths.flatMap((p) => p.line), south = !all.some((q) => q[1] > 5 && q[0] < 20 || q[1] > 5 && q[0] > 340);
  // (the southern half of the world: the midday sun is in the north, so the map is centred there)
  const turn = (a) => south ? a : (a + 180) % CIRCLE, azs = all.map((q) => turn(q[0])).concat(s.sky.map((b) => turn(b[0])));
  const a0 = Math.max(0, Math.floor(Math.min(...azs) / 15) * 15), a1 = Math.min(CIRCLE, Math.ceil((Math.max(...azs) + 5) / 15) * 15), e1 = Math.min(90, Math.max(...all.map((q) => q[1]), ...s.sky.map((b) => b[1] + 5)) + 4);
  const X = (a) => f.L + (f.R - f.L) * (a - a0) / (a1 - a0), Y = (e) => f.B - (f.B - f.T) * e / e1;
  let g = '';
  for (let e = 0; e <= e1; e += e1 > 50 ? 20 : 10) g += `<line class="gl" x1="${f.L}" x2="${f.R}" y1="${Y(e)}" y2="${Y(e)}"/><text x="${f.L - 5}" y="${Y(e) + 4}" text-anchor="end">${e}°</text>`;
  g += s.sky.map(([az, el, v]) => `<rect x="${X(turn(az)) + 0.5}" y="${Y(el + 5) + 0.5}" width="${Math.max(1, X(5 + a0) - X(a0) - 1)}" height="${Math.max(1, Y(0) - Y(5) - 1)}" rx="2" fill="${shadeCol(v)}"/>`).join('');
  s.paths.forEach((p) => {
    const l = p.line.map((q) => [X(turn(q[0])), Y(q[1])]).sort((x, y) => x[0] - y[0]), top = l.reduce((a, b) => b[1] < a[1] ? b : a, l[0]);
    g += `<path class="sp" d="${l.map((q, i) => `${i ? 'L' : 'M'}${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join('')}"/><text class="sn" x="${top[0]}" y="${top[1] - 5}" text-anchor="middle">${p.name}</text>`;
  });
  for (let a = Math.ceil(a0 / 45) * 45; a <= a1; a += 45) g += `<text x="${X(a)}" y="${f.H - 8}" text-anchor="middle">${(f.W < 480 ? ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round((south ? a : a + 180) / 45) % 8] : compass(south ? a : a + 180))}</text>`;
  box.innerHTML = svgOf(f, g, 'Where in the sky the sun is when the panels are in shade');
  hover(box, (x, y) => {
    const b = s.sky.find(([az, el]) => x >= X(turn(az)) && x < X(turn(az) + 5) && y <= Y(el) && y > Y(el + 5)); if (!b) return null;
    return `<b>${pct(b[2])} lost${b[4] ? ' (by the whole system)' : ''}</b><br>with the sun ${compass(b[0] + 2.5)} (${b[0]}–${b[0] + 5}°), ${b[1]}–${b[1] + 5}° high<br><span class="muted">${b[3]} clear readings</span>`;
  });
}
const CIRCLE = 45 * 8;
function drawShadeGrid(s) {
  const box = $('s-grid'); if (!s.grid.length) return nothing(box, 'Nothing yet for this time.');
  const months = [...new Set(s.grid.map((g) => g[0]))].sort(), slots = s.grid.map((g) => g[1]), m0 = Math.min(...slots), m1 = Math.max(...slots) + 30, f = {...frame(box, 270)};
  const cw = (f.R - f.L) / months.length, ch = (f.B - f.T) / ((m1 - m0) / 30), X = (m) => f.L + months.indexOf(m) * cw, Y = (t) => f.B - (t + 30 - m0) / 30 * ch;
  let g = s.grid.map(([m, t, v]) => `<rect x="${X(m) + 1}" y="${Y(t) + 0.5}" width="${Math.max(1, Math.min(cw - 2, 80))}" height="${Math.max(1, ch - 1)}" rx="2" fill="${shadeCol(v)}"/>`).join('');
  for (let t = Math.ceil(m0 / 120) * 120; t < m1; t += 120) g += `<text x="${f.L - 6}" y="${Y(t) + ch + 4}" text-anchor="end">${hhmm(t)}</text>`;
  const every = Math.ceil(months.length / Math.max(1, Math.floor((f.R - f.L) / 34)));
  months.forEach((m, i) => { if (i % every === 0) g += `<text x="${X(m) + Math.min(cw, 82) / 2}" y="${f.H - 8}" text-anchor="middle">${MONTHS[+m.slice(5) - 1]}</text>`; });
  box.innerHTML = svgOf(f, g, 'Shade by the month and the time of day');
  hover(box, (x, y) => {
    const m = months[Math.floor((x - f.L) / cw)], t = m0 + Math.floor((f.B - y) / ch) * 30, c = s.grid.find((q) => q[0] === m && q[1] === t);
    return c ? `<b>${MONTHS[+m.slice(5) - 1]} ${m.slice(0, 4)}, ${hhmm(t)}–${hhmm(t + 30)}</b><br>${pct(c[2])} lost to shade<br><span class="muted">${c[4] ? 'By the whole system, on clear days' : `${kwh(c[3], 1)} that month`}</span>` : null;
  });
}
function drawShading() {
  const s = iv.shade; if (!s) return;
  const by = Object.fromEntries(s.panels.map((p) => [String(p.id), p])), panels = (state && state.panels) || [], strings = [...new Set(panels.map((p) => p.string).filter(Boolean))];
  $('s-pct').textContent = pct(s.share, 1); $('s-sub').textContent = s.lost === null ? '' : `lost to shade: ${[kwh(s.lost, 0), money(s.lost)].filter(Boolean).join(', ')}`;
  $('s-words').textContent = shadeWords(s);
  $('s-days').textContent = s.days < s.of ? `From the ${s.days} of ${s.of} days with each panel's readings so far.` : '';
  $('s-pick').innerHTML = [['all', 'All panels'], ...(strings.length > 1 ? strings.map((g) => ['s:' + g, g]) : []), ...(iv.pick.startsWith('p:') ? [[iv.pick, `Panel ${panelName(iv.pick.slice(2))}`]] : [])]
    .map(([v, t]) => `<button class="btn small" data-pick="${esc(v)}" aria-pressed="${v === iv.pick}">${esc(t)}</button>`).join('');
  const on = pickedIds();
  roofSvg($('s-roof'), (p) => by[p.id] && by[p.id].share !== null ? shadeCol(by[p.id].share * 2) : 'var(--hover)', (p) => by[p.id] ? pct(by[p.id].share, 1) : '—', (p) => `Panel ${p.label}: ${by[p.id] && by[p.id].share !== null ? `${pct(by[p.id].share, 1)} lost to shade (${kwh(by[p.id].lost, 1)})` : 'not known yet'}`, (p) => !on || on.includes(p.id));
  drawSky(s); drawShadeGrid(s);
  const since = ((state && state.history) || {}).panel_energy_from, from = ((state && state.history) || {}).from, short = since && from && since > isoShift(from, 7);
  $('s-part').textContent = s.days < 0.9 * s.of ? [readingPast().trim(), short ? `Tigo has each panel's own figures from ${dayYear(since)}.` : '', s.coarse ? `Where there are no readings of each panel, these two go by the whole system's power against the weather (${s.coarse} days), which is coarser.` : '', iv.pick !== 'all' ? `For ${iv.pick.startsWith('s:') ? 'one string' : 'one panel'} only the days with each panel's own readings can be shown (${s.days} of ${s.of}): Tigo's power for the other days isn't split up. All panels has the whole time.` : ''].filter(Boolean).join(' ') : ''; $('s-part').hidden = !$('s-part').textContent.trim();
}
function pickedIds() {
  const panels = (state && state.panels) || [];
  if (iv.pick.startsWith('s:')) { const ids = panels.filter((p) => p.string === iv.pick.slice(2)).map((p) => p.id); return ids.length ? ids : null; }
  if (iv.pick.startsWith('p:')) return [Number(iv.pick.slice(2))];
  return null;
}
$('s-pick').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { iv.pick = b.dataset.pick; refreshInsights(); } });
const roofPick = (e) => { const g = e.target.closest('.pnl'); if (!g) return; const v = 'p:' + g.dataset.id; iv.pick = iv.pick === v ? 'all' : v; refreshInsights(); };
$('s-roof').addEventListener('click', roofPick);
$('s-roof').addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); roofPick(e); } });

// ---------- panels ----------
function spark(trend) {
  const t = trend.slice(-180); if (t.length < 2) return '';
  const W = 120, H = 26, t0 = Date.parse(t[0][0]), t1 = Date.parse(t[t.length - 1][0]) || 1;
  const X = (d) => 2 + (W - 4) * (Date.parse(d) - t0) / Math.max(1, t1 - t0), Y = (v) => H - 2 - Math.min(1.15, v) / 1.15 * (H - 4);
  return `<svg class="spark" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true"><line x1="0" x2="${W}" y1="${Y(1)}" y2="${Y(1)}"/><path d="${t.map((q, i) => `${i ? 'L' : 'M'}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join('')}"/></svg>`;
}
function problemRows(list) {
  return list.map((p) => `<div class="prob"><span class="chip ${p.status === 'weak' || p.status === 'low' ? 'warn' : 'err'}">${esc(p.status === 'low' ? 'Low' : (STATUS[p.status] || ['', 'Check'])[1])}</span><div><b>${esc(p.title)}</b><div class="note" style="margin:0">${esc(p.text)}${p.since ? `, since ${dayYear(p.since)}` : ''}</div></div></div>`).join('');
}
function drawPanels() {
  const d = iv.panels, i = ins(); if (!d) return;
  const bad = i.problems || [], known = d.panels.filter((p) => p.status !== 'unknown').length;
  $('n-bnr').className = 'bnr ' + (bad.length ? (bad.some((p) => p.status === 'stopped' || p.status === 'silent') ? 'err' : 'warn') : known ? 'good' : 'idle');
  $('n-lead').textContent = bad.length ? `${bad.length} thing${bad.length === 1 ? ' needs' : 's need'} looking at` : known ? 'All working as they should' : 'Not enough readings yet';
  const energy = d.panels.some((p) => p.by === 'energy' && p.status !== 'unknown');
  $('n-sub').textContent = energy ? `Judged by each day's energy for now, which is coarser: readings through the day tell shade from a failing panel.${readingPast()}` : known ? `${known} panels checked against the ones beside them${(i.weather || {}).on ? ', and the whole system against the weather' : ''}` : d.string_only ? 'Each string has one panel, so only the whole system can be checked (with the weather on)' : `Each panel is compared with the others in its string: it needs a few days of readings.${readingPast()}`;
  $('n-probs').innerHTML = problemRows(bad); $('n-probs-card').hidden = !bad.length;
  const muted = (iv.settings && iv.settings.muted) || [], where = Object.fromEntries(((state && state.panels) || []).map((p) => [String(p.id), p]));
  const order = ['stopped', 'silent', 'weak', 'watch', 'shade', 'ok', 'unknown'], rows = [...d.panels].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status) || String(panelName(a.id)).localeCompare(panelName(b.id), undefined, {numeric: true}));
  $('n-list').innerHTML = `<table class="ptab"><thead><tr><th>Panel</th><th>Now</th><th class="num">At its best</th><th class="num">Usually</th><th>Last months</th><th>Warn me</th></tr></thead><tbody>${rows.map((p) => {
    const st = STATUS[p.status] || STATUS.unknown, w = where[String(p.id)] || {};
    return `<tr><td><b>${esc(w.label || p.id)}</b><div class="note" style="margin:0">${esc(w.string || '')}</div></td><td><span class="chip ${st[0]}">${st[1]}</span>${p.status === 'ok' ? '' : `<div class="note">${esc(p.text)}${p.since ? `, since ${dayShort(p.since)}` : ''}</div>`}</td><td class="num">${pct(p.best)}</td><td class="num">${pct(p.usual)}</td><td>${spark(p.trend)}</td><td><label class="switch"><input type="checkbox" data-mute="${p.id}" aria-label="Warn me about panel ${esc(w.label || p.id)}" ${muted.includes(p.id) ? '' : 'checked'}><span></span></label></td></tr>`;
  }).join('')}</tbody></table>`;
  $('n-past-card').hidden = !d.past.length;
  $('n-past').innerHTML = d.past.slice(0, 20).map((p) => `<div class="prob"><span class="chip ok">Over</span><div><b>${esc(p.title)}</b><div class="note" style="margin:0">${esc(p.text)}: ${dayYear(p.since)} to ${dayYear(p.over)}</div></div></div>`).join('');
}
$('n-list').addEventListener('change', async (e) => {
  const id = Number(e.target.dataset.mute); if (!id) return;
  const muted = new Set((iv.settings && iv.settings.muted) || []); if (e.target.checked) muted.delete(id); else muted.add(id);
  await saveIns({muted: [...muted]}, e.target.checked ? 'You\'ll be warned about it' : 'No warnings about it');
});

// ---------- overview ----------
function drawOverviewCards() {
  const i = ins(), w = i.weather || {}, probs = i.problems || [];
  $('o-ask').hidden = !(state && state.configured && w.on === null);
  $('o-probs-card').hidden = !probs.length; $('o-probs').innerHTML = problemRows(probs);
  const t = i.today || {}, fc = i.forecast || [], busy = i.working && i.progress !== null;
  const month = [[pct(i.performance), 'of what the weather allowed', 'performance', i.performance !== null && i.performance !== undefined], [pct(i.shade, 1), `lost to shade${i.shade_wh ? ` (${kwh(i.shade_wh, 0)})` : ''}`, 'shading', i.shade !== null && i.shade !== undefined],
    [Object.values(i.panels || {}).filter((p) => ['stopped', 'silent', 'weak'].includes(p.status)).length || 'All', Object.values(i.panels || {}).some((p) => ['stopped', 'silent', 'weak'].includes(p.status)) ? 'panels need looking at' : 'panels working as they should', 'panels', Object.values(i.panels || {}).some((p) => p.status !== 'unknown')]].filter((x) => x[3]);
  $('o-doing').hidden = !month.length && !fc.length && !busy;
  $('o-doing-stats').innerHTML = month.map(([v, l, tab]) => `<button class="mini" data-go="${tab}"><span class="big">${v}</span><span class="sub">${esc(l)}</span></button>`).join('') || (busy ? `<div class="empty">Working out the history: ${pct(i.progress)}</div>` : '');
  const max = Math.max(...fc.map((d) => d.wh), 1);
  $('o-fc').innerHTML = fc.length ? `<div class="label" style="margin-bottom:6px">What's coming</div><div class="fc">${fc.map((d, n) => `<div title="${esc(dayYear(d.day))}"><span class="v">${num(d.wh / 1000, d.wh < 1e4 ? 1 : 0)}</span><span class="b"><i style="height:${Math.max(3, d.wh / max * 100)}%"></i></span><span class="d">${n === 0 ? 'Today' : DAYS[new Date(d.day + 'T12:00:00Z').getUTCDay()]}</span></div>`).join('')}</div><div class="note">kWh each day, from the forecast and how your panels usually do.${t.made !== null && t.made !== undefined && t.expected ? ` So far today: ${kwh(t.made, 1)}, where ${kwh(t.expected * (t.usual || 0.8), 1)} would be usual in this weather.` : ''}</div>` : '';
}
document.addEventListener('click', (e) => { const b = e.target.closest('[data-go]'); if (b) showTab(b.dataset.go); });
$('o-ask-yes').addEventListener('click', () => saveIns({weather: true}, 'The weather is on: reading it now'));
$('o-ask-no').addEventListener('click', () => saveIns({weather: false}, 'Left off: you can turn it on in Settings'));

// ---------- settings ----------
async function saveIns(patch, msg) {
  const ok = await post('settings', patch); if (ok && msg) toast(msg);
  try { iv.settings = await api('settings'); } catch (e) {}
  if (ok && state && state.insights && 'weather' in patch) state.insights = {...state.insights, weather: {...(state.insights.weather || {}), on: patch.weather}};
  drawInsSettings(); drawOverviewCards(); if (activeTab === 'panels') drawPanels();
  return ok;
}
function weatherWords() {
  const w = ins().weather || {};
  if (!w.on) return 'Off';
  if (w.error) return `Can't be read: ${w.error}. Trying again every half hour`;
  if (!w.place) return 'Waiting for your home\'s position from Home Assistant (or set it below)';
  if (!w.from) return 'Reading';
  return w.reading ? `Reading: back to ${dayYear(w.from)} so far` : `From ${dayYear(w.from)} on${w.measured > 0.3 ? ', mostly measured by satellite' : ', from the weather models'}`;
}
const typing = (box) => box.contains(document.activeElement) && /INPUT|SELECT/.test(document.activeElement.tagName) && document.activeElement.type !== 'checkbox';
function drawInsSettings() {
  const s = iv.settings; if (!s) return;
  $('i-weather').checked = !!s.weather; $('i-weather-now').textContent = weatherWords();
  const loc = $('i-loc'); if (!typing(loc)) { $('i-lat').value = s.location ? s.location[0] : ''; $('i-lon').value = s.location ? s.location[1] : ''; }
  $('i-alerts').checked = s.alerts; $('i-report').checked = s.report; $('i-sens').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === s.sensitivity));
  if (document.activeElement !== $('i-price')) $('i-price').value = s.price ?? '';
  const have = [...new Set([...(iv.services || []), ...s.notify])];
  $('i-notify').innerHTML = have.length ? have.map((n) => `<div class="row"><div class="grow">${esc(n.replace(/^mobile_app_/, '').replace(/_/g, ' '))}<div class="note" style="margin:0">notify.${esc(n)}${iv.services && !iv.services.includes(n) ? ' (Home Assistant doesn\'t have it now)' : ''}</div></div><label class="switch"><input type="checkbox" data-notify="${esc(n)}" aria-label="Send to ${esc(n)}" ${s.notify.includes(n) ? 'checked' : ''}><span></span></label></div>`).join('')
    : `<div class="note">${iv.services ? 'Home Assistant has no phones or other notify services. Warnings still show in its notifications.' : 'Asking Home Assistant…'}</div>`;
  const box = $('i-planes');
  if (!typing(box)) box.innerHTML = (iv.strings || []).map((g) => `<div class="row" data-string="${esc(g.string)}"><div class="grow">${esc(g.string)}<div class="note" style="margin:0">${g.panels} panels, ${num(g.kwp, 2)} kWp · ${g.how === 'set' ? 'set by you' + (g.learned ? ` (its readings say ${g.learned.facing}°, tilt ${g.learned.tilt}°)` : '') : g.how === 'learned' ? 'learned from its readings on clear days' : 'not known yet: a guess is shown until there are enough clear days to learn it from. If you know it, set it, and the performance shows straight away'}</div></div>`
    + `<label class="unitf">Facing <input type="number" min="0" max="359" step="1" data-k="facing" value="${Math.round(g.facing)}"> ° (${compass(g.facing)})</label><label class="unitf">Tilt <input type="number" min="0" max="90" step="1" data-k="tilt" value="${Math.round(g.tilt)}"> °</label>${g.how === 'set' ? '<button class="btn small" data-auto>Work it out</button>' : ''}</div>`).join('') || '<div class="note">Your strings show here once Tigo has been read.</div>';
}
async function refreshInsSettings(full) {
  try {
    if (!iv.settings || full) iv.settings = await api('settings');
    if (!iv.strings || full) { const r = await api('insights/strings'); iv.strings = r.strings; iv.home = r.home; }
  } catch (e) {}
  drawInsSettings();
  if (!iv.services || full) { try { iv.services = (await api('notify')).services; } catch (e) { /* (not connected yet) */ } drawInsSettings(); }
}
$('i-weather').addEventListener('change', (e) => saveIns({weather: e.target.checked}, e.target.checked ? 'The weather is on: reading it now' : 'The weather is off'));
$('i-loc-save').addEventListener('click', () => {
  const a = $('i-lat').value.trim(), b = $('i-lon').value.trim();
  if (!a !== !b) { toast('Fill in both, or neither'); return; }
  saveIns({location: a ? [Number(a), Number(b)] : null}, a ? 'Position saved' : 'Home Assistant\'s position is used');
});
$('i-alerts').addEventListener('change', (e) => saveIns({alerts: e.target.checked}, e.target.checked ? 'Warnings on' : 'Warnings off'));
$('i-report').addEventListener('change', (e) => saveIns({report: e.target.checked}, e.target.checked ? 'You\'ll get a message each month' : 'No monthly message'));
$('i-sens').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) saveIns({sensitivity: b.dataset.v}, 'Saved'); });
$('i-price').addEventListener('change', (e) => saveIns({price: e.target.value === '' ? null : Number(e.target.value)}, 'Price saved'));
$('i-notify').addEventListener('change', (e) => {
  const n = e.target.dataset.notify; if (!n) return; const set = new Set(iv.settings.notify); if (e.target.checked) set.add(n); else set.delete(n);
  saveIns({notify: [...set]}, 'Saved');
});
$('i-test').addEventListener('click', async () => { if (await post('notify/test', {})) toast('Sent: look for it in Home Assistant'); });
$('i-planes').addEventListener('change', async (e) => {
  const r = e.target.closest('[data-string]'); if (!r) return; const v = (k) => Number(r.querySelector(`[data-k="${k}"]`).value);
  if (await saveIns({planes: {...iv.settings.planes, [r.dataset.string]: {facing: v('facing'), tilt: v('tilt')}}}, 'Saved: working it all out again')) refreshInsSettings(true);
});
$('i-planes').addEventListener('click', async (e) => {
  const b = e.target.closest('[data-auto]'); if (!b) return; const planes = {...iv.settings.planes}; delete planes[b.closest('[data-string]').dataset.string];
  if (await saveIns({planes}, 'It will be learned from its readings')) refreshInsSettings(true);
});

// ---------- keeping up ----------
let insReq = 0;
async function refreshInsights() {
  drawSpans();
  const v = ins().version || 0, [a, b] = spanDates(), n = ++insReq, dim = (id, on) => { $(id).style.opacity = on ? 0.55 : ''; };
  try {
    if (activeTab === 'performance') {
      const key = [v, a, b].join(); if (key !== iv.perfKey) { dim('p-body', true); const d = await api(`insights/performance?start=${a}&end=${b}`); if (n !== insReq) return; iv.perf = d; iv.perfKey = key; drawSpans(); }
      drawPerformance();
    } else if (activeTab === 'shading') {
      const ids = pickedIds(), key = [v, a, b, iv.pick].join(); if (key !== iv.shadeKey) { dim('s-body', true); const d = await api(`insights/shade?start=${a}&end=${b}&panels=${ids ? ids.join() : 'all'}`); if (n !== insReq) return; iv.shade = d; iv.shadeKey = key; }
      drawShading();
    } else if (activeTab === 'panels') {
      if (!iv.settings) iv.settings = await api('settings');
      const key = [v, JSON.stringify(ins().problems), iv.settings.sensitivity].join(); if (key !== iv.panelsKey) { const d = await api('insights/panels'); if (n !== insReq) return; iv.panels = d; iv.panelsKey = key; drawPanels(); }
    } else if (activeTab === 'settings') await refreshInsSettings(false);
  } catch (e) { if (n === insReq) toast('Couldn\'t read it: ' + e.message); } finally { dim('p-body', false); dim('s-body', false); }
}
$('p-table-btn').addEventListener('click', () => { iv.table = !iv.table; drawPerformance(); });
let insSig = '';
function insightsState() {  // (each time the state comes in)
  const sig = JSON.stringify([state && state.insights, state && (state.panels || []).length, state && state.configured]);
  if (sig === insSig) return; insSig = sig;
  drawOverviewCards(); if (['performance', 'shading', 'panels', 'settings'].includes(activeTab)) refreshInsights();
  updateStatus();
}
let insResize = 0;
window.addEventListener('resize', () => { clearTimeout(insResize); insResize = setTimeout(() => { if (activeTab === 'performance') drawPerformance(); else if (activeTab === 'shading') drawShading(); }, 150); });
if (state) insightsState();
if (['performance', 'shading', 'panels', 'settings'].includes(activeTab)) refreshInsights();
