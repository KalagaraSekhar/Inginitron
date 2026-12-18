export type Box = { x: number; y: number; width: number; height: number };

/** Squarified treemap: areas follow `weights`, which must be sorted largest first. */
export function squarify(weights: number[], box: Box): Box[] {
  const total = weights.reduce((sum, value) => sum + value, 0);
  const boxes: Box[] = [];
  if (total <= 0 || box.width <= 0 || box.height <= 0) return weights.map(() => ({ x: box.x, y: box.y, width: 0, height: 0 }));
  const scale = (box.width * box.height) / total;
  let { x, y, width, height } = box;
  let index = 0;
  while (index < weights.length) {
    const side = Math.max(Math.min(width, height), 1e-6);
    let end = index, area = 0, worst = Infinity;
    while (end < weights.length) {
      const next = area + weights[end] * scale;
      const ratio = Math.max((side * side * weights[index] * scale) / (next * next), (next * next) / (side * side * Math.max(weights[end] * scale, 1e-9)));
      if (end > index && ratio > worst) break;
      worst = ratio;
      area = next;
      end += 1;
    }
    const depth = area / side;
    const across = width >= height;
    let offset = 0;
    for (; index < end; index += 1) {
      const length = depth > 0 ? (weights[index] * scale) / depth : 0;
      boxes.push(across ? { x, y: y + offset, width: depth, height: length } : { x: x + offset, y, width: length, height: depth });
      offset += length;
    }
    if (across) { x += depth; width = Math.max(0, width - depth); } else { y += depth; height = Math.max(0, height - depth); }
  }
  return boxes;
}
