import { ref } from 'vue'
import { storage } from './storage.js'

export const THEME_KEY = 'mometos.theme'
export const THEMES = Object.freeze([
  { id: 'memphis', label: 'Memphis', description: 'Bold shapes and playful colors.', color: '#fff8e7', scheme: 'light' },
  { id: 'basic-web', label: 'Basic web', description: 'Clean, simple and familiar.', color: '#ffffff', scheme: 'light' },
  { id: 'aurora', label: 'Aurora', description: 'Glowing gradients and glass-like panels.', color: '#0b1425', scheme: 'dark' },
  { id: 'acanthus', label: 'Acanthus', description: 'Botanical ornament and classic typography.', color: '#f3efe2', scheme: 'light' },
  { id: 'conceptual-sketch', label: 'Conceptual Sketch', description: 'Paper, pencil and notebook lines.', color: '#f6f4eb', scheme: 'light' },
  { id: 'y2k', label: 'Y2K', description: 'Chrome, neon and glossy retro-futurism.', color: '#e8eaff', scheme: 'light' },
  { id: 'tenebrism', label: 'Tenebrism', description: 'Warm light against dramatic darkness.', color: '#100d09', scheme: 'dark' },
])

export function resolveTheme(value) {
  return THEMES.find(option => option.id === value) || THEMES[0]
}

export const theme = ref(resolveTheme(storage.getItem(THEME_KEY)).id)

function applyTheme(value) {
  if (typeof document === 'undefined') return
  const option = resolveTheme(value)
  document.documentElement.dataset.theme = option.id
  document.documentElement.style.colorScheme = option.scheme
  const meta = document.querySelector('meta[name="theme-color"]')
  if (meta) meta.content = option.color
}

export function setTheme(value) {
  if (!THEMES.some(option => option.id === value)) return false
  theme.value = value
  storage.setItem(THEME_KEY, value)
  applyTheme(value)
  return true
}

applyTheme(theme.value)
if (typeof window !== 'undefined') window.addEventListener('storage', event => {
  if (event.key === THEME_KEY || event.key === null) {
    theme.value = resolveTheme(storage.getItem(THEME_KEY)).id
    applyTheme(theme.value)
  }
})
