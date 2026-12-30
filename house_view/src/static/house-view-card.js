/* House View: your home as a 3D doll's house, whose rooms light up as their lights do. Used by the
 * add-on's own page (window.HouseView) and as a dashboard card (custom:house-view-card), which
 * reads the house from the add-on's private file and the lights straight from Home Assistant.
 *
 * It draws with WebGL 2 by itself (no library). The parts, in order:
 *   the shaders   materials (brick, tiles, boards...) worked out as they're drawn, sun and shadow, and
 *                 each room's own light, which never leaks through a wall: every surface knows its room
 *   the builder   the house file (src/house.py says what's in it) turned into triangles: walls from the
 *                 rooms' outlines, openings cut in them, roofs, furniture, the garden
 *   the view      the camera, taking the roof off and the floors apart, touch, labels
 *   the card
 * Metres throughout: x across the front (left to right from the street), y back from it, z up. */
(() => {
  const VERSION = '__VERSION__';
  const {sin, cos, abs, min, max, PI, hypot, floor, round, sqrt, tan, atan2} = Math;
  const clamp = (v, a = 0, b = 1) => max(a, min(b, v)), lerp = (a, b, t) => a + (b - a) * t, smooth = (t) => t * t * (3 - 2 * t);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const hash = (i, j = 0) => { const v = sin(i * 127.1 + j * 311.7) * 43758.5453; return v - floor(v); };

  // ---------- matrices (column by column, as WebGL has them) ----------
  const mul = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3]; return o; };
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const unit = (a) => { const l = hypot(...a) || 1; return a.map((v) => v / l); };
  const look = (eye, f, up) => { const r = unit(cross(f, up)), u = cross(r, f); return new Float32Array([r[0], u[0], -f[0], 0, r[1], u[1], -f[1], 0, r[2], u[2], -f[2], 0, -dot(r, eye), -dot(u, eye), dot(f, eye), 1]); };
  const persp = (fov, ar, n, f) => { const t = 1 / tan(fov / 2); return new Float32Array([t / ar, 0, 0, 0, 0, t, 0, 0, 0, 0, (f + n) / (n - f), -1, 0, 0, 2 * f * n / (n - f), 0]); };
  const ortho = (r, d) => new Float32Array([1 / r, 0, 0, 0, 0, 1 / r, 0, 0, 0, 0, -1 / d, 0, 0, 0, 0, 1]);

  // ---------- the shaders ----------
  const MAT = {plain: 0, brick: 1, rooftile: 2, boards: 3, tiles: 4, carpet: 5, grass: 6, gravel: 7, slabs: 8, glass: 9, lamp: 10, marble: 11, fence: 12, laminate: 13, leaves: 14, render: 15, concrete: 16, soil: 17, screen: 18, stripes: 19, herring: 20, solar: 21, wool: 22, lit: 23, bulb: 24, clear: 25, paving: 26, pebbles: 27, sheer: 28};
  const MAXR = 32, MAXW = 8;
  // (wall: 1 a wall inside, 2 an outside one with the way it faces: both cut down while you look in;
  // 3 the garden's own fence, with the way out: low where it's between you and the garden)
  const VS_COMMON = `
    layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNor; layout(location=2) in vec3 aCol; layout(location=3) in vec2 aUv; layout(location=4) in vec2 aMat; layout(location=5) in vec3 aWall;
    uniform vec3 uOff; uniform vec2 uCam; uniform float uOpen, uIn, uInner, uLow, uHigh;
    // (over: how far above the cut, for what's sliced off there rather than squashed down to it: fract .5)
    vec3 placed(out float over) {
      vec3 p = aPos; float cut = 99.;
      if (aWall.x > 2.5) cut = mix(5., .8, smoothstep(0., .4, dot(aWall.yz, uCam)));
      else if (aWall.x > 1.5) cut = mix(5., mix(uHigh, uLow, smoothstep(-.12, .3, dot(aWall.yz, uCam))), uOpen);
      else if (aWall.x > .5) cut = mix(5., uInner, uIn);
      over = -1.; if (aWall.x > .5 && fract(aWall.x) > .4) { over = p.z - cut; return p; }
      if (aWall.x > .5) p.z = min(p.z, max(cut - (fract(aWall.x) > .1 ? .012 : 0.), 0.));   // (windows and doors a touch lower: they'd flicker with the wall's cut top)
      return p;
    }`;
  const VS = `#version 300 es
    precision highp float;${VS_COMMON}
    uniform mat4 uVP, uLight; out vec3 vPos, vNor, vCol, vWorld, vSh; out vec2 vUv; flat out vec2 vMat; out float vTop, vOver;
    #ifdef SOLID
    uniform vec4 uRoom[${MAXR}];
    #endif
    void main() { vec3 p = placed(vOver); vTop = aWall.x > .5 && aWall.x < 2.5 && aPos.z > p.z + .001 ? 1. : 0.; vPos = p; vNor = aNor; vCol = aCol; vUv = vec2(aUv.x, aUv.y - (aWall.x > .5 && abs(aNor.z) < .5 ? aPos.z - p.z : 0.)); vMat = aMat; vWorld = p + uOff;
      vec4 s = uLight * vec4(p + uOff, 1.); vSh = s.xyz * .5 + .5; gl_Position = uVP * vec4(p + uOff, 1.);
      #ifdef SOLID
      if (aMat.x > 9.5 && aMat.x < 10.5) { int r = int(floor(aMat.y + .5)); if (r < 0 || uRoom[r].a < .01) gl_Position = vec4(2., 2., 2., 1.); }   // (a lamp's glow, while it's off)
      #endif
    }`;
  const FS = `#version 300 es
    precision highp float; precision highp sampler2DShadow;
    in vec3 vPos, vNor, vCol, vWorld, vSh; in vec2 vUv; flat in vec2 vMat; in float vTop, vOver; out vec4 oCol;
    uniform vec3 uSun, uSunCol, uSky, uGround, uEye, uFog; uniform vec4 uRoom[${MAXR}], uLamp[${MAXR}], uWin[${MAXW}]; uniform float uWinR[${MAXW}];
    uniform float uAlpha, uSel, uPulse, uNight, uOpenF, uShOn, uSnow; uniform vec4 uTile, uAoBox; uniform sampler2DShadow uShadow; uniform sampler2D uAo;
    float h1(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
    float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h1(i), h1(i + vec2(1, 0)), f.x), mix(h1(i + vec2(0, 1)), h1(i + vec2(1, 1)), f.x), f.y); }
    // a line every 1, w wide, fading to its average when it's too fine to see
    float linesAt(float v, float w, float d) { float g = abs(fract(v - .5) - .5); return mix(1. - smoothstep(w * .5 - d * .5, w * .5 + d, g), w, clamp(d * 2.2, 0., 1.)); }
    float lines(float v, float w) { return linesAt(v, w, fwidth(v)); }
    vec3 tint(vec3 c, float k) { return c * (1. + k); }
    // (SIMPLE: for slower devices. The joints between bricks, tiles and boards, and not much else)
    #ifdef SIMPLE
    vec3 material(int m, vec2 u, vec3 c) {
      if (m == 1) c *= 1.04 - .2 * lines(u.y / .075, .15);
      else if (m == 2) c *= 1.06 - .36 * lines(u.y / .11, .22);
      else if (m == 3 || m == 13) c *= 1.02 - .2 * lines(u.x / .16, .05);
      else if (m == 4 || m == 8 || m == 11) c *= 1. - .25 * max(lines(u.x / .5, .03), lines(u.y / .5, .03));
      else if (m == 12) c *= 1. - .3 * lines(u.y / .14, .1);
      else if (m == 26) c *= 1. - .25 * max(lines(u.x + mod(floor(u.y), 2.) * .5, .02), lines(u.y, .03));
      else if (m == 27) c = tint(c, (h1(floor(u * 18.)) - .5) * .3 * clamp(1.3 - fwidth(u.x) * 18., 0., 1.));
      else if (m == 19) c *= mix(1., .8, step(.5, fract(u.x / .3)));
      else if (m == 6 || m == 7) c = tint(c, (noise(u * .8) - .5) * .2);
      else if (m == 21) c = mix(c, vec3(.05, .07, .12), max(lines(u.x / .2, .03), lines(u.y / .2, .03)) * .5);
      return c;
    }
    #else
    vec3 material(int m, vec2 u, vec3 c) {
      float fine = clamp(1. - fwidth(u.x) * 7., 0., 1.) * clamp(1. - fwidth(u.y) * 7., 0., 1.);
      if (m == 1) { vec2 b = vec2(u.x / .225, u.y / .075); b.x += mod(floor(b.y), 2.) * .5; float t = h1(floor(b)), f = clamp(1.4 - fwidth(u.y) * 20., 0., 1.) * clamp(1.4 - fwidth(u.x) * 6.5, 0., 1.); c = tint(c, (t - .5) * .34 * f); c = mix(c, vec3(.62, .55, .47), max(linesAt(b.x, .055, fwidth(u.x) / .225) * clamp(1.6 - fwidth(u.x) * 90., 0., 1.), lines(b.y, .15) * .8) * .5); }
      else if (m == 2) { vec2 b = vec2(u.x / .17, u.y / .11); b.x += mod(floor(b.y), 2.) * .5; c = tint(c, (h1(floor(b)) - .5) * .5 * clamp(1.4 - fwidth(u.y) * 14., 0., 1.) * clamp(1.4 - fwidth(u.x) * 8., 0., 1.) + (noise(u * .9) - .5) * .22); c *= 1. - .42 * lines(b.y, .22) - .22 * linesAt(b.x, .08, fwidth(u.x) / .17); }
      else if (m == 3) { vec2 b = vec2(u.x / .14, u.y / 1.25); b.y += h1(vec2(floor(b.x), 3.)) * 7.; float t = h1(floor(b)); c = tint(c, (t - .5) * .26); c = tint(c, (noise(vec2(u.x * 34., u.y * 2.6 + t * 20.)) - .5) * .16 * fine); c *= 1. - .3 * max(lines(b.x, .05), lines(b.y, .006)); }
      else if (m == 13) { vec2 b = vec2(u.x / .19, u.y / 1.3); b.y += h1(vec2(floor(b.x), 5.)) * 5.; c = tint(c, (h1(floor(b)) - .5) * .13 + (noise(vec2(u.x * 30., u.y * 2.)) - .5) * .08 * fine); c *= 1. - .13 * lines(b.x, .03); }
      else if (m == 4) { vec2 r = mat2(.7071, -.7071, .7071, .7071) * u / .33; c = tint(c, (h1(floor(r)) - .5) * .05); c = mix(c, vec3(.2, .19, .19), max(lines(r.x, .035), lines(r.y, .035)) * .72); }
      else if (m == 11) { vec2 b = u / .3; c = tint(c, (h1(floor(b)) - .5) * .4); c += smoothstep(.47, .5, noise(u * 9. + noise(u * 4.) * 3.)) * smoothstep(.55, .5, noise(u * 9. + noise(u * 4.) * 3.)) * .12 * fine; c = mix(c, vec3(.45), max(lines(b.x, .03), lines(b.y, .03)) * .5); }
      else if (m == 5) c = tint(c, (noise(u * 46.) - .5) * .17 * fine + (noise(u * 3.) - .5) * .04);
      else if (m == 6) c = tint(c, (noise(u * 1.3) - .5) * .3 + (noise(u * 17.) - .5) * .3 * fine + (noise(u * .3) - .5) * .25);
      else if (m == 7) c = tint(c, (h1(floor(u * 21.)) - .5) * .4 * fine + (noise(u * 1.1) - .5) * .16);
      else if (m == 8) { vec2 b = u / vec2(.6, .6); b.x += mod(floor(b.y), 2.) * .5; c = tint(c, (h1(floor(b)) - .5) * .16 + (noise(u * 7.) - .5) * .09); c *= 1. - .4 * max(linesAt(b.x, .03, fwidth(u.x) / .6), lines(b.y, .03)); }
      else if (m == 26) { vec2 b = u; b.x += mod(floor(b.y), 2.) * .5; c = tint(c, (h1(floor(b) + 7.) - .5) * .13 + (noise(u * vec2(6.3, 4.2)) - .5) * .09); c *= 1. - .42 * max(linesAt(b.x, .018, fwidth(u.x)), lines(b.y, .027)); }   // (slabs of any size: u counts them)
      else if (m == 27) {   // rounded pebbles, each its own shade, dark between
        vec2 p = u * 21., i = floor(p); float far = clamp(fwidth(p.x) * 1.1 - .25, 0., 1.), d0 = 9., d1 = 9.; vec2 who = i;
        for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) { vec2 q = i + vec2(x, y), o = q + .5 + (vec2(h1(q), h1(q + 31.7)) - .5) * .5 - p; float d = length(o); if (d < d0) { d1 = d0; d0 = d; who = q; } else if (d < d1) d1 = d; }
        c = mix(tint(c, (h1(who + 5.) - .5) * .22) * mix(.3, 1.1, smoothstep(.02, .26, d1 - d0) * smoothstep(.68, .5, d0)) * (1.06 - d0 * .3), c * .86, far);
      }
      else if (m == 12) { c = tint(c, (h1(vec2(floor(u.y / .14), floor(u.x / 1.8))) - .5) * .25 + (noise(vec2(u.x * 3., u.y * 40.)) - .5) * .15 * fine); c *= 1. - .35 * lines(u.y / .14, .1); }
      else if (m == 19) c *= mix(1., .8, step(.5, fract(u.x / .3)));
      else if (m == 20) { vec2 b = u / vec2(.09, .36); float k = floor(u.x / .36); b = mod(k, 2.) < .5 ? vec2((u.x + u.y) / .11, (u.x - u.y) / .36) : vec2((u.x - u.y) / .11, (u.x + u.y) / .36); c = tint(c, (h1(floor(b)) - .5) * .3); c *= 1. - .22 * max(lines(b.x, .06), lines(u.x / .36, .02)); }
      else if (m == 21) c = mix(c, vec3(.05, .07, .12), max(lines(u.x / .2, .03), lines(u.y / .2, .03)) * .5);
      else if (m == 22) {   // the eaves: insulation laid between joists that run front to back
        float g = u.x / .5, k = abs(fract(g) - .5), roll = h1(vec2(floor(g), 7.)), e = fwidth(g) * .7, puff = noise(vec2(u.x * 5., u.y * 3.4) + roll * 9.) * .6 + noise(u * 13. + roll * 5.) * .4;
        c = mix(c * vec3(.68, .61, .52), c * 1.12, smoothstep(.2, .8, puff)); c = tint(c, (noise(u * 34.) - .5) * .5 * fine);
        c *= 1. - .75 * smoothstep(.3, .46, k + (puff - .5) * .16);
        c = mix(c, tint(vec3(.5, .33, .18), (noise(vec2(u.x * 40., u.y * 3.)) - .5) * .4 * fine), smoothstep(.45 - e, .45 + e, k));
      }
      else if (m == 14) c = tint(c, (noise(u * 7.) - .5) * .5 + (noise(u * 19.) - .5) * .4 * fine);
      else if (m == 15) c = tint(c, (noise(u * 5.) - .5) * .05);
      else if (m == 16) c = tint(c, (noise(u * 2.4) - .5) * .2 + (noise(u * 18.) - .5) * .1 * fine);
      else if (m == 17) c = tint(c, (noise(u * 2.) - .5) * .4 + (noise(u * vec2(3., 11.)) - .5) * .25);
      return c;
    }
    #endif
    float shade() {
      if (uShOn < .5) return 1.;
      vec2 q = uTile.xy + vSh.xy * uTile.z; if (vSh.x < .0 || vSh.y < .0 || vSh.x > 1. || vSh.y > 1.) return 1.;
      #ifdef SIMPLE
      return texture(uShadow, vec3(q, vSh.z - .005));
      #endif
      float s = 0., px = 1. / float(textureSize(uShadow, 0).x), z = vSh.z - .0012;
      for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) s += texture(uShadow, vec3(q + vec2(i, j) * px * 1.35, z));
      return s / 9.;
    }
    void main() {
      // (SOLID: a part that's all there and not cut away. With nothing left out dot by dot, a graphics chip can
      // skip what's hidden behind something else)
      #ifndef SOLID
      if (vOver > 0.) discard;
      if (uAlpha < .995) { ivec2 q = ivec2(gl_FragCoord.xy) & 3; int k = q.x ^ q.y; float d = float(((k & 1) << 3) | ((q.y & 1) << 2) | (k & 2) | ((q.y & 2) >> 1)) / 16. + .03; if (d > uAlpha) discard; }
      #endif
      int m = int(vMat.x + .5), room = int(floor(vMat.y + .5)); vec3 n = normalize(vNor), view = normalize(uEye - vWorld);
      vec4 lit = room >= 0 ? uRoom[room] : vec4(0.);
      vec3 base = pow(vCol, vec3(2.2)), glowing = vec3(0.);
      if (m == 24) { if (lit.a < .01) { base *= .5; } else { oCol = vec4(mix(vCol, vec3(1.), .32) * mix(1., 1.08, uNight), 1.); return; } }   // (a decoration's bulb: its own colour)
      #ifdef SOLID
      if (m == 25) m = 9;
      if (m == 10) { oCol = vec4(mix(pow(lit.rgb, vec3(.45)), vec3(1.), .55), 1.); return; }
      #else
      if (m == 28 && ((int(gl_FragCoord.x) & 1) == 1 || (int(gl_FragCoord.y) & 1) == 1)) discard;   // (a clear pane: one dot in four)
      if (m == 25) { ivec2 q = ivec2(gl_FragCoord.xy); if (((q.x + q.y) & 1) == 0 || lit.a > .02 && (q.x & 1) == 0) discard; m = 9; }   // (glass you can see a Christmas tree through)
      if (m == 10) { if (lit.a < .01) discard; oCol = vec4(mix(pow(lit.rgb, vec3(.45)), vec3(1.), .55), 1.); return; }
      #endif
      if (vTop > .5 && n.z > .5) base = pow(mix(vCol, vec3(.93, .91, .87), .85), vec3(2.2)); else base = material(m, vUv, base);
      if (uSnow > .01 && room < 0 && m != 9 && m != 18 && m != 23) base = mix(base, vec3(.88, .92, .98), uSnow * (m == 21 ? .55 : .93) * smoothstep(.35, .75, n.z + (noise(vWorld.xy * 2.3) - .5) * .3));   // (snow settles on what faces up)
      if (dot(n, view) < 0.) n = -n;
      float sh = shade(), ndl = max(dot(n, uSun), 0.), hemi = n.z * .5 + .5, ao = 1.;
      if (room >= 0) {
        // (soft dark where things meet: from a little picture of the floor, and near the skirting)
        if (n.z > .5 && vPos.z < .06) ao = texture(uAo, (vPos.xy - uAoBox.xy) / uAoBox.zw).r; else ao = 1. - .28 * exp(-max(vPos.z, 0.) * 3.2);
      } else if (n.z < .5) ao = 1. - .22 * exp(-max(vWorld.z, 0.) * 2.);
      vec3 light = mix(uGround, uSky, hemi) * ao + uSunCol * ndl * sh * (room >= 0 ? .82 : 1.);
      if (room >= 0 && m != 9) {
        vec3 l = uLamp[room].xyz - vPos; float d2 = dot(l, l), r = uLamp[room].w; l = normalize(l);
        float wrap = max(dot(n, l) * .72 + .28, 0.), att = 1.25 / (1. + d2 / (r * r) * 1.7);
        light += lit.rgb * lit.a * wrap * att * ao * mix(1.5, 2.1, uNight);
        light *= mix(1., mix(.6, 1.06, lit.a), uOpenF * (1. - uNight * .5));   // (by day too, an unlit room is a little dimmer than a lit one)
        if (abs(uSel - float(room)) < .5) light += vec3(.1, .2, .34) * (.55 + .45 * uPulse) * (n.z > .5 ? 1. : .35);
      }
      #ifndef SIMPLE
      else if (room < 0) for (int i = 0; i < ${MAXW}; i++) { int wr = int(uWinR[i]); if (wr < 0) continue; vec3 l = uWin[i].xyz - vWorld; float d2 = dot(l, l); if (d2 > 60.) continue; vec4 q = uRoom[wr]; light += q.rgb * q.a * max(dot(n, normalize(l)) * .8 + .2, 0.) * uWin[i].w / (1. + d2 * .55) * uNight; }
      #endif
      if (m == 22) light = light * .16 + uSky * .02;   // (it's dark in there, whatever the sun's doing)
      vec3 c = base * light;
      if (m == 9) {
        // a window: the sky in it by day; at night the room's light behind it
        vec3 r = reflect(-view, n); float fr = .18 + .72 * pow(1. - abs(dot(n, view)), 3.);
        c = mix(vec3(.035, .05, .07), mix(uGround, uSky, clamp(r.z * .5 + .6, 0., 1.)) * 1.05, fr) + pow(max(dot(r, uSun), 0.), 180.) * uSunCol * sh;
        float see = lit.a * mix(.4, 1., uNight) * mix(1., .35, uOpenF);
        c = mix(c, lit.rgb * mix(.9, 1.55, uNight) * (.78 + .22 * smoothstep(-.6, .6, vUv.y)), see);
      }
      if (m == 18) c += vec3(.03, .05, .09);
      if (m == 23) c = base * 1.25;   // (a screen that's on, a light on a charger)
      if (m == 21) { vec3 r = reflect(-view, n); c = mix(c, uSky, .06 + .4 * pow(1. - abs(dot(n, view)), 3.)) + pow(max(dot(r, uSun), 0.), 160.) * uSunCol * sh * .18; }
      c = (c * (2.51 * c + .03)) / (c * (2.43 * c + .59) + .14);
      oCol = vec4(pow(clamp(c, 0., 1.), vec3(1. / 2.2)), 1.);
    }`;
  const VS_SH = `#version 300 es
    precision highp float;${VS_COMMON}
    uniform mat4 uLight; flat out float vM; out float vOver; void main() { vM = aMat.x; gl_Position = uLight * vec4(placed(vOver) + uOff, 1.); }`;
  const FS_SH = `#version 300 es
    precision mediump float; flat in float vM; in float vOver; void main() { if (vOver > 0. || vM > 8.5 && vM < 10.5 || vM > 23.5) discard; }`;
  // ---------- the builder ----------
  const HEX = new Map(), hex = (h) => { let c = HEX.get(h); if (!c) { const s = String(h || '#cccccc'); c = [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16) / 255); if (HEX.size > 4000) HEX.clear(); HEX.set(h, c); } return c; };
  const mixOf = (a, b, t) => { const p = hex(a), q = hex(b); return '#' + p.map((v, i) => clamp(v + (q[i] - v) * t)).map((v) => round(v * 255).toString(16).padStart(2, '0')).join(''); };
  const shadeOf = (h, k) => { const c = hex(h).map((v) => clamp(k > 0 ? v + (1 - v) * k : v * (1 + k))); return '#' + c.map((v) => round(v * 255).toString(16).padStart(2, '0')).join(''); };
  // Triangles for one part of the house (a floor, a roof...): 16 numbers a corner
  class Mesh {
    // (the room it's written in is used again by the next one, once the graphics chip has it: `done`)
    constructor() { this.buf = Mesh.spare || new Float32Array(131072); Mesh.spare = null; this.len = 0; this.room = -1; this.wall = [0, 0, 0]; this.m = null; this.mn = null; }
    done() { if (!Mesh.spare || Mesh.spare.length < this.buf.length) Mesh.spare = this.buf; this.buf = null; }
    get v() { return this.buf.subarray(0, this.len); }
    // (what's drawn next is turned by r and moved to x, y, z; T is all the turns and moves it's inside, as one)
    at(x, y, z, r, fn) {
      const {m, mn, T} = this, a = r * PI / 180, p = T || [1, 0, 0, 0, 0], c = cos(a), s = sin(a), C = p[0] * c - p[1] * s, S = p[1] * c + p[0] * s, X = p[0] * x - p[1] * y + p[2], Y = p[1] * x + p[0] * y + p[3], Z = z + p[4];
      this.T = [C, S, X, Y, Z]; this.m = (q) => [q[0] * C - q[1] * S + X, q[0] * S + q[1] * C + Y, q[2] + Z]; this.mn = (n) => [n[0] * C - n[1] * S, n[0] * S + n[1] * C, n[2]]; fn(); this.T = T; this.m = m; this.mn = mn;
    }
    put(p, n, col, uv, mat) {
      let i = this.len, b = this.buf; if (i + 16 > b.length) { this.buf = new Float32Array(b.length * 2); this.buf.set(b); b = this.buf; } const T = this.T, w = this.wall; this.len = i + 16;
      if (T) { b[i++] = p[0] * T[0] - p[1] * T[1] + T[2]; b[i++] = p[0] * T[1] + p[1] * T[0] + T[3]; b[i++] = p[2] + T[4]; } else { b[i++] = p[0]; b[i++] = p[1]; b[i++] = p[2]; }
      b[i++] = n[0]; b[i++] = n[1]; b[i++] = n[2]; b[i++] = col[0]; b[i++] = col[1]; b[i++] = col[2]; b[i++] = uv[0]; b[i++] = uv[1]; b[i++] = mat; b[i++] = this.room; b[i++] = w[0]; b[i++] = w[1]; b[i] = w[2];
    }
    // A flat shape with corners P in order round it (3 or more, no dents); uv: along it, in metres
    face(P, color, mat = 0, uv = null, n = null) {
      if (Mesh.coarse && P.length < 5 && mat !== MAT.bulb && mat !== MAT.lamp) { const a = P[0], c = P[2], q = P[1]; if (abs(a[0] - c[0]) + abs(a[1] - c[1]) + abs(a[2] - c[2]) < .06 && abs(a[0] - q[0]) + abs(a[1] - q[1]) + abs(a[2] - q[2]) < .06) return; }   // (coarse: for slower devices, nothing too small to see, and round things with fewer sides)
      n = n || unit(cross([0, 1, 2].map((i) => P[1][i] - P[0][i]), [0, 1, 2].map((i) => P[2][i] - P[0][i])));
      if (!isFinite(n[0])) return; const N = this.mn ? this.mn(n) : n, col = typeof color === 'string' ? hex(color) : color;
      const U = uv || P.map((p) => { const q = this.m ? this.m(p) : p; return abs(N[2]) > .7 ? [q[0], q[1]] : [abs(N[0]) > abs(N[1]) ? q[1] : q[0], q[2]]; });
      for (let i = 1; i < P.length - 1; i++) for (const k of [0, i, i + 1]) this.put(P[k], N, col, U[k], mat);
    }
    box(x0, y0, z0, x1, y1, z1, color, mat = 0, skip = '') {
      if (x1 - x0 < 1e-4 || y1 - y0 < 1e-4 || z1 - z0 < 1e-4) return; const f = (s, P, n) => { if (!skip.includes(s)) this.face(P, color, mat, null, n); };
      f('f', [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]], [0, -1, 0]); f('b', [[x1, y1, z0], [x0, y1, z0], [x0, y1, z1], [x1, y1, z1]], [0, 1, 0]);
      f('l', [[x0, y1, z0], [x0, y0, z0], [x0, y0, z1], [x0, y1, z1]], [-1, 0, 0]); f('r', [[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]], [1, 0, 0]);
      f('t', [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], [0, 0, 1]); f('d', [[x0, y1, z0], [x1, y1, z0], [x1, y0, z0], [x0, y0, z0]], [0, 0, -1]);
    }
    // (a round post, or a cone or shade with a different top)
    tube(x, y, z0, z1, r0, r1, color, mat = 0, n = 14, cap = true) {
      if (Mesh.coarse) n = min(n, max(r0, r1) < .06 ? 4 : max(r0, r1) < .25 ? 6 : 10);
      const col = hex(color), P = (i, r, z) => { const a = i / n * 2 * PI; return [x + cos(a) * r, y + sin(a) * r, z]; }, k = (r0 - r1) / max(.01, z1 - z0);
      for (let i = 0; i < n; i++) { const a = [P(i, r0, z0), P(i + 1, r0, z0), P(i + 1, r1, z1), P(i, r1, z1)], nn = [i, i + 1, i + 1, i].map((j) => { const t = j / n * 2 * PI, q = unit([cos(t), sin(t), k]); return this.mn ? this.mn(q) : q; }); for (const j of [0, 1, 2, 0, 2, 3]) this.put(a[j], nn[j], col, [i / n * r0 * 6.3, a[j][2]], mat); }
      if (cap && r1 > .004) this.face(Array.from({length: n}, (_, i) => P(i, r1, z1)), color, mat, null, [0, 0, 1]);
    }
    ball(x, y, z, r, color, mat = 0, sq = 1, n = 12, rough = 0, seed = 0) {
      if (Mesh.coarse) n = r < .06 ? 4 : min(n, r < .4 ? 6 : 8);
      const col = hex(color), P = (i, j) => { const a = i / n * 2 * PI, b = (j / (n / 2) - .5) * PI, k = 1 + rough * (hash((i % n) * 7 + seed, j) - .5); return [cos(a) * cos(b) * k, sin(a) * cos(b) * k, sin(b) * k]; };
      for (let i = 0; i < n; i++) for (let j = 0; j < n / 2; j++) { const q = [P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)]; for (const t of [0, 1, 2, 0, 2, 3]) { const v = q[t], N = unit(v); this.put([x + v[0] * r, y + v[1] * r, z + v[2] * r * sq], this.mn ? this.mn(N) : N, col, [v[0] * r + v[2] * r, v[1] * r + v[2] * r * .6], mat); } }
    }
    // an oval lying flat, a by b its half sizes, from z0 up to z1
    oval(x, y, z0, a, b, z1, color, mat = 0, n = 28) { if (Mesh.coarse) n = min(n, 14); const P = Array.from({length: n}, (_, i) => [x + cos(i / n * 2 * PI) * a, y + sin(i / n * 2 * PI) * b]); this.face(P.map((p) => [...p, z1]), color, mat, null, [0, 0, 1]); P.forEach((p, i) => { const q = P[(i + 1) % n], t = (i + .5) / n * 2 * PI; this.face([[...p, z0], [...q, z0], [...q, z1], [...p, z1]], color, 0, null, unit([cos(t) / a, sin(t) / b, 0])); }); }
    // a round bar from p to q
    limb(p, q, r0, r1, color, n = 6) {
      if (Mesh.coarse) n = min(n, max(r0, r1) < .05 ? 3 : 5);
      const d = unit([0, 1, 2].map((i) => q[i] - p[i])), a = unit(cross(d, abs(d[2]) > .9 ? [1, 0, 0] : [0, 0, 1])), b = cross(d, a), col = hex(color), N = (i) => { const t = i / n * 2 * PI; return [0, 1, 2].map((k) => a[k] * cos(t) + b[k] * sin(t)); };
      for (let i = 0; i < n; i++) { const u = N(i), v = N(i + 1), P = [p.map((c, k) => c + u[k] * r0), p.map((c, k) => c + v[k] * r0), q.map((c, k) => c + v[k] * r1), q.map((c, k) => c + u[k] * r1)], M = [u, v, v, u]; for (const j of [0, 1, 2, 0, 2, 3]) this.put(P[j], this.mn ? this.mn(M[j]) : M[j], col, [0, 0], 0); }
    }
    // A shape on the flat with any outline (dents and all), at height z
    flat(poly, z, color, mat = 0, up = 1, uv = null) { const col = hex(color), n = [0, 0, up]; for (const t of triangles(poly)) for (const i of up > 0 ? t : t.slice().reverse()) this.put([poly[i][0], poly[i][1], z], n, col, uv ? uv(poly[i]) : poly[i], mat); }
  }
  const area2 = (P) => P.reduce((t, p, i) => { const q = P[(i + 1) % P.length]; return t + p[0] * q[1] - q[0] * p[1]; }, 0);
  function triangles(P) {
    let I = P.map((_, i) => i); if (area2(P) < 0) I.reverse(); const out = [], turn = (a, b, c) => (P[b][0] - P[a][0]) * (P[c][1] - P[a][1]) - (P[b][1] - P[a][1]) * (P[c][0] - P[a][0]);
    for (let guard = 0; I.length > 3 && guard < 500; guard++) {
      let cut = false;
      for (let i = 0; i < I.length; i++) { const a = I[(i + I.length - 1) % I.length], b = I[i], c = I[(i + 1) % I.length]; if (turn(a, b, c) <= 1e-9) { if (abs(turn(a, b, c)) < 1e-9) { I.splice(i, 1); cut = true; break; } continue; }
        if (I.some((k) => k !== a && k !== b && k !== c && turn(a, b, k) > 0 && turn(b, c, k) > 0 && turn(c, a, k) > 0)) continue; out.push([a, b, c]); I.splice(i, 1); cut = true; break; }
      if (!cut) break;
    }
    if (I.length === 3) out.push(I); return out;
  }
  // A shape with no dents, less a box [x0, y0, x1, y1]: what's left of it, in pieces
  function without(P, [x0, y0, x1, y1]) {
    const cut = (Q, i, v, k) => { const out = []; Q.forEach((p, n) => { const q = Q[(n + 1) % Q.length], a = (p[i] - v) * k, b = (q[i] - v) * k; if (a >= 0) out.push(p); if (a * b < 0) { const t = a / (a - b); out.push([lerp(p[0], q[0], t), lerp(p[1], q[1], t)]); } }); return out; };
    const mid = cut(cut(P, 0, x0, 1), 0, x1, -1); return [cut(P, 0, x0, -1), cut(P, 0, x1, 1), cut(mid, 1, y0, -1), cut(mid, 1, y1, 1)].filter((q) => q.length > 2 && abs(area2(q)) > 1e-5);
  }
  const inside = (x, y, P) => { let h = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) if ((P[i][1] > y) !== (P[j][1] > y) && x < (P[j][0] - P[i][0]) * (y - P[i][1]) / (P[j][1] - P[i][1]) + P[i][0]) h = !h; return h; };
  const middle = (P) => { let x = 0, y = 0, a = 0; P.forEach((p, i) => { const q = P[(i + 1) % P.length], c = p[0] * q[1] - q[0] * p[1]; a += c; x += (p[0] + q[0]) * c; y += (p[1] + q[1]) * c; }); const m = [x / (3 * a), y / (3 * a)]; return inside(m[0], m[1], P) ? m : P.reduce((t, p) => [t[0] + p[0] / P.length, t[1] + p[1] / P.length], [0, 0]); };

  const EXT = .26, INT = .12;
  const FLOORS = {oak: ['#d9a866', 'boards'], laminate: ['#dcb27d', 'laminate'], tiles: ['#efe8da', 'tiles'], carpet: ['#b9aa95', 'carpet'], greycarpet: ['#8f8a86', 'carpet'], creamcarpet: ['#e3ded5', 'carpet'], marble: ['#23252b', 'marble'], concrete: ['#b4b1ab', 'concrete'], stone: ['#cfc8bb', 'slabs'], herring: ['#c08a50', 'herring'], white: ['#ecebe7', 'plain']};
  const SKINS = {brick: ['#b4573c', 'brick'], render: ['#f2f0ea', 'render'], party: ['#d9d3c8', 'render'], plain: ['#e7e2d9', 'plain'], timber: ['#a98256', 'fence']};

  /* A roof as flat pieces: [a, b, c] each, its height a + b x + c y (the lowest is the roof there).
   * hip: like a gable, whose ends slope too: `ends` can keep one upright ("brick"...), "hip" or null slopes. */
  const hipOf = (r) => { const [x0, y0, x1, y1] = r.rect, my = r.axis ? r.axis === 'y' : y1 - y0 > x1 - x0, L = my ? y1 - y0 : x1 - x0, half = (my ? x1 - x0 : y1 - y0) / 2, E = [0, 1].map((i) => { const s = (r.ends || [])[i]; return s && s !== 'hip' ? s : null; }), n = E.filter((e) => !e).length, inset = min(half, L / max(n, 1)); return {my, L, half, E, inset, k: (r.ridge - r.eaves) / half, ke: (r.ridge - r.eaves) / inset}; };
  function planes(r) {
    if (!r.rect) return []; const [x0, y0, x1, y1] = r.rect;
    if (r.t === 'lean') { const k = (r.z1 - r.z0) / (y1 - y0); return [[r.z0 - k * y0, 0, k]]; }
    if (r.t === 'flat') return [[r.z - .2, 0, 0]];
    const up = (i, at, k, s) => { const p = [r.eaves - s * k * at, 0, 0]; p[i + 1] = s * k; return p; };
    if (r.t === 'hip') { const h = hipOf(r), a = h.my ? 0 : 1, e = 1 - a; return [up(a, r.rect[a], h.k, 1), up(a, r.rect[a + 2], h.k, -1), ...(h.E[0] ? [] : [up(e, r.rect[e], h.ke, 1)]), ...(h.E[1] ? [] : [up(e, r.rect[e + 2], h.ke, -1)])]; }
    const a = r.axis === 'y' ? 0 : 1, k = (r.ridge - r.eaves) / ((r.rect[a + 2] - r.rect[a]) / 2); return [up(a, r.rect[a], k, 1), up(a, r.rect[a + 2], k, -1)];
  }
  const roofZ = (r, x, y) => min(...planes(r).map((p) => p[0] + p[1] * x + p[2] * y));
  // How high the roof is over a point (from the building's floor level), or null where there's none
  function roofAt(roofs, x, y, over) {
    let z = null;
    for (const r of roofs || []) {
      if (!r.rect || (over !== undefined && r.over !== over)) continue; const [x0, y0, x1, y1] = r.rect, m = r.t === 'lean' || r.t === 'flat' ? .03 : .3; if (x < x0 - m || x > x1 + m || y < y0 - .3 || y > y1 + .3) continue;
      const v = roofZ(r, x, y);
      z = z === null ? v : max(z, v);
    }
    return z;
  }

  /* One floor: its rooms' outlines run along the middle of the walls, so an edge two rooms share is
   * an inside wall, and any other an outside one. Openings are cut where they fall on them. */
  function buildFloor(M, F, B, index) {
    const h = F.height || 2.5, slab = F.slab ?? .22, near = (a, b) => hypot(a[0] - b[0], a[1] - b[1]) < .03;
    const corners = []; for (const r of F.rooms) for (const p of r.poly) if (!corners.some((q) => near(p, q))) corners.push(p);
    const pieces = new Map(), snap = (p) => corners.findIndex((q) => near(p, q));
    for (const r of F.rooms) {
      const P = area2(r.poly) > 0 ? r.poly : r.poly.slice().reverse(), rev = area2(r.poly) <= 0;
      P.forEach((a, i) => {
        const b = P[(i + 1) % P.length], L = hypot(b[0] - a[0], b[1] - a[1]), u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L];
        const on = corners.map((q) => [(q[0] - a[0]) * u[0] + (q[1] - a[1]) * u[1], abs((q[0] - a[0]) * u[1] - (q[1] - a[1]) * u[0]), q]).filter(([s, d]) => d < .03 && s > -.03 && s < L + .03).sort((p, q) => p[0] - q[0]);
        const edge = rev ? P.length - 2 - i < 0 ? P.length - 1 : P.length - 2 - i : i;
        for (let k = 0; k < on.length - 1; k++) { const p = snap(on[k][2]), q = snap(on[k + 1][2]); if (p === q) continue; const id = p < q ? p + '-' + q : q + '-' + p; if (!pieces.has(id)) pieces.set(id, {a: corners[p], b: corners[q], sides: []}); pieces.get(id).sides.push({r, n: [u[1], -u[0]], skin: (r.skin || {})[edge]}); }
      });
    }
    const list = [...pieces.values()], outer = list.filter((w) => w.sides.length === 1);
    for (const w of list) { w.L = hypot(w.b[0] - w.a[0], w.b[1] - w.a[1]); w.u = [(w.b[0] - w.a[0]) / w.L, (w.b[1] - w.a[1]) / w.L]; }
    for (const w of list) {
      w.ext = w.sides.length === 1; w.t = w.ext ? EXT : INT;
      for (const [x0, y0, x1, y1, t] of F.thick || []) { const l = hypot(x1 - x0, y1 - y0), v = [(x1 - x0) / l, (y1 - y0) / l], m = [(w.a[0] + w.b[0]) / 2 - x0, (w.a[1] + w.b[1]) / 2 - y0], s = m[0] * v[0] + m[1] * v[1]; if (abs(m[0] * v[1] - m[1] * v[0]) < .06 && s > 0 && s < l && abs(v[0] * w.u[1] - v[1] * w.u[0]) < .05) w.t = t; }
    }
    for (const w of list) {
      if (w.ext) { w.n = w.sides[0].n; w.open = w.sides[0].skin === 'none'; }
      // (its corners filled, however sharp)
      const fill = (p, dir) => { const o = (w.ext ? outer : list).find((q) => q !== w && (near(q.a, p) || near(q.b, p)) && abs(q.u[0] * w.u[1] - q.u[1] * w.u[0]) > .02); if (!o) return 0; const v = near(o.a, p) ? o.u : [-o.u[0], -o.u[1]], c = clamp(v[0] * dir[0] + v[1] * dir[1], -.95, .95); return w.ext ? w.t / 2 * tan(Math.acos(c) / 2) : min(w.t, o.t) / 2 - .003; };   // (an inside wall stops within the one it meets, however thick it is)
      w.ea = fill(w.a, [-w.u[0], -w.u[1]]); w.eb = fill(w.b, w.u);
    }
    const top = (x, y) => { const z = roofAt(B.roofs, x, y, F.id); return z === null ? h + slab - .012 : clamp(z - F.z - (F.attic ? .05 : .025), .02, F.attic ? 9 : h + slab + 3); };
    // (where a wall's top changes: under a ridge, or past the edge of a lean-to)
    const ridgeCuts = (w) => {
      const out = [], put = (s, e = 0) => { if (s > .05 && s < w.L - .05) out.push(...(e ? [s - e, s + e] : [s])); };
      for (const r of B.roofs || []) if (r.rect && r.over === F.id) {
        if (r.t === 'lean' || r.t === 'flat') { for (const i of [0, 1]) if (abs(w.u[i]) > .1) for (const x of [r.rect[i] - .03, r.rect[i + 2] + .03]) put((x - w.a[i]) / w.u[i], .003); continue; }
        const f = planes(r).map((p) => [p[0] + p[1] * w.a[0] + p[2] * w.a[1], p[1] * w.u[0] + p[2] * w.u[1]]), low = (s) => min(...f.map((q) => q[0] + q[1] * s));
        f.forEach((p, i) => f.slice(i + 1).forEach((q) => { if (abs(p[1] - q[1]) < 1e-4) return; const s = (q[0] - p[0]) / (p[1] - q[1]); if (p[0] + p[1] * s < low(s) + 1e-3) put(s); }));
      }
      return out;
    };
    const wins = [], open = (F.openings || []).map((o) => {
      let best = null; for (const w of list) { const d = [o.at[0] - w.a[0], o.at[1] - w.a[1]], s = d[0] * w.u[0] + d[1] * w.u[1], off = abs(d[0] * w.u[1] - d[1] * w.u[0]); if (s > -.05 && s < w.L + .05 && off < .35 && (!best || off < best.off)) best = {w, s, off}; }
      const K = {window: [.95, 2.1], door: [0, 2.03], french: [0, 2.08], front: [0, 2.08], arch: [0, 2.1], garage: [0, 2.1], gap: [0, 2.35]}[o.k] || [0, 2];
      return best && {...o, wall: best.w, p: [best.w.a[0] + best.w.u[0] * best.s, best.w.a[1] + best.w.u[1] * best.s], z0: o.sill ?? K[0], z1: o.head ?? K[1]};
    }).filter(Boolean);
    // (which wall of its room: n, e, s or w, by the way it faces; n is the back of the house)
    const wallSide = (s) => abs(s.n[0]) > abs(s.n[1]) ? (s.n[0] > 0 ? 'e' : 'w') : s.n[1] > 0 ? 'n' : 's';
    M.wall = [0, 0, 0];
    for (const w of list) {
      if (w.open) continue;
      const cuts = open.map((o) => { const d = [o.p[0] - w.a[0], o.p[1] - w.a[1]], s = d[0] * w.u[0] + d[1] * w.u[1]; return abs(d[0] * w.u[1] - d[1] * w.u[0]) < .05 && abs(o.wall.u[0] * w.u[1] - o.wall.u[1] * w.u[0]) < .02 ? {s0: s - o.w / 2, s1: s + o.w / 2, o} : null; }).filter((q) => q && q.s1 > 0 && q.s0 < w.L);
      if (w.ext) { if (w.ea > .01) w.ea -= .003; if (w.eb > .01) w.eb -= .003; } const S = [-w.ea, w.L + w.eb, ...ridgeCuts(w)]; for (const q of cuts) S.push(max(q.s0, -w.ea), min(q.s1, w.L + w.eb)); S.sort((a, b) => a - b);
      const n = [w.u[1], -w.u[0]], side = (k) => { const s = w.sides.find((q) => (q.n[0] * n[0] + q.n[1] * n[1] > 0) !== k > 0); return s; };   // (the room on the side n·k points to)
      M.wall = w.ext ? [2, w.n[0], w.n[1]] : [1, 0, 0];
      const skinName = w.ext ? w.sides[0].skin || F.skin || 'brick' : null;
      const face = (k) => { const s = side(k); if (s) return {col: hex((s.r.walls || {})[wallSide(s)] || s.r.wall || '#f4f1ea'), mat: 0, room: s.r.i, dado: s.r.dado && !(s.r.dado.skip || []).some((q) => { const x = (w.a[0] + w.b[0]) / 2, y = (w.a[1] + w.b[1]) / 2; return x >= q[0] && x <= q[2] && y >= q[1] && y <= q[3]; }) ? s.r.dado : null}; const q = SKINS[skinName] || SKINS.brick; return {col: hex(skinName === 'brick' && B.brick ? B.brick : q[0]), mat: MAT[q[1]], room: -1}; };
      const A = face(1), Z = face(-1), pt = (s, k) => [w.a[0] + w.u[0] * s + n[0] * k * w.t / 2, w.a[1] + w.u[1] * s + n[1] * k * w.t / 2];
      const slice = (s0, s1, z0, z1, cap0, cap1) => {
        const t0 = z1 === null ? top(...pt(s0, 0)) : z1, t1 = z1 === null ? top(...pt(s1, 0)) : z1; if (t0 <= z0 && t1 <= z0) return;
        const uv = (s, z) => [s + w.a[0] * w.u[0] + w.a[1] * w.u[1], z + F.z];
        for (const [k, f] of [[1, A], [-1, Z]]) { const p = pt(s0, k), q = pt(s1, k); M.room = f.room; const N = [n[0] * k, n[1] * k, 0], quad = (a0, b0, b1, col, mat) => { const a = f.room < 0 && a0 === 0 ? -.02 : a0; return M.face([[...p, a], [...q, a], [...q, b1], [...p, b0]], col, mat, [uv(s0, a), uv(s1, a), uv(s1, b1), uv(s0, b0)], N); }, d = f.dado && f.dado.h;
          if (d && z0 < d && min(t0, t1) > d) { quad(z0, d, d, hex(f.dado.color), MAT[f.dado.mat] || 0); quad(d, t0, t1, f.col, 0); const o = .025, pr = (c, z) => [c[0] + N[0] * o, c[1] + N[1] * o, z]; M.face([pr(p, d - .035), pr(q, d - .035), pr(q, d + .035), pr(p, d + .035)], '#fbfaf6', 0, null, N); M.face([[...p, d + .035], [...q, d + .035], pr(q, d + .035), pr(p, d + .035)], '#fbfaf6', 0, null, [0, 0, 1]); } else quad(z0, t0, t1, f.col, f.mat);
          if (f.room >= 0 && z0 < .01 && min(t0, t1) > .2) { const o = .018, pr = (c, z) => [c[0] + N[0] * o, c[1] + N[1] * o, z]; M.face([pr(p, 0), pr(q, 0), pr(q, .13), pr(p, .13)], '#fbfaf6', 0, null, N); M.face([[...p, .13], [...q, .13], pr(q, .13), pr(p, .13)], '#fbfaf6', 0, null, [0, 0, 1]); } }
        const e = w.ext ? (A.room < 0 ? A : Z) : A, wh = hex('#f7f4ee'); M.room = e.room;
        const T = [[...pt(s0, 1), t0], [...pt(s1, 1), t1], [...pt(s1, -1), t1], [...pt(s0, -1), t0]]; M.room = A.room >= 0 ? A.room : Z.room; M.face(T, w.ext ? hex('#ece6db') : wh, 0, null, [0, 0, 1]); if (z0 > .01) M.face(T.map((q) => [q[0], q[1], z0]), wh, 0, null, [0, 0, -1]);
        for (const [c, s, t, d] of [[cap0, s0, t0, -1], [cap1, s1, t1, 1]]) if (c) { M.room = c === 2 ? M.room : e.room; const p = pt(s, 1), q = pt(s, -1); M.face([[...p, z0], [...q, z0], [...q, t], [...p, t]], c === 2 ? wh : e.col, c === 2 ? 0 : e.mat, [[0, z0 + F.z], [w.t, z0 + F.z], [w.t, t + F.z], [0, t + F.z]], [w.u[0] * d, w.u[1] * d, 0]); }
      };
      for (let i = 0; i < S.length - 1; i++) {
        const s0 = S[i], s1 = S[i + 1]; if (s1 - s0 < .004) continue; const m = (s0 + s1) / 2, q = cuts.find((c) => m > c.s0 && m < c.s1), ends = [s0 <= -w.ea + .001 ? 1 : 2, s1 >= w.L + w.eb - .001 ? 1 : 2];
        if (!q) slice(s0, s1, 0, null, ends[0], ends[1]); else { if (q.o.z0 > .01) slice(s0, s1, 0, q.o.z0, 0, 0); slice(s0, s1, q.o.z1, null, 0, 0); }
      }
    }
    // (a Christmas tree by its room's window can be seen through it from outside)
    const by = (it, o) => ['window', 'french', 'folding'].includes(o.k) && o.wall.ext && hypot(it.x - o.at[0], it.y - o.at[1]) < 2 && inside(it.x, it.y, o.wall.sides[0].r.poly), seen = (F.items || []).filter((it) => it.t === 'xmastree' && !it.away && !it.out && open.some((o) => by(it, o)));
    for (const o of open) { o.clear = F.glass && o.wall.ext || seen.some((it) => by(it, o)); fitting(M, o, F, B, wins); }
    // the floor in each room, and the slab under it all
    M.wall = [0, 0, 0];
    // (with an opening where stairs come up)
    const wells = (F.items || []).filter((it) => it.t === 'stairwell').map((it) => { const a = (it.r || 0) * PI / 180, w = it.w || .85, d = it.d || 1.6, x = (abs(cos(a)) * w + abs(sin(a)) * d) / 2, y = (abs(sin(a)) * w + abs(cos(a)) * d) / 2; return [it.x - x, it.y - y, it.x + x, it.y + y]; });
    for (const r of F.rooms) { const [c, m] = FLOORS[r.floor] || FLOORS.oak; let T = triangles(r.poly).map((t) => t.map((i) => r.poly[i])); for (const q of wells) T = T.flatMap((t) => without(t, q)); for (const t of T) { M.room = r.i; M.face(t.map((p) => [p[0], p[1], 0]), r.floorColor || c, MAT[m], t, [0, 0, 1]); M.room = -1; M.face(t.map((p) => [p[0], p[1], -.14]), '#cfc9bf', 0, null, [0, 0, -1]); } }
    for (const w of outer) { const k = EXT / 2 - .02, p = (q, s) => [q[0] + w.n[0] * k + w.u[0] * s, q[1] + w.n[1] * k + w.u[1] * s]; const a = p(w.a, -w.ea), b = p(w.b, w.eb); M.face([[...a, -.14], [...b, -.14], [...b, 0], [...a, 0]], '#d8d2c7', 0, null, [w.n[0], w.n[1], 0]); }
    // (a line let into a floor: r.inlay is {line: [[x, y], ...], w, color})
    for (const r of F.rooms) if (r.inlay) { M.room = r.i; const L = r.inlay.line, k = (r.inlay.w || .07) / 2; for (let i = 0; i < L.length - 1; i++) { const [p, q] = [L[i], L[i + 1]]; M.box(min(p[0], q[0]) - k, min(p[1], q[1]) - k, .001, max(p[0], q[0]) + k, max(p[1], q[1]) + k, .006, r.inlay.color || '#6b4526'); } }
    // (what's past the rooms, under the eaves and over a bay: insulation between the joists, or boards with eaves: 'boards')
    for (const P of F.plates || []) { M.room = -1; for (const t of triangles(P).map((q) => q.map((i) => P[i])).flatMap((q) => wells.reduce((L, r) => L.flatMap((u) => without(u, r)), [q]))) M.face(t.map((p) => [p[0], p[1], -.006]), F.eaves === 'boards' ? '#cdbfa6' : '#ecd08c', F.eaves === 'boards' ? MAT.boards : MAT.wool, t, [0, 0, 1]); P.forEach((p, i) => { const q = P[(i + 1) % P.length]; M.face([[...p, -.15], [...q, -.15], [...q, -.006], [...p, -.006]], F.eaves === 'boards' ? '#d9d3c7' : '#8f7a5c'); }); }
    if (F.porch) buildPorch(M, B, F.porch);
    // (what's fixed to the outside of the walls: part of the shell, and cut away with its wall)
    for (const it of F.items || []) if (it.out) { M.room = -1; M.at(it.x, it.y, it.z || 0, it.r || 0, () => furniture(M, it, F)); }
    for (const it of seen) { M.wall = [0, 0, 0]; M.room = F.rooms.find((r) => inside(it.x, it.y, r.poly)).i; M.at(it.x, it.y, it.z || 0, it.r || 0, () => furniture(M, it, F)); }
    M.shell = M.len / 16;   // (what comes after is hidden while the floor is covered)
    for (const b of F.blocks || []) { M.room = b.room ? (F.rooms.find((r) => r.id === b.room) || {i: -1}).i : -1; M.wall = [1, 0, 0]; const c = b.color || '#f4f1ea', m = MAT[b.mat] || 0, H = b.h || h, [x0, y0, x1, y1] = b.rect, zt = (x, y) => min(H, top(x, y));
      if (!F.attic) M.box(x0, y0, 0, x1, y1, H, c, m); else { const n = 4, Y = Array.from({length: n + 1}, (_, i) => lerp(y0, y1, i / n)), wall = (p, q, N) => M.face([[...p, 0], [...q, 0], [...q, zt(...q)], [...p, zt(...p)]], c, m, null, N); wall([x0, y0], [x1, y0], [0, -1, 0]); wall([x0, y1], [x1, y1], [0, 1, 0]); for (let i = 0; i < n; i++) { const [a, d] = [Y[i], Y[i + 1]]; wall([x0, a], [x0, d], [-1, 0, 0]); wall([x1, a], [x1, d], [1, 0, 0]); M.face([[x0, a, zt(x0, a)], [x1, a, zt(x1, a)], [x1, d, zt(x1, d)], [x0, d, zt(x0, d)]], c, m, null, [0, 0, 1]); } }   // (under a sloping roof, cut to it)
      M.wall = [0, 0, 0]; }
    for (const it of F.items || []) { if (it.out || seen.includes(it)) continue; M.wall = [0, 0, 0]; const rm = F.rooms.find((r) => inside(it.x, it.y, r.poly)); M.room = rm ? rm.i : -1; M.at(it.x, it.y, it.z || 0, it.r || 0, () => furniture(M, it, F)); }
    for (const r of F.rooms) for (const [x, y, z] of r.lamps) { M.room = r.i; M.ball(x, y, z, .11, '#fff2c8', MAT.lamp, 1, 10); }
    return {wins, list, open, h, clear: !!F.glass || seen.length > 0};
  }

  // Doors, windows and their frames, in the wall they're in
  function fitting(M, o, F, B, wins) {
    const w = o.wall, r = atan2(w.u[1], w.u[0]) * 180 / PI, white = '#f8f7f3', H = o.z1 - o.z0, W = o.w, t = min(w.t, .16), n = [w.u[1], -w.u[0]], flip = w.ext && w.n[0] * n[0] + w.n[1] * n[1] < 0 ? -1 : 1;
    M.wall = w.ext ? [2.25, w.n[0], w.n[1]] : [1.25, 0, 0]; const room = w.sides[0].r.i; M.room = room;
    // (in the wall's own directions: x along it, y through it; outside is towards -y·flip)
    M.at(o.p[0], o.p[1], 0, r, () => {
      const y = w.ext ? -flip * .05 : 0, fr = .05, F0 = (x0, x1, z0, z1, d = .035, col = white) => { M.room = w.ext ? -1 : room; M.box(x0, y - d, z0, x1, y + d, z1, col); };
      const pane = (x0, x1, z0, z1) => { M.room = room; M.face([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]], '#9fc4dc', o.clear ? MAT.clear : MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], [0, -flip, 0]); };
      const frame = (x0, x1, z0, z1, cols = 1, rows = 0, lead = 0) => {
        F0(x0, x0 + fr, z0, z1); F0(x1 - fr, x1, z0, z1); F0(x0 + fr, x1 - fr, z1 - fr, z1); F0(x0 + fr, x1 - fr, z0, z0 + fr); pane(x0 + fr, x1 - fr, z0 + fr, z1 - fr);
        for (let i = 1; i < cols; i++) { const x = lerp(x0, x1, i / cols); F0(x - fr * .6, x + fr * .6, z0 + fr, z1 - fr); } for (let i = 1; i < rows; i++) { const z = lerp(z0, z1, i / rows); F0(x0 + fr, x1 - fr, z - .012, z + .012, .02); }
        for (let i = 1; i < lead; i++) if (i % (lead / cols)) { const x = lerp(x0, x1, i / lead); F0(x - .01, x + .01, z0 + fr, z1 - fr, .016); }
      };
      const lining = (col = white) => { M.room = room; for (const [a, b] of [[-W / 2, -W / 2 + .035], [W / 2 - .035, W / 2]]) M.box(a, -w.t / 2 - .02, 0, b, w.t / 2 + .02, o.z1, col); M.box(-W / 2, -w.t / 2 - .02, o.z1 - .035, W / 2, w.t / 2 + .02, o.z1 + .03, col); };
      // (a door leaf hung at one side, open by so many degrees into the side it opens to)
      const leaf = (hx, dir, len, deg, col, glazed, out = 1) => { const a = (dir > 0 ? 0 : 180) + deg * dir * out; M.room = w.ext && glazed !== 2 ? -1 : room; M.at(hx, y, 0, a, () => { const z1 = o.z1 - .04; if (glazed) { for (const [a0, a1, b0, b1] of [[0, .09, .01, z1], [len - .09, len, .01, z1], [.09, len - .09, z1 - .1, z1], [.09, len - .09, .01, glazed === 2 ? .75 : .22]]) M.box(a0, -.022, b0, a1, .022, b1, col); M.room = room; M.face([[.09, 0, .22], [len - .09, 0, .22], [len - .09, 0, z1 - .1], [.09, 0, z1 - .1]], '#9fc4dc', o.clear ? MAT.clear : MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], [0, -1, 0]); M.room = -1; for (let i = 1; i < 4; i++) M.box(.09, -.012, .22 + i * .43, len - .09, .012, .24 + i * .43, col); }
        else if (o.boards) { M.box(0, -.022, .01, len, .022, z1, col); for (let i = 1; i < 6; i++) for (const s of [-1, 1]) M.box(.1 + i * (len - .2) / 6 - .004, s > 0 ? .022 : -.024, .12, .1 + i * (len - .2) / 6 + .004, s > 0 ? .024 : -.022, z1 - .1, shadeOf(col, -.35)); } else { M.box(0, -.022, .01, len, .022, z1, col); const p = shadeOf(col, -.1); for (const s of [-1, 1]) for (const [z, q] of [[.18, .72], [1.0, .82]]) M.box(.1, s > 0 ? .022 : -.026, z, len - .1, s > 0 ? .026 : -.022, z + q, p); } M.box(len - .1, -.055, .98, len - .05, .055, 1.02, '#8d7a55'); }); };
      // (what's live: o.live 0 to 1, how far open; o.shut 0 to 1, how far its blind's down)
      const live = o.live, ajar = live > .01;
      const paint = o.color || (w.ext ? '#f5f4ef' : '#c99a5e');
      if (o.k === 'window') { frame(-W / 2, W / 2, o.z0, o.z1, o.cols || max(1, round(W / .65)), o.rows || 0, o.lead || 0); if (ajar) { const n = o.cols || max(1, round(W / .65)), q = W / n - .04, za = o.z0 + .05, zb = o.z1 - .05; M.room = -1; M.at(-W / 2 + .03, w.ext ? -flip * (w.t / 2 + .01) : 0, 0, -flip * 55 * live, () => { for (const [a, b, c, d] of [[0, .05, za, zb], [q - .05, q, za, zb], [.05, q - .05, zb - .05, zb], [.05, q - .05, za, za + .05]]) M.box(a, -.02, c, b, .02, d, white); M.face([[.05, 0, za + .05], [q - .05, 0, za + .05], [q - .05, 0, zb - .05], [.05, 0, zb - .05]], '#b9d6e8', MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], [0, -1, 0]); }); } M.room = w.ext ? -1 : room; M.box(-W / 2 - .06, w.ext && flip > 0 ? -w.t / 2 - .06 : w.t / 2 - .1, o.z0 - .06, W / 2 + .06, w.ext && flip > 0 ? -w.t / 2 + .1 : w.t / 2 + .06, o.z0, '#e9e4d8'); }
      else if (o.k === 'door') { lining(o.boards ? white : shadeOf(paint, .25)); const hs = o.hinge === 'b' ? 1 : -1; leaf(hs * (W / 2 - .035), -hs, W - .07, live !== undefined ? live * (o.open || 72) : o.open ?? 72, paint, o.glazed ? 1 : 0, o.swing === '-' ? -1 : 1); }
      else if (o.k === 'french') { lining(); for (const s of [-1, 1]) leaf(s * (W / 2 - .035), -s, W / 2 - .037, live !== undefined ? live * (o.open || 75) : o.open ?? 0, o.color || white, 1, o.swing === '-' ? -1 : 1); }
      else if (o.k === 'folding' && (live !== undefined ? live < .5 : o.open === 0)) { lining(); const n = o.leaves || 3, e = (W - .07) / n; for (let i = 0; i < n; i++) { const a = -W / 2 + .035 + i * e, z = o.z1 - .04; M.room = room; const B = (x0, x1, z0, z1, d = .02) => M.box(x0, -d, z0, x1, d, z1, white); B(a + .005, a + .09, .01, z); B(a + e - .09, a + e - .005, .01, z); B(a + .09, a + e - .09, z - .1, z); B(a + .09, a + e - .09, .01, .5); for (const k of [-1, 1]) M.face([[a + .09, k * .004, .5], [a + e - .09, k * .004, .5], [a + e - .09, k * .004, z - .1], [a + .09, k * .004, z - .1]], '#9fc4dc', o.clear ? MAT.clear : MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], [0, k, 0]); B(a + e / 2 - .01, a + e / 2 + .01, .5, z - .1, .012); for (let j = 1; j < 4; j++) B(a + .09, a + e - .09, .5 + j * (z - .6) / 4 - .01, .5 + j * (z - .6) / 4 + .01, .012); } }
      else if (o.k === 'folding') { lining(); const m = W / 4; for (const s of [-1, 1]) for (let i = 0; i < 2; i++) M.at(s * (W / 2 - .05), 0, 0, 0, () => { M.room = room; M.box(s > 0 ? -.42 : 0, i * .09 - .07, .01, s > 0 ? 0 : .42, i * .09 - .03, o.z1 - .04, white); }); }
      else if (o.k === 'front') { const d = min(.92, W * .58), sl = (W - d) / 2; lining(); if (o.top) { const z = o.z1; frame(-W / 2 + .03, W / 2 - .03, z - o.top, z - .03); o.z1 = z - o.top; } if (sl > .15) { frame(-W / 2 + .03, -d / 2, 0, o.z1 - .03, 1, 4); frame(d / 2, W / 2 - .03, 0, o.z1 - .03, 1, 4); } M.room = -1; leaf(-d / 2, 1, d, 70 * (live || 0), paint, 0); if (o.wreath && !o.bare) M.at(-d / 2, y, 0, 70 * (live || 0), () => M.at(d / 2, -flip * .03, o.z1 * .7, flip > 0 ? 0 : 180, () => PIECES.wreath(M, {c: o.wreath}))); for (let i = 0; i < (ajar ? 0 : o.lights || 0); i++) { const x = (i - (o.lights - 1) / 2) * .26; M.room = room; for (const s of [-1, 1]) M.face([[x - .055, y + s * .03, 1.0], [x + .055, y + s * .03, 1.0], [x + .055, y + s * .03, 1.85], [x - .055, y + s * .03, 1.85]], '#9fc4dc', o.clear ? MAT.clear : MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], [0, s, 0]); } }
      else if (o.k === 'garage') { M.room = -1; const up = (live || 0) * .88 * o.z1; for (let i = 0; i < 9; i++) if (i * o.z1 / 9 + up < o.z1 - .02) M.box(-W / 2, y - .03, i * o.z1 / 9 + .012 + up, W / 2, y + .03, min(o.z1, (i + 1) * o.z1 / 9 + up), i % 2 ? '#f1f0ec' : '#e9e8e3'); F0(-W / 2, -W / 2 + .06, 0, o.z1, .06); F0(W / 2 - .06, W / 2, 0, o.z1, .06); }
      else if (o.k === 'arch' || o.k === 'gap') { if (!w.ext) lining(); }
      if (o.shut > .02) { M.room = room; const yb = w.ext ? flip * (w.t / 2 + .015) : 0, zt = o.z1 + .04, zl = lerp(zt, o.k === 'window' ? o.z0 - .02 : .05, o.shut); M.box(-W / 2 - .04, yb - .012, zl, W / 2 + .04, yb + .012, zt, o.blind || '#ded8ca'); M.box(-W / 2 - .04, yb - .018, zl - .02, W / 2 + .04, yb + .018, zl + .01, '#c9c2b3'); }
      if (w.ext && !['garage', 'gap', 'arch'].includes(o.k)) { const q = [o.p[0] + w.n[0] * .7, o.p[1] + w.n[1] * .7]; wins.push({x: q[0], y: q[1], z: o.k === 'window' ? (o.z0 + o.z1) / 2 : 1.1, a: W * H * (o.k === 'front' ? .25 : 1), room}); }
    });
    M.wall = [0, 0, 0];
  }
  /* The furniture: each drawn round its own middle, its back to +y (r turns it, anticlockwise from
   * above, in degrees). w along x, d along y, h up; c its colour. */
  // a rail's upright: turned, with square ends
  const spindle = (M, x, y, z, h, c) => { M.box(x - .017, y - .017, z, x + .017, y + .017, z + h * .2, c); M.tube(x, y, z + h * .2, z + h * .5, .011, .018, c, 0, 6, false); M.tube(x, y, z + h * .5, z + h * .8, .018, .011, c, 0, 6, false); M.box(x - .017, y - .017, z + h * .8, x + .017, y + .017, z + h, c); };
  const disc = (M, x, y, z, r, c, n = 24, mat = 0) => M.face(Array.from({length: n}, (_, i) => [x + cos(i / n * 2 * PI) * r, y, z + sin(i / n * 2 * PI) * r]), c, mat, null, [0, -1, 0]);
  // an outside light's glow, there while it's on (its place among the rooms: see setHouse)
  const LIGHTS = ['lantern', 'walllight', 'pendant', 'postlight', 'spotlight', 'stringlights', 'xmastree', 'garland', 'fairylights', 'pumpkin'];
  // Decorations, and when they're up (month-day): `season` or `when` on one says otherwise
  const DECOR = {xmastree: 'christmas', garland: 'christmas', fairylights: 'christmas', snowman: 'christmas', pumpkin: 'halloween'}, SEASONS = {christmas: ['12-01', '01-06'], halloween: ['10-18', '11-02']};
  const isUp = (o, season, mode, day) => { if (mode === 'on' || mode === 'off') return mode === 'on'; const s = o.season || season; if (s === 'always') return true; const [a, b] = Array.isArray(o.when) && o.when.length === 2 ? o.when : SEASONS[s] || SEASONS.christmas; return a <= b ? day >= a && day <= b : day >= a || day <= b; };
  const today = () => { const d = new Date(), p = (n) => String(n).padStart(2, '0'); return `${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
  const BULBS = ['#ffd9a0'];
  /* Where lights on a house run: `along` some of roof (its front edge, up and over a gable there), left and right (down
   * the front's corners), and any `path` or `paths` of [x, y, z] of their own. z is from the ground. */
  function fairyRuns(o, H) {
    const out = [...(o.paths || []), ...(o.path ? [o.path] : [])].filter((p) => Array.isArray(p) && p.length > 1), al = o.along || [], T = (H.roofs || []).filter((r) => r.rect && ['gable', 'hip', 'flat'].includes(r.t)).sort((a, b) => (b.eaves ?? b.z) - (a.eaves ?? a.z))[0]; if (!T || !al.length) return out;
    const [x0, y0, x1] = T.rect, flat = T.t === 'flat', front = T.t === 'gable' && T.axis === 'y', half = (front ? x1 - x0 : T.rect[3] - y0) / 2, k = flat ? 0 : (T.ridge - T.eaves) / half, v = flat ? .12 : T.over_ ?? .28, e = (flat ? T.z : T.eaves) - (flat ? .06 : v * k), y = y0 - (front ? .2 : v + .08);
    if (al.includes('roof')) {
      if (front) out.push([[x0 - v, y, e], [(x0 + x1) / 2, y, T.ridge - .04], [x1 + v, y, e]]);
      else { const L = [[x0 - .1, y, e]]; for (const g of (H.roofs || []).filter((r) => r.t === 'frontgable' && r.over === T.over).sort((a, b) => a.x0 - b.x0)) { const m = (g.x0 + g.x1) / 2, h = (g.x1 - g.x0) / 2, dz = .2 * (g.ridge - g.eaves) / h, q = g.y - .2; L.push([m - h - .2, y, e], [m - h - .2, q, g.eaves - dz], [m, q, g.ridge - .02], [m + h + .2, q, g.eaves - dz], [m + h + .2, y, e]); } L.push([x1 + (T.cut === 'max' ? 0 : .1), y, e]); out.push(L); }
    }
    for (const [s, x, d] of [['left', x0, 1], ['right', x1, -1]]) if (al.includes(s)) out.push([[x + d * .05, y0 - .04, e], [x + d * .05, y0 - .04, .3]]);
    return out;
  }
  const runAt = (P, s) => { for (let i = 0; i + 1 < P.length; i++) { const l = hypot(...P[i].map((v, k) => P[i + 1][k] - v)); if (s <= l || i + 2 === P.length) { const t = l ? min(1, s / l) : 0; return P[i].map((v, k) => lerp(v, P[i + 1][k], t)); } s -= l; } return P[0]; }, runLen = (P) => P.slice(1).reduce((t, p, i) => t + hypot(...p.map((v, k) => v - P[i][k])), 0);
  const gem = (M, x, y, z, r, c, mat) => { const V = [[r, 0, 0], [0, r, 0], [-r, 0, 0], [0, -r, 0]].map((q) => [x + q[0], y + q[1], z]); for (let i = 0; i < 4; i++) { const a = V[i], b = V[(i + 1) % 4]; M.face([a, b, [x, y, z + r]], c, mat); M.face([b, a, [x, y, z - r]], c, mat); } };
  const bulb = (M, o, x, y, z, r, i) => { const C = o.colors && o.colors.length ? o.colors : BULBS, was = M.room; M.room = o.light >= 0 ? o.light : was; gem(M, x, y, z, r, C[i % C.length], MAT.bulb); M.room = was; };
  // a string of lights: where it is, t of the way along (from x, y at z0 to `to`), hanging down between its ends
  const strung = (o, t) => { const a = o.z0 ?? 2.3, [X, Y, Z = a] = o.to || [o.x + 3, o.y, a], d = o.sag ?? hypot(X - o.x, Y - o.y) * .07; return [(X - o.x) * t, (Y - o.y) * t, lerp(a, Z, t) - 4 * d * t * (1 - t)]; };
  // where an outside light shines from: [x, y, z] from its own place, before it's turned
  const shineAt = (o) => o.t === 'xmastree' ? [[0, 0, (o.h || 2) * .5]] : o.t === 'pumpkin' ? [[0, -.25, .2]] : o.t === 'garland' ? [strung(o, .5)] : o.t === 'stringlights' ? [.2, .5, .8].map((t) => strung(o, t)) : [o.t === 'pendant' ? [0, -.08, o.z0 || 1.9] : o.t === 'postlight' ? [0, 0, (o.h || .9) - .1] : o.t === 'spotlight' ? [0, .35, .45] : o.t === 'walllight' ? [0, -.12, (o.z0 || 1.65) + .1] : [0, -.08, o.h || 1.9]];
  const glow = (M, o, x, y, z, r) => { if (!(o.light >= 0)) return; const was = M.room; M.room = o.light; M.ball(x, y, z, r, '#fff2c8', MAT.lamp, 1, 10); M.room = was; };
  // a van (a car of kind 'van'): slices from front to back, [y, half its width, half its width at the top, top, bottom]
  function buildVan(M, o) {
    const c = o.c || '#eceeef', L = (o.l || 4.95) / 4.95, K = (o.w || 1.94) / 1.94, Z = (o.h || 1.96) / 1.96, dark = '#1b1c1f', glass = '#1a2029', roof = o.roof || c;
    const B = [[-2.47, .72, .7, .68, .3], [-2.4, .86, .82, .82, .22], [-2.2, .94, .88, .94, .2], [-1.62, .97, .84, 1.12, .2], [-.86, .97, .834, 1.86, .2], [-.6, .97, .82, 1.95, .2], [2.3, .97, .82, 1.96, .2], [2.44, .95, .82, 1.9, .24], [2.475, .92, .8, 1.8, .34]].map(([y, w, v, t, b]) => [y * L, w * K, v * K, t * Z, b]), belt = 1.08 * Z;
    const ring = ([y, w, v, t, b]) => { const m = min(t * .97, belt); return [[w * .95, y, b], [w, y, b + min(.2, (m - b) * .4)], [w * .985, y, m], [v, y, t]]; }, nor = (P, s) => { const n = unit(cross([0, 1, 2].map((k) => P[2][k] - P[0][k]), [0, 1, 2].map((k) => P[3][k] - P[1][k]))); return n[0] * s < 0 ? n.map((v) => -v) : n; };
    for (let i = 0; i < B.length - 1; i++) { const p = ring(B[i]), q = ring(B[i + 1]), a = p[3], b = q[3]; for (const s of [-1, 1]) for (let j = 0; j < 3; j++) { const f = (v) => [v[0] * s, v[1], v[2]], P = [f(p[j]), f(q[j]), f(q[j + 1]), f(p[j + 1])]; M.face(P, j ? c : dark, 0, null, nor(P, s)); } M.face([[-a[0], a[1], a[2]], [a[0], a[1], a[2]], [b[0], b[1], b[2]], [-b[0], b[1], b[2]]], i > 3 ? roof : shadeOf(c, .04), 0, null, unit([0, a[2] - b[2], b[1] - a[1]])); }
    for (const [S, s] of [[B[0], -1], [B[B.length - 1], 1]]) { const r = ring(S); M.face([...r, ...r.slice().reverse().map((v) => [-v[0], v[1], v[2]])], s < 0 ? dark : c, 0, null, [0, s, 0]); }
    { const [a, b] = [B[3], B[4]], n = unit([0, a[3] - b[3], b[0] - a[0]]), at = (t, k) => [lerp(a[0], b[0], t) + n[1] * .012, lerp(a[2], b[2], t) * k, lerp(a[3], b[3], t) + n[2] * .012], u = at(.05, .97), v = at(.96, .95); M.face([[-u[1], u[0], u[2]], [u[1], u[0], u[2]], [v[1], v[0], v[2]], [-v[1], v[0], v[2]]], glass, MAT.screen, null, n); }
    const wall = (y, z, out = .008) => { if (z > belt) return .955 * K - (z - belt) * .155 * K / Z + out; let i = 0; while (i < B.length - 2 && B[i + 1][0] < y) i++; const t = clamp((y - B[i][0]) / (B[i + 1][0] - B[i][0])), p = ring(B[i]), q = ring(B[i + 1]), R = [0, 1, 2, 3].map((k) => [lerp(p[k][0], q[k][0], t), lerp(p[k][2], q[k][2], t)]); for (let k = 0; k < 3; k++) if (z <= R[k + 1][1] || k === 2) return lerp(R[k][0], R[k + 1][0], clamp((z - R[k][1]) / (R[k + 1][1] - R[k][1] || 1))) + out; };
    for (const s of [-1, 1]) {
      const on = (P, col, mat = 0, out = .008) => M.face(P.map(([y, z]) => [s * wall(y * L, z * Z, out), y * L, z * Z]), col, mat, null, unit([s, 0, .2]));
      on([[-1.5, 1.14], [-.42, 1.14], [-.42, 1.76], [-.9, 1.76]], glass, MAT.screen); for (const y of [-1.42, -.34, .82]) on([[y, .42], [y + .012, .42], [y + .012, 1.08], [y, 1.08]], shadeOf(c, -.4)); on([[-.34, 1.08], [-.328, 1.08], [-.328, 1.8], [-.34, 1.8]], shadeOf(c, -.4), 0, .009); on([[.82, 1.08], [.832, 1.08], [.832, 1.8], [.82, 1.8]], shadeOf(c, -.4), 0, .009); on([[.84, 1.0], [2.3, 1.0], [2.3, 1.03], [.84, 1.03]], shadeOf(c, -.3)); for (const y of [-.52, -.24]) on([[y, .92], [y + .16, .92], [y + .16, .95], [y, .95]], dark, 0, .02);
      if (o.windows) for (const [a, b] of [[-.22, .7], [.94, 2.2]]) on([[a, 1.16], [b, 1.16], [b, 1.74], [a, 1.74]], glass, MAT.screen); on([[-2.3, .5], [2.3, .5], [2.3, .57], [-2.3, .57]], dark, 0, .004);
      for (const y of [-1.58 * L, 1.42 * L]) buildWheel(M, s, wall(y, .4, .004), y, .335); M.box(min(s * .95, s * 1.14) * K, -1.36 * L, 1.1 * Z, max(s * .95, s * 1.14) * K, -1.22 * L, 1.34 * Z, dark);
      for (const [P, n] of [[[[.42, -2.465, .69], [.66, -2.465, .69], [.77, -2.405, .81], [.46, -2.405, .81]], [0, -.89, .45]], [[[.46, -2.4, .82], [.77, -2.4, .82], [.84, -2.24, .916], [.6, -2.24, .916]], [0, -.51, .86]]]) M.face(P.map(([x, y, z]) => [s * x * K, y * L + n[1] * .012, z * Z + n[2] * .012]), '#eef2f5', 0, null, n); M.box(min(s * .8, s * .9) * K, 2.45 * L, .82 * Z, max(s * .8, s * .9) * K, 2.49 * L, 1.32 * Z, '#9c1a20');
      M.face([[s * .06, 2.482 * L, 1.18 * Z], [s * .7 * K, 2.482 * L, 1.18 * Z], [s * .66 * K, 2.482 * L, 1.7 * Z], [s * .06, 2.482 * L, 1.7 * Z]], glass, MAT.screen, null, [0, 1, 0]);
    }
    M.face([[-.36 * K, -2.476 * L, .7 * Z], [.36 * K, -2.476 * L, .7 * Z], [.38 * K, -2.416 * L, .812 * Z], [-.38 * K, -2.416 * L, .812 * Z]], dark, 0, null, [0, -.89, .45]); M.box(-.006, 2.475 * L, .42, .006, 2.482 * L, 1.8 * Z, shadeOf(c, -.4)); M.box(-.9 * K, 2.4 * L, .26, .9 * K, 2.53 * L, .44, dark); M.box(-.88 * K, -2.5 * L, .26, .88 * K, -2.36 * L, .5, dark); M.box(-.26, -2.515 * L, .38, .26, -2.5 * L, .49, '#f2f2ee'); M.box(-.6, 2.482 * L, .62, -.08, 2.495 * L, .73, '#e9c93c');   // (its number plates are blank)
  }
  const buildWheel = (M, s, x, y, r) => { const n = 20, R = (q, a) => Array.from({length: n}, (_, i) => [s * a, y + cos(i / n * 2 * PI) * q, r + sin(i / n * 2 * PI) * q]), N = [s, 0, 0], O = R(r, x + .02), I = R(r, x - .2); M.face(R(r + .06, x).map((v) => [v[0], v[1], max(.19, v[2])]), '#1b1c1f', 0, null, N); M.face(O, '#17181b', 0, null, N); M.face(R(r * .66, x + .026), '#8d9298', 0, null, N); M.face(R(r * .24, x + .032), '#4c5056', 0, null, N); for (let i = 0; i < 5; i++) { const a = i * 1.257; M.face(Array.from({length: 8}, (_, j) => [s * (x + .03), y + cos(a) * r * .44 + cos(j * PI / 4) * .035, r + sin(a) * r * .44 + sin(j * PI / 4) * .035]), '#33363b', 0, null, N); } for (let i = 0; i < n; i++) M.face([O[i], O[(i + 1) % n], I[(i + 1) % n], I[i]], '#17181b', 0, null, [0, cos(i / n * 2 * PI), sin(i / n * 2 * PI)]); };
  // a pane of glass you can see through, standing on the line from x0, y0 to x1, y1 (none on slower devices, where it'd be solid: the frame says it's there)
  const clearPane = (M, x0, y0, z0, x1, y1, z1) => { if (!Mesh.coarse) M.face([[x0, y0, z0], [x1, y1, z0], [x1, y1, z1], [x0, y0, z1]], '#dcebf1', MAT.sheer); };
  // ---------- appliances ----------
  const APP_ICON = {washer: '<rect x="5" y="3.5" width="14" height="17" rx="1.5"/><circle cx="12" cy="13" r="4"/><path d="M8 6.5h2"/>', dishwasher: '<rect x="5" y="3.5" width="14" height="17" rx="1.5"/><path d="M5 8h14M9 17a3 3 0 0 1 6 0zM12 11.5v1"/>', oven: '<rect x="4.5" y="4.5" width="15" height="15" rx="1.5"/><path d="M4.5 9h15M8 13h8M8 6.8h.5M11.8 6.8h.5"/>', cooker: '<rect x="4.5" y="4.5" width="15" height="15" rx="1.5"/><path d="M4.5 9h15M8 13h8M8 6.8h.5M11.8 6.8h.5"/>', vacuum: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.4"/><path d="M7 6h10"/>'};
  const OVERHEAD = ['rug', 'garland', 'picture', 'clock', 'mirror', 'shelf', 'aircon', 'wallunits', 'curtains', 'towelrail', 'radiator', 'walllight', 'camera', 'doorbell', 'pipe', 'trunking', 'stairwell', 'vacuum', 'pendant'];   // (a robot vacuum goes under these, or they're part of the wall)
  // "Clear" on something that's finished is kept in this browser
  const DONE_KEY = 'house-view-cleared', cleared = () => { try { return JSON.parse(localStorage.getItem(DONE_KEY)) || {}; } catch (e) { return cleared.mem || {}; } }, seenDone = (m) => cleared()[m.key] >= m.done, clearDone = (m) => { const all = {...cleared(), [m.key]: m.done}; cleared.mem = all; try { localStorage.setItem(DONE_KEY, JSON.stringify(all)); } catch (e) { /* (only until the page is closed, then) */ } };
  const robotShape = (M, col) => { const c = col || '#2c2f34', top = shadeOf(c, .14); M.tube(0, 0, .015, .08, .165, .17, c, 0, 26); M.tube(0, 0, .08, .092, .17, .15, top, 0, 26); M.tube(0, .02, .092, .115, .045, .042, shadeOf(c, -.2), 0, 16); M.box(-.03, -.12, .09, .03, -.108, .096, '#7fd3ff', MAT.lit); M.tube(0, 0, .018, .05, .174, .174, '#17181b', 0, 26, false); };
  const PIECES = {
    sofa(M, o) { const w = o.w || 2.1, d = o.d || .92, c = o.c || '#5c636b', q = shadeOf(c, .08), ch = o.chaise; M.box(-w / 2, -d / 2, .06, w / 2, d / 2, .4, shadeOf(c, -.1)); M.box(-w / 2, d / 2 - .24, .4, w / 2, d / 2, .82, c); for (const s of [-1, 1]) M.box(s > 0 ? w / 2 - .2 : -w / 2, -d / 2, .4, s > 0 ? w / 2 : -w / 2 + .2, d / 2, .62, c); const n = max(2, round((w - .4) / .75)), cw = (w - .44) / n; for (let i = 0; i < n; i++) { const x = -w / 2 + .22 + i * cw; M.box(x + .012, -d / 2 + .02, .4, x + cw - .012, d / 2 - .25, .5, q); M.box(x + .03, d / 2 - .36, .5, x + cw - .03, d / 2 - .2, .86, q); }
      if (ch) { const s = ch === 'l' ? -1 : 1, x0 = s < 0 ? -w / 2 : w / 2 - .95; M.box(x0, -d / 2 - .75, .06, x0 + .95, -d / 2, .4, shadeOf(c, -.1)); M.box(x0 + .015, -d / 2 - .74, .4, x0 + .935, -d / 2 + .02, .5, q); } for (const [x, k] of [[-w / 2 + .42, o.c2 || '#8a939c'], [w / 2 - .42, shadeOf(c, .3)]]) M.at(x, d / 2 - .42, .5, 12, () => M.box(-.2, -.06, 0, .2, .06, .36, k)); },
    armchair(M, o) { PIECES.sofa(M, {w: .92, d: .9, ...o}); },
    table(M, o) { const w = o.w || 1.6, d = o.d || .9, h = o.h || .75, c = o.c || '#b98a55', l = o.legs || '#6d4a2c'; if (o.round && o.wire) { M.tube(0, 0, h - .03, h, w / 2, w / 2, c, 0, 24); for (let i = 0; i < 6; i++) { const P = (k, r, z) => [cos(k * PI / 3) * r, sin(k * PI / 3) * r, z], a = P(i, w * .28, 0), b = P(i + .5, w * .46, h * .5), e = P(i + 1, w * .28, 0), t = P(i, w * .42, h - .03), u = P(i + 1, w * .42, h - .03); for (const [p, q] of [[a, e], [a, b], [e, b], [b, t], [b, u]]) M.limb(p, q, .008, .008, l); } return; } if (o.round) { M.tube(0, 0, h - .04, h, w / 2, w / 2, c, MAT.plain, 22); M.tube(0, 0, 0, h - .04, .05, .05, l); M.tube(0, 0, 0, .03, .22, .18, l); return; }
      M.box(-w / 2, -d / 2, h - .055, w / 2, d / 2, h, c, MAT.boards); if (o.cross) { for (const s of [-1, 1]) for (const k of [-1, 1]) { const x = s * (w / 2 - .28), a = [x, k * (d / 2 - .1), 0], b = [x, -k * (d / 2 - .1), h - .055], t = .035; M.face([[a[0] - t, a[1] - .05, 0], [a[0] - t, a[1] + .05, 0], [b[0] - t, b[1] + .05, b[2]], [b[0] - t, b[1] - .05, b[2]]], l, 0, null, [-1, 0, 0]); M.face([[a[0] + t, a[1] - .05, 0], [a[0] + t, a[1] + .05, 0], [b[0] + t, b[1] + .05, b[2]], [b[0] + t, b[1] - .05, b[2]]], l, 0, null, [1, 0, 0]); for (const e of [-.05, .05]) M.face([[a[0] - t, a[1] + e, 0], [a[0] + t, a[1] + e, 0], [b[0] + t, b[1] + e, b[2]], [b[0] - t, b[1] + e, b[2]]], l, 0, null, [0, e > 0 ? 1 : -1, 0]); } }
      else for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * (w / 2 - .06) - .035, y * (d / 2 - .06) - .035, 0, x * (w / 2 - .06) + .035, y * (d / 2 - .06) + .035, h - .055, l);
      if (o.vase) { M.tube(0, 0, h, h + .17, .05, .07, '#d9a3a8', 0, 12); M.ball(0, 0, h + .29, .15, '#8fa07c', MAT.leaves, .8, 10, .6, 3); } },
    chair(M, o) { const c = o.c || '#2b2a2c', l = o.legs || '#5a4030'; for (const x of [-.18, .18]) for (const y of [-.18, .18]) M.box(x - .018, y - .018, 0, x + .018, y + .018, .43, l); M.box(-.22, -.22, .42, .22, .22, .49, c); M.box(-.21, .17, .49, .21, .225, .98, c); },
    stool(M, o) { M.tube(0, 0, .62, .67, .17, .17, o.c || '#b98a55'); for (let i = 0; i < 4; i++) { const a = i * PI / 2 + .78; M.box(cos(a) * .13 - .014, sin(a) * .13 - .014, 0, cos(a) * .13 + .014, sin(a) * .13 + .014, .63, '#3a3a3c'); } },
    bed(M, o) { const w = o.w || 1.5, d = o.d || 2.05, c = o.c || '#eceae6', f = o.frame || '#a9804f'; M.box(-w / 2 - .04, -d / 2, .1, w / 2 + .04, d / 2, .3, f); if (o.padded) { const H = o.head || 1.2; M.box(-w / 2 - .06, d / 2 - .04, .2, w / 2 + .06, d / 2 + .07, H, o.padded); const n = max(3, round(w / .3)); for (let i = 0; i < n; i++) M.box(-w / 2 - .04 + i * (w + .08) / n + .008, d / 2 - .065, .5, -w / 2 - .04 + (i + 1) * (w + .08) / n - .008, d / 2 - .04, H - .03, shadeOf(o.padded, .07)); for (let i = 1; i < n; i++) M.ball(-w / 2 - .04 + i * (w + .08) / n, d / 2 - .06, H - .25, .02, shadeOf(o.padded, -.2), 0, 1, 6); } else M.box(-w / 2 - .04, d / 2 - .02, 0, w / 2 + .04, d / 2 + .05, o.head || 1.05, f); if (o.foot) M.box(-w / 2 - .04, -d / 2 - .04, 0, w / 2 + .04, -d / 2, o.foot, f); M.box(-w / 2, -d / 2 + .02, .3, w / 2, d / 2 - .03, .52, '#fbfaf7'); M.box(-w / 2 - .035, -d / 2 + .01, .34, w / 2 + .035, d / 2 - .62, .585, c, o.pattern ? MAT.stripes : 0); M.box(-w / 2 - .037, d / 2 - .78, .345, w / 2 + .037, d / 2 - .6, .6, o.c2 || shadeOf(c, .4)); const n = w > 1.2 ? 2 : 1; for (let i = 0; i < n; i++) { const x = (i - (n - 1) / 2) * w / n; M.at(x, d / 2 - .3, .52, 0, () => { M.box(-w / n / 2 + .07, -.2, 0, w / n / 2 - .07, .2, .13, '#ffffff'); }); } if (o.throw) M.box(-w / 2 - .042, -d / 2 + .1, .345, w / 2 + .042, -d / 2 + .6, .605, o.throw); },
    bedside(M, o) { const c = o.c || '#a9804f'; M.box(-.22, -.2, .05, .22, .2, .52, c); M.box(-.19, -.206, .3, .19, -.2, .48, shadeOf(c, .15)); if (o.lamp === 'square') { M.box(-.05, -.03, .52, .05, .07, .58, '#26272a'); M.box(-.085, -.065, .62, .085, .105, .92, '#5d5f64'); } else { M.tube(0, .02, .52, .7, .05, .03, '#cfc8bb'); M.tube(0, .02, .7, .88, .13, .09, '#f6ecd6', 0, 14, true); } },
    wardrobe(M, o) { const w = o.w || 1.1, d = o.d || .58, h = o.h || 1.95, c = o.c || '#e9e6df', n = o.doors || max(2, round(w / .5)); M.box(-w / 2, -d / 2, 0, w / 2, d / 2, h, c); for (let i = 0; i < n; i++) { const x = -w / 2 + i * w / n; M.box(x + .018, -d / 2 - .016, .08, x + w / n - .018, -d / 2, h - .04, shadeOf(c, .22)); M.box(x + (i % 2 ? .05 : w / n - .07), -d / 2 - .034, h * (o.panels ? .4 : .47), x + (i % 2 ? .07 : w / n - .05), -d / 2 - .016, h * .55, o.handle || '#8a8177'); if (o.panels) for (let j = 0; j < o.panels; j++) M.box(x + .075, -d / 2 - .021, .16 + j * (h - .24) / o.panels, x + w / n - .075, -d / 2 - .016, .1 + (j + 1) * (h - .24) / o.panels, shadeOf(c, .1)); if (o.louvre) for (let z = .14; z < h - .1; z += .055) M.box(x + .06, -d / 2 - .024, z, x + w / n - .06, -d / 2 - .016, z + .03, shadeOf(c, -.12)); } },
    drawers(M, o) { const w = o.w || .9, d = o.d || .45, h = o.h || .85, c = o.c || '#c9a26c', n = o.n || 4; M.box(-w / 2, -d / 2, .04, w / 2, d / 2, h, c); for (let i = 0; i < n; i++) { const z = .08 + i * (h - .12) / n; M.box(-w / 2 + .025, -d / 2 - .014, z, w / 2 - .025, -d / 2, z + (h - .12) / n - .025, shadeOf(c, .16)); M.box(-.07, -d / 2 - .03, z + (h - .12) / n * .45, .07, -d / 2 - .014, z + (h - .12) / n * .45 + .02, '#7d766c'); } if (o.mirror) M.box(-.3, d / 2 - .07, h, .3, d / 2 - .04, h + .75, '#c3d3da', MAT.screen); },
    desk(M, o) { const w = o.w || 1.4, d = o.d || .65, c = o.c || '#c9a26c'; M.box(-w / 2, -d / 2, .7, w / 2, d / 2, .74, c, MAT.boards); if (o.legs) for (const s of [-1, 1]) { const x = s * (w / 2 - .2); M.box(x - .04, -.05, 0, x + .04, .05, .7, o.legs); M.box(x - .04, -d / 2 + .04, 0, x + .04, d / 2 - .04, .04, o.legs); } else { M.box(-w / 2, -d / 2 + .03, 0, -w / 2 + .4, d / 2, .7, shadeOf(c, -.04)); M.box(w / 2 - .05, -d / 2 + .03, 0, w / 2, d / 2, .7, shadeOf(c, -.04)); } for (let i = 0, n = o.screens || 1; i < n; i++) { const x = (i - (n - 1) / 2) * .58; M.box(x - .28, d / 2 - .2, .84, x + .28, d / 2 - .17, 1.2, '#16181d', MAT.screen); M.box(x - .03, d / 2 - .17, .74, x + .03, d / 2 - .13, .95, '#2b2d33'); } if (o.mat) M.box(-.45, -d / 2 + .06, .74, .45, -d / 2 + .38, .745, o.mat); M.box(-.11, d / 2 - .28, .74, .11, d / 2 - .08, .75, '#2b2d33'); M.box(-.22, -d / 2 + .1, .74, .22, -d / 2 + .24, .755, '#d9dadd'); if (o.chair !== 0) M.at(0, -d / 2 - .22, 0, 180, () => (o.chair === 'office' ? PIECES.officechair : PIECES.chair)(M, {c: o.chairC || '#2f3238'})); },
    bookcase(M, o) { const w = o.w || .95, d = o.d || .32, h = o.h || 1.9, c = o.c || '#c9a26c', n = o.n || round(h / .36); M.box(-w / 2, d / 2 - .02, 0, w / 2, d / 2, h, shadeOf(c, -.12)); for (const s of [-1, 1]) M.box(s > 0 ? w / 2 - .03 : -w / 2, -d / 2, 0, s > 0 ? w / 2 : -w / 2 + .03, d / 2, h, c); const B0 = ['#8c3b3b', '#31566f', '#d9b25a', '#466b4b', '#e8e2d5', '#6a4a7a', '#23262c', '#c56b3e']; for (let i = 0; i <= n; i++) { const z = i * (h - .03) / n; M.box(-w / 2 + .03, -d / 2, z, w / 2 - .03, d / 2 - .02, z + .03, c); if (i < n && !(o.base && z < o.base)) { let x = -w / 2 + .05, k = 0; while (x < w / 2 - .1) { const t = .025 + hash(i * 31 + k, w * 9) * .03; if (hash(i, k + 3) > (o.sparse || .14)) M.box(x, -d / 2 + .06, z + .03, x + t, d / 2 - .04, z + .03 + (h / n - .08) * (.62 + .34 * hash(k, i)), B0[floor(hash(k, i + 9) * 8)]); else x += .1; x += t + .004; k++; } } } if (o.base) for (const s of [-1, 1]) M.box(s > 0 ? .008 : -w / 2 + .02, -d / 2 - .03, .06, s > 0 ? w / 2 - .02 : -.008, -d / 2, o.base, shadeOf(c, .2)); },
    tv(M, o) { const w = o.w || 1.25, c = o.c || '#4b3a2c'; if (!o.wallz) { M.box(-w / 2 - .1, -.2, .05, w / 2 + .1, .2, .42, c, MAT.boards); M.box(-.2, -.1, .42, .2, .1, .44, '#1b1c20'); } const z = o.wallz || .48; M.box(-w / 2, -.025, z, w / 2, .03, z + w * .57, '#101216', MAT.screen); if (o.on > .5) { M.face([[-w / 2 + .03, -.028, z + .03], [w / 2 - .03, -.028, z + .03], [w / 2 - .03, -.028, z + w * .57 - .03], [-w / 2 + .03, -.028, z + w * .57 - .03]], '#8fc3ff', MAT.lit, null, [0, -1, 0]); } },
    fireplace(M, o) { const w = o.w || 1.3, c = o.c || '#1d1f24'; M.box(-w / 2, -.12, 0, -w / 2 + .2, .1, 1.05, c); M.box(w / 2 - .2, -.12, 0, w / 2, .1, 1.05, c); M.box(-w / 2, -.12, .82, w / 2, .1, 1.05, c); M.box(-w / 2 - .08, -.2, 1.05, w / 2 + .08, .1, 1.1, shadeOf(c, .08)); M.box(-w / 2 + .2, -.02, 0, w / 2 - .2, .1, .82, '#0c0c0e'); for (const s of [-1, 1]) M.box(s > 0 ? w / 2 - .32 : -w / 2 + .2, -.05, .06, s > 0 ? w / 2 - .2 : -w / 2 + .32, -.02, .8, '#c9a86a', MAT.marble); M.box(-w / 2 - .1, -.5, 0, w / 2 + .1, -.02, .035, '#26282d'); if (o.clock) { M.at(0, .08, 1.62, 0, () => { const n = 24, P = (r) => Array.from({length: n}, (_, i) => [cos(i / n * 2 * PI) * r, -.02, sin(i / n * 2 * PI) * r]); M.face(P(.36), '#17181b', 0, null, [0, -1, 0]); M.face(P(.3).map((p) => [p[0], -.025, p[2]]), '#24262b', 0, null, [0, -1, 0]); for (let i = 0; i < 12; i++) { const a = i / 12 * 2 * PI; M.box(cos(a) * .25 - .015, -.032, sin(a) * .25 - .015, cos(a) * .25 + .015, -.026, sin(a) * .25 + .015, '#f0efe9'); } }); } },
    radiator(M, o) { const w = o.w || 1, h = o.h || .6, c = o.c || '#f3f2ee', n = o.column ? round(w / .075) : round(w / .05); if (o.column) for (let i = 0; i < n; i++) { const x = -w / 2 + (i + .5) * w / n; M.box(x - .026, -.06, .1, x + .026, .06, .1 + h, c); } else { M.box(-w / 2, -.045, .14, w / 2, .045, .14 + h, c); for (let i = 0; i < n; i++) { const x = -w / 2 + (i + .5) * w / n; M.box(x - .012, -.056, .18, x + .012, -.045, .1 + h, shadeOf(c, -.05)); } } },
    aircon(M, o) { const z = o.h || 2.02, w = o.w || .85; M.box(-w / 2, -.12, z, w / 2, .1, z + .28, '#fbfbf9'); M.box(-w / 2 + .03, -.128, z + .02, w / 2 - .03, -.12, z + .07, '#cfd3d6'); },
    // kitchen units along x: doors, a worktop, and what's in it at given places
    units(M, o) { const w = o.w, d = o.d || .6, c = o.c || '#1f335c', top = o.top || '#eceae4', n = max(1, round(w / .55)), h = .88; M.box(-w / 2, -d / 2 + .05, 0, w / 2, d / 2, .1, '#23262c'); M.box(-w / 2, -d / 2 + .02, .1, w / 2, d / 2, h, shadeOf(c, -.08)); for (let i = 0; i < n; i++) { const x = -w / 2 + i * w / n; M.box(x + .01, -d / 2, .72, x + w / n - .01, -d / 2 + .02, h - .015, shadeOf(c, .06)); M.box(x + .01, -d / 2, .115, x + w / n - .01, -d / 2 + .02, .705, shadeOf(c, .06)); M.box(x + .06, -d / 2 - .005, .17, x + w / n - .06, -d / 2, .65, shadeOf(c, .13)); M.ball(x + w / n / 2, -d / 2 - .015, .8, .017, '#f6f5f0', 0, 1, 6); } M.box(-w / 2, -d / 2 - .02, h, w / 2, d / 2, h + .04, top);
      if (o.splash) M.box(-w / 2, d / 2 - .012, h + .04, w / 2, d / 2, 1.35, '#cdb27e', MAT.marble);
      for (const [k, x, wc = '#f4f4f2'] of o.has || []) { if (k === 'hob') { M.box(x - .29, -d / 2 + .06, h + .04, x + .29, d / 2 - .06, h + .05, '#15161a'); for (const [a, b] of [[-.14, -.1], [.14, -.1], [-.14, .12], [.14, .12]]) M.tube(x + a, b, h + .05, h + .056, .08, .08, '#33353b', 0, 14); if (!o.island) { M.box(x - .3, d / 2 - .5, 1.6, x + .3, d / 2, 1.68, '#b9bdc2'); M.box(x - .13, d / 2 - .28, 1.68, x + .13, d / 2, 2.2, '#c9cdd1'); } }
        if (k === 'sink') { M.box(x - .4, -d / 2 + .08, h + .04, x + .4, d / 2 - .08, h + .047, '#c6cacf'); M.box(x - .36, -d / 2 + .12, h + .047, x + .02, d / 2 - .12, h + .049, '#7f868d'); M.tube(x - .16, d / 2 - .1, h + .04, h + .3, .014, .014, '#dfe3e6'); M.box(x - .172, d / 2 - .28, h + .28, x - .148, d / 2 - .09, h + .304, '#dfe3e6'); }
        if (k === 'sink2') { for (const s of [-1, 1]) { M.box(x + s * .23 - .22, -d / 2 + .08, h + .04, x + s * .23 + .22, d / 2 - .08, h + .047, '#c6cacf'); M.box(x + s * .23 - .18, -d / 2 + .12, h + .047, x + s * .23 + .18, d / 2 - .14, h + .049, '#7f868d'); } M.tube(x, d / 2 - .1, h + .04, h + .3, .014, .014, '#dfe3e6'); M.box(x - .012, d / 2 - .28, h + .28, x + .012, d / 2 - .09, h + .304, '#dfe3e6'); }
        if (k === 'dishwasher') { M.box(x - .295, -d / 2 - .006, .1, x + .295, -d / 2, h - .13, wc); M.box(x - .295, -d / 2 - .006, h - .125, x + .295, -d / 2, h - .005, '#23262c', MAT.screen); M.limb([x - .2, -d / 2 - .035, h - .19], [x + .2, -d / 2 - .035, h - .19], .009, .009, '#c9cdd1'); }
        if (k === 'washer') { M.box(x - .29, -d / 2 - .006, .02, x + .29, d / 2 - .02, h - .01, wc); M.at(x, -d / 2 - .012, .42, 0, () => { const P = (r, y) => Array.from({length: 18}, (_, i) => [cos(i / 9 * PI) * r, y, sin(i / 9 * PI) * r]); M.face(P(.19, 0), '#c5c9cd', 0, null, [0, -1, 0]); M.face(P(.14, -.004), '#2a2f38', 0, null, [0, -1, 0]); }); }
        if (k === 'kettle') { M.tube(x, 0, h + .04, h + .24, .08, .055, '#c9cdd1'); } if (k === 'fruit') { M.tube(x, 0, h + .04, h + .1, .09, .15, '#e9e4d8', 0, 14, false); for (let i = 0; i < 4; i++) M.ball(x + cos(i * 1.6) * .06, sin(i * 1.6) * .06, h + .12, .045, ['#e0322b', '#f0a02b', '#7cb342', '#f3cf3a'][i], 0, 1, 8); } } },
    wallunits(M, o) { const w = o.w, c = o.c || '#1f335c', n = max(1, round(w / .5)), z = o.h || 1.42; M.box(-w / 2, -.16, z, w / 2, .16, z + .72, shadeOf(c, -.05)); for (let i = 0; i < n; i++) { const x = -w / 2 + i * w / n; M.box(x + .012, -.18, z + .015, x + w / n - .012, -.16, z + .705, shadeOf(c, .08)); if (o.glass) for (const s of [-1, 1]) M.box(x + .07, s > 0 ? .16 : -.187, z + .08, x + w / n - .07, s > 0 ? .167 : -.18, z + .64, '#8fa6b4', MAT.screen); M.ball(x + (i % 2 ? .05 : w / n - .05), -.19, z + .08, .016, '#f6f5f0', 0, 1, 6); } M.box(-w / 2 - .03, -.2, z + .72, w / 2 + .03, .16, z + .77, shadeOf(c, -.1)); },
    tall(M, o) { const w = o.w || .6, d = o.d || .6, h = o.h || 2.1, c = o.c || '#1f335c'; M.box(-w / 2, -d / 2, 0, w / 2, d / 2, h, shadeOf(c, -.05)); if (o.oven) { M.box(-w / 2 + .02, -d / 2 - .02, .7, w / 2 - .02, -d / 2, 1.72, '#17181c', MAT.screen); M.box(-w / 2 + .06, -d / 2 - .045, 1.28, w / 2 - .06, -d / 2 - .025, 1.3, '#c9cdd1'); M.box(-w / 2 + .06, -d / 2 - .045, 1.66, w / 2 - .06, -d / 2 - .025, 1.68, '#c9cdd1'); M.box(-w / 2 + .02, -d / 2 - .015, .1, w / 2 - .02, -d / 2, .68, shadeOf(c, .08)); M.box(-w / 2 + .02, -d / 2 - .015, 1.74, w / 2 - .02, -d / 2, h - .02, shadeOf(c, .08)); } else { M.box(-w / 2 + .015, -d / 2 - .015, .08, w / 2 - .015, -d / 2, h * .42, shadeOf(c, .08)); M.box(-w / 2 + .015, -d / 2 - .015, h * .43, w / 2 - .015, -d / 2, h - .02, shadeOf(c, .08)); } },
    toilet(M) { M.box(-.19, .1, .38, .19, .28, .82, '#fbfbf9'); M.tube(0, -.1, 0, .38, .13, .19, '#fbfbf9', 0, 16); M.tube(0, -.1, .38, .43, .21, .21, '#ffffff', 0, 18); M.box(-.17, -.04, .38, .17, .12, .43, '#ffffff'); },
    basin(M, o) { const w = o.w || .55; if (o.unit) M.box(-w / 2, -.2, 0, w / 2, .22, .78, o.c || '#f1efe9'); else M.tube(0, .06, 0, .75, .1, .08, '#fbfbf9'); M.box(-w / 2 - .02, -.26, .78, w / 2 + .02, .22, .88, '#ffffff'); M.box(-w / 2 + .06, -.2, .88, w / 2 - .06, .08, .883, '#d5dde2'); M.tube(0, .14, .88, 1.02, .014, .014, '#c9cdd1'); if (o.mirror !== 0) M.box(-.26, .2, 1.2, .26, .215, 1.85, '#b9cdd6', MAT.screen); },
    bath(M, o) { const w = o.w || 1.65, d = o.d || .72; M.box(-w / 2, -d / 2, 0, w / 2, d / 2, .5, '#fbfbf9'); M.box(-w / 2 + .07, -d / 2 + .07, .5, w / 2 - .07, d / 2 - .07, .502, '#cfdde4'); M.box(-w / 2 - .01, -d / 2 - .01, .5, w / 2 + .01, -d / 2 + .06, .55, '#ffffff'); M.box(-w / 2 - .01, d / 2 - .06, .5, w / 2 + .01, d / 2 + .01, .55, '#ffffff'); for (const s of [-1, 1]) M.box(s > 0 ? w / 2 - .06 : -w / 2 - .01, -d / 2, .5, s > 0 ? w / 2 + .01 : -w / 2 + .06, d / 2, .55, '#ffffff'); M.tube(-w / 2 + .1, 0, .55, .72, .016, .016, '#c9cdd1'); },
    rug(M, o) { const w = o.w || 1.6, d = o.d || 1, c = o.c || '#8a7a68'; M.box(-w / 2, -d / 2, .002, w / 2, d / 2, .014, c, MAT.carpet); M.box(-w / 2 + .07, -d / 2 + .07, .014, w / 2 - .07, d / 2 - .07, .017, o.c2 || shadeOf(c, .28), MAT.carpet); if (o.border) M.box(-w / 2 + .14, -d / 2 + .14, .017, w / 2 - .14, d / 2 - .14, .019, shadeOf(c, .1), MAT.carpet); },
    plant(M, o) { const h = o.h || 1.1; M.tube(0, 0, 0, h * .28, h * .11, h * .15, o.pot || '#d8d3c8', 0, 14); M.tube(0, 0, h * .28, h * .6, .015, .012, '#6b4c33', 0, 6); for (let i = 0; i < 4; i++) M.ball(cos(i * 1.7) * h * .11, sin(i * 1.7) * h * .11, h * (.62 + .09 * i), h * .17, ['#4f7d46', '#5f9152', '#3f6b3a'][i % 3], MAT.leaves, .9, 8, .5, i); },
    lamp(M, o) { const h = o.h || 1.5; for (let i = 0; i < 3; i++) { const a = i * 2.09; M.face([[cos(a) * .24, sin(a) * .24, 0], [cos(a + .08) * .24, sin(a + .08) * .24, 0], [.015, 0, h - .3], [-.015, 0, h - .3]], '#8a6238', 0, null, [cos(a), sin(a), .2]); } M.tube(0, 0, h - .32, h, .2, .16, '#f5e9cf', 0, 18); },
    cube(M, o) { const w = o.w || .8, h = o.h || .8, c = o.c || '#f4f3ef'; M.box(-w / 2, -.19, 0, w / 2, .2, h, shadeOf(c, -.12)); for (const x of [-w / 2, -.02, w / 2 - .04]) M.box(x, -.2, 0, x + .04, .2, h, c); for (const z of [0, h / 2 - .02, h - .04]) M.box(-w / 2, -.2, z, w / 2, .2, z + .04, c); M.box(.04, -.195, h / 2 + .03, w / 2 - .06, .1, h - .06, '#6f7478'); },
    box(M, o) { M.box(-(o.w || .4) / 2, -(o.d || .4) / 2, 0, (o.w || .4) / 2, (o.d || .4) / 2, o.h || .4, o.c || '#b08d62', MAT[o.mat] || 0); },
    // stairs going up towards +y: n steps rising `rise` over `run`; to: how far up they're drawn
    stairs(M, o) { const w = o.w || .85, n = o.n || 13, rise = o.rise || 2.72, run = o.run || 2.9, c = o.c || '#7d7c7b', to = o.to || n; for (let i = 0; i < to; i++) { const y0 = i * run / n, z1 = (i + 1) * rise / n; M.box(-w / 2, y0, max(0, z1 - rise / n * 1.6), w / 2, y0 + run / n + .02, z1, c, MAT.carpet); }
      const s = o.rail === 'l' ? -1 : 1, x = s * w / 2, st = o.string || '#f4f1ea'; if (o.rail) { const Z = (y) => y / run * rise; M.face([[x + s * .02, 0, 0], [x + s * .02, to * run / n, 0], [x + s * .02, to * run / n, Z(to * run / n) + .2], [x + s * .02, 0, .2]], st, 0, null, [s, 0, 0]); const pc = o.wood || '#c98f4f'; for (let i = 0; i <= to; i++) { const y = i * run / n + .04, z = Z(y) + .12; if (z + .8 < 2.75) spindle(M, x, y, z, .8, pc); } const y1 = min(to * run / n, (2.7 - .95) / rise * run); for (const dx of [-.03, .03]) M.face([[x + dx, 0, .92], [x + dx, y1, Z(y1) + .92], [x + dx, y1, Z(y1) + .99], [x + dx, 0, .99]], pc, 0, null, [dx > 0 ? 1 : -1, 0, 0]); M.face([[x - .03, 0, .99], [x + .03, 0, .99], [x + .03, y1, Z(y1) + .99], [x - .03, y1, Z(y1) + .99]], pc, 0, null, unit([0, -rise, run])); M.box(x - .045, -.05, 0, x + .045, .04, 1.12, o.newel || pc); }
      // (the paper and rail on the wall beside them, climbing with them: against the wall opposite the banister)
      if (o.dado) { const X = -s * (w / 2 - .012), D = o.dado, N = [s, 0, 0], g = run / n, Zd = (y) => (y / run) * rise + D.h * .92, was = M.wall, out = M.mn ? M.mn([-s, 0, 0]) : [-s, 0, 0]; M.wall = [2.5, out[0], out[1]]; for (let i = 0; i < n; i++) { const a = i * g, b = a + g, za = min(2.6, Zd(a)), zb = min(2.6, Zd(b)), lo = (y) => max(0, (y / run) * rise - .05); M.face([[X, a, lo(a)], [X, b, lo(b)], [X, b, zb], [X, a, za]], D.color, MAT[D.mat] || 0, [[a, 0], [b, 0], [b, 1], [a, 1]], N); const R = X + s * .02; if (Zd(a) < 2.5) { M.face([[R, a, za], [R, b, zb], [R, b, zb + .07], [R, a, za + .07]], '#fbfaf6', 0, null, N); M.face([[X, a, za + .07], [X, b, zb + .07], [R, b, zb + .07], [R, a, za + .07]], '#fbfaf6', 0, null, [0, 0, 1]); } } M.wall = was; } },
    // where stairs come up through a floor (going up towards +y): the opening, its steps going down, and
    // a banister. turn: 'l' or 'r', the side they curve to at the top, over the last `wind` metres
    stairwell(M, o) {
      const w = o.w || .85, d = o.d || 1.6, c = o.c || '#7d7c7b', wall = o.wall || '#d8d4cc', deep = 1.25, up = .2, go = o.go || .22, X = w / 2, Y = d / 2, s = o.turn === 'l' ? -1 : 1, W = o.turn ? min(o.wind || w, d) : 0, n = o.turn ? o.steps || 4 : 0, bend = Y - W;
      for (const [p, q, m] of [[[-X, -Y], [X, -Y], [0, 1, 0]], [[X, -Y], [X, Y], [-1, 0, 0]], [[X, Y], [-X, Y], [0, -1, 0]], [[-X, Y], [-X, -Y], [1, 0, 0]]]) M.face([[...p, -deep], [...q, -deep], [...q, 0], [...p, 0]], wall, 0, null, m);
      M.face([[-X, -Y, -deep], [X, -Y, -deep], [X, Y, -deep], [-X, Y, -deep]], '#2b2826', 0, null, [0, 0, 1]);
      const step = (P, k) => { const z = -k * up; if (z < -deep + .02) return; const lo = max(-deep, z - up), mid = [0, 1].map((a) => P.reduce((t, p) => t + p[a], 0) / P.length); M.face(P.map((p) => [...p, z]), shadeOf(c, -.09 * (k - 1)), MAT.carpet, null, [0, 0, 1]); P.forEach((p, i) => { const q = P[(i + 1) % P.length], e = [q[1] - p[1], p[0] - q[0]], out = e[0] * ((p[0] + q[0]) / 2 - mid[0]) + e[1] * ((p[1] + q[1]) / 2 - mid[1]) > 0 ? 1 : -1; if (hypot(...e) > .01) M.face([[...p, lo], [...q, lo], [...q, z], [...p, z]], shadeOf(c, -.09 * k - .1), MAT.carpet, null, unit([e[0] * out, e[1] * out, 0])); }); };
      // (the turned steps fan round the end of the banister)
      const at = (a) => { const x = cos(a), y = sin(a), k = min(x > .001 ? w / x : 99, y > .001 ? W / y : 99); return [s * X - s * x * k, bend + y * k]; }, corner = atan2(W, w);
      for (let i = 0; i < n; i++) { const a = i / n * PI / 2, b = (i + 1) / n * PI / 2; step([[s * X, bend], at(a), ...(a < corner - .01 && b > corner + .01 ? [[-s * X, Y]] : []), at(b)], n - i); }
      for (let i = 0, y = bend; y > -Y + .02; i++, y -= go) step([[-X, max(-Y, y - go)], [X, max(-Y, y - go)], [X, y], [-X, y]], n + 1 + i);
      if (o.rail) { const x = o.rail === 'l' ? -X : X, y0 = -Y + (o.skip || 0), y1 = o.turn === o.rail ? bend : Y, L = y1 - y0, m = max(2, round(L / .13)), pc = o.wood || '#c98f4f'; for (let i = 1; i < m; i++) spindle(M, x, y0 + i * L / m, 0, .86, pc); M.box(x - .03, y0, .86, x + .03, y1, .92, pc); for (const y of o.skip ? [y1] : [y0 + .04, y1]) { M.box(x - .045, y - .045, 0, x + .045, y + .045, 1, o.newel || pc); M.box(x - .055, y - .055, 1, x + .055, y + .055, 1.03, o.cap || o.newel || pc); } }
    },
    picture(M, o) { const w = o.w || .7, h = o.h || .5, z = o.z0 || 1.35; M.wall = [1, 0, 0]; M.box(-w / 2, -.02, z, w / 2, .01, z + h, '#2a2723'); M.box(-w / 2 + .04, -.025, z + .04, w / 2 - .04, -.02, z + h - .04, o.c || '#8fb0c0'); M.wall = [0, 0, 0]; },
    officechair(M, o) { const c = o.c || '#2f3238', b = '#1c1d20'; for (let i = 0; i < 5; i++) { const a = i * 1.257; M.limb([0, 0, .1], [cos(a) * .3, sin(a) * .3, .06], .022, .016, b); M.ball(cos(a) * .3, sin(a) * .3, .035, .035, b, 0, 1, 6); } M.tube(0, 0, .1, .44, .025, .025, b); M.box(-.25, -.25, .44, .25, .24, .52, c); for (const s of [-1, 1]) { M.box(s * .29 - .02, -.02, .5, s * .29 + .02, .05, .68, b); M.box(s * .29 - .035, -.16, .68, s * .29 + .035, .12, .71, b); } M.box(-.22, .22, .56, .22, .28, o.tall ? 1.32 : 1.08, c); if (o.c2) { M.box(-.1, .205, .6, .1, .22, o.tall ? 1.28 : 1.04, o.c2); M.box(-.09, -.24, .52, .09, .2, .535, o.c2); for (const s of [-1, 1]) M.box(s > 0 ? .22 : -.27, .17, .62, s > 0 ? .27 : -.22, .28, 1.1, o.c2); } },
    // a pair of curtains, drawn back, on a pole: w across them both, z0 to z1
    curtains(M, o) { const w = o.w || 1.8, c = o.c || '#8a8f86', z0 = o.z0 ?? .7, z1 = o.z1 || 2.25, f = lerp(o.fold || .28, w / 2, o.shut || 0); const n = max(5, round(w / .34)); for (const s of [-1, 1]) for (let i = 0; i < n; i++) { const x = s * (w / 2 - f * (i + .5) / n), e = f / n; M.tube(x, i % 2 ? .02 : -.01, z0, z1, n > 5 ? max(min(.05, e * .7), e * .64) : min(.05, f / 8) + f * .02, e / 2, i % 2 ? c : shadeOf(c, -.09), 0, 8, false); } M.box(-w / 2 - .08, -.01, z1, w / 2 + .08, .015, z1 + .025, o.pole || '#4a4b4e'); for (const s of [-1, 1]) M.ball(s * (w / 2 + .1), .002, z1 + .012, .03, o.pole || '#4a4b4e', 0, 1, 8); },
    clock(M, o) { const r = o.r0 || .36, z = o.z0 || 1.72; disc(M, 0, -.03, z, r, '#17181b'); disc(M, 0, -.036, z, r * .87, '#292b2f'); for (let i = 0; i < 12; i++) { const a = i / 12 * 2 * PI, l = r * .12; M.box(cos(a) * r * .72 - l / 2, -.044, z + sin(a) * r * .72 - l, cos(a) * r * .72 + l / 2, -.037, z + sin(a) * r * .72 + l, '#f0efe9'); } M.box(-.008, -.046, z, .008, -.04, z + r * .5, '#f0efe9'); M.box(0, -.046, z - .008, r * .36, -.04, z + .008, '#f0efe9'); },
    mirror(M, o) { const r = o.r0 || .42, z = o.z0 || 1.4; const n = 32, P = (q, y) => Array.from({length: n}, (_, i) => [cos(i / n * 2 * PI) * q, y, z + sin(i / n * 2 * PI) * q]), A = P(r, -.03), B = P(r - .02, -.031), C = P(r, .01); for (let i = 0; i < n; i++) { const j = (i + 1) % n; M.face([A[i], A[j], B[j], B[i]], '#141517', 0, null, [0, -1, 0]); M.face([C[i], C[j], A[j], A[i]], '#141517'); for (const [p, q] of [[B[i], B[j]]]) M.face([[0, -.028, z], p, q], '#c3d0d6', MAT.screen, null, [0, -1, 0]); } },
    // a wall shelf; ivy: 1 with trailing leaves
    shelf(M, o) { const w = o.w || 1, z = o.z0 || 1.8, d = o.d || .18; M.box(-w / 2, -d, z, w / 2, .02, z + .045, o.c || '#cbb291'); if (o.ivy) { for (let i = 0; i < 9; i++) M.ball(-w / 2 + (i + .5) * w / 9, -d / 2, z + .07, .055, ['#4f7d46', '#5f9152', '#3f6b3a'][i % 3], MAT.leaves, .7, 7, .6, i); for (const s of [-1, 1]) for (let i = 0; i < 7; i++) M.ball(s * (w / 2 - .02 + hash(i, s) * .05), -d * .6, z - i * .08, .05 - i * .003, ['#4f7d46', '#5f9152'][i % 2], MAT.leaves, 1.1, 7, .6, i + 9); } },
    treadmill(M) { const b = '#1d1e21'; M.box(-.36, -.85, .06, .36, .65, .16, b); M.box(-.25, -.83, .16, .25, .55, .175, '#2c2d31', MAT.carpet); M.box(-.36, .5, .1, .36, .85, .26, '#26272b'); for (const s of [-1, 1]) { M.limb([s * .36, .72, .2], [s * .36, .5, 1.12], .03, .028, b); M.limb([s * .36, .52, 1.06], [s * .36, .1, 1.0], .022, .022, b); } M.box(-.34, .46, 1.06, .34, .56, 1.13, b); M.box(-.2, .47, 1.12, .2, .53, 1.36, '#2b2d33'); M.box(-.14, .462, 1.18, .14, .47, 1.32, '#5d6b73', MAT.screen); },
    pedalbin(M, o) { M.tube(0, 0, .03, .6, .15, .15, o.c || '#c9ccce', 0, 20); M.tube(0, 0, 0, .04, .155, .155, '#1d1e21', 0, 20); M.tube(0, 0, .6, .68, .155, .13, '#1d1e21', 0, 20); },
    // an open rack: a top and shelves on thin legs
    rack(M, o) { const w = o.w || 1, d = o.d || .3, h = o.h || .8, n = o.n || 3, c = o.c || '#4b3427', l = o.legs || '#1d1e21'; for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * (w / 2 - .012) - .012, y * (d / 2 - .012) - .012, 0, x * (w / 2 - .012) + .012, y * (d / 2 - .012) + .012, h, l); M.box(-w / 2, -d / 2, h, w / 2, d / 2, h + .03, c, MAT.boards); for (let i = 0; i < n - 1; i++) M.box(-w / 2, -d / 2, .12 + i * h / n, w / 2, d / 2, .135 + i * h / n, l); },
    walllight(M, o) { const z = o.z0 || 1.65; for (const s of [-1, 1]) M.tube(s * .09, -.09, z, z + .11, .03, .045, '#f4ecd8', 0, 10); M.box(-.1, -.1, z - .03, .1, 0, z - .012, '#a9a59c'); if (o.light >= 0) for (const s of [-1, 1]) glow(M, o, s * .09, -.09, z + .12, .05); },
    // --- outside ---
    // a car charger on the wall, its cable looped below it
    charger(M, o) { const z = o.h || 1.2; M.box(-.16, -.12, z - .2, .16, .02, z + .2, o.c || '#2b2d31'); M.box(-.1, -.125, z - .02, .1, -.12, z + .12, '#4a4d53', MAT.screen); let p = [.06, -.09, z - .2]; for (let i = 1; i <= 14; i++) { const a = i / 14 * PI, q = [.06 + .26 * (1 - cos(a)) , -.1, z - .2 - .62 * sin(a)]; M.limb(p, q, .017, .017, '#191a1c'); p = q; } M.box(.52, -.13, z - .24, .64, .02, z - .12, '#8b9096'); },
    battery(M) { M.box(-.36, -.13, .08, .36, .13, 1.22, '#dfe2e5'); for (const z of [.46, .84]) M.box(-.362, -.132, z, .362, .132, z + .008, '#aeb4ba'); for (let i = 0; i < 9; i++) for (const s of [-1, 1]) M.box(s > 0 ? .36 : -.372, -.12 + i * .028, .1, s > 0 ? .372 : -.36, -.11 + i * .028, 1.2, '#c2c7cc'); M.box(.16, -.135, 1.06, .22, -.13, 1.12, '#1c1f25'); for (const x of [-.28, .28]) M.box(x - .04, -.1, 0, x + .04, .1, .08, '#4a4d52'); },
    outdoorunit(M) { M.box(-.4, -.16, .1, .4, .16, .7, '#eeede8'); M.at(-.1, -.165, .4, 0, () => { const P = (r, y) => Array.from({length: 22}, (_, i) => [cos(i / 11 * PI) * r, y, sin(i / 11 * PI) * r]); M.face(P(.25, 0), '#2d3036', 0, null, [0, -1, 0]); for (const r of [.24, .19, .14, .09]) { const A = P(r, -.004), C = P(r - .014, -.004); for (let i = 0; i < 22; i++) M.face([A[i], A[(i + 1) % 22], C[(i + 1) % 22], C[i]], '#cfd1cf', 0, null, [0, -1, 0]); } }); for (const x of [-.28, .28]) M.box(x - .06, -.18, 0, x + .06, .18, .1, '#2f3135'); },
    pipe(M, o) { M.tube(0, 0, 0, o.h || 5, .05, .05, o.c || '#1f2125', 0, 10); },
    // pipes in a cover, along a wall: path is [[across, up], ...] from x, y; w its width
    trunking(M, o) { const w = (o.w || .09) / 2, c = o.c || '#1c1d20', P = o.path || [[0, 0], [0, 2.4]]; for (let i = 0; i < P.length - 1; i++) { const [a, b] = [P[i], P[i + 1]], l = hypot(b[0] - a[0], b[1] - a[1]) || 1, u = [(b[0] - a[0]) / l * w, (b[1] - a[1]) / l * w], Q = [[a[0] - u[0] - u[1], a[1] - u[1] + u[0]], [a[0] - u[0] + u[1], a[1] - u[1] - u[0]], [b[0] + u[0] + u[1], b[1] + u[1] - u[0]], [b[0] + u[0] - u[1], b[1] + u[1] + u[0]]]; M.face(Q.map((q) => [q[0], -.065 - i * .001, q[1]]), c, 0, null, [0, -1, 0]); Q.forEach((q, k) => { const r = Q[(k + 1) % 4], n = unit([r[1] - q[1], 0, q[0] - r[0]]), m = [(q[0] + r[0]) / 2 - (a[0] + b[0]) / 2, 0, (q[1] + r[1]) / 2 - (a[1] + b[1]) / 2]; M.face([[q[0], -.065, q[1]], [r[0], -.065, r[1]], [r[0], .01, r[1]], [q[0], .01, q[1]]], shadeOf(c, .06), 0, null, dot(n, m) < 0 ? n.map((v) => -v) : n); }); } },
    lantern(M, o) { const z = o.h || 1.9; M.box(-.02, -.02, z + .1, .02, .1, z + .14, '#1c1d20'); M.box(-.08, -.16, z - .12, .08, 0, z + .1, '#26282c'); M.box(-.06, -.165, z - .1, .06, .005, z + .08, '#f3e6c0'); M.box(-.1, -.18, z + .1, .1, .02, z + .13, '#1c1d20'); glow(M, o, 0, -.08, z, .115); },
    // a lantern hung on a chain, e.g. in a porch: from h down to z0
    pendant(M, o) { const z = o.z0 || 1.9, h = o.h || 2.5, c = o.c || '#2a2b2e'; M.tube(0, 0, z + .17, h, .008, .008, c, 0, 6); M.tube(0, 0, z + .1, z + .19, .1, .02, c, 0, 4); M.box(-.075, -.075, z - .1, .075, .075, z + .1, '#f3ecd8'); for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * .078 - .008, y * .078 - .008, z - .12, x * .078 + .008, y * .078 + .008, z + .11, c); M.box(-.09, -.09, z - .13, .09, .09, z - .1, c); glow(M, o, 0, 0, z, .12); },
    // for the season: a tree w wide and h high, a wreath, a garland from x, y at z0 to `to` in n swags, lights on the house
    xmastree(M, o) {
      const h = o.h || 2, R = (o.w || h * .56) / 2, G = o.c || '#2f5c3a', B = o.baubles || ['#b3262e', '#d9b45a', '#e8e4dc'], z0 = h * .13, H = h * .93 - z0, rad = (t) => R * (1 - t) + .02; M.tube(0, 0, 0, z0 + .1, .04, .04, '#5b4330', 0, 8); M.tube(0, 0, 0, .2, R * .34, R * .42, o.pot || '#8a6a4a', 0, 14);
      for (let i = 0; i < 6; i++) { const a = i / 6, b = min(1, a + .3); M.tube(0, 0, z0 + H * a, z0 + H * b, rad(a) * (.94 + .06 * hash(i, 3)), rad(b) * .5, shadeOf(G, (i % 3 - 1) * .07), MAT.leaves, 16, false); }
      for (let i = 0; i < 190; i++) { const t = (i + .5) / 193, a = i * 2.39996, r = rad(t) * .93 + .015; bulb(M, o, cos(a) * r, sin(a) * r, z0 + H * (t * .97 + .015), .0145, i); }
      for (let i = 0; i < 26; i++) { const t = (i + .6) / 29, a = i * 2.39996 + .9, r = rad(t) * .95; M.ball(cos(a) * r, sin(a) * r, z0 + H * t + .01, .034, B[i % B.length], 0, 1, 6); }
      const S = Array.from({length: 10}, (_, i) => { const a = PI / 2 + i * PI / 5, r = i % 2 ? .045 : .11; return [cos(a) * r, sin(a) * r]; }); for (const s of [-1, 1]) for (let i = 0; i < 10; i++) { const p = S[i], q = S[(i + 1) % 10], z = h * .95 + .05; M.face([[p[0], 0, z + p[1]], [q[0], 0, z + q[1]], [0, s * .025, z]], '#f2cf6b', 0, null, [0, s, 0]); }
    },
    wreath(M, o) { const R = o.r0 || .19, c = /^#/.test(o.c || '') ? o.c : '#8e2437'; for (let i = 0; i < 20; i++) { const a = i / 20 * 2 * PI, k = R + (i % 2 ? .035 : -.02); M.ball(cos(a) * k, -.03, sin(a) * k, .055, ['#2f5c3a', '#3c6d45', '#28502f'][i % 3], MAT.leaves, 1, 6, .3, i); } for (let i = 0; i < 9; i++) { const a = i / 9 * 2 * PI + .2; M.ball(cos(a) * R, -.075, sin(a) * R, .042, shadeOf(c, (i % 3 - 1) * .12), 0, 1, 6); } },
    garland(M, o) { const n = o.n || max(1, round(hypot(...strung(o, 1).slice(0, 2)) / 1.1)), G = o.c || '#33603d', a = o.z0 ?? 1.2, e = o.to || [o.x + 1.4, o.y, a], d = [e[0] - o.x, e[1] - o.y, (e[2] ?? a) - a], L = hypot(...d), N = max(8, round(L / .055)), sag = o.sag ?? .12; for (let i = 0; i <= N; i++) { const t = i / N, u = t * n % 1, p = [d[0] * t, d[1] * t, a + d[2] * t - 4 * sag * u * (1 - u)], j = (k) => (hash(i, k) - .5) * .05; M.ball(p[0] + j(1), p[1] + j(2), p[2] + j(3), .052 + hash(i, 4) * .016, shadeOf(G, (i % 3 - 1) * .1), MAT.leaves, .9, 6, .35, i); for (const s of [0, 1]) bulb(M, o, p[0] + j(5 + s) * 2.4, p[1] + j(7 + s) * 2.4, p[2] + .03 + j(9 + s) * 1.6, .014, i + s); if (i % 5 === 2) M.ball(p[0], p[1], p[2] - .05, .032, ['#b3262e', '#d9b45a'][i % 2], 0, 1, 6); } },
    fairylights(M, o) { let n = 0; for (const P of o.runs || []) { const L = runLen(P), gap = clamp(L / 700, o.gap || .024, .3), Q = P.map((p) => [p[0] - o.x, p[1] - o.y, p[2]]); for (let i = 0; i + 1 < Q.length; i++) M.limb(Q[i], Q[i + 1], .007, .007, '#24402b', 4); for (let s = 0; s <= L; s += gap, n++) { const p = runAt(Q, s), j = (k) => (hash(n, k) - .5) * .13; bulb(M, o, p[0] + j(1), p[1] - .025 - abs(j(2)) * .5, p[2] + j(3), .019, floor(hash(n, 4) * 97)); } } },
    pumpkin(M, o) { const r = (o.w || .34) / 2, c = o.c || '#d9731f', q = r * .8; for (let i = 0; i < 9; i++) { const a = i / 9 * 2 * PI; M.ball(cos(a) * r * .48, sin(a) * r * .48, q, r * .56, i % 2 ? c : shadeOf(c, -.08), 0, 1.35, 8); } M.tube(0, 0, q * 1.7, q * 2.25, r * .13, r * .08, '#5f6b38', 0, 6); const f = (P) => { const was = M.room; if (o.light >= 0) M.room = o.light; for (const [k, m] of [[0, 0], [.004, MAT.lamp]]) if (!k || o.light >= 0) M.face(P.map(([x, z]) => [x * r, -r * 1.07 - k - .004, q + z * r]), k ? '#ffd27a' : '#2a1608', m, null, [0, -1, 0]); M.room = was; }; f([[-.5, .15], [-.16, .15], [-.33, .48]]); f([[.16, .15], [.5, .15], [.33, .48]]); f([[-.5, -.12], [-.25, -.38], [.25, -.38], [.5, -.12], [.2, -.2], [-.2, -.2]]); },
    snowman(M, o) { const h = o.h || 1.4, w = '#f3f6f9', a = h * .23, b = h * .17, c = h * .12; M.ball(0, 0, a * .9, a, w, 0, .95, 14); M.ball(0, 0, a * 1.75 + b * .7, b, w, 0, .95, 12); const z = a * 1.75 + b * 1.45 + c * .75; M.ball(0, 0, z, c, w, 0, 1, 12); M.limb([0, -c * .9, z], [0, -c * 1.9, z - .01], .022, .004, '#e0792b', 6); for (const s of [-1, 1]) { M.ball(s * c * .36, -c * .88, z + c * .3, .016, '#1c1d20', 0, 1, 6); M.limb([s * b * .8, 0, a * 1.75 + b * .9], [s * b * 2.3, -.05, a * 1.75 + b * 1.7], .014, .008, '#5b4330', 5); } for (let i = 0; i < 3; i++) M.ball(0, -b * .97, a * 1.75 + b * (.4 + i * .35), .018, '#1c1d20', 0, 1, 6); M.tube(0, 0, z - c * .95, z - c * .6, c * .95, c * .9, o.c || '#b3262e', 0, 14); M.tube(0, 0, z + c * .75, z + c * .85, c * 1.35, c * 1.35, '#1f2125', 0, 16); M.tube(0, 0, z + c * .85, z + c * 1.95, c * .82, c * .82, '#1f2125', 0, 16); },
    // in the garden: a light on a post, a spotlight on a spike (it points to its back), and a string of bulbs
    postlight(M, o) { const h = o.h || .9, c = o.c || '#2a2b2e', big = h > 1.6, w = big ? .13 : .07; M.tube(0, 0, 0, .03, w + .02, w + .02, c, 0, 12); M.tube(0, 0, 0, h - .2, big ? .045 : .05, big ? .035 : .05, c, 0, 10); M.box(-w, -w, h - .2, w, w, h - .18, c); M.box(-w + .015, -w + .015, h - .18, w - .015, w - .015, h - .03, '#f3ecd8'); for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * (w - .01) - .008, y * (w - .01) - .008, h - .18, x * (w - .01) + .008, y * (w - .01) + .008, h - .03, c); M.tube(0, 0, h - .03, h + .03, w * 1.35, .02, c, 0, 4); glow(M, o, 0, 0, h - .1, w * 1.25); },
    spotlight(M, o) { const c = o.c || '#2a2b2e'; M.tube(0, 0, 0, .14, .012, .012, c, 0, 6); M.limb([0, -.07, .13], [0, .07, .25], .045, .06, c, 12); M.limb([0, .07, .25], [0, .078, .257], .052, .052, '#f3ecd8', 12); glow(M, o, 0, .085, .26, .06); },
    stringlights(M, o) { const c = o.c || '#1f2022', p0 = strung(o, 0), p1 = strung(o, 1), L = hypot(p1[0], p1[1]), n = clamp(round(o.n || L / .45), 2, 40), N = max(8, n); for (let i = 0; i < N; i++) M.limb(strung(o, i / N), strung(o, (i + 1) / N), .009, .009, c, 4); for (let i = 0; i < n; i++) { const [x, y, z] = strung(o, (i + .5) / n); M.tube(x, y, z - .07, z, .014, .014, c, 0, 5); M.ball(x, y, z - .1, .036, '#f3ecd8', 0, 1.15, 6); glow(M, o, x, y, z - .1, .06); } if (o.posts) for (const [x, y, z] of o.posts === 2 ? [p1] : [p0, p1]) M.tube(x, y, 0, z + .04, .035, .035, o.post || '#8a6a4a', 0, 8); },
    // a car, its front to -y: c its colour, roof another for the roof, l and w its size, kind 'hatch' for a small hatchback, 'van' for a van
    car(M, o) {
      if (o.kind === 'van') { buildVan(M, o); return; }
      const c = o.c || '#23262d', roof = o.roof || c, L = (o.l || 4.2) / 4.06, K = (o.w || 1.78) / 1.78, glass = '#1a2029', dark = '#1b1c1f', hatch = o.kind === 'hatch';
      // its body, in slices from front to back: [y, half its width, top, bottom]
      const B = (hatch ? [[-2.03, .7, .64, .26], [-1.98, .79, .76, .21], [-1.82, .845, .85, .19], [-1.5, .875, .93, .18], [-1.08, .885, 1, .18], [-.5, .875, .96, .18], [.3, .875, .97, .18], [.95, .885, 1, .18], [1.5, .89, 1.03, .19], [1.82, .865, 1.03, .22], [1.97, .82, 1, .27], [2.03, .77, .9, .34]] : [[-2.03, .6, .6, .32], [-1.96, .74, .7, .22], [-1.72, .84, .8, .19], [-1.3, .88, .89, .18], [-.92, .885, .96, .18], [0, .89, .98, .18], [1, .89, 1.0, .18], [1.6, .87, 1.02, .2], [1.94, .79, .97, .25], [2.03, .68, .86, .34]]).map(([y, w, a, b]) => [y * L, w * K, a, b]);
      const ring = ([y, w, a, b]) => [[w * .93, y, b], [w, y, b + (a - b) * .35], [w * .985, y, b + (a - b) * .8], [w * .9, y, a]];
      for (let i = 0; i < B.length - 1; i++) { const p = ring(B[i]), q = ring(B[i + 1]); for (const s of [-1, 1]) for (let j = 0; j < 3; j++) { const f = (v) => [v[0] * s, v[1], v[2]], P = [f(p[j]), f(q[j]), f(q[j + 1]), f(p[j + 1])], n = unit(cross([0, 1, 2].map((k) => P[2][k] - P[0][k]), [0, 1, 2].map((k) => P[3][k] - P[1][k]))); M.face(P, j ? c : hatch ? dark : shadeOf(c, -.12), 0, null, n[0] * s < 0 ? n.map((v) => -v) : n); } const a = p[3], b = q[3]; M.face([[-a[0], a[1], a[2]], [a[0], a[1], a[2]], [b[0], b[1], b[2]], [-b[0], b[1], b[2]]], shadeOf(c, .05), 0, null, unit([0, a[2] - b[2], b[1] - a[1]])); }
      for (const [S, s] of [[B[0], -1], [B[B.length - 1], 1]]) { const r = ring(S); M.face([...r, ...r.slice().reverse().map((v) => [-v[0], v[1], v[2]])], shadeOf(c, -.05), 0, null, [0, s, 0]); }
      // the windows and roof above it: [y, half its width at the bottom, bottom, half its width at the top, top]
      const G = (hatch ? [[-1.2, .77, .985, .77, .985], [-.5, .795, .96, .62, 1.355], [.28, .795, .97, .64, 1.43], [1.05, .79, .99, .63, 1.425], [1.5, .785, 1.02, .61, 1.385], [1.93, .75, 1.01, .7, 1.02]] : [[-1.02, .76, .95, .76, .95], [-.3, .8, .97, .62, 1.36], [.35, .8, .98, .64, 1.45], [1.05, .79, 1.0, .62, 1.41], [1.82, .7, .98, .66, 1.0]]).map(([y, w, z, v, t]) => [y * L, w * K, z, v * K, t]);
      const E = G.length - 2; for (let i = 0; i <= E; i++) {
        const [p, q] = [G[i], G[i + 1]], pane = i === 0 || i === E, up = unit([0, p[4] - q[4], q[0] - p[0]]);
        M.face([[-p[3], p[0], p[4]], [p[3], p[0], p[4]], [q[3], q[0], q[4]], [-q[3], q[0], q[4]]], pane ? glass : roof, pane ? MAT.screen : 0, null, up);
        for (const s of [-1, 1]) { const P = [[s * p[1], p[0], p[2]], [s * q[1], q[0], q[2]], [s * q[3], q[0], q[4]], [s * p[3], p[0], p[4]]], n = unit([s, 0, .35]); M.face(P, roof === c ? shadeOf(c, -.05) : roof, 0, null, n); const m = [0, 1, 2].map((k) => P.reduce((t, v) => t + v[k], 0) / 4), k = .86; if (i < 3) M.face(P.map((v) => v.map((x, j) => m[j] + (x - m[j]) * k + n[j] * .006)), glass, MAT.screen, null, n); }
      }
      if (hatch) { M.box(-.62 * K, 1.4 * L, 1.385, .62 * K, 1.62 * L, 1.415, shadeOf(roof, .04)); M.box(-.012, .95 * L, 1.42, .012, 1.1 * L, 1.475, dark); }   // (a spoiler over the back window, and the aerial)
      else if (o.roof) M.face([[-.6 * K, .98 * L, 1.424], [.6 * K, .98 * L, 1.424], [.6 * K, 1.2 * L, 1.39], [-.6 * K, 1.2 * L, 1.39]], shadeOf(roof, .06), 0, null, [0, .1, 1]);
      for (const s of [-1, 1]) {
        for (const y of [-1.28 * L, 1.27 * L]) { const n = 20, x = s * (.892 * K), R = (r, q, z = .32) => Array.from({length: n}, (_, i) => [q, y + cos(i / n * 2 * PI) * r, z + sin(i / n * 2 * PI) * r]), N = [s, 0, 0]; M.face(R(.385, x, .335).map((v) => [v[0], v[1], max(.17, v[2])]), dark, 0, null, N); M.face(R(.32, x + s * .02), '#17181b', 0, null, N); M.face(R(hatch ? .25 : .22, x + s * .026), hatch ? '#232529' : '#8d9298', 0, null, N); for (let i = 0; i < 5; i++) { const a = i * 1.257 + .3, d = [cos(a), sin(a)], e = [-d[1] * .045, d[0] * .045], far = hatch ? .245 : .2; M.face([[x + s * .032, y + d[0] * .06 + e[0], .32 + d[1] * .06 + e[1]], [x + s * .032, y + d[0] * far + e[0] * 1.3, .32 + d[1] * far + e[1] * 1.3], [x + s * .032, y + d[0] * far - e[0] * 1.3, .32 + d[1] * far - e[1] * 1.3], [x + s * .032, y + d[0] * .06 - e[0], .32 + d[1] * .06 - e[1]]], hatch ? '#b4b9bf' : '#33363b', 0, null, N); } const A = R(.32, x + s * .02), C = R(.32, x - s * .2); for (let i = 0; i < n; i++) M.face([A[i], A[(i + 1) % n], C[(i + 1) % n], C[i]], '#17181b', 0, null, [0, cos(i / n * 2 * PI), sin(i / n * 2 * PI)]); }
        for (const y of [-.72, .2, 1.02]) M.box(min(s * .886 * K, s * .895 * K), y * L - .005, .34, max(s * .886 * K, s * .895 * K), y * L + .005, .9, shadeOf(c, -.45));
        for (const y of [0, .84]) M.box(min(s * .88 * K, s * .905 * K), y * L - .02, .8, max(s * .88 * K, s * .905 * K), y * L + .13, .825, shadeOf(c, -.2));
        M.box(min(s * .84 * K, s * 1.0 * K), -.72 * L, .98, max(s * .84 * K, s * 1.0 * K), -.6 * L, 1.1, dark);
        if (hatch) {   // (slim lights, wrapping round its corners)
          const F = (P, col, n) => M.face(P.map(([a, y, z]) => [s * a * K, y * L, z]), col, 0, null, unit([s * n[0], n[1], .1]));
          F([[.4, -2.03, .64], [.715, -2.022, .64], [.79, -1.982, .755], [.42, -2.006, .715]], '#eef2f5', [.1, -1]); F([[.718, -2.02, .645], [.81, -1.955, .67], [.835, -1.86, .79], [.792, -1.98, .755]], '#eef2f5', [.9, -.5]);
          F([[.36, 2.036, .76], [.77, 2.036, .74], [.76, 2.036, .87], [.36, 2.036, .85]], '#9c1a20', [0, 1]); F([[.775, 2.038, .74], [.86, 1.93, .78], [.866, 1.86, .9], [.775, 2.03, .87]], '#9c1a20', [1, .4]);
        } else { M.face([[s * .42 * K, -2.005 * L, .6], [s * .74 * K, -1.965 * L, .6], [s * .75 * K, -1.94 * L, .71], [s * .44 * K, -1.985 * L, .68]], '#eef2f5', 0, null, unit([s * .1, -1, .1])); M.box(min(s * .44, s * .755) * K, 1.93 * L, .8, max(s * .44, s * .755) * K, 2.0 * L, .93, '#8f1d22'); }
      }
      if (hatch) { M.box(-.4 * K, -2.04 * L, .3, .4 * K, -2.0 * L, .46, dark); M.box(-.62 * K, 1.98 * L, .27, .62 * K, 2.045 * L, .44, dark); M.box(-.26, -2.05 * L, .5, .26, -2.036 * L, .61, '#f2f2ee'); M.box(-.26, 2.036 * L, .55, .26, 2.05 * L, .66, '#e9c93c'); return; }   // (its number plates are blank)
      M.box(-.44 * K, 1.96 * L, .82, .44 * K, 2.012 * L, .92, dark); M.box(-.5 * K, -2.04 * L, .34, .5 * K, -2.0 * L, .5, dark); M.box(-.5 * K, 1.98 * L, .34, .5 * K, 2.04 * L, .46, dark);
    },
    // a charging cable: from z0 up at x, y to a point [x, y, z] (as the house's), along the ground between
    cable(M, o) { const a = o.z0 ?? .8, [X, Y, Z] = o.to || [1, 1, 1], u = [X - o.x, Y - o.y], n = 26, c = o.c || '#17181b', P = (t) => { const q = .22, z = t < q ? lerp(a, .03, smooth(t / q)) : t > 1 - q ? lerp(.03, Z, smooth((t - 1 + q) / q)) : .03, b = sin(t * PI * 2) * .22, l = hypot(...u) || 1; return [u[0] * t - u[1] / l * b, u[1] * t + u[0] / l * b, z]; }; for (let i = 0; i < n; i++) M.limb(P(i / n), P((i + 1) / n), .02, .02, c, 6); M.ball(0, 0, a, .05, c, 0, 1, 8); },
    // a brick gate pier with a pointed cap
    pier(M, o) { const w = (o.w || .42) / 2, h = o.h || 1.35, c = o.c || '#a9553c', k = w + .06, q = shadeOf(c, -.1); M.box(-w, -w, 0, w, w, h, c, MAT.brick); M.box(-k, -k, h, k, k, h + .08, q); for (const [a, b] of [[[-k, -k], [k, -k]], [[k, -k], [k, k]], [[k, k], [-k, k]], [[-k, k], [-k, -k]]]) M.face([[...a, h + .08], [...b, h + .08], [0, 0, h + .3]], q, 0, null, unit([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, k])); },
    // a camera on a wall at z0 (a bullet, or look: "dome"), or on a post (post: 1), its aim turned from straight out (aim, degrees)
    camera(M, o) { const z = o.z0 || 2.5, c = o.c || '#eef0f1', d = shadeOf(c, -.2), post = o.post; if (post) { M.tube(0, 0, 0, z - .06, .035, .03, '#3a3d42', 0, 10); M.box(-.06, -.06, z - .06, .06, .06, z - .03, '#3a3d42'); }
      if (o.look === 'dome') { M.tube(0, post ? 0 : -.09, z, z + .06, .085, .085, c, 0, 16); M.ball(0, post ? 0 : -.09, z, .07, '#17191d', MAT.screen, .9, 14); return; }
      if (!post) M.box(-.045, -.03, z - .05, .045, 0, z + .05, d); M.at(0, post ? 0 : -.07, 0, o.aim || 0, () => { if (!post) M.box(-.015, -.03, z - .015, .015, .06, z + .015, d); M.box(-.045, -.21, z - .045, .045, .03, z + .045, c); M.box(-.055, -.24, z + .045, .055, .03, z + .06, d); M.box(-.038, -.216, z - .038, .038, -.21, z + .038, '#17191d', MAT.screen); }); },
    // a doorbell with a camera, by a door
    doorbell(M, o) { const z = o.z0 || 1.25; M.box(-.032, -.028, z - .075, .032, 0, z + .075, o.c || '#1d2024'); disc(M, 0, -.029, z + .038, .017, '#0b0d10', 16, MAT.screen); disc(M, 0, -.029, z - .035, .021, '#cfd6dc', 18); disc(M, 0, -.0295, z - .035, .015, '#1d2024', 18); },
    // a drainage channel w long, set in the paving, with a slotted grate
    drain(M, o) { const w = o.w || 2, d = (o.d || .13) / 2, c = o.c || '#8e9296', z = .036, n = max(1, round(w / .07)); M.box(-w / 2, -d, 0, w / 2, d, z, c); for (let i = 0; i < n; i++) { const x = -w / 2 + (i + .5) * w / n; for (const [a, b] of [[-d * .72, -d * .08], [d * .08, d * .72]]) M.face([[x - .014, a, z + .001], [x + .014, a, z + .001], [x + .014, b, z + .001], [x - .014, b, z + .001]], '#1d1f22', 0, null, [0, 0, 1]); } for (let x = -w / 2 + 1; x < w / 2 - .05; x++) M.face([[x - .004, -d, z + .002], [x + .004, -d, z + .002], [x + .004, d, z + .002], [x - .004, d, z + .002]], shadeOf(c, -.45), 0, null, [0, 0, 1]); },
    // a tree h high: its kind is one of TREES, or tree (evergreen), fir, spiky or bare
    tree(M, o) { buildTree(M, 0, 0, o.h || 4, o.kind || 'oak', round((o.x || 0) * 70 + (o.y || 0) * 10) / 10, o.x || 0); },
    bbq(M) { M.box(-.5, -.25, .1, .5, .25, .8, '#5d1f22'); M.box(-.35, -.27, .8, .35, .27, 1.05, '#2a2b2f'); M.box(-.75, -.2, .78, -.5, .2, .82, '#3a3b40'); M.box(.5, -.2, .78, .75, .2, .82, '#3a3b40'); },
    pots(M) { for (const [x, y, r, c] of [[-.4, 0, .2, '#4a6076'], [0, .1, .24, '#8c5a3c'], [.45, -.05, .18, '#d8d3c8']]) { M.tube(x, y, 0, r * 1.5, r * .8, r, c, 0, 14); M.ball(x, y, r * 2, r * 1.2, ['#5f9152', '#4f7d46', '#7ba35c'][floor(r * 14) % 3], MAT.leaves, .9, 8, .6, x * 9); } },
    bins(M) { for (const [x, c] of [[-.4, '#2f3338'], [.35, '#2c5a34']]) { M.box(x - .28, -.32, .06, x + .28, .32, .98, c); M.box(x - .3, -.36, .98, x + .3, .34, 1.05, shadeOf(c, .1)); } },
    // a wheelie bin, or (food: 1) the little caddy for food waste; its front to -y
    bin(M, o) {
      if (o.on > .5) for (let i = 0; i < 28; i++) { const a = i / 28 * 2 * PI, b = (i + 1) / 28 * 2 * PI; M.face([[cos(a) * .52, sin(a) * .52, .05], [cos(b) * .52, sin(b) * .52, .05], [cos(b) * .62, sin(b) * .62, .05], [cos(a) * .62, sin(a) * .62, .05]], '#ffb52e', MAT.lit, null, [0, 0, 1]); }
      const c = o.c || '#2f3338', food = o.food, w = o.w || (food ? .32 : .56), d = o.d || (food ? .38 : .66), h = o.h || (food ? .38 : .98), k = .84, lid = o.lid || shadeOf(c, food ? .12 : .1), B = [[-w / 2 * k, -d / 2 * k], [w / 2 * k, -d / 2 * k], [w / 2 * k, d / 2 * k], [-w / 2 * k, d / 2 * k]], T = B.map(([x, y]) => [x / k, y / k]), z0 = food ? 0 : .07;
      for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; M.face([[...B[i], z0], [...B[j], z0], [...T[j], h], [...T[i], h]], c); }
      M.box(-w / 2 - .015, -d / 2 - .02, h - .05, w / 2 + .015, d / 2 + .015, h, shadeOf(c, -.12));
      const a = w / 2 + .025, f = -d / 2 - .04, b = d / 2 + .02, up = food ? .03 : .075, P = [[-a, f, h + .025], [a, f, h + .025], [a, b, h + up], [-a, b, h + up]]; M.face(P, lid);
      for (let i = 0; i < 4; i++) { const p = P[i], q = P[(i + 1) % 4]; M.face([[p[0], p[1], h], [q[0], q[1], h], q, p], shadeOf(lid, -.12)); }
      if (food) { M.box(-w / 2 + .02, -.012, h + .03, w / 2 - .02, .012, h + .05, shadeOf(c, -.3)); return; }
      M.box(-w / 2 + .05, d / 2 + .02, h - .03, w / 2 - .05, d / 2 + .06, h + .01, shadeOf(c, -.25)); M.box(-.12, -d / 2 * .97 - .006, h * .55, .12, -d / 2 * .9, h * .72, shadeOf(c, .22));
      for (const s of [-1, 1]) { const n = 14, x = s * w / 2 * .98, R = (r, x) => Array.from({length: n}, (_, i) => [x, d / 2 * k + .02 + cos(i / n * 2 * PI) * r, .1 + sin(i / n * 2 * PI) * r]), O = R(.1, x), I = R(.1, x - s * .06); M.face(O, '#17181b', 0, null, [s, 0, 0]); M.face(R(.045, x + s * .003), '#6d7176', 0, null, [s, 0, 0]); for (let i = 0; i < n; i++) M.face([O[i], O[(i + 1) % n], I[(i + 1) % n], I[i]], '#17181b', 0, null, unit([0, cos(i / n * 2 * PI), sin(i / n * 2 * PI)])); }
    },
    steps(M, o) { const w = o.w || 1.4; M.box(-w / 2, -.35, 0, w / 2, .35, .1, '#a9553c', MAT.brick); },
    // ---- more for indoors
    // a shower: its back and one side (side: 'l' or 'r') to the walls, glass on the rest. Wide ones (1.2 m and up) are walk-in
    shower(M, o) {
      const w = o.w || .9, d = o.d || .9, h = o.h || 1.95, X = w / 2, Y = d / 2, m = o.c || '#c9cdd1', s = o.side === 'r' ? 1 : -1, walk = w >= 1.2, f = -Y + .03;
      M.box(-X, -Y, 0, X, Y, .06, '#fbfbf9'); M.box(-X + .05, -Y + .05, .06, X - .05, Y - .05, .063, '#dfe5e8'); M.tube(0, Y - .2, .063, .067, .045, .045, '#b4b9be', 0, 12);
      const pane = (x0, y0, x1, y1) => { clearPane(M, x0, y0, .07, x1, y1, h); for (const [a, b] of [[x0, y0], [x1, y1]]) M.box(a - .012, b - .012, .06, a + .012, b + .012, h, m); M.box(min(x0, x1) - .012, min(y0, y1) - .012, h, max(x0, x1) + .012, max(y0, y1) + .012, h + .022, m); };
      if (walk) pane(s * X * -.98, f, s * (X - .62) , f); else { pane(-X + .02, f, X - .02, f); pane(-s * (X - .02), f, -s * (X - .02), Y - .02); M.tube(-s * (X - .16), f - .035, .95, 1.2, .01, .01, m, 0, 8); }
      M.tube(s * X * .55, Y - .05, .95, h - .02, .011, .011, m, 0, 8); M.limb([s * X * .55, Y - .05, h - .03], [s * X * .55, Y - .3, h - .03], .011, .011, m); M.tube(s * X * .55, Y - .3, h - .065, h - .035, .1, .1, m, 0, 16); M.box(s * X * .55 - .13, Y - .08, .98, s * X * .55 + .13, Y - .02, 1.03, m);
    },
    // a cooker that stands by itself: a range from 0.8 m wide
    cooker(M, o) {
      const w = o.w || .6, d = o.d || .6, h = o.h || .9, c = o.c || '#d5d8da', X = w / 2, f = -d / 2, two = w >= .8, k = two ? 2 : 1, cw = (w - .04) / k, dark = '#17181c'; M.box(-X + .02, f + .05, 0, X - .02, d / 2, .07, '#23262c'); M.box(-X, f + .02, .07, X, d / 2, h - .03, shadeOf(c, -.06)); M.box(-X, f - .005, h - .03, X, d / 2, h, dark);
      M.box(-X, f, h - .15, X, f + .02, h - .03, c); for (let i = 0, n = two ? 7 : 5; i < n; i++) M.limb([-X + (i + .5) * w / n, f, h - .09], [-X + (i + .5) * w / n, f - .03, h - .09], .02, .018, dark, 10);
      for (let i = 0; i < k; i++) { const a = -X + .02 + i * cw + .008, b = a + cw - .016; M.box(a, f, .1, b, f + .02, h - .165, c); M.box(a + .06, f - .004, .22, b - .06, f, h - .3, dark, MAT.screen); M.limb([a + .04, f - .035, h - .22], [b - .04, f - .035, h - .22], .009, .009, '#c9cdd1'); }
      const n = two ? 3 : 2; for (let i = 0; i < n; i++) for (const y of [-.12, .13]) { const x = -X + (i + .5) * w / n; M.tube(x, y * d / .6, h, h + .008, .085, .085, '#33353b', 0, 14); M.tube(x, y * d / .6, h + .008, h + .016, .035, .035, '#0e0f11', 0, 10); } M.box(-X, d / 2 - .025, h, X, d / 2, h + .06, c);
    },
    // a washing machine or tumble dryer
    washer(M, o) { const w = o.w || .6, d = o.d || .6, h = o.h || .85, c = o.c || '#f4f4f2', f = -d / 2, z = h * .46; M.box(-w / 2, f, .02, w / 2, d / 2, h, c); M.box(-w / 2 + .01, f - .006, h - .13, w / 2 - .01, f, h - .015, shadeOf(c, -.07)); M.box(-w / 2 + .03, f - .01, h - .115, -w / 2 + .2, f - .006, h - .03, shadeOf(c, .1)); M.box(.06, f - .01, h - .105, w / 2 - .05, f - .006, h - .045, '#1c222b', MAT.screen); M.limb([0, f, h - .073], [0, f - .025, h - .073], .025, .022, '#c5c9cd', 12); const r = min(w, h) * .32; disc(M, 0, f - .008, z, r, '#c5c9cd'); disc(M, 0, f - .012, z, r * .76, '#2a2f38', 24, MAT.screen); M.box(r * .84, f - .024, z - .04, r * .95, f - .008, z + .04, '#8d9298'); },
    dishwasher(M, o) { const w = o.w || .6, d = o.d || .6, h = o.h || .85, c = o.c || '#d5d8da', f = -d / 2; M.box(-w / 2, f + .03, .02, w / 2, d / 2, h, shadeOf(c, -.05)); M.box(-w / 2 + .005, f, .1, w / 2 - .005, f + .03, h - .13, c); M.box(-w / 2 + .005, f, h - .125, w / 2 - .005, f + .03, h - .005, '#23262c', MAT.screen); M.limb([-w * .36, f - .03, h - .19], [w * .36, f - .03, h - .19], .009, .009, '#c9cdd1'); },
    // a robot vacuum on its dock, its back to the wall (roam: it's out)
    vacuum(M, o) { const c = o.c || '#2c2f34'; M.box(-.15, .0, 0, .15, .1, .3, shadeOf(c, .06)); M.box(-.17, -.3, 0, .17, .1, .012, shadeOf(c, -.2)); M.box(-.1, -.004, .2, .1, 0, .215, '#7fd3ff', MAT.lit); if (!o.roam) M.at(0, -.19, 0, 0, () => robotShape(M, c)); },
    // two basins in one unit
    doublebasin(M, o) { const w = o.w || 1.2, d = o.d || .48, h = o.h || .82, c = o.c || '#8f9ba3', X = w / 2, Y = d / 2, n = max(2, round(w / .4)); M.box(-X, -Y + .02, .16, X, Y, h - .05, c); for (let i = 0; i < n; i++) { const x = -X + i * w / n; M.box(x + .008, -Y, .175, x + w / n - .008, -Y + .02, h - .065, shadeOf(c, .1)); M.box(x + w / n / 2 - .05, -Y - .014, h - .13, x + w / n / 2 + .05, -Y, h - .118, '#c9cdd1'); } for (const s of [-1, 1]) M.box(s * (X - .06) - .02, -Y + .08, 0, s * (X - .06) + .02, Y - .04, .16, shadeOf(c, -.2)); M.box(-X - .01, -Y - .015, h - .05, X + .01, Y, h, '#ffffff');
      for (const s of [-1, 1]) { const x = s * w / 4; M.tube(x, -.03, h, h + .01, w * .17, w * .17, '#ffffff', 0, 20); M.tube(x, -.03, h + .01, h + .012, w * .15, w * .15, '#c8d2d8', 0, 20); M.tube(x, Y - .06, h, h + .15, .014, .014, '#c9cdd1', 0, 8); M.limb([x, Y - .06, h + .145], [x, Y - .19, h + .13], .011, .011, '#c9cdd1'); } if (o.mirror) M.box(-X * .9, Y - .015, 1.15, X * .9, Y, 1.85, '#b9cdd6', MAT.screen); },
    towelrail(M, o) { const w = o.w || .5, h = o.h || 1.1, z = o.z0 || .35, c = o.c || '#cfd4d8', y = 0, n = max(4, round(h / .12)); for (const s of [-1, 1]) M.tube(s * (w / 2 - .015), y, z, z + h, .016, .016, c, 0, 8); for (let i = 0; i < n; i++) { const q = z + .04 + i * (h - .08) / (n - 1); M.limb([-w / 2 + .015, y - .012, q], [w / 2 - .015, y - .012, q], .011, .011, c); } for (const q of [z + .1, z + h - .1]) for (const s of [-1, 1]) M.box(s * (w / 2 - .015) - .01, y, q - .01, s * (w / 2 - .015) + .01, y + .06, q + .01, c); if (o.towel !== 0) { const t = z + h - .04 - (h - .08) / (n - 1), T = /^#/.test(o.towel || '') ? o.towel : '#7fa0b0'; M.box(-w * .32, y - .034, t - min(.5, h * .5), w * .32, y - .024, t + .012, T, MAT.carpet); M.box(-w * .32, y - .034, t + .004, w * .32, y + .012, t + .016, T, MAT.carpet); M.box(-w * .32, y - .036, t - min(.42, h * .42), w * .32, y - .033, t - min(.38, h * .38), shadeOf(T, .4)); } },
    // a cot: its bars all round, lying along its depth
    cot(M, o) { const w = o.w || .72, d = o.d || 1.3, h = o.h || .92, c = o.c || '#f1eee7', X = w / 2, Y = d / 2, b = .3; for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * (X - .02) - .02, y * (Y - .02) - .02, 0, x * (X - .02) + .02, y * (Y - .02) + .02, h + (y > 0 ? .08 : 0), c); for (const s of [-1, 1]) { for (const z of [b, h - .04]) M.box(s * (X - .02) - .014, -Y + .04, z, s * (X - .02) + .014, Y - .04, z + .04, c); for (let i = 1, n = round(d / .085); i < n; i++) M.box(s * (X - .02) - .007, -Y + i * d / n - .007, b + .04, s * (X - .02) + .007, -Y + i * d / n + .007, h - .04, c); M.box(-X + .04, s * (Y - .02) - .012, b, X - .04, s * (Y - .02) + .012, h + (s > 0 ? .06 : -.02), c); } M.box(-X + .04, -Y + .04, b + .02, X - .04, Y - .04, b + .14, '#fbfaf7'); M.box(-X + .045, -Y + .045, b + .14, X - .045, Y * .15, b + .17, o.c2 || '#a9c3cf'); M.ball(X * .4, Y * .6, b + .2, .07, '#b98a5c', 0, 1, 10); M.ball(X * .4, Y * .6 - .02, b + .3, .05, '#b98a5c', 0, 1, 10); for (const s of [-1, 1]) M.ball(X * .4 + s * .04, Y * .6 - .02, b + .345, .02, '#a2774b', 0, 1, 6); },
    // bunk beds, their heads to the back: a ladder at the front end
    bunkbed(M, o) { const w = o.w || .98, d = o.d || 2.02, h = o.h || 1.7, c = o.c || '#c39a68', X = w / 2, Y = d / 2, L = [.28, h - .5], q = [o.c2 || '#5d86a3', o.c3 || '#c9705a']; for (const x of [-1, 1]) for (const y of [-1, 1]) M.box(x * (X - .03) - .035, y * (Y - .03) - .035, 0, x * (X - .03) + .035, y * (Y - .03) + .035, h, c); L.forEach((z, i) => { for (const s of [-1, 1]) { M.box(s * (X - .02) - .015, -Y + .05, z - .06, s * (X - .02) + .015, Y - .05, z + .08, c); M.box(-X + .05, s * (Y - .02) - .015, z - .06, X - .05, s * (Y - .02) + .015, z + (s > 0 ? .4 : .14), c); } M.box(-X + .04, -Y + .04, z, X - .04, Y - .04, z + .15, '#fbfaf7'); M.box(-X + .035, -Y + .045, z + .1, X - .035, Y * .35, z + .19, q[i]); M.box(-X * .7, Y - .42, z + .15, X * .7, Y - .1, z + .25, '#ffffff'); }); for (const s of [-1, 1]) for (const z of [h - .22, h - .06]) M.box(s * (X - .02) - .012, -Y + (s > 0 ? .5 : .05), z, s * (X - .02) + .012, Y - .05, z + .05, c); const n = max(3, round((h - .1) / .3)); for (const y of [.08, .46]) M.box(X, -Y + y - .02, 0, X + .035, -Y + y + .02, h, shadeOf(c, -.08)); for (let i = 1; i <= n; i++) M.box(X + .003, -Y + .1, i * (h - .1) / (n + .4) - .015, X + .032, -Y + .44, i * (h - .1) / (n + .4) + .015, shadeOf(c, .08)); },
    bench(M, o) { const w = o.w || 1.4, d = o.d || .36, h = o.h || .46, c = o.c || '#b98a55', l = o.legs || shadeOf(c, -.25); M.box(-w / 2, -d / 2, h - .05, w / 2, d / 2, h, c, MAT.boards); for (const s of [-1, 1]) { const x = s * (w / 2 - .14); M.box(x - .03, -d / 2 + .02, 0, x + .03, d / 2 - .02, h - .05, l); } M.box(-w / 2 + .14, -.02, .14, w / 2 - .14, .02, .2, l); if (o.back) { for (const s of [-1, 1]) M.box(s * (w / 2 - .06) - .025, d / 2 - .04, h - .05, s * (w / 2 - .06) + .025, d / 2, h + .42, l); for (const z of [.12, .24, .36]) M.box(-w / 2, d / 2 - .05, h + z, w / 2, d / 2 - .025, h + z + .08, c); } },
    petbed(M, o) { const w = o.w || .75, d = o.d || .6, h = o.h || .2, c = o.c || '#7c6a5b', r = h * .42, a = w / 2 - r, b = d / 2 - r, n = 22; M.oval(0, 0, 0, a, b, .05, shadeOf(c, -.15)); M.oval(0, 0, .05, a, b, h * .45, o.c2 || '#e6ddcf', MAT.carpet); for (let i = 0; i < n; i++) { const P = (k) => [cos(k / n * 2 * PI) * a, sin(k / n * 2 * PI) * b, r + (sin(k / n * 2 * PI) < -.75 ? 0 : h * .16)]; M.limb(P(i), P(i + 1), r, r, c, 10); M.ball(...P(i), r * 1.01, c, 0, 1, 10); } },
    // ---- more for the garden and the drive
    // a woven sofa with cushions; chaise: 'l' or 'r' for a corner one
    gardensofa(M, o) { const w = o.w || 1.9, d = o.d || .85, c = o.c || '#6f655b', q = o.c2 || '#dcd8cd', X = w / 2, Y = d / 2, ch = o.chaise, n = max(1, round((w - .3) / .75)), wo = (x0, y0, z0, x1, y1, z1) => { M.box(x0, y0, z0, x1, y1, z1, c); for (let z = z0 + .05; z < z1 - .02; z += .06) M.box(x0 - .004, y0 - .004, z, x1 + .004, y1 + .004, z + .012, shadeOf(c, -.22)); }; wo(-X, -Y, .05, X, Y, .3); wo(-X, Y - .12, .3, X, Y, .68); for (const s of [-1, 1]) wo(s > 0 ? X - .13 : -X, -Y, .3, s > 0 ? X : -X + .13, Y - .12, .56); if (ch) { const s = ch === 'l' ? -1 : 1, a = s < 0 ? -X : X - .85; wo(a, -Y - .75, .05, a + .85, -Y, .3); M.box(a + .02, -Y - .74, .3, a + .83, -Y + .02, .42, q); } for (let i = 0; i < n; i++) { const a = -X + .14 + i * (w - .28) / n, b = a + (w - .28) / n; M.box(a + .01, -Y + .01, .3, b - .01, Y - .13, .42, q); M.box(a + .03, Y - .27, .42, b - .03, Y - .12, .76, shadeOf(q, .1)); } },
    parasol(M, o) { const w = o.w || 2.7, h = o.h || 2.45, c = o.c || '#e8dfc8', n = 8, r = w / 2, z = h - w * .17, P = (i, k = r) => [cos((i + .5) / n * 2 * PI) * k, sin((i + .5) / n * 2 * PI) * k]; M.tube(0, 0, 0, .07, .26, .24, '#6e7276', 0, 18); M.tube(0, 0, .07, h, .024, .024, o.post || '#8a6a4a', 0, 10); for (let i = 0; i < n; i++) { const a = P(i), b = P(i + 1), m = unit([a[0] + b[0], a[1] + b[1], w * .9]), col = i % 2 && o.c2 ? o.c2 : shadeOf(c, i % 2 ? -.06 : .03); M.face([[...a, z], [...b, z], [0, 0, h]], col, 0, null, m); M.face([[...a, z - .11], [...b, z - .11], [...b, z], [...a, z]], shadeOf(col, -.08), 0, null, unit([a[0] + b[0], a[1] + b[1], 0])); M.limb([...a, z], [0, 0, h - .02], .008, .008, '#8a6a4a', 4); } M.ball(0, 0, h + .02, .04, '#8a6a4a', 0, 1, 8); },
    pergola(M, o) { const w = o.w || 3, d = o.d || 3, h = o.h || 2.3, c = o.c || '#9a7148', X = w / 2, Y = d / 2, n = max(3, round(w / .45)); for (const x of [-1, 1]) for (const y of [-1, 1]) { M.box(x * (X - .15) - .06, y * (Y - .15) - .06, 0, x * (X - .15) + .06, y * (Y - .15) + .06, h - .24, c); M.limb([x * (X - .15), y * (Y - .15), h - .65], [x * (X - .55), y * (Y - .15), h - .24], .035, .035, c, 4); } for (const y of [-1, 1]) M.box(-X, y * (Y - .15) - .035, h - .24, X, y * (Y - .15) + .035, h - .1, shadeOf(c, -.06)); for (let i = 0; i < n; i++) { const x = -X + .15 + i * (w - .3) / (n - 1); M.box(x - .025, -Y, h - .1, x + .025, Y, h, shadeOf(c, i % 2 ? .06 : 0)); } if (o.plants) for (let i = 0; i < 26; i++) M.ball(-X + .15 + hash(i, 1) * w * .3, -Y + hash(i, 2) * d, h + (hash(i, 3) - .4) * .15, .16 + hash(i, 4) * .1, ['#5f9152', '#4f7d46', '#7ba35c'][i % 3], MAT.leaves, .7, 7, .5, i); },
    raisedbed(M, o) { const w = o.w || 1.8, d = o.d || .9, h = o.h || .4, c = o.c || '#a67c50', X = w / 2, Y = d / 2, k = max(1, round(h / .18)); for (let i = 0; i < k; i++) { const a = i * h / k, b = (i + 1) * h / k - .006, q = shadeOf(c, (hash(i, 7) - .5) * .16); for (const s of [-1, 1]) { M.box(-X, s > 0 ? Y - .05 : -Y, a, X, s > 0 ? Y : -Y + .05, b, q, MAT.boards); M.box(s > 0 ? X - .05 : -X, -Y + .05, a, s > 0 ? X : -X + .05, Y - .05, b, q); } } M.box(-X + .05, -Y + .05, 0, X - .05, Y - .05, h - .05, '#4e3a2a', MAT.soil); if (o.plants === 0) return; const rows = max(1, round((w - .1) / .32)), cols = max(1, round((d - .1) / .3)); for (let i = 0; i < rows; i++) for (let j = 0; j < cols; j++) { const x = -X + .05 + (i + .5) * (w - .1) / rows, y = -Y + .05 + (j + .5) * (d - .1) / cols, t = i % 3; if (t === 0) M.ball(x, y, h + .02, .1, '#7fae55', MAT.leaves, .75, 8, .5, i * 9 + j); else if (t === 1) for (let q = 0; q < 5; q++) { const a = q * 1.26 + j; M.limb([x, y, h - .05], [x + cos(a) * .09, y + sin(a) * .09, h + .2], .012, .003, '#5c9148', 4); } else { M.tube(x, y, h - .05, h + .22, .008, .006, '#5b8542', 0, 5); M.ball(x, y, h + .16, .085, '#4f7d46', MAT.leaves, 1.3, 7, .5, i + j * 5); for (const s of [-1, 1]) M.ball(x + s * .06, y - .06, h + .14 + s * .04, .022, '#d2452f', 0, 1, 6); } } },
    waterbutt(M, o) { const w = o.w || .55, h = o.h || 1.15, c = o.c || '#3f5a44', r = w / 2, b = .22; M.tube(0, 0, 0, b, r * .8, r * .72, '#26282b', 0, 16); [[b, .5, .84, .98], [.5, .8, .98, .98], [.8, 1, .98, .88]].forEach(([p, q, a, e], i) => { const z = (t) => i || t !== b ? b + (h - b) * t : b; M.tube(0, 0, i ? z(p) : b, z(q), r * a, r * e, c, 0, 20, false); }); for (const t of [.25, .5, .8]) M.tube(0, 0, b + (h - b) * t - .01, b + (h - b) * t + .01, r * (t < .5 ? .93 : 1), r * (t < .5 ? .93 : 1), shadeOf(c, -.15), 0, 20, false); M.tube(0, 0, h, h + .04, r * .95, r * .9, shadeOf(c, -.12), 0, 20); M.ball(0, 0, h + .05, .035, shadeOf(c, -.2), 0, .7, 8); M.limb([0, -r * .86, b + .12], [0, -r * 1.12, b + .12], .016, .016, '#c59a43', 8); M.tube(0, -r * 1.1, b + .06, b + .12, .012, .014, '#c59a43', 0, 8); },
    // a pond with stones round it, lilies and reeds
    pond(M, o) { const w = o.w || 2.2, d = o.d || 1.6, a = w / 2 - .12, b = d / 2 - .12, n = max(14, round((a + b) * PI / .27)); M.oval(0, 0, 0, a, b, .05, o.c || '#3f7480', MAT.screen); for (let i = 0; i < n; i++) { const t = i / n * 2 * PI, r = .1 + hash(i, 3) * .055; M.ball(cos(t) * a, sin(t) * b, .045, r, ['#a7a196', '#8d8a83', '#bdb6a8', '#98918a'][floor(hash(i, 8) * 4)], MAT.concrete, .6, 8, .35, i); } for (let i = 0; i < 6; i++) { const t = hash(i, 11) * 6.28, k = .25 + hash(i, 12) * .45, x = cos(t) * a * k, y = sin(t) * b * k, r = .09 + hash(i, 13) * .05; M.oval(x, y, .05, r, r, .058, i % 2 ? '#5b8f4b' : '#6da058', 0, 12); if (i % 3 === 0) { M.ball(x, y, .085, .035, '#f3d7e0', 0, .8, 6); M.ball(x, y, .105, .018, '#f0c94e', 0, 1, 6); } } for (let i = 0; i < 16; i++) { const t = 1.1 + hash(i, 21) * .9, x = cos(t) * a * .86, y = sin(t) * b * .84, h = .45 + hash(i, 22) * .45; M.limb([x, y, .04], [x + (hash(i, 23) - .5) * .16, y + (hash(i, 24) - .5) * .12, h], .012, .003, i % 2 ? '#5f8a45' : '#729c54', 4); if (i % 4 === 0) M.tube(x, y, h * .72, h * .72 + .11, .017, .017, '#6b4a2c', 0, 6); } },
    hottub(M, o) { const w = o.w || 2, d = o.d || w, h = o.h || .88, c = o.c || '#7a5b41', X = w / 2, Y = d / 2, rim = '#e9e8e4'; M.box(-X + .05, -Y + .05, 0, X - .05, Y - .05, h - .08, c); for (let s = 0; s < 4; s++) { const long = s % 2 ? Y : X, off = s % 2 ? X : Y, n = round(long * 2 / .14); M.at(0, 0, 0, s * 90, () => { for (let i = 0; i < n; i++) M.box(-long + .06 + i * (long * 2 - .12) / n + .004, -off + .035, .05, -long + .06 + (i + 1) * (long * 2 - .12) / n - .004, -off + .05, h - .09, shadeOf(c, (hash(i, s) - .5) * .14)); }); }
      if (o.cover) { M.box(-X - .01, -Y - .01, h - .08, X + .01, Y + .01, h + .04, '#4b4f55'); M.box(-X - .012, -.012, h + .03, X + .012, .012, h + .043, '#383b40'); return; }
      const k = .22; M.box(-X, -Y, h - .08, X, -Y + k, h, rim); M.box(-X, Y - k, h - .08, X, Y, h, rim); M.box(-X, -Y + k, h - .08, -X + k, Y - k, h, rim); M.box(X - k, -Y + k, h - .08, X, Y - k, h, rim); M.face([[-X + k, -Y + k, h - .05], [X - k, -Y + k, h - .05], [X - k, Y - k, h - .05], [-X + k, Y - k, h - .05]], '#5fb6cf', MAT.screen, null, [0, 0, 1]); for (let i = 0; i < 46; i++) M.ball((hash(i, 1) - .5) * (w - .62), (hash(i, 2) - .5) * (d - .62), h - .052, .018 + hash(i, 3) * .03, '#d9f0f5', 0, .5, 6); for (const [x, y] of [[-1, 1], [1, 1], [-1, -1], [1, -1]]) M.box(x * (X - .5) - .14, y * (Y - .12) - .05, h, x * (X - .5) + .14, y * (Y - .12) + .05, h + .04, '#33363b'); M.box(-.13, -Y + .07, h, .13, -Y + .15, h + .008, '#17191d', MAT.screen); M.box(-.4, -Y - .36, 0, .4, -Y + .03, .2, shadeOf(c, -.12)); M.box(-.4, -Y - .17, .2, .4, -Y + .03, .42, shadeOf(c, -.06)); },
    trampoline(M, o) { const w = o.w || 3, r = w / 2, h = o.h || .8, c = o.c || '#2f6fae', n = 24, H = h + 1.75, P = (i, k, z) => [cos(i / n * 2 * PI) * k, sin(i / n * 2 * PI) * k, z]; for (let i = 0; i < n; i++) { M.face([P(i, r - .27, h + .012), P(i, r, h), P(i + 1, r, h), P(i + 1, r - .27, h + .012)], c, 0, null, [0, 0, 1]); M.limb(P(i, r, h - .02), P(i + 1, r, h - .02), .024, .024, '#a9aeb3', 5); } M.oval(0, 0, h, r - .27, r - .27, h + .004, '#1b1c1f', 0, n); for (let i = 0; i < 4; i++) { const a = i * 6 + 1.5, b = a + 3; for (const q of [a, b]) M.limb(P(q, r, h - .02), P(q, r + .03, .03), .022, .022, '#a9aeb3'); M.limb(P(a, r + .03, .03), P(b, r + .03, .03), .022, .022, '#a9aeb3'); } if (o.net === 0) return; for (let i = 0; i < 6; i++) M.limb(P(i * 4 + 2, r + .02, h - .3), P(i * 4 + 2, r + .02, H), .02, .02, c); const k = '#3b3f45'; for (let i = 0; i < n * 2; i++) M.limb(P(i / 2, r - .02, h), P(i / 2, r - .02, H - .04), .004, .004, k, 3); for (const z of [.3, .6, .9, 1.2, 1.45]) for (let i = 0; i < n; i++) M.limb(P(i, r - .02, h + z), P(i + 1, r - .02, h + z), .004, .004, k, 3); for (let i = 0; i < n; i++) M.limb(P(i, r, H - .02), P(i + 1, r, H - .02), .014, .014, c, 5); },
    // a rotary washing line, with some washing on it (empty: 1 for none)
    washingline(M, o) { const w = o.w || 2.4, h = o.h || 1.9, r = w / 2 * 1.2, c = o.c || '#b9bec3', A = [0, 1, 2, 3].map((i) => i * PI / 2 + PI / 4), P = (i, k) => [cos(A[i % 4]) * r * k, sin(A[i % 4]) * r * k, h - .38 + k * .36]; M.tube(0, 0, 0, h, .025, .025, c, 0, 10); for (let i = 0; i < 4; i++) { M.limb([0, 0, h - .38], P(i, 1), .013, .01, c); M.limb([0, 0, h - .02], P(i, .55), .007, .007, c, 4); } for (const k of [.4, .6, .8, 1]) for (let i = 0; i < 4; i++) M.limb(P(i, k), P(i + 1, k), .005, .005, '#6fae7a', 3); if (o.empty) return; const W = [['#f4f4f1', .62, .8], ['#6f9fc4', .4, .55], ['#d9705c', .34, .5], ['#f1d38a', .4, .55], ['#8a7fb0', .34, .62], ['#ffffff', .5, .7]]; [[0, 1, 0], [0, 1, 1], [1, .8, 2], [1, .8, 3], [2, 1, 4], [3, 1, 5]].forEach(([i, k, j], q) => { const a = P(i, k), b = P(i + 1, k), L = hypot(b[0] - a[0], b[1] - a[1]), [col, u, v] = W[j], t = q === 1 ? .72 : q === 0 ? .32 : q === 3 ? .7 : q === 2 ? .3 : .5; M.at(lerp(a[0], b[0], t), lerp(a[1], b[1], t), a[2], atan2(b[1] - a[1], b[0] - a[0]) * 180 / PI, () => { const s = min(u, L * .45) / 2; M.box(-s, -.006, -v, s, .006, .012, col); for (const e of [-1, 1]) M.box(e * s * .8 - .008, -.014, -.03, e * s * .8 + .008, .014, .03, '#c59a5c'); }); }); },
    // a wooden shed, its door to the front
    shed(M, o) { const w = o.w || 2.4, d = o.d || 1.8, h = o.h || 2.2, c = o.c || '#a77a4b', X = w / 2, Y = d / 2, e = h * .8, t = shadeOf(c, -.2), f = -Y; M.box(-X + .04, -Y + .04, 0, X - .04, Y - .04, .08, '#77716a'); M.box(-X, -Y, .08, X, Y, e, c, MAT.fence, 't'); for (const s of [-1, 1]) { M.face([[s * X, -Y, e], [s * X, Y, e], [s * X, 0, h - .04]], c, MAT.fence, null, [s, 0, 0]); for (const y of [-1, 1]) M.box(s * X - .035, y * Y - .035, .06, s * X + .035, y * Y + .035, e, t); const a = [s * -.0, 0], v = .13, k = (h - .04 - e) / Y, z = e - v * k; M.face([[-X - .1, s * (Y + v), z + .035], [X + .1, s * (Y + v), z + .035], [X + .1, a[1], h], [-X - .1, a[1], h]], '#4a4d4c', MAT.concrete, null, unit([0, s * k, 1])); M.face([[-X - .1, s * (Y + v), z - .03], [X + .1, s * (Y + v), z - .03], [X + .1, s * (Y + v), z + .035], [-X - .1, s * (Y + v), z + .035]], t, 0, null, [0, s, 0]); for (const x of [-1, 1]) M.face([[x * (X + .1), s * (Y + v), z - .03], [x * (X + .1), s * (Y + v), z + .035], [x * (X + .1), 0, h], [x * (X + .1), 0, h - .075]], t, 0, null, [x, 0, 0]); }
      const dw = min(.8, w * .42), x = w > 1.5 ? -X * .42 : 0, top = min(e - .06, 1.85); for (let i = 0; i < 6; i++) M.box(x - dw / 2 + i * dw / 6 + .003, f - .03, .12, x - dw / 2 + (i + 1) * dw / 6 - .003, f - .005, top, shadeOf(c, .1 + (hash(i, 5) - .5) * .1)); for (const z of [.35, top - .3]) { M.box(x - dw / 2, f - .042, z, x + dw / 2, f - .03, z + .09, shadeOf(c, -.05)); M.box(x - dw / 2, f - .05, z + .03, x - dw / 2 + .3, f - .042, z + .055, '#1d1e21'); } M.box(x + dw / 2 - .1, f - .055, .95, x + dw / 2 - .06, f - .03, 1.1, '#1d1e21'); if (w > 1.5) { const a = X * .5, q = min(.35, X * .36); M.box(a - q - .05, f - .025, 1.1, a + q + .05, f, 1.65, '#f1eee6'); for (const s of [-1, 1]) M.box(a + (s < 0 ? -q : .015), f - .03, 1.15, a + (s < 0 ? -.015 : q), f - .02, 1.6, '#8fa6b4', MAT.glass); } },
    greenhouse(M, o) { const w = o.w || 1.95, d = o.d || 2.5, h = o.h || 2.2, c = o.c || '#5e7a66', X = w / 2, Y = d / 2, e = h * .68, n = max(2, round(d / .62)), b = (p, q, r = .016) => M.limb(p, q, r, r, c, 4), k = (h - e) / X, nx = max(1, round(X / .5)); M.box(-X, -Y, 0, X, Y, .06, '#a7a39b', MAT.concrete); M.box(-.35, -Y + .02, .06, .35, Y - .02, .065, '#c9c1b2', MAT.slabs);
      for (const s of [-1, 1]) { for (let i = 0; i <= n; i++) { const y = -Y + i * d / n; b([s * X, y, .06], [s * X, y, e]); b([s * X, y, e], [0, y, h]); } for (const z of [.08, e]) b([s * X, -Y, z], [s * X, Y, z], .022); clearPane(M, s * X, -Y, .06, s * X, Y, e); if (!Mesh.coarse) M.face([[s * X, -Y, e], [s * X, Y, e], [0, Y, h], [0, -Y, h]], '#dcebf1', MAT.sheer, null, unit([s * k, 0, 1])); for (let i = 1; i <= nx; i++) { const x = s * X * i / (nx + .2); if (s < 0 || abs(x) > .4) b([x, Y, .06], [x, Y, h - abs(x) * k]); if (abs(x) > .4) b([x, -Y, .06], [x, -Y, h - abs(x) * k]); } b([-X, s * Y, .08], [X, s * Y, .08], .022); b([s * .38, -Y - .02, .08], [s * .38, -Y - .02, min(1.85, h - .38 * k)], .024); if (!Mesh.coarse) M.face([[-X, s * Y, .06], [X, s * Y, .06], [X, s * Y, e], [0, s * Y, h], [-X, s * Y, e]], '#dcebf1', MAT.sheer, null, [0, s, 0]);
        M.box(s > 0 ? X - .5 : -X + .06, -Y + .15, .62, s > 0 ? X - .06 : -X + .5, Y - .12, .66, '#a67c50', MAT.boards); for (const y of [-Y + .2, Y - .2]) M.box(s * (X - .28) - .18, y - .02, .06, s * (X - .28) + .18, y + .02, .62, '#8a6540'); for (let i = 0, m = round((d - .3) / .27); i < m; i++) { const y = -Y + .3 + i * .27, x = s * (X - .28), g = hash(i, s + 4); M.tube(x, y, .66, .77, .055, .075, '#b5623f', 0, 10); M.ball(x, y, .85 + g * .1, .09 + g * .05, ['#5f9152', '#7ba35c', '#4f7d46'][i % 3], MAT.leaves, 1.2, 7, .5, i); if (i % 2) for (const q of [-.05, .05]) M.ball(x - s * .09, y + q, .86 + g * .1 + q, .022, '#d2452f', 0, 1, 6); } } b([0, -Y, h], [0, Y, h], .024); b([-.38, -Y - .02, 1.0], [.38, -Y - .02, 1.0]); },
    // a bicycle on its stand, its front to -y
    bike(M, o) { const L = (o.l || o.d || 1.75) / 1.75, c = o.c || '#2f7f8f', k = '#1b1c1f', m = '#c9cdd1', r = .34 * L, F = [0, -.53 * L, r], B = [0, .53 * L, r], bb = [0, .08 * L, .29 * L], st = [0, .24 * L, .78 * L], hd = [0, -.36 * L, .8 * L], hb = [0, -.4 * L, .64 * L], n = 18; for (const W of [F, B]) { for (let i = 0; i < n; i++) { const P = (j, q) => [0, W[1] + cos(j / n * 2 * PI) * q, W[2] + sin(j / n * 2 * PI) * q]; M.limb(P(i, r - .015), P(i + 1, r - .015), .017, .017, k, 5); if (i % 2) M.limb(W, P(i, r - .03), .003, .003, m, 3); } M.limb([-.05, W[1], W[2]], [.05, W[1], W[2]], .02, .02, m); }
      for (const [p, q, t] of [[bb, st, .017], [bb, hb, .02], [[0, .22 * L, .72 * L], hd, .018], [hd, hb, .021]]) M.limb(p, q, t, t, c, 7); for (const s of [-1, 1]) { const x = s * .045; M.limb([x * .4, bb[1], bb[2]], [x, B[1], B[2]], .01, .01, c); M.limb([x * .3, .22 * L, .7 * L], [x, B[1], B[2]], .009, .009, c); M.limb([x * .6, hb[1], hb[2]], [x, F[1], F[2]], .013, .01, c); M.limb([0, hd[1] - .03, .93 * L], [s * .27, hd[1] + .01, .96 * L], .012, .012, k); M.limb([s * .2, hd[1] + .003, .955 * L], [s * .29, hd[1] + .02, .963 * L], .018, .018, k); M.limb([s * .06, bb[1], bb[2]], [s * .07, bb[1] + s * .12, bb[2] - s * .1], .009, .009, m); M.box(s * .11 - .04, bb[1] + s * .12 - .03, bb[2] - s * .1 - .01, s * .11 + .04, bb[1] + s * .12 + .03, bb[2] - s * .1 + .01, k); } M.limb(hd, [0, hd[1] - .03, .94 * L], .014, .014, k); M.limb(st, [0, st[1] + .035, .92 * L], .012, .012, m); M.face([[-.075, .42 * L, .95 * L], [.075, .42 * L, .95 * L], [.025, .13 * L, .95 * L], [-.025, .13 * L, .95 * L]], k, 0, null, [0, 0, 1]); M.box(-.05, .2 * L, .915 * L, .05, .4 * L, .948 * L, k); const R = (j) => [.03, bb[1] + cos(j / 12 * 2 * PI) * .085, bb[2] + sin(j / 12 * 2 * PI) * .085]; M.face(Array.from({length: 12}, (_, j) => R(j)), '#3a3d42', 0, null, [1, 0, 0]); M.limb([0, .2 * L, .3 * L], [-.17, .26 * L, 0], .01, .01, k); },
    // a motorbike, its front to -y
    motorbike(M, o) { const L = (o.l || o.d || 2.1) / 2.1, c = o.c || '#a3262b', k = '#1b1c1f', m = '#b9bec3', r = .31, F = -.72 * L, B = .68 * L, n = 18; for (const [y, w] of [[F, .055], [B, .08]]) { const P = (j, q, x) => [x, y + cos(j / n * 2 * PI) * q, r + sin(j / n * 2 * PI) * q]; for (let i = 0; i < n; i++) { const a = i / n * 2 * PI; M.face([P(i, r, -w), P(i + 1, r, -w), P(i + 1, r, w), P(i, r, w)], k, 0, null, [0, cos(a), sin(a)]); for (const s of [-1, 1]) M.face([P(i, r, s * w), P(i + 1, r, s * w), P(i + 1, r * .64, s * w * .8), P(i, r * .64, s * w * .8)], k, 0, null, [s, 0, 0]); if (i % 3 === 0) M.limb([0, y, r], P(i, r * .66, 0), .018, .013, m, 5); } for (let i = 0; i < n; i++) M.limb(P(i, r * .64, 0), P(i + 1, r * .64, 0), .022, .022, m, 5); M.limb([-.09, y, r], [.09, y, r], .05, .05, m, 10); M.face(Array.from({length: 14}, (_, i) => [.095, y + cos(i / 14 * 2 * PI) * .13, r + sin(i / 14 * 2 * PI) * .13]), '#8d9298', 0, null, [1, 0, 0]); }
      for (const s of [-1, 1]) { M.limb([s * .1, F, r], [s * .1, F + .3 * L, .86], .025, .028, m, 8); M.limb([s * .1, B, r], [s * .1, .15 * L, .38], .025, .03, k); M.limb([s * .12, B - .02, r + .05], [s * .12, .42 * L, .72], .02, .03, '#d9b45a'); M.limb([s * .06, F + .3 * L, .96], [s * .36, F + .42 * L, 1.0], .015, .018, k); M.limb([s * .3, F + .36 * L, 1.0], [s * .36, F + .33 * L, 1.14], .006, .006, k, 4); M.ball(s * .37, F + .33 * L, 1.17, .05, k, 0, .8, 8); M.box(s * .16 - .05, .16 * L, .3, s * .16 + .05, .22 * L, .33, k); } M.limb([.16, -.02, .3], [.17, .82 * L, .42], .045, .055, '#9aa0a6', 10);
      M.box(-.15, -.32 * L, .2, .15, .2 * L, .56, '#3a3d42'); for (let z = .4; z < .56; z += .04) M.box(-.17, -.26 * L, z, .17, .02, z + .015, m); M.limb([0, F + .3 * L, .86], [0, F + .28 * L, 1.0], .05, .05, k); M.limb([0, F + .26 * L, .88], [0, .1 * L, .5], .04, .04, k); M.ball(0, -.12 * L, .78, .2, c, 0, .78, 14); M.ball(0, -.22 * L, .8, .185, c, 0, .72, 14); M.box(-.13, .04 * L, .72, .13, .5 * L, .82, k); M.box(-.1, .46 * L, .76, .1, .82 * L, .88, k); M.face([[-.09, .5 * L, .74], [.09, .5 * L, .74], [.07, .95 * L, .86], [-.07, .95 * L, .86]], c, 0, null, [0, -.2, 1]); for (const s of [-1, 1]) M.face([[s * .13, .1 * L, .58], [s * .13, .5 * L, .7], [s * .09, .9 * L, .84], [s * .12, .1 * L, .74]], c, 0, null, [s, 0, 0]); M.box(-.06, .9 * L, .78, .06, .95 * L, .84, '#9c1a20');
      for (let i = 0; i < 5; i++) { const P = (j) => { const a = .5 + j * .42; return [F - cos(a) * (r + .03), r + sin(a) * (r + .03)]; }, a = P(i), b = P(i + 1); M.face([[-.07, ...a], [.07, ...a], [.07, ...b], [-.07, ...b]], c, 0, null, unit([0, a[0] - F, a[1] - r])); } M.ball(0, F + .14 * L, .92, .1, k, 0, 1, 12); M.limb([0, F + .08 * L, .92], [0, F + .035 * L, .92], .085, .075, '#eef2f5', 14); M.limb([-.08, .12 * L, .3], [-.26, .16 * L, 0], .014, .014, k); },
  };
  // (ext: 1 for what hangs on an outside wall, its back to it: it's cut away with the wall)
  const furniture = (M, it, F) => { const fn = PIECES[it.t]; if (!fn || it.away) return; if (it.ext || it.out) { const b = [0, it.out ? -1 : 1, 0], n = M.mn ? M.mn(b) : b; M.wall = [2.5, n[0], n[1]]; } else if (it.cut) M.wall = [1.5, 0, 0]; fn(M, it, F); M.wall = [0, 0, 0]; };

  // ---------- roofs, porches, chimneys ----------
  // (the roof a roof window or solar panel is on, and how it lies there: along the ridge, up the slope, out of it)
  const roofUnder = (B, r) => B.roofs.find((q) => q.id === r.on && q.rect) || B.roofs.find((q) => q.rect && q.over === r.over);
  function layOn(on, r) {
    const z = (x, y) => roofZ(on, x, y) + (on.t === 'flat' ? .11 : 0), e = .02, gx = (z(r.x + e, r.y) - z(r.x - e, r.y)) / (2 * e), gy = (z(r.x, r.y + e) - z(r.x, r.y - e)) / (2 * e), n = unit([-gx, -gy, 1]), a = abs(gx) > abs(gy) ? [0, 1, 0] : [1, 0, 0], b = unit(cross(n, a)), O = [r.x, r.y, z(r.x, r.y)], cnt = r.n || 1;
    return {n, Q: (u, v, h) => O.map((q, i) => q + a[i] * u + b[i] * v + n[i] * h), mid: Array.from({length: cnt}, (_, i) => (i - (cnt - 1) / 2) * (r.w + .03))};
  }
  // (a flat shape, [u, v] points, cut up round the holes in it: [u0, v0, u1, v1] each)
  function cutRound(P, holes) {
    if (!holes.length) return [P];
    const side = (P, k, c, s) => { const out = []; P.forEach((p, i) => { const q = P[(i + 1) % P.length], a = (p[k] - c) * s, b = (q[k] - c) * s; if (a >= 0) out.push(p); if ((a > 0 && b < 0) || (a < 0 && b > 0)) { const t = a / (a - b); out.push([lerp(p[0], q[0], t), lerp(p[1], q[1], t)]); } }); return out; };
    const cuts = (k) => [-1e3, ...[...new Set(holes.flatMap((h) => [h[k], h[k + 2]]))].sort((a, b) => a - b), 1e3], us = cuts(0), vs = cuts(1), out = [];
    for (let j = 1; j < vs.length; j++) for (let i = 1; i < us.length; i++) {
      const m = [(us[i - 1] + us[i]) / 2, (vs[j - 1] + vs[j]) / 2]; if (holes.some((h) => m[0] > h[0] && m[0] < h[2] && m[1] > h[1] && m[1] < h[3])) continue;
      const C = side(side(side(side(P, 0, us[i - 1], 1), 0, us[i], -1), 1, vs[j - 1], 1), 1, vs[j], -1); if (C.length > 2) out.push(C);
    }
    return out;
  }
  function buildRoof(M, B, r) {
    // (roof windows you can see in through: the opening under each, a little way under its frame)
    const LIGHTS = r.glass && r.rect ? B.roofs.filter((q) => q.t === 'rooflight' && (roofUnder(B, q) || {}).rect === r.rect) : [], IN = .05;
    const openings = LIGHTS.flatMap((q) => { const {Q, mid} = layOn(r, q), w = q.w / 2 - IN, l = q.l / 2 - IN; return mid.map((c) => [Q(c - w, -l, 0), Q(c + w, -l, 0), Q(c + w, l, 0), Q(c - w, l, 0)]); });
    const TILE = r.tiles || B.tiles || '#6a4a3c', mat = MAT[r.mat || 'rooftile']; M.room = -1; M.wall = [0, 0, 0];
    // (a slope: its edge at the bottom from a to b, its top from d to c; tiles run up it)
    const slope = (a, b, c, d, th = .09) => {
      const e = [0, 1, 2].map((i) => b[i] - a[i]), n = unit(cross(e, [0, 1, 2].map((i) => d[i] - a[i]))), N = n[2] < 0 ? n.map((v) => -v) : n, U = unit(e), V = unit(cross(N, U)), s = V[2] < 0 ? -1 : 1, up = (p) => p.map((v, i) => v + N[i] * th), P = [a, b, c, d].filter((p, i, A) => hypot(...p.map((v, k) => v - A[(i + 1) % 4][k])) > 1e-3);
      const flat = (p) => { const q = p.map((v, i) => v - a[i]); return [dot(q, U), s * dot(q, V)]; }, solid = ([x, y]) => a.map((v, i) => v + U[i] * x + V[i] * s * y), F = P.map(flat), Z = [0, 1].map((k) => [min(...F.map((p) => p[k])), max(...F.map((p) => p[k]))]), under = N.map((v) => -v);
      const mine = openings.filter((h) => { const m = h[0].map((v, i) => (v + h[2][i]) / 2), q = flat(m); return abs(dot(m.map((v, i) => v - a[i]), N)) < .05 && F.every((p, i) => { const t = F[(i + 1) % F.length], w = F[(i + 2) % F.length], k = (o) => (t[0] - p[0]) * (o[1] - p[1]) - (t[1] - p[1]) * (o[0] - p[0]); return k(q) * k(w) > 0; }); });
      const holes = mine.map((h) => { const q = h.map(flat), u = q.map((p) => p[0]), v = q.map((p) => p[1]); return [max(min(...u), Z[0][0]), max(min(...v), Z[1][0]), min(max(...u), Z[0][1]), min(max(...v), Z[1][1])]; });
      for (const C of cutRound(F, holes)) { const Q = C.map(solid); M.face(Q.map(up), TILE, mat, C, N); M.face(Q, '#e9e4da', 0, null, under); }
      for (const [u0, v0, u1, v1] of holes) { const c = [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].map(solid), m = c[0].map((v, i) => (v + c[2][i]) / 2); c.forEach((p, i) => { const q = c[(i + 1) % 4], t = (o) => o.map((v, k) => v + N[k] * .16), w = p.map((v, k) => m[k] - (v + q[k]) / 2); M.face([p, q, t(q), t(p)], '#f3f2ee', 0, null, unit(w)); }); }
      P.forEach((p, i) => { const q = P[(i + 1) % P.length]; M.face([p, q, up(q), up(p)], shadeOf(TILE, -.3), 0); }); return {n: N, up};
    };
    const gutter = (a, b) => { const y = hypot(b[0] - a[0], b[1] - a[1]); M.at(a[0], a[1], a[2], atan2(b[1] - a[1], b[0] - a[0]) * 180 / PI, () => M.box(0, -.07, -.1, y, .05, .0, r.gutter || '#1f2125')); };
    if (r.t === 'gable') {
      const [x0, y0, x1, y1] = r.rect, o = r.over_ ?? .28, my = r.axis === 'y', m = my ? (x0 + x1) / 2 : (y0 + y1) / 2, half = my ? (x1 - x0) / 2 : (y1 - y0) / 2, drop = o * (r.ridge - r.eaves) / half, ez = r.eaves - drop, e0 = r.cut === 'min' ? 0 : r.verge ?? .12, e1 = r.cut === 'max' ? 0 : r.verge ?? .12;
      for (const s of [-1, 1]) { const f = m + s * (half + o); if (my) { slope([f, y0 - e0, ez], [f, y1 + e1, ez], [m, y1 + e1, r.ridge], [m, y0 - e0, r.ridge]); gutter([f, y0 - e0, ez + .02], [f, y1 + e1, ez + .02]); } else { slope([x0 - e0, f, ez], [x1 + e1, f, ez], [x1 + e1, m, r.ridge], [x0 - e0, m, r.ridge]); gutter([x0 - e0, f, ez + .02], [x1 + e1, f, ez + .02]); } }
      M.at(my ? m : x0 - e0, my ? y0 - e0 : m, r.ridge + .05, my ? 90 : 0, () => M.box(0, -.11, 0, (my ? y1 - y0 : x1 - x0) + e0 + e1, .11, .08, shadeOf(TILE, -.12)));
      (r.ends || []).forEach((sk, i) => { if (!sk) return; const [c, k] = SKINS[sk] || SKINS.brick, q = i ? 1 : -1, at = (my ? (i ? y1 : y0) : (i ? x1 : x0)) + q * .012, col = sk === 'brick' && B.brick ? B.brick : c, z0 = r.wallz ?? r.eaves; const P = my ? [[x0, at, z0], [x1, at, z0], [x1, at, r.eaves], [m, at, r.ridge], [x0, at, r.eaves]] : [[at, y0, z0], [at, y1, z0], [at, y1, r.eaves], [at, m, r.ridge], [at, y0, r.eaves]]; M.face(P, col, MAT[k], null, my ? [0, q, 0] : [q, 0, 0]); M.face(P.map((p) => { const t = p.slice(); t[my ? 1 : 0] -= q * .12; return t; }), '#e7e2d9', 0, null, my ? [0, -q, 0] : [-q, 0, 0]);
        if (r.cut !== (i ? 'max' : 'min')) for (const s of [-1, 1]) { const a = my ? [m + s * (half + o), at + q * .12, ez] : [at + q * .12, m + s * (half + o), ez], b = my ? [m, at + q * .12, r.ridge] : [at + q * .12, m, r.ridge]; M.face([a, b, [b[0], b[1], b[2] - .2], [a[0], a[1], a[2] - .2]], r.barge || '#f6f5f0', 0, null, my ? [0, q, 0] : [q, 0, 0]); } });
    } else if (r.t === 'hip') {
      // (u along the ridge, v across it; an end left upright is a gable's)
      const H = hipOf(r), {my, half, E, inset, k, ke} = H, a = my ? 1 : 0, o = r.over_ ?? .28, oe = o * k / ke, ez = r.eaves - o * k, m = (r.rect[1 - a] + r.rect[3 - a]) / 2, P = (u, v, z) => my ? [v, u, z] : [u, v, z], ends = [0, 1].map((i) => { const u = r.rect[a + i * 2], q = i ? 1 : -1; return E[i] ? [u + q * .12, u + q * .12] : [u + q * oe, u - q * inset]; });
      for (const s of [-1, 1]) { const f = m + s * (half + o); slope(P(ends[0][0], f, ez), P(ends[1][0], f, ez), P(ends[1][1], m, r.ridge), P(ends[0][1], m, r.ridge)); gutter(P(ends[0][0], f, ez + .02), P(ends[1][0], f, ez + .02)); }
      const cap = shadeOf(TILE, -.12), top = [P(ends[0][1], m, r.ridge + .05), P(ends[1][1], m, r.ridge + .05)]; if (abs(ends[1][1] - ends[0][1]) > .05) M.at(...top[0], my ? 90 : 0, () => M.box(0, -.11, 0, ends[1][1] - ends[0][1], .11, .08, cap));
      [0, 1].forEach((i) => { const [u, w] = ends[i], q = i ? 1 : -1;
        if (!E[i]) { slope(P(u, m - half - o, ez), P(u, m + half + o, ez), P(w, m, r.ridge), P(w, m, r.ridge)); gutter(P(u, m - half - o, ez + .02), P(u, m + half + o, ez + .02)); for (const s of [-1, 1]) M.limb(P(u, m + s * (half + o), ez + .09), P(w, m, r.ridge + .09), .08, .08, cap, 6); return; }
        const [c, sk] = SKINS[E[i]] || SKINS.brick, col = E[i] === 'brick' && B.brick ? B.brick : c, at = r.rect[a + i * 2] + q * .012, z0 = r.wallz ?? r.eaves, W = (at) => [P(at, m - half, z0), P(at, m + half, z0), P(at, m + half, r.eaves), P(at, m, r.ridge), P(at, m - half, r.eaves)], N = P(q, 0, 0); M.face(W(at), col, MAT[sk], null, N); M.face(W(at - q * .12), '#e7e2d9', 0, null, N.map((v) => -v));
        for (const s of [-1, 1]) { const g = P(at + q * .12, m + s * (half + o), ez), t = P(at + q * .12, m, r.ridge), d = (p) => [p[0], p[1], p[2] - .2]; M.face([g, t, d(t), d(g)], r.barge || '#f6f5f0', 0, null, N); } });
    } else if (r.t === 'flat') {
      // (z the top of it; with a parapet its walls carry on up round it, or else it hangs over them a little)
      const [x0, y0, x1, y1] = r.rect, p = r.parapet || 0, o = p ? -.02 : r.over_ ?? .12, c = r.c || '#5d5f63', trim = r.trim || '#f3f2ee'; const holes = openings.map((h) => [0, 1].map((k) => min(...h.map((p) => p[k]))).concat([0, 1].map((k) => max(...h.map((p) => p[k]))))), slab = (e, z0, z1, ...a) => { for (const C of cutRound([[x0 - o + e, y0 - o + e], [x1 + o - e, y0 - o + e], [x1 + o - e, y1 + o - e], [x0 - o + e, y1 + o - e]], holes)) { const X = C.map((p) => p[0]), Y = C.map((p) => p[1]); M.box(min(...X), min(...Y), z0, max(...X), max(...Y), z1, ...a); } }; slab(0, r.z - .2, r.z - .02, trim); slab(.03, r.z - .02, r.z, c, MAT.concrete);
      if (p) { const [k, mt] = SKINS[r.skin || 'brick'] || SKINS.brick, col = (r.skin || 'brick') === 'brick' && B.brick ? B.brick : k, w = .22, t = r.z + p; for (const b of [[x0, y0, x1, y0 + w], [x0, y1 - w, x1, y1], [x0, y0 + w, x0 + w, y1 - w], [x1 - w, y0 + w, x1, y1 - w]]) { M.box(b[0], b[1], r.z - .24, b[2], b[3], t, col, MAT[mt]); M.box(b[0] - .03, b[1] - .03, t, b[2] + .03, b[3] + .03, t + .05, r.coping || '#cfcac0', MAT.concrete); } }
    } else if (r.t === 'lean') { const [x0, y0, x1, y1] = r.rect, k = (r.z1 - r.z0) / (y1 - y0), o = .22; slope([x0 - .08, y1 + o, r.z1 + k * o], [x1 + .02, y1 + o, r.z1 + k * o], [x1 + .02, y0, r.z0], [x0 - .08, y0, r.z0]); gutter([x0 - .08, y1 + o, r.z1 + k * o + .02], [x1 + .02, y1 + o, r.z1 + k * o + .02]); } else if (r.t === 'frontgable') {
      // (a small gable over a bay: its face, and its roof running back into the main one)
      const {x0, x1, y, eaves, ridge, back} = r, m = (x0 + x1) / 2, o = .2, dz = o * (ridge - eaves) / ((x1 - x0) / 2); M.face([[x0, y, eaves], [x1, y, eaves], [m, y, ridge]], r.c || '#f2f0ea', MAT.render, null, [0, -1, 0]); M.face([[x0, y, r.wallz ?? eaves], [x1, y, r.wallz ?? eaves], [x1, y, eaves], [x0, y, eaves]], r.c || '#f2f0ea', MAT.render, null, [0, -1, 0]);
      for (const s of [-1, 1]) { const f = m + s * ((x1 - x0) / 2 + o); slope([f, y - .16, eaves - dz], [f, r.backlow, eaves - dz], [m, back, ridge], [m, y - .16, ridge]); M.face([[f, y - .17, eaves - dz], [m, y - .17, ridge], [m, y - .17, ridge - .22], [f, y - .17, eaves - dz - .16]], '#fbfaf6', 0, null, [0, -1, 0]); }
      M.at(m, y - .16, ridge + .05, 90, () => M.box(0, -.09, 0, back - y + .1, .09, .07, shadeOf(TILE, -.12)));
    } else if (r.t === 'chimney') { const {x, y, z0, z1, w = .6, d = 1} = r; M.box(x - w / 2, y - d / 2, z0, x + w / 2, y + d / 2, z1, r.c || B.brick || '#a9553c', MAT.brick); M.box(x - w / 2 - .06, y - d / 2 - .06, z1 - .14, x + w / 2 + .06, y + d / 2 + .06, z1, shadeOf(r.c || B.brick || '#a9553c', -.08), MAT.brick); for (let i = 0; i < (r.pots || 2); i++) M.tube(x, y - d / 2 + (i + .5) * d / (r.pots || 2), z1, z1 + .32, .11, .09, '#c06a48', 0, 12); } else if (r.t === 'solar' || r.t === 'rooflight') {
      // (laid on the slope under it: x, y its middle; w along the ridge, l up the slope)
      const on = roofUnder(B, r); if (!on) return; const {n, Q, mid} = layOn(on, r), W = r.w, L = r.l;
      for (const c0 of mid) { const P = (h, k = 0) => [Q(c0 - W / 2 + k, -L / 2 + k, h), Q(c0 + W / 2 - k, -L / 2 + k, h), Q(c0 + W / 2 - k, L / 2 - k, h), Q(c0 - W / 2 + k, L / 2 - k, h)], lo = P(.08), hi = P(r.t === 'solar' ? .17 : .16); M.room = -1; for (let j = 0; j < 4; j++) M.face([lo[j], lo[(j + 1) % 4], hi[(j + 1) % 4], hi[j]], r.t === 'solar' ? '#14161c' : '#4b4a48'); if (r.glass && r.t === 'rooflight') { const n0 = P(.17, .07), e = hi; for (let j = 0; j < 4; j++) M.face([e[j], e[(j + 1) % 4], n0[(j + 1) % 4], n0[j]], '#4b4a48', 0, null, n); } else M.face(hi, r.t === 'solar' ? '#101a30' : '#4b4a48', r.t === 'solar' ? MAT.solar : 0, r.t === 'solar' ? [[0, 0], [W, 0], [W, L], [0, L]] : null, n); if (r.t === 'rooflight') { M.room = r.room ?? -1; M.face(P(.17, .07), '#a9c6da', r.glass ? MAT.clear : MAT.glass, [[0, -1], [1, -1], [1, 1], [0, 1]], n); M.room = -1; } }
    }
  }
  // An open porch behind a round arch in the front wall: brick piers, the arch, and the wall above
  function buildPorch(M, B, p) {
    const {x0, x1, y0, y1, top, spring, ax0, ax1} = p, c = B.brick || SKINS.brick[0], m = (ax0 + ax1) / 2, R = (ax1 - ax0) / 2, n = 18; M.room = -1; M.wall = [2, 0, -1];
    M.box(x0, y0, 0, ax0, y1, top, c, MAT.brick); M.box(ax1, y0, 0, x1, y1, top, c, MAT.brick);
    const A = (i) => { const a = PI - i / n * PI; return [m + cos(a) * R, spring + sin(a) * R]; };
    for (let i = 0; i < n; i++) { const a = A(i), b = A(i + 1); for (const [y, k] of [[y0, -1], [y1, 1]]) M.face([[a[0], y, a[1]], [b[0], y, b[1]], [b[0], y, top], [a[0], y, top]], c, MAT.brick, null, [0, k, 0]); M.face([[a[0], y0, a[1]], [b[0], y0, b[1]], [b[0], y1, b[1]], [a[0], y1, a[1]]], '#d9cbb4', 0, null, unit([m - (a[0] + b[0]) / 2, 0, spring - (a[1] + b[1]) / 2 - .01]));
      const O = (q) => [m + (q[0] - m) * (1 + .24 / R), spring + (q[1] - spring) * (1 + .24 / R)], oa = O(a), ob = O(b); M.face([[a[0], y0 - .02, a[1]], [b[0], y0 - .02, b[1]], [ob[0], y0 - .02, ob[1]], [oa[0], y0 - .02, oa[1]]], shadeOf(c, -.38), 0, null, [0, -1, 0]); M.face([[oa[0], y0 - .02, oa[1]], [ob[0], y0 - .02, ob[1]], [ob[0], y0, ob[1]], [oa[0], y0, oa[1]]], shadeOf(c, -.3)); }
    M.box(m - .09, y0 - .05, spring + R - .02, m + .09, y0, spring + R + .34, shadeOf(c, -.3)); M.wall = [0, 0, 0]; M.box(x0 + .1, y0 + .02, 0, x1, p.back, .09, '#b9b2a6', MAT.slabs); if (p.back > y1) { M.wall = [2, -1, 0]; M.box(x0, y1, 0, x0 + .24, p.back, top, c, MAT.brick); M.wall = [0, 0, 0]; }
  }

  // ---------- trees ----------
  // Those that change with the year, by the day of it: their leaves out from leaf[0] and all out by leaf[1], turning
  // over `turn`, down over `fall`; bloom: blossom from, at its best from and to, and gone; fruit: from and to
  const TREES = {
    oak: {bark: '#6b5847', leaf: [106, 134], turn: [284, 312], fall: [300, 341], green: ['#5f8a42', '#6d9749', '#527a3a'], autumn: ['#b0742f', '#97602b', '#c18b3c']},
    beech: {bark: '#8a8279', leaf: [104, 128], turn: [278, 302], fall: [298, 338], green: ['#6c9a45', '#7ba950', '#5e8a3d'], autumn: ['#c0692a', '#a9562a', '#d08a3a']},
    maple: {bark: '#76675a', leaf: [100, 124], turn: [264, 290], fall: [288, 322], green: ['#6a9746', '#5c883e', '#78a550'], autumn: ['#c73e26', '#d9622a', '#a92c26']},
    birch: {bark: '#dcd8cf', slim: .62, leaf: [93, 118], turn: [266, 288], fall: [284, 318], green: ['#86ad52', '#7aa24a', '#93b95d'], autumn: ['#e0b23a', '#d19c2e', '#ecc654']},
    cherry: {bark: '#6d4a40', low: 1, leaf: [106, 130], turn: [266, 290], fall: [286, 316], bloom: [82, 92, 108, 120], blossom: ['#f6c9d6', '#f2b3c6', '#fbe0e7'], green: ['#5f8f43', '#6d9d4c', '#548039'], autumn: ['#d8682c', '#c4482b', '#e28e38']},
    apple: {bark: '#6f5d4c', low: 1, leaf: [98, 124], turn: [280, 304], fall: [298, 330], bloom: [104, 114, 128, 138], blossom: ['#fbeef0', '#f7dbe1', '#ffffff'], fruit: [224, 292], green: ['#6b9a48', '#79a853', '#5d8a3e'], autumn: ['#cfae3c', '#b99434', '#d9bd55']},
  };
  let treeDay = '', land = null;   // (the month-day the trees are drawn for, and how far their leaves can fall)
  const dayOf = (md) => { const [m, d] = md.split('-').map(Number); return [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334][m - 1] + d; };
  // how a tree looks that day: leaves out (0 to 1), how young they are, how turned; blossom, fruit, and what's on the ground
  const treeNow = (k, md) => { const T = TREES[k], d = dayOf(md), up = ([a, b]) => clamp((d - a) / (b - a)), [f0, f1] = T.fall, B = T.bloom; return {
    out: up(T.leaf) * (1 - up(T.fall)), young: 1 - up([T.leaf[1] - 8, T.leaf[1] + 26]), turned: up(T.turn), bloom: B ? up([B[0], B[1]]) * (1 - up([B[2], B[3]])) : 0, fruit: T.fruit ? up([T.fruit[0], T.fruit[0] + 20]) * (1 - up([T.fruit[1] - 20, T.fruit[1]])) : 0,
    down: up([f0 + 4, f1 - 8]) * (1 - up([f1 + 8, f1 + 34])), petals: B ? up([B[1], B[2] + 4]) * (1 - up([B[3], B[3] + 10])) : 0}; };
  // (short, to tell when they need drawing again)
  const treeKey = (k, md) => TREES[k] ? Object.values(treeNow(k, md)).map((v) => round(v * 6)).join('') : '';
  function buildTree(M, x, y, h, k, seed, sx) {
    const T = TREES[k]; if (T) {
      const N = treeNow(k, treeDay || today()), tips = [], slim = T.slim || 1, near = (C, i) => C[floor(hash(i, 41) * C.length)];
      const go = (p, d, l, r, n, sd) => { const q = p.map((v, i) => v + d[i] * l); M.limb(p, q, r, r * .62, n < 2 && T.slim ? '#8b7f74' : T.bark); if (n < 2) tips.push([q, sd, n]); if (n > 0) for (let i = 0, m = n > 2 ? 4 : 3; i < m; i++) { const a = i / m * 6.28 + hash(sd, i) * 1.4, s = (.55 + hash(i, sd) * .35) * slim * (n > 2 && !i && !T.low ? .12 : 1); go(p.map((v, j) => lerp(v, q[j], .62 + .38 * (i + 1) / m)), unit([d[0] + cos(a) * s, d[1] + sin(a) * s, d[2] * .9]), l * (n > 2 && !i && !T.low ? .92 : .6 + hash(sd, i + 5) * .15), r * .55, n - 1, sd * 3 + i + 1); } };
      go([x, y, 0], [0, 0, 1], h * (T.low ? .32 : .38), h * .02, 3, seed);
      tips.forEach(([q, sd, n], i) => { const a = hash(i, seed), r = h * (n ? .135 : .115) * (T.low ? 1.08 : 1) * (T.slim ? .82 : 1), at = q.map((v, j) => v + (hash(i, j + 3) - .5) * h * .05);
        const full = clamp((N.out - a * .55) / .42); if (full > .04) { const t = clamp(N.turned * 1.7 - hash(i, 17) * .7), g = mixOf(near(T.green, i), '#b4cc62', N.young * .75); M.ball(...at, r * (.3 + .7 * full), mixOf(g, near(T.autumn, i + 9), t), MAT.leaves, .82, 7, .4, i + sx); }
        else if (N.bloom > a * .9) M.ball(...at, r * (.45 + .4 * N.bloom), near(T.blossom, i), MAT.leaves, .85, 7, .45, i + sx);
        if (N.fruit > a && i % 2) for (let j = 0; j < 2; j++) { const b = hash(i, j + 60) * 6.28; M.ball(at[0] + cos(b) * r * .92, at[1] + sin(b) * r * .92, at[2] - r * .3, h * .013, ['#c23a2b', '#d4573a'][j], 0, 1, 6); } });
      const lay = (n, C, w) => { for (let i = 0; i < n; i++) { const a = hash(i, 71 + seed) * 6.28, d = sqrt(hash(i, 72 + seed)) * h * .42 * slim, c = hash(i, 73) * 3, X = x + cos(a) * d, Y = y + sin(a) * d, s = w * (.7 + hash(i, 74) * .6), z = .034 + (i % 5) * .003; if (land && (X < land[0] || Y < land[1] || X > land[2] || Y > land[3])) continue; M.face([0, 1, 2, 3].map((j) => [X + cos(c + j * PI / 2) * s * (j % 2 ? .6 : 1), Y + sin(c + j * PI / 2) * s * (j % 2 ? .6 : 1), z]), near(C, i), 0, null, [0, 0, 1]); } };
      lay(round(150 * N.down), T.autumn, .07); if (T.blossom) lay(round(110 * N.petals), T.blossom, .045); return;
    }
    if (k === 'bare') { const go = (p, d, l, r, n, seed) => { const q = p.map((v, i) => v + d[i] * l); M.limb(p, q, r, r * .62, '#7d6a58'); if (n > 0) for (let i = 0, m = n > 2 ? 4 : 3; i < m; i++) { const a = i / m * 6.28 + hash(seed, i) * 1.4, s = .5 + hash(i, seed) * .3; go(p.map((v, j) => lerp(v, q[j], .62 + .38 * (i + 1) / m)), unit([d[0] + cos(a) * s, d[1] + sin(a) * s, d[2] * .9]), l * (.6 + hash(seed, i + 5) * .15), r * .55, n - 1, seed * 3 + i + 1); } }; go([x, y, 0], [0, 0, 1], h * .4, h * .02, 3, seed); return; }
      if (k === 'spiky') { for (let i = 0; i < 46; i++) { const a = i * 2.4, e = .25 + hash(i, 1) * 1.2, l = h * (.75 + hash(i, 2) * .4), d = [cos(a) * cos(e), sin(a) * cos(e), sin(e)], n = [-sin(a) * .035, cos(a) * .035, 0], m = d.map((v, j) => [x, y, .1][j] + v * l * .55), q = d.map((v, j) => [x, y, .02][j] + v * l * (j === 2 ? .88 : 1)); M.face([[x, y, .1], m.map((v, j) => v + n[j]), q, m.map((v, j) => v - n[j])], ['#6f9a4c', '#86ad5c', '#5b8542'][i % 3], 0, null, unit([-d[0] * .4, -d[1] * .4, 1])); } return; }
      if (k === 'fir') { M.tube(x, y, 0, h * .2, h * .03, h * .025, '#5b4330'); for (let i = 0; i < 4; i++) M.tube(x, y, h * (.14 + i * .2), h * (.46 + i * .18), h * (.24 - i * .045), .03, ['#3c6a4a', '#437552', '#4b805a', '#548b63'][i], MAT.leaves, 14, false); return; } M.tube(x, y, 0, h * .55, h * .026, h * .016, '#7a5c41', 0, 8); for (let i = 0; i < 6; i++) { const a = i * 2.4 + sx, q = h * .16 * (i ? 1 : 0); M.ball(x + cos(a) * q, y + sin(a) * q, h * (.6 + .07 * i), h * (.23 - .014 * i), ['#6f9e4d', '#7fae58', '#5f8d44', '#8bb863'][i % 4], MAT.leaves, .85, 10, .3, i + sx); }
  }
  // ---------- cameras ----------
  // where one is (its lens) and which way it looks, flat on the plan: at, and out (a direction)
  const CAMERAS = ['camera', 'doorbell'], lensOf = (it) => { const a = (it.r || 0) * PI / 180, b = a + (it.aim || 0) * PI / 180, k = it.post ? 0 : it.t === 'doorbell' ? .03 : .16; return {at: [it.x + sin(a) * k, it.y - cos(a) * k, (it.z || 0) + (it.z0 || (it.t === 'doorbell' ? 1.25 : 2.5))], out: [sin(b), -cos(b)], a: b}; };
  // the ground it covers: a slice of `fov` degrees, `see` metres deep, nearer parts laid over each other so they're stronger. Kept inside `box`
  function buildCover(M, it, z, box, color) {
    const L = lensOf(it), see = it.see || (it.t === 'doorbell' ? 4 : 8), f = clamp(it.fov || (it.t === 'doorbell' ? 120 : 90), 10, 170) * PI / 180, n = 18; M.room = -1; M.wall = [0, 0, 0];
    const side = (P, k, c, s) => { const out = []; P.forEach((p, i) => { const q = P[(i + 1) % P.length], a = (p[k] - c) * s, b = (q[k] - c) * s; if (a >= 0) out.push(p); if ((a > 0 && b < 0) || (a < 0 && b > 0)) { const t = a / (a - b); out.push([lerp(p[0], q[0], t), lerp(p[1], q[1], t)]); } }); return out; };
    [1, .7, .4].forEach((k, i) => { let P = [[L.at[0], L.at[1]], ...Array.from({length: n + 1}, (_, j) => { const a = L.a - PI / 2 - f / 2 + f * j / n; return [L.at[0] + cos(a) * see * k, L.at[1] + sin(a) * see * k]; })]; if (box) P = side(side(side(side(P, 0, box[0], 1), 0, box[2], -1), 1, box[1], 1), 1, box[3], -1); if (P.length > 2) M.face(P.map((p) => [...p, z + i * .004]), color, MAT.lit, null, [0, 0, 1]); });
  }
  // ---------- the garden ----------
  function buildSite(M, S) {
    const G = {lawn: ['#7fae55', 'grass', .02], gravel: ['#d3bf9c', 'gravel', .03], patio: ['#d9cdb8', 'slabs', .05], drive: ['#a5a19a', 'concrete', .025], bed: ['#6d5139', 'soil', .04], road: ['#6d7076', 'concrete', .01], pave: ['#c9c6c0', 'slabs', .04], pebbles: ['#f3f1ec', 'pebbles', .035]};
    M.room = -1; const [x0, y0, x1, y1] = S.rect; M.box(x0, y0, -.75, x1, y1, -.05, '#8a6443', MAT.soil, 't'); M.box(x0 - .02, y0 - .02, -.16, x1 + .02, y1 + .02, .0, '#79a552', MAT.grass);
    for (const a of S.areas || []) { const [c, m, z1] = G[a.t] || G.lawn, z = a.z ?? z1, P = a.poly || [[a.rect[0], a.rect[1]], [a.rect[2], a.rect[1]], [a.rect[2], a.rect[3]], [a.rect[0], a.rect[3]]]; 
      // (slab: how big one is, across and back, laid from `from`: the area's front left corner unless it says)
      const s = m === 'slabs' && a.slab, o = a.from || [min(...P.map((p) => p[0])), min(...P.map((p) => p[1]))]; M.flat(P, z, a.c || c, s ? MAT.paving : MAT[m], 1, s ? (p) => [(p[0] - o[0]) / s[0], (p[1] - o[1]) / s[1]] : null); P.forEach((p, i) => { const q = P[(i + 1) % P.length]; M.face([[...p, -.01], [...q, -.01], [...q, z], [...p, z]], shadeOf(a.c || c, -.15)); }); }
    for (const w of S.fences || []) if (w.t !== 'gate') buildFence(M, S, w);
    buildRest(M, S);
  }
  // (a gate is a part of its own: it can open)
  function buildFence(M, S, w) {
    const [x0, y0, x1, y1] = S.rect; M.room = -1; { const [ax, ay, bx, by] = w.line, L = hypot(bx - ax, by - ay), h = w.h || 1.8, c = w.c || '#c08a50', n = max(1, round(L / 1.83)), mx = (ax + bx) / 2, my = (ay + by) / 2, out = abs(ax - bx) < .1 ? (abs(mx - x0) < .4 ? [-1, 0] : abs(mx - x1) < .4 ? [1, 0] : null) : abs(ay - by) < .1 ? (abs(my - y0) < .4 ? [0, -1] : abs(my - y1) < .4 ? [0, 1] : null) : null; M.wall = out ? [3, ...out] : [0, 0, 0]; M.at(ax, ay, 0, atan2(by - ay, bx - ax) * 180 / PI, () => { if (w.t === 'wall') { M.box(0, -.11, 0, L, .11, h, c, MAT.brick); M.box(-.02, -.14, h, L + .02, .14, h + .06, shadeOf(c, -.1)); return; } if (w.t === 'mesh') { for (let i = 0; i <= n; i++) M.box(i * L / n - .04, -.04, 0, i * L / n + .04, .04, h, '#8f7a5c'); M.box(0, -.01, h - .05, L, .01, h - .02, '#8b9094'); M.box(0, -.01, h * .5, L, .01, h * .5 + .02, '#8b9094'); return; }
      // (slim posts with wires between)
      if (w.t === 'wire') { const k = max(1, round(L / 2.2)), p = w.c || '#2b2724'; for (let i = 0; i <= k; i++) M.limb([i * L / k, 0, 0], [i * L / k + (hash(i, 3) - .5) * .12, (hash(i, 5) - .5) * .1, h], .028, .024, p); for (const z of [.35, .65, .95]) M.box(0, -.004, h * z, L, .004, h * z + .008, '#83878a'); return; }
      // (black railings on a low brick wall)
      if (w.t === 'railings') { const b = w.base ?? .35, k = max(2, round(L / .13)), p = '#1c1d20'; M.box(0, -.11, 0, L, .11, b, w.c || '#a9553c', MAT.brick); M.box(0, -.14, b, L, .14, b + .05, shadeOf(w.c || '#a9553c', -.1)); for (let i = 0; i <= k; i++) M.box(i * L / k - .008, -.008, b, i * L / k + .008, .008, h, p); for (const z of [b + .14, h - .14]) M.box(0, -.014, z, L, .014, z + .03, p); return; }
      // (a boarded gate between panels: gate is where along the line it is, [from, to]; open in degrees)
      if (w.t === 'gate') {
        const [g0, g1] = w.gate || [L * .27, L * .72], P = w.post || shadeOf(c, -.1), S = [-1, 1], boards = (a, b, top) => { const k = max(1, round((b - a) / .11)); for (let i = 0; i < k; i++) M.box(a + i * (b - a) / k, -.02 - (i % 2) * .012, .05, a + (i + 1) * (b - a) / k + .004, .012, top, shadeOf(c, (hash(i, round(a * 9)) - .5) * .22)); for (const z of [.3, top / 2, top - .28]) M.box(a, .012, z, b, .06, z + .09, shadeOf(c, -.12)); M.box(a, -.04, top, b, .05, top + .03, shadeOf(c, -.15)); };
        boards(.05, g0 - .05, h); boards(g1 + .05, L - .05, h); M.at(g1 - .05, 0, 0, -(w.live !== undefined ? w.live * 75 : w.open || 0), () => { M.at(-(g1 - g0 - .1), 0, 0, 0, () => { boards(0, g1 - g0 - .1, h - .03); for (const y of [-.045, .075]) M.tube(.09, y, .98, 1.08, .035, .035, '#b9bdc1', 0, 12); }); });
        for (const [x, z] of [[0, h + .08], [g0, h + .12], [g1, h + .12], [L, h + .08]]) M.box(x - .05, -.06, 0, x + .05, .06, z, P);
        if (w.lights) for (const x of [g0, g1]) for (const s of S) { M.box(x - .06, s * .085 - .025, h - .06, x + .06, s * .085 + .025, h + .07, '#1d1e21'); M.box(x - .035, s * .112 - .004, h - .04, x + .035, s * .112 + .004, h, '#f3e6c0'); } return;
      }
      M.box(0, -.025, .16, L, .025, h, c, MAT.fence); M.box(0, -.03, 0, L, .03, .16, '#b9b5ac', MAT.concrete); M.box(0, -.05, h, L, .05, h + .035, shadeOf(c, -.15)); for (let i = 0; i <= n; i++) M.box(i * L / n - .05, -.06, 0, i * L / n + .05, .06, h + .06, w.post || '#c3bfb6', MAT.concrete); }); }
    M.wall = [0, 0, 0];
  }
  function buildRest(M, S) {
    M.wall = [0, 0, 0];
    land = S.rect; for (const [x, y, h = 4, k = 'tree'] of S.trees || []) buildTree(M, x, y, h, k, x * 7 + y, x);
    for (const b of S.hedges || []) { const [ax, ay, bx, by, h = 1.2, w = .8, hc] = b, L = hypot(bx - ax, by - ay), n = max(1, round(L / .7)); for (let i = 0; i <= n; i++) { const t = i / n; for (const k of [0, 1]) M.ball(lerp(ax, bx, t) + (hash(i, k) - .5) * .2, lerp(ay, by, t) + (hash(k, i) - .5) * .2, h * (.36 + k * .34), w * (.62 + .12 * hash(i, 5)), hc ? shadeOf(hc, [0, .12, -.14][(i + k) % 3]) : ['#5c8a45', '#6b9a50', '#4f7b3d'][(i + k) % 3], MAT.leaves, .8, 9, .35, i * 3 + k); } }
    for (const it of S.items || []) if (it.t !== 'bin' && it.t !== 'fairylights' && (!it.id || LIGHTS.includes(it.t) || CAMERAS.includes(it.t))) { land = [S.rect[0] - it.x, S.rect[1] - it.y, S.rect[2] - it.x, S.rect[3] - it.y]; M.at(it.x, it.y, it.z ?? .03, it.r || 0, () => furniture(M, it)); } land = null;   // (what can come and go is a part of its own)
  }
  // ---------- the view ----------
  const STYLE = `
    :host, .hv { display: block; position: relative; width: 100%; height: 100%; }
    .hv { overflow: hidden; border-radius: inherit; font: 500 13px/1.3 var(--hv-font, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif); color: #1d2733; -webkit-user-select: none; user-select: none; background: #dfe8ee; }
    .sky { position: absolute; inset: 0; } .sky.day { background: radial-gradient(120% 90% at 50% 25%, #f5f8fa 0, #dbe6ee 55%, #bccddb 100%); } .sky.night { background: radial-gradient(120% 90% at 50% 25%, #2b3a55 0, #172136 55%, #0c1220 100%); opacity: 0; }
    canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; touch-action: none; cursor: grab; outline: none; } canvas:active { cursor: grabbing; } canvas:focus-visible { box-shadow: inset 0 0 0 3px #3b82f6; }
    .labels { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
    .lab { position: absolute; left: 0; top: 0; white-space: nowrap; padding: 3px 9px; border-radius: 99px; background: rgba(255,255,255,.86); color: #1d2733; font-size: 12px; font-weight: 600; box-shadow: 0 1px 4px rgba(15,25,40,.18); opacity: 0; transition: opacity .2s; will-change: transform; }
    .lab.show { opacity: 1; } .lab.on::before { content: ""; display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 6px; background: var(--c, #ffc34d); box-shadow: 0 0 6px var(--c, #ffc34d); vertical-align: 0; } .lab.sel { background: #1f4f8f; color: #fff; }
    .lab.floor { background: none; box-shadow: none; font-size: 14px; font-weight: 650; }
    .night .lab { background: rgba(16,24,38,.78); color: #eef3fa; } .night .lab.floor { background: none; } .night .lab.sel { background: #3b78c9; }
    .bar { position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%); display: flex; gap: 2px; max-width: calc(100% - 24px); overflow-x: auto; scrollbar-width: none; padding: 4px; border-radius: 14px; background: rgba(255,255,255,.88); box-shadow: 0 4px 18px rgba(15,25,40,.2); box-sizing: border-box; } .bar::-webkit-scrollbar { display: none; }
    .bar button { flex: none; min-height: 40px; padding: 0 14px; border: 0; border-radius: 10px; background: none; color: inherit; font: inherit; font-weight: 600; cursor: pointer; } .bar button[aria-pressed=true] { background: #1f4f8f; color: #fff; } .bar button:focus-visible { outline: 2px solid #3b82f6; outline-offset: -2px; } @media (hover: hover) { .bar button:not([aria-pressed=true]):hover { background: rgba(31,79,143,.1); } }
    .night .bar, .night .info { background: rgba(20,29,45,.97); color: #eef3fa; } .night .bar button[aria-pressed=true] { background: #3b78c9; }
    .walls { position: absolute; right: 14px; bottom: 74px; display: flex; align-items: center; gap: 8px; min-height: 44px; padding: 0 14px 0 11px; border: 0; border-radius: 14px; background: rgba(255,255,255,.94); color: inherit; font: inherit; font-weight: 600; cursor: pointer; box-shadow: 0 4px 18px rgba(15,25,40,.2); } .walls[hidden] { display: none; } .walls svg { width: 24px; height: 24px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linejoin: round; } .walls .fill { fill: currentColor; fill-opacity: .22; } .walls:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; } .night .walls { background: rgba(20,29,45,.97); color: #eef3fa; }
    .heat { position: absolute; left: 14px; bottom: 74px; display: flex; align-items: center; gap: 7px; min-height: 44px; padding: 0 14px 0 10px; border: 0; border-radius: 14px; background: rgba(255,255,255,.94); color: inherit; font: inherit; font-weight: 600; cursor: pointer; box-shadow: 0 4px 18px rgba(15,25,40,.2); } .heat[hidden] { display: none; } .heat svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; } .heat:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; } .night .heat { background: rgba(20,29,45,.97); color: #eef3fa; }
    .warm { color: #c2470f; } .cool { color: #1668b8; } .night .warm { color: #ff9d5c; } .night .cool { color: #7cc0ff; } .lab u { display: inline-block; width: 7px; height: 7px; margin-left: 6px; border-radius: 50%; background: #2fb36a; box-shadow: 0 0 0 3px rgba(47,179,106,.28); } .lab em { font-style: normal; font-weight: 500; margin-left: 5px; opacity: .85; } .lab.sel em { color: inherit; }
    .info { position: absolute; left: 14px; top: 14px; width: 320px; max-width: calc(100% - 28px); max-height: calc(100% - 146px); overflow: hidden auto; overscroll-behavior: contain; box-sizing: border-box; padding: 12px 14px; border-radius: 14px; background: rgba(255,255,255,.98); box-shadow: 0 4px 18px rgba(15,25,40,.2); opacity: 0; visibility: hidden; transform: translateY(-6px); transition: opacity .2s, transform .2s, visibility .2s; }
    .info.show { opacity: 1; visibility: visible; transform: none; } .info h3 { margin: 0; font-size: 16px; font-weight: 650; padding-right: 34px; } .info small { opacity: .75; font-size: 12px; } .info .x { position: absolute; right: 4px; top: 4px; width: 40px; height: 40px; border: 0; background: none; color: inherit; font: 400 20px/1 system-ui; cursor: pointer; border-radius: 10px; }
    .info ul { list-style: none; margin: 6px 0 0; padding: 0; } .info li { display: flex; gap: 9px; align-items: center; min-height: 28px; } .info li.can { min-height: 44px; } .info li i { flex: none; width: 9px; height: 9px; border-radius: 50%; background: #aeb8c2; } .info li.on i { background: var(--c, #ffc34d); box-shadow: 0 0 6px var(--c, #ffc34d); } .info li span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .sw { flex: none; position: relative; width: 52px; height: 44px; margin-right: -4px; border: 0; background: none; cursor: pointer; } .sw::before { content: ""; position: absolute; left: 4px; top: 10px; width: 44px; height: 24px; border-radius: 12px; background: #b3bcc6; transition: background .15s; } .sw::after { content: ""; position: absolute; left: 7px; top: 13px; width: 18px; height: 18px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.35); transition: transform .15s; } .sw[aria-checked=true]::before { background: #1f6fd0; } .sw[aria-checked=true]::after { transform: translateX(20px); }
    .info .all { display: flex; align-items: center; justify-content: space-between; min-height: 24px; } .info li.dim { min-height: 34px; margin: -4px 0 4px 18px; } .info input[type=range] { flex: 1; min-width: 0; height: 34px; margin: 0; accent-color: #1f6fd0; cursor: pointer; touch-action: pan-y; }
    .cl { margin-top: 10px; padding-top: 10px; border-top: 1px solid rgba(120,135,150,.28); } .cl:first-of-type.solo { border: 0; padding: 0; margin-top: 4px; } .cl header { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; font-weight: 600; } .cl header small { text-align: right; font-weight: 500; }
    .set { display: flex; align-items: center; justify-content: space-between; margin: 8px 0 2px; } .set output { font-size: 26px; font-weight: 600; font-variant-numeric: tabular-nums; } .set button { width: 48px; height: 48px; border: 0; border-radius: 50%; background: rgba(120,135,150,.18); color: inherit; font: 400 26px/1 system-ui; cursor: pointer; } .set button:disabled { opacity: .35; cursor: default; }
    .modes { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; } .modes button { flex: 1 0 auto; min-height: 40px; padding: 0 12px; border: 0; border-radius: 10px; background: rgba(120,135,150,.16); color: inherit; font: inherit; font-weight: 600; cursor: pointer; } .modes button[aria-pressed=true] { background: #1f4f8f; color: #fff; } .night .modes button[aria-pressed=true] { background: #3b78c9; }
    .more { display: flex; align-items: center; justify-content: space-between; width: 100%; min-height: 44px; margin-top: 12px; padding: 0 10px 0 14px; border: 0; border-radius: 10px; background: rgba(31,111,208,.13); color: inherit; font: inherit; font-weight: 600; cursor: pointer; } .more svg { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; } .night .more { background: rgba(90,150,230,.25); }
    .mk { position: absolute; left: 0; top: 0; width: 44px; height: 44px; margin: -22px 0 0 -22px; display: none; place-items: center; padding: 0; border: 0; background: none; cursor: pointer; pointer-events: auto; } .mk.show { display: grid; } .mk span { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; background: #f59e0b; color: #1d1300; box-shadow: 0 0 0 4px rgba(245,158,11,.35), 0 2px 8px rgba(15,25,40,.35); } .mk.ring span { background: #c62828; color: #fff; box-shadow: 0 0 0 5px rgba(198,40,40,.35), 0 2px 8px rgba(15,25,40,.35); } .mk svg { width: 19px; height: 19px; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linejoin: round; stroke-linecap: round; } .mk:focus-visible span { outline: 2px solid #3b82f6; outline-offset: 3px; }
    .part.rows > button:first-child { border-top: 0; }
    .ap { position: absolute; left: 0; top: 0; height: 44px; display: none; align-items: center; padding: 0; border: 0; background: none; font: inherit; cursor: pointer; pointer-events: auto; } .ap.show { display: flex; } .ap span { display: flex; align-items: center; gap: 4px; height: 26px; min-width: 26px; box-sizing: border-box; justify-content: center; padding: 0 4px; border-radius: 13px; background: #1f6fd0; color: #fff; box-shadow: 0 0 0 2px rgba(255,255,255,.85), 0 2px 8px rgba(15,25,40,.35); } .ap b { padding-right: 5px; font-size: 12px; font-weight: 650; white-space: nowrap; font-variant-numeric: tabular-nums; } .ap .done { background: #1c8a4c; } .ap .bad { background: #c62828; } .ap svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linejoin: round; stroke-linecap: round; } .ap:focus-visible span { outline: 2px solid #3b82f6; outline-offset: 3px; }
    .shade { position: absolute; inset: 0; background: #000; opacity: 0; pointer-events: none; transition: opacity 1.2s; } .shade.on { opacity: .8; pointer-events: auto; }
    .tablet .info.eye { width: min(680px, calc(100% - 28px)); } .tablet .info.eye h3 { font-size: 20px; }
    .flow { display: block; width: 100%; max-width: 340px; margin: 12px auto 2px; padding-top: 12px; border-top: 1px solid rgba(120,135,150,.28); } .flow text { fill: currentColor; font-size: 12px; font-weight: 650; font-variant-numeric: tabular-nums; } .flow .nm { font-weight: 500; opacity: .8; } .flow .go { stroke-width: 5; stroke-dasharray: 0 14; animation: hv-flow 1s linear infinite; } .flow.still .go { animation: none; } @keyframes hv-flow { from { stroke-dashoffset: 14; } to { stroke-dashoffset: 0; } }
    .feed { position: relative; margin: 8px 0 4px; border-radius: 10px; overflow: hidden; background: #11161d; aspect-ratio: 16 / 9; display: grid; place-items: center; color: #cfd8e2; font-size: 12px; text-align: center; } .feed img { display: block; width: 100%; height: 100%; object-fit: contain; } .feed p { margin: 0; padding: 12px; }
    .alerts { position: absolute; right: 14px; top: 14px; max-width: calc(100% - 28px); min-height: 44px; padding: 0 16px; border: 0; border-radius: 14px; background: #ffe3b0; color: #5b3a00; font: inherit; font-weight: 650; cursor: pointer; box-shadow: 0 4px 18px rgba(15,25,40,.2); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .alerts.bad { background: #c62828; color: #fff; } .alerts[hidden] { display: none; } .alerts:focus-visible { outline: 2px solid #3b82f6; outline-offset: 2px; }
    .narrow.told .alerts { display: none; }
    .rows { margin: 6px 0 0; } .rows > div, .rows > button { display: flex; width: 100%; box-sizing: border-box; align-items: center; justify-content: space-between; gap: 10px; min-height: 34px; padding: 0; border: 0; background: none; color: inherit; font: inherit; text-align: left; } .rows > button { min-height: 44px; cursor: pointer; border-top: 1px solid rgba(120,135,150,.22); } .rows b { font-weight: 650; font-variant-numeric: tabular-nums; text-align: right; } .rows .bad { color: #c62828; } .night .rows .bad { color: #ff8f85; } .rows small { display: block; }
    .part { margin-top: 10px; padding-top: 8px; border-top: 1px solid rgba(120,135,150,.28); } .part .modes { margin-top: 4px; } .part input[type=range] { width: 100%; } .part .hd { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 28px; } .part .hd span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
    .info li.cols { gap: 0; margin: -6px 0 4px 8px; } .cols button { flex: 1 1 0; min-width: 0; max-width: 44px; height: 44px; display: grid; place-items: center; padding: 0; border: 0; background: none; cursor: pointer; } .cols button::before { content: ""; display: block; width: 24px; height: 24px; border-radius: 50%; background: var(--s); box-shadow: inset 0 0 0 1px rgba(60,75,90,.35); }
    .picks { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; } .picks label { flex: 1 1 88px; font-size: 12px; } .picks select { display: block; width: 100%; min-height: 38px; margin-top: 2px; border: 1px solid rgba(120,135,150,.45); border-radius: 9px; background: transparent; color: inherit; font: inherit; } .night .picks option { background: #141d2d; }
    .info button:focus-visible, .info input:focus-visible { outline: 2px solid #3b82f6; outline-offset: 1px; } .info .oops { margin: 10px 0 0; padding: 8px 10px; border-radius: 9px; background: #fde8e6; color: #8f1d14; font-size: 12px; } .info .oops:empty { display: none; }
    .msg { position: absolute; inset: 0; display: grid; place-items: center; text-align: center; padding: 24px; } .msg[hidden] { display: none; } .plain .bar, .plain button { display: none !important; } .broken canvas, .broken .labels, .broken .bar, .broken button, .broken .info { visibility: hidden; }
    .sky.grey { background: linear-gradient(#a9b4be, #c3cad0 60%, #b3bbc2); opacity: 0; }
    .wx { position: absolute; inset: 0; overflow: hidden; pointer-events: none; opacity: 0; visibility: hidden; transition: opacity .6s, visibility 0s .6s; } .wx.on { opacity: 1; visibility: visible; transition: opacity .8s; } .wx i { position: absolute; bottom: 0; animation: hv-fall linear infinite; will-change: transform; } .wx:not(.on) i, .wx:not(.on) b { animation-play-state: paused; } .wx i.snow { animation: hv-fall linear infinite, hv-sway ease-in-out infinite alternate; } .night .wx { filter: brightness(.72); }
    .wx.fog { background: linear-gradient(rgba(214,220,226,.3), rgba(222,227,231,.5)); } .wx b { position: absolute; inset: 0; background: #eef3ff; opacity: 0; animation: hv-bolt 17s linear infinite; }
    @keyframes hv-fall { to { transform: translate3d(var(--x), var(--y), 0); } } @keyframes hv-sway { from { translate: -14px 0; } to { translate: 14px 0; } } @keyframes hv-bolt { 0%, 91% { opacity: 0; } 92% { opacity: .34; } 94% { opacity: .04; } 95.5% { opacity: .2; } 99%, 100% { opacity: 0; } }
    .now { position: absolute; left: 20px; top: 14px; display: grid; gap: 1px; pointer-events: none; font-size: 15px; font-weight: 600; text-shadow: 0 0 10px rgba(240,245,249,.9), 0 0 3px rgba(240,245,249,.9); transition: opacity .2s; } .now[hidden] { display: none; } .now b { font-size: 46px; font-weight: 600; line-height: 1.05; letter-spacing: -.02em; font-variant-numeric: tabular-nums; margin-left: -2px; } .now .w { display: flex; align-items: center; gap: 6px; margin-top: 2px; } .now svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
    .night .now { color: #eef3fa; text-shadow: 0 0 10px rgba(12,20,34,.85), 0 0 3px rgba(12,20,34,.8); } .told .now { opacity: 0; } .narrow .now { left: 16px; top: 12px; font-size: 14px; } .narrow .now b { font-size: 36px; } .narrow .now:not([hidden]) ~ .alerts { max-width: 46%; } .plain .now, .plain .wx, .broken .now, .broken .wx { display: none; }
    @media (prefers-reduced-motion: reduce) { .wx i, .wx i.snow, .wx b { animation: none; } .lab, .info, .sw::before, .sw::after { transition: none; } }`;
  // How the walls stand on an open floor: [inside, outside nearest you, outside behind], in metres
  const WALLS = {cut: ['Walls cut away', [1.15, .32, 2.35], '<path class="fill" d="M3 7l9-4v10l-9 4z"/><path d="M3 17l9 4 9-4M12 13l9 4v-3"/>'], up: ['Walls up', [5, 5, 5], '<path class="fill" d="M3 7l9 4 9-4v10l-9 4-9-4z"/><path d="M3 7l9-4 9 4M12 11v10"/>'], down: ['Walls down', [.12, .12, .12], '<path class="fill" d="M12 11l9 4-9 4-9-4z"/><path d="M3 15v2l9 4 9-4v-2"/>']};
  const FOV = 30 * PI / 180, STRIDE = 16;

  class HouseView {
    constructor(box, opt = {}) {
      this.box = box; this.opt = opt; const root = this.root = box.shadowRoot || box.attachShadow({mode: 'open'});
      root.innerHTML = `<style>${STYLE}</style><div class="hv"><div class="sky day"></div><div class="sky grey"></div><div class="sky night"></div><canvas tabindex="0" role="img"></canvas><div class="wx" aria-hidden="true"></div><div class="labels"></div><div class="now" hidden></div><div class="info" aria-live="polite"></div><div class="bar" role="group" aria-label="View"></div><button class="heat energy" type="button" hidden></button><button class="alerts" type="button" hidden></button><button class="walls" type="button" hidden></button><div class="shade"></div><div class="msg" hidden></div></div>`;
      const q = (s) => root.querySelector(s); this.el = q('.hv'); this.el.classList.toggle('plain', !!opt.plain); this.cv = q('canvas'); this.labs = q('.labels'); this.info = q('.info'); this.bar = q('.bar'); this.msg = q('.msg'); this.wbtn = q('.walls'); this.ebtn = q('.energy'); this.ebtn.onclick = () => this.beside('energy'); this.abtn = q('.alerts'); this.abtn.onclick = () => { const A = this.alerts, one = A.length && A[0].cam && (A.length === 1 || A[0].bad); this.beside(one ? 'cam:' + A[0].cam : 'alerts'); }; this.cams = {}; this.covers = []; this.things = {}; this.links = []; this.alerts = []; this.energy = null; this.moving = new Map(); this.climate = {}; this.pages = {}; this.can = false; this.pend = {}; this.wait = {}; this.oops = '';
      this.info.addEventListener('click', (e) => { const b = e.target.closest('[data-a]'); if (b) this.press(b.dataset); });
      this.info.addEventListener('input', (e) => { if (e.target.dataset.dim) { this.holding = true; const s = this.info.querySelector(`[data-pct="${e.target.dataset.dim}"]`); if (s) s.textContent = e.target.value + '%'; } else if (e.target.dataset.rng) { this.holding = true; const s = this.info.querySelector(`[data-pct="${e.target.dataset.id}"]`); if (s) s.textContent = e.target.value + '%'; } });
      this.info.addEventListener('change', (e) => { const id = e.target.dataset.dim, v = Number(e.target.value); if (e.target.dataset.rng) { this.holding = false; this.slid(e.target.dataset, v); return; } if (e.target.dataset.set) { this.chosen(e.target.dataset, e.target.value); return; } if (!id) return; this.holding = false; this.expect(id, {on: true, pct: v}); this.ask('light', 'turn_on', {entity_id: id, brightness_pct: v}); });
      this.wbtn.onclick = () => this.setWalls({cut: 'up', up: 'down', down: 'cut'}[this.walls]);
      let w = null; try { w = localStorage.getItem('house-view-walls'); } catch (e) { /* not kept */ } this.walls = WALLS[w] ? w : WALLS[opt.walls] ? opt.walls : 'cut'; this.wall = WALLS[this.walls][1].map((v) => ({v, t: v})); this.dark = q('.sky.night');
      this.view = 'house'; this.sel = null; this.lights = {}; this.night = {v: 0, t: 0}; this.grey = {v: 0, t: 0}; this.snow = {v: 0, t: 0}; this.falls = ''; this.sun = {az: 215, el: 48}; this.mode = 'day'; this.facing = 0;
      this.cam = {yaw: -.6, pitch: .5, dist: 40, x: 0, y: 0, z: 2}; this.to = {...this.cam}; this.zoom = 1; this.pan = [0, 0]; this.spin = [0, 0]; this.scale = 1; this.slow = 0; this.groups = []; this.apart = {v: 0, t: 0};
      const still = matchMedia('(prefers-reduced-motion: reduce)'); this.simple = !!opt.simple; this.still = this.simple || still.matches; this.onStill = () => { this.still = this.simple || still.matches; };   // (simple: for slower devices, so things change at once too)
      still.addEventListener?.('change', this.onStill); this.mq = still; this.onSeen = () => { if (!document.hidden) { this.drawn = ''; this.wake(); } }; document.addEventListener('visibilitychange', this.onSeen);
      this.cv.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.gl = null; this.groups = []; this.gonePicture(); }); this.cv.addEventListener('webglcontextrestored', () => { if (this.gone) return; clearTimeout(this.lostT); this.setup(); this.build(); this.goal(); for (const g of this.groups) { g.show.v = g.show.t; g.open.v = g.open.t; } this.draw(); this.drawn = ''; this.wake(); });   // (what's drawn just as they come back can be lost: so again)
     
      this.hands(); this.ro = new ResizeObserver(() => this.size()); this.ro.observe(this.el); this.setup(); this.size();
    }
    destroy() { this.gone = true; clearTimeout(this.nowT); this.setTablet(null); clearTimeout(this.lostT); clearTimeout(this.leftT); clearTimeout(this.botT); clearTimeout(this.turnT); cancelAnimationFrame(this.raf); this.ro.disconnect(); this.mq.removeEventListener?.('change', this.onStill); document.removeEventListener('visibilitychange', this.onSeen); this.gl?.getExtension('WEBGL_lose_context')?.loseContext(); this.gl = null; }
    // The device took its graphics back (phones do, with another app open): if they aren't given again soon
    // after it's looked at, whoever made this picture makes a new one (opt.onlost)
    gonePicture() { clearTimeout(this.lostT); this.lostT = setTimeout(() => { if (this.gone || this.gl) return; if (document.hidden) { this.gonePicture(); return; } if (this.opt.onlost) this.opt.onlost(); else this.say('The 3D picture stopped. Open this page again to bring it back.'); }, 1500); }
    // The house can't be drawn: say so, rather than an empty picture
    broke(e) { console.error('House View', e); this.failed = true; this.groups = []; this.el.classList.add('broken'); this.say('This house couldn’t be drawn.'); this.opt.onbroke?.(e); }
    // The walls up, cut away (so you can see in) or down: kept in this browser
    setWalls(w) { if (!WALLS[w]) return; this.walls = w; try { localStorage.setItem('house-view-walls', w); } catch (e) { /* not kept */ } WALLS[w][1].forEach((v, i) => { this.wall[i].v = min(this.wall[i].v, 2.7); this.wall[i].t = v; }); this.buttons(); this.aim(); this.wake(); }
    say(text) { this.msg.textContent = text || ''; this.msg.hidden = !text; }

    // ---------- WebGL ----------
    setup() {
      const gl = this.gl = this.cv.getContext('webgl2', {alpha: true, antialias: true, premultipliedAlpha: true, powerPreference: 'low-power'});
      if (!gl) { this.say('This browser can’t show 3D (it needs WebGL 2).'); return; }
      const make = (vs, fs) => { const p = gl.createProgram(); for (const [t, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const sh = gl.createShader(t); gl.shaderSource(sh, s); gl.compileShader(sh); if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(sh)); gl.attachShader(p, sh); } gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw Error(gl.getProgramInfoLog(p)); const u = {}; for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) { const a = gl.getActiveUniform(p, i); u[a.name.replace('[0]', '')] = gl.getUniformLocation(p, a.name); } return {p, u}; };
      try { this.main = make(VS, this.simple ? FS.replace('es\n', 'es\n    #define SIMPLE\n') : FS); this.dep = make(VS_SH, FS_SH); this.solid = this.simple ? make(VS.replace('es\n', 'es\n    #define SOLID\n'), FS.replace('es\n', 'es\n    #define SIMPLE\n    #define SOLID\n')) : null; } catch (e) { console.error('House View', e); this.gl = null; this.say('This device’s graphics couldn’t draw the house.'); return; }
      // (drawn by the processor, as on a small computer with no graphics driver: with fewer dots from the start)
      const who = gl.getExtension('WEBGL_debug_renderer_info'); if (this.simple && who && /swiftshader|llvmpipe|softpipe|software/i.test(gl.getParameter(who.UNMASKED_RENDERER_WEBGL))) this.scale = .5;
      this.drawn = ''; this.say(''); const n = this.shSize = min(this.simple ? 1024 : 2048, gl.getParameter(gl.MAX_TEXTURE_SIZE)), t = this.shTex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, n, n);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      this.shFb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, this.shFb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, t, 0); gl.drawBuffers([gl.NONE]); gl.readBuffer(gl.NONE); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      this.white = this.picture(new Uint8Array([255]), 1, 1); this.shKey = '';
    }
    picture(data, w, h) { const gl = this.gl, t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, data); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return t; }

    // ---------- the house ----------
    setHouse(house) { if (this.failed) this.say(''); this.failed = false; this.el.classList.remove('broken'); try { this.putHouse(house); } catch (e) { this.broke(e); } }
    /* Decorations: 'season' up at their time of year (the usual), 'on' always, 'off' never */
    // Windows you can see in through (and so all of each floor drawn, behind them), or that only reflect
    setGlass(on) { on = !!on && !this.simple; if (on === !!this.glass) return; this.glass = on; if (this.house) this.setHouse(JSON.parse(this.raw)); }
    setDecor(mode) { this.decor = mode || 'season'; const s = `${this.decor}/${today()}`; if (s === this.dressed || !this.house) return; const was = JSON.stringify(this.ups); this.dress(JSON.parse(this.raw)); if (JSON.stringify(this.ups) !== was) this.setHouse(JSON.parse(this.raw)); }
    // (the trees as on another day: 'MM-DD', or '' for today)
    treesOn(day) { if ((this.opt.on || '') === (day || '')) return; this.opt.on = day || ''; if (this.house) this.setHouse(JSON.parse(this.raw)); }
    dress(H) {
      const mode = this.opt.decor || this.decor || 'season', day = today(); this.dressed = `${this.decor || 'season'}/${day}`; this.ups = []; treeDay = this.opt.on || day; this.ups.push([...((H.site || {}).trees || []).map((t) => t[3]), ...((H.site || {}).items || []).filter((i) => i.t === 'tree').map((i) => i.kind || 'oak')].map((k) => treeKey(k, treeDay)).join()); const see = (o, s, k) => { o[k] = !isUp(o, s, mode, day); this.ups.push(o[k]); };
      for (const B of [H, ...(H.outbuildings || [])]) for (const F of B.floors || []) { for (const o of F.openings || []) if (o.wreath) see(o, 'christmas', 'bare'); for (const it of F.items || []) if (DECOR[it.t] || it.season || it.when) see(it, DECOR[it.t], 'away'); }
      for (const it of (H.site || {}).items || []) { if (DECOR[it.t] || it.season || it.when) see(it, DECOR[it.t], 'away'); if (it.t === 'fairylights') it.runs = fairyRuns(it, H); }
    }
    // the colour a decoration's lights throw: its bulbs', together
    tint(it) { const C = (it.t === 'pumpkin' ? ['#ff9a3c'] : it.colors && it.colors.length ? it.colors : BULBS).map(hex); return [0, 1, 2].map((k) => round(255 * C.reduce((t, c) => t + c[k], 0) / C.length)); }
    // four places along a string of lights, for the light it throws; and its lowest, where it's tapped
    along(it) { const R = it.runs || [], T = R.reduce((t, p) => t + runLen(p), 0), out = [.12, .37, .62, .87].map((k) => { let s = k * T; for (const P of R) { const l = runLen(P); if (s <= l) { const p = runAt(P, s); return [p[0], p[1] - .35, p[2]]; } s -= l; } return [it.x, it.y, 1]; }), low = R.flat().reduce((a, p) => !a || p[2] < a[2] ? p : a, null) || [it.x, it.y, 1]; out.low = [low[0], low[1], clamp(low[2], .9, 2)]; return out; }
    putHouse(house) {
      Mesh.coarse = this.simple;
      this.raw = JSON.stringify(house); this.house = JSON.parse(this.raw); const H = this.house; this.rooms = []; this.floors = [];
      // (a wall light put on the outside of a wall as if it were an indoor one: it goes with the wall)
      for (const B of [H, ...(H.outbuildings || [])]) for (const F of B.floors || []) for (const it of F.items || []) if ((it.t === 'walllight' || CAMERAS.includes(it.t)) && !it.out && !F.rooms.some((r) => inside(it.x, it.y, r.poly))) { it.out = 1; delete it.ext; delete it.cut; }
      if (this.glass) for (const B of [H, ...(H.outbuildings || [])]) for (const F of B.floors || []) F.glass = true;
      this.dress(H); const take = (B, out) => { for (const F of B.floors || []) { this.floors.push({F, B, out, i: this.floors.length}); for (const r of F.rooms) { r.i = this.rooms.length < MAXR ? this.rooms.length : -1; r.mid = middle(r.poly); r.area = abs(area2(r.poly)) / 2; r.lamps = (r.lamps || [r.mid]).map((p) => [p[0], p[1], p[2] ?? min((F.height || 2.5) - .32, F.attic ? 1.75 : 9)]); r.F = F; if (r.i >= 0) this.rooms.push(r); } } };
      take(H, false); for (const o of H.outbuildings || []) { o.brick = o.brick || H.brick; take(o, true); }
      // (an outside light with an id is much like a room: it has lights, a glow and a panel)
      const lamps = (list, F) => { for (const it of list || []) { delete it.light; if (it.id && !it.away && LIGHTS.includes(it.t) && (this.rooms.length < MAXR || this.rooms.some((q) => q.out && q.id === it.id))) {
        const a = (it.r || 0) * PI / 180, c = cos(a), s = sin(a), z0 = F.id ? 0 : it.z ?? 0, at = it.t === 'fairylights' ? this.along(it) : shineAt(it).map(([x, y, z]) => [it.x + x * c - y * s, it.y + x * s + y * c, z + z0]), p = it.t === 'fairylights' ? at.low : at[at.length >> 1]; const with_ = this.rooms.find((q) => q.out && q.id === it.id); it.light = with_ ? with_.i : this.rooms.length;   // (lights with one id are on one switch: one light, in several places)
        (with_ ? with_.also : this.rooms).push({also: [], id: it.id, name: it.name || it.id, i: it.light, out: true, n: ['lantern', 'walllight', 'pendant'].includes(it.t) ? [s, -c] : [0, 0], F, deco: !!DECOR[it.t], tint: DECOR[it.t] && this.tint(it), inn: F.id && !it.out ? (F.rooms.find((q) => inside(it.x, it.y, q.poly)) || {id: 0}).id : undefined, at: [p[0], p[1], p[2] + (F.z || 0)], glows: at.map((q) => [q[0], q[1], q[2] + (F.z || 0)]), mid: [p[0], p[1]], area: .4, poly: [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([x, y]) => [it.x + x * .9, it.y + y * .9]), lamps: [p]});
      } } };
      for (const f of this.floors) lamps((f.F.items || []).filter((it) => it.out || DECOR[it.t]), f.F); lamps((H.site || {}).items, {z: 0});
      this.moving = new Map(); this.link(true); this.rove(true); this.now = this.rooms.map(() => [1, .8, .5, 0]); if (!this.views().some(([k]) => k === this.view)) this.view = 'house'; if (this.sel && !this.rooms.some((r) => r.id === this.sel)) this.sel = null;
      this.cv.setAttribute('aria-label', `${H.name || 'House'} in 3D. Drag to turn it, pinch or scroll to zoom, tap a room to go to it.`);
      this.build(); this.buttons(); this.names(); this.goal(true); this.tell(); this.wake();
    }
    views() { const L = this.floors || []; return [['house', 'House'], ...(L.length > 1 ? [['all', 'All floors']] : []), ...L.map((f) => [f.F.id, f.F.name || f.F.id])]; }
    build() {
      const gl = this.gl; if (!gl || !this.house) return; for (const g of this.groups) { gl.deleteBuffer(g.buf); gl.deleteVertexArray(g.vao); if (g.ao) gl.deleteTexture(g.ao); } for (const b of this.bots || []) { this.scrap(b); b.r = null; b.at = null; }
      const H = this.house, G = this.groups = [], rid = (id) => (this.rooms.find((r) => r.id === id) || {i: -1}).i; this.shKey = ''; this.wins = this.lamps().filter((r) => !this.floors.some((f) => f.F === r.F)).flatMap((r) => r.glows.map(([x, y, z]) => ({x, y, z, a: 2.6 / Math.sqrt(r.glows.length), room: r.i, f: null})));
      if (H.site) {
        const M = new Mesh(); buildSite(M, H.site); G.push(this.group('site', M, {z: -.07}));
        // (what comes and goes or moves: a car or a cable by its id, a bin, a gate)
        for (const it of H.site.items || []) if (!it.away && (it.t === 'bin' || it.t === 'fairylights' || it.id && !LIGHTS.includes(it.t) && !CAMERAS.includes(it.t))) G.push(this.thing(it));
        for (const w of H.site.fences || []) if (w.t === 'gate') G.push(this.thing(w));
      }
      for (const c of this.covers || []) for (const g of [c.hot, c.cold]) { gl.deleteBuffer(g.buf); gl.deleteVertexArray(g.vao); }
      this.covers = this.camList().map((c) => { const inn = c.f && !c.it.out, R = inn && c.f.F.rooms.find((r) => inside(c.it.x, c.it.y, r.poly)), X = R && R.poly.map((p) => p[0]), Y = R && R.poly.map((p) => p[1]), box = R ? [min(...X), min(...Y), max(...X), max(...Y)] : (H.site || {}).rect, make = (col) => { const M = new Mesh(); buildCover(M, c.it, inn ? .05 : .075, box, col); return this.group('cover', M, {z: inn ? c.f.F.z || 0 : 0}); }; return {...c, inn, hot: make('#ff6a13'), cold: make('#3f97ff'), v: 0, t: 0}; });
      for (const f of this.floors) {
        G.push(this.floorOf(f)); const B = f.B, R = (B.roofs || []).filter((r) => r.over === f.F.id); if (R.length) { const q = new Mesh(); for (const r of R) buildRoof(q, B, {...r, glass: f.F.glass, room: r.room ? rid(r.room) : -1}); G.push(this.group('roof', q, {f})); }
      }
    }
    // a part of the picture, handed to the graphics chip
    group(kind, M, x) {
      this.meshes = (this.meshes || 0) + 1;
      const gl = this.gl, v = M.v, b = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]; for (let i = 0; i < v.length; i += STRIDE) for (let k = 0; k < 3; k++) { const q = v[i + k]; if (q < b[k]) b[k] = q; if (q > b[k + 3]) b[k + 3] = q; }
      if (kind === 'floor') b[2] = max(b[2], -.2);   // (not the depth of a stairwell)
      const vao = gl.createVertexArray(), buf = gl.createBuffer(); gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, v, gl.STATIC_DRAW); let at = 0; [3, 3, 3, 2, 2, 3].forEach((n, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, STRIDE * 4, at * 4); at += n; }); gl.bindVertexArray(null);
      M.done(); return {kind, vao, buf, n: v.length / STRIDE, box: b, z: 0, show: {v: 1, t: 1}, open: {v: 0, t: 0}, off: [0, 0, 0], ...x};
    }
    thing(it) { const q = new Mesh(), a = (it.r || 0) * PI / 180; if (it.line) buildFence(q, this.house.site, it); else q.at(it.x, it.y, it.z ?? .03, it.r || 0, () => furniture(q, it)); return this.group('thing', q, {z: -.07, it, go: it.t === 'car' || it.t === 'motorbike' ? [sin(a), -cos(a)] : [0, 0]}); }
    floorOf(f) {
      const {F, B} = f, M = new Mesh(), out = buildFloor(M, F, B, f.i), base = F.z || 0; this.wins = this.wins.filter((w) => w.f !== f); for (const w of out.wins) this.wins.push({...w, z: w.z + base, f});
      for (const r of this.lamps()) if (r.F === F && r.inn === undefined) for (const [x, y, z] of r.glows) this.wins.push({x: x + r.n[0] * .12, y: y + r.n[1] * .12, z, a: 2.6 / Math.sqrt(r.glows.length), room: r.i, f});
      return this.group('floor', M, {f, z: base, shell: M.shell, clear: out.clear && !this.simple, ...this.dark2(F, out, M)});
    }
    // One part drawn again, in its place: something in it moved
    again(old, now) { const gl = this.gl; now.show = old.show; now.open = old.open; now.off = old.off; now.seen = old.seen; now.alpha = old.alpha; this.groups[this.groups.indexOf(old)] = now; gl.deleteBuffer(old.buf); gl.deleteVertexArray(old.vao); if (old.ao) gl.deleteTexture(old.ao); }
    // The soft shade on a floor: a small picture of where walls and furniture stand, blurred
    dark2(F, out, M) {
      const K = 14, P = F.rooms.flatMap((r) => r.poly), x0 = min(...P.map((p) => p[0])) - .3, y0 = min(...P.map((p) => p[1])) - .3, V = M.v, w = max(...P.map((p) => p[0])) + .3 - x0, h = max(...P.map((p) => p[1])) + .3 - y0, W = round(w * K), H = round(h * K); let a = new Float32Array(W * H);
      const dab = (x, y, v) => { const i = floor((x - x0) * K), j = floor((y - y0) * K); if (i >= 0 && j >= 0 && i < W && j < H) a[j * W + i] = max(a[j * W + i], v); };
      for (const q of out.list) { if (q.open) continue; for (let s = 0; s <= q.L; s += .04) { const x = q.a[0] + q.u[0] * s, y = q.a[1] + q.u[1] * s; if (out.open.some((o) => o.z0 < .1 && hypot(o.p[0] - x, o.p[1] - y) < o.w / 2)) continue; for (let t = -q.t / 2; t <= q.t / 2; t += .04) dab(x - q.u[1] * t, y + q.u[0] * t, 1); } }
      for (let i = M.shell * STRIDE; i < V.length; i += STRIDE * 3) { const j = i + STRIDE, k = j + STRIDE, lo = min(V[i + 2], V[j + 2], V[k + 2]), hi = max(V[i + 2], V[j + 2], V[k + 2]); if (lo > .8 || hi < .06 || V[i + 11] === MAT.lamp) continue; const p = [[V[i], V[i + 1]], [V[j], V[j + 1]], [V[k], V[k + 1]]], v = lo > .45 ? .55 : .9, [A, B, C] = p, d = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1]); if (abs(d) < 1e-5) continue;
        for (let x = min(A[0], B[0], C[0]); x <= max(A[0], B[0], C[0]) + .02; x += .05) for (let y = min(A[1], B[1], C[1]); y <= max(A[1], B[1], C[1]) + .02; y += .05) { const s = ((B[1] - C[1]) * (x - C[0]) + (C[0] - B[0]) * (y - C[1])) / d, t = ((C[1] - A[1]) * (x - C[0]) + (A[0] - C[0]) * (y - C[1])) / d; if (s > -.02 && t > -.02 && s + t < 1.02) dab(x, y, v); } }
      const blur = (r, sx) => { const b = new Float32Array(W * H); const n = sx ? W : H, step = sx ? 1 : W, rows = sx ? H : W, next = sx ? W : 1; for (let q = 0; q < rows; q++) { const o = q * next, at = (i) => a[o + (i < 0 ? 0 : i >= n ? n - 1 : i) * step]; let t = 0; for (let k = -r; k <= r; k++) t += at(k); for (let i = 0; i < n; i++) { b[o + i * step] = t / (2 * r + 1); t += at(i + r + 1) - at(i - r); } } a = b; };   // (a running total along each line)
      for (const r of [3, 2, 2]) { blur(r, 1); blur(r, 0); } const d = new Uint8Array(W * H); for (let i = 0; i < d.length; i++) d[i] = 255 * (1 - .62 * smooth(clamp(a[i] * 1.15))); return {ao: this.picture(d, W, H), aoBox: [x0, y0, w, h]};
    }

    // ---------- lights, and the time of day ----------
    // rooms: {room id: {level 0..1, rgb [r, g, b] 0..255, lights: [{name, on, rgb}]}}
    // the dashboards rooms open: {room id: path}, and whether a tap goes straight there
    setPages(pages, straight) { this.pages = pages || {}; this.straight = !!straight; this.tell(); }
    // which cars are home (HouseView.whatsHome): one that isn't known is drawn, and a cable goes with its car
    setHere(here) { const was = JSON.stringify(this.here || {}); this.here = {...this.here, ...here}; if (JSON.stringify(this.here) === was) return; for (const g of this.groups) if (g.kind === 'thing') g.show.t = this.shows(g.it); this.wake(); }
    // (lights along the roof are with the whole house: with a floor open there's nothing for them to be on)
    shows(it) { return this.view === 'all' || !this.isHere(it) || it.t === 'fairylights' && this.view !== 'house' ? 0 : 1; }
    isHere(it) { const H = this.here || {}; return H[it.id] !== false && !(it.car && H[it.car] === false); }
    // the thermostats (HouseView.placeClimate), and whether things can be turned on and off from here
    setClimate(places, can) { this.climate = places || {}; this.can = !!can && !!this.opt.control; this.names(); this.tell(); }
    deg(v) { return (round(v * 10) / 10).toFixed(v % 1 ? 1 : 0) + '°'; }
    tone(c) { return !c || c.missing || c.mode === 'off' ? '' : c.action === 'heating' || c.action === 'preheating' ? 'warm' : c.action === 'cooling' ? 'cool' : ''; }
    setLights(rooms) { this.lights = rooms || {}; this.names(); this.tell(); this.wake(); }
    // mode: 'sun' (as it is outside), 'day' or 'evening'; az, el: where the sun is; facing: what the front of the house looks at, in degrees from north
    setSun({mode = 'day', az, el, facing} = {}) { this.mode = mode; if (facing !== undefined && facing !== null) this.facing = +facing || 0; const real = mode === 'sun' && isFinite(el) && el !== null; const e = real ? +el : mode === 'evening' ? -10 : 48; this.sun = {el: e, az: real ? +az : this.facing - 38}; this.night.t = 1 - smooth(clamp((e + 7) / 13)); this.sunSeen = true; this.link(false); this.wake(); }
    sunNow() {
      const n = this.night.v, up = max(this.sun.el, 0), day = n < .5, a = (day ? this.sun.az - this.facing : -35) * PI / 180, e = (day ? max(up, 9) : 52) * PI / 180, dir = unit([-sin(a) * cos(e), -cos(a) * cos(e), sin(e)]), low = 1 - smooth(clamp((up - 4) / 26));
      // (from the front, looking at the house, az = facing is behind you; clockwise from above is to your left)
      const mix3 = (p, q, t) => p.map((v, i) => lerp(v, q[i], t)), k = abs(n - .5) * 2;
      const g = this.grey.v, dull = (c, by) => c.map((v) => v * (1 - by * g));   // (under cloud: less sun, softer shadows, and a flatter light from all round)
      return {dir, col: dull(day ? mix3([1.62, 1.5, 1.3], [1.6, .98, .54], low).map((v) => v * k) : [.2, .27, .46].map((v) => v * k), day ? .74 : .5), sky: mix3(mix3(mix3([.5, .56, .65], [.44, .43, .52], low), [.6, .63, .67], g), [.085, .115, .2], n), ground: mix3([.33, .31, .28], [.03, .036, .06], n)};
    }

    // ---------- where to look ----------
    show(view, room = null, quick = false) { const was = this.view; this.view = this.views().some(([k]) => k === view) ? view : 'house'; this.sel = room; this.zoom = 1; this.pan = [0, 0]; this.spin = [0, 0]; if (was !== this.view) { this.to.yaw = this.turnTo(this.base().yaw); this.to.pitch = this.base().pitch; } this.goal(quick); this.buttons(); this.names(); this.tell(); this.opt.onview?.(this.view, room); this.falling(); this.wake(); }
    base() { const f = this.floors.find((q) => q.F.id === this.view); return this.view === 'house' ? {yaw: -.62, pitch: .42} : this.view === 'all' ? {yaw: -.2, pitch: 1.02} : {yaw: (f && f.F.look !== undefined ? f.F.look * PI / 180 : -.42), pitch: .93}; }
    turnTo(y) { const t = 2 * PI; return y + round((this.cam.yaw - y) / t) * t; }
    axes(c) { const f = [-sin(c.yaw) * cos(c.pitch), cos(c.yaw) * cos(c.pitch), -sin(c.pitch)], r = [cos(c.yaw), sin(c.yaw), 0]; return {f, r, u: cross(r, f)}; }
    // Which parts show, open and lifted off, for this view; and the camera to see them
    goal(quick) {
      const v = this.view, cur = this.floors.find((q) => q.F.id === v), all = v === 'all';
      for (const g of this.groups) { const f = g.f; let show = 1, open = 0; if (g.kind === 'site') show = all ? 0 : 1; else if (g.kind === 'thing') show = this.shows(g.it); else if (all) { show = g.kind === 'floor' ? 1 : 0; open = 1; } else if (cur && f.B === cur.B) { if (g.kind === 'floor') { show = f.i <= cur.i ? 1 : 0; open = f === cur ? 1 : 0; } else show = f.i < cur.i ? 1 : 0; } g.show.t = show; g.open.t = open; if (quick) { g.show.v = show; g.open.v = open; } }
      this.apart.t = all ? 1 : 0; if (quick) this.apart.v = this.apart.t; if (quick) { this.to.yaw = this.base().yaw; this.to.pitch = this.base().pitch; this.night.v = this.night.t; }
      this.aim(); if (quick) this.cam = {...this.to};
    }
    // a building beside the one looked at goes while the camera's in it, or right up against it: there'd be nothing else to see
    standBack() {
      if (this.view === 'all' || this.floors.length < 2) return; const c = this.to, A = this.axes(c), eye = ['x', 'y', 'z'].map((k, i) => c[k] - A.f[i] * c.dist), cur = (this.floors.find((q) => q.F.id === this.view) || this.floors[0]).B, near = new Map();
      for (const g of this.groups) if (g.f && g.f.B !== cur) { const d = hypot(...eye.map((v, i) => { const z = i === 2 ? g.z : 0; return max(g.box[i] + z - v, 0, v - g.box[i + 3] - z); })); near.set(g.f.B, min(near.get(g.f.B) ?? 99, d)); }
      for (const g of this.groups) if (near.has(g.f && g.f.B)) g.show.t = near.get(g.f.B) < (g.show.t ? .8 : 1.4) ? 0 : 1;
    }
    // the corners of what should fit in the picture
    subject() {
      const r = this.sel && this.rooms.find((q) => q.id === this.sel), out = [], box = (b, z) => { for (const x of [b[0], b[3]]) for (const y of [b[1], b[4]]) for (const q of [b[2], b[5]]) out.push([x, y, q + z]); };
      if (r && r.out) { const all = [r, ...r.also], here = all.filter((q) => q.F.id === this.view || !q.F.id && this.floors[0] && this.view === this.floors[0].F.id); for (const q of here.length ? here : all.slice(0, 1)) box([q.at[0] - .9, q.at[1] - .9, max(0, q.at[2] - 1.9), q.at[0] + .9, q.at[1] + .9, q.at[2] + .5], 0); return out; } if (r) { const X = r.poly.map((p) => p[0]), Y = r.poly.map((p) => p[1]); box([min(...X) - .5, min(...Y) - .5, 0, max(...X) + .5, max(...Y) + .5, 1.2], r.F.z || 0); return out; }
      for (const g of this.groups) { if (this.view === 'house' ? g.f && !g.f.out : g.kind === 'floor' && g.f.F.id === this.view) { const b = g.box.slice(); if (this.view !== 'house') b[5] = this.walls === 'up' ? 2.5 : 1.2; box(b, g.z); } } return out;
    }
    // every floor side by side, in as many rows as fill the picture best: where each one's middle goes, as seen
    cells(at) {
      const L = this.groups.filter((g) => g.kind === 'floor'), ar = this.W / max(1, this.H - 90), sizes = (c) => { const A = this.axes(c); return L.map((g) => { const x = g.box[3] - g.box[0], y = g.box[4] - g.box[1]; return [x * abs(A.r[0]) + y * abs(A.r[1]) + 1.2, x * abs(A.u[0]) + y * abs(A.u[1]) + 2.6]; }); };
      const lay = (S, c) => { const rows = []; for (let i = 0; i < L.length; i += c) rows.push(S.slice(i, i + c)); const hs = rows.map((r) => max(...r.map((s) => s[1]))), ws = rows.map((r) => r.reduce((t, s) => t + s[0], 0)), h = hs.reduce((a, b) => a + b, 0), w = max(...ws), spots = []; let y = h / 2; rows.forEach((r, i) => { let x = -ws[i] / 2; for (const s of r) { spots.push([x + s[0] / 2, y - hs[i] / 2, hs[i]]); x += s[0]; } y -= hs[i]; }); return {w, h, spots}; };
      const S = sizes({...this.base(), dist: 1}); let best = null, n = 1; for (let c = 1; c <= L.length; c++) { const q = lay(S, c), k = min(ar / q.w, 1 / q.h); if (!best || k > best.k * 1.02) { best = {...q, k}; n = c; } } return {...best, L, spots: at ? lay(sizes(at), n).spots : best.spots};
    }
    aim() {
      if (!this.groups.length || !this.W) return; const t = this.to, ar = this.W / this.H, foot = this.opt.plain ? .02 : (this.W < 600 ? 128 : 74) / this.H, T = tan(FOV / 2);
      // (on a phone the panel takes the top of the picture: the room goes under it)
      const head = this.sel && this.W < 600 ? min(this.info.offsetHeight + 14, this.H * .56) / this.H : 0, free = max(.2, 1 - foot - head);
      if (this.view === 'all' && !this.sel) { const q = this.cells(), h = q.h / 2, w = q.w / 2; t.x = 0; t.y = 0; t.z = 0; t.dist = max(h / (T * (1 - foot)), w / (T * ar)) * 1.07 / this.zoom; const A = this.axes(t), k = t.dist * T * foot; for (const i of [0, 1, 2]) t['xyz'[i]] -= A.u[i] * k; }
      else {
        const P = this.subject(); if (!P.length) return; const A = this.axes(t); let c = [0, 1, 2].map((i) => (min(...P.map((p) => p[i])) + max(...P.map((p) => p[i]))) / 2), d = 30; if (this.sel && this.view === 'all') { const g = this.groups.find((q) => q.kind === 'floor' && q.f.F.rooms.some((r) => r.id === this.sel)); if (g) c = c; }
        for (let n = 0; n < 14; n++) { let l = 1e9, r = -1e9, lo = 1e9, hi = -1e9; for (const p of P) { const v = [p[0] - c[0], p[1] - c[1], p[2] - c[2]], z = d + dot(v, A.f), x = dot(v, A.r) / z, y = dot(v, A.u) / z; l = min(l, x); r = max(r, x); lo = min(lo, y); hi = max(hi, y); } const mx = (l + r) / 2, my = (lo + hi) / 2; for (const i of [0, 1, 2]) c[i] += (A.r[i] * mx + A.u[i] * my) * d; d *= max((r - l) / 2 / (T * ar * .93), (hi - lo) / 2 / (T * free * .9)); }
        d = max(d, this.sel ? 7 : 5); const k = d * T * (foot - head); t.x = c[0] - A.u[0] * k; t.y = c[1] - A.u[1] * k; t.z = c[2] - A.u[2] * k; t.dist = d / this.zoom;
      }
      const A = this.axes(t); for (const i of [0, 1, 2]) t['xyz'[i]] += A.r[i] * this.pan[0] + A.u[i] * this.pan[1];
    }

    // ---------- drawing ----------
    size() { const r = this.el.getBoundingClientRect(); if (!r.width || !r.height) return; const first = !this.W; this.W = r.width; this.H = r.height; this.el.classList.toggle('narrow', this.W < 600); this.nowWas = null; this.sayNow(); this.fitCanvas(); if (this.house) this.goal(first); this.draw(); this.wake(); }
    fitCanvas() { const k = min(devicePixelRatio || 1, this.simple ? 1 : 2) * (this.sharp ? 1 : this.scale), w = max(1, round(this.W * k)), h = max(1, round(this.H * k)); if (this.cv.width !== w || this.cv.height !== h) { this.cv.width = w; this.cv.height = h; this.drawn = ''; } }   // (a canvas given a size is empty: it's always drawn again)
    gap() { return this.simple ? 90 : 40; }   // (between pictures while it turns by itself, in ms)
    wake(last = 0) { if (!this.raf && !this.gone && !this.failed) { this.last = last; this.raf = requestAnimationFrame((t) => this.frame(t)); } }
    frame(t) { try { this.tick(t); } catch (e) { cancelAnimationFrame(this.raf); this.raf = 0; this.broke(e); } }
    tick(now) {
      this.raf = 0; if (this.gone || !this.gl || !this.house || !this.W) return; if (this.turning) this.turnOn(now); const real = this.last ? now - this.last : 16, dt = min(real, 200) / 1000; this.last = now; let busy = false;
      const ease = (o, k) => { const d = o.t - o.v; if (abs(d) < .002 || this.still) { if (d) busy = busy || !this.still; o.v = o.t; } else { o.v += d * (1 - Math.exp(-dt * k)); busy = true; } };
      this.standBack(); for (const g of this.groups) { ease(g.show, g.kind === 'thing' ? 2.2 : 6); ease(g.open, 6); } ease(this.apart, 5); for (const q of this.wall) ease(q, 6); ease(this.night, 4); ease(this.grey, 2); ease(this.snow, 1.2);
      this.rooms.forEach((r, i) => { const L = this.lights[r.id], own = !!(L && L.lights && L.lights.length); let a = L ? clamp(L.level) : 0; if (r.deco && !own) a = this.night.t > .5 ? .9 : 0; const c = this.now[i], rgb = (r.tint || L && L.level && L.rgb || [255, 200, 130]).map((v) => pow22(v / 255)), k = this.still ? 1 : 1 - Math.exp(-dt * 7); if (a > 0 || c[3] > .003) for (let j = 0; j < 3; j++) { const t = a > 0 ? rgb[j] : c[j], d = t - c[j]; if (abs(d) > .003) busy = true; c[j] += c[3] < .01 ? d : d * k; } const d = a - c[3]; if (abs(d) > .003) { c[3] += d * k; busy = true; } else c[3] = a; });
      if (!this.held && hypot(...this.spin) > .02) { this.to.yaw += this.spin[0] * dt; this.to.pitch = clamp(this.to.pitch + this.spin[1] * dt, .08, 1.5); const f = Math.exp(-dt * 4.2); this.spin = this.spin.map((v) => v * f); this.aim(); busy = true; } else if (!this.held) this.spin = [0, 0];
      const k = this.still ? 1 : 1 - Math.exp(-dt * (this.held ? 26 : 6.5)); for (const q of ['x', 'y', 'z', 'yaw', 'pitch', 'dist']) { const d = this.to[q] - this.cam[q]; if (abs(d) > (q === 'yaw' || q === 'pitch' ? .0004 : .003)) { this.cam[q] += d * k; busy = true; } else this.cam[q] = this.to[q]; }
      for (const c of this.covers) { c.t = this.camSeen(c) && (this.camOn(c.it.id) || this.heating === 'cam:' + c.it.id) ? 1 : 0; ease(c, 5); }
      if (this.moveParts(dt)) busy = true;
      const pulse = !this.still && this.sel && now - (this.selAt || now) < 1600; if (pulse) busy = true; this.pulse = pulse ? .5 + .5 * sin((now - this.selAt) / 210) : .4;
      if (this.last && this.going && (busy || this.turning)) { this.slow += min(real, 1000) - (busy ? 0 : this.gap()); const avg = this.slow / ++this.frames, least = this.simple ? .35 : .5; if (avg > 30 && this.frames >= (avg > 90 ? 3 : 25)) { if (this.scale > least) { this.scale = max(least, this.scale * max(.5, sqrt(26 / avg))); this.fitCanvas(); } this.slow = this.frames = 0; } else if (this.frames > 60) this.slow = this.frames = 0; } else this.slow = this.frames = 0; this.going = busy || this.turning;
      // (a slower device draws smaller while it moves, and sharp again once it's still)
      const sharp = !busy && !this.held && !this.turning && this.scale < 1; if (sharp !== !!this.sharp) { this.sharp = sharp; this.fitCanvas(); }
      const bots = this.roam(now); if (bots) { const q = real > 220 && real < 1500 && !busy && !this.held && !this.turning; this.lags = q ? (this.lags || 0) + 1 : 0; if (this.lags > 12) this.lag = true; }   // (a device that can't keep up: they stand still)
      this.draw(); if (busy || this.held) this.raf = requestAnimationFrame((t) => this.frame(t)); else if (this.turning) { clearTimeout(this.turnT); this.turnT = setTimeout(() => this.wake(this.last), this.gap()); } else if (bots) { clearTimeout(this.botT); const q = this.el.getBoundingClientRect(); this.botT = setTimeout(() => this.wake(this.last), q.bottom < 0 || q.top > innerHeight ? 2000 : 66); }   // (turning by itself: slow enough for fewer pictures)
    }
    // where each part is just now
    place() {
      const c = this.cam, A = this.axes(c), ap = smooth(this.apart.v); let q = null; if (ap > 0) { q = this.cells(c); q.L.forEach((g, n) => { const [X, Y] = q.spots[n], m = [(g.box[0] + g.box[3]) / 2, (g.box[1] + g.box[4]) / 2, .6]; g.cell = [0, 1, 2].map((i) => A.r[i] * X + A.u[i] * Y - m[i]); }); }
      for (const g of this.groups) { const s = g.show.v, lift = s < 1 ? (1 - s) * (1 - s) * 5 : 0; g.off = [0, 0, g.z + lift]; if (ap > 0) { if (g.cell && g.kind === 'floor') g.off = g.off.map((v, i) => lerp(v, g.cell[i], ap)); } g.seen = s > .02; g.alpha = clamp(s * 1.25 - .12); if (s > .99) g.alpha = 1; if (g.kind === 'thing') { g.off = [g.go[0] * (1 - s) * 5, g.go[1] * (1 - s) * 5, g.z]; g.alpha = s > .99 ? 1 : clamp(s * 1.7 - .05); } if (!g.f && ap > 0) { g.alpha *= clamp(1 - ap * 3); g.seen = g.seen && g.alpha > .02; } }
    }
    draw() {
      const gl = this.gl; if (!gl || !this.groups.length || !this.W) return; this.place(); const c = this.cam, A = this.axes(c), eye = [0, 1, 2].map((i) => [c.x, c.y, c.z][i] - A.f[i] * c.dist), S = this.sunNow(), apart = this.apart.v > .01;
      const far = c.dist + 120, VP = this.VP = mul(persp(FOV, this.W / this.H, max(.3, c.dist * .06), far), look(eye, A.f, [0, 0, 1])); this.eye = eye; const cam = unit([sin(c.yaw), -cos(c.yaw), 0]), G = this.groups.filter((g) => g.seen);
      // the shadows: one picture of everything, or a tile each while the floors are apart
      const F = apart ? G.filter((g) => g.kind === 'floor') : null, side = apart ? Math.ceil(sqrt(F.length)) : 1, step = this.simple ? round(this.to.yaw / .8) * 4 : round(c.yaw / .2), key = [apart, this.meshes, step, this.wall.map((q) => q.v.toFixed(2)), S.dir.map((v) => v.toFixed(2)), ...G.map((g) => [g.kind, g.show.v.toFixed(2), g.open.v.toFixed(2)].join())].join('|');
      // (nothing in the picture has changed since it was last drawn, e.g. it's only a power reading: it's left as it is)
      const sig = [this.cv.width, this.cv.height, key, ...[c.yaw, c.pitch, c.x, c.y, c.z, c.dist, this.apart.v, this.night.v, this.grey.v, this.snow.v, this.pulse || 0].map((v) => v.toFixed(3)), ...S.col.map((v) => v.toFixed(2)), this.sel, ...this.covers.map((q) => q.v.toFixed(2) + this.camOn(q.it.id)), ...(this.bots || []).map((b) => b.at && this.machineFloor(b.m) ? b.at.map((v) => v.toFixed(3)).join() + b.dir.toFixed(2) : ''), ...G.map((g) => g.alpha.toFixed(2)), ...this.now.map((q) => q.map((v) => v.toFixed(2)).join())].join('|'); if (sig === this.drawn && key === this.shKey) { this.moveNames(); return; } this.drawn = sig;
      const cen = this.house.site || !this.groups[0] ? this.middle() : this.middle(), sunView = (at, r) => mul(ortho(r, r * 2.2), look(at, S.dir.map((v) => -v), abs(S.dir[2]) > .95 ? [0, 1, 0] : [0, 0, 1]));
      const whole = sunView(cen.at, cen.r); for (const g of G) { if (apart && g.kind === 'floor') { const n = F.indexOf(g), b = g.box, m = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, 1]; g.light = sunView(m.map((v, i) => v + g.off[i]), hypot(b[3] - b[0], b[4] - b[1]) / 2 + 1); g.tile = [(n % side) / side, floor(n / side) / side, 1 / side]; } else { g.light = whole; g.tile = [0, 0, 1]; } }
      const H = this.wall.map((q) => q.v), open = (u, g, cm, sun) => { const [a, b, c] = sun ? [min(H[0], 1.15), min(H[1], .32), min(H[2], 1.25)] : H; gl.uniform1f(u.uHigh, c); gl.uniform3fv(u.uOff, g.off); gl.uniform2f(u.uCam, cm[0], cm[1]); gl.uniform1f(u.uOpen, g.open.v); gl.uniform1f(u.uIn, g.under ? (g.clear ? 0 : 1) : g.open.v); gl.uniform1f(u.uInner, g.under ? 1.15 : a); gl.uniform1f(u.uLow, b); };
      gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE);
      // (a covered floor's inside walls are kept low: they'd come up into the stairs above)
      for (const g of G) g.under = g.kind === 'floor' && g.open.v < .01 && !this.bare(g);
      const count = (g) => g.under && !g.clear ? g.shell : g.n;   // (all of a floor that can be seen into through a window)
      if (key !== this.shKey) { this.shKey = key; gl.bindFramebuffer(gl.FRAMEBUFFER, this.shFb); gl.viewport(0, 0, this.shSize, this.shSize); gl.clear(gl.DEPTH_BUFFER_BIT); gl.useProgram(this.dep.p); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.6, 3); const q = step * .2, cm = [sin(q), -cos(q)]; for (const g of apart ? F : G) { if (g.alpha < .5) continue; const n = this.shSize; gl.viewport(g.tile[0] * n, g.tile[1] * n, g.tile[2] * n, g.tile[2] * n); open(this.dep.u, g, cm, true);   // (walls you look past are lower for the sun, so the rooms stay bright)
        gl.uniformMatrix4fv(this.dep.u.uLight, false, g.light); gl.bindVertexArray(g.vao); gl.drawArrays(gl.TRIANGLES, 0, count(g)); } gl.disable(gl.POLYGON_OFFSET_FILL); gl.bindFramebuffer(gl.FRAMEBUFFER, null); }
      const n = this.night.v; gl.viewport(0, 0, this.cv.width, this.cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      const all = (P) => { const u = P.u; gl.useProgram(P.p);
        gl.uniformMatrix4fv(u.uVP, false, VP); gl.uniform3fv(u.uSun, S.dir); gl.uniform3fv(u.uSunCol, S.col); gl.uniform3fv(u.uSky, S.sky); gl.uniform3fv(u.uGround, S.ground); gl.uniform3fv(u.uEye, eye); gl.uniform1f(u.uNight, n); gl.uniform1f(u.uSnow, this.snow.v); gl.uniform1f(u.uShOn, 1); gl.uniform1f(u.uPulse, this.pulse || 0);
        const sel = this.sel ? (this.rooms.find((r) => r.id === this.sel) || {i: -9}).i : -9; gl.uniform1f(u.uSel, sel); const col = new Float32Array(MAXR * 4), lamp = new Float32Array(MAXR * 4); this.rooms.forEach((r, i) => { col.set(this.now[i], i * 4); const L = r.lamps, z = L.reduce((t, p) => t + p[2], 0) / L.length; lamp.set([L.reduce((t, p) => t + p[0], 0) / L.length, L.reduce((t, p) => t + p[1], 0) / L.length, z, clamp(sqrt(r.area) * .95, 1.3, 4.5)], i * 4); }); gl.uniform4fv(u.uRoom, col); gl.uniform4fv(u.uLamp, lamp);
        const W = apart ? [] : this.wins.filter((w) => this.now[w.room] && this.now[w.room][3] > .02 && G.some((g) => w.f ? g.f === w.f && g.kind === 'floor' : g.kind === 'site')).sort((p, q) => q.a * this.now[q.room][3] - p.a * this.now[p.room][3]).slice(0, MAXW), win = new Float32Array(MAXW * 4), wr = new Float32Array(MAXW).fill(-1); W.forEach((w, i) => { win.set([w.x, w.y, w.z, w.a], i * 4); wr[i] = w.room; }); gl.uniform4fv(u.uWin, win); gl.uniform1fv(u.uWinR, wr);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.shTex); gl.uniform1i(u.uShadow, 0); gl.uniform1i(u.uAo, 1); }; let P = this.solid; if (P) all(P); all(this.main); P = this.main;
      gl.activeTexture(gl.TEXTURE1);
      const main = this.main, bots = this.drawBots(); for (const g of [...(this.solid ? G.slice().sort((p, q) => (p.kind === 'site') - (q.kind === 'site')) : G), ...bots]) { const q = this.solid && g.open.v < .01 && g.alpha === 1 ? this.solid : main; if (q !== P) { P = q; gl.useProgram(P.p); } const u = P.u; gl.bindTexture(gl.TEXTURE_2D, g.ao || this.white); gl.uniform4fv(u.uAoBox, g.aoBox || [0, 0, 1, 1]); open(u, g, cam); gl.uniform1f(u.uOpenF, g.open.v); gl.uniform1f(u.uAlpha, g.alpha); gl.uniformMatrix4fv(u.uLight, false, g.light); gl.uniform4f(u.uTile, ...g.tile, 0); gl.bindVertexArray(g.vao); gl.drawArrays(gl.TRIANGLES, 0, count(g)); }
      // (the ground a camera covers, seen through: over everything else that's on the ground)
      const C = this.covers.filter((q) => q.v > .02); if (C.length) { const u = main.u; gl.useProgram(main.p); gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.CONSTANT_ALPHA, gl.ONE_MINUS_CONSTANT_ALPHA, gl.ZERO, gl.ONE); gl.depthMask(false); for (const q of C) { const on = this.camOn(q.it.id), g = on ? q.hot : q.cold, F = q.inn && this.groups.find((p) => p.kind === 'floor' && p.f === q.f); g.off = F ? F.off : [0, 0, 0]; g.open.v = 0; gl.blendColor(0, 0, 0, (on ? .34 : .22) * q.v); gl.bindTexture(gl.TEXTURE_2D, this.white); gl.uniform4fv(u.uAoBox, [0, 0, 1, 1]); open(u, g, cam); gl.uniform1f(u.uOpenF, 0); gl.uniform1f(u.uAlpha, 1); gl.uniformMatrix4fv(u.uLight, false, whole); gl.uniform4f(u.uTile, 0, 0, 1, 0); gl.bindVertexArray(g.vao); gl.drawArrays(gl.TRIANGLES, 0, g.n); } gl.depthMask(true); gl.disable(gl.BLEND); }
      gl.bindVertexArray(null); if (this.greyWas !== this.grey.v) { this.greyWas = this.grey.v; this.root.querySelector('.sky.grey').style.opacity = min(1, this.grey.v * 1.1); } if (this.darkWas !== n) { this.darkWas = n; this.dark.style.opacity = n; this.el.classList.toggle('night', n > .5); } this.moveNames();
    }
    // (is the floor open to the sky, so what's in it shows? its roof is off, or the floor above)
    bare(g) { const top = this.groups.filter((q) => q !== g && q.f && q.f.B === g.f.B && (q.kind === 'roof' ? q.f === g.f : q.f.i === g.f.i + 1)); return !top.length || top.some((q) => q.show.v < .99); }
    middle() { if (this.mid) return this.mid; const b = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9]; for (const g of this.groups) if (g.f) for (let k = 0; k < 3; k++) { b[k] = min(b[k], g.box[k]); b[k + 3] = max(b[k + 3], g.box[k + 3]); } for (const it of (this.house.site || {}).items || []) { b[0] = min(b[0], it.x - 1); b[1] = min(b[1], it.y - 1); b[3] = max(b[3], it.x + 1); b[4] = max(b[4], it.y + 1); } return {at: [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, 2], r: hypot(b[3] - b[0], b[4] - b[1]) / 2 + 2.5}; }

    // ---------- names, buttons, the panel ----------
    project(p) { const m = this.VP, w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15]; return [(m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) / w * .5 * this.W + this.W / 2, this.H / 2 - (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) / w * .5 * this.H, w]; }
    names() {
      if (!this.house) return; if (!this.tags || this.tagsOf !== this.house) { this.tagsOf = this.house; this.labs.textContent = ''; this.marks = this.appMarks = null; const el = (cls, text) => { const d = document.createElement('div'); d.className = 'lab ' + cls; d.textContent = text; this.labs.append(d); return d; }; this.tags = [...this.floors.map((f) => ({f, floor: true, el: el('floor', f.F.name || f.F.id)})), ...this.rooms.filter((r) => !r.inn).map((r) => ({r, f: this.floors.find((q) => q.F === r.F), el: el('', r.name || r.id)}))].map((t) => ({...t, w: t.el.offsetWidth || 70, h: t.el.offsetHeight || 22})); }
      for (const t of this.tags) if (t.r) { const L = this.lights[t.r.id], on = L && L.level > 0; if (t.on !== on) { t.on = on; t.el.classList.toggle('on', !!on); t.w = t.el.offsetWidth || t.w; } if (on) t.el.style.setProperty('--c', css(L.rgb)); t.el.classList.toggle('sel', this.sel === t.r.id); const c = (this.climate[t.r.id] || [])[0], s = this.reading(t.r.id), g = (c && !c.missing && c.now !== null ? `<em class="${this.tone(c)}">${this.deg(c.now)}</em>` : s.temp !== null ? `<em>${this.deg(s.temp)}</em>` : '') + (s.busy ? '<u title="Someone’s there"></u>' : ''); if ((t.temp || '') !== g) { t.temp = g; t.el.innerHTML = esc(t.r.name || t.r.id) + g; t.w = t.el.offsetWidth || t.w; } }
    }
    moveNames() {
      this.moveMarks(); const apps = this.moveMachines(); if (!this.tags) return; const all = this.view === 'all', done = this.nowBox && !this.sel && !this.heating ? [this.nowBox, ...apps] : apps, hit = (b) => done.some((q) => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]);
      const L = this.tags.map((t) => { if (t.r && t.r.out) { const p = [t.r, ...t.r.also].reduce((q, m) => q || this.shines(m), null); return {t, ok: !!p, p: p && [p[0], p[1] - 26], k: 800}; } const g = this.groups.find((q) => q.kind === 'floor' && q.f === t.f); let ok = g && g.seen && g.open.v > .6 && g.show.v > .8 && (t.floor ? all : !all || this.W > 600 || t.on), p = null; if (ok) { if (t.floor) { const b = g.box, A = this.axes(this.cam), m = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, 0].map((v, i) => v + g.off[i]), h = ((b[3] - b[0]) * abs(A.u[0]) + (b[4] - b[1]) * abs(A.u[1])) / 2 + .7; p = this.project(m.map((v, i) => v - A.u[i] * h)); } else p = this.project([t.r.mid[0] + g.off[0], t.r.mid[1] + g.off[1], .5 + g.off[2]]); } return {t, ok, p, k: t.floor ? 1e3 : (this.sel === t.r.id ? 900 : 0) + t.r.area + (t.on ? 5 : 0)}; }).sort((a, b) => b.k - a.k);
      for (const {t, ok, p} of L) { let show = ok; if (ok) { const x = p[0] - t.w / 2, y = p[1] - t.h / 2, b = [x - 3, y - 2, x + t.w + 3, y + t.h + 2]; if (hit(b) || p[1] < 4 || p[1] > this.H - (this.opt.plain ? 12 : 70) || x < 165 && p[1] > this.H - 72 - 54 * !this.ebtn.hidden || p[1] > this.H - 124 && x + t.w > this.W - 175 && !this.wbtn.hidden && !this.opt.plain) show = false; else { done.push(b); t.el.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`; } } if (t.shown !== show) { t.shown = show; t.el.classList.toggle('show', !!show); } }
    }
    buttons() { this.ebtn.hidden = !this.energy || this.packs().length > 0; const V = this.views(); if (this.bar.childElementCount !== V.length || this.barOf !== this.house) { this.barOf = this.house; this.bar.textContent = ''; for (const [k, n] of V) { const b = document.createElement('button'); b.type = 'button'; b.dataset.k = k; b.textContent = n; b.onclick = () => this.show(k); this.bar.append(b); } } for (const b of this.bar.children) { const on = b.dataset.k === this.view; b.setAttribute('aria-pressed', on); if (on) { const l = b.offsetLeft - (this.bar.clientWidth - b.offsetWidth) / 2; this.bar.scrollTo?.({left: l, behavior: this.still ? 'auto' : 'smooth'}); } } this.bar.hidden = V.length < 2;
      const w = WALLS[this.walls]; this.wbtn.hidden = this.view === 'house'; if (this.wbtnOf !== w) { this.wbtnOf = w; this.wbtn.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${w[2]}</svg><span>${w[0]}</span>`; this.wbtn.title = 'Walls up, down or cut away (W)'; } }
    // What's been asked for shows at once, until Home Assistant says so too (or for 6 s at most)
    expect(id, what) { clearTimeout((this.pend[id] || {}).timer); this.oops = ''; this.pend[id] = {...what, timer: setTimeout(() => { delete this.pend[id]; this.tell(); }, 6000)}; this.tell(); }
    ask(domain, service, data) {
      let p; try { p = Promise.resolve(this.opt.control(domain, service, data)); } catch (e) { p = Promise.reject(e); }
      p.catch((e) => { for (const id of [].concat(data.entity_id)) { clearTimeout((this.pend[id] || {}).timer); delete this.pend[id]; } this.oops = 'That didn’t work: ' + ((e && e.message) || 'no answer from Home Assistant'); this.tell(); });
    }
    onoff(ids, on) { const by = {}; for (const id of ids) { this.expect(id, {on}); (by[id.split('.')[0]] = by[id.split('.')[0]] || []).push(id); } for (const [d, l] of Object.entries(by)) this.ask(d, on ? 'turn_on' : 'turn_off', {entity_id: l}); }
    press({a, id, v}) {
      if (a === 'close') { this.heating = false; this.oops = ''; if (this.sel) this.pick(null); else this.tell(); return; } if (a === 'page') { this.opt.open?.(this.pages[this.sel]); return; } if (this.pressMore({a, id, v})) return; if (!this.can) return;
      if (a === 'light') this.onoff([id], v === '1');
      else if (a === 'all') this.onoff(this.lightsOf(this.rooms.find((q) => q.id === this.sel) || {}).filter((l) => !l.missing).map((l) => l.id), v === '1');
      else {
        const c = Object.values(this.climate).flat().find((q) => q.id === id); if (!c) return; const p = this.pend[id] || {};
        if (a === 'mode') { this.expect(id, {...p, mode: v}); this.ask('climate', 'set_hvac_mode', {entity_id: id, hvac_mode: v}); return; }
        // (a few taps are one change: it's sent when they stop)
        const one = c.t !== null, go = (x) => clamp(Number((round((x + Number(v) * c.step) / c.step) * c.step).toFixed(2)), c.min, c.max), q = one ? {t: go(p.t ?? c.t)} : {lo: go(p.lo ?? c.lo), hi: go(p.hi ?? c.hi)};
        this.expect(id, {...p, ...q}); clearTimeout(this.wait[id]); this.wait[id] = setTimeout(() => this.ask('climate', 'set_temperature', {entity_id: id, ...(one ? {temperature: q.t} : {target_temp_low: q.lo, target_temp_high: q.hi})}), 700);
      }
    }
    // a light or thermostat as it is, or as it's just been asked to be
    seen(o) { const p = this.pend[o.id]; if (!p) return o; const {timer, ...q} = p; if (Object.keys(q).every((k) => k === 'pct' ? abs(o.pct - q.pct) <= 1 : o[k] === q[k])) { clearTimeout(timer); delete this.pend[o.id]; return o; } return {...o, ...q}; }
    climateHtml(list, solo) {
      const N = {off: 'Off', heat: 'Heat', cool: 'Cool', auto: 'Auto', heat_cool: 'Heat/cool', dry: 'Dry', fan_only: 'Fan'}, W = {heating: 'heating', preheating: 'heating', cooling: 'cooling', drying: 'drying', fan: 'fan on', idle: 'idle', defrosting: 'defrosting'};
      return list.map((o) => { const c = this.seen(o), at = c.now !== null ? this.deg(c.now) + ' now' : '', does = c.mode === 'off' ? 'off' : W[c.action] || (N[c.mode] || c.mode || '').toLowerCase(), has = c.t !== null || c.lo !== null && c.hi !== null, id = esc(c.id);
        return `<section class="cl${solo ? ' solo' : ''}"><header><span>${esc(c.name)}</span><small class="${this.tone(c)}">${c.missing ? 'Not available' : [at, does].filter(Boolean).join(' · ')}</small></header>${c.missing ? '' : (has && c.mode !== 'off' ? `<div class="set">${this.can ? `<button type="button" data-a="temp" data-v="-1" data-id="${id}" aria-label="Lower"${(c.t ?? c.lo) <= c.min ? ' disabled' : ''}>−</button>` : '<span>Set to</span>'}<output>${c.t !== null ? this.deg(c.t) : this.deg(c.lo) + ' – ' + this.deg(c.hi)}</output>${this.can ? `<button type="button" data-a="temp" data-v="1" data-id="${id}" aria-label="Higher"${(c.t ?? c.hi) >= c.max ? ' disabled' : ''}>+</button>` : ''}</div>` : '') + (this.can && c.modes.length > 1 ? `<div class="modes" role="group" aria-label="${esc(c.name)}">${c.modes.map((m) => `<button type="button" data-a="mode" data-v="${esc(m)}" data-id="${id}" aria-pressed="${m === c.mode}">${esc(N[m] || m.replace(/_/g, ' '))}</button>`).join('')}</div>` : '') + this.extrasHtml(c)}</section>`; }).join('');
    }
    // a room's own lights, and those of the decorations up in it, by the decoration's name: they don't make the
    // room lit, nor go with its lights
    lightsOf(r) { return (this.lights[r.id] || {}).lights || []; }
    decorOf(r) {
      const own = this.lightsOf(r), out = []; if (!r.out) for (const d of this.rooms || []) if (d.deco && [d, ...d.also].some((q) => q.inn === r.id)) { const L = (this.lights[d.id] || {}).lights || []; for (const l of L) if (![...own, ...out].some((q) => q.id === l.id)) out.push({...l, name: L.length === 1 ? d.name : `${d.name}: ${l.name}`}); }
      return out;
    }
    tell() {
      const r = this.sel && this.rooms && this.rooms.find((q) => q.id === this.sel), heat = !r && this.heating; this.info.classList.toggle('show', !!r || !!heat); this.el.classList.toggle('told', !!r || !!heat); this.info.classList.toggle('eye', String(heat).startsWith('cam:')); this.ebtn.setAttribute('aria-pressed', heat === 'energy'); this.abtn.setAttribute('aria-pressed', heat === 'alerts'); if (!r && !heat) { this.infoWas = ''; this.watch(null); return; } if (this.holding) return;
      let html;
      if (heat) html = this.heating === 'energy' ? this.energyHtml() : this.heating === 'alerts' ? this.alertsHtml() : String(this.heating).startsWith('cam:') ? this.camHtml(this.heating.slice(4)) : String(this.heating).startsWith('car:') ? this.carHtml(this.heating.slice(4)) : String(this.heating).startsWith('app:') ? this.machineHtml(this.heating.slice(4)) : '';
      else {
        const L = this.lightsOf(r).map((l) => this.seen(l)), D = this.decorOf(r).map((l) => this.seen(l)), on = L.filter((l) => l.on).length, own = this.climate[r.id] || [], C = own.length || r.out || (this.floors.find((f) => f.F === r.F) || {}).out ? own : this.climate['*'] || [], sw = (a, v, name, id) => `<button type="button" class="sw" role="switch" aria-checked="${v}" aria-label="${esc(name)}" data-a="${a}" data-v="${v ? 0 : 1}"${id ? ` data-id="${esc(id)}"` : ''}></button>`, usable = L.filter((l) => !l.missing).length;
        html = `<h3>${esc(r.name || r.id)}</h3><div class="all"><small>${L.length ? (on ? `${on} of ${L.length} ${L.length === 1 ? 'light' : 'lights'} on` : 'Lights off') : (this.things[r.id] || []).length || C.length ? '' : 'No lights chosen for this room'}</small>${this.can && usable > 1 ? sw('all', on > 0, 'All the lights in ' + (r.name || r.id)) : ''}</div>${[L, D].map((L, i) => L.length ? `${i ? '<div class="all"><small>Decorations</small></div>' : ''}<ul>${L.map((l) => { const can = this.can && !l.missing; return `<li class="${l.on ? 'on' : ''}${can ? ' can' : ''}" style="--c:${css(l.rgb)}"><i></i><span>${esc(l.name)}</span><small data-pct="${esc(l.id)}">${l.on ? (l.pct ? l.pct + '%' : 'On') : l.missing ? 'Not available' : 'Off'}</small>${can ? sw('light', !!l.on, l.name, l.id) : ''}</li>${can && l.on && l.dim ? `<li class="dim"><input type="range" min="1" max="100" value="${l.pct || 100}" data-dim="${esc(l.id)}" aria-label="${esc(l.name)}: brightness"></li>` : ''}${can && l.on ? this.colourHtml(l) : ''}`; }).join('')}</ul>` : '').join('')}${this.climateHtml(C)}${this.machinesIn(r)}${this.thingsHtml(r)}${this.pages[r.id] && this.opt.open ? '<button type="button" class="more" data-a="page"><span>More on this room</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></button>' : ''}`;
      }
      html += `<p class="oops" role="alert">${esc(this.oops)}</p><button type="button" class="x" data-a="close" aria-label="Close">×</button>`;
      if (html !== this.infoWas) { const f = this.root.activeElement, d = f && this.info.contains(f) && {...f.dataset}, top = this.info.scrollTop; this.infoWas = html; this.info.innerHTML = html; for (const p of this.info.querySelectorAll('.flow .go')) { p.style.animationDuration = p.dataset.s + 'ms'; p.style.animationDelay = `-${floor(performance.now() % p.dataset.s)}ms`; } const see = this.info.querySelector('.feed'); this.watch(see && see.dataset.cam, see); this.info.scrollTop = top; if (d) [...this.info.querySelectorAll('button, input')].find((b) => d.dim ? b.dataset.dim === d.dim : b.dataset.a === d.a && b.dataset.id === d.id && (d.a === 'light' || d.a === 'all' || b.dataset.v === d.v))?.focus({preventScroll: true}); if (r && this.W < 600 && this.info.offsetHeight !== this.headWas) { this.headWas = this.info.offsetHeight; this.aim(); this.wake(); } }
    }
    pick(id, view, keep) { this.selAt = performance.now(); if (!keep) { this.heating = false; } this.oops = ''; this.show(view || this.view, id); }

    // ---------- touch, mouse, keys ----------
    ray(px, py) { const A = this.axes(this.cam), T = tan(FOV / 2), x = (px / this.W * 2 - 1) * T * this.W / this.H, y = (1 - py / this.H * 2) * T; return unit([0, 1, 2].map((i) => A.f[i] + A.r[i] * x + A.u[i] * y)); }
    // what's under a finger: {f, r}, the floor and the room of it
    under(px, py) {
      const d = this.ray(px, py), G = this.groups.filter((g) => g.kind === 'floor' && g.show.v > .5); let best = null;
      for (const g of G) { const open = g.open.v > .5, F = g.f.F, at = (s) => [0, 1, 2].map((i) => this.eye[i] + d[i] * s - g.off[i]);
        if (open) { const s = (g.off[2] + .15 - this.eye[2]) / d[2], p = at(s), r = s > 0 && F.rooms.find((q) => inside(p[0], p[1], q.poly)); if (r && (!best || s < best.s)) best = {s, f: g.f, r}; continue; }
        const c = [(g.box[0] + g.box[3]) / 2, (g.box[1] + g.box[4]) / 2, 1], m = dot(c.map((v, i) => v + g.off[i] - this.eye[i]), d), R = 12; for (let s = max(0, m - R); s < m + R; s += .12) { if (best && s > best.s) break; const p = at(s); if (p[2] < 0 || p[2] > (F.height || 2.5) + .2) continue; const roof = roofAt(g.f.B.roofs, p[0], p[1], F.id); if (roof !== null && p[2] + g.z > roof) continue; const r = F.rooms.find((q) => inside(p[0], p[1], q.poly)); if (r) { best = {s, f: g.f, r}; break; } } }
      return best;
    }
    // where an outside light with lights chosen is in the picture, or null. As a room, it's named and tapped on
    // its own floor (where its wall may be cut away) and with all the floors in view, not on the whole house.
    // One standing in the garden is with the ground floor.
    // each outside light and decoration, those that share a switch one by one
    lamps() { return this.rooms.flatMap((r) => r.out ? [r, ...r.also] : []); }
    shines(r) {
      const L = this.lights[r.id], F = r.F.id ? r.F : (this.floors[0] || {}).F, all = this.view === 'all'; if (this.view === 'house' || !L || !L.lights.length || all && (!r.F.id || this.W <= 600 && !L.level)) return null;
      const g = this.groups.find((q) => q.kind === 'floor' && q.f.F === F); if (!g || !g.seen || g.open.v < .6 || g.show.v < .8) return null;
      const p = this.project(r.F.id ? [r.mid[0] + g.off[0], r.mid[1] + g.off[1], min(r.lamps[0][2], this.walls === 'up' ? 9 : .9) + g.off[2]] : r.at); return p[2] > 0 ? p : null;
    }
    // the batteries (and inverters) drawn, where they are now: tapped, one opens the energy readings
    packs() {
      const H = this.house; if (!H) return []; const out = [], see = (it, g, F) => { if (it.t === 'battery' && !it.away) out.push({it, g, z: (it.z || 0) + (F ? 0 : -.04)}); };
      for (const it of (H.site || {}).items || []) see(it, this.groups.find((g) => g.kind === 'site'), null); for (const f of this.floors) for (const it of f.F.items || []) see(it, this.groups.find((g) => g.kind === 'floor' && g.f === f), f.F); return out;
    }
    packAt(x, y) {
      if (!this.energy || this.opt.plain) return false; const whole = this.view === 'house';
      return this.packs().some(({it, g, z}) => {
        if (!g || !g.seen || g.show.v < .8 || g.f && !it.out && g.open.v < .6) return false; const a = (it.r || 0) * PI / 180, c = cos(a), s = sin(a), o = g.off; if (whole && s * (this.eye[0] - it.x - o[0]) - c * (this.eye[1] - it.y - o[1]) < 0) return false;   // (its wall's in the way)
        const P = []; for (const u of [-.4, .4]) for (const v of [-.16, .16]) for (const h of [0, 1.25]) { const p = this.project([it.x + u * c - v * s + o[0], it.y + u * s + v * c + o[1], z + h + (g.f ? o[2] : 0)]); if (p[2] <= 0) return false; P.push(p); }
        const [l, r, t, b] = [min(...P.map((p) => p[0])), max(...P.map((p) => p[0])), min(...P.map((p) => p[1])), max(...P.map((p) => p[1]))], px = max(4, 20 - (r - l) / 2), py = max(4, 20 - (b - t) / 2); return x > l - px && x < r + px && y > t - py && y < b + py;
      });
    }
    // the car tapped, if there's anything to show for it: its own box, met by the line from the eye before the house is
    carAt(x, y) {
      const ev = this.ev || {}; if (this.opt.plain || !Object.keys(ev).length || this.view === 'all') return null; const d = this.ray(x, y); let best = null;
      for (const g of this.groups) {
        const it = g.it; if (!it || it.t !== 'car' || !ev[it.id] || !g.seen || g.show.v < .8) continue; const a = (it.r || 0) * PI / 180, c = cos(a), s = sin(a), turn = (v) => [v[0] * c + v[1] * s, -v[0] * s + v[1] * c, v[2]], o = turn([this.eye[0] - it.x - g.off[0], this.eye[1] - it.y - g.off[1], this.eye[2] - g.off[2]]), q = turn(d), k = [(it.w || 1.78) / 2 + .05, (it.l || 4.2) / 2 + .05]; let lo = 0, hi = 1e9;
        [[-k[0], k[0]], [-k[1], k[1]], [0, 1.5]].forEach(([p, r], i) => { const u = (p - o[i]) / (q[i] || 1e-9), v = (r - o[i]) / (q[i] || 1e-9); lo = max(lo, min(u, v)); hi = min(hi, max(u, v)); }); if (lo < hi && (!best || lo < best.s)) best = {id: it.id, s: lo};
      }
      if (!best) return null; const h = this.under(x, y); return h && h.s < best.s ? null : best.id;
    }
    tap(x, y) { const cam = this.camAt(x, y); if (cam) { this.beside('cam:' + cam); return; } const car = this.carAt(x, y); if (car) { this.beside('car:' + car); return; } const app = this.machineAt(x, y); if (app) { this.beside('app:' + app); return; } if (this.packAt(x, y)) { this.beside('energy'); return; } for (const m of this.lamps()) { const r = this.rooms[m.i], p = this.shines(m); if (p && (hypot(p[0] - x, p[1] - y) < 28 || !r.inn && abs(p[0] - x) < 62 && abs(p[1] - 26 - y) < 20)) { const id = m.inn || r.id; if (this.straight && this.pages[id] && this.opt.open?.(this.pages[id])) return; this.pick(this.sel === id ? null : id, this.view === 'all' ? r.F.id : undefined); return; }   // (a decoration indoors is part of its room)
 }
      const h = this.under(x, y), all = this.view === 'all'; if (!h) { if (this.sel || this.heating) this.pick(null); else if (!all && this.view !== 'house') this.show('house'); return; } if (this.straight && this.pages[h.r.id] && (all || h.f.F.id === this.view) && this.opt.open?.(this.pages[h.r.id])) return; if (h.f.F.id === this.view) this.pick(this.sel === h.r.id ? null : h.r.id); else this.pick(all ? h.r.id : null, h.f.F.id); }
    hands() {
      const cv = this.cv, P = new Map(); let moved = 0, was = null, t0 = 0; const spot = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
      const pair = () => { const [a, b] = [...P.values()]; return {d: hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], a: atan2(b[1] - a[1], b[0] - a[0])}; };
      const slide = (dx, dy) => { const k = this.cam.dist * tan(FOV / 2) * 2 / this.H, l = 14; this.pan = [clamp(this.pan[0] - dx * k, -l, l), clamp(this.pan[1] + dy * k, -l, l)]; };
      const zoom = (k) => { this.zoom = clamp(this.zoom * k, .45, 6); };
      cv.addEventListener('pointerdown', (e) => { if (!this.house) return; cv.setPointerCapture?.(e.pointerId); P.set(e.pointerId, spot(e)); this.held = true; this.spin = [0, 0]; if (P.size === 1) { moved = 0; t0 = e.timeStamp; } else moved = 99; was = P.size === 2 ? pair() : null; this.lastMove = e.timeStamp; this.wake(); });
      cv.addEventListener('pointermove', (e) => {
        const p = P.get(e.pointerId); if (!p) { if (e.pointerType === 'mouse' && !this.raf) cv.style.cursor = this.camAt(...spot(e)) || this.carAt(...spot(e)) || this.machineAt(...spot(e)) || this.packAt(...spot(e)) ? 'pointer' : ''; return; } const q = spot(e), dx = q[0] - p[0], dy = q[1] - p[1]; P.set(e.pointerId, q); moved += hypot(dx, dy); if (P.size === 1) { if (moved < 6) return; if (e.shiftKey || e.buttons & 6) slide(dx, dy); else { const k = PI / max(320, min(this.W, 900)) * 1.15; this.to.yaw -= dx * k; this.to.pitch = clamp(this.to.pitch + dy * k * .8, .08, 1.5); const dt = max(8, e.timeStamp - this.lastMove) / 1000; this.spin = [lerp(this.spin[0], -dx * k / dt, .4), lerp(this.spin[1], dy * k * .8 / dt, .4)]; } this.lastMove = e.timeStamp; }
        else if (P.size === 2 && was) { const n = pair(); zoom(n.d / max(20, was.d)); slide(n.m[0] - was.m[0], n.m[1] - was.m[1]); let a = n.a - was.a; a = atan2(sin(a), cos(a)); this.to.yaw += a; was = n; }
        this.aim(); this.wake();
      });
      const up = (e) => { if (!P.delete(e.pointerId)) return; was = P.size === 2 ? pair() : null; if (P.size) return; this.held = false; if (e.type === 'pointerup' && moved < 6 && e.timeStamp - t0 < 600) this.tap(...spot(e)); else { if (e.timeStamp - this.lastMove > 60 || this.still) this.spin = [0, 0]; this.spin = this.spin.map((v) => clamp(v, -4, 4)); } this.wake(); };
      cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up); cv.addEventListener('contextmenu', (e) => e.preventDefault());
      cv.addEventListener('wheel', (e) => { if (!this.house) return; e.preventDefault(); zoom(Math.exp(-clamp(e.deltaY * (e.deltaMode ? 30 : 1), -120, 120) * .0022)); this.aim(); this.wake(); }, {passive: false});
      cv.addEventListener('dblclick', () => { this.zoom = 1; this.pan = [0, 0]; this.aim(); this.wake(); });
      cv.addEventListener('keydown', (e) => { const k = {ArrowLeft: [.18, 0], ArrowRight: [-.18, 0], ArrowUp: [0, .1], ArrowDown: [0, -.1]}[e.key]; if (k) { this.to.yaw += k[0]; this.to.pitch = clamp(this.to.pitch + k[1], .08, 1.5); } else if (e.key === '+' || e.key === '=') zoom(1.15); else if (e.key === '-') zoom(.87); else if ((e.key === 'w' || e.key === 'W') && !e.ctrlKey && !e.metaKey && this.view !== 'house') this.wbtn.click(); else if ((e.key === 'e' || e.key === 'E') && !e.ctrlKey && !e.metaKey && this.energy) this.beside('energy'); else if (e.key === 'Escape') { if (this.sel || this.heating) this.pick(null); else this.show('house'); return; } else return; e.preventDefault(); this.aim(); this.wake(); });
    }
  }
  const pow22 = (v) => Math.pow(clamp(v), 2.2), css = (c) => `rgb(${(c || [255, 195, 77]).map((v) => round(clamp(v, 0, 255))).join(',')})`;
  // ---------- everything else in Home Assistant ----------
  // Things in the rooms (sensors, blinds, a TV...), the parts of the house they move, energy, alerts.
  const BAD = {smoke: 'Smoke', gas: 'Gas', carbon_monoxide: 'Carbon monoxide', moisture: 'Water leak', problem: 'Problem', safety: 'Unsafe', tamper: 'Tampering', heat: 'Too hot'};
  const OPENS = ['door', 'window', 'opening', 'garage_door'], BUSY = ['motion', 'occupancy', 'presence', 'moving'], SHUTS = ['garage', 'gate', 'door'];
  const gone = (st) => !st || st.state === 'unavailable' || st.state === 'unknown' || st.state === '';
  const isOn = (m) => m.on || m.until > Date.now();   // (a sensor that's on, or an event that's just happened)
  const num = (v) => { const n = parseFloat(v); return isFinite(n) ? n : null; };
  // a thing as the panel shows it, from its state in Home Assistant
  HouseView.thing = (id, st) => { const a = (st && st.attributes) || {}, d = id.split('.')[0]; return {id, d, name: a.friendly_name || id, k: a.device_class || '', s: st ? st.state : null, u: a.unit_of_measurement || '', missing: gone(st) && d !== 'scene', pos: num(a.current_position), feat: a.supported_features || 0, vol: num(a.volume_level) === null ? null : round(a.volume_level * 100), title: a.media_title || ''}; };
  // the readings in W, and a battery's %; + is discharging the battery and importing from the grid
  // items: each solar, battery, grid connection and car charger by itself ({t, name, power, level}); solar, battery, grid and
  // car: each kind together. `more` in the settings is any after the first of its kind
  HouseView.readEnergy = (set, states) => {
    if (!set) return null; const S = states || {}, N = set.names || {}, KIND = {solar: 'Solar', battery: 'Battery', grid: 'Grid', car: 'Car charger'};
    const watts = (e) => { const st = e && S[e], v = gone(st) ? null : num(st.state); return v === null ? null : v * ({kW: 1000, MW: 1e6, W: 1}[(st.attributes || {}).unit_of_measurement] ?? 1); }, flip = (v, f) => v === null ? null : f ? -v : v, part = (t, power, level, f, name) => ({t, name, has: {power: !!power, level: !!level}, power: flip(watts(power), f), level: level && !gone(S[level]) ? num(S[level].state) : null});
    const items = [...Object.keys(KIND).map((t) => part(t, set[t], t === 'battery' && set.battery_level, set['flip_' + t], N[t])), ...(set.more || []).filter((m) => KIND[m.t]).map((m) => part(m.t, m.power, m.t === 'battery' && m.level, m.flip, m.name))].filter((q) => q.has.power || q.has.level);
    if (!items.length && !set.home) return null; items.sort((a, b) => Object.keys(KIND).indexOf(a.t) - Object.keys(KIND).indexOf(b.t));
    const has = {home: !!set.home}, out = {has, items, home: watts(set.home)}; for (const t of Object.keys(KIND)) { const L = items.filter((q) => q.t === t), P = L.map((q) => q.power).filter((v) => v !== null); L.forEach((q, i) => { q.alone = L.length === 1; q.name = q.name || (i ? `${KIND[t]} ${i + 1}` : KIND[t]); }); has[t] = L.some((q) => q.has.power); out[t] = P.length ? P.reduce((a, b) => a + b, 0) : null; }
    const C = items.map((q) => q.level).filter((v) => v !== null); has.battery_level = items.some((q) => q.has.level); out.level = C.length ? C.reduce((a, b) => a + b, 0) / C.length : null; return out;
  };
  // what each sends to the house (v; below zero: takes from it), in W, and what the house uses: its own sensor, or else
  // what's left over once the rest are known. null: nothing to draw
  HouseView.flows = (E) => {
    if (!E || !E.items.some((q) => q.has.power)) return null; const items = E.items.map((q) => ({...q, v: q.power === null ? null : q.t === 'solar' ? max(0, q.power) : q.t === 'car' ? -q.power : q.power})), P = items.filter((q) => q.has.power);
    return {items, home: E.has.home ? E.home : E.has.grid && P.every((q) => q.v !== null) ? max(0, P.reduce((t, q) => t + q.v, 0)) : null};
  };
  // how far a linked part is: 0 to 1 (open; for a blind, down; for a TV or a bin, on), or null if not known
  HouseView.partNow = (t, e, st) => {
    if (gone(st)) return t === 'tv' && st && st.state !== '' ? 0 : null; const s = String(st.state).toLowerCase(), a = st.attributes || {}, d = e.split('.')[0], pos = num(a.current_position);
    if (t === 'bin' && d === 'sensor') { if (/^(today|tomorrow|tonight|yes|due)$/.test(s)) return 1; if (/^-?\d+$/.test(s)) return +s >= 0 && +s <= 1 ? 1 : 0; const w = Date.parse(s); if (!isFinite(w)) return 0; const day = 864e5, z = new Date(), m = new Date(z.getFullYear(), z.getMonth(), z.getDate()).getTime(), n = new Date(w), q = round((new Date(n.getFullYear(), n.getMonth(), n.getDate()).getTime() - m) / day); return q === 0 || q === 1 ? 1 : 0; }
    const open = d === 'cover' ? (pos !== null ? pos / 100 : s === 'open' || s === 'opening' ? 1 : 0) : d === 'media_player' ? (['off', 'standby', 'idle'].includes(s) ? 0 : 1) : s === 'on' ? 1 : 0; return t === 'blind' ? 1 - open : open;
  };
  // an electric car's readings: its battery's %, whether it's charging and how fast (W)
  HouseView.readCars = (set, S) => Object.fromEntries(Object.entries(set || {}).map(([id, c]) => {
    const st = (e) => gone(S[e]) ? null : S[e], L = st(c.level), C = st(c.charging), P = st(c.power), p = P && num(P.state), power = p === null || !P ? null : p * ({kW: 1000, MW: 1e6, W: 1}[(P.attributes || {}).unit_of_measurement] ?? 1), said = C ? String(C.state).toLowerCase().replace(/_/g, ' ') : null;
    const charging = said !== null ? said === 'on' || said === 'true' || /\bcharging\b|in progress/.test(said) && !/not|dis|stop|finish|complete|wait/.test(said) : power !== null ? abs(power) > 50 : null;
    return [id, {has: c, level: L ? num(L.state) : null, charging, power, said, more: c.more || []}];
  }));
  // a camera's motion sensors and its doorbell: on now, and when it last was. An event says when it last happened
  const sense = (e, st, last) => { const T = (v) => typeof v === 'number' ? v * 1000 : Date.parse(v) || 0, a = (st && st.attributes) || {}, miss = gone(st) && !(e.startsWith('event.') && st && st.state === 'unknown'), out = {id: e, name: a.friendly_name || e, missing: miss, on: false, at: 0, until: 0}; if (miss) return out; if (e.startsWith('event.')) { out.at = T(st.state); out.until = out.at + last; } else { out.on = st.state === 'on'; out.at = T(st.last_changed); } return out; };
  HouseView.readCams = (set, S) => Object.fromEntries(Object.entries(set || {}).map(([id, c]) => [id, {feed: c.feed || null, motion: (c.motion || []).map((e) => sense(e, S[e], 3e4)), ring: c.ring ? sense(c.ring, S[c.ring], 6e4) : null}]));
  /* The appliances and robot vacuums, from what the add-on says (its list, and what's running: now) and the states.
   * end: when it finishes, from its time-left sensor: a time, a number (minutes, unless its unit says) or h:mm */
  HouseView.readMachines = (list, S, now) => (list || []).map((m) => {
    const st = (e) => e && !gone(S[e]) ? S[e] : null, k = (now || {})[m.key] || {}, L = st(m.e.left), R = st(m.e.run); let end = null, said = '';
    if (L) { const s = String(L.state).trim(), u = String((L.attributes || {}).unit_of_measurement || '').toLowerCase(), t = Date.now(), c = s.match(/^(\d+):(\d\d)(?::(\d\d))?$/), from = Date.parse(L.last_updated || L.last_changed || '') || t; if (c) end = from + (+c[1] * 60 + +c[2]) * 6e4; else if (/^\d+(\.\d+)?$/.test(s)) end = from + s * (/^h/.test(u) ? 36e5 : /^s/.test(u) ? 1e3 : 6e4); else { const w = Date.parse(s); if (isFinite(w)) end = w; } if (end !== null && end < t - 6e5) end = null; }
    if (R && m.e.run.startsWith('sensor.')) { const s = String(R.state), u = (R.attributes || {}).unit_of_measurement; said = num(s) !== null && /^-?[\d.]+$/.test(s) ? (u ? `${round(num(s))} ${u}` : '') : s.replace(/_/g, ' ').replace(/^./, (x) => x.toUpperCase()); }
    const V = m.e.robot && S[m.e.robot], B = st(m.e.battery), W = st(m.e.room), b = B ? num(B.state) : V ? num((V.attributes || {}).battery_level) : null;
    return {...m, run: k.run ?? null, since: k.since ? k.since * 1000 : null, done: k.done ? k.done * 1000 : null, end, said, state: V && !gone(V) ? String(V.state).toLowerCase() : '', missing: m.t === 'vacuum' && (!m.e.robot || gone(V)), battery: b, roomSays: W ? String(W.state) : ''};
  });
  const plainName = (s) => String(s || '').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  // What the page and the card hand over: data as the add-on sends it, the states, and what's running (src/appliances.py)
  HouseView.readAll = (data, states, running) => { const out = {}, S = states || {}, put = (r, e) => { const l = out[r] = out[r] || []; if (!l.some((q) => q.id === e)) l.push(HouseView.thing(e, S[e])); }; for (const [r, ids] of Object.entries(data.things || {})) for (const e of ids) put(r, e);
    for (const l of data.links || []) if (l.e !== 'sun') for (const r of l.rooms || []) put(r, l.e);
    const ev = HouseView.readCars(data.car_stats, S); for (const [id, c] of Object.entries(ev)) for (const e of c.more) put('car:' + id, e);
    return {machines: HouseView.readMachines(data.appliances, S, running), things: out, ev, cams: HouseView.readCams(data.cameras, S), links: (data.links || []).map((l) => ({...l, v: HouseView.partNow(l.t, l.e, S[l.e]), x: HouseView.thing(l.e, S[l.e])})), energy: HouseView.readEnergy(data.energy, S)}; };

  Object.assign(HouseView.prototype, {
    setAll(all) {
      const left = (this.links || []).filter((l) => !(all.links || []).some((q) => q.key === l.key)); this.things = all.things || {}; this.links = all.links || []; if (left.length) this.unlink(left); this.energy = all.energy; this.setCams(all.cams || {}); this.setMachines(all.machines); this.ev = all.ev || {}; if (String(this.heating).startsWith('car:') && !this.ev[this.heating.slice(4)]) this.heating = false; this.link(false);
      const E = this.energy, b = this.ebtn; b.hidden = !E || this.packs().length > 0; if (!E && this.heating === 'energy') this.heating = false;
      if (E) { const [k, v] = E.solar > 20 ? ['Solar', this.watt(E.solar)] : E.level !== null ? ['Battery', round(E.level) + '%'] : E.grid !== null ? ['Grid', this.watt(abs(E.grid))] : ['Energy', ''], html = `<svg viewBox="0 0 24 24" aria-hidden="true" class="${E.solar > 20 ? 'warm' : ''}"><path d="M13 3L5 14h6l-1 7 8-11h-6z"/></svg><span>${k}${v ? ' ' + v : ''}</span>`; if (b._was !== html) { b._was = html; b.innerHTML = html; b.setAttribute('aria-label', `Energy: ${k} ${v}`); } }
      this.names(); this.tell();
    },
    watt(v) { return v === null ? '–' : abs(v) >= 1000 ? (v / 1000).toFixed(abs(v) >= 9950 ? 0 : 1) + ' kW' : round(v) + ' W'; },
    // --- the parts that move ---
    // each link's part takes the place its entity says, straight away (at first) or moving there
    partOf(l) { const S = this.house.site || {}, f = l.floor ? this.floors.find((q) => q.F.id === l.floor) : null; return {f, o: l.floor ? f && ((l.item ? f.F.items : f.F.openings) || [])[l.i] : (l.t === 'gate' ? S.fences : S.items || [])?.[l.i], p: l.t === 'blind' ? 'shut' : l.t === 'tv' || l.t === 'bin' ? 'on' : 'live'}; },
    // (nothing moves these any more: as the house file has them)
    unlink(L) { if (!this.house) return; for (const l of L) { const {f, o, p} = this.partOf(l); this.moving.delete(`${l.key}`); if (!o || o[p] === undefined) continue; delete o[p]; const g = this.groups.find((q) => f ? q.kind === 'floor' && q.f === f : q.it === o); if (g) this.again(g, f ? this.floorOf(f) : this.thing(o)); } this.shKey = ''; this.wake(); },
    link(now) {
      if (!this.house) return;
      for (const l of this.links || []) {
        const {f, o, p} = this.partOf(l), v = l.e !== 'sun' ? l.v : this.sunSeen ? +(this.sun.el < -.83) : null; if (!o || v === null) continue;   // ('sun': shut from sunset to sunrise, as the light on the house has it)
        const key = `${l.key}`, m = this.moving.get(key), goal = v; if (m ? m.goal === goal : o[p] === goal) continue;
        if (now || o[p] === undefined && !this.groups.length) { o[p] = goal; continue; }
        // (the first time it's known, and what's only on or off, is there at once)
        this.moving.set(key, {o, p, f, goal, v: o[p] === undefined || p === 'on' ? goal : m ? m.v : o[p]}); this.wake();
      }
    },
    moveParts(dt) {
      if (!this.moving.size) return false; Mesh.coarse = this.simple; const floors = new Set(), rest = new Set();
      for (const [k, m] of this.moving) { const d = m.goal - m.v; m.v = this.still || this.heavy || abs(d) < .02 ? m.goal : m.v + d * (1 - Math.exp(-dt * 5)); m.o[m.p] = m.v; if (m.f) floors.add(m.f); else rest.add(m.o); if (m.v === m.goal) this.moving.delete(k); }
      const t = performance.now(); for (const f of floors) { const g = this.groups.find((q) => q.kind === 'floor' && q.f === f); if (g) this.again(g, this.floorOf(f)); } for (const o of rest) { const g = this.groups.find((q) => q.it === o); if (g) this.again(g, this.thing(o)); }
      // (too much for this device to do smoothly: from now on it's just drawn where it's got to)
      if (performance.now() - t > 18) this.heavy = true; this.shKey = ''; return true;
    },
    // --- alerts ---
    // smoke, leaks and so on; a low battery; doors and windows open after dark; bins to put out
    watchOver() {
      const out = [], name = (r) => (this.rooms || []).find((q) => q.id === r)?.name || '', dark = this.night.t > .5, seen = new Set(), add = (id, bad, text, room) => { if (!seen.has(id)) { seen.add(id); out.push({bad, text, room}); } };
      for (const [r, list] of Object.entries(this.things)) { if (!(this.rooms || []).some((q) => q.id === r)) continue; for (const x of list) { if (x.missing) continue; const on = x.s === 'on'; if (x.d === 'binary_sensor' && on && BAD[x.k]) add(x.id, true, `${BAD[x.k]}: ${name(r)}`, r); else if (x.d === 'binary_sensor' && on && x.k === 'battery' || x.d === 'sensor' && x.k === 'battery' && num(x.s) !== null && num(x.s) < 15) add(x.id, false, `Battery low: ${x.name}`, r); else if (dark && (x.d === 'binary_sensor' && on && OPENS.includes(x.k) || x.d === 'cover' && SHUTS.includes(x.k) && x.s !== 'closed')) { const l = this.links.find((q) => q.e === x.id && q.t !== 'blind'); add(x.id, false, `Open: ${l ? l.name : x.name}`, r); } } }
      for (const l of this.links) if (l.v > .02 && dark && (l.t === 'gate' || l.t === 'open')) { const inside = l.rooms.length > 1; if (!inside) add(l.e, false, `Open: ${l.name}`, l.rooms[0]); else seen.add(l.e); } else if (l.t === 'bin' && l.v > .5) add(l.key, false, `Put out: ${l.name}`);
      for (const {it} of this.camList()) { const c = this.cams[it.id]; if (!c) continue; const n = it.name || it.id; if (c.ring && isOn(c.ring)) out.push({bad: true, text: `At the door: ${n}`, cam: it.id}); else if (c.motion.some(isOn)) out.push({bad: false, text: `Motion: ${n}`, cam: it.id}); }
      // (a door between two rooms isn't one to shut at night)
      const A = this.alerts = out.filter((a) => a).sort((a, b) => b.bad - a.bad), b = this.abtn; b.hidden = !A.length; if (!A.length) { if (this.heating === 'alerts') this.heating = false; return; } b.classList.toggle('bad', A[0].bad); const text = A.length === 1 ? A[0].text : A[0].bad ? `${A[0].text} +${A.length - 1}` : `${A.length} to check`; if (b.textContent !== text) b.textContent = text;
    },
    // --- the panels ---
    beside(which) { this.heating = this.heating === which ? false : which; if (this.heating && this.sel) this.pick(null, null, true); this.tell(); this.wake(); },
    reading(room) { let temp = null, busy = false; for (const x of this.things[room] || []) if (!x.missing) { if (temp === null && x.d === 'sensor' && x.k === 'temperature') temp = num(x.s); if (x.d === 'binary_sensor' && BUSY.includes(x.k) && x.s === 'on') busy = true; } return {temp, busy}; },
    alertsHtml() { return `<h3>To check</h3><div class="rows">${this.alerts.map((a, i) => a.room || a.cam ? `<button type="button" data-a="alert" data-v="${i}"><span class="${a.bad ? 'bad' : ''}">${esc(a.text)}</span><b aria-hidden="true">›</b></button>` : `<div><span>${esc(a.text)}</span></div>`).join('')}</div>`; },
    // --- a tablet on the wall ---
    // (or any card that turns by itself.) t: {turn, after (seconds left alone), dim, from, to ('HH:MM'), bell, home (the view it
    // goes back to), wall (it's a tablet)}, or null. Left alone, it goes back to the whole house and turns slowly, while it's on screen; between those times it's dark until it's touched; and a doorbell's press shows its camera
    setTablet(t) {
      const was = JSON.stringify(this.tab || null); if (JSON.stringify(t || null) === was) return; this.tab = t || null; this.el.classList.toggle('tablet', !!t && t.wall !== false); clearInterval(this.tabT); this.rest(false);
      if (!t) { if (this.onTouch) for (const e of ['pointerdown', 'keydown', 'wheel']) this.el.removeEventListener(e, this.onTouch, true); this.onTouch = null; return; }
      if (!this.onTouch) { this.onTouch = () => { this.touchAt = performance.now(); this.rest(false); }; for (const e of ['pointerdown', 'keydown', 'wheel']) this.el.addEventListener(e, this.onTouch, {capture: true, passive: true}); }
      this.touchAt = performance.now(); this.tabT = setInterval(() => this.minute(), 1000);
    },
    minute() {
      if (this.gone || !this.tab || !this.house || document.hidden) return; const t = this.tab, alone = performance.now() - this.touchAt > (t.after || 60) * 1000; if (!alone || this.held) return;
      if (!this.resting) { this.resting = true; this.heating = false; const home = this.views().some(([k]) => k === t.home) ? t.home : 'house'; if (this.view !== home || this.sel || this.zoom !== 1 || this.pan[0] || this.pan[1]) this.show(home); else this.tell(); }
      const dark = !!t.dim && HouseView.inHours(t.from, t.to) && !(this.alerts[0] && this.alerts[0].bad); this.shade(dark); const q = this.el.getBoundingClientRect(), turn = !!t.turn && !dark && !this.mq.matches && this.view !== 'all' && q.bottom > 0 && q.top < innerHeight; if (turn !== !!this.turning) { this.turning = turn; this.turnAt = 0; this.wake(); }
    },
    // resting is over: light again, and still
    rest() { this.resting = false; this.turning = false; clearTimeout(this.turnT); this.shade(false); },
    // (the touch that wakes it only does that: it's kept from the house under it for a moment)
    shade(on) { const s = this.root.querySelector('.shade'); if (on === !!this.shaded) return; this.shaded = on; this.falling(); clearTimeout(this.shadeT); if (on) { s.style.pointerEvents = ''; s.classList.add('on'); } else { s.style.pointerEvents = 'auto'; s.classList.remove('on'); this.shadeT = setTimeout(() => { s.style.pointerEvents = ''; }, 500); } },
    // a little further round: once in about two and a half minutes, the house staying the same size
    turnOn(now) {
      if (this.held || abs(this.to.yaw - this.cam.yaw) > .01 || this.moving.size) { this.turnAt = 0; return; } const dt = this.turnAt ? min(now - this.turnAt, 400) / 1000 : 0;
      if (!this.turnAt) { const y = this.to.yaw; let d = 0; for (let i = 0; i < 8; i++) { this.to.yaw = y + i * PI / 4; this.aim(); d = max(d, this.to.dist); } this.to.yaw = y; this.turnFar = d; }
      this.turnAt = now; const d0 = this.cam.dist; this.to.yaw += dt * .042; this.aim(); this.to.dist = this.turnFar; this.cam = {...this.to, dist: d0 + (this.turnFar - d0) * min(1, dt * 1.5)}; this.to.dist = this.cam.dist;
    },
    // someone's at the door: that side of the house, and what the camera sees
    rung(id) { const q = this.camList().find(({it}) => it.id === id); if (!this.tab || !this.tab.bell || !q) return; this.touchAt = performance.now() + max(0, 60 - (this.tab.after || 60)) * 1000; this.rest(); this.show('house'); this.to.yaw = this.turnTo(lensOf(q.it).a); this.aim(); this.heating = 'cam:' + id; this.tell(); this.wake(); },
    // --- appliances and robot vacuums ---
    // M: HouseView.readMachines. What's running or finished is marked where it stands, while its own floor is the one looked at
    setMachines(M) {
      this.machines = M || []; if (String(this.heating).startsWith('app:') && !this.machines.some((m) => 'app:' + m.key === this.heating)) this.heating = false; this.rove(false);
      // (the time left goes down by itself)
      clearTimeout(this.leftT); if (this.machines.some((m) => m.run || m.done)) this.leftT = setTimeout(() => { if (this.gone) return; this.tell(); this.moveMarks(); this.setMachines(this.machines); }, 3e4); this.wake();
    },
    // how long's left, in minutes, from what its sensor says: a time, a number, or h:mm (HouseView.readMachines), or null
    leftOf(m) { return !m.run || m.end === null ? null : max(0, Math.ceil((m.end - Date.now()) / 6e4)); },
    mins(n) { return n === null ? '' : n < 1 ? 'Nearly done' : n < 60 ? `${n} min` : `${floor(n / 60)} h ${String(n % 60).padStart(2, '0')}`; },
    isDone(m) { return !!m.done && !m.run && !seenDone(m); },
    machineWord(m) {
      if (m.t === 'vacuum') { if (m.missing) return 'Not available'; const at = m.where ? this.rooms.find((r) => r.id === m.where) : null, w = {cleaning: at ? `Cleaning: ${at.name || at.id}` : 'Cleaning', docked: 'On its dock', returning: 'Going back to its dock', paused: 'Paused', idle: 'Idle', error: 'Needs a hand'}[m.state]; return w || m.state.replace(/_/g, ' ').replace(/^./, (x) => x.toUpperCase()); }
      const left = this.leftOf(m); return m.run === null ? 'Not available' : m.run ? left === null ? 'Running' : left < 1 ? 'Nearly done' : this.mins(left) + ' left' : this.isDone(m) ? 'Finished' : 'Off';
    },
    machineMark(m) { return m.t === 'vacuum' ? {cleaning: 'run', returning: 'run', error: 'bad'}[m.state] || '' : m.run ? 'run' : this.isDone(m) ? 'done' : ''; },
    // its floor, if that's the one that's open
    machineFloor(m) { if (this.view !== m.floor) return null; const g = this.groups.find((q) => q.kind === 'floor' && q.f.F.id === m.floor); return g && g.seen && g.open.v > .5 ? g : null; },
    machineSpot(m) { const g = this.machineFloor(m); if (!g) return null; const b = m.t === 'vacuum' && this.roams(m) && (this.bots || []).find((q) => q.m.key === m.key && q.at), p = b ? [b.at[0], b.at[1], .15] : m.at; return this.project([p[0] + g.off[0], p[1] + g.off[1], p[2] + g.off[2]]); },
    machineAt(x, y) { if (this.opt.plain || !this.VP) return null; let best = null; for (const m of this.machines || []) { const p = this.machineSpot(m); if (!p || p[2] <= 0) continue; const d = hypot(p[0] - x, p[1] - y); if (d < 24 && (!best || d < best.d)) best = {d, key: m.key}; } return best && best.key; },
    moveMachines() {
      if (this.opt.plain) return []; const A = this.appMarks = this.appMarks || new Map(), up = new Set(), boxes = [];
      for (const m of this.machines || []) {
        const look = this.machineMark(m), p = look && this.machineSpot(m); if (!p || p[2] <= 0) continue; up.add(m.key); let b = A.get(m.key); if (!b) { b = document.createElement('button'); b.type = 'button'; b.className = 'ap'; b.onclick = () => this.beside('app:' + m.key); this.labs.append(b); A.set(m.key, b); }
        const now = (this.machines || []).find((q) => q.key === m.key), left = this.leftOf(now), html = `<span class="${look}"><svg viewBox="0 0 24 24" aria-hidden="true">${look === 'done' ? '<path d="M5 12.5l4.5 4.5L19 7.5"/>' : look === 'bad' ? '<path d="M12 6v7M12 17v.5"/>' : APP_ICON[m.t] || APP_ICON.washer}</svg>${left === null ? '' : `<b>${left < 1 ? '<1' : left < 60 ? left : `${floor(left / 60)}:${String(left % 60).padStart(2, '0')}`}${left < 60 ? ' min' : ''}</b>`}</span>`;
        if (b._was !== html) { b._was = html; b.innerHTML = html; b.w = b.offsetWidth; } b.setAttribute('aria-label', `${m.name}: ${this.machineWord(now)}`); b.classList.add('show'); const x = clamp(p[0], b.w / 2 + 4, this.W - b.w / 2 - 4), top = clamp(p[1] - 24, 24, this.H - 90), over = (q) => boxes.find((o) => x - b.w / 2 < o[2] && x + b.w / 2 > o[0] && q - 15 < o[3] && q + 15 > o[1]); let y = top; for (let i = 0; i < 6 && over(y); i++) y = over(y)[1] - 16; b.style.transform = `translate3d(${(x - b.w / 2).toFixed(1)}px,${(y - 22).toFixed(1)}px,0)`; boxes.push([x - b.w / 2, y - 15, x + b.w / 2, y + 15]);
      }
      for (const [k, b] of A) if (!up.has(k)) b.classList.remove('show'); return boxes;
    },
    machineHtml(key) {
      const m = (this.machines || []).find((q) => q.key === key); if (!m) return ''; const row = (n, v) => `<div><span>${n}</span><b>${esc(v)}</b></div>`, room = this.rooms.find((r) => r.id === m.room), b = (v, t) => `<button type="button" data-a="vac" data-v="${v}" data-id="${esc(m.e.robot)}">${t}</button>`; let html = `<h3>${esc(m.name)}</h3><small>${esc(m.t === 'vacuum' ? '' : room ? room.name || room.id : '')}</small><div class="rows">${row('Now', this.machineWord(m))}`;
      if (m.t === 'vacuum') return `${html}${m.battery !== null ? row('Battery', round(m.battery) + '%') + this.fill(m.battery) : ''}</div>${this.can && !m.missing && m.e.robot ? `<div class="modes">${m.state === 'cleaning' ? b('pause', 'Pause') : b('start', m.state === 'paused' ? 'Carry on' : 'Start cleaning')}${m.state === 'docked' ? '' : b('return_to_base', 'Back to its dock')}</div>` : ''}`;
      const left = this.leftOf(m); if (m.run && left !== null) html += row('Finishes about', this.when(m.end)); if (m.run && m.said) html += row('It says', m.said); if (m.run && m.since) html += row('Started', this.when(m.since)); if (!m.run && m.done) html += row('Finished', this.when(m.done));
      return `${html}</div>${this.isDone(m) ? `<div class="modes"><button type="button" data-a="emptied" data-v="${esc(m.key)}">Clear</button></div>` : ''}`;
    },
    // the ones in a room, in its panel
    machinesIn(r) { const L = r.out ? [] : (this.machines || []).filter((m) => m.room === r.id); return L.length ? `<div class="part rows">${L.map((m) => `<button type="button" data-a="app" data-v="${esc(m.key)}"><span>${esc(m.name)}</span><b>${esc(this.machineWord(m))} ›</b></button>`).join('')}</div>` : ''; },
    // is it out of its dock?
    roams(m) { return m.t === 'vacuum' && !m.missing && !!m.state && !['docked', 'off', 'unknown'].includes(m.state); },
    // a vacuum that's out isn't drawn in its dock; now: before the floors are drawn
    rove(now) {
      if (!this.house) return;
      // (which of the house's rooms its sensor means: the same name, or near enough)
      for (const m of this.machines || []) if (m.t === 'vacuum') { const w = plainName(m.roomSays), f = this.floors.find((q) => q.F.id === m.floor), R = f ? f.F.rooms : []; m.where = w && (R.find((r) => plainName(r.name || r.id) === w || r.id === w) || R.find((r) => { const n = plainName(r.name || r.id); return n.length > 2 && w.length > 2 && (n.includes(w) || w.includes(n)); }) || {}).id || null; }
      const on = new Set((this.machines || []).filter((m) => this.roams(m)).map((m) => m.floor + '/' + m.i)); for (const f of this.floors) { let was = false; (f.F.items || []).forEach((it, i) => { if (it.t !== 'vacuum') return; const go = on.has(f.F.id + '/' + i); if (!!it.roam === go) return; was = true; if (go) it.roam = 1; else delete it.roam; }); const g = was && !now && this.groups.find((q) => q.kind === 'floor' && q.f === f); if (g) { Mesh.coarse = this.simple; this.again(g, this.floorOf(f)); this.shKey = ''; } }
      const L = (this.machines || []).filter((m) => this.roams(m)), old = this.bots || []; this.bots = L.map((m) => ({...(old.find((b) => b.m.key === m.key) || {}), m})); for (const b of old) if (!L.some((m) => m.key === b.m.key)) this.scrap(b);
    },
    scrap(b) { if (b.g && this.gl) { this.gl.deleteBuffer(b.g.buf); this.gl.deleteVertexArray(b.g.vao); } b.g = null; },
    // where it can go in a room: clear of the walls and of what stands on the floor
    clearOf(f, r) {
      const L = (f.F.items || []).filter((it) => !it.out && !it.away && !it.ext && !it.cut && !OVERHEAD.includes(it.t) && inside(it.x, it.y, r.poly)).map((it) => { const b = HouseView.foot(it), a = (it.r || 0) * PI / 180; return b && {x: it.x, y: it.y, c: cos(a), s: sin(a), b}; }).filter(Boolean); Mesh.coarse = this.simple; const P = r.poly, R = .2;
      return (x, y) => { if (!inside(x, y, P)) return false; for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length], l = hypot(b[0] - a[0], b[1] - a[1]) || 1, t = clamp(((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / l / l); if (hypot(x - lerp(a[0], b[0], t), y - lerp(a[1], b[1], t)) < R + .1) return false; } return !L.some((q) => { const dx = x - q.x, dy = y - q.y, u = dx * q.c + dy * q.s, v = -dx * q.s + dy * q.c; return u > q.b[0] - R && u < q.b[2] + R && v > q.b[1] - R && v < q.b[3] + R; }); };
    },
    // the vacuums that are out, a little further on. (Only on the floor that's open; standing still where things don't move)
    roam(now) {
      let going = false; for (const b of this.bots || []) {
        const F = this.machineFloor(b.m); if (!F) { b.t = 0; continue; } const f = F.f, id = b.m.where || b.m.room, r = f.F.rooms.find((q) => q.id === id) || f.F.rooms.find((q) => q.id === b.m.room) || f.F.rooms[0]; if (b.r !== r) { b.r = r; b.free = this.clearOf(f, r); b.at = null; if (b.g) this.scrap(b); }
        if (!b.at) { const X = r.poly.map((p) => p[0]), Y = r.poly.map((p) => p[1]), x0 = min(...X), y0 = min(...Y), w = max(...X) - x0, h = max(...Y) - y0, mid = middle(r.poly); let best = null; for (let i = 0; i < 400; i++) { const x = x0 + (i % 20 + .5) / 20 * w, y = y0 + (floor(i / 20) + .5) / 20 * h; if (!b.free(x, y)) continue; const d = hypot(x - mid[0], y - mid[1]); if (!best || d < best.d) best = {d, x, y}; } b.stuck = !best; b.at = best ? [best.x, best.y] : mid.slice(0, 2); b.dir = hash(best ? best.x : 1, 7) * 6.28; b.put = false; }
        const moves = !this.still && !this.lag && !b.stuck && ['cleaning', 'returning'].includes(b.m.state); if (moves) { const dt = b.t ? min(now - b.t, 250) / 1000 : 0, step = .28 * dt; let x = b.at[0] + sin(b.dir) * step, y = b.at[1] - cos(b.dir) * step; if (step && !b.free(x, y)) { let ok = false; for (let i = 0; i < 24 && !ok; i++) { const d = b.dir + 1.2 + Math.random() * 3.9; if (b.free(b.at[0] + sin(d) * .12, b.at[1] - cos(d) * .12)) { b.dir = d; ok = true; } } x = b.at[0]; y = b.at[1]; } if (step) { b.at = [x, y]; b.put = false; } b.t = now; going = true; } else b.t = 0;
      } return going;
    },
    // each one's shape moved to where it is, for drawing with its floor
    drawBots() {
      const gl = this.gl, out = []; for (const b of this.bots || []) {
        const F = this.machineFloor(b.m); if (!F || !b.at) continue; if (!b.g) { const M = new Mesh(); M.room = b.r.i; robotShape(M, (F.f.F.items[b.m.i] || {}).c); b.v = Float32Array.from(M.v); b.g = this.group('bot', M, {}); b.to = new Float32Array(b.v); b.put = false; }
        if (!b.put) { const c = cos(b.dir), s = sin(b.dir), v = b.v, w = b.to; for (let i = 0; i < v.length; i += STRIDE) { w[i] = b.at[0] + v[i] * c - v[i + 1] * s; w[i + 1] = b.at[1] + v[i] * s + v[i + 1] * c; w[i + 3] = v[i + 3] * c - v[i + 4] * s; w[i + 4] = v[i + 3] * s + v[i + 4] * c; } gl.bindBuffer(gl.ARRAY_BUFFER, b.g.buf); gl.bufferSubData(gl.ARRAY_BUFFER, 0, w); b.put = true; }
        Object.assign(b.g, {off: F.off, open: F.open, alpha: F.alpha, light: F.light, tile: F.tile, seen: true, under: false}); out.push(b.g);
      } return out;
    },
    // --- cameras and doorbells ---
    // each one drawn: {it, f} (f: the floor it's on; none for the garden)
    camList() { const H = this.house; if (!H) return []; const at = (L, f) => (L || []).filter((it) => CAMERAS.includes(it.t) && it.id).map((it) => ({it, f})); return [...this.floors.flatMap((f) => at(f.F.items, f)), ...at((H.site || {}).items, null)]; },
    setCams(cams) {
      this.cams = cams; if (String(this.heating).startsWith('cam:') && !cams[this.heating.slice(4)]) this.heating = false;
      const ring = Object.entries(cams).filter(([, c]) => c.ring && isOn(c.ring)).map(([id]) => id), before = this.ringing || []; this.ringing = ring; for (const id of ring) if (!before.includes(id)) this.rung(id);
      // (an event's over after a while, without anything being said)
      clearTimeout(this.camT); const now = Date.now(), next = Object.values(cams).flatMap((c) => [...c.motion, ...(c.ring ? [c.ring] : [])]).map((q) => q.until).filter((u) => u > now); if (next.length) this.camT = setTimeout(() => { if (this.gone) return; this.setCams(this.cams); this.tell(); }, min(...next) - now + 50); this.watchOver(); this.wake();
    },
    camOn(id) { const c = this.cams[id]; return !!c && (c.motion.some(isOn) || !!c.ring && isOn(c.ring)); },
    // is it in this view? One on an outside wall or in the garden is with the whole house and a floor of its building; one indoors is with its own floor
    camSeen(c) { if (c.inn) { const g = this.groups.find((q) => q.kind === 'floor' && q.f === c.f); return !!g && g.seen && g.open.v > .5; } return this.view !== 'all'; },
    camSpot({it, f}) { const [x, y, z] = lensOf(it).at; let lift = 0; if (f && !it.out) lift = 0; const g = f && this.groups.find((q) => q.kind === 'floor' && q.f === f); if (f && (!g || !g.seen)) return null; const low = f && this.view !== 'house' && g.open.v > .5 && this.walls !== 'up' ? min(z, 1.1) : z, o = g ? g.off : [0, 0, 0]; return this.project([x + o[0], y + o[1], low + o[2] + lift]); },
    // the camera tapped
    camAt(x, y) { if (this.opt.plain || !this.VP) return null; let best = null; for (const c of this.covers) { if (!this.cams[c.it.id] || !this.camSeen(c)) continue; const L = lensOf(c.it), p = this.camSpot(c); if (!p || p[2] <= 0 || !c.it.post && this.view === 'house' && L.out[0] * (this.eye[0] - c.it.x) + L.out[1] * (this.eye[1] - c.it.y) < 0) continue; const d = hypot(p[0] - x, p[1] - y); if (d < 22 && (!best || d < best.d)) best = {d, id: c.it.id}; } return best && best.id; },
    // a mark over each one that sees something now
    moveMarks() {
      if (this.opt.plain) return; this.marks = this.marks || new Map(); const up = new Set();
      for (const c of this.covers) { const id = c.it.id, on = this.camOn(id) && this.camSeen(c), p = on && this.camSpot(c); if (!p || p[2] <= 0) continue; up.add(id); let m = this.marks.get(id); if (!m) { m = document.createElement('button'); m.type = 'button'; m.className = 'mk'; m.innerHTML = '<span><svg viewBox="0 0 24 24" aria-hidden="true"></svg></span>'; m.onclick = () => this.beside('cam:' + id); this.labs.append(m); this.marks.set(id, m); }
        const q = this.cams[id], ring = !!(q.ring && isOn(q.ring)), look = ring ? 'ring' : 'move'; if (m._was !== look) { m._was = look; m.classList.toggle('ring', ring); m.querySelector('svg').innerHTML = ring ? '<path d="M6 16h12l-1.6-2.5V10a4.4 4.4 0 0 0-8.8 0v3.5z"/><path d="M10.5 19h3"/>' : '<path d="M4 8h10v8H4z"/><path d="M14 11l6-3v8l-6-3"/>'; } m.setAttribute('aria-label', `${ring ? 'At the door' : 'Motion'}: ${c.it.name || id}. Show the camera`); m.classList.add('show'); m.style.transform = `translate3d(${clamp(p[0], 24, this.W - 24).toFixed(1)}px,${clamp(p[1] - 26, 24, this.H - 90).toFixed(1)}px,0)`; }
      for (const [id, m] of this.marks) if (!up.has(id)) m.classList.remove('show');
    },
    when(at) { if (!at) return 'None yet'; const d = new Date(at), t = d.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}), s = (n) => new Date(Date.now() - n * 864e5).toDateString(); return d.toDateString() === s(0) ? t : d.toDateString() === s(1) ? `Yesterday ${t}` : `${d.toLocaleDateString([], {day: 'numeric', month: 'short'})} ${t}`; },
    camHtml(id) {
      const c = this.cams[id], q = this.camList().find(({it}) => it.id === id); if (!c || !q) return '<h3>Camera</h3><small>Not chosen in Settings</small>'; const L = c.motion, W = L.map((m) => m.name.split(' ')); let same = 0; if (W.length > 1) while (W.every((w) => w.length > same + 1 && w[same] === W[0][same])) same++;
      const row = (n, m, now) => `<div><span>${esc(n)}</span><b>${m.missing ? 'Not available' : isOn(m) ? now : this.when(m.at)}</b></div>`;
      return `<h3>${esc(q.it.name || id)}</h3><small>${c.ring && isOn(c.ring) ? 'Someone’s at the door' : this.camOn(id) ? 'Motion now' : 'Nothing moving'}</small>${c.feed ? `<div class="feed" data-cam="${esc(id)}"></div>` : ''}<div class="rows">${c.ring ? row('Doorbell', c.ring, 'Now') : ''}${L.map((m, i) => row(L.length === 1 ? 'Last motion' : W[i].slice(same).join(' ').replace(/^./, (x) => x.toUpperCase()), m, 'Now')).join('')}</div>${c.feed && this.opt.watch ? `<div class="modes"><button type="button" data-a="watch" data-v="${esc(id)}">Watch live</button></div>` : ''}`;
    },
    // the picture in the panel: a new one about each second while it's open and on screen
    watch(id, box) {
      const w = this.eyeOn; if (!id) { if (w) { clearTimeout(w.t); w.end = true; this.eyeOn = null; } return; } const src = this.opt.picture; if (w && w.id === id) { box.append(w.el); return; } if (w) { clearTimeout(w.t); w.end = true; }
      const el = document.createElement('p'), me = this.eyeOn = {id, el}; el.textContent = src ? 'Getting the picture…' : 'The picture shows in Home Assistant'; box.append(el); if (!src) return;
      const next = () => {
        if (me.end || this.gone) return; if (document.hidden || !this.el.isConnected) { me.t = setTimeout(next, 1500); return; } const url = src(id, (this.cams[id] || {}).feed); if (!url) { me.t = setTimeout(next, 4000); return; }
        const im = new Image(); im.alt = 'The camera’s picture'; im.onload = () => { if (me.end) return; me.el.replaceWith(im); me.el = im; me.bad = 0; me.t = setTimeout(next, 1000); }; im.onerror = () => { if (me.end) return; me.bad = (me.bad || 0) + 1; if (me.bad > 1) { const p = document.createElement('p'); p.textContent = 'No picture from this camera just now'; me.el.replaceWith(p); me.el = p; } me.t = setTimeout(next, min(30, 3 * me.bad) * 1000); }; im.src = url;
      }; next();
    },
    energyHtml() {
      const E = this.energy, row = (n, v, sub) => `<div><span>${esc(n)}${sub ? `<small>${sub}</small>` : ''}</span><b>${v}</b></div>`, way = (v, a, b, no = 'Idle') => v === null ? 'Not available' : abs(v) < 20 ? no : v > 0 ? a : b, w = (q) => this.watt(q.power === null ? null : abs(q.power)), of = (t) => E.items.filter((q) => q.t === t), R = {
        solar: (q) => row(q.name, this.watt(q.power)), grid: (q) => row(q.name, w(q), way(q.power, 'Importing', 'Exporting')), car: (q) => row(q.name, w(q), way(q.power, 'Charging', 'Discharging', 'Not charging')),
        battery: (q) => row(q.name, [q.level === null ? '' : round(q.level) + '%', q.has.power ? w(q) : ''].filter(Boolean).join(' · ') || '–', q.has.power ? way(q.power, 'Discharging', 'Charging') : '') + this.fill(q.level)};
      return `<h3>Energy</h3><div class="rows">${of('solar').map(R.solar).join('')}${of('solar').length > 1 ? row('All solar', this.watt(E.solar)) : ''}${of('battery').map(R.battery).join('')}${of('grid').map(R.grid).join('')}${E.has.home ? row('House', this.watt(E.home)) : ''}${of('car').map(R.car).join('')}${Object.entries(this.ev || {}).map(([id, c]) => `<button type="button" data-a="car" data-v="${esc(id)}"><span>${esc(this.carName(id))}</span><b>${[c.level === null ? '' : round(c.level) + '%', c.charging ? 'charging' : ''].filter(Boolean).join(' · ')} ›</b></button>`).join('')}</div>${this.flowHtml()}`;
    },
    // the readings as a picture: what's sending power where, all by way of the house. (Dots run along each line the way it's
    // going, faster for more; standing still, the arrows still say which way)
    // Solar's along the top, the grid on the left, batteries down the right and cars along the bottom: up to three of each, any more together
    flowHtml() {
      const F = HouseView.flows(this.energy); if (!F) return ''; const W = 292, X = W / 2, idle = 'rgba(120,135,150,.4)', cut = (t, n) => esc(t.length > n ? t.slice(0, n - 1).trim() + '…' : t), of = (t) => { const L = F.items.filter((q) => q.t === t), P = L.slice(2).map((q) => q.v).filter((v) => v !== null); return L.length > 3 ? [L[0], L[1], {t, name: `${L.length - 2} more`, has: {power: true}, v: P.length ? P.reduce((a, b) => a + b, 0) : null, level: null}] : L; };
      const K = {solar: ['#f0a020', '<circle cx="12" cy="12" r="3.6"/><path d="M12 4.5v2M12 17.5v2M4.5 12h2M17.5 12h2M6.7 6.7l1.4 1.4M15.9 15.9l1.4 1.4M17.3 6.7l-1.4 1.4M8.1 15.9l-1.4 1.4"/>'], grid: ['#5b84e8', '<path d="M9 20l2-15h2l2 15M7.5 9h9M6.5 13h11M10 13l4.5 7M14 13l-4.5 7"/>'], battery: ['#22a75a', '<rect x="8" y="6" width="8" height="13" rx="1.5"/><path d="M10.5 4h3M10 15.5h4M10 12.5h4"/>'], car: ['#12a5b8', '<path d="M5 16v-4l1.8-4.5h10.4L19 12v4zM5 12h14M7.5 16v2M16.5 16v2"/>']};
      const [T, G, B, C] = ['solar', 'grid', 'battery', 'car'].map(of), tight = B.length > 2, xs = (n) => n === 1 ? [X] : n === 2 ? (tight ? [70, 170] : [88, 204]) : tight ? [32, 105, 178] : [44, X, 248], half = max(0, B.length - 1) * 52, top = T.length > 1 ? 48 : 32, Y = T.length ? max(top + 92, top + (T.length > 1 ? 84 : 50) + half) : max(36, 32 + half), low = Y + max(92, half ? half + 96 : 0), end = max(C.length ? low + (C.length > 1 ? 52 : 34) : 0, B.length ? Y + half + (B.length > 1 ? 64 : 52) : 0, G.length ? Y + 52 : 0, Y + 38);
      const node = (x, y, r, c, icon, v, ring = '') => `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="${c}" stroke-width="2.5"${ring}/><svg x="${x - 11}" y="${y - r + 4}" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${icon}</svg><text x="${x}" y="${y + 13}" text-anchor="middle">${v}</text>`, name = (x, y, t, at = 'middle') => `<text class="nm" x="${x}" y="${y}" text-anchor="${at}">${t}</text>`, f1 = (v) => +v.toFixed(1);
      let lines = '', nodes = ''; const put = (q, x, y, side) => {
        const [c, icon] = K[q.t], on = q.v !== null && abs(q.v) >= 20, up = side === 'top' ? 1 : side === 'low' ? -1 : 0, in_ = side === 'left' ? 1 : side === 'right' ? -1 : 0, a = [x + in_ * 32, y + up * 32], b = [X - in_ * 36, Y - up * 36], m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; let P = up ? [a, [a[0], m[1]], [b[0], m[1]], b] : [a, [m[0], a[1]], [m[0], b[1]], b]; if (q.v < 0) P.reverse();
        const line = `M${P[0]}C${P[1]} ${P[2]} ${P[3]}`, e = [0, 1].map((k) => (P[0][k] + 3 * P[1][k] + 3 * P[2][k] + P[3][k]) / 8), d = unit([P[3][0] + P[2][0] - P[1][0] - P[0][0], P[3][1] + P[2][1] - P[1][1] - P[0][1], 0]), tip = (f, s) => `${f1(e[0] + d[0] * f - d[1] * s)} ${f1(e[1] + d[1] * f + d[0] * s)}`;
        lines += `<path d="${line}" stroke="${on ? c : idle}" stroke-width="2" opacity="${on ? .35 : 1}"/>${on ? `<path class="go" data-s="${abs(q.v) < 500 ? 1100 : abs(q.v) < 2000 ? 700 : 400}" d="${line}" stroke="${c}"/><path d="M${tip(-3, 5)}L${tip(4, 0)}L${tip(-3, -5)}" stroke="${c}" stroke-width="2.5"/>` : ''}`;
        const L = q.level, len = 2 * PI * 30; nodes += (L !== null ? `<circle cx="${x}" cy="${y}" r="30" fill="none" stroke="${idle}" stroke-width="2.5"/>` : '') + node(x, y, 30, c, icon, q.has.power ? this.watt(q.v === null ? null : abs(q.v)) : '', L !== null ? ` stroke-dasharray="${f1(len * clamp(L, 0, 100) / 100)} ${f1(len)}" transform="rotate(-90 ${x} ${y})"` : '');
        const t = q.alone && q.name === 'Car charger' ? 'Car' : q.name, pct = L !== null ? round(L) + '%' : '';
        if (up) nodes += q.alone ? name(x + 38, y + 4, cut(t, 16), 'start') : name(x, up > 0 ? y - 38 : y + 46, cut(t, tight ? 11 : 13)); else if (side === 'left') nodes += t.length > 10 ? name(1, y + 46, cut(t, 16), 'start') : name(x, y + 46, cut(t, 16)); else { const one = pct && (t + pct).length < 11 ? `${t} ${pct}` : t; nodes += one.length > 11 ? name(W - 1, y + 46, cut(one, 16), 'end') : name(x, y + 46, esc(one)); if (pct && one === t) nodes += name(x, y + 60, pct); }
      };
      T.forEach((q, i) => put(q, xs(T.length)[i], top, 'top')); G.slice(0, 1).forEach((q) => put(q, 36, Y, 'left')); B.forEach((q, i) => put(q, W - 36, Y - half + i * 104, 'right')); C.forEach((q, i) => put(q, xs(C.length)[i], low, 'low'));
      const said = [...T, ...G, ...B, ...C].filter((q) => q.v !== null).map((q) => `${q.name} ${abs(q.v) < 20 ? 'idle' : `${this.watt(abs(q.v))} ${q.v > 0 ? 'to' : 'from'} the house`}`).join(', '), pad = B.some((q) => q.level !== null && (q.name + round(q.level)).length > 9) && B.length === 1 && !C.length ? 12 : 0;
      return `<svg class="flow${this.still ? ' still' : ''}" viewBox="0 0 ${W} ${end + pad}" role="img" aria-label="Power flow: ${esc(said)}"><g fill="none" stroke-linecap="round" stroke-linejoin="round">${lines}</g>${nodes}${node(X, Y, 34, 'currentColor', '<path d="M4.5 11.5L12 5l7.5 6.5M6.5 10v8.5h11V10M10.5 18.5v-5h3v5"/>', this.watt(F.home))}</svg>`;
    },
    carName(id) { const it = (((this.house || {}).site || {}).items || []).find((q) => q.id === id); return it && it.name || id; },
    // a battery's charge as a bar in a panel
    fill(level) { return level === null ? '' : `<div style="min-height:0;height:10px;margin:2px 0 8px;border-radius:5px;overflow:hidden;background:rgba(120,135,150,.25)"><span style="display:block;height:100%;width:${clamp(level, 0, 100)}%;background:${level < 10 ? '#e5443a' : level < 20 ? '#e08a14' : '#22a75a'}"></span></div>`; },
    carHtml(id) {
      const c = this.ev[id]; if (!c) return ''; const row = (n, v) => `<div><span>${n}</span><b>${esc(v)}</b></div>`, away = (this.here || {})[id] === false, word = c.charging ? 'Charging' : c.said && c.said !== 'off' && c.said !== 'false' ? c.said.replace(/^./, (q) => q.toUpperCase()) : 'Not charging';
      // (its sensors' names without what they all start with: the car's own)
      const all = this.things['car:' + id] || [], W = all.map((x) => x.name.split(' ')); let same = 0; if (W.length > 1) while (W.every((w) => w.length > same + 1 && w[same] === W[0][same])) same++; for (const x of all) if (same && !x.cut) { x.name = x.name.split(' ').slice(same).join(' ').replace(/^./, (q) => q.toUpperCase()); x.cut = true; }
      return `<h3>${esc(this.carName(id))}</h3><small>${away ? 'Away' : 'At home'}</small><div class="rows">${c.has.level ? row('Battery', c.level === null ? 'Not available' : round(c.level) + '%') : ''}${this.fill(c.level)}${c.has.charging || c.has.power ? row(c.charging === null ? 'Charging' : word, c.charging === null ? 'Not available' : c.power !== null && (c.charging || abs(c.power) > 50) ? this.watt(abs(c.power)) : c.charging ? '' : '–') : ''}</div>${this.thingsHtml({id: 'car:' + id})}`;
    },
    word(x) {
      if (x.missing) return 'Not available'; const on = x.s === 'on';
      if (x.d === 'sensor') { if (x.k === 'timestamp') { const w = new Date(x.s); if (isFinite(w)) return w.toLocaleString([], {weekday: 'short', hour: '2-digit', minute: '2-digit'}); } const v = num(x.s), n = v !== null && /^-?[\d.]+$/.test(x.s) ? round(v * 10) / 10 : null, t = n === null ? x.s : x.u && abs(n) >= 1000 ? n.toLocaleString() : String(n); return x.u === '°C' || x.u === '°F' ? t + '°' : x.u ? t + (x.u === '%' ? '' : ' ') + x.u : t; }
      if (x.d === 'binary_sensor') return OPENS.includes(x.k) ? (on ? 'Open' : 'Closed') : BUSY.includes(x.k) ? (on ? 'Detected' : 'Clear') : x.k === 'battery' ? (on ? 'Low' : 'OK') : x.k === 'plug' ? (on ? 'Plugged in' : 'Unplugged') : x.k === 'battery_charging' ? (on ? 'Charging' : 'Not charging') : x.k === 'lock' ? (on ? 'Unlocked' : 'Locked') : BAD[x.k] ? (on ? BAD[x.k] : 'OK') : on ? 'On' : 'Off';
      const W = {home: 'Home', not_home: 'Away', open: 'Open', closed: 'Closed', opening: 'Opening', closing: 'Closing', locked: 'Locked', unlocked: 'Unlocked', on: 'On', off: 'Off', playing: 'Playing', paused: 'Paused', idle: 'Idle', standby: 'Off'}; return W[x.s] || String(x.s ?? '').replace(/_/g, ' ');
    },
    thingsHtml(r) {
      const L = (this.things[r.id] || []).map((x) => this.seen(x)), b = (id, a, v, t, on) => `<button type="button" data-a="${a}" data-v="${v}" data-id="${esc(id)}"${on === undefined ? '' : ` aria-pressed="${on}"`}>${t}</button>`, facts = [], more = [], scenes = [];
      const sw = (x, on) => `<button type="button" class="sw" role="switch" aria-checked="${on}" aria-label="${esc(x.name)}" data-a="onoff" data-v="${on ? 0 : 1}" data-id="${esc(x.id)}"></button>`;
      for (const x of L) {
        if (x.d === 'scene') { if (this.can) scenes.push(b(x.id, 'scene', '', esc(x.name))); continue; }
        const can = this.can && !x.missing, w = this.word(x);
        if (x.d === 'cover' && can) { const ask = SHUTS.includes(x.k), sure = this.sure === x.id; more.push(`<div class="part"><div class="hd"><span>${esc(x.name)}</span><small data-pct="${esc(x.id)}">${x.pos !== null ? x.pos + '% open' : w}</small></div>${x.pos !== null && x.feat & 4 ? `<input type="range" min="0" max="100" value="${x.pos}" data-rng="pos" data-id="${esc(x.id)}" aria-label="${esc(x.name)}: how far open">` : ''}<div class="modes">${b(x.id, 'cover', 'open', ask && sure ? 'Tap again to open' : 'Open')}${x.feat & 8 ? b(x.id, 'cover', 'stop', 'Stop') : ''}${b(x.id, 'cover', 'close', 'Close')}</div></div>`); }
        else if (x.d === 'media_player' && can) { const on = !['off', 'standby'].includes(x.s); more.push(`<div class="part"><div class="hd"><span>${esc(x.name)}</span>${x.feat & 384 ? sw(x, on) : `<small>${w}</small>`}</div>${on && x.title ? `<small>${esc(x.title)}</small>` : ''}${on && x.feat & 16385 ? `<div class="modes">${b(x.id, 'play', '', x.s === 'playing' ? 'Pause' : 'Play')}</div>` : ''}${on && x.vol !== null && x.feat & 4 ? `<div class="hd"><small>Volume</small><small data-pct="${esc(x.id)}">${x.vol}%</small></div><input type="range" min="0" max="100" value="${x.vol}" data-rng="vol" data-id="${esc(x.id)}" aria-label="${esc(x.name)}: volume">` : ''}</div>`); }
        else if (x.d === 'fan' && can) facts.push(`<div><span>${esc(x.name)}</span>${sw(x, x.s === 'on')}</div>`);
        else facts.push(`<div><span>${esc(x.name)}</span><b class="${x.d === 'binary_sensor' && x.s === 'on' && BAD[x.k] ? 'bad' : ''}">${esc(w)}</b></div>`);
      }
      return (facts.length ? `<div class="part rows">${facts.join('')}</div>` : '') + more.join('') + (scenes.length ? `<div class="part"><div class="modes">${scenes.join('')}</div></div>` : '');
    },
    // a light's colours: whites if it has them, and colours
    colourHtml(l) {
      const W = l.temps ? [['Warm white', '#ffc98a', l.temps[0]], ['White', '#fff1de', clamp(3500, ...l.temps)], ['Cool white', '#e3edff', l.temps[1]]] : [], C = l.colour ? [['Red', [255, 60, 40]], ['Orange', [255, 140, 30]], ['Green', [60, 220, 90]], ['Blue', [50, 110, 255]], ['Purple', [170, 70, 255]]] : [];
      return W.length + C.length ? `<li class="cols" role="group" aria-label="${esc(l.name)}: colour">${W.map(([n, c, k]) => `<button type="button" style="--s:${c}" data-a="kelvin" data-v="${round(k)}" data-id="${esc(l.id)}" aria-label="${n}" title="${n}"></button>`).join('')}${C.map(([n, c]) => `<button type="button" style="--s:${css(c)}" data-a="rgb" data-v="${c.join()}" data-id="${esc(l.id)}" aria-label="${n}" title="${n}"></button>`).join('')}</li>` : '';
    },
    // an air conditioner's fan, swing and presets
    extrasHtml(c) { if (!this.can || c.mode === 'off' || c.missing) return ''; const P = [['fan', 'Fan'], ['swing', 'Swing'], ['preset', 'Preset']].filter(([k]) => (c[k + 's'] || []).length > 1); return P.length ? `<div class="picks">${P.map(([k, n]) => `<label>${n}<select data-set="${k}" data-id="${esc(c.id)}">${c[k + 's'].map((v) => `<option value="${esc(v)}"${v === c[k] ? ' selected' : ''}>${esc(v.replace(/_/g, ' ').replace(/^./, (q) => q.toUpperCase()))}</option>`).join('')}</select></label>`).join('')}</div>` : ''; },
    chosen({set, id}, v) { this.expect(id, {...this.asked(id), [set]: v}); this.ask('climate', `set_${set}_mode`, {entity_id: id, [`${set}_mode`]: v}); },
    asked(id) { const {timer, ...q} = this.pend[id] || {}; return q; },
    slid({rng, id}, v) { if (rng === 'pos') { this.expect(id, {pos: v}); this.ask('cover', 'set_cover_position', {entity_id: id, position: v}); } else { this.expect(id, {vol: v}); this.ask('media_player', 'volume_set', {entity_id: id, volume_level: v / 100}); } },
    // the buttons above; true if it was one of them
    pressMore({a, id, v}) {
      if (a === 'app') { this.beside('app:' + v); return true; } if (a === 'emptied') { const m = this.machines.find((q) => q.key === v); if (m) clearDone(m); this.heating = false; this.tell(); this.wake(); return true; }
      if (a === 'vac') { if (this.can) this.ask('vacuum', v, {entity_id: id}); return true; }
      if (a === 'watch') { this.opt.watch?.((this.cams[v] || {}).feed); return true; }
      if (a === 'car') { this.heating = 'car:' + v; this.tell(); return true; }
      if (a === 'alert') { const q = this.alerts[+v]; if (q && q.cam) { this.heating = 'cam:' + q.cam; this.tell(); this.wake(); return true; } const r = q && this.rooms.find((x) => x.id === q.room); if (r) this.pick(r.id, r.F.id || this.view); return true; }
      if (!this.can) return false; const x = Object.values(this.things).flat().find((q) => q.id === id);
      if (a === 'kelvin') this.ask('light', 'turn_on', {entity_id: id, color_temp_kelvin: +v}); else if (a === 'rgb') this.ask('light', 'turn_on', {entity_id: id, rgb_color: v.split(',').map(Number)});
      else if (a === 'scene') this.ask('scene', 'turn_on', {entity_id: id}); else if (a === 'play') this.ask('media_player', 'media_play_pause', {entity_id: id});
      else if (a === 'onoff') { this.expect(id, {s: v === '1' ? 'on' : 'off'}); this.ask(id.split('.')[0], v === '1' ? 'turn_on' : 'turn_off', {entity_id: id}); }
      else if (a === 'cover') {
        // (a garage door or a gate isn't opened by one stray tap)
        if (v === 'open' && x && SHUTS.includes(x.k) && this.sure !== id) { this.sure = id; clearTimeout(this.sureT); this.sureT = setTimeout(() => { this.sure = null; this.tell(); }, 4000); this.tell(); return true; }
        this.sure = null; this.expect(id, {s: {open: 'opening', close: 'closing', stop: x ? x.s : ''}[v]}); this.ask('cover', `${v}_cover`, {entity_id: id});
      } else return false; return true;
    },
  });
  // How big a piece is as drawn, at r 0 round its own place: [x0, y0, x1, y1, top], or null (for the add-on's editor)
  HouseView.foot = (it) => { Mesh.coarse = false; if (!PIECES[it.t]) return null; if (it.t === 'fairylights') return [-.3, -.3, .3, .3, 1]; const M = new Mesh(); furniture(M, {...it, r: 0, x: 0, y: 0, ...(Array.isArray(it.to) ? {to: [it.to[0] - it.x, it.to[1] - it.y, it.to[2]]} : {}), light: -1}, {height: 2.45}); const b = [1e9, 1e9, -1e9, -1e9, 0]; const V = M.v; for (let i = 0; i < V.length; i += STRIDE) { const x = V[i], y = V[i + 1]; b[0] = min(b[0], x); b[1] = min(b[1], y); b[2] = max(b[2], x); b[3] = max(b[3], y); b[4] = max(b[4], V[i + 2]); } M.done(); return b[2] < b[0] ? null : b; };
  HouseView.floors = Object.fromEntries(Object.entries(FLOORS).map(([k, v]) => [k, v[0]]));
  /* Whether a house can be drawn, before it's kept: all of it is made, but not shown.
   * {error: what went wrong or null, unknown: [what's in it that this version leaves out]} */
  HouseView.treeNow = treeNow;
  // is it between two times of day, round midnight too?
  HouseView.inHours = (from, to, at = new Date()) => { const m = (s) => { const [h, q] = String(s || '').split(':').map(Number); return h * 60 + q; }, a = m(from), b = m(to), n = at.getHours() * 60 + at.getMinutes(); return isFinite(a) && isFinite(b) && a !== b && (a < b ? n >= a && n < b : n >= a || n < b); };
  HouseView.trial = (house) => {
    const nil = () => {}, gl = new Proxy({}, {get: (o, k) => typeof k === 'string' && /^[A-Z_0-9]+$/.test(k) ? 1 : () => ({})}), v = Object.create(HouseView.prototype), unknown = new Set();
    Object.assign(v, {gl, cv: {setAttribute: nil}, groups: [], links: [], moving: new Map(), things: {}, lights: {}, here: {}, climate: {}, pages: {}, alerts: [], opt: {}, view: 'house', sel: null, buttons: nil, names: nil, goal: nil, tell: nil, wake: nil});
    try {
      const all = [house, ...(house.outbuildings || [])], ROOFS = ['gable', 'hip', 'flat', 'lean', 'frontgable', 'chimney', 'solar', 'rooflight'];
      for (const it of [...all.flatMap((B) => B.floors.flatMap((F) => F.items || [])), ...((house.site || {}).items || [])]) if (!PIECES[it.t]) unknown.add(String(it.t)); for (const r of all.flatMap((B) => B.roofs || [])) if (!ROOFS.includes(r.t)) unknown.add(`${r.t} roof`);
      v.putHouse(house); const bad = v.groups.find((g) => g.box && !g.box.every(Number.isFinite)); if (bad) throw Error(`part of ${bad.f ? bad.f.F.name || bad.f.F.id : 'the garden'} has no size or place`);
      return {error: null, unknown: [...unknown]};
    } catch (e) { return {error: String(e.message || e).slice(0, 160), unknown: [...unknown]}; }
  };
  // ---------- the weather, and the time ----------
  // What each of Home Assistant's conditions is called, its picture, how grey the sky is (0 to 1) and what falls
  const SKY = {
    sunny: ['Sunny', 'sun', 0], 'clear-night': ['Clear', 'moon', 0], partlycloudy: ['Partly cloudy', 'part', .3], cloudy: ['Cloudy', 'cloud', .75], fog: ['Fog', 'fog', .8, 'fog'], windy: ['Windy', 'wind', .1], 'windy-variant': ['Windy', 'wind', .45],
    rainy: ['Rain', 'rain', .8, 'rain'], pouring: ['Heavy rain', 'rain', 1, 'rain hard'], lightning: ['Thunder', 'bolt', 1, 'bolt'], 'lightning-rainy': ['Thunderstorm', 'bolt', 1, 'rain hard bolt'], snowy: ['Snow', 'snow', .7, 'snow'], 'snowy-rainy': ['Sleet', 'snow', .85, 'rain snow'], hail: ['Hail', 'snow', .9, 'rain hail'], exceptional: ['Severe weather', 'wind', .5],
  };
  const CLOUD = '<path d="M7 16.5a4 4 0 0 1-.3-8A5.5 5.5 0 0 1 17 8.700a3.9 3.9 0 0 1 .3 7.800z"/>', WICON = {
    sun: '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.500v2M12 19.500v2M2.5 12h2M19.5 12h2M5.3 5.300l1.4 1.400M17.3 17.300l1.4 1.400M5.3 18.700l1.4-1.400M17.3 6.700l1.4-1.4"/>', moon: '<path d="M19.5 14.500A8 8 0 0 1 9.5 4.500a8 8 0 1 0 10 10z"/>', cloud: CLOUD, part: '<path d="M8 5.500a4 4 0 0 1 6.5-1M5.5 3.500L4.3 2.300M10.5 1.500V.5M3 7.500H1.5"/><g transform="translate(1 3)">' + CLOUD + '</g>',
    rain: '<g transform="translate(0 -2.5)">' + CLOUD + '</g><path d="M8 17.500l-1 3M12.5 17.500l-1 3M17 17.500l-1 3"/>', snow: '<g transform="translate(0 -2.5)">' + CLOUD + '</g><path d="M8 18v.1M12 20.500v.1M16 18v.1" stroke-width="2.6"/>', bolt: '<g transform="translate(0 -2.5)">' + CLOUD + '</g><path d="M12.5 14l-2.5 4h4l-2.5 4"/>', fog: '<g transform="translate(0 -3.5)">' + CLOUD + '</g><path d="M5 17h14M7.5 20.500h9"/>', wind: '<path d="M3 9h11a2.7 2.7 0 1 0-2.6-3.400M3 13h15.500a2.7 2.7 0 1 1-2.6 3.400M3 17h8"/>',
  };
  // which weather entity: 'off', 'auto' (as src/weather.py picks it) or one that's named
  HouseView.weatherId = (set, states) => {
    if (set === 'off') return null; if (/^weather\./.test(set || '')) return set;
    const L = Object.keys(states || {}).filter((e) => e.startsWith('weather.') && !['unknown', 'unavailable'].includes(states[e].state)).sort(); return ['weather.home', 'weather.forecast_home'].find((e) => L.includes(e)) || L[0] || null;
  };
  HouseView.weatherFrom = (st) => { if (!st || !st.state || st.state === 'unknown' || st.state === 'unavailable') return null; const t = (st.attributes || {}).temperature; return {is: st.state, temp: typeof t === 'number' && isFinite(t) ? round(t) : null}; };
  // the time and date, as this person's Home Assistant writes them (locale: hass.locale; zone: the house's own)
  HouseView.timeNow = (at, locale, zone) => {
    const l = locale || {}, nav = navigator.language || 'en-GB', base = (s) => String(s).split('-')[0]; let lang = !l.language || l.language === base(nav) ? nav : l.language; if (lang === 'en') lang = 'en-GB';
    const tz = l.time_zone === 'server' && zone ? {timeZone: zone} : {}, h = l.time_format === '12' ? {hour12: true, hour: 'numeric'} : l.time_format === '24' ? {hourCycle: 'h23', hour: '2-digit'} : {hour: 'numeric'}, say = (g, o) => { try { return new Intl.DateTimeFormat(g, {...o, ...tz}).format(at); } catch (e) { return new Intl.DateTimeFormat(undefined, o).format(at); } };
    return [say(lang, {...h, minute: '2-digit'}), say(l.date_format === 'DMY' && base(lang) === 'en' ? 'en-GB' : l.date_format === 'MDY' && base(lang) === 'en' ? 'en-US' : lang, {weekday: 'long', day: 'numeric', month: 'long'})];
  };
  // What falls is a small picture, repeated, that the browser slides over the house: nothing's worked out for
  // each frame, so it's light on phones. Each joins up with itself at its edges.
  const TILES = {};
  const tile = (kind) => {
    if (TILES[kind]) return TILES[kind]; const [w, h, n] = {rain: [160, 800, 40], hail: [220, 440, 34], snow: [300, 600, 54], fog: [1200, 420, 16]}[kind], c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); let s = 7; const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
    for (let i = 0; i < n; i++) {
      const X = rnd() * w, Y = rnd() * h, q = rnd(); for (const dx of [-w, 0, w]) for (const dy of kind === 'fog' ? [0] : [-h, 0, h]) {
        const a = X + dx, b = Y + dy; if (kind === 'rain') { const l = 26 + q * 34, g = x.createLinearGradient(a, b, a - l / 5, b + l); g.addColorStop(0, 'rgba(235,243,252,0)'); g.addColorStop(1, `rgba(235,243,252,${.4 + q * .35})`); x.strokeStyle = g; x.lineWidth = 1.1 + q * .5; x.beginPath(); x.moveTo(a, b); x.lineTo(a - l / 5, b + l); x.stroke(); }
        else if (kind === 'fog') { const r = 130 + q * 130, g = x.createRadialGradient(a, b, 0, a, b, r); g.addColorStop(0, 'rgba(232,236,240,.3)'); g.addColorStop(1, 'rgba(232,236,240,0)'); x.fillStyle = g; x.fillRect(a - r, b - r, r * 2, r * 2); }
        else { const r = kind === 'hail' ? 1.4 + q : 1.5 + q * 2; x.fillStyle = `rgba(255,255,255,${.7 + q * .3})`; x.beginPath(); x.arc(a, b, r, 0, 7); x.fill(); }
      }
    }
    return TILES[kind] = {w, h, src: `url(${c.toDataURL()})`};
  };
  Object.assign(HouseView.prototype, {
    // w: {is: Home Assistant's condition, temp}, or null for none
    setWeather(w) {
      const k = JSON.stringify(w || null); if (k === this.wxWas) return; this.wxWas = k; const s = w && (SKY[w.is] || [w.is, 'cloud', .5]), what = (s && s[3]) || ''; this.wx = w || null; this.grey.t = s ? s[2] : 0; this.snow.t = /snow/.test(what) ? 1 : 0;
      const el = this.root.querySelector('.wx'); if (what !== this.falls) {
        this.falls = what; el.className = 'wx ' + what; const lay = (kind, k, t, o) => { const q = tile(kind), W = round(q.w * k), H = round(q.h * k), side = kind === 'fog'; return `<i class="${kind}" style="background-image:${q.src};background-size:${W}px ${H}px;opacity:${o};--x:${side ? W : kind === 'rain' ? -W : 0}px;--y:${side ? 0 : H}px;top:${side ? 0 : -H}px;left:${-W}px;right:${-W}px;animation-duration:${t}s,7s"></i>`; }, has = (q) => what.includes(q), L = [];
        if (has('rain') && !has('hail')) { const hard = has('hard'); L.push(lay('rain', 1, .62, hard ? .95 : .7), lay('rain', .72, .68, hard ? .8 : .5)); if (hard) L.push(lay('rain', 1.25, .6, .8)); } if (has('hail')) L.push(lay('hail', 1, .5, .9), lay('hail', .7, .55, .7)); if (has('snow')) L.push(lay('snow', 1, 9, .95), lay('snow', .66, 11, .8), lay('snow', .42, 13, .65)); if (has('fog')) L.push(lay('fog', 1.3, 80, .9), lay('fog', 1, 130, .8));
        el.innerHTML = L.join('') + (has('bolt') ? '<b></b>' : '');
      }
      this.falling(); this.sayNow(); this.wake();
    },
    // (it falls on the whole house: not through the rooms of an open floor. Nothing moves while it isn't seen)
    falling() { const on = !!this.falls && !this.simple && this.view === 'house' && !this.shaded; this.root.querySelector('.wx').classList.toggle('on', on); },
    // c: {locale, zone} to show the time and date, or null
    setClock(c) { const k = JSON.stringify(c || null); if (k === this.clockWas) return; this.clockWas = k; this.clock = c || null; this.sayNow(); },
    sayNow() {
      clearTimeout(this.nowT); if (this.gone) return; const el = this.root.querySelector('.now'), w = this.wx, c = this.clock, s = w && (SKY[w.is] || [w.is, 'cloud']); let html = '';
      if (c) { const [t, d] = HouseView.timeNow(new Date(), c.locale, c.zone); html = `<b>${esc(t)}</b><span>${esc(d)}</span>`; this.nowT = setTimeout(() => this.sayNow(), 60050 - Date.now() % 60000); }
      if (w) html += `<span class="w"><svg viewBox="0 0 24 24" aria-hidden="true">${WICON[s[1]]}</svg>${w.temp === null ? '' : `${w.temp}° · `}${esc(s[0])}</span>`;
      if (html !== this.nowWas) { this.nowWas = html; el.innerHTML = html; el.hidden = !html; this.nowBox = html ? [0, 0, el.offsetLeft + el.offsetWidth + 6, el.offsetTop + el.offsetHeight + 4] : null; this.wake(); }
    },
  });
  window.HouseView = HouseView;

  // ---------- which rooms are lit ----------
  // rooms: {room id: [entity ids]}; states: as Home Assistant has them, {entity id: {state, attributes}}
  function roomLights(rooms, states) {
    const out = {};
    for (const [id, list] of Object.entries(rooms || {})) {
      const lights = (list || []).map((e) => { const st = (states || {})[e], a = (st && st.attributes) || {}, on = !!st && st.state === 'on', b = a.brightness, rgb = Array.isArray(a.rgb_color) && a.rgb_color.length === 3 ? a.rgb_color : [255, 196, 120]; const cm = a.supported_color_modes || []; return {id: e, temps: cm.includes('color_temp') ? [a.min_color_temp_kelvin || 2200, a.max_color_temp_kelvin || 6500] : null, colour: cm.some((m) => ['hs', 'rgb', 'xy', 'rgbw', 'rgbww'].includes(m)), dim: e.startsWith('light.') && (b !== undefined && b !== null || (a.supported_color_modes || []).some((m) => m !== 'onoff')), name: a.friendly_name || e, on, missing: !st || st.state === 'unavailable', rgb, pct: on && b ? max(1, round(b / 255 * 100)) : 0, level: on ? (b ? .3 + .7 * b / 255 : 1) : 0}; });
      const on = lights.filter((l) => l.on), sum = on.reduce((t, l) => t + l.level, 0);
      out[id] = {lights, level: on.length ? min(1, max(...on.map((l) => l.level)) + .06 * (on.length - 1)) : 0, rgb: on.length ? [0, 1, 2].map((i) => on.reduce((t, l) => t + l.rgb[i] * l.level, 0) / sum) : null};
    }
    return out;
  }
  HouseView.roomLights = roomLights;
  // cars: {a car's id in the house file: the entity that says it's home}. What isn't known just now is
  // left out, so it stays as it was
  HouseView.whatsHome = (cars, states) => {
    const out = {}; for (const [id, e] of Object.entries(cars || {})) { const st = (states || {})[e], s = st && st.state; if (s && s !== 'unknown' && s !== 'unavailable') out[id] = s === 'home' || s === 'on'; } return out;
  };
  // the thermostats, by where they are: {'*' (the whole house) or a room's id: [{id, name, mode, modes...}]}
  HouseView.placeClimate = (climate, states) => {
    const out = {}, num = (v) => typeof v === 'number' && isFinite(v) ? v : null;
    for (const [e, place] of Object.entries(climate || {})) { const st = (states || {})[e], a = (st && st.attributes) || {}; (out[place] = out[place] || []).push({id: e, name: a.friendly_name || e, missing: !st || st.state === 'unavailable' || st.state === 'unknown', mode: st ? st.state : null, modes: Array.isArray(a.hvac_modes) ? a.hvac_modes : [], action: a.hvac_action || null, now: num(a.current_temperature), t: num(a.temperature), fan: a.fan_mode ?? null, fans: a.fan_modes || [], swing: a.swing_mode ?? null, swings: a.swing_modes || [], preset: a.preset_mode ?? null, presets: a.preset_modes || [], lo: num(a.target_temp_low), hi: num(a.target_temp_high), min: num(a.min_temp) ?? 5, max: num(a.max_temp) ?? 35, step: num(a.target_temp_step) || .5}); }
    return out;
  };
  // where the sun is, and what the settings say about it
  HouseView.sunFrom = (set, sun) => { const a = (sun && sun.attributes) || {}; return {mode: set.daylight || 'sun', az: a.azimuth, el: a.elevation, facing: set.facing}; };

  // ---------- the dashboard card ----------
  // The house comes from a private file the add-on writes (its address is an attribute of the add-on's
  // status sensor, so only signed-in people are told it); the lights from Home Assistant itself.
  const says = (v) => v === true || /^(on|true|yes)$/i.test(v) ? true : v === false || /^(off|false|no)$/i.test(v) ? false : null;
  class HouseViewCard extends HTMLElement {
    setConfig(config) { this._config = {...(config || {})}; if (this._root) { this._size(); this._text = null; if (this._view && this._view.simple !== !!this._says(this._config.simple)) this._shut(); if (this._hass) this._load(); } }
    static getStubConfig() { return {}; }
    // the card's own settings in Home Assistant's editor: CardEditor, below, or if Home Assistant's form
    // can't be had for it, the same form on its own
    static async getConfigElement() {
      try { if (!customElements.get('ha-form')) { const h = await window.loadCardHelpers(), c = await h.createCardElement({type: 'button'}); await c.constructor.getConfigElement(); } } catch (e) { /* (the form on its own, then) */ }
      return customElements.get('ha-form') ? document.createElement('house-view-card-editor') : undefined;
    }
    static getConfigForm() {
      const pick = (o) => ({select: {mode: 'dropdown', options: Object.entries(o).map(([value, label]) => ({value, label}))}}), N = {rotate: ['Turn slowly by itself', 'After it’s been left alone for a minute'], tablet: ['Wall tablet', 'Dims at night and shows the doorbell’s camera, as House View’s settings say'], view: ['Opens on', 'The whole house, all the floors side by side, or type a floor’s id'], simple: ['Simple drawing', 'For an older phone or tablet that’s slow: less detail, and nothing falls or glides'], clock: ['Time and date', 'Over the picture'], weather: ['Live weather', 'Rain, snow, fog and cloud on the house, and the temperature'], daylight: ['Time of day', 'Empty: as House View’s settings say'], walls: ['Walls, inside', 'To start with, until the walls button is used'], control: ['Can be worked by tapping', 'Off: it only shows what’s on'], buttons: ['Show the buttons', 'For the floors, walls and energy'], height: ['Height', 'E.g. 500px. Not needed in a panel view']};
      return {schema: [{name: 'rotate', default: false, selector: {boolean: {}}}, {name: 'tablet', default: false, selector: {boolean: {}}}, {name: 'simple', default: false, selector: {boolean: {}}}, {name: 'view', selector: {select: {...pick({house: 'The whole house', all: 'All floors'}).select, custom_value: true}}}, {name: 'clock', default: false, selector: {boolean: {}}}, {name: 'weather', default: true, selector: {boolean: {}}}, {name: 'daylight', selector: pick({sun: 'As outside', day: 'Always day', evening: 'Always evening'})}, {name: 'walls', selector: pick({cut: 'Cut away', up: 'Up', down: 'Down'})}, {name: 'control', default: true, selector: {boolean: {}}}, {name: 'buttons', default: true, selector: {boolean: {}}}, {name: 'height', selector: {text: {}}}], computeLabel: (s) => (N[s.name] || [])[0], computeHelper: (s) => (N[s.name] || [])[1]};
    }
    getCardSize() { return 9; }
    getGridOptions() { return {columns: 'full', rows: 8, min_rows: 5}; }
    set isPanel(v) { this._panel = !!v; if (this._root) this._size(); }
    set hass(hass) {
      this._hass = hass; if (!this._root) this._build(); if (!this.isConnected) return;
      if (!this._timer) this._timer = setInterval(() => { this._load(); this._fresh(true); }, 2 * 60000);
      if (this._url() !== this._was) this._load(); this._live();
    }
    connectedCallback() { if (this._root && !this._view && this._data) this._open(); if (this._hass) this.hass = this._hass; }
    disconnectedCallback() { clearInterval(this._timer); this._timer = 0; this._shut(); }
    _shut() { if (this._view) { this._keep = this._view.view; this._view.destroy(); this._view = null; this._root.querySelector('.box').remove(); } }
    _build() {
      this._root = this.attachShadow({mode: 'open'});
      this._root.innerHTML = `<style>:host { display: block; } ha-card { display: block; position: relative; overflow: hidden; box-sizing: border-box; height: 100%; } .box { position: absolute; inset: 0; border-radius: inherit; } .say { position: absolute; inset: 0; display: grid; place-items: center; padding: 24px; text-align: center; color: var(--secondary-text-color, #777); font: 14px/1.4 var(--paper-font-body1_-_font-family, sans-serif); } .say[hidden], .new[hidden] { display: none; } .new { position: absolute; z-index: 5; left: 50%; top: 14px; transform: translateX(-50%); width: max-content; max-width: calc(100% - 28px); min-height: 44px; padding: 8px 16px; border: 0; border-radius: 14px; background: #1f4f8f; color: #fff; font: 600 13px/1.3 var(--paper-font-body1_-_font-family, sans-serif); cursor: pointer; box-shadow: 0 4px 18px rgba(15,25,40,.3); }</style><ha-card><div class="say">Opening the house…</div><button type="button" class="new" hidden></button></ha-card>`;
      this._root.querySelector('.new').onclick = () => this._again();
      this._size();
    }
    // As tall as the screen (less the header) in a panel view, else config.height or 4:3
    _size() {
      const card = this._root.querySelector('ha-card'), h = this._config.height, s = card.style; s.aspectRatio = s.minHeight = ''; this.style.height = '';
      if (h) s.height = /^\d+$/.test(String(h)) ? h + 'px' : h; else if (this._panel) { this.style.height = 'calc(100vh - var(--header-height, 56px))'; if (window.CSS && CSS.supports('height', '100dvh')) this.style.height = 'calc(100dvh - var(--header-height, 56px))'; s.height = '100%'; } else { this.style.height = '100%'; s.height = '100%'; s.minHeight = '320px'; s.aspectRatio = '4 / 3'; }
      if (this._view) this._view.cv.style.touchAction = this._panel ? 'none' : 'pan-y';
    }
    _say(text) { const m = this._root.querySelector('.say'); m.textContent = text || ''; m.hidden = !text; }
    // The add-on's been updated since this page was opened, so this is the old card: it says so, and a tablet on
    // the wall opens the page again by itself (once, when it's left alone; never while the dashboard's being edited)
    _fresh(due) {
      const v = this._data && this._data.version, b = this._root && this._root.querySelector('.new'); if (!b) return; const old = !!v && !/^(dev$|__)/.test(VERSION) && v !== VERSION; b.hidden = !old; if (!old) { this._oldAt = 0; return; } this._oldAt = this._oldAt || performance.now();
      const tried = this._tried() === v; b.textContent = tried ? `Still the old card: clear this browser’s (or the app’s) cache to get House View ${v}` : `House View is now ${v}: tap to refresh`;
      if (due && !tried && performance.now() - this._oldAt > 60000 && this._view && this._view.resting && this._view.tab.wall !== false && !this._editing()) this._again();
    }
    _tried() { try { return sessionStorage.getItem('house-view-again'); } catch (e) { return this._data.version; } }
    _again() { try { sessionStorage.setItem('house-view-again', this._data.version); } catch (e) { /* (not kept: it only means it isn't tried by itself) */ } this._reload(); }
    _reload() { location.reload(); }
    _editing() { if (/[?&]edit=1/.test(location.search)) return true; for (let n = this; n; n = n.parentNode || n.host) if (/dialog|edit/i.test(n.nodeName)) return true; return false; }
    _url() { const st = this._hass && this._hass.states[this._config.status_entity || 'sensor.house_view_status']; return (st && st.attributes && st.attributes.house_url) || null; }
    _apps() { return (this._config.status_entity || 'sensor.house_view_status').replace(/_status$/, '_appliances'); }
    async _load() {
      const url = this._was = this._url(); if (!url) { if (!this._data) this._say('Waiting for the House View add-on: is it running?'); return; }
      try {
        // (checked with the server each time, so it's only downloaded again when it's changed)
        const r = await fetch(url, {credentials: 'same-origin', cache: 'no-cache'}); if (!r.ok) throw Error(`The house couldn’t be read (${r.status}): is the House View add-on running?`);
        const text = await r.text(); if (text === this._text) return; setTimeout(() => this._fresh()); const d = JSON.parse(text), same = this._data && JSON.stringify(this._data.house) === JSON.stringify(d.house); this._text = text; this._data = HouseViewCard.read = d; window.dispatchEvent(new Event('house-view-read')); this._ids = [...new Set([...Object.values(d.rooms || {}).flat(), ...Object.keys(d.climate || {}), ...Object.values(d.cars || {}), ...Object.values(d.things || {}).flat(), ...Object.values(d.car_stats || {}).flatMap((c) => [c.level, c.charging, c.power, ...(c.more || [])]).filter(Boolean), ...(d.links || []).map((l) => l.e), ...(d.appliances || []).flatMap((m) => Object.values(m.e)), this._apps(), ...Object.values(d.cameras || {}).flatMap((c) => [...(c.motion || []), c.ring]).filter(Boolean), ...[d.energy || {}, ...((d.energy || {}).more || [])].flatMap((q) => ['solar', 'battery', 'battery_level', 'grid', 'home', 'car', 'power', 'level'].map((k) => q[k]).filter(Boolean))]), 'sun.sun']; this._seen = null;
        if (!this.isConnected) return; if (!this._view || !same) this._open(); this._live();
      } catch (e) { if (!this._data) this._say(e.message); }
    }
    _open() {
      if (!this._view) { const box = document.createElement('div'); box.className = 'box'; this._root.querySelector('ha-card').append(box); this._view = new HouseView(box, {onlost: () => { this._view.destroy(); this._view = null; box.remove(); if (this.isConnected) { this._open(); this._live(); } }, simple: this._says(this._config.simple), walls: this._config.walls, control: (d, s, data) => this._hass.callService(d, s, data), open: (p) => this._go(p), picture: (id, feed) => { const s = this._hass && this._hass.states[feed], k = s && s.attributes.access_token; return k ? `/api/camera_proxy/${feed}?token=${encodeURIComponent(k)}&t=${Date.now()}` : null; }, watch: (e) => { if (e) this.dispatchEvent(new CustomEvent('hass-more-info', {detail: {entityId: e}, bubbles: true, composed: true})); }, onview: (v) => { this._keep = v; }}); this._size(); }
      this._say(''); this._seen = null; const v = this._view, c = this._config; v.setSun(this._sun()); v.setLights(roomLights(this._data.rooms, this._hass.states)); this._climate(); v.setHouse(this._data.house); v.bar.style.display = v.wbtn.style.display = v.ebtn.style.display = c.buttons === false ? 'none' : ''; v.show(this._keep || c.view || (this._data.view || {}).start || 'house', null, true); this._live();
    }
    _sun() { const w = this._data.view || {}; return HouseView.sunFrom({daylight: this._config.daylight || w.daylight, facing: w.facing}, this._hass.states['sun.sun']); }
    _live() { if (!this._view || !this._data) return; const S = this._hass.states, now = [...this._ids, this._sky()].map((e) => S[e]); if (this._seen && now.every((s, i) => s === this._seen[i])) return; this._seen = now; this._view.setLights(roomLights(this._data.rooms, S)); this._climate(); this._view.setSun(this._sun()); this._view.setWeather(HouseView.weatherFrom(S[this._wid])); const c = this._says(this._config.clock) ?? !!this._data.clock, h = this._hass; this._view.setClock(c ? {locale: h.locale, zone: (h.config || {}).time_zone} : null); }
    _says(v) { return says(v); }
    // the weather entity it's from, or null. (One that's looked for is kept, and looked for again now and then if it goes)
    _sky() {
      const c = this._config.weather, on = this._says(c), all = this._data.weather || 'auto', set = on === false ? 'off' : /^weather\./.test(c || '') ? c : on && all === 'off' ? 'auto' : all, S = this._hass.states, st = S[this._wid], now = performance.now();
      if (set !== this._wset || set === 'auto' && (!st || st.state === 'unavailable') && now - this._wat > 60000) { this._wset = set; this._wat = now; this._wid = HouseView.weatherId(set, S); } return this._wid;
    }
    // what it does while it's left alone: as Settings › Wall tablet says for a tablet, and turning if `rotate` says so
    _alone() {
      const c = this._config, t = this._data.tablet || {turn: true, after: 60, bell: true}, r = this._says(c.rotate);
      if (this._says(c.tablet)) return {...t, turn: r ?? t.turn}; const home = c.view || (this._data.view || {}).start || 'house'; return r ? {turn: true, after: t.after || 60, dim: false, bell: false, wall: false, home: home === 'all' ? 'house' : home} : null;
    }
    // to another page of Home Assistant, as its own links do
    _go(path) { if (!/^\/(?!\/)/.test(path || '')) return false; history.pushState(null, '', path); window.dispatchEvent(new CustomEvent('location-changed', {detail: {replace: false}})); return true; }
    _climate() { this._view.setTablet(this._alone()); this._view.setGlass(this._data.see_in !== false); this._view.setDecor(this._data.decor); this._view.setAll(HouseView.readAll(this._data, this._hass.states, ((this._hass.states[this._apps()] || {}).attributes || {}).items)); this._view.setPages(this._data.pages, this._data.tap === 'page'); this._view.setHere(HouseView.whatsHome(this._data.cars, this._hass.states)); this._view.setClimate(HouseView.placeClimate(this._data.climate, this._hass.states), this._config.control !== false && this._data.control !== false && !!this._hass.callService); }
  }
  // The card's settings. A switch that hasn't been used shows what the add-on's settings have the card do, and the
  // card goes on following them; it's only kept in the card once it's different
  class CardEditor extends HTMLElement {
    setConfig(c) { this._c = c; this._draw(); }
    set hass(h) { this._h = h; if (this._f) this._f.hass = h; else this._draw(); }
    connectedCallback() { this._on = () => this._draw(); window.addEventListener('house-view-read', this._on); this._draw(); }
    disconnectedCallback() { window.removeEventListener('house-view-read', this._on); }
    // what each switch is without anything kept in the card. (d: the add-on's settings, once a card's read them)
    _usual(c) { const d = HouseViewCard.read || {}; return {rotate: !!says(c.tablet) && (d.tablet || {turn: true}).turn !== false, tablet: false, simple: false, clock: !!d.clock, weather: d.weather !== 'off', control: true, buttons: true}; }
    _shown(c) { const u = this._usual(c), out = {...c}; for (const k of Object.keys(u)) out[k] = says(c[k]) ?? (k === 'weather' && /^weather\./.test(c[k] || '') ? true : u[k]); return out; }
    _draw() {
      if (!this._c || !this._h || !this.isConnected) return; let f = this._f;
      if (!f) { const F = HouseViewCard.getConfigForm(); f = this._f = document.createElement('ha-form'); f.schema = F.schema; f.computeLabel = F.computeLabel; f.computeHelper = F.computeHelper; f.addEventListener('value-changed', (e) => { e.stopPropagation(); this._changed(e.detail.value || {}); }); this.append(f); }
      f.hass = this._h; f.data = this._shown(this._c);
    }
    _changed(now) {
      const was = this._shown(this._c), c = {...this._c}; for (const {name: k} of HouseViewCard.getConfigForm().schema) if (now[k] !== was[k]) { if (now[k] === undefined || now[k] === '') delete c[k]; else c[k] = now[k]; }
      const u = this._usual(c); for (const k of Object.keys(u)) if (now[k] !== was[k] && c[k] === u[k] && (HouseViewCard.read || !['rotate', 'clock', 'weather'].includes(k))) delete c[k];
      this._c = c; this._draw(); this.dispatchEvent(new CustomEvent('config-changed', {detail: {config: c}, bubbles: true, composed: true}));
    }
  }
  if (!customElements.get('house-view-card-editor')) customElements.define('house-view-card-editor', CardEditor);
  if (!customElements.get('house-view-card')) customElements.define('house-view-card', HouseViewCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === 'house-view-card')) window.customCards.push({type: 'house-view-card', name: 'House View', description: 'Your home as a 3D doll’s house: rooms light up as their lights do (from the House View add-on)', preview: false});
  console.info(`%c HOUSE-VIEW-CARD %c ${VERSION} `, 'background:#1f4f8f;color:#fff', 'background:#eee;color:#333');
})();
