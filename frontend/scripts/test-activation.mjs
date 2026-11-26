import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ref } from 'vue'

function setup(file, dependencies, exports) {
  const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8')
  const script = source.match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '')
  return new Function(...Object.keys(dependencies), `${script}\nreturn { ${exports.join(', ')} }`)(...Object.values(dependencies))
}

const calls = []
let mount
let cleaned = false
const api = { post: async (url, body) => { calls.push({ url, body }); return { data: { username: 'alex' } } } }
const view = setup('views/ActivateView.vue', {
  ref, onMounted: fn => { mount = fn }, useRoute: () => ({ hash: '#token=secret-link' }),
  api, apiError: error => error.message,
  window: { history: { state: {}, replaceState: () => { cleaned = true } }, location: { pathname: '/photos/activate' } },
}, ['account', 'loading', 'password', 'confirm', 'complete', 'error', 'activate'])
await mount()
assert.equal(view.account.value.username, 'alex')
assert.equal(view.loading.value, false)
assert.deepEqual(calls[0], { url: '/auth/activation-info', body: { token: 'secret-link' } })
view.password.value = 'Password123!'
view.confirm.value = 'Different123!'
await view.activate()
assert.equal(calls.length, 1, 'Mismatched passwords must not be submitted')
view.confirm.value = view.password.value
await view.activate()
assert.equal(view.complete.value, true)
assert.equal(view.password.value, '')
assert.equal(cleaned, true, 'The used secret must be removed from the address bar')
assert.equal(calls[1].url, '/auth/activate')

let installCalls = 0
const installPrompt = ref({ prompt: async () => { installCalls++ }, userChoice: Promise.resolve({ outcome: 'accepted' }) })
const card = setup('components/InstallAppCard.vue', {
  ref, installPrompt, installed: ref(false), isIOS: false, window: { isSecureContext: true },
}, ['install', 'instructions', 'installing', 'error'])
await card.install()
assert.equal(installCalls, 1)
assert.equal(installPrompt.value, null)
assert.equal(card.installing.value, false)
await card.install()
assert.equal(card.instructions.value, true, 'Always offer browser-menu instructions without a native prompt')
installPrompt.value = { prompt: async () => { throw new Error('Not available') } }
await card.install()
assert.equal(card.error.value, true)
assert.equal(card.instructions.value, true)
console.log('PASS: activation form, password confirmation, one-use secret cleanup, install prompt and manual-install fallback.')
