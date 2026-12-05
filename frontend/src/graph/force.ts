/**
 * A free arrangement of a graph: links pull, all vertices push each other away. Far groups
 * of vertices count as one (Barnes-Hut), so that large nets stay workable.
 */
const LENGTH = 60; // wanted length of a link
const PUSH = LENGTH * LENGTH * 0.15; // at distance d the push is PUSH / d
const HARDEST = 400;
const OPEN = 0.81; // (cell size / distance)^2 below which a cell counts as one point
const DEEPEST = 32;

interface Cell { x: number; y: number; size: number; mass: number; sx: number; sy: number; body: number; children: (Cell | null)[] | null }

const cell = (x: number, y: number, size: number): Cell => ({ x, y, size, mass: 0, sx: 0, sy: 0, body: -1, children: null });

function insert(root: Cell, places: Float64Array, body: number) {
  const px = places[2 * body], py = places[2 * body + 1];
  let node = root;
  for (let depth = 0; ; depth++) {
    node.mass++; node.sx += px; node.sy += py;
    if (!node.children) {
      if (node.mass === 1) { node.body = body; return; }
      if (depth >= DEEPEST) return; // points on one spot: their cell stands for them
      node.children = [null, null, null, null];
      const old = node.body;
      node.body = -1;
      const ox = places[2 * old], oy = places[2 * old + 1];
      const child = into(node, ox, oy);
      child.mass = 1; child.sx = ox; child.sy = oy; child.body = old;
    }
    node = into(node, px, py);
  }
}

function into(node: Cell, x: number, y: number): Cell {
  const half = node.size / 2;
  const east = x >= node.x + half ? 1 : 0, south = y >= node.y + half ? 1 : 0;
  return (node.children![east + 2 * south] ??= cell(node.x + east * half, node.y + south * half, half));
}

export function force(start: Float64Array, links: [number, number][]) {
  const count = start.length / 2;
  const places = Float64Array.from(start);
  // points on one spot cannot tell where to go: spread them a little, always the same way
  for (let i = 0; i < count; i++) {
    places[2 * i] += Math.cos(i * 2.39996) * (1 + Math.sqrt(i));
    places[2 * i + 1] += Math.sin(i * 2.39996) * (1 + Math.sqrt(i));
  }
  const degree = new Float64Array(count);
  for (const [a, b] of links) { degree[a]++; degree[b]++; }
  const move = new Float64Array(places.length);
  let heat = LENGTH * 2;

  function step(): boolean {
    if (heat < 0.5 || count < 2) return false;
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity, cx = 0, cy = 0;
    for (let i = 0; i < count; i++) {
      const x = places[2 * i], y = places[2 * i + 1];
      left = Math.min(left, x); right = Math.max(right, x); top = Math.min(top, y); bottom = Math.max(bottom, y);
      cx += x; cy += y;
    }
    cx /= count; cy /= count;
    const root = cell(left, top, Math.max(right - left, bottom - top, 1) + 1);
    for (let i = 0; i < count; i++) insert(root, places, i);
    const pending: Cell[] = [];
    for (let i = 0; i < count; i++) {
      const x = places[2 * i], y = places[2 * i + 1];
      let fx = (cx - x) * 0.012, fy = (cy - y) * 0.012;
      pending.push(root);
      while (pending.length) {
        const node = pending.pop()!;
        if (node.body === i) continue;
        const dx = x - node.sx / node.mass, dy = y - node.sy / node.mass;
        const square = dx * dx + dy * dy;
        if (node.children && node.size * node.size > OPEN * square) {
          for (const child of node.children) if (child) pending.push(child);
        } else if (square > 0.01) {
          const factor = Math.min((PUSH * node.mass) / square, HARDEST / Math.sqrt(square));
          fx += dx * factor;
          fy += dy * factor;
        }
      }
      move[2 * i] = fx; move[2 * i + 1] = fy;
    }
    for (const [a, b] of links) {
      const dx = places[2 * b] - places[2 * a], dy = places[2 * b + 1] - places[2 * a + 1];
      const length = Math.hypot(dx, dy) || 1;
      const pull = (length - LENGTH) * 0.3;
      const ux = (dx / length) * pull, uy = (dy / length) * pull;
      move[2 * a] += ux / Math.sqrt(degree[a]); move[2 * a + 1] += uy / Math.sqrt(degree[a]);
      move[2 * b] -= ux / Math.sqrt(degree[b]); move[2 * b + 1] -= uy / Math.sqrt(degree[b]);
    }
    for (let i = 0; i < count; i++) {
      const length = Math.hypot(move[2 * i], move[2 * i + 1]);
      if (!length) continue;
      const limited = Math.min(length, heat) / length;
      places[2 * i] += move[2 * i] * limited;
      places[2 * i + 1] += move[2 * i + 1] * limited;
    }
    heat *= 0.975;
    return true;
  }
  return { places, step };
}
