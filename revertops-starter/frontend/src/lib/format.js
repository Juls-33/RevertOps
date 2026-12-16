const pad = (n) => String(n).padStart(2, '0')

export function time(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

export function dateTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  const today = new Date()
  const sameDay = d.toDateString() === today.toDateString()
  const day = sameDay ? 'Today' : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  return `${day} ${time(iso)}`
}

export function isSameLocalDay(iso, ref) {
  return new Date(iso).toDateString() === ref.toDateString()
}
