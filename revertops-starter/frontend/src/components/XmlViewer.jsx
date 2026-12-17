// Shows config XML. Hides anything that looks like a secret (password, secret, key, token).
const SECRET_TAGS = /<((?:[\w-]+:)?(?:password|secret|key|token|private-key)[\w-]*)(\s[^>]*)?>([\s\S]*?)<\/\1>/gi

export function redactXml(xml) {
  if (!xml) return ''
  return xml.replace(SECRET_TAGS, (_m, tag, attrs = '') => `<${tag}${attrs}>******</${tag}>`)
}

export default function XmlViewer({ xml, maxHeight = 360 }) {
  return (
    <pre className="overflow-auto rounded-md border border-line bg-bg p-3 font-mono text-xs leading-relaxed text-muted" style={{ maxHeight }}>
      {redactXml(xml) || 'No configuration loaded.'}
    </pre>
  )
}
