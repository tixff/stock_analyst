import type { ReactNode } from "react";

export type StatusTone = "green" | "yellow" | "red" | "muted" | "warn";

export function StatusCard({
  tone = "muted",
  kicker,
  title,
  pill,
  stats,
  children,
}: {
  tone?: StatusTone;
  kicker: string;
  title: string;
  pill?: string;
  stats?: { label: string; value: string }[];
  children?: ReactNode;
}) {
  const pillClass =
    tone === "green"
      ? "pill--green"
      : tone === "red"
        ? "pill--red"
        : tone === "yellow" || tone === "warn"
          ? "pill--yellow"
          : "pill--muted";

  return (
    <article className={`status-card status-card--${tone}`}>
      <div className="status-card__top">
        <div>
          <div className="status-card__kicker">{kicker}</div>
          <h3 className="status-card__title">{title}</h3>
        </div>
        {pill && <span className={`pill ${pillClass}`}>{pill}</span>}
      </div>
      {stats && stats.length > 0 && (
        <dl className="status-card__stats">
          {stats.map((s) => (
            <div key={s.label}>
              <dt>{s.label}</dt>
              <dd>{s.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {children}
    </article>
  );
}
