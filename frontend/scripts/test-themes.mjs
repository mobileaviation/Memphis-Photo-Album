import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import 'vue' // Initialize the runtime before installing the minimal test document.

const values = new Map([['mometos.theme', 'aurora']])
const events = new Map()
const meta = { content: '#fff8e7' }
globalThis.window = {
  localStorage: {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  },
  addEventListener: (name, callback) => events.set(name, callback),
}
globalThis.document = {
  documentElement: { dataset: {}, style: {}, setAttribute(name, value) { if (name === 'data-theme') this.dataset.theme = value } },
  querySelector: () => meta,
}

const { THEMES, THEME_KEY, theme, setTheme, resolveTheme } = await import('../src/lib/themes.js')
assert.equal(THEMES.length, 7)
assert.equal(theme.value, 'aurora', 'Restore the saved style at startup')
assert.equal(document.documentElement.dataset.theme, 'aurora')
assert.equal(document.documentElement.style.colorScheme, 'dark')
assert.equal(resolveTheme('unknown').id, 'memphis')
const css = fs.readFileSync(new URL('../src/themes.css', import.meta.url), 'utf8')
for (const option of THEMES) {
  assert.ok(setTheme(option.id))
  assert.equal(theme.value, option.id)
  assert.equal(values.get(THEME_KEY), option.id)
  assert.equal(document.documentElement.dataset.theme, option.id)
  assert.equal(document.documentElement.style.colorScheme, option.scheme)
  assert.equal(meta.content, option.color)
  if (option.id !== 'memphis') assert.ok(css.includes(`html[data-theme="${option.id}"]`))
}
assert.equal(setTheme('unknown'), false)
assert.equal(theme.value, 'tenebrism')
const reloaded = await import('../src/lib/themes.js?reload')
assert.equal(reloaded.theme.value, 'tenebrism', 'Persist across reopening the app')
values.set(THEME_KEY, 'basic-web')
events.get('storage')({ key: THEME_KEY })
assert.equal(reloaded.theme.value, 'basic-web', 'Synchronize other tabs on the same device')

const bootstrap = fs.readFileSync(new URL('../index.html', import.meta.url), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1]
for (const option of THEMES) {
  values.set(THEME_KEY, option.id)
  document.documentElement.dataset = {}
  vm.runInNewContext(bootstrap, { localStorage: window.localStorage, document })
  assert.equal(document.documentElement.dataset.theme, option.id, 'Pre-paint bootstrap matches the Vue preference')
}
Object.defineProperty(window, 'localStorage', { configurable: true, get() { throw new Error('Storage blocked') } })
assert.doesNotThrow(() => setTheme('y2k'))
assert.equal(document.documentElement.dataset.theme, 'y2k')
assert.doesNotThrow(() => vm.runInNewContext(bootstrap, { document, get localStorage() { throw new Error('Blocked') } }))
console.log('PASS: all seven themes, saved-device restoration, cross-tab sync, early boot and blocked-storage fallback.')
