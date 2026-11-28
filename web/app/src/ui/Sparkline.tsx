// A small line of values, such as the energy at each optimisation step. The first value is drawn
// at the left edge and the last at the right; the highest value is at the top and the lowest at
// the bottom, so a falling energy reads as a line that falls.

/** Two decimals at most, without trailing zeros: 16, 15.5, 0.25. */
const coordinate = (x: number) => String(Number(x.toFixed(2)));

export function sparklinePoints(values: readonly number[], width: number, height: number): string {
  const high = Math.max(...values);
  const low = Math.min(...values);
  const span = high - low;
  const step = values.length > 1 ? width / (values.length - 1) : 0;
  return values.map((v, i) => `${coordinate(i * step)},${coordinate(span === 0 ? height / 2 : ((high - v) / span) * height)}`)
    .join(" ");
}

export function Sparkline({ values, label, width = 120, height = 24 }: {
  values: readonly number[]; label: string; width?: number; height?: number;
}) {
  if (values.length === 0) return null;
  return (
    <svg role="img" aria-label={label} width={width} height={height} viewBox={`0 0 ${width} ${height}`}
      className="block overflow-visible text-brand" data-testid="sparkline">
      <polyline points={sparklinePoints(values, width, height)} fill="none" stroke="currentColor"
        strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
