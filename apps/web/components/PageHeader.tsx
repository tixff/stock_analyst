import { marketLabel, statusLabel } from "@/lib/format";

export function PageHeader({
  title,
  subtitle,
  symbol,
  market,
  currency,
  asOf,
  status,
  watching,
  onWatch,
  onRerun,
  watchBusy,
  rerunBusy,
  meta,
}: {
  title: string;
  subtitle?: string;
  symbol?: string;
  market?: string | null;
  currency?: string | null;
  asOf?: string | null;
  status?: string | null;
  watching?: boolean;
  onWatch?: () => void;
  onRerun?: () => void;
  watchBusy?: boolean;
  rerunBusy?: boolean;
  meta?: string;
}) {
  const pillClass =
    status === "succeeded"
      ? "pill--ok"
      : status === "degraded"
        ? "pill--degraded"
        : status === "failed"
          ? "pill--failed"
          : "pill--muted";

  return (
    <header className="page-header">
      <div>
        <h1 className="page-header__title">{title}</h1>
        <div className="page-header__row">
          {symbol && <span className="chip">{symbol}</span>}
          {market && <span className="chip">{marketLabel(market)}</span>}
          {currency && <span className="chip">{currency}</span>}
          {status && <span className={`pill ${pillClass}`}>{statusLabel(status)}</span>}
          {subtitle && <span className="meta">{subtitle}</span>}
          {asOf && <span className="meta">数据截止 {asOf}</span>}
        </div>
        {meta && <p className="faint" style={{ margin: "0.45rem 0 0" }}>{meta}</p>}
      </div>
      {(onWatch || onRerun) && (
        <div className="page-header__actions">
          {onWatch && (
            <button className="btn btn--ghost" type="button" onClick={onWatch} disabled={watchBusy}>
              {watching ? "取消跟踪" : "加入跟踪"}
            </button>
          )}
          {onRerun && (
            <button className="btn" type="button" onClick={onRerun} disabled={rerunBusy}>
              {rerunBusy ? "分析中…" : "重新分析"}
            </button>
          )}
        </div>
      )}
    </header>
  );
}
