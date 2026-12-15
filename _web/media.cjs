// Run with python _web/build.py --media. Requires Node and sharp, never edits originals.
const fs = require('node:fs')
const path = require('node:path')
const sharp = require('sharp')
const crypto = require('node:crypto')
const base = path.dirname(__dirname)
const file = name => path.join(base, name)
const load = name => fs.readFileSync(file(name), 'utf8')
const save = (name, bytes) => {
  const target = file(name)
  fs.mkdirSync(path.dirname(target), {recursive: true})
  fs.writeFileSync(target, bytes)
}
const sha = data => crypto.createHash('sha256').update(data).digest('hex')
const symbols = load('assets/icons.svg')
const css = load('assets/site.css')
const config = JSON.parse(fs.readFileSync(0, 'utf8'))

async function main() {
  for (const [name, [color, symbol]] of Object.entries(config.icons)) {
    const colors = css.match(new RegExp('\\.' + color + ' \\{ --from: (#[a-f0-9]+); --to: (#[a-f0-9]+)'))
    const mark = symbols.match(new RegExp('<symbol id="' + symbol + '" [^>]+>(.*?)</symbol>'))
    if (!mark || !colors) throw Error('Missing icon or palette for ' + name)
    const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180" viewBox="0 0 40 40">' +
      '<linearGradient id="bg" x1=".28" y1="0" x2=".72" y2="1"><stop stop-color="' + colors[1] +
      '"/><stop offset="1" stop-color="' + colors[2] + '"/></linearGradient>' +
      '<rect width="40" height="40" rx="9.4" fill="url(#bg)"/>' +
      '<g transform="translate(8 8)" stroke="white" fill="none" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.15">' +
      mark[1].replaceAll('currentColor', 'white') + '</g></svg>'
    save(name, await sharp(Buffer.from(svg)).png({compressionLevel: 9}).toBuffer())
  }
  const media = {}
  for (const filename of config.images) {
    const source = 'depictions/img/' + filename
    const bytes = fs.readFileSync(file(source))
    const meta = await sharp(bytes).metadata()
    const native = filename.endsWith('.webp') ? 'depictions/sileo/img/' + filename.replace(/\.webp$/,'.jpg') : source
    // Preserve the full-size image for fullscreen. The WebP animation keeps its motion on the web.
    if (native !== source && !fs.existsSync(file(native))) {
      save(native, await sharp(bytes, {page: Math.floor((meta.pages || 1) / 2)})
        .flatten({background: '#fff'}).resize({width:1080,height:2250,fit:'inside',withoutEnlargement:true})
        .jpeg({quality:91,mozjpeg:true,chromaSubsampling:'4:4:4'}).toBuffer())
    }
    const full = fs.readFileSync(file(native))
    const thumb = await sharp(bytes, {page: Math.floor((meta.pages || 1) / 2)})
      .resize({width:meta.width > meta.height*.8 ? 820 : 460, height:1000,fit:'inside',withoutEnlargement:true})
      .flatten({background:'#fff'}).jpeg({quality:85, mozjpeg:true}).toBuffer()
    const preview = thumb.length < full.length*.9 ? 'depictions/thumbs/' + sha(thumb).slice(0,16) + '.jpg' : native
    if (preview !== native) save(preview, thumb)
    const web = meta.pages > 1 || thumb.length >= bytes.length || preview===native ? source : preview
    media[filename] = {width:meta.width,height:meta.height,sourceHash:sha(bytes),native,preview,web}
  }
  save('_web/media.json', JSON.stringify(media, null, 2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
