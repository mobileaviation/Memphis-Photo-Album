import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'

const handlers = {}
let shown
let opened
const self = {
  location: { origin: 'https://album.example' },
  addEventListener(name, handler) { handlers[name] = handler },
  registration: { async showNotification(title, options) { shown = { title, options } } },
  clients: {
    async matchAll() { return [] },
    async openWindow(url) { opened = url },
  },
}
vm.runInNewContext(fs.readFileSync(new URL('../public/push-events.js', import.meta.url), 'utf8'), { self, URL })
let pending
handlers.push({ data: { json: () => ({ title: '2 new photos', body: 'New upload', url: '/album/3?notification=42&category=13&photo=77', tag: 'photoalbum-42' }) }, waitUntil(value) { pending = value } })
await pending
assert.equal(shown.title, '2 new photos')
assert.equal(shown.options.data.url, '/album/3?notification=42&category=13&photo=77')
assert.equal(shown.options.tag, 'photoalbum-42')

let closed = false
handlers.notificationclick({ notification: { data: shown.options.data, close() { closed = true } }, waitUntil(value) { pending = value } })
await pending
assert.ok(closed)
assert.equal(opened, 'https://album.example/album/3?notification=42&category=13&photo=77')

handlers.push({ data: { json: () => ({ url: 'https://evil.example/' }) }, waitUntil(value) { pending = value } })
await pending
assert.equal(shown.options.data.url, '/')
handlers.notificationclick({ notification: { data: { url: 'https://evil.example/' }, close() {} }, waitUntil(value) { pending = value } })
await pending
assert.equal(opened, 'https://album.example/')
console.log('PASS: push notification display, click navigation and external-link rejection.')
