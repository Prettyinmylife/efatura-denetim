import { createEngine } from './engine.js'
import { RULE_NAMES } from './names.js'

const MAX_TOTAL = 300 * 1024 * 1024
const drop = document.getElementById('drop')
const input = document.getElementById('files')
const status = document.getElementById('status')
const result = document.getElementById('result')

const engine = start()
engine.catch(() => say('Denetim aracı yüklenemedi. Bağlantını kontrol edip sayfayı yenile.'))

document.getElementById('choose').addEventListener('click', () => input.click())
input.addEventListener('change', () => {
  run([...input.files])
  input.value = ''
})
document.getElementById('sample').addEventListener('click', runSample)
if (location.hash === '#ornek') runSample()

for (const type of ['dragenter', 'dragover']) {
  addEventListener(type, (event) => {
    event.preventDefault()
    drop.classList.add('drop-over')
  })
}
addEventListener('dragleave', (event) => {
  if (!event.relatedTarget) drop.classList.remove('drop-over')
})
addEventListener('drop', async (event) => {
  event.preventDefault()
  drop.classList.remove('drop-over')
  // The entries have to be taken now: the browser empties the list when this handler first waits.
  const entries = [...event.dataTransfer.items].map((item) => item.webkitGetAsEntry()).filter(Boolean)
  const loose = [...event.dataTransfer.files]
  run(entries.length > 0 ? (await Promise.all(entries.map(filesOf))).flat() : loose)
})

async function start() {
  const [{ loadPyodide }, library] = await Promise.all([import('./pyodide/pyodide.mjs'), fetch('python.zip')])
  if (!library.ok) throw new Error(`python.zip: ${library.status}`)
  return createEngine(loadPyodide, new Uint8Array(await library.arrayBuffer()))
}

async function runSample() {
  const samples = await (await fetch('ornekler.json')).json()
  run(Object.entries(samples).map(([name, text]) => new File([text], name)))
}

async function run(chosen) {
  const files = chosen.filter((file) => /\.(xml|zip)$/i.test(file.name))
  const skipped = chosen.length - files.length
  result.replaceChildren()
  if (files.length === 0) return say('Burada XML ya da ZIP dosyası yok.')
  if (files.reduce((sum, file) => sum + file.size, 0) > MAX_TOTAL) {
    return say('Bir seferde en çok 300 MB denetlenebilir. Dosyaları bölerek dene.')
  }

  say('Denetim aracı hazırlanıyor, ilk açılışta yaklaşık 6 MB iner…')
  try {
    const { check } = await engine
    say('Denetleniyor…')
    const contents = await Promise.all(
      files.map(async (file) => ({
        name: file.path ?? file.name,
        bytes: new Uint8Array(await file.arrayBuffer()),
      })),
    )
    show(check(contents))
    say(skipped > 0 ? `${skipped} dosya XML ya da ZIP olmadığı için atlandı.` : '')
  } catch (error) {
    console.error(error)
    say('Denetim tamamlanamadı. Sayfayı yenileyip yeniden dene.')
  }
}

function say(text) {
  status.textContent = text
}

/** Every file under a dropped file or folder, with its path in `path`. */
async function filesOf(entry) {
  if (entry.isFile) {
    const file = await new Promise((resolve, reject) => entry.file(resolve, reject))
    return [Object.assign(file, { path: entry.fullPath })]
  }
  const reader = entry.createReader()
  const children = []
  for (;;) {
    // A folder is handed over in parts; an empty one means it is finished.
    const part = await new Promise((resolve, reject) => reader.readEntries(resolve, reject))
    if (part.length === 0) break
    children.push(...part)
  }
  return (await Promise.all(children.map(filesOf))).flat()
}

function show({ ozet, cumle, okunamayan, bulgular, kdv, csv }) {
  const heading = element('h2', ozet.fatura === 0 ? 'Denetlenecek fatura bulunamadı.' : cumle)
  heading.tabIndex = -1
  const summary = element('div', heading)
  summary.className = 'summary'
  result.replaceChildren(summary)

  if (bulgular.length > 0) {
    const download = element('button', "Excel'de aç (.csv)")
    download.addEventListener('click', () => save(csv))
    summary.append(download)
    const slips = element('div', ...byInvoice(bulgular).map(slip))
    slips.className = 'slips'
    result.append(slips)
  } else if (ozet.fatura > 0 && okunamayan.length === 0) {
    result.append(element('p', 'Tutarlar birbirini tutuyor, kimlik numaraları geçerli, tekrar eden fatura yok.'))
  }
  if (okunamayan.length > 0) result.append(unreadable(okunamayan))
  if (kdv.length > 0) result.append(vatTable(kdv))
  heading.focus({ preventScroll: true })
}

function byInvoice(findings) {
  return [...Map.groupBy(findings, ({ dosya, fatura_no }) => JSON.stringify([dosya, fatura_no])).values()]
}

function slip(findings) {
  const { dosya, fatura_no } = findings[0]
  const head = element('div', element('h3', fatura_no || 'Numarasız fatura'), element('span', dosya))
  head.className = 'slip-head'
  const rows = findings.map(({ kural, aciklama }) => {
    const row = element('div', element('dt', RULE_NAMES[kural] ?? kural), element('dd', ...corrected(aciklama)))
    row.className = 'finding'
    return row
  })
  const article = element('article', head, element('dl', ...rows))
  article.className = findings.some(({ onem }) => onem === 'HATA') ? 'slip' : 'slip slip-warning'
  return article
}

/** Strikes out the wrong amount, the way it would be corrected on paper. */
function corrected(message) {
  const match = /^(.*?)(\S+)( olmalı, )(\S+)( yazılmış)$/.exec(message)
  if (!match) return [message]
  const wrong = element('s', match[4])
  wrong.className = 'wrong'
  return [match[1], element('strong', match[2]), match[3], wrong, match[5]]
}

function unreadable(files) {
  const list = element('ul', ...files.map((text) => element('li', text)))
  const box = element('div', list)
  box.className = 'slip slip-plain'
  const section = element('section', element('h2', 'Okunamayan dosyalar'), box)
  section.className = 'after slips'
  return section
}

function vatTable(rows) {
  const money = new Intl.NumberFormat('tr', { minimumFractionDigits: 2 })
  const month = new Intl.DateTimeFormat('tr', { month: 'long', year: 'numeric', timeZone: 'UTC' })
  const head = element('tr', ...['Ay', 'Oran', 'Matrah (TL)', 'KDV (TL)'].map((text) => element('th', text)))
  const body = rows.map(({ ay, oran, matrah, vergi }) =>
    element(
      'tr',
      element('td', month.format(new Date(`${ay}-01`))),
      element('td', `%${oran}`),
      // Given as text, the amounts are formatted digit by digit and never become a float.
      element('td', money.format(matrah)),
      element('td', money.format(vergi)),
    ),
  )
  const table = element('div', element('table', element('thead', head), element('tbody', ...body)))
  table.className = 'table'
  const note = element('p', 'Beyanname değildir: tevkifatı ve istisnaları ayırmaz.')
  const section = element('section', element('h2', 'Aylık KDV toplamı'), note, table)
  section.className = 'after'
  return section
}

function save(bytes) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([bytes], { type: 'text/csv' }))
  link.download = 'bulgular.csv'
  link.click()
  URL.revokeObjectURL(link.href)
}

/** Text goes in as text: names and numbers come from the invoice and must not be read as HTML. */
function element(tag, ...children) {
  const node = document.createElement(tag)
  node.append(...children)
  return node
}
