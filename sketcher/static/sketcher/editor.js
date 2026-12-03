/* Estimate Desk floor plan editor. Plain SVG + DOM, no third-party code or network calls
   other than the project's own measurements API. All lengths are inches. */
(function () {
  "use strict";

  const CFG = JSON.parse(document.getElementById("sketcher-config").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const WALLS = ["north", "east", "south", "west"];
  const LIMITS = { rooms: 200, openings: 40, minSize: 12, maxSpan: 12000, maxHeight: 600, maxCoord: 100000, name: 80 };
  const DEFAULTS = {
    room: { width: 144, length: 120, height: 96 },
    door: { width: 36, height: 80 },
    window: { width: 36, height: 48 },
  };
  const QTY_LABELS = {
    floor_area_sqft: "Floor area", ceiling_area_sqft: "Ceiling area", perimeter_lf: "Perimeter", baseboard_net_lf: "Baseboard (net)",
    wall_area_sqft: "Wall area (gross)", opening_area_sqft: "Openings", net_wall_area_sqft: "Wall area (net)",
    volume_cuft: "Volume",
  };
  const COLORS = { wall: "#233c38", fill: "#ffffff", selFill: "#eaf3ee", accent: "#245c50", door: "#8a5a12", window: "#2a6db0", dim: "#60716c", grid: "#e4ebe6", gridMajor: "#cfdad3" };

  const $ = (id) => document.getElementById(id);
  const app = $("sk-app"), svg = $("sk-canvas"), stage = $("sk-stage"), panel = $("sk-panel");
  const statusEl = $("sk-status"), alertEl = $("sk-alert");

  // ---------- state ----------
  let rooms = [];
  let quantities = {};          // server quantities keyed by room id, from last load/save
  let savedJSON = "[]";         // rooms as last saved
  let savedById = {};           // room id -> JSON as last saved (per-room "clean" check)
  let sel = { roomId: null, openingId: null };
  let view = { scale: 2, tx: 40, ty: 40 };   // screen px per inch, translation in px
  let snap = 6, showGrid = true;
  let undoStack = [], redoStack = [];
  let ready = false, saving = false, lastError = null;
  let drag = null;               // active pointer interaction
  const pointers = new Map();
  let pinch = null, spaceDown = false;

  // ---------- helpers ----------
  const clone = (v) => JSON.parse(JSON.stringify(v));
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const round3 = (v) => Math.round(v * 1000) / 1000;
  const snapV = (v) => (snap > 0 ? Math.round(v / snap) * snap : round3(v));
  const findRoom = (id) => rooms.find((r) => r.id === id) || null;
  const selRoom = () => findRoom(sel.roomId);
  const selOpening = () => { const r = selRoom(); return r && sel.openingId ? r.openings.find((o) => o.id === sel.openingId) || null : null; };
  const wallLength = (room, wall) => (wall === "north" || wall === "south" ? room.width : room.length);

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 15) | 64; b[8] = (b[8] & 63) | 128;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }

  /** 186 -> 15' 6"   (quarter-inch precision) */
  function fmtLen(inches) {
    if (!isFinite(inches)) return "";
    const neg = inches < 0;
    let v = Math.round(Math.abs(inches) * 4) / 4;
    let ft = Math.floor(v / 12);
    let inch = Math.round((v - ft * 12) * 100) / 100;
    if (inch >= 12) { ft += 1; inch = 0; }
    return (neg ? "-" : "") + (ft ? `${ft}' ${inch}"` : `${inch}"`);
  }

  /** Accepts 186, 186", 15', 15'6", 15' 6", 15ft 6in, 15.5' (smart quotes from tablets too). */
  function parseLen(text) {
    let s = String(text).trim().toLowerCase()
      .replace(/[‘’′`]/g, "'").replace(/[“”″]|''/g, '"')
      .replace(/feet|foot|ft/g, "'").replace(/inches|inch|in/g, '"');
    let sign = 1;
    if (s.startsWith("-")) { sign = -1; s = s.slice(1).trim(); }
    const num = "(\\d+(?:\\.\\d+)?|\\.\\d+)";
    let m = s.match(new RegExp(`^${num}\\s*'\\s*(?:${num}\\s*"?)?$`));
    if (m) return sign * (parseFloat(m[1]) * 12 + (m[2] ? parseFloat(m[2]) : 0));
    m = s.match(new RegExp(`^${num}\\s*"?$`));
    if (m) return sign * parseFloat(m[1]);
    return NaN;
  }

  function fmtNum(v, digits = 1) {
    const n = typeof v === "number" ? v : parseFloat(v);
    if (!isFinite(n)) return String(v);
    return n.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  function unitFor(key) {
    if (/(_sqft|_sf|_area)$/.test(key)) return "SF";
    if (/(_lf|_ft|perimeter)$/.test(key)) return "LF";
    if (/(_cuft|_cf|volume)$/.test(key)) return "CF";
    if (/(_in|_inches)$/.test(key)) return "in";
    return "";
  }
  const humanize = (key) => QTY_LABELS[key] || key.replace(/_(sqft|sf|lf|cuft|cf|in)$/, "").replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

  function previewQuantities(r) {
    const per = 2 * (r.width + r.length);
    const op = r.openings.reduce((s, o) => s + o.width * o.height, 0);
    return {
      floor_area_sqft: (r.width * r.length) / 144,
      ceiling_area_sqft: (r.width * r.length) / 144,
      perimeter_lf: per / 12,
      wall_area_sqft: (per * r.height) / 144,
      opening_area_sqft: op / 144,
      net_wall_area_sqft: (per * r.height - op) / 144,
      baseboard_net_lf: Math.max(0, per - r.openings.filter(o => o.type === "door").reduce((s, o) => s + o.width, 0)) / 12,
    };
  }

  const roomClean = (r) => savedById[r.id] === JSON.stringify(r);
  /** Server quantities when the room is unchanged since the last save; otherwise a browser preview. */
  function quantitiesFor(r) {
    const server = quantities[r.id];
    if (server && typeof server === "object" && roomClean(r)) {
      if ("floor_area_sq_ft" in server) return { values: {
        floor_area_sqft: server.floor_area_sq_ft,
        ceiling_area_sqft: server.ceiling_area_sq_ft,
        perimeter_lf: server.perimeter_lin_ft,
        wall_area_sqft: server.wall_area_gross_sq_ft,
        net_wall_area_sqft: server.wall_area_net_sq_ft,
        baseboard_net_lf: server.baseboard_net_lin_ft
      }, preview: false };
      return { values: server, preview: false };
    }
    return { values: previewQuantities(r), preview: true };
  }

  function el(tag, attrs, parent, text) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  }
  function h(tag, attrs, ...children) {
    const n = document.createElement(tag);
    for (const k in attrs || {}) {
      const v = attrs[k];
      if (v === undefined || v === null || v === false) continue;
      if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (k === "dataset") Object.assign(n.dataset, v);
      else if (k in n && typeof v !== "string") n[k] = v;
      else n.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) n.append(c);
    return n;
  }

  // ---------- dirty / status ----------
  const isDirty = () => JSON.stringify(rooms) !== savedJSON;

  function setStatus() {
    let state, text;
    if (!ready) { state = lastError ? "error" : "loading"; text = lastError ? "Plan could not be loaded" : "Loading plan…"; }
    else if (saving) { state = "saving"; text = "Saving…"; }
    else if (lastError) { state = "error"; text = isDirty() ? "Not saved — see message" : "Error"; }
    else if (isDirty()) { state = "dirty"; text = "Unsaved changes"; }
    else { state = "saved"; text = "All changes saved"; }
    app.dataset.status = state;
    statusEl.textContent = text;
    $("sk-save").disabled = !ready || saving || !CFG.apiUrl || !isDirty();
    $("sk-undo").disabled = !ready || !undoStack.length;
    $("sk-redo").disabled = !ready || !redoStack.length;
    $("sk-delete").disabled = !ready || !sel.roomId;
    $("sk-add-room").disabled = !ready || rooms.length >= LIMITS.rooms;
    $("sk-empty").hidden = !ready || rooms.length > 0;
  }

  function showAlert(title, items, actions) {
    alertEl.replaceChildren(h("strong", {}, title));
    if (items && items.length) alertEl.append(h("ul", {}, items.map((it) => h("li", {}, it))));
    if (actions && actions.length) alertEl.append(h("div", {}, actions));
    alertEl.hidden = false;
  }
  function clearAlert() { alertEl.hidden = true; alertEl.replaceChildren(); lastError = null; }

  // ---------- history ----------
  function snapshot() { return JSON.stringify({ rooms, sel }); }
  function pushUndo(before) {
    undoStack.push(before || snapshot());
    if (undoStack.length > 150) undoStack.shift();
    redoStack = [];
  }
  function restore(snap) {
    const s = JSON.parse(snap);
    rooms = s.rooms;
    sel = findRoom(s.sel.roomId) ? s.sel : { roomId: null, openingId: null };
  }
  function undo() { if (!undoStack.length) return; redoStack.push(snapshot()); restore(undoStack.pop()); changed(true); }
  function redo() { if (!redoStack.length) return; undoStack.push(snapshot()); restore(redoStack.pop()); changed(true); }

  /** Apply a mutation as one undoable step. */
  function commit(mutator) {
    const before = snapshot();
    mutator();
    if (snapshot() !== before) { pushUndo(before); changed(true); }
  }

  let fromPanel = false;   // set while a side-panel field commits, so focus can move (e.g. Tab) before rebuilding
  function changed(rebuildPanel) {
    render();
    if (!rebuildPanel) syncPanelValues();
    else if (fromPanel) schedulePanel();
    else renderPanel();
    setStatus();
  }
  function panelCommit(mutator) { fromPanel = true; try { commit(mutator); } finally { fromPanel = false; } }

  // ---------- geometry ----------
  /** Wall segment in world coords. Offsets run west→east on north/south walls, north→south on east/west walls. */
  function wallSeg(r, wall) {
    switch (wall) {
      case "north": return { x1: r.x, y1: r.y, dx: 1, dy: 0, nx: 0, ny: 1 };
      case "south": return { x1: r.x, y1: r.y + r.length, dx: 1, dy: 0, nx: 0, ny: -1 };
      case "west": return { x1: r.x, y1: r.y, dx: 0, dy: 1, nx: 1, ny: 0 };
      default: return { x1: r.x + r.width, y1: r.y, dx: 0, dy: 1, nx: -1, ny: 0 };
    }
  }

  function fitOpenings(r) {
    for (const o of r.openings) {
      const len = wallLength(r, o.wall);
      if (o.width > len) o.width = len;
      o.offset = round3(clamp(o.offset, 0, len - o.width));
      if (o.height > r.height) o.height = r.height;
    }
  }

  function bounds(list) {
    if (!list.length) return { x: 0, y: 0, w: 240, h: 180 };
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const r of list) { x0 = Math.min(x0, r.x); y0 = Math.min(y0, r.y); x1 = Math.max(x1, r.x + r.width); y1 = Math.max(y1, r.y + r.length); }
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  }

  // ---------- view ----------
  const stageSize = () => { const b = svg.getBoundingClientRect(); return { w: b.width || 800, h: b.height || 500 }; };
  function toWorld(clientX, clientY) {
    const b = svg.getBoundingClientRect();
    return { x: (clientX - b.left - view.tx) / view.scale, y: (clientY - b.top - view.ty) / view.scale };
  }
  function zoomAt(factor, sx, sy) {
    const s = stageSize();
    if (sx === undefined) { sx = s.w / 2; sy = s.h / 2; }
    const ns = clamp(view.scale * factor, 0.15, 24);
    view.tx = sx - ((sx - view.tx) * ns) / view.scale;
    view.ty = sy - ((sy - view.ty) * ns) / view.scale;
    view.scale = ns;
    render();
  }
  function fit() {
    const s = stageSize(), b = bounds(rooms), pad = 70;
    view.scale = clamp(Math.min((s.w - pad * 2) / Math.max(b.w, 60), (s.h - pad * 2) / Math.max(b.h, 60)), 0.15, 8);
    view.tx = (s.w - b.w * view.scale) / 2 - b.x * view.scale;
    view.ty = (s.h - b.h * view.scale) / 2 - b.y * view.scale;
    render();
  }

  // ---------- drawing (shared by canvas, print and SVG export) ----------
  /** Draw one room into `g`. `px` = screen pixels per inch, used to keep text and markers legible. */
  function drawRoom(g, r, px, opts) {
    const selected = opts.interactive && r.id === sel.roomId;
    const grp = el("g", { "data-room": r.id }, g);
    el("rect", {
      x: r.x, y: r.y, width: r.width, height: r.length,
      fill: selected ? COLORS.selFill : COLORS.fill, stroke: selected ? COLORS.accent : COLORS.wall,
      "stroke-width": selected ? 3 : 2.5, "vector-effect": "non-scaling-stroke",
      "data-hit": opts.interactive ? "room" : null, "data-id": r.id,
    }, grp);

    for (const o of r.openings) drawOpening(grp, r, o, px, opts);

    const fs = 13 / px, wpx = r.width * px, lpx = r.length * px;
    const cx = r.x + r.width / 2, cy = r.y + r.length / 2;
    const textAttrs = { "text-anchor": "middle", "font-family": "system-ui,-apple-system,Segoe UI,sans-serif", "pointer-events": "none" };
    if (wpx > 40 && lpx > 24) {
      const q = quantitiesFor(r).values;
      const area = q.floor_area_sqft !== undefined ? q.floor_area_sqft : (r.width * r.length) / 144;
      const name = wpx < 110 && r.name.length > 12 ? r.name.slice(0, 11) + "…" : r.name;
      const big = lpx > 70 && wpx > 120;
      el("text", { ...textAttrs, x: cx, y: cy - (big ? fs * 0.9 : lpx > 50 ? fs * 0.2 : -fs * 0.35), "font-size": fs * 1.05, "font-weight": 650, fill: COLORS.wall }, grp, name);
      if (big) el("text", { ...textAttrs, x: cx, y: cy + fs * 0.45, "font-size": fs * 0.9, fill: COLORS.wall }, grp, `${fmtLen(r.width)} × ${fmtLen(r.length)}`);
      if (lpx > 50) el("text", { ...textAttrs, x: cx, y: cy + fs * (big ? 1.75 : 1.15), "font-size": fs * 0.85, fill: COLORS.dim }, grp, `${fmtNum(area)} SF · ${fmtLen(r.height)} ceiling`);
    }
    return grp;
  }

  function drawOpening(g, r, o, px, opts) {
    const s = wallSeg(r, o.wall);
    const ax = s.x1 + s.dx * o.offset, ay = s.y1 + s.dy * o.offset;
    const bx = ax + s.dx * o.width, by = ay + s.dy * o.width;
    const t = Math.max(5, 7 / px); // wall thickness drawn for the opening, in inches
    const selected = opts.interactive && o.id === sel.openingId;
    const color = o.type === "door" ? COLORS.door : COLORS.window;
    const og = el("g", {}, g);
    // Knock out the wall line.
    el("rect", {
      x: Math.min(ax, bx) - (s.dx ? 0 : t / 2), y: Math.min(ay, by) - (s.dy ? 0 : t / 2),
      width: s.dx ? o.width : t, height: s.dy ? o.width : t, fill: "#ffffff", stroke: "none",
    }, og);
    if (o.type === "door") {
      const qx = ax + s.nx * o.width, qy = ay + s.ny * o.width;      // leaf drawn open, swinging into the room
      const sweep = s.nx * s.dy - s.ny * s.dx > 0 ? 1 : 0;
      el("line", { x1: ax, y1: ay, x2: qx, y2: qy, stroke: color, "stroke-width": 2, "vector-effect": "non-scaling-stroke" }, og);
      el("path", { d: `M ${qx} ${qy} A ${o.width} ${o.width} 0 0 ${sweep} ${bx} ${by}`, fill: "none", stroke: color, "stroke-width": 1, "stroke-dasharray": "4 3", "vector-effect": "non-scaling-stroke" }, og);
      el("line", { x1: ax - s.nx * t / 2, y1: ay - s.ny * t / 2, x2: ax + s.nx * t / 2, y2: ay + s.ny * t / 2, stroke: COLORS.wall, "stroke-width": 2, "vector-effect": "non-scaling-stroke" }, og);
      el("line", { x1: bx - s.nx * t / 2, y1: by - s.ny * t / 2, x2: bx + s.nx * t / 2, y2: by + s.ny * t / 2, stroke: COLORS.wall, "stroke-width": 2, "vector-effect": "non-scaling-stroke" }, og);
    } else {
      for (const k of [-0.5, 0, 0.5]) {
        el("line", { x1: ax + s.nx * t * k, y1: ay + s.ny * t * k, x2: bx + s.nx * t * k, y2: by + s.ny * t * k, stroke: color, "stroke-width": k ? 1.5 : 1, "vector-effect": "non-scaling-stroke" }, og);
      }
      for (const [px1, py1] of [[ax, ay], [bx, by]]) {
        el("line", { x1: px1 - s.nx * t / 2, y1: py1 - s.ny * t / 2, x2: px1 + s.nx * t / 2, y2: py1 + s.ny * t / 2, stroke: color, "stroke-width": 1.5, "vector-effect": "non-scaling-stroke" }, og);
      }
    }
    if (opts.interactive) {
      // Generous transparent hit target along the wall (selected room's targets go in a layer above all rooms).
      const ht = Math.max(t, 16 / px);
      el("rect", {
        x: Math.min(ax, bx) - (s.dx ? 0 : ht / 2), y: Math.min(ay, by) - (s.dy ? 0 : ht / 2),
        width: s.dx ? o.width : ht, height: s.dy ? o.width : ht,
        fill: selected ? "rgba(36,92,80,.18)" : "transparent", stroke: selected ? COLORS.accent : "none",
        "stroke-width": 2, "vector-effect": "non-scaling-stroke",
        "data-hit": "opening", "data-id": r.id, "data-opening": o.id, "data-wall": o.wall,
      }, opts.hitLayer && r.id === sel.roomId ? opts.hitLayer : og);
    }
    if (selected || opts.labels) {
      const fs = (opts.labels ? 10 : 12) / px;
      const mx = (ax + bx) / 2 - s.nx * (t + fs), my = (ay + by) / 2 - s.ny * (t + fs) + fs * 0.35;
      el("text", { x: mx, y: my, "text-anchor": "middle", "font-size": fs, "font-family": "system-ui,sans-serif", fill: color, "font-weight": 600, "pointer-events": "none" }, og,
        `${o.type === "door" ? "D" : "W"} ${fmtLen(o.width)}${selected ? ` @ ${fmtLen(o.offset)}` : ""}`);
    }
  }

  function dimLine(g, x1, y1, x2, y2, label, px, vertical) {
    const tick = 6 / px, fs = 12 / px;
    const attrs = { stroke: COLORS.accent, "stroke-width": 1, "vector-effect": "non-scaling-stroke", "pointer-events": "none" };
    el("line", { ...attrs, x1, y1, x2, y2 }, g);
    if (vertical) {
      el("line", { ...attrs, x1: x1 - tick, y1, x2: x1 + tick, y2: y1 }, g);
      el("line", { ...attrs, x1: x2 - tick, y1: y2, x2: x2 + tick, y2 }, g);
    } else {
      el("line", { ...attrs, x1, y1: y1 - tick, x2: x1, y2: y1 + tick }, g);
      el("line", { ...attrs, x1: x2, y1: y2 - tick, x2, y2: y2 + tick }, g);
    }
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    const w = (label.length * 7 + 10) / px;
    const bg = vertical
      ? { x: mx - fs * 0.8, y: my - w / 2, width: fs * 1.6, height: w }
      : { x: mx - w / 2, y: my - fs * 0.8, width: w, height: fs * 1.6 };
    el("rect", { ...bg, fill: "#fbfcfa", rx: 3 / px, "pointer-events": "none" }, g);
    el("text", { x: mx, y: my + fs * 0.35, "text-anchor": "middle", "font-size": fs, "font-family": "system-ui,sans-serif", "font-weight": 600, fill: COLORS.accent, "pointer-events": "none",
      transform: vertical ? `rotate(-90 ${mx} ${my})` : null }, g, label);
  }

  // ---------- canvas render ----------
  function render() {
    const s = stageSize();
    svg.setAttribute("viewBox", `0 0 ${s.w} ${s.h}`);
    svg.replaceChildren();
    const world = el("g", { transform: `translate(${view.tx} ${view.ty}) scale(${view.scale})` }, svg);
    const px = view.scale;
    if (showGrid) drawGrid(world, s);
    const layer = el("g", {}, world);
    const hitLayer = el("g", {}, world);   // selected room's opening targets: above other rooms, below handles
    const over = el("g", {}, world);
    const ordered = rooms.filter((r) => r.id !== sel.roomId);
    if (selRoom()) ordered.push(selRoom());
    for (const r of ordered) drawRoom(layer, r, px, { interactive: true, hitLayer });

    const r = selRoom();
    if (r && ready) {
      const gap = 22 / px;
      dimLine(over, r.x, r.y - gap, r.x + r.width, r.y - gap, fmtLen(r.width), px, false);
      dimLine(over, r.x - gap, r.y, r.x - gap, r.y + r.length, fmtLen(r.length), px, true);
      const hs = (matchMedia("(pointer:coarse)").matches ? 18 : 10) / px;
      const handles = { nw: [0, 0], n: [0.5, 0], ne: [1, 0], e: [1, 0.5], se: [1, 1], s: [0.5, 1], sw: [0, 1], w: [0, 0.5] };
      for (const k in handles) {
        const [fx, fy] = handles[k];
        el("rect", {
          x: r.x + r.width * fx - hs / 2, y: r.y + r.length * fy - hs / 2, width: hs, height: hs, rx: 2 / px,
          fill: "#ffffff", stroke: COLORS.accent, "stroke-width": 1.5, "vector-effect": "non-scaling-stroke",
          "data-hit": "handle", "data-handle": k, "data-id": r.id,
        }, over);
      }
    }
    $("sk-zoom").textContent = `${Math.round((view.scale / 2) * 100)}%`;
  }

  function drawGrid(world, s) {
    const x0 = -view.tx / view.scale, y0 = -view.ty / view.scale;
    const x1 = x0 + s.w / view.scale, y1 = y0 + s.h / view.scale;
    const lines = (step, color) => {
      if (step * view.scale < 7) return;
      let d = "";
      for (let x = Math.floor(x0 / step) * step; x <= x1; x += step) d += `M${x} ${y0}V${y1}`;
      for (let y = Math.floor(y0 / step) * step; y <= y1; y += step) d += `M${x0} ${y}H${x1}`;
      el("path", { d, stroke: color, "stroke-width": 1, "vector-effect": "non-scaling-stroke", fill: "none", "pointer-events": "none" }, world);
    };
    const minor = snap > 0 ? snap : 6;
    if (minor < 12) lines(minor, COLORS.grid);
    lines(12 * view.scale >= 7 ? 12 : 120, COLORS.gridMajor);
  }

  // ---------- pointer interaction ----------
  function startPan(e) {
    drag = { mode: "pan", sx: e.clientX, sy: e.clientY, tx: view.tx, ty: view.ty, moved: false };
    svg.classList.add("sk-panning");
  }

  svg.addEventListener("pointerdown", (e) => {
    svg.focus({ preventScroll: true });
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { svg.setPointerCapture(e.pointerId); } catch (_) { /* ignore */ }
    if (pointers.size === 2) {
      // Pinch: finish any drag as an undoable step, then zoom/pan.
      finishDrag();
      const [a, b] = [...pointers.values()];
      pinch = { dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2, scale: view.scale, tx: view.tx, ty: view.ty };
      return;
    }
    if (pointers.size > 2) return;
    const hit = e.target.closest ? e.target.closest("[data-hit]") : null;
    if (e.button === 1 || spaceDown || !hit || !ready) { startPan(e); return; }
    if (e.button !== 0) return;
    e.preventDefault();
    const w = toWorld(e.clientX, e.clientY);
    const roomId = hit.dataset.id;
    const room = findRoom(roomId);
    if (!room) return;
    const before = snapshot();
    if (hit.dataset.hit === "handle") {
      drag = { mode: "resize", handle: hit.dataset.handle, start: w, orig: clone(room), before, moved: false };
    } else if (hit.dataset.hit === "opening") {
      const changedSel = sel.roomId !== roomId || sel.openingId !== hit.dataset.opening;
      sel = { roomId, openingId: hit.dataset.opening };
      const o = selOpening();
      drag = { mode: "opening", start: w, orig: o.offset, before, moved: false };
      if (changedSel) { render(); schedulePanel(); setStatus(); }
    } else {
      const changedSel = sel.roomId !== roomId || sel.openingId;
      sel = { roomId, openingId: null };
      drag = { mode: "move", start: w, orig: clone(room), before, moved: false };
      if (changedSel) { render(); schedulePanel(); setStatus(); }
    }
  });

  svg.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && pointers.size >= 2) {
      const [a, b] = [...pointers.values()];
      const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1;
      const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      const bb = svg.getBoundingClientRect();
      const ns = clamp((pinch.scale * dist) / pinch.dist, 0.15, 24);
      const ox = pinch.mx - bb.left, oy = pinch.my - bb.top;
      view.scale = ns;
      view.tx = ox - ((ox - pinch.tx) * ns) / pinch.scale + (mx - pinch.mx);
      view.ty = oy - ((oy - pinch.ty) * ns) / pinch.scale + (my - pinch.my);
      render();
      return;
    }
    if (!drag) return;
    if (drag.mode === "pan") {
      const dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
      if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
      view.tx = drag.tx + dx; view.ty = drag.ty + dy;
      render();
      return;
    }
    const w = toWorld(e.clientX, e.clientY);
    const dx = w.x - drag.start.x, dy = w.y - drag.start.y;
    if (!drag.moved && Math.hypot(dx, dy) * view.scale < 3) return;
    drag.moved = true;
    const r = selRoom();
    if (!r) return;
    const o0 = drag.orig;
    if (drag.mode === "move") {
      r.x = clamp(snapV(o0.x + dx), -LIMITS.maxCoord, LIMITS.maxCoord);
      r.y = clamp(snapV(o0.y + dy), -LIMITS.maxCoord, LIMITS.maxCoord);
    } else if (drag.mode === "resize") {
      resizeRoom(r, o0, drag.handle, dx, dy);
    } else if (drag.mode === "opening") {
      const o = selOpening();
      if (!o) return;
      const along = o.wall === "north" || o.wall === "south" ? dx : dy;
      o.offset = round3(clamp(snapV(drag.orig + along), 0, wallLength(r, o.wall) - o.width));
    }
    render();
    syncPanelValues();
    setStatus();
  });

  function resizeRoom(r, o0, handle, dx, dy) {
    const right = o0.x + o0.width, bottom = o0.y + o0.length, min = LIMITS.minSize;
    let x = o0.x, y = o0.y, w = o0.width, l = o0.length;
    if (handle.includes("w")) { x = clamp(snapV(o0.x + dx), right - LIMITS.maxSpan, right - min); w = right - x; }
    if (handle.includes("e")) { w = clamp(snapV(right + dx) - o0.x, min, LIMITS.maxSpan); }
    if (handle.includes("n")) { y = clamp(snapV(o0.y + dy), bottom - LIMITS.maxSpan, bottom - min); l = bottom - y; }
    if (handle.includes("s")) { l = clamp(snapV(bottom + dy) - o0.y, min, LIMITS.maxSpan); }
    Object.assign(r, { x: round3(x), y: round3(y), width: round3(w), length: round3(l) });
    // Keep openings where they were in the world when the west/north edge moves.
    r.openings = clone(o0.openings);
    for (const o of r.openings) {
      if ((o.wall === "north" || o.wall === "south") && x !== o0.x) o.offset -= x - o0.x;
      if ((o.wall === "east" || o.wall === "west") && y !== o0.y) o.offset -= y - o0.y;
    }
    fitOpenings(r);
  }

  function finishDrag() {
    if (!drag) return;
    const d = drag;
    drag = null;
    svg.classList.remove("sk-panning");
    if (d.mode === "pan") {
      if (!d.moved && ready && (sel.roomId || sel.openingId)) { sel = { roomId: null, openingId: null }; render(); schedulePanel(); setStatus(); }
      return;
    }
    if (d.moved && d.before !== snapshot()) pushUndo(d.before);
    changed(true);
  }

  function endPointer(e) {
    pointers.delete(e.pointerId);
    if (pinch) { if (pointers.size < 2) pinch = null; return; }
    finishDrag();
  }
  svg.addEventListener("pointerup", endPointer);
  svg.addEventListener("pointercancel", endPointer);
  svg.addEventListener("lostpointercapture", (e) => { if (pointers.has(e.pointerId)) endPointer(e); });

  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const b = svg.getBoundingClientRect();
    const delta = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    zoomAt(Math.exp(-delta * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX - b.left, e.clientY - b.top);
  }, { passive: false });

  // ---------- commands ----------
  function addRoom() {
    if (!ready || rooms.length >= LIMITS.rooms) return;
    const s = stageSize();
    const c = toWorld(svg.getBoundingClientRect().left + s.w / 2, svg.getBoundingClientRect().top + s.h / 2);
    const d = DEFAULTS.room;
    let x = snapV(c.x - d.width / 2), y = snapV(c.y - d.length / 2);
    while (rooms.some((r) => r.x === x && r.y === y)) { x += 24; y += 24; }
    let n = rooms.length + 1;
    while (rooms.some((r) => r.name === `Room ${n}`)) n++;
    commit(() => {
      const room = { id: uuid(), name: `Room ${n}`, x, y, width: d.width, length: d.length, height: d.height, openings: [] };
      rooms.push(room);
      sel = { roomId: room.id, openingId: null };
    });
    focusField("name");
  }

  function deleteSelection() {
    const r = selRoom();
    if (!r) return;
    commit(() => {
      if (sel.openingId) { r.openings = r.openings.filter((o) => o.id !== sel.openingId); sel.openingId = null; }
      else { rooms = rooms.filter((x) => x.id !== r.id); sel = { roomId: null, openingId: null }; }
    });
    svg.focus({ preventScroll: true });
  }

  function addOpening(type) {
    const r = selRoom();
    if (!r || r.openings.length >= LIMITS.openings) return;
    const d = DEFAULTS[type];
    // Prefer the first wall with room for the default width, starting with the wall that has fewest openings.
    const walls = [...WALLS].sort((a, b) => r.openings.filter((o) => o.wall === a).length - r.openings.filter((o) => o.wall === b).length);
    const wall = walls.find((w) => wallLength(r, w) >= d.width) || "north";
    const len = wallLength(r, wall), width = Math.min(d.width, len);
    const opening = { id: uuid(), type, wall, offset: round3(clamp(snapV((len - width) / 2), 0, len - width)), width, height: Math.min(d.height, r.height) };
    commit(() => { r.openings.push(opening); sel.openingId = opening.id; });
  }

  function nudge(dx, dy) {
    const r = selRoom();
    if (!r) return;
    const step = snap || 1;
    commit(() => {
      const o = selOpening();
      if (o) {
        const along = o.wall === "north" || o.wall === "south" ? dx : dy;
        o.offset = round3(clamp(o.offset + along * step, 0, wallLength(r, o.wall) - o.width));
      } else {
        r.x = round3(r.x + dx * step); r.y = round3(r.y + dy * step);
      }
    });
  }

  // ---------- validation ----------
  function validatePlan() {
    const problems = [];
    const ids = new Set();
    for (const r of rooms) {
      const label = r.name ? `“${r.name}”` : "A room";
      if (!r.name.trim()) problems.push({ roomId: r.id, msg: `${label} needs a name.` });
      if (r.name.length > LIMITS.name) problems.push({ roomId: r.id, msg: `${label}: name is longer than ${LIMITS.name} characters.` });
      if (!(r.width > 0 && r.length > 0)) problems.push({ roomId: r.id, msg: `${label}: width and length must be greater than zero.` });
      if (!(r.height > 0 && r.height <= LIMITS.maxHeight)) problems.push({ roomId: r.id, msg: `${label}: ceiling height must be between 0 and ${fmtLen(LIMITS.maxHeight)}.` });
      if (ids.has(r.id)) problems.push({ roomId: r.id, msg: `${label} has a duplicate id.` });
      ids.add(r.id);
      for (const o of r.openings) {
        const ol = `${label} ${o.type} on ${o.wall} wall`;
        if (!(o.width > 0) || !(o.height > 0)) problems.push({ roomId: r.id, openingId: o.id, msg: `${ol}: width and height must be greater than zero.` });
        if (o.offset < 0 || o.offset + o.width > wallLength(r, o.wall) + 1e-6) problems.push({ roomId: r.id, openingId: o.id, msg: `${ol} does not fit on the wall.` });
        if (o.height > r.height) problems.push({ roomId: r.id, openingId: o.id, msg: `${ol} is taller than the ceiling.` });
      }
    }
    return problems;
  }

  // ---------- API ----------
  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : CFG.csrfToken;
  }

  class ApiError extends Error {
    constructor(message, details, kind) { super(message); this.details = details || []; this.kind = kind || "error"; }
  }

  function errorList(body) {
    if (!body || typeof body !== "object") return [];
    const out = [];
    const walk = (v, prefix) => {
      if (typeof v === "string") out.push(prefix ? `${prefix}: ${v}` : v);
      else if (Array.isArray(v)) v.forEach((x) => walk(x, prefix));
      else if (v && typeof v === "object") {
        if (typeof v.message === "string") out.push(v.message);
        else for (const k in v) walk(v[k], k === "non_field_errors" || k === "__all__" ? prefix : (prefix ? `${prefix}.${k}` : k));
      }
    };
    walk(body.errors ?? body.detail ?? body.error ?? body.message ?? null, "");
    return out.slice(0, 20);
  }

  async function api(method, body, retried) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 20000);
    const headers = { Accept: "application/json", "X-Requested-With": "XMLHttpRequest" };
    if (method !== "GET") { headers["Content-Type"] = "application/json"; headers["X-CSRFToken"] = csrfToken(); }
    let res;
    try {
      res = await fetch(CFG.apiUrl, { method, headers, body: body ? JSON.stringify(body) : undefined, credentials: "same-origin", redirect: "manual", signal: ctrl.signal, cache: "no-store" });
    } catch (err) {
      throw new ApiError(err.name === "AbortError" ? "The server took too long to respond." : "Could not reach the server. Check your connection.", [], "network");
    } finally { clearTimeout(timer); }
    if (res.type === "opaqueredirect" || res.status === 401) throw new ApiError("Your sign-in has expired.", [], "auth");
    let data = null;
    const isJson = (res.headers.get("Content-Type") || "").includes("application/json");
    if (isJson) { try { data = await res.json(); } catch (_) { data = null; } }
    if (res.ok) {
      if (!data || !Array.isArray(data.rooms)) throw new ApiError("The server sent an unexpected response.");
      return data;
    }
    if (res.status === 403) {
      // The CSRF token may have rotated (e.g. after signing in again in another tab): retry once with the cookie value.
      if (method !== "GET" && !retried && csrfToken() !== headers["X-CSRFToken"]) return api(method, body, true);
      throw new ApiError("The server refused the request. Your sign-in or security token may have expired.", errorList(data), "auth");
    }
    if (res.status === 400 || res.status === 422) throw new ApiError("The server rejected the plan.", errorList(data), "validation");
    if (res.status === 404) throw new ApiError("The project or measurements service was not found.", errorList(data));
    if (res.status === 409) throw new ApiError("The plan was changed elsewhere. Reload to see the latest version (copy your changes first).", errorList(data));
    if (res.status === 413) throw new ApiError("The plan is too large to save.", errorList(data));
    if (res.status >= 500) throw new ApiError(`The server had a problem (${res.status}). Your changes are still here; try again.`, errorList(data));
    throw new ApiError(`Unexpected response (${res.status}).`, errorList(data));
  }

  function normalizeRooms(list) {
    return list.map((r) => ({
      id: String(r.id), name: String(r.name ?? ""), x: +r.x || 0, y: +r.y || 0,
      width: +r.width || LIMITS.minSize, length: +r.length || LIMITS.minSize, height: +r.height || DEFAULTS.room.height,
      openings: (Array.isArray(r.openings) ? r.openings : []).map((o) => ({
        id: String(o.id), type: o.type === "window" ? "window" : "door", wall: WALLS.includes(o.wall) ? o.wall : "north",
        offset: +o.offset || 0, width: +o.width || DEFAULTS.door.width, height: +o.height || DEFAULTS.door.height,
      })),
    }));
  }

  function adoptSaved(data) {
    quantities = data.quantities && typeof data.quantities === "object" ? data.quantities : {};
    const saved = normalizeRooms(data.rooms);
    savedJSON = JSON.stringify(saved);
    savedById = Object.fromEntries(saved.map((r) => [r.id, JSON.stringify(r)]));
    return saved;
  }

  async function load() {
    ready = false; lastError = null; setStatus();
    if (!CFG.apiUrl) {
      lastError = "unavailable";
      showAlert("The measurements service is not available.", ["Floor plans are stored by the measurements app, which is not installed on this server yet."]);
      setStatus(); render(); renderPanel();
      return;
    }
    try {
      const data = await api("GET");
      rooms = adoptSaved(data);
      undoStack = []; redoStack = [];
      sel = { roomId: null, openingId: null };
      ready = true;
      clearAlert();
      app.dataset.state = "ready";
      fit();
    } catch (err) {
      lastError = err.message;
      app.dataset.state = "error";
      showAlert(`Could not load the floor plan. ${err.message}`, err.details,
        [h("button", { type: "button", onclick: load }, "Try again")]);
    }
    setStatus(); render(); renderPanel();
  }

  async function save() {
    if (!ready || saving || !isDirty()) return;
    const problems = validatePlan();
    if (problems.length) {
      lastError = "validation";
      showAlert("Fix these before saving:", problems.map((p) => h("button", { type: "button", class: "sk-linkish", onclick: () => { sel = { roomId: p.roomId, openingId: p.openingId || null }; render(); renderPanel(); setStatus(); } }, p.msg)));
      setStatus();
      return;
    }
    saving = true; clearAlert(); setStatus();
    const sent = JSON.stringify(rooms);
    try {
      const data = await api("PUT", { rooms: JSON.parse(sent) });
      const saved = adoptSaved(data);
      // Adopt the server's normalized rooms unless the user kept editing while the request was in flight.
      if (JSON.stringify(rooms) === sent) {
        rooms = saved;
        if (!findRoom(sel.roomId)) sel = { roomId: null, openingId: null };
      }
      lastError = null;
    } catch (err) {
      lastError = err.message;
      const actions = [];
      if (err.kind === "auth") actions.push(h("a", { href: CFG.loginUrl, target: "_blank", rel: "noopener" }, "Sign in again in a new tab"), " then press Save again. Your changes stay on this page.");
      showAlert(`Save failed. ${err.message}`, err.details, actions);
    } finally {
      saving = false;
      render(); renderPanel(); setStatus();
    }
  }

  // ---------- side panel ----------
  let panelTimer = null;
  function schedulePanel() {
    clearTimeout(panelTimer);
    panelTimer = setTimeout(renderPanel, 0);   // after focus has moved, so it can be restored
  }

  function focusField(key) {
    setTimeout(() => { const f = panel.querySelector(`[data-key="${key}"]`); if (f) { f.focus(); if (f.select) f.select(); } }, 10);
  }

  function lengthField(label, key, value, apply, opts = {}) {
    const id = `sk-f-${key}`;
    const input = h("input", { id, type: "text", inputmode: "decimal", autocomplete: "off", value: fmtLen(value), "data-key": key, "data-len": "1", "aria-describedby": `${id}-err` });
    const err = h("div", { class: "sk-err", id: `${id}-err`, role: "alert" });
    const commitValue = () => {
      const v = parseLen(input.value);
      const msg = !isFinite(v) ? "Enter a length like 12' 6\" or 150" : opts.check ? opts.check(v) : null;
      if (msg) { input.setAttribute("aria-invalid", "true"); err.textContent = msg; return; }
      input.removeAttribute("aria-invalid"); err.textContent = "";
      panelCommit(() => apply(round3(v)));
      input.value = fmtLen(opts.read ? opts.read() : v);
    };
    input.addEventListener("change", commitValue);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); commitValue(); } if (e.key === "Escape") { input.value = fmtLen(opts.read ? opts.read() : value); input.blur(); } });
    return h("div", { class: `sk-field ${opts.wide ? "sk-wide" : ""}` }, h("label", { for: id }, label), input, err);
  }

  function selectField(label, key, value, options, apply) {
    const id = `sk-f-${key}`;
    const s = h("select", { id, "data-key": key }, options.map(([v, t]) => h("option", { value: v, selected: v === value }, t)));
    s.addEventListener("change", () => panelCommit(() => apply(s.value)));
    return h("div", { class: "sk-field" }, h("label", { for: id }, label), s);
  }

  function qtyTable(r) {
    const { values, preview } = quantitiesFor(r);
    const rows = [];
    for (const [k, v] of Object.entries(values)) {
      if (v === null || (typeof v === "object")) continue;
      const unit = unitFor(k);
      rows.push(h("tr", {}, h("td", {}, humanize(k)), h("td", {}, `${fmtNum(v, unit ? 1 : 0)}${unit ? " " + unit : ""}`)));
    }
    return [
      h("h3", {}, "Quantities", h("span", { class: `sk-badge ${preview ? "sk-preview" : ""}` }, preview ? "Preview" : "Saved")),
      h("table", { class: "sk-qty" }, h("tbody", {}, rows)),
      h("p", { class: "sk-note" }, preview
        ? "Calculated in your browser while editing. Saved quantities come from the measurements service after you save."
        : CFG.mode === "mock" ? "From the development mock (illustrative only)." : "From the measurements service."),
    ];
  }

  function renderPanel() {
    clearTimeout(panelTimer);
    const active = document.activeElement;
    const activeKey = active && panel.contains(active) ? active.dataset.key : null;
    panel.replaceChildren();
    if (!ready) { panel.append(h("p", { class: "muted" }, lastError ? "Editing is unavailable until the plan loads." : "Loading…")); return; }
    const r = selRoom();
    if (!r) renderSummary(); else renderRoom(r);
    if (activeKey) { const f = panel.querySelector(`[data-key="${activeKey}"]`); if (f) f.focus({ preventScroll: true }); }
    const act = panel.querySelector(".sk-active");
    if (act && !activeKey) act.scrollIntoView({ block: "nearest" });
  }

  function renderSummary() {
    let area = 0, openings = 0, allSaved = true;
    for (const r of rooms) {
      const q = quantitiesFor(r);
      if (q.preview) allSaved = false;
      area += parseFloat(q.values.floor_area_sqft ?? (r.width * r.length) / 144) || 0;
      openings += r.openings.length;
    }
    panel.append(
      h("h2", {}, "Plan summary"),
      h("div", { class: "sk-totals" },
        h("div", {}, h("small", {}, "Rooms"), h("strong", {}, String(rooms.length))),
        h("div", {}, h("small", {}, "Floor area"), h("strong", {}, `${fmtNum(area)} SF`)),
        h("div", {}, h("small", {}, "Doors & windows"), h("strong", {}, String(openings))),
        h("div", {}, h("small", {}, "Plan extent"), h("strong", {}, rooms.length ? `${fmtLen(bounds(rooms).w)} × ${fmtLen(bounds(rooms).h)}` : "—"))),
      h("p", { class: "sk-note" }, allSaved ? "Totals use saved quantities." : "Includes browser previews for unsaved rooms."),
      h("h3", {}, "Rooms"),
      rooms.length
        ? h("ul", { class: "sk-roomlist" }, rooms.map((x) => h("li", {}, h("button", { type: "button", onclick: () => { sel = { roomId: x.id, openingId: null }; render(); renderPanel(); setStatus(); } },
            h("span", {}, x.name || "(unnamed)"), h("span", { class: "muted" }, `${fmtLen(x.width)} × ${fmtLen(x.length)}`)))))
        : h("p", { class: "muted" }, "No rooms yet."),
      h("div", { class: "sk-row" }, h("button", { type: "button", onclick: addRoom, disabled: rooms.length >= LIMITS.rooms }, "+ Add room")),
      h("h3", {}, "Tips"),
      h("p", { class: "sk-note" }, "Click a room to select it. Drag to move; drag the square handles to resize. Lengths accept 12' 6\", 12'6, 150 or 150\". Offsets are measured from the west end of north/south walls and from the north end of east/west walls."),
    );
  }

  function renderRoom(r) {
    const nameId = "sk-f-name";
    const name = h("input", { id: nameId, type: "text", value: r.name, maxlength: LIMITS.name, "data-key": "name", autocomplete: "off" });
    name.addEventListener("change", () => {
      const v = name.value.trim();
      if (!v) { name.setAttribute("aria-invalid", "true"); name.value = r.name; return; }
      name.removeAttribute("aria-invalid");
      panelCommit(() => { r.name = v; });
    });
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") name.blur(); });

    const fields = h("div", { class: "sk-fields" },
      h("div", { class: "sk-field sk-wide" }, h("label", { for: nameId }, "Room name"), name),
      lengthField("Width (E–W)", "width", r.width, (v) => { r.width = v; fitOpenings(r); },
        { check: (v) => v < LIMITS.minSize || v > LIMITS.maxSpan ? `Between ${fmtLen(LIMITS.minSize)} and ${fmtLen(LIMITS.maxSpan)}` : null, read: () => r.width }),
      lengthField("Length (N–S)", "length", r.length, (v) => { r.length = v; fitOpenings(r); },
        { check: (v) => v < LIMITS.minSize || v > LIMITS.maxSpan ? `Between ${fmtLen(LIMITS.minSize)} and ${fmtLen(LIMITS.maxSpan)}` : null, read: () => r.length }),
      lengthField("Ceiling height", "height", r.height, (v) => { r.height = v; },
        { check: (v) => v <= 0 || v > LIMITS.maxHeight ? `Between 1" and ${fmtLen(LIMITS.maxHeight)}` : r.openings.some((o) => o.height > v) ? "Lower than a door or window" : null, read: () => r.height }),
      h("div", {}),
      lengthField("X (from west)", "x", r.x, (v) => { r.x = v; }, { check: (v) => Math.abs(v) > LIMITS.maxCoord ? "Too far from origin" : null, read: () => r.x }),
      lengthField("Y (from north)", "y", r.y, (v) => { r.y = v; }, { check: (v) => Math.abs(v) > LIMITS.maxCoord ? "Too far from origin" : null, read: () => r.y }),
    );

    const openings = r.openings.map((o, i) => {
      const k = (f) => `o-${o.id}-${f}`;
      const len = () => wallLength(r, o.wall);
      return h("div", { class: `sk-opening ${o.id === sel.openingId ? "sk-active" : ""}` },
        h("div", { class: "sk-opening-head" },
          h("button", { type: "button", onclick: () => { sel.openingId = o.id; render(); renderPanel(); } }, `${o.type === "door" ? "Door" : "Window"} ${i + 1}`),
          h("button", { type: "button", class: "danger", "aria-label": `Remove ${o.type} ${i + 1}`, onclick: () => commit(() => { r.openings = r.openings.filter((x) => x.id !== o.id); if (sel.openingId === o.id) sel.openingId = null; }) }, "Remove")),
        h("div", { class: "sk-fields" },
          selectField("Type", k("type"), o.type, [["door", "Door"], ["window", "Window"]], (v) => { o.type = v; }),
          selectField("Wall", k("wall"), o.wall, WALLS.map((w) => [w, w[0].toUpperCase() + w.slice(1)]), (v) => { o.wall = v; fitOpenings(r); }),
          lengthField("Offset", k("offset"), o.offset, (v) => { o.offset = v; }, { check: (v) => v < 0 ? "Cannot be negative" : v + o.width > len() ? `Max ${fmtLen(len() - o.width)} on this wall` : null, read: () => o.offset }),
          lengthField("Width", k("width"), o.width, (v) => { o.width = v; }, { check: (v) => v <= 0 ? "Must be more than 0" : o.offset + v > len() ? `Max ${fmtLen(len() - o.offset)} at this offset` : null, read: () => o.width }),
          lengthField("Height", k("height"), o.height, (v) => { o.height = v; }, { check: (v) => v <= 0 ? "Must be more than 0" : v > r.height ? "Taller than the ceiling" : null, read: () => o.height }),
        ));
    });

    panel.append(...[
      h("h2", {}, r.name || "Room"),
      fields,
      qtyTable(r),
      h("h3", {}, `Doors & windows (${r.openings.length})`),
      openings.length ? openings : h("p", { class: "muted" }, "None yet."),
      h("div", { class: "sk-row" },
        h("button", { type: "button", class: "secondary", onclick: () => addOpening("door"), disabled: r.openings.length >= LIMITS.openings }, "+ Door"),
        h("button", { type: "button", class: "secondary", onclick: () => addOpening("window"), disabled: r.openings.length >= LIMITS.openings }, "+ Window")),
      h("div", { class: "sk-row" },
        h("button", { type: "button", class: "danger", onclick: () => { sel.openingId = null; deleteSelection(); } }, "Delete room"),
        h("button", { type: "button", class: "secondary", onclick: () => { sel = { roomId: null, openingId: null }; render(); renderPanel(); setStatus(); } }, "Done")),
    ].flat());
  }

  /** Update visible field values during a drag without rebuilding the panel (keeps focus). */
  function syncPanelValues() {
    const r = selRoom();
    if (!r) return;
    const map = { x: r.x, y: r.y, width: r.width, length: r.length, height: r.height };
    for (const o of r.openings) { map[`o-${o.id}-offset`] = o.offset; map[`o-${o.id}-width`] = o.width; }
    for (const input of panel.querySelectorAll("input[data-len]")) {
      const key = input.dataset.key;
      if (key in map && input !== document.activeElement) input.value = fmtLen(map[key]);
    }
  }

  // ---------- print / export ----------
  function buildPlanSvg(forExport) {
    const b = bounds(rooms);
    const pad = Math.max(b.w, b.h) * 0.06 + 24;
    const px = 1000 / Math.max(b.w + pad * 2, 1);   // nominal pixels per inch for a ~1000px-wide drawing
    const root = document.createElementNS(NS, "svg");
    root.setAttribute("xmlns", NS);
    root.setAttribute("viewBox", `${b.x - pad} ${b.y - pad} ${b.w + pad * 2} ${b.h + pad * 2}`);
    if (forExport) { root.setAttribute("width", Math.round((b.w + pad * 2) * px)); root.setAttribute("height", Math.round((b.h + pad * 2) * px)); }
    el("rect", { x: b.x - pad, y: b.y - pad, width: b.w + pad * 2, height: b.h + pad * 2, fill: "#ffffff" }, root);
    for (const r of rooms) drawRoom(root, r, px, { interactive: false, labels: true });
    // Overall dimensions.
    const g = el("g", {}, root);
    if (rooms.length) {
      dimLine(g, b.x, b.y - pad * 0.5, b.x + b.w, b.y - pad * 0.5, fmtLen(b.w), px, false);
      dimLine(g, b.x - pad * 0.5, b.y, b.x - pad * 0.5, b.y + b.h, fmtLen(b.h), px, true);
    }
    // North arrow.
    const nx = b.x + b.w + pad * 0.55, ny = b.y - pad * 0.6, a = 14 / px;
    el("path", { d: `M ${nx} ${ny - a} L ${nx + a * 0.6} ${ny + a} L ${nx} ${ny + a * 0.5} L ${nx - a * 0.6} ${ny + a} Z`, fill: COLORS.wall }, root);
    el("text", { x: nx, y: ny - a * 1.3, "text-anchor": "middle", "font-size": 12 / px, "font-family": "system-ui,sans-serif", "font-weight": 700, fill: COLORS.wall }, root, "N");
    return root;
  }

  function scheduleTable() {
    const rows = rooms.map((r) => {
      const q = quantitiesFor(r).values;
      const v = (k) => (q[k] !== undefined ? fmtNum(q[k]) : "—");
      const doors = r.openings.filter((o) => o.type === "door").length, wins = r.openings.length - doors;
      return h("tr", {}, h("td", {}, r.name), h("td", {}, `${fmtLen(r.width)} × ${fmtLen(r.length)}`), h("td", {}, fmtLen(r.height)),
        h("td", { class: "number" }, v("floor_area_sqft")), h("td", { class: "number" }, v("perimeter_lf")), h("td", { class: "number" }, v("wall_area_sqft")),
        h("td", { class: "number" }, v("net_wall_area_sqft")), h("td", { class: "number" }, `${doors} / ${wins}`));
    });
    return h("table", { class: "sk-schedule" },
      h("thead", {}, h("tr", {}, ["Room", "Size (W × L)", "Ceiling", "Floor SF", "Perimeter LF", "Wall SF (gross)", "Wall SF (net)", "Doors / windows"].map((t, i) => h("th", { class: i > 2 ? "number" : null }, t)))),
      h("tbody", {}, rows));
  }

  function preparePrint() {
    const out = $("sk-print");
    const anyPreview = rooms.some((r) => quantitiesFor(r).preview);
    out.replaceChildren(
      h("div", { class: "sk-print-meta" },
        h("div", {}, h("h1", {}, CFG.projectTitle), h("div", {}, "Floor plan")),
        h("div", { style: "text-align:right" }, h("div", {}, new Date().toLocaleString()), h("div", {}, isDirty() ? "Includes unsaved changes" : "Saved plan"))),
      buildPlanSvg(false),
      h("p", { style: "font-size:9pt;margin:4px 0" }, "Not to scale — use written dimensions. D = door, W = window. Dimensions in feet and inches."),
      rooms.length ? scheduleTable() : h("p", {}, "No rooms."),
      anyPreview ? h("p", { style: "font-size:9pt" }, "Some quantities are browser previews of unsaved edits; save to obtain authoritative quantities.") : "",
    );
  }

  function downloadSvg() {
    const svgEl = buildPlanSvg(true);
    const blob = new Blob([`<?xml version="1.0" encoding="UTF-8"?>\n${new XMLSerializer().serializeToString(svgEl)}`], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    const safe = (CFG.projectTitle || "floor-plan").replace(/[^A-Za-z0-9_-]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "floor-plan";
    const a = h("a", { href: url, download: `${safe}-floor-plan.svg` });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  window.addEventListener("beforeprint", preparePrint);

  // ---------- wiring ----------
  $("sk-save").addEventListener("click", save);
  $("sk-add-room").addEventListener("click", addRoom);
  $("sk-empty-add").addEventListener("click", addRoom);
  $("sk-delete").addEventListener("click", deleteSelection);
  $("sk-undo").addEventListener("click", undo);
  $("sk-redo").addEventListener("click", redo);
  $("sk-zoom-in").addEventListener("click", () => zoomAt(1.25));
  $("sk-zoom-out").addEventListener("click", () => zoomAt(0.8));
  $("sk-fit").addEventListener("click", fit);
  $("sk-snap").addEventListener("change", (e) => { snap = +e.target.value; render(); });
  $("sk-grid").addEventListener("change", (e) => { showGrid = e.target.checked; render(); });
  $("sk-print-btn").addEventListener("click", () => { preparePrint(); window.print(); });
  $("sk-svg").addEventListener("click", downloadSvg);

  const typing = (t) => t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); if (document.activeElement && typing(document.activeElement)) document.activeElement.blur(); save(); return; }
    if (typing(e.target) || !ready) return;
    if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
    if (mod && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
    if (mod || e.altKey) return;
    const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    if (arrows[e.key] && sel.roomId) { e.preventDefault(); const [dx, dy] = arrows[e.key]; const m = e.shiftKey ? 4 : 1; nudge(dx * m, dy * m); return; }
    switch (e.key) {
      case "Delete": case "Backspace": if (sel.roomId) { e.preventDefault(); deleteSelection(); } break;
      case "Escape": if (sel.openingId) sel.openingId = null; else sel.roomId = null; render(); renderPanel(); setStatus(); break;
      case "+": case "=": zoomAt(1.25); break;
      case "-": case "_": zoomAt(0.8); break;
      case "0": fit(); break;
      case "r": case "R": addRoom(); break;
      case " ": if (e.target === svg) { e.preventDefault(); spaceDown = true; } break;
    }
  });
  document.addEventListener("keyup", (e) => { if (e.key === " ") spaceDown = false; });

  window.addEventListener("beforeunload", (e) => {
    if (ready && (isDirty() || saving)) { e.preventDefault(); e.returnValue = ""; return ""; }
  });

  if (window.ResizeObserver) new ResizeObserver(() => render()).observe(stage);
  else window.addEventListener("resize", render);

  // Exposed for automated browser checks only; contains no network capability.
  window.__sketcher = { parseLen, fmtLen, state: () => ({ rooms: clone(rooms), sel: { ...sel }, dirty: isDirty(), quantities }) };

  render();
  load();
})();
