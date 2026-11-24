import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { computed } from 'vue'
import nl from '../src/locales/nl.js'
import en from '../src/locales/en.js'

const stored = new Map()
const events = new Map()
globalThis.window = {
  localStorage: {
    getItem: key => stored.get(key) ?? null,
    setItem: (key, value) => stored.set(key, value),
    removeItem: key => stored.delete(key),
  },
  addEventListener: (name, callback) => events.set(name, callback),
}
Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { languages: ['nl-NL', 'en-US'], language: 'nl-NL' } })
globalThis.document = { documentElement: { lang: '' } }
const { t, locale, languageChoice, setLanguage, detectLanguage, LANGUAGE_KEY } = await import('../src/i18n.js')
const { pluralize, formatDate, formatBytes } = await import('../src/lib/format.js')
const { formatAperture, formatShutterSpeed } = await import('../src/lib/camera.js')
assert.equal(locale.value, 'nl')
assert.equal(languageChoice.value, 'auto')
assert.equal(document.documentElement.lang, 'nl')
assert.equal(t('Sign in'), 'Inloggen')
assert.equal(detectLanguage(['nl-BE']), 'nl')
assert.equal(detectLanguage(['en-US', 'nl']), 'en')
assert.equal(detectLanguage(['de-DE']), 'en')
assert.equal(detectLanguage(['fr-FR', 'nl']), 'nl')
const label = computed(() => t('Search'))
assert.equal(label.value, 'Zoeken')
assert.equal(pluralize(2, 'photo'), '2 foto’s')
assert.equal(pluralize(1, 'category', 'categories'), '1 categorie')
assert.equal(formatAperture(2.8), 'f/2,8')
assert.equal(formatShutterSpeed(0.8), '0,8 s')
assert.match(formatBytes(1536), /1,5 KB/)
assert.match(formatDate('2026-11-22T13:45:00', true), /13:45/)
assert.equal(t('Welcome back, {name}!', { name: 'Alex <test>' }), 'Welkom terug, Alex <test>!')
assert.equal(t('2 new photos'), '2 nieuwe foto’s')
assert.equal(t('2 new videos'), '2 nieuwe video’s')
assert.equal(t('Alex added 2 videos to English album.'), 'Alex heeft 2 video’s toegevoegd aan English album.')
assert.equal(t('Alex added 2 photos to English album.'), 'Alex heeft 2 foto’s toegevoegd aan English album.')
assert.equal(t('A user-written caption'), 'A user-written caption')
setLanguage('en')
assert.equal(label.value, 'Search')
assert.equal(stored.get(LANGUAGE_KEY), 'en')
assert.equal(document.documentElement.lang, 'en')
assert.equal(formatAperture(2.8), 'f/2.8')
assert.equal(pluralize(2, 'photo'), '2 photos')
assert.match(t('Delete photo warning', { name: 'Example' }), /Example.*permanently deleted/)
setLanguage('auto')
assert.equal(locale.value, 'nl')
assert.equal(stored.has(LANGUAGE_KEY), false)
navigator.languages = ['en-GB']
events.get('languagechange')()
assert.equal(locale.value, 'en')
setLanguage('nl')
events.get('languagechange')()
assert.equal(locale.value, 'nl', 'Manual choice must win over the browser language')

const missing = []
function scan(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const filename = path.join(directory, entry.name)
    if (entry.isDirectory()) scan(filename)
    else if (/\.(vue|js)$/.test(filename) && !filename.includes('locales') && !filename.endsWith('i18n.js')) {
      const source = fs.readFileSync(filename, 'utf8')
      for (const match of source.matchAll(/\b(?:\$t|t)\(\s*'([^']+)'/g)) {
        if (!(match[1] in nl) && !(match[1] in en)) missing.push(`${filename}: ${match[1]}`)
      }
    }
  }
}
scan('src')
assert.deepEqual(missing, [], 'Every explicit translation key needs a dictionary entry')
console.log('PASS: browser detection, saved overrides, reactive switching, Dutch formatting, notification localization and translation-key coverage.')
