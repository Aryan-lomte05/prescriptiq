// Renders the PWA / home-screen PNG icons from public/favicon.svg.
// Run after changing the logo: npm run icons
import sharp from 'sharp'
import { readFile } from 'node:fs/promises'

const svg = await readFile(new URL('../public/favicon.svg', import.meta.url))
const out = (p) => new URL(`../public/${p}`, import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1')

await sharp(svg, { density: 512 }).resize(192, 192).png().toFile(out('icons/icon-192.png'))
await sharp(svg, { density: 512 }).resize(512, 512).png().toFile(out('icons/icon-512.png'))
await sharp(svg, { density: 512 }).resize(180, 180).flatten({ background: '#0B6E73' }).png().toFile(out('apple-touch-icon.png'))
// Maskable: full-bleed teal with the mark inside the 80% safe zone.
const inner = await sharp(svg, { density: 512 }).resize(380, 380).png().toBuffer()
await sharp({ create: { width: 512, height: 512, channels: 4, background: '#0B6E73' } })
  .composite([{ input: inner, gravity: 'center' }]).png().toFile(out('icons/maskable-512.png'))
console.log('icons written')
