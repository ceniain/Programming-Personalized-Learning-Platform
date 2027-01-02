import presetMint1 from '../assets/avatars/preset-mint-1.png'
import presetMint2 from '../assets/avatars/preset-mint-2.png'
import presetPink1 from '../assets/avatars/preset-pink-1.png'
import presetPink2 from '../assets/avatars/preset-pink-2.png'
import presetBrown1 from '../assets/avatars/preset-brown-1.png'
import presetCream1 from '../assets/avatars/preset-cream-1.png'

export const PRESET_AVATARS = [
  { id: 'mint-1', label: '薄荷微笑', src: presetMint1 },
  { id: 'mint-2', label: '深薄荷', src: presetMint2 },
  { id: 'pink-1', label: '奶粉眨眼', src: presetPink1 },
  { id: 'pink-2', label: '淡粉微笑', src: presetPink2 },
  { id: 'brown-1', label: '巧克力', src: presetBrown1 },
  { id: 'cream-1', label: '奶油薄荷', src: presetCream1 },
]

export function avatarSrc(avatarUrl?: string | null): string {
  if (!avatarUrl) return ''
  const idx = avatarUrl.indexOf(':')
  if (idx < 0) return ''
  const kind = avatarUrl.slice(0, idx)
  const value = avatarUrl.slice(idx + 1)
  if (kind === 'preset') return PRESET_AVATARS.find((p) => p.id === value)?.src || ''
  if (kind === 'file') return `/api/v1/auth/avatar/me?v=${encodeURIComponent(value)}`
  return ''
}
