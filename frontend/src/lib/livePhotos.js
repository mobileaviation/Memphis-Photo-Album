export function uploadKind(file) {
  const name = (file.name || '').toLowerCase()
  if (/\.(mov|mp4|m4v|webm|mkv|avi)$/.test(name)) return 'motion'
  if ((file.type || '').startsWith('image/') || /\.(heic|heif|jpe?g|png|webp|gif|bmp|tiff?)$/.test(name)) return 'image'
  return null
}
