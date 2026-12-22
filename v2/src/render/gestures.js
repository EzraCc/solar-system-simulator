// Canvas gestures for the solar view, ported from v1 src/js/app.js
// 3780-3940 (mousedown/mousemove/wheel/touch handlers) onto pointer events.
// v1 logic kept: plain drag rotates (0.006 rad per px, pitch clamped),
// right-drag or shift-drag pans, wheel zooms by exp(-deltaY * 0.0012), two
// fingers pinch-zoom + pan around their midpoint, and a pan while a target
// is followed turns on hold-frame (v1 enableFreeCameraFromPan).
// v2 changes:
//   - pointer events (mouse, touch and pen through one path), with
//     setPointerCapture instead of v1's window-level mousemove;
//   - v1's system-view branches (kmPerPx, panX/panY) go through the
//     camera's scope-independent zoom/panX/panY accessors (camera.js);
//     the heliosphere branch is gone (a later scope);
//   - a short, still press is a tap: it's reported through onTap with the
//     canvas-relative CSS position. Taps never change the selection here;
//     the caller runs pick() and the shell decides.
//   - every camera change calls onChange() (the view asks clock.js for a
//     redraw there).

const TAP_MAX_MOVE_PX = 8;   // v2: v1 tracked mouseDownWasDrag; this is its threshold for touch too
const TAP_MAX_MS = 500;
const ROTATE_RAD_PER_PX = 0.006; // v1

export function attachGestures(canvas, cam, { onChange, onTap, onHover } = {}) {
  const pointers = new Map(); // pointerId -> {x, y} (client px)
  let mode = null;            // 'rotate' | 'pan' | 'pinch' | null
  let dragStartX = 0, dragStartY = 0;
  let camStartX = 0, camStartY = 0;
  let yawStart = 0, pitchStart = 0;
  let touchStartDist = null, touchStartZoom = null;
  let touchMidStartX = 0, touchMidStartY = 0;
  let midLastX = 0, midLastY = 0; // where the fingers' midpoint was when last applied to the pan
  let tap = null;             // {id, x, y, t} while a press could still be a tap
  let lastPointerType = 'mouse';

  const changed = () => { if (onChange) onChange(); };

  // v2: v1's enableFreeCameraFromPan: panning while the camera follows a
  // target means "let me move the view myself now".
  function enableHoldFromPan() { if (!cam.hold) cam.hold = true; }

  function startPinch() {
    const [a, b] = [...pointers.values()];
    touchStartDist = Math.hypot(a.x - b.x, a.y - b.y) || 1;
    touchStartZoom = cam.zoom; // v2: scope-independent (camera.js)
    touchMidStartX = (a.x + b.x) / 2;
    touchMidStartY = (a.y + b.y) / 2;
    midLastX = touchMidStartX; midLastY = touchMidStartY;
    mode = 'pinch';
  }

  function onDown(e) {
    lastPointerType = e.pointerType || 'mouse';
    if (e.pointerType === 'mouse' && e.button !== 0 && e.button !== 2) return;
    try { canvas.setPointerCapture(e.pointerId); } catch { /* synthetic or already-ended pointer */ }
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 1) {
      dragStartX = e.clientX; dragStartY = e.clientY;
      tap = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now() };
      // Right mouse button, or left+shift, pans. Plain left drag rotates.
      if (e.pointerType === 'mouse' && (e.button === 2 || e.shiftKey)) {
        mode = 'pan';
        camStartX = cam.panX; camStartY = cam.panY; // v2: scope-independent
      } else {
        mode = 'rotate';
        yawStart = cam.yaw; pitchStart = cam.pitch;
      }
    } else if (pointers.size === 2) {
      tap = null;
      startPinch();
    }
  }

  function onMove(e) {
    // v2: a mouse moving with no button down is a hover (v1 handleHover,
    // desktop only): reported with canvas-relative CSS px, no camera change.
    if (!pointers.has(e.pointerId)) {
      if (e.pointerType === 'mouse' && onHover) {
        lastPointerType = 'mouse';
        const rect = canvas.getBoundingClientRect();
        onHover({ x: e.clientX - rect.left, y: e.clientY - rect.top });
      }
      return;
    }
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (tap && tap.id === e.pointerId && Math.hypot(e.clientX - tap.x, e.clientY - tap.y) > TAP_MAX_MOVE_PX) tap = null;
    if (mode === 'rotate' && pointers.size === 1) {
      const dx = e.clientX - dragStartX;
      const dy = e.clientY - dragStartY;
      cam.yaw = yawStart + dx * ROTATE_RAD_PER_PX;
      cam.pitch = pitchStart - dy * ROTATE_RAD_PER_PX;
      cam.clampPitch();
      changed();
    } else if (mode === 'pan' && pointers.size === 1) {
      enableHoldFromPan();
      cam.panX = camStartX + (e.clientX - dragStartX);
      cam.panY = camStartY + (e.clientY - dragStartY);
      changed();
    } else if (mode === 'pinch' && pointers.size === 2 && touchStartDist) {
      // Two-finger pan+zoom. See enableFreeCameraFromPan's own comment --
      // a pan gesture while tracking auto-enables hold-frame instead of
      // being silently absorbed by the camera-follow block re-centering
      // on the very next frame. Zoom (pxPerAU) always applies either way.
      const [a, b] = [...pointers.values()];
      const dist = Math.hypot(a.x - b.x, a.y - b.y);
      const midX = (a.x + b.x) / 2;
      const midY = (a.y + b.y) / 2;
      const rect = canvas.getBoundingClientRect();
      cam.zoomAt(touchStartZoom * (dist / touchStartDist), midLastX - rect.left, midLastY - rect.top); // v2: clamps per scope
      // v2: only a real two-finger move counts as a pan (a pure pinch keeps
      // following the target, as v1's zoom did).
      if (Math.hypot(midX - touchMidStartX, midY - touchMidStartY) > TAP_MAX_MOVE_PX || cam.hold) {
        enableHoldFromPan();
        cam.panX += midX - midLastX;
        cam.panY += midY - midLastY;
        midLastX = midX; midLastY = midY;
      }
      changed();
    }
  }

  function onUp(e) {
    if (!pointers.has(e.pointerId)) return;
    pointers.delete(e.pointerId);
    if (tap && tap.id === e.pointerId && e.type === 'pointerup' && performance.now() - tap.t < TAP_MAX_MS) {
      const rect = canvas.getBoundingClientRect();
      if (onTap) onTap({ x: e.clientX - rect.left, y: e.clientY - rect.top, pointerType: e.pointerType || 'mouse' });
    }
    tap = null;
    if (pointers.size === 1) {
      // Pinch -> one finger left: continue as a rotate from here (v1 ended
      // the gesture; restarting avoids a jump when the second finger lifts).
      const [p] = pointers.values();
      dragStartX = p.x; dragStartY = p.y;
      yawStart = cam.yaw; pitchStart = cam.pitch;
      mode = 'rotate';
    } else if (pointers.size === 0) {
      mode = null; touchStartDist = null;
    }
  }

  function onWheel(e) {
    e.preventDefault();
    const zoomFactor = Math.exp(-e.deltaY * 0.0012);
    const rect = canvas.getBoundingClientRect();
    cam.zoomAt(cam.zoom * zoomFactor, e.clientX - rect.left, e.clientY - rect.top); // v2: kmPerPx / zoomFactor in a system scope (v1 3872)
    changed();
  }

  const onContext = (e) => e.preventDefault();
  const onLeave = (e) => { if (e.pointerType === 'mouse' && onHover) onHover(null); }; // v2
  canvas.style.touchAction = 'none'; // v2: the canvas owns every touch gesture
  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', onUp);
  canvas.addEventListener('wheel', onWheel, { passive: false });
  canvas.addEventListener('contextmenu', onContext);
  canvas.addEventListener('pointerleave', onLeave);

  return {
    get pointerType() { return lastPointerType; },
    detach() {
      canvas.removeEventListener('pointerdown', onDown);
      canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointercancel', onUp);
      canvas.removeEventListener('wheel', onWheel);
      canvas.removeEventListener('contextmenu', onContext);
      canvas.removeEventListener('pointerleave', onLeave);
    },
  };
}
