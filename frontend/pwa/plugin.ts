// pwa/plugin.ts — no `vite build`, escreve dist/sw.js com a lista dos ficheiros do build.
// A lista tem de vir do build: os nomes levam um hash que muda a cada versão. A VERSION é um hash
// da lista: muda quando a aplicação muda, e é isso que faz o browser instalar o sw.js novo.
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import type { Plugin } from 'vite'

const PUBLIC = ['/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png']

export function serviceWorker(): Plugin {
  return {
    name: 'drivenow-service-worker',
    apply: 'build', // em desenvolvimento não há service worker: só atrapalhava o Vite
    generateBundle(_options, bundle) {
      const built = Object.keys(bundle)
        .filter((file) => file.startsWith('assets/'))
        .map((file) => `/${file}`)
      const assets = [...built.sort(), ...PUBLIC]
      const version = createHash('sha256').update(assets.join()).digest('hex').slice(0, 10)
      const code = readFileSync(fileURLToPath(new URL('./sw.js', import.meta.url)), 'utf8')
      this.emitFile({
        type: 'asset',
        fileName: 'sw.js',
        source: `const VERSION = '${version}'\nconst ASSETS = ${JSON.stringify(assets)}\n${code}`,
      })
    },
  }
}
