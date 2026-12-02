<script setup>
import { computed, ref, watch } from 'vue'
import BaseModal from './BaseModal.vue'
import Icon from './Icon.vue'
import { t, intlLocale } from '../i18n'

const props = defineProps({ photo: { type: Object, required: true } })
const mapOpen = ref(false)
const failedTiles = ref(false)
const hasLocation = computed(() =>
  Number.isFinite(props.photo.latitude) && Number.isFinite(props.photo.longitude) &&
  Math.abs(props.photo.latitude) <= 90 && Math.abs(props.photo.longitude) <= 180,
)
const coordinates = computed(() => hasLocation.value
  ? `${Math.abs(props.photo.latitude).toLocaleString(intlLocale(), { minimumFractionDigits: 6, maximumFractionDigits: 6 })}° ${props.photo.latitude < 0 ? 'S' : 'N'}, ${Math.abs(props.photo.longitude).toLocaleString(intlLocale(), { minimumFractionDigits: 6, maximumFractionDigits: 6 })}° ${props.photo.longitude < 0 ? 'W' : 'E'}`
  : t('No GPS information'),
)
const osmLink = computed(() =>
  `https://www.openstreetmap.org/?mlat=${props.photo.latitude}&mlon=${props.photo.longitude}#map=14/${props.photo.latitude}/${props.photo.longitude}`,
)

// Fixed raster map: only the visible tiles are requested, and only while open.
// Web Mercator cannot represent the poles; clamp the map projection there.
const tiles = computed(() => {
  if (!mapOpen.value || !hasLocation.value) return []
  const zoom = 14
  const count = 2 ** zoom
  const latitude = Math.max(-85.05112878, Math.min(85.05112878, props.photo.latitude))
  const radians = latitude * Math.PI / 180
  const x = (props.photo.longitude + 180) / 360 * count
  const y = (1 - Math.asinh(Math.tan(radians)) / Math.PI) / 2 * count
  const result = []
  for (let column = Math.floor(x - 1); column <= Math.floor(x + 1); column++) {
    for (let row = Math.floor(y - 0.75); row <= Math.floor(y + 0.75); row++) {
      if (row < 0 || row >= count) continue
      result.push({
        key: `${column}-${row}`,
        url: `https://tile.openstreetmap.org/${zoom}/${((column % count) + count) % count}/${row}.png`,
        x: (column - x) * 256 + 256,
        y: (row - y) * 256 + 192,
      })
    }
  }
  return result
})

function openMap() {
  failedTiles.value = false
  mapOpen.value = true
}

watch(() => props.photo.id, () => { mapOpen.value = false })
</script>

<template>
  <div class="photo-location">
    <span>{{ coordinates }}</span>
    <button v-if="hasLocation" class="icon-btn icon-btn--small" type="button"
      :title="$t('Show location on map')" :aria-label="$t('Show photo location on map')" @click="openMap">
      <Icon name="mapPin" :size="17" />
    </button>
  </div>

  <BaseModal :open="mapOpen" title="Photo location" :subtitle="coordinates" size="lg" :layer="140"
    @close="mapOpen = false">
    <div v-if="mapOpen && hasLocation" class="location-map">
      <!-- OSM requires a Referer. Send only the app origin, never photo URLs or
           tokens, even when a reverse proxy sets a restrictive default policy. -->
      <img v-for="tile in tiles" :key="tile.key" :src="tile.url" alt=""
        class="location-map__tile" referrerpolicy="origin"
        :style="{ left: `${tile.x / 512 * 100}%`, top: `${tile.y / 384 * 100}%` }"
        @error="failedTiles = true" />
      <svg class="location-map__image" viewBox="0 0 512 384" role="img"
        :aria-label="$t('OpenStreetMap showing the photo location at {coordinates}', { coordinates })">
        <g transform="translate(256 192)">
          <path d="M0 0C-6-9-17-18-17-29a17 17 0 1 1 34 0C17-18 6-9 0 0Z"
            fill="#ff4d6d" stroke="#1b1b1f" stroke-width="2.5" />
          <circle cx="0" cy="-29" r="5" fill="white" stroke="#1b1b1f" stroke-width="2" />
        </g>
      </svg>
      <a class="location-map__credit" href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">{{ $t('© OpenStreetMap contributors') }}</a>
    </div>
    <p v-if="failedTiles" class="map-note" role="status">{{ $t('Some map tiles could not be loaded. Check your connection or open the location on OpenStreetMap.') }}</p>
    <p class="map-note">{{ $t('Fixed map with the GPS location from the photo. Opening this map loads tiles from OpenStreetMap and shares the map area with that service.') }}</p>
    <template #footer>
      <button class="btn btn--ghost" type="button" @click="mapOpen = false">{{ $t('Close') }}</button>
      <a v-if="hasLocation" :href="osmLink" class="btn btn--yellow" target="_blank" rel="noopener noreferrer">{{ $t('Open in OpenStreetMap') }}</a>
    </template>
  </BaseModal>
</template>

<style scoped>
.photo-location { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.photo-location > span { overflow-wrap: anywhere; }
.location-map { position: relative; overflow: hidden; border: 2.5px solid var(--ink); border-radius: 14px; background: #efe7d6; }
.location-map__tile { position: absolute; width: 50%; height: 66.66666667%; max-width: none; }
.location-map__image { position: relative; display: block; width: 100%; height: auto; pointer-events: none; }
.location-map__credit { position: absolute; right: 0; bottom: 0; padding: 3px 6px; background: #fff; color: #222; font-size: 0.7rem; }
.map-note { color: var(--ink-soft); font-size: 0.8rem; margin: 12px 0 0; }
</style>
