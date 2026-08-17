export function MetricTile({
  label,
  value,
  hint,
  muted,
}: {
  label: string;
  value: string;
  hint?: string;
  muted?: boolean;
}) {
  return (
    <div className={`metric-tile${muted ? " metric-tile--muted" : ""}`}>
      <div className="metric-tile__label">{label}</div>
      <div className="metric-tile__value">{value}</div>
      {hint && <div className="metric-tile__hint">{hint}</div>}
    </div>
  );
}
