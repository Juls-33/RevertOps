import Icon from './Icon'
import { TONE_TEXT } from '../lib/status'
import { describeError } from '../api/client'

// Status label with a coloured dot. Pass a {label, tone} object from lib/status.js
export function Chip({ s, className = '' }) {
  return (
    <span className={`inline-flex h-[22px] items-center gap-1.5 whitespace-nowrap rounded-md border border-line px-2 text-xs font-medium ${TONE_TEXT[s.tone]} ${className}`}>
      <span className="size-1.5 rounded-full bg-current" />
      {s.label}
    </span>
  )
}

// Coloured text only, for quieter statuses (Webex, operations)
export function ToneText({ s, className = '' }) {
  return <span className={`text-xs ${TONE_TEXT[s.tone]} ${className}`}>{s.label}</span>
}

export function Card({ className = '', children }) {
  return <section className={`rounded-lg border border-line bg-card ${className}`}>{children}</section>
}

export function Button({ variant = 'ghost', className = '', children, ...props }) {
  const styles = {
    primary: 'bg-accent text-white hover:bg-accent-hover border-transparent',
    ghost: 'bg-transparent text-fg border-line hover:bg-hover',
    quiet: 'bg-transparent text-subtle border-transparent hover:bg-hover hover:text-fg',
  }
  return (
    <button
      className={`inline-flex h-8 cursor-pointer items-center justify-center gap-2 rounded-md border px-3 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${className}`}
      {...props}
    >
      {children}
    </button>
  )
}

export function IconButton({ icon, label, onClick, className = '' }) {
  return (
    <button onClick={onClick} aria-label={label} title={label}
      className={`inline-flex size-8 cursor-pointer items-center justify-center rounded-md text-subtle hover:bg-hover hover:text-fg ${className}`}>
      <Icon name={icon} />
    </button>
  )
}

// Filter tabs: items = [{ key, label, count }]
export function Tabs({ items, value, onChange }) {
  return (
    <div className="flex flex-wrap items-center gap-1" role="tablist">
      {items.map(t => (
        <button key={t.key} role="tab" aria-selected={value === t.key} onClick={() => onChange(t.key)}
          className={`inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-md px-2.5 text-[13px] ${
            value === t.key ? 'bg-sel text-fg' : 'text-muted hover:bg-hover hover:text-fg'
          }`}>
          {t.label}
          {t.count != null && <span className="font-mono text-[11px] text-subtle">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Empty({ title, hint, children }) {
  return (
    <div className="flex flex-col items-center gap-1 px-4 py-10 text-center">
      <p className="text-[13px] font-medium text-fg">{title}</p>
      {hint && <p className="max-w-xs text-[13px] text-muted">{hint}</p>}
      {children && <div className="mt-3">{children}</div>}
    </div>
  )
}

export function ErrorNote({ error, className = '' }) {
  if (!error) return null
  return <p className={`rounded-md border border-line bg-card px-3 py-2 text-[13px] text-bad ${className}`}>{describeError(error)}</p>
}

export function Loading({ rows = 3 }) {
  return (
    <div className="space-y-2 p-4" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => <div key={i} className="h-4 animate-pulse rounded bg-hover" />)}
    </div>
  )
}

// Right-hand panel for viewing or editing the selected item
export function Drawer({ title, onClose, children }) {
  return (
    <aside className="flex min-w-0 flex-[1_1_340px] flex-col gap-5 border-t border-line bg-panel p-5 lg:max-w-[400px] lg:border-t-0 lg:border-l">
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[13px] text-muted">{title}</span>
        {onClose && <IconButton icon="close" label="Close panel" onClick={onClose} />}
      </div>
      {children}
    </aside>
  )
}

// Table wrapper: horizontal scroll on small screens, no line under the last row
export function Table({ children, minWidth = 720 }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-[13px] [&_tbody_tr:last-child_td]:border-b-0" style={{ minWidth }}>
        {children}
      </table>
    </div>
  )
}

export function Th({ children, className = '', ...props }) {
  return <th scope="col" className={`h-10 border-b border-line px-3 text-left text-xs font-medium text-subtle ${className}`} {...props}>{children}</th>
}

export function Td({ children, className = '' }) {
  return <td className={`h-11 border-b border-line px-3 whitespace-nowrap ${className}`}>{children}</td>
}

// Clickable row, also works with the keyboard (Tab + Enter)
export function Row({ selected, onSelect, children }) {
  return (
    <tr tabIndex={0} aria-selected={selected} onClick={onSelect}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect() } }}
      className={`cursor-pointer outline-none focus-visible:[&_td]:bg-hover ${selected ? '[&_td]:bg-sel' : 'hover:[&_td]:bg-hover'}`}>
      {children}
    </tr>
  )
}

export function Field({ label, error, hint, htmlFor, children }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-xs font-medium text-muted">{label}</label>
      {children}
      {error ? <span className="text-xs text-bad">{error}</span> : hint ? <span className="text-xs text-subtle">{hint}</span> : null}
    </div>
  )
}

export const inputClass = 'h-9 w-full rounded-md border border-line bg-card px-3 text-[13px] text-fg placeholder:text-subtle focus:border-accent focus:outline-none disabled:opacity-60'

export function PageTitle({ title, sub, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-lg font-semibold text-fg">{title}</h1>
        {sub && <p className="text-[13px] text-muted">{sub}</p>}
      </div>
      {children}
    </div>
  )
}
