// Small presentational primitives shared by every feature.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { cliLabel, RUN_STATUS_LABEL, RUN_STATUS_TONE, type Tone } from "@/lib/format";
import type { Risk, RunStatus } from "@/lib/types";
import { Icon, type IconName } from "./Icon";

// ---------------------------------------------------------------- badges

export function Chip({ tone = "muted", children, title, dot }: { tone?: Tone; children: ReactNode; title?: string; dot?: boolean }) {
  return (
    <span className={`chip tone-${tone}`} title={title}>
      {dot && <span className="chip-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}

export function StatusChip({ status }: { status: RunStatus }) {
  return (
    <Chip tone={RUN_STATUS_TONE[status]} dot>
      {RUN_STATUS_LABEL[status]}
    </Chip>
  );
}

const RISK_TONE: Record<Risk, Tone> = { low: "ok", medium: "warn", high: "bad", unknown: "muted" };

export function RiskChip({ risk }: { risk: Risk }) {
  return <Chip tone={RISK_TONE[risk]}>{`${risk[0].toUpperCase()}${risk.slice(1)} risk`}</Chip>;
}

export function CliBadge({ cli }: { cli?: string | null }) {
  return <span className="cli-badge">{cliLabel(cli)}</span>;
}

// ---------------------------------------------------------------- layout

export interface Crumb {
  label: string;
  to?: string;
}

/** Page title row: optional breadcrumbs, title, one-line description and actions. */
export function PageHeader({
  title,
  description,
  crumbs,
  actions,
  meta,
}: {
  title: ReactNode;
  description?: ReactNode;
  crumbs?: Crumb[];
  actions?: ReactNode;
  meta?: ReactNode;
}) {
  return (
    <header className="page-head">
      <div className="page-titles">
        {crumbs && (
          <nav className="breadcrumbs" aria-label="Breadcrumb">
            {crumbs.map((c) => (
              <span key={c.label} className="breadcrumb-item">
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span>{c.label}</span>}
                <Icon name="chevron" />
              </span>
            ))}
          </nav>
        )}
        <h1>{title}</h1>
        {description && <div className="page-lead">{description}</div>}
        {meta && <div className="page-meta">{meta}</div>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Panel({
  title,
  subtitle,
  right,
  children,
  flush,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  right?: ReactNode;
  children: ReactNode;
  /** No inner padding, for tables and lists that run edge to edge. */
  flush?: boolean;
}) {
  return (
    <section className={`panel ${flush ? "is-flush" : ""}`}>
      {(title || right) && (
        <header className="panel-head">
          <div className="panel-titles">
            {title && <h2>{title}</h2>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {right && <div className="panel-right">{right}</div>}
        </header>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}

export function KpiTile({
  label,
  value,
  detail,
  tone = "muted",
  to,
}: {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  tone?: Tone;
  to: string;
}) {
  return (
    <Link to={to} className={`kpi tone-${tone}`}>
      <span className="kpi-label">{label}</span>
      <span className="kpi-value">{value}</span>
      {detail && <span className="kpi-detail">{detail}</span>}
    </Link>
  );
}

/** Labelled usage bar; turns amber above 80 % and red above 93 %. */
export function Meter({ label, percent, detail }: { label: string; percent: number; detail: string }) {
  const value = Math.max(0, Math.min(100, percent));
  const tone: Tone = value > 93 ? "bad" : value > 80 ? "warn" : "info";
  return (
    <div className={`meter tone-${tone}`}>
      <div className="meter-line">
        <span>{label}</span>
        <span className="muted">{detail}</span>
      </div>
      <div className="meter-track" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value)} aria-valuetext={detail}>
        <span style={{ width: `${value}%` }} />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- states

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children && <span>{children}</span>}
      {action}
    </div>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div className="spinner-row" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

export function Notice({
  tone = "info",
  icon = "alert",
  title,
  children,
  action,
}: {
  tone?: Tone;
  icon?: IconName;
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className={`notice tone-${tone}`} role={tone === "bad" ? "alert" : "status"}>
      <Icon name={icon} />
      <div className="notice-body">
        <strong>{title}</strong>
        {children && <div className="notice-text">{children}</div>}
      </div>
      {action && <div className="notice-action">{action}</div>}
    </div>
  );
}

/** Failed request. A 404 means the running server predates this screen. */
export function LoadError({ what, error, onRetry }: { what: string; error: string; onRetry?: () => void }) {
  const outdated = error === "Not Found";
  return (
    <Notice
      tone={outdated ? "warn" : "bad"}
      title={outdated ? `This server can't show ${what} yet` : `Couldn't load ${what}`}
      action={
        onRetry && (
          <button className="btn btn-sm" onClick={onRetry}>
            Try again
          </button>
        )
      }
    >
      {outdated ? "The orchestrator is running an older version. Restart it, then reload this page." : error}
    </Notice>
  );
}

/** Outcome line of useAction(). */
export function ActionMessage({ message }: { message: { tone: "ok" | "bad"; text: string } | null }) {
  if (!message) return null;
  return (
    <p className={message.tone === "ok" ? "inline-ok" : "inline-error"} role={message.tone === "ok" ? "status" : "alert"}>
      {message.text}
    </p>
  );
}

export function SearchField({
  label,
  value,
  onChange,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <label className="search-field">
      <Icon name="search" />
      <span className="sr-only">{label}</span>
      <input type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} />
    </label>
  );
}

/** Single-choice segmented control used for filters. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className={value === o.value ? "is-active" : ""}
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
        >
          {o.label}
          {o.count !== undefined && <span className="segmented-count">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}
