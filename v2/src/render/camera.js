// Solar-view camera, ported from v1 src/js/app.js 3647-3975 (camera block,
// rotateWorld, worldToScreen) and 8728-8731 (viewBasisRows).
// Port, don't rewrite: v1's globals (pxPerAU, camX, camY, yaw, pitch,
// viewW, viewH) become fields of one camera object; the maths is verbatim.
// Changes are marked "v2:".

/* =========================================================================
   CAMERA: true 3D orbit camera.
   - yaw / pitch define a rotation applied to every world point before
     projection, so the 3rd axis (out of the ecliptic plane) is a real,
     inspectable rotation, not a cosmetic tilt.
   - pan is a screen-space offset applied after projection.
   - zoom is pixels-per-AU, applied after rotation, before pan.
   Projection is a simple orthographic projection (no perspective
   foreshortening) — appropriate here since the goal is accurate spatial
   reading of relative positions, not a photographic camera; perspective
   would distort apparent distances between bodies depending on depth,
   which would work against the "read positions accurately" goal.
========================================================================= */

export const DEFAULT_PX_PER_AU = 70;
export const DEFAULT_YAW = 0;
export const DEFAULT_PITCH = -0.45; // start tilted so 3D is visible immediately
export const MAX_PITCH = Math.PI / 2 - 0.02;
export const MIN_PITCH = -(Math.PI / 2 - 0.02);
// v2: v1 clamps pxPerAU to [2, 20000] in its wheel/pinch handlers (zooming
// out past 2 opened the heliosphere view; that's a P3 scope here).
export const MIN_PX_PER_AU = 2;
export const MAX_PX_PER_AU = 20000;

export function createCamera() {
  const cam = {
    pxPerAU: DEFAULT_PX_PER_AU,
    camX: 0, camY: 0,       // pan offset (screen px), applied after projection
    yaw: DEFAULT_YAW,       // rotation around the vertical (screen Y) axis, radians
    pitch: DEFAULT_PITCH,   // rotation around horizontal (screen X) axis, radians
    viewW: 1, viewH: 1,     // CSS px
    dpr: 1,
    // v2: v1's freeCameraMode ("Hold camera frame"): while true the follow
    // block in the frame loop leaves camX/camY alone. A pan gesture sets it
    // (v1 enableFreeCameraFromPan); reset() and a selection change clear it.
    hold: false,
    // v2: a camera-only follow target set by frameBody()/frameFlight():
    // {body: name} | {flight: key} | null. Never touches the app state's
    // selection (the shell owns that).
    target: null,

    // Rotate a world point (AU, ecliptic frame: x,y in-plane, z out-of-plane)
    // by yaw (about the world Z axis, spinning the system "in place" as seen
    // from above) then pitch (about the resulting X axis, tilting the whole
    // system toward/away from the viewer to reveal the 3rd dimension).
    //
    // Returns [right, up, depth], where depth grows AWAY from the viewer
    // (every depth sort and "behind" test in this file assumes that). The
    // depth is the NEGATED third rotated axis: x right / y up (screen y is
    // flipped in worldToScreen) is a right-handed camera only with the viewer
    // on the +z2 side, i.e. the default view looks down from ecliptic north
    // and orbits run counterclockwise. Before 2026-11-25 depth was +z2, which
    // put the viewer on the opposite side from the one the positions are
    // drawn for: every overlap (planet over planet, Saturn's ring halves,
    // moons crossing a disc) came out mirror-imaged. Invisible with flat
    // discs, wrong with lit, textured spheres. The old "Mercury in front of
    // Sol" check behind the previous sort fix reasoned from Earth's point of
    // view, not this camera's.
    rotateWorld(x, y, z) {
      const { yaw, pitch } = cam; // v2: camera fields instead of v1 globals
      const cosYaw = Math.cos(yaw), sinYaw = Math.sin(yaw);
      const x1 = x * cosYaw - y * sinYaw;
      const y1 = x * sinYaw + y * cosYaw;
      const z1 = z;

      const cosPitch = Math.cos(pitch), sinPitch = Math.sin(pitch);
      const y2 = y1 * cosPitch - z1 * sinPitch;
      const z2 = y1 * sinPitch + z1 * cosPitch;

      return [x1, y2, -z2];
    },

    worldToScreen(xAU, yAU, zAU) {
      const [rx, ry, rz] = cam.rotateWorld(xAU, yAU, zAU || 0);
      const cx = cam.viewW / 2 + cam.camX;
      const cy = cam.viewH / 2 + cam.camY;
      return [cx + rx * cam.pxPerAU, cy - ry * cam.pxPerAU, rz];
    },

    // Camera basis: rows map a world vector to view space (right, up, toward
    // the viewer). rotateWorld's depth grows away from the viewer, hence -.
    viewBasisRows() {
      const c = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((e) => cam.rotateWorld(e[0], e[1], e[2]));
      return [[c[0][0], c[1][0], c[2][0]], [c[0][1], c[1][1], c[2][1]], [-c[0][2], -c[1][2], -c[2][2]]];
    },

    // v2: v1's "Reset view" (app.js 6639) plus the v2 hold/target fields.
    reset() {
      cam.pxPerAU = DEFAULT_PX_PER_AU;
      cam.camX = 0; cam.camY = 0;
      cam.yaw = DEFAULT_YAW; cam.pitch = DEFAULT_PITCH;
      cam.hold = false; cam.target = null;
    },

    clampPitch() { cam.pitch = Math.max(MIN_PITCH, Math.min(MAX_PITCH, cam.pitch)); },
    clampZoom() { cam.pxPerAU = Math.max(MIN_PX_PER_AU, Math.min(MAX_PX_PER_AU, cam.pxPerAU)); },

    // Camera URL params, v1 applyInitialURLState (app.js 5686-5691):
    // yaw/pitch in degrees, zoom in px per AU, camx/camy only with hold=1.
    // `params` is a URLSearchParams, a query string or a plain object.
    setFromURL(params) {
      const p = params instanceof URLSearchParams ? params
        : typeof params === 'string' ? new URLSearchParams(params)
        : new URLSearchParams(Object.entries(params || {}).map(([k, v]) => [k, String(v)]));
      const num = (k) => { const v = p.get(k); const n = v === null ? NaN : Number(v); return Number.isFinite(n) ? n : null; };
      if (p.get('hold') === '1') cam.hold = true;
      if (num('yaw') !== null) cam.yaw = num('yaw') * Math.PI / 180;
      if (num('pitch') !== null) cam.pitch = num('pitch') * Math.PI / 180;
      if (num('zoom') !== null && num('zoom') > 0) cam.pxPerAU = num('zoom');
      if (cam.hold && num('camx') !== null && num('camy') !== null) { cam.camX = num('camx'); cam.camY = num('camy'); }
      cam.clampPitch();
    },

    // v2: the inverse of setFromURL, for the router (same param names and
    // units as v1's shareableURL).
    toURLParams() {
      const out = {
        yaw: +(cam.yaw * 180 / Math.PI).toFixed(2),
        pitch: +(cam.pitch * 180 / Math.PI).toFixed(2),
        zoom: +cam.pxPerAU.toFixed(3),
      };
      if (cam.hold) Object.assign(out, { hold: 1, camx: Math.round(cam.camX), camy: Math.round(cam.camY) });
      return out;
    },
  };
  return cam;
}
