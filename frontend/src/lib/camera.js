import { t, intlLocale } from '../i18n.js'

export function formatShutterSpeed(value) {
  if (!Number.isFinite(value) || value <= 0) return t('Unknown')
  if (value < 1) {
    const reciprocal = 1 / value
    if (Math.abs(reciprocal - Math.round(reciprocal)) / reciprocal < 0.01) {
      return `1/${Math.round(reciprocal)} s`
    }
  }
  return `${Number(value.toPrecision(4)).toLocaleString(intlLocale(), { maximumSignificantDigits: 4 })} s`
}

export function formatAperture(value) {
  return Number.isFinite(value) && value > 0 ? `f/${Number(value.toFixed(2)).toLocaleString(intlLocale())}` : t('Unknown')
}
