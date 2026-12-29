// pwa/sw.js — o service worker (M3, extra do Filipe): a aplicação abre mesmo sem rede.
//
// Guarda no browser só a aplicação (HTML, JS, CSS e ícones), que é igual para toda a gente.
// Os dados NUNCA: /api/ passa sempre direto à rede. Num computador partilhado, as encomendas de
// uma pessoa não podem ficar guardadas para a seguinte, e um stock antigo levava a erros.
//
// O build (pwa/plugin.ts) escreve no topo deste ficheiro as constantes VERSION e ASSETS.
/* global VERSION, ASSETS */

const CACHE = `drivenow-${VERSION}`
const SHELL = '/index.html'

// Instalar: descarrega a aplicação toda, também os ecrãs que ainda não se abriram.
self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll([SHELL, ...ASSETS])))
})

// Ativar uma versão nova: apaga as caches das anteriores e fica já a servir a página aberta.
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (/^\/(api|admin|static)\//.test(url.pathname)) return // dados e admin: sempre a rede

  if (request.mode === 'navigate') {
    // Abrir ou recarregar um ecrã: a rede primeiro (um deploy novo chega logo); sem rede, o
    // index.html guardado, e o Vue Router mostra o ecrã do URL.
    event.respondWith(fetch(request).catch(() => caches.match(SHELL)))
    return
  }
  // JS, CSS e ícones: o nome tem um hash do conteúdo, por isso o guardado nunca está desatualizado.
  event.respondWith(caches.match(request).then((hit) => hit ?? fetch(request)))
})
