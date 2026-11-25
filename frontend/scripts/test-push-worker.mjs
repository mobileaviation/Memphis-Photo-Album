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

// Sub-path deployment: the worker is served from /photos/ and must keep
// notification URLs inside that scope.
const subHandlers = {}
let subShown
let subOpened
const subSelf = {
  location: { origin: 'https://album.example' },
  addEventListener(name, handler) { subHandlers[name] = handler },
  registration: { scope: 'https://album.example/photos/', async showNotification(title, options) { subShown = { title, options } } },
  clients: {
    async matchAll() { return [] },
    async openWindow(url) { subOpened = url },
  },
}
vm.runInNewContext(fs.readFileSync(new URL('../public/push-events.js', import.meta.url), 'utf8'), { self: subSelf, URL })
subHandlers.push({ data: { json: () => ({ url: '/album/3?notification=42' }) }, waitUntil(value) { pending = value } })
await pending
assert.equal(subShown.options.data.url, '/photos/album/3?notification=42')
assert.equal(subShown.options.icon, 'https://album.example/photos/icons/icon-192.png')
subHandlers.notificationclick({ notification: { data: subShown.options.data, close() {} }, waitUntil(value) { pending = value } })
await pending
assert.equal(subOpened, 'https://album.example/photos/album/3?notification=42')
console.log('PASS: sub-path push notification scope.')
