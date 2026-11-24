import { ref } from 'vue'
import { storage } from './lib/storage.js'
import nl from './locales/nl.js'
import en from './locales/en.js'

export const LANGUAGE_KEY = 'memphis.language'
export function detectLanguage(languages = []) {
  // Prefer the browser's first supported language; otherwise use English.
  for (const language of languages) {
    const base = String(language).toLowerCase().split(/[-_]/)[0]
    if (base === 'nl' || base === 'en') return base
  }
  return 'en'
}
const browserLanguages = typeof navigator === 'undefined' ? [] : navigator.languages?.length ? navigator.languages : [navigator.language]
const saved = storage.getItem(LANGUAGE_KEY)
export const languageChoice = ref(saved === 'en' || saved === 'nl' ? saved : 'auto')
export const locale = ref(languageChoice.value === 'auto' ? detectLanguage(browserLanguages) : languageChoice.value)

export function setLanguage(choice) {
  if (!['auto', 'nl', 'en'].includes(choice)) return
  languageChoice.value = choice
  locale.value = choice === 'auto' ? detectLanguage(navigator.languages?.length ? navigator.languages : [navigator.language]) : choice
  if (choice === 'auto') storage.removeItem(LANGUAGE_KEY)
  else storage.setItem(LANGUAGE_KEY, choice)
  if (typeof document !== 'undefined') document.documentElement.lang = locale.value
  if (typeof window !== 'undefined' && typeof window.dispatchEvent === 'function' && typeof CustomEvent !== 'undefined') {
    window.dispatchEvent(new CustomEvent('memphis-languagechange'))
  }
}

export function t(key, params = {}) {
  if (key == null) return ''
  const text = String(key).replace(/\s+/g, ' ').trim()
  let result = locale.value === 'nl' ? nl[text] || en[text] || text : en[text] || text
  // Existing inbox records keep their English snapshot; translate only the
  // known generated format, never user-supplied names, captions or categories.
  if (locale.value === 'nl' && !nl[text]) {
    const title = text.match(/^(\d+) new (photos?|videos?|items?)$/)
    const body = text.match(/^(.+) added (\d+) (photos?|videos?|items?) to (.+)\.$/)
    const nouns = { photo: 'foto', photos: 'foto’s', video: 'video', videos: 'video’s', item: 'item', items: 'items' }
    if (title) result = `${title[1]} nieuwe ${nouns[title[2]]}`
    else if (body) result = `${body[1]} heeft ${body[2]} ${nouns[body[3]]} toegevoegd aan ${body[4]}.`
    else {
      const moved = text.match(/^Moved (\d+) photo\(s\) to (.+)\.$/)
      const deleted = text.match(/^Deleted (\d+) photo\(s\)\.$/)
      const category = text.match(/^Category deleted\. (\d+) photo\(s\) moved to (.+)\.$/)
      const largeFile = text.match(/^File is larger than (\d+) MB\.$/)
      const shortString = text.match(/^String should have at least (\d+) characters?$/)
      const longString = text.match(/^String should have at most (\d+) characters?$/)
      const videoLength = text.match(/^Videos must be no longer than (\d+) seconds\.$/)
      if (moved) result = `${moved[1]} foto(s) verplaatst naar ${moved[2] === 'Uncategorized' ? nl.Uncategorized : moved[2]}.`
      else if (deleted) result = `${deleted[1]} foto(s) verwijderd.`
      else if (category) result = `Categorie verwijderd. ${category[1]} foto(s) verplaatst naar ${category[2] === 'Uncategorized' || category[2] === 'the parent category' ? nl[category[2]] : category[2]}.`
      else if (largeFile) result = `Het bestand is groter dan ${largeFile[1]} MB.`
      else if (shortString) result = `De tekst moet minimaal ${shortString[1]} tekens bevatten.`
      else if (longString) result = `De tekst mag maximaal ${longString[1]} tekens bevatten.`
      else if (videoLength) result = `Video’s mogen niet langer dan ${videoLength[1]} seconden duren.`
    }
  }
  return result.replace(/\{(\w+)\}/g, (match, name) => Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : match)
}

export function intlLocale() { return locale.value === 'nl' ? 'nl-NL' : 'en-GB' }
if (typeof document !== 'undefined') document.documentElement.lang = locale.value
if (typeof window !== 'undefined') window.addEventListener('languagechange', () => {
  if (languageChoice.value === 'auto') setLanguage('auto')
})
