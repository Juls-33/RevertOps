// Display labels and tones for every status in docs/API_CONTRACT.md.
// tone: ok (green), warn (amber), bad (red), neu (grey)
export const TX = {
  SUCCESS: { label: 'Success', tone: 'ok', summary: 'All three changes were applied and verified against the expected values.' },
  ROLLED_BACK: { label: 'Rolled back', tone: 'warn', summary: 'A change failed, so the device was restored to its snapshot and the restore was verified.' },
  UNRESOLVED: { label: 'Unresolved', tone: 'bad', summary: 'The request may still be running, interrupted, or recovery could not be verified. Check the outcome and device before making more changes.' },
  FAILED_NO_CHANGE: { label: 'No change', tone: 'neu', summary: 'The request stopped before any write, so the device configuration is unchanged.' },
}

export const NOTIF = {
  SENT: { label: 'Sent', tone: 'ok' },
  FAILED: { label: 'Failed', tone: 'bad' },
  PENDING: { label: 'Pending', tone: 'neu' },
  DISABLED: { label: 'Off', tone: 'neu' },
}

export const OP = {
  APPLIED: { label: 'Applied', tone: 'ok' },
  FAILED_VALIDATION: { label: 'Failed check', tone: 'warn' },
  FAILED: { label: 'Failed', tone: 'bad' },
  PENDING: { label: 'Not confirmed', tone: 'neu' },
  NOT_RUN: { label: 'Not run', tone: 'neu' },
}

export const OP_NAMES = { 1: 'eth1 description', 2: 'Loopback100 IPv4', 3: 'eth2 enabled state' }

export function reach(reachable) {
  if (reachable === true) return { label: 'Reachable', tone: 'ok' }
  if (reachable === false) return { label: 'Unreachable', tone: 'bad' }
  return { label: 'Unknown', tone: 'neu' }
}

// Unknown status from the backend: show it as-is in grey instead of crashing.
export function lookup(map, key) {
  return map[key] || { label: key ? String(key).replaceAll('_', ' ').toLowerCase() : '—', tone: 'neu' }
}

export const TONE_TEXT = { ok: 'text-ok', warn: 'text-warn', bad: 'text-bad', neu: 'text-muted' }
