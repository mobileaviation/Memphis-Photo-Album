<script setup>
import { formatAperture, formatShutterSpeed } from '../lib/camera'
defineProps({ photo: { type: Object, required: true } })
</script>

<template>
  <dl class="camera-info">
    <div><dt>{{ $t('ISO') }}</dt><dd>{{ photo.iso || $t('Unknown') }}</dd></div>
    <div><dt>{{ $t('Shutter speed') }}</dt><dd>{{ formatShutterSpeed(photo.exposure_time) }}</dd></div>
    <div><dt>{{ $t('Aperture (diaphragm)') }}</dt><dd>{{ formatAperture(photo.aperture) }}</dd></div>
    <div class="camera-info__lens"><dt>{{ $t('Lens') }}</dt><dd>{{ photo.lens || $t('Unknown') }}</dd></div>
  </dl>
</template>

<style scoped>
.camera-info { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 0; padding: 14px 0; border-top: 2px dashed var(--ink); }
.camera-info dt { font-size: 0.66rem; font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; color: var(--ink-soft); }
.camera-info dd { margin: 3px 0 0; font-size: 0.86rem; font-weight: 600; overflow-wrap: anywhere; }
.camera-info__lens { grid-column: 1 / -1; }
</style>
