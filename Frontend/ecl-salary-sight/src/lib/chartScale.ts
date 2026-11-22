/** "Nice" axis ticks (1, 2, 2.5, 5 x 10^n steps), about `count` intervals. */
export function niceTicks(min: number, max: number, count = 4): number[] {
  if (!(max > min)) return [min];
  const raw = (max - min) / count;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const lo = Math.floor(min / step) * step;
  const hi = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = lo; v <= hi + step / 2; v += step) ticks.push(Math.round(v * 100) / 100);
  return ticks;
}

/** Month label for the x-axis: "Apr", or "A" on narrow screens (the tooltip shows the full name). */
export function axisMonth(label: string, narrow: boolean): string {
  return narrow ? label.slice(0, 1) : label.slice(0, 3);
}

/** Shared axis styling: muted 12px labels; subtle horizontal gridlines in the border colour. */
export const AXIS_TICK = { fontSize: 12, fill: "hsl(var(--muted-foreground))" };
export const GRID_STROKE = "hsl(var(--border))";
