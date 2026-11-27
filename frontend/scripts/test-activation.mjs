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

const mailCalls = []
let mailResponse = { data: { mail_sent: true, detail: 'Test e-mail sent.' } }
const mailApi = {
  post: async (url, body) => {
    mailCalls.push({ url, body })
    if (mailResponse instanceof Error) throw mailResponse
    return mailResponse
  },
}
let openWatcher
const dialog = setup('components/TestMailModal.vue', {
  ref, watch: (source, callback) => { openWatcher = callback },
  defineProps: () => ({ open: true }), defineEmits: () => () => {},
  useAuthStore: () => ({ user: { email: 'admin@example.com' } }),
  api: mailApi, apiError: error => error.message,
  t: (key, vars) => (vars ? key.replace('{email}', vars.email) : key),
}, ['email', 'includeLinks', 'plainText', 'customOnly', 'customText', 'sending', 'result', 'send'])
openWatcher(true)
assert.equal(dialog.email.value, 'admin@example.com', 'The admin e-mail address should be suggested')
dialog.email.value = 'not-an-email'
await dialog.send()
assert.equal(mailCalls.length, 0, 'An invalid address must not be submitted')
assert.equal(dialog.result.value.ok, false)

dialog.email.value = 'admin@example.com'
await dialog.send()
assert.deepEqual(mailCalls[0], { url: '/users/test-email', body: {
  email: 'admin@example.com', include_links: true, plain_text: false, custom_text: null,
} })
assert.equal(dialog.result.value.ok, true)
assert.match(dialog.result.value.message, /admin@example\.com/)

dialog.includeLinks.value = false
dialog.plainText.value = true
await dialog.send()
assert.deepEqual(mailCalls[1].body, {
  email: 'admin@example.com', include_links: false, plain_text: true, custom_text: null,
})

dialog.customOnly.value = true
dialog.customText.value = '   '
await dialog.send()
assert.equal(mailCalls.length, 2, 'Empty custom messages must not be submitted')
dialog.customText.value = 'My custom message\nSecond line'
await dialog.send()
assert.equal(mailCalls[2].body.custom_text, dialog.customText.value)
openWatcher(true)
assert.equal(dialog.customOnly.value, false)
assert.equal(dialog.customText.value, '')

mailResponse = { data: { mail_sent: false, detail: 'Test e-mail failed during authentication.' } }
await dialog.send()
assert.equal(dialog.result.value.ok, false)
assert.match(dialog.result.value.message, /authentication/)

mailResponse = new Error('Network down')
await dialog.send()
assert.equal(dialog.result.value.ok, false)
assert.equal(dialog.result.value.message, 'Network down')
assert.equal(dialog.sending.value, false)
console.log('PASS: activation form, test e-mail, password confirmation, one-use secret cleanup, install prompt and manual-install fallback.')
