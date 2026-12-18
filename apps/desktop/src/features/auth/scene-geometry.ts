/**
 * The sign-in scene: a small system assembles itself, starts exchanging data,
 * has one line corrected and checked, and resolves into the INGINITRON mark.
 *
 * `drawScene` depends only on its arguments. The first and last frames are the
 * same, which makes the loop seamless, and any moment can be drawn as a still.
 */
export const LOOP_SECONDS = 26;
/** A settled moment, used when motion is reduced or paused. */
export const STILL_SECONDS = 17.5;

const BLUE = "63,140,255";
const VIOLET = "143,91,255";
const WHITE = "226,234,255";
const AMBER = "236,178,86";
const GREEN = "84,206,154";

type Point = { x: number; y: number };
type Line = [indent: number, width: number];
type Module = { name: string; x: number; y: number; lines: Line[] };
type Wire = { points: Point[]; length: number; color: string };
export type Layout = {
  width: number; height: number; core: Point; unit: number;
  panel: { w: number; h: number };
  modules: (Module & { center: Point })[];
  wires: Wire[];
  dots: (Point & { distance: number })[];
};

/** Positions are in units of the core's radius, so the composition scales as one piece. */
const MODULES: Module[] = [
  { name: "auth.py", x: -4.1, y: -2.15, lines: [[0, 0.62], [1, 0.44], [1, 0.7], [2, 0.36]] },
  { name: "store.py", x: -5.0, y: 0, lines: [[0, 0.48], [1, 0.66], [1, 0.3], [0, 0.4]] },
  { name: "jobs.py", x: -4.1, y: 2.15, lines: [[0, 0.56], [1, 0.4], [2, 0.5], [1, 0.34]] },
  { name: "api.py", x: 4.1, y: -2.15, lines: [[0, 0.7], [1, 0.52], [1, 0.36], [1, 0.6]] },
  { name: "reports.py", x: 5.0, y: 0, lines: [[0, 0.5], [1, 0.62], [2, 0.42], [2, 0.3]] },
  { name: "test_auth.py", x: 4.1, y: 2.15, lines: [[0, 0.6], [1, 0.48], [1, 0.56], [0, 0.3]] },
];
const ROW = 46;

const clamp = (value: number) => Math.min(1, Math.max(0, value));
/** Eased progress of `t` from `start` over `span` seconds. */
const ease = (t: number, start: number, span: number) => {
  const p = clamp((t - start) / span);
  return p * p * (3 - 2 * p);
};

function measure(points: Point[]): number {
  let length = 0;
  for (let i = 1; i < points.length; i++) length += Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
  return length;
}

function pointAt({ points }: Wire, distance: number): Point {
  let left = distance;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i];
    const step = Math.hypot(b.x - a.x, b.y - a.y);
    if (left <= step) return { x: a.x + ((b.x - a.x) * left) / step, y: a.y + ((b.y - a.y) * left) / step };
    left -= step;
  }
  return points[points.length - 1];
}

export function layoutScene(width: number, height: number, core: Point, room: { w: number; h: number }): Layout {
  const unit = Math.min(room.w / 13.2, room.h / 6.6, 62);
  const panel = { w: unit * 2.5, h: unit * 1.42 };
  const modules = MODULES.map((module) => ({ ...module, center: { x: core.x + module.x * unit, y: core.y + module.y * unit } }));
  const wires = modules.map(({ center }, index): Wire => {
    // Leave the panel level, turn 60 degrees like the mark's brackets, arrive level.
    const side = Math.sign(center.x - core.x);
    const from = { x: center.x - (side * panel.w) / 2, y: center.y };
    const to = { x: core.x + side * unit * 1.42, y: core.y + (Math.sign(center.y - core.y) * unit) * 0.42 };
    const rise = to.y - from.y;
    const run = Math.abs(rise) / Math.tan(Math.PI / 3);
    const turn = { x: from.x - side * unit * 0.45, y: from.y };
    const points = rise === 0 ? [from, to] : [from, turn, { x: turn.x - side * run, y: to.y }, to];
    return { points, length: measure(points), color: index < 3 ? BLUE : VIOLET };
  });
  const dots: Layout["dots"] = [];
  for (let row = 0, y = (core.y % ROW) - ROW; y < height + ROW; y += ROW * 0.866, row++) {
    for (let x = (core.x % ROW) - ROW + (row % 2) * (ROW / 2); x < width + ROW; x += ROW) {
      dots.push({ x, y, distance: Math.hypot(x - core.x, y - core.y) });
    }
  }
  return { width, height, core, unit, panel, modules, wires, dots };
}

export function drawScene(ctx: CanvasRenderingContext2D, layout: Layout, time: number, pointer: Point | null): void {
  const t = ((time % LOOP_SECONDS) + LOOP_SECONDS) % LOOP_SECONDS;
  const { width, height, core, unit } = layout;
  const leave = 1 - ease(t, 23, 2.6);
  ctx.clearRect(0, 0, width, height);

  drawGrid(ctx, layout, t, leave, pointer);
  layout.wires.forEach((wire, index) => drawWire(ctx, wire, unit, ease(t, 0.5 + index * 0.25, 2) * leave, index, t, leave));
  layout.modules.forEach((module, index) => drawModule(ctx, module, layout, t, 1.3 + index * 0.35, leave, index === 0));
  drawCore(ctx, core, unit, t, leave);
}

function drawGrid(ctx: CanvasRenderingContext2D, { dots, width, height }: Layout, t: number, leave: number, pointer: Point | null) {
  const reach = Math.hypot(width, height);
  const spread = ease(t, 0, 2.6) * reach;
  for (const dot of dots) {
    const lit = clamp((spread - dot.distance) / 160) * leave;
    const crest = t < 4 ? Math.max(0, 1 - Math.abs(spread - dot.distance) / 70) : 0;
    const near = pointer ? Math.max(0, 1 - Math.hypot(dot.x - pointer.x, dot.y - pointer.y) / 150) : 0;
    const alpha = 0.15 + lit * 0.17 + crest * 0.45 + near * 0.5;
    const size = 1.4 + crest * 0.9 + near * 1.1;
    ctx.fillStyle = `rgba(${near > 0.05 ? BLUE : WHITE},${alpha.toFixed(3)})`;
    ctx.fillRect(dot.x - size / 2, dot.y - size / 2, size, size);
  }
}

function drawWire(ctx: CanvasRenderingContext2D, wire: Wire, unit: number, grown: number, index: number, t: number, leave: number) {
  if (grown <= 0) return;
  ctx.lineWidth = Math.max(1.2, unit * 0.028);
  ctx.strokeStyle = `rgba(${wire.color},0.5)`;
  ctx.setLineDash([wire.length * grown, wire.length]);
  ctx.beginPath();
  wire.points.forEach((point, i) => (i ? ctx.lineTo(point.x, point.y) : ctx.moveTo(point.x, point.y)));
  ctx.stroke();
  ctx.setLineDash([]);
  if (grown < 1) return;

  // Whole cycles between 7 s and 23 s, so packets are gone before the scene leaves.
  const flow = clamp((t - 7) / 1.5) * clamp((23 - t) / 1) * leave;
  for (let lane = 0; lane < 2; lane++) {
    const phase = ((t - 7) / 3.2 + index * 0.17 + lane * 0.5) % 1;
    const inward = lane === 0;
    const distance = wire.length * (inward ? phase : 1 - phase);
    const fade = Math.sin(Math.PI * phase) * flow;
    if (fade <= 0) continue;
    const at = pointAt(wire, distance);
    const r = Math.max(1.8, unit * 0.055);
    ctx.fillStyle = `rgba(${inward ? WHITE : wire.color},${fade.toFixed(3)})`;
    ctx.beginPath();
    ctx.moveTo(at.x, at.y - r); ctx.lineTo(at.x + r, at.y); ctx.lineTo(at.x, at.y + r); ctx.lineTo(at.x - r, at.y);
    ctx.fill();
  }
}

function drawModule(ctx: CanvasRenderingContext2D, module: Layout["modules"][number], { panel, unit }: Layout, t: number, start: number, leave: number, corrected: boolean) {
  const shown = ease(t, start, 0.9) * leave;
  if (shown <= 0) return;
  const left = module.center.x - panel.w / 2;
  const top = module.center.y - panel.h / 2;
  const pad = unit * 0.2;

  ctx.globalAlpha = shown;
  ctx.fillStyle = "rgba(15,23,44,0.94)";
  ctx.strokeStyle = "rgba(92,116,176,0.55)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.roundRect(left, top, panel.w, panel.h, unit * 0.07);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = "rgba(176,192,228,0.95)";
  ctx.font = `500 ${Math.max(9, unit * 0.2)}px "Red Hat Mono Variable", monospace`;
  ctx.textBaseline = "middle";
  ctx.fillText(module.name, left + pad, top + unit * 0.25);

  const lineTop = top + unit * 0.52;
  const gap = unit * 0.215;
  module.lines.forEach(([indent, share], row) => {
    const typed = ease(t, start + 0.7 + row * 0.28, 0.6);
    const x = left + pad + indent * unit * 0.17;
    let color = `rgba(122,142,190,${row === 0 ? 0.75 : 0.5})`;
    if (corrected && row === 2) {
      // One line is flagged, then passes its check.
      const flagged = ease(t, 13.5, 0.5) * (1 - ease(t, 16, 0.5));
      const passed = ease(t, 16, 0.5);
      if (flagged > 0.02) color = `rgba(${AMBER},${0.5 + flagged * 0.45})`;
      if (passed > 0.5) color = `rgba(${GREEN},0.9)`;
    }
    ctx.fillStyle = color;
    ctx.fillRect(x, lineTop + row * gap, (panel.w - pad * 2) * share * typed, Math.max(2, unit * 0.06));
  });
  ctx.globalAlpha = 1;
}

/** The same geometry as ui/Logo.tsx, drawn on a 64-unit grid centred on the core. */
function drawCore(ctx: CanvasRenderingContext2D, core: Point, unit: number, t: number, leave: number) {
  const lit = ease(t, 8, 1.4) * leave;
  if (lit <= 0) return;
  const closed = ease(t, 10, 1.8) * leave;
  const scale = unit / 27;

  const ring = clamp((t - 9) / 2.4);
  if (ring > 0 && ring < 1) {
    const r = unit * (1 + ring * 4.4);
    ctx.strokeStyle = `rgba(${BLUE},${((1 - ring) * 0.45).toFixed(3)})`;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    for (let i = 0; i <= 6; i++) ctx.lineTo(core.x + r * Math.cos((i * Math.PI) / 3), core.y + r * Math.sin((i * Math.PI) / 3));
    ctx.stroke();
  }

  const glow = ctx.createRadialGradient(core.x, core.y, 0, core.x, core.y, unit * 2.6);
  glow.addColorStop(0, `rgba(84,112,255,${(0.3 * lit).toFixed(3)})`);
  glow.addColorStop(1, "rgba(84,112,255,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(core.x - unit * 2.6, core.y - unit * 2.6, unit * 5.2, unit * 5.2);

  ctx.save();
  ctx.translate(core.x, core.y);
  ctx.scale(scale, scale);
  ctx.globalAlpha = closed;
  ctx.lineWidth = 6.5;
  for (const [side, color] of [[-1, BLUE], [1, VIOLET]] as const) {
    const shift = side * (1 - closed) * 26;
    ctx.strokeStyle = `rgb(${color})`;
    ctx.beginPath();
    ctx.moveTo(side * 6 + shift, -22.5); ctx.lineTo(side * 13 + shift, -22.5); ctx.lineTo(side * 26 + shift, 0);
    ctx.lineTo(side * 13 + shift, 22.5); ctx.lineTo(side * 6 + shift, 22.5);
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
  ctx.strokeStyle = ctx.fillStyle = `rgb(${WHITE})`;
  ctx.lineWidth = 3.4;
  const axis = 20 * ease(t, 9.4, 1) * leave;
  ctx.beginPath(); ctx.moveTo(0, -axis); ctx.lineTo(0, axis); ctx.stroke();
  for (const side of [-1, 1]) { ctx.beginPath(); ctx.arc(0, side * 22.5, 4 * closed, 0, Math.PI * 2); ctx.fill(); }
  const size = 11.5 * lit;
  ctx.beginPath(); ctx.moveTo(0, -size); ctx.lineTo(size, 0); ctx.lineTo(0, size); ctx.lineTo(-size, 0); ctx.fill();
  ctx.restore();
}
