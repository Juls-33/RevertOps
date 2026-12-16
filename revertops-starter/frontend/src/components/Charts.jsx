// Tiny charts drawn with SVG. values = array of numbers, oldest first.
export function Sparkline({ values, width = 84, height = 28, className = 'text-accent' }) {
  const max = Math.max(1, ...values)
  const step = values.length > 1 ? (width - 2) / (values.length - 1) : 0
  const pts = values.map((v, i) => `${1 + i * step},${height - 2 - (v / max) * (height - 6)}`).join(' ')
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className} aria-hidden="true">
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function MiniBars({ values, width = 84, height = 28, className = 'text-warn' }) {
  const max = Math.max(1, ...values)
  const gap = 4
  const w = (width - gap * (values.length - 1)) / values.length
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className} aria-hidden="true">
      {values.map((v, i) => {
        const h = Math.max(2, (v / max) * (height - 2))
        return <rect key={i} x={i * (w + gap)} y={height - h} width={w} height={h} rx="1.5" fill="currentColor" opacity={i === values.length - 1 ? 1 : 0.35} />
      })}
    </svg>
  )
}
