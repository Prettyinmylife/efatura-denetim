/**
 * Runs the same Python package as the command line, inside the browser. The files live in Pyodide's in-memory
 * file system only while they are checked.
 */
export async function createEngine(loadPyodide, library, options) {
  const python = await loadPyodide(options)
  python.unpackArchive(library, 'zip', { extractDir: '/app' })
  python.runPython('import sys; sys.path.insert(0, "/app")')
  const bridge = python.pyimport('bridge')

  return {
    /** @param {{ name: string, bytes: Uint8Array }[]} files */
    check(files) {
      bridge.clear()
      try {
        for (const { name, bytes } of files) {
          const path = freePath(python.FS, name)
          python.FS.mkdirTree(path.slice(0, path.lastIndexOf('/')))
          python.FS.writeFile(path, bytes)
        }
        const report = JSON.parse(bridge.check())
        return { ...report, csv: python.FS.readFile(bridge.CSV) }
      } finally {
        bridge.clear()
      }
    },
  }
}

/** Two files dropped from different folders may have the same name; neither may replace the other. */
function freePath(fs, name) {
  const parts = name.split(/[/\\]/).filter((part) => part && part !== '.' && part !== '..')
  const path = `/faturalar/${parts.join('/') || 'fatura.xml'}`
  const dot = path.lastIndexOf('.')
  let free = path
  for (let copy = 2; fs.analyzePath(free).exists; copy++) free = `${path.slice(0, dot)} (${copy})${path.slice(dot)}`
  return free
}
