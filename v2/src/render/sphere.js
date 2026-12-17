// Lit, textured sphere renderer (WebGL), ported from v1 src/js/app.js
// 8597-8925 (sphereGL, hexToRgb01). Loaded only through dynamic import()
// by solar.js once a body is drawn above SPHERE_MIN_PX (see there); until
// then bodies use v1's 2D gradient disc (drawBody), which is also the
// fallback whenever WebGL is unavailable.
// v2 changes (marked "v2:"):
//   - a factory, createSphereGL({textureSrc, onTextureReady}), instead of
//     v1's IIFE singleton; textureSrc(name) -> URL | null comes from the
//     caller's `assets` (v1 read TEXTURE_INFO + BUILD_VERSION);
//   - draw() needs `scale` (device pixel ratio) and `clip` (the viewport
//     in CSS px) from the caller: v1 read the dpr/viewW/viewH globals;
//   - impostor sprites (see SPRITE CACHE below): a body's last rendering
//     is kept in a 2D canvas and reused until its look changes by about
//     half a device pixel.

/* =========================================================================
   SPHERE RENDERER
   Lit, optionally textured spheres (oblate spheroids for the giants),
   drawn by WebGL into one small offscreen canvas and copied into the 2D
   canvas with drawImage at the point where a flat disc used to be
   painted. Everything else stays 2D, and depth order is unchanged: a
   sphere is just another item in the same painter's-algorithm sort.

   Per pixel, the fragment shader casts a ray along the view direction
   into the body's own frame (pole = +z, prime meridian = +x), hits the
   spheroid, takes the surface normal, looks up the map at that
   latitude/longitude, and lights it by the angle to the Sun. So the
   terminator is exact for any Sun/camera geometry (crescents included),
   the planet turns at its real rate, and its pole tilts the real way.

   Falls back to the 2D gradient disc (drawBody) when WebGL is
   unavailable or the body is too small for any of this to show.
========================================================================= */

export function hexToRgb01(hex) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

export function createSphereGL({ textureSrc = () => null, onTextureReady: readyCb = null } = {}) {
  let gl = null, prog = null, loc = {}, failed = false, hasDeriv = false;
  const glCanvas = document.createElement("canvas");
  const textures = {}; // name -> { tex, ready }
  const onTextureReady = readyCb ? [readyCb] : []; // callbacks, e.g. redraw the size chart
  const MAX_PX = 2048;

  // v2: SPRITE CACHE (impostors, as games draw distant objects). The
  // WebGL pass and its copy into the 2D canvas are the GPU's work for a
  // sphere; most frames they would repeat the last one. Each body
  // (cacheKey) keeps its last rendering in its own 2D canvas, with what it
  // was made from; the next draw reuses it while
  //   - the view-to-body rotation and the light (body frame) have turned
  //     by less than SPRITE_TOL_PX / (r in device px) radians, so no
  //     surface feature or terminator point moves by more than that;
  //   - the size is within SPRITE_TOL_PX device px;
  //   - everything else (texture ready, colour, shape, lighting params,
  //     rings, scale) is unchanged.
  // Only whole, unclipped bodies up to SPRITE_MAX_PX a side are cached
  // (a clipped sprite depends on the clip, a huge one costs memory); the
  // position is free, so panning reuses the sprite too. At most
  // SPRITE_MAX entries, least recently used dropped.
  const SPRITE_TOL_PX = 0.5, SPRITE_MAX_PX = 1024, SPRITE_MAX = 24;
  const sprites = new Map(); // cacheKey -> { canvas, r, M, L, sig, used }
  let useCount = 0;
  const stats = { hits: 0, renders: 0 };
  const maxAbsDiff = (a, b) => { let m = 0; for (let k = 0; k < a.length; k++) m = Math.max(m, Math.abs(a[k] - b[k])); return m; };

  const VS = `attribute vec2 aPos; varying vec2 vUv;
    void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }`;
  const FS = (deriv) => `${deriv ? "#extension GL_OES_standard_derivatives : enable\n" : ""}
    precision highp float;
    varying vec2 vUv;
    uniform vec4 uRect;          // view-plane x0, y0, x1, y1 in equatorial radii
    uniform mat3 uViewToBody;
    uniform vec3 uLight;         // toward the Sun, body frame
    uniform float uPolar;        // polar / equatorial radius
    uniform float uPxPerR;       // device pixels per equatorial radius
    uniform sampler2D uTex;
    uniform float uHasTex;
    uniform vec3 uColor;
    uniform float uAmbient;
    uniform float uLimb;         // limb-darkening exponent (gas giants), 0 = off
    uniform vec4 uRingR0;        // up to 4 rings in the equatorial plane:
    uniform vec4 uRingR1;        //   inner/outer radius (equatorial radii)
    uniform vec4 uRingA;         //   and opacity; all zero = no rings
    const float PI = 3.141592653589793;
    void main() {
      vec2 q = mix(uRect.xy, uRect.zw, vUv);
      vec3 o = uViewToBody * vec3(q, 2.0);
      vec3 d = uViewToBody * vec3(0.0, 0.0, -1.0);
      vec3 s = vec3(1.0, 1.0, 1.0 / uPolar);
      vec3 os = o * s, ds = d * s;
      float a = dot(ds, ds), b = dot(os, ds), c = dot(os, os) - 1.0;
      float disc = b * b - a * c;
      // Antialiased edge: disc falls off ~2a(1 - r) near the limb.
      float alpha = clamp(disc * uPxPerR / (2.0 * a) + 0.5, 0.0, 1.0);
      if (alpha <= 0.0) discard;
      float t = (-b - sqrt(max(disc, 0.0))) / a;
      vec3 p = o + t * d;
      vec3 ps = p * s;
      vec3 n = normalize(vec3(p.xy, p.z / (uPolar * uPolar)));
      float lon = atan(ps.y, ps.x);
      float lat = asin(clamp(ps.z, -1.0, 1.0));
      float u = lon / (2.0 * PI) + 0.5;
      ${deriv ? `// Mip seam at lon 180: pick whichever of two wrapped u's
      // is continuous across this pixel's neighbours (Tarini 2012).
      float u2 = fract(u + 0.5) - 0.5;
      if (fwidth(u) > fwidth(u2) + 1e-5) u = u2;` : ""}
      vec3 albedo = uHasTex > 0.5 ? texture2D(uTex, vec2(u, 0.5 - lat / PI)).rgb : uColor;
      float ndl = dot(n, uLight);
      float lit = clamp(ndl, 0.0, 1.0);
      // Ring shadow: follow the ray from this point toward the Sun to the
      // ring plane (the body's equator) and dim by the ring it crosses.
      if (uRingA != vec4(0.0) && abs(uLight.z) > 1e-4) {
        float tr = -p.z / uLight.z;
        if (tr > 0.0) {
          float rho = length(p.xy + tr * uLight.xy);
          vec4 inR = step(uRingR0, vec4(rho)) * step(vec4(rho), uRingR1);
          vec4 pass = vec4(1.0) - uRingA * inR;
          lit *= pass.x * pass.y * pass.z * pass.w;
        }
      }
      if (uLimb > 0.0) {
        float mu = clamp(dot(n, -normalize(d)), 0.0, 1.0);
        lit *= pow(mu, uLimb);
      }
      vec3 col = albedo * (uAmbient + (1.0 - uAmbient) * lit);
      gl_FragColor = vec4(col * alpha, alpha);
    }`;

  function init() {
    if (gl || failed) return !!gl;
    try {
      gl = glCanvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false, preserveDrawingBuffer: true });
      if (!gl) throw new Error("no webgl");
      hasDeriv = !!gl.getExtension("OES_standard_derivatives");
      const sh = (type, src) => {
        const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      };
      prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS));
      gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS(hasDeriv)));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
      gl.useProgram(prog);
      ["uRect", "uViewToBody", "uLight", "uPolar", "uPxPerR", "uTex", "uHasTex", "uColor", "uAmbient",
       "uLimb", "uRingR0", "uRingR1", "uRingA"]
        .forEach((n) => { loc[n] = gl.getUniformLocation(prog, n); });
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const aPos = gl.getAttribLocation(prog, "aPos");
      gl.enableVertexAttribArray(aPos);
      gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
      gl.uniform1i(loc.uTex, 0);
      return true;
    } catch (err) {
      console.warn("Sphere renderer unavailable, using flat discs:", err.message);
      gl = null; failed = true;
      return false;
    }
  }

  function texture(name) {
    const src = textureSrc(name);
    if (!src) return null;
    if (textures[name]) return textures[name].ready ? textures[name].tex : null;
    const entry = textures[name] = { tex: null, ready: false };
    const img = new Image();
    img.onload = () => {
      if (!gl) return;
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      entry.tex = tex; entry.ready = true;
      onTextureReady.forEach((f) => f(name));
    };
    img.onerror = () => console.warn("Texture failed to load:", src);
    img.src = src;
    return null;
  }

  // Draw a sphere centred at (sx, sy) with equatorial radius r (CSS px)
  // into the 2D context target. axes: body-fixed axes in world coords
  // (null: any orientation, fine without a texture). light: unit vector
  // toward the Sun, world coords. viewRows: camera basis (viewBasisRows).
  // clip: CSS-px rect of target to render within (defaults to the
  // viewport), so a planet zoomed far past the screen only costs the
  // pixels actually visible. Returns false if nothing was drawn and the
  // caller should fall back to the flat disc.
  // rings: [{ r0, r1, alpha }] in equatorial radii (ring shadow on the
  // body); limb: limb-darkening exponent.
  // v2: scale (dpr) and clip (viewport) are required; v1 defaulted them
  // from its globals.
  function draw(target, { sx, sy, r, color, light, axes, viewRows, textureName, flattening = 0,
                          ambient = 0.06, scale, clip, rings = null, limb = 0, cacheKey = null }) {
    if (!init()) return false;
    const B = axes || [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    const V = viewRows;
    // viewToBody = B * V^T (V's rows are the view axes in world coords).
    const M = B.map((bRow) => V.map((vRow) => bRow[0] * vRow[0] + bRow[1] * vRow[1] + bRow[2] * vRow[2]));
    const L = B.map((bRow) => bRow[0] * light[0] + bRow[1] * light[1] + bRow[2] * light[2]);
    // Visible part of the body's bounding square, in CSS px.
    const cl = clip;
    const x0 = Math.max(sx - r, cl.x0), x1 = Math.min(sx + r, cl.x1);
    const y0 = Math.max(sy - r, cl.y0), y1 = Math.min(sy + r, cl.y1);
    if (x1 <= x0 || y1 <= y0) return true; // fully off-screen: nothing to draw, but not a failure
    const tex = textureName ? texture(textureName) : null;

    // v2: sprite cache (see SPRITE CACHE).
    const whole = x0 === sx - r && x1 === sx + r && y0 === sy - r && y1 === sy + r;
    const side = Math.ceil(2 * r * scale);
    const key = cacheKey || textureName || color;
    if (whole && side <= SPRITE_MAX_PX) {
      const Mf = [M[0][0], M[0][1], M[0][2], M[1][0], M[1][1], M[1][2], M[2][0], M[2][1], M[2][2]];
      const sig = [color, flattening, ambient, limb, scale, tex ? 1 : 0, rings ? JSON.stringify(rings) : ""].join("|");
      const rDev = r * scale;
      let e = sprites.get(key);
      const fresh = e && e.sig === sig && Math.abs(e.r - r) * scale <= SPRITE_TOL_PX
        && maxAbsDiff(e.M, Mf) * rDev <= SPRITE_TOL_PX && maxAbsDiff(e.L, L) * rDev <= SPRITE_TOL_PX;
      if (!fresh) {
        if (!e) {
          if (sprites.size >= SPRITE_MAX) {
            let old = null;
            sprites.forEach((v, k) => { if (!old || v.used < sprites.get(old).used) old = k; });
            sprites.delete(old);
          }
          e = { canvas: document.createElement("canvas") };
          sprites.set(key, e);
        }
        const { pw, ph } = render(M, L, -1, -1, 1, 1, r, scale, tex, color, flattening, ambient, limb, rings);
        if (e.canvas.width !== pw || e.canvas.height !== ph) { e.canvas.width = pw; e.canvas.height = ph; }
        const g = e.canvas.getContext("2d");
        g.clearRect(0, 0, pw, ph);
        g.drawImage(glCanvas, 0, 0, pw, ph, 0, 0, pw, ph);
        Object.assign(e, { r, M: Mf, L, sig });
        stats.renders++;
      } else stats.hits++;
      e.used = ++useCount;
      target.drawImage(e.canvas, 0, 0, e.canvas.width, e.canvas.height, sx - r, sy - r, 2 * r, 2 * r);
      return true;
    }

    // View-plane rect in units of r, y up.
    const { pw, ph } = render(M, L, (x0 - sx) / r, (sy - y1) / r, (x1 - sx) / r, (sy - y0) / r,
      r, scale, tex, color, flattening, ambient, limb, rings);
    stats.renders++;
    target.drawImage(glCanvas, 0, 0, pw, ph, x0, y0, x1 - x0, y1 - y0);
    return true;
  }

  // One WebGL pass into the top-left pw x ph of glCanvas: the view-plane
  // rect (rx0, ry0)-(rx1, ry1) in equatorial radii, y up; rBody: the
  // body's equatorial radius in CSS px. Returns the pixel size drawn.
  function render(M, L, rx0, ry0, rx1, ry1, rBody, scale, tex, color, flattening, ambient, limb, rings) {
    const wCss = (rx1 - rx0) * rBody, hCss = (ry1 - ry0) * rBody;
    let pw = Math.ceil(wCss * scale), ph = Math.ceil(hCss * scale);
    const down = Math.min(1, MAX_PX / Math.max(pw, ph));
    pw = Math.max(1, Math.round(pw * down)); ph = Math.max(1, Math.round(ph * down));
    if (glCanvas.width < pw || glCanvas.height < ph) {
      glCanvas.width = Math.max(glCanvas.width, pw, 64);
      glCanvas.height = Math.max(glCanvas.height, ph, 64);
    }
    // Render into the canvas's top-left pw x ph (GL's origin is bottom-left).
    gl.viewport(0, glCanvas.height - ph, pw, ph);
    gl.enable(gl.SCISSOR_TEST);
    gl.scissor(0, glCanvas.height - ph, pw, ph);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform4f(loc.uRect, rx0, ry0, rx1, ry1);
    gl.uniformMatrix3fv(loc.uViewToBody, false, [M[0][0], M[1][0], M[2][0], M[0][1], M[1][1], M[2][1], M[0][2], M[1][2], M[2][2]]);
    gl.uniform3f(loc.uLight, L[0], L[1], L[2]);
    gl.uniform1f(loc.uPolar, 1 - flattening);
    gl.uniform1f(loc.uPxPerR, rBody * scale * down);
    gl.uniform1f(loc.uAmbient, ambient);
    gl.uniform1f(loc.uLimb, limb);
    const rg = [0, 1, 2, 3].map((k) => (rings && rings[k]) || { r0: 0, r1: 0, alpha: 0 });
    gl.uniform4f(loc.uRingR0, rg[0].r0, rg[1].r0, rg[2].r0, rg[3].r0);
    gl.uniform4f(loc.uRingR1, rg[0].r1, rg[1].r1, rg[2].r1, rg[3].r1);
    gl.uniform4f(loc.uRingA, rg[0].alpha, rg[1].alpha, rg[2].alpha, rg[3].alpha);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.uniform1f(loc.uHasTex, tex ? 1 : 0);
    const rgb = hexToRgb01(color);
    gl.uniform3f(loc.uColor, rgb[0], rgb[1], rgb[2]);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.disable(gl.SCISSOR_TEST);
    return { pw, ph };
  }

  return { draw, available: () => init(), onTextureReady, stats, clearSprites: () => sprites.clear() };
}
