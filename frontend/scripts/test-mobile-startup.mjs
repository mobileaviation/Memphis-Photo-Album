import assert from 'node:assert/strict'

const listeners = new Map()
let displayModeListener
Object.defineProperty(globalThis, 'navigator', {
  configurable: true,
  value: { userAgent: 'iPhone', platform: 'iPhone', maxTouchPoints: 1 },
})
globalThis.window = {
  navigator: globalThis.navigator,
  matchMedia: () => ({ matches: false, addListener: listener => { displayModeListener = listener } }),
  addEventListener: (name, listener) => { listeners.set(name, listener) },
}
const pwa = await import('../src/lib/pwa.js')
assert.equal(pwa.installed.value, false)
assert.equal(pwa.isIOS, true)
displayModeListener({ matches: true })
assert.equal(pwa.installed.value, true)
listeners.get('appinstalled')()
assert.equal(pwa.installed.value, true)

delete window.matchMedia
await import('../src/lib/pwa.js?no-matchmedia')

Object.defineProperty(window, 'localStorage', {
  configurable: true,
  get() { throw new Error('Storage denied') },
})
const { storage } = await import('../src/lib/storage.js')
assert.equal(storage.getItem('token'), null)
storage.setItem('token', 'test-session')
assert.equal(storage.getItem('token'), 'test-session')
storage.removeItem('token')
assert.equal(storage.getItem('token'), null)

Object.defineProperty(window, 'localStorage', {
  configurable: true,
  value: {
    getItem: () => 'stale-token',
    setItem() { throw new Error('Quota exceeded') },
    removeItem() { throw new Error('Storage denied') },
  },
})
storage.setItem('other-token', 'new-token')
assert.equal(storage.getItem('other-token'), 'new-token')
storage.removeItem('other-token')
assert.equal(storage.getItem('other-token'), null)
console.log('PASS: legacy Safari media queries, unavailable matchMedia, and blocked mobile storage.')
