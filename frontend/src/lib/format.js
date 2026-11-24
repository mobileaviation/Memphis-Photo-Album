import { intlLocale, t } from '../i18n.js'

export const ACCENTS = {
  pink: { bg: '#ff4d6d', soft: '#ffe1e7', ink: '#7d0d22' },
  yellow: { bg: '#ffd23f', soft: '#fff3c4', ink: '#7a5a00' },
  green: { bg: '#3ddc97', soft: '#d6f9e9', ink: '#0b6b48' },
  blue: { bg: '#4d7cfe', soft: '#e0e8ff', ink: '#123a9e' },
  purple: { bg: '#9b5de5', soft: '#eee0ff', ink: '#4b1c8a' },
  orange: { bg: '#ff8c42', soft: '#ffe6d1', ink: '#8a3a00' },
}

export const ACCENT_KEYS = Object.keys(ACCENTS)

export function accentColor(name) {
  return (ACCENTS[name] || ACCENTS.pink).bg
}

export function formatDate(value, withTime = false) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleDateString(intlLocale(), {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit', hour12: false } : {}),
  })
}

export function formatBytes(bytes) {
  if (!bytes || bytes < 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  const value = bytes / 1024 ** index
  return `${new Intl.NumberFormat(intlLocale(), { maximumFractionDigits: value >= 10 || index === 0 ? 0 : 1 }).format(value)} ${units[index]}`
}

export function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return ''
  const total = Math.round(seconds)
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor(total % 3600 / 60)
  const remaining = String(total % 60).padStart(2, '0')
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${remaining}` : `${minutes}:${remaining}`
}

export function pluralize(count, singular, plural = `${singular}s`) {
  return `${count} ${t(count === 1 ? singular : plural)}`
}

export function flattenTree(nodes, depth = 0, parentId = null) {
  const result = []
  for (const node of nodes || []) {
    result.push({ ...node, depth, parent_id: node.parent_id ?? parentId })
    result.push(...flattenTree(node.children, depth + 1, node.id))
  }
  return result
}

export function findNode(nodes, id) {
  for (const node of nodes || []) {
    if (node.id === Number(id)) return node
    const found = findNode(node.children, id)
    if (found) return found
  }
  return null
}

export function pathToNode(nodes, id, trail = []) {
  for (const node of nodes || []) {
    const nextTrail = [...trail, node]
    if (node.id === Number(id)) return nextTrail
    const found = pathToNode(node.children, id, nextTrail)
    if (found) return found
  }
  return null
}

export function descendantIds(node) {
  if (!node) return []
  const ids = [node.id]
  for (const child of node.children || []) ids.push(...descendantIds(child))
  return ids
}

export function isDescendant(nodes, ancestorId, candidateId) {
  const ancestor = findNode(nodes, ancestorId)
  return descendantIds(ancestor).includes(Number(candidateId))
}

export function initials(name) {
  return (name || '?')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join('')
}
