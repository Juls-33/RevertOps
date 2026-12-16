// Shows config XML. Hides anything that looks like a secret (password, secret, key, token).
const SECRET_TAGS = /<((?:[\w-]+:)?(?:password|secret|key|token|private-key)[\w-]*)(\s[^>]*)?>([\s\S]*?)<\/\1>/gi

export function redactXml(xml) {
  if (!xml) return ''
  return xml.replace(SECRET_TAGS, (_m, tag, attrs = '') => `<${tag}${attrs}>******</${tag}>`)
}

export default function XmlViewer({ xml }) {
  return (
    <pre className="max-h-96 overflow-auto rounded-lg bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
      {redactXml(xml) || 'No configuration loaded.'}
    </pre>
  )
}
