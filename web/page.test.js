import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { before, test } from 'node:test'
import { loadPyodide } from 'pyodide'
import { createEngine } from './engine.js'
import { RULE_NAMES } from './names.js'

const read = (path) => readFile(new URL(path, import.meta.url))
let engine, samples

before(async () => {
  engine = await createEngine(loadPyodide, new Uint8Array(await read('../site/python.zip')))
  samples = Object.entries(JSON.parse(await read('../site/ornekler.json'))).map(([name, text]) => ({
    name,
    bytes: new TextEncoder().encode(text),
  }))
})

test('finds in the samples what the command line finds', () => {
  const { ozet, bulgular, kdv, cumle } = engine.check(samples)
  assert.deepEqual(ozet, { fatura: 4, hata: 4, uyari: 0 })
  assert.deepEqual(
    bulgular.map(({ dosya, kural }) => [dosya, kural]),
    [
      ['yanlis-tutar.xml', 'SATIR_TUTARI'],
      ['yanlis-tutar.xml', 'ODENECEK_TUTAR'],
      ['yanlis-vkn.xml', 'KIMLIK_NO'],
      ['kopya.xml', 'MUKERRER'],
    ],
  )
  assert.deepEqual(kdv, [{ ay: '2026-03', oran: '20', matrah: '1590.00', vergi: '318.00' }])
  assert.equal(cumle, '4 fatura okundu, 3 tanesinde 4 hata var.')
})

test('gives the findings as a CSV that Excel opens', () => {
  const text = new TextDecoder('utf-8', { ignoreBOM: true }).decode(engine.check(samples).csv)
  assert.ok(text.startsWith('\ufeffdosya;fatura_no;onem;kural;aciklama\r\n'))
  assert.equal(text.trim().split('\r\n').length, 5)
})

test('forgets the files of the previous check', () => {
  const correct = samples.filter(({ name }) => name === 'dogru.xml')
  assert.equal(engine.check(correct).cumle, '1 fatura okundu, sorun bulunmadı.')
  assert.equal(engine.check([]).ozet.fatura, 0)
})

test('keeps files of the same name apart, and paths inside the folder', () => {
  const [{ bytes }] = samples
  const { ozet, bulgular } = engine.check([
    { name: '/mart/a.xml', bytes },
    { name: 'mart/a.xml', bytes },
    { name: '../../a.xml', bytes },
  ])
  assert.equal(ozet.fatura, 3)
  assert.deepEqual(bulgular.map(({ kural }) => kural), ['MUKERRER', 'MUKERRER'])
})

test('reports a file it cannot read', () => {
  const { okunamayan, ozet } = engine.check([{ name: 'bozuk.xml', bytes: new TextEncoder().encode('<Invoice>') }])
  assert.equal(ozet.fatura, 0)
  assert.match(okunamayan[0], /^bozuk\.xml: XML okunamadı/)
})

test('has a name for every rule', async () => {
  const rules = (await read('../README.md')).toString().split('## Neleri denetler')[1].split('\n## ')[0]
  const codes = [...rules.matchAll(/`([A-Z_]+)`/g)].map(([, code]) => code)
  assert.deepEqual(Object.keys(RULE_NAMES).sort(), codes.sort())
})

test('may not connect to any other address', async () => {
  const html = (await read('index.html')).toString()
  const policy = /Content-Security-Policy"\s+content="([^"]+)"/.exec(html)[1]
  assert.match(policy, /default-src 'none'/)
  assert.doesNotMatch(policy, /https?:|\*|data:|blob:|'unsafe-(inline|eval)'/)
})
