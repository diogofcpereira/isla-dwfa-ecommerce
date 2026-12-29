// e2e/offline.spec.ts — M3 (extra): a aplicação instalável, num Chromium a sério.
// Sem rede abre na mesma; os dados da API nunca ficam guardados; e a sessão volta com a rede.
import { expect, test } from '@playwright/test'

import { signIn, watchErrors } from './helpers'

test('sem rede a aplicação abre, e nada da API fica guardado no browser', async ({
  page,
  context,
}) => {
  const errors = watchErrors(page)
  await page.goto('/orders')
  await signIn(page, 'ana')
  await expect(page.getByRole('heading', { name: 'As minhas encomendas' })).toBeVisible()
  await page.evaluate(() => navigator.serviceWorker.ready) // a aplicação ficou descarregada

  const manifest = await page.request.get('/manifest.webmanifest')
  expect(manifest.headers()['content-type']).toContain('application/manifest+json')
  expect((await manifest.json()).display).toBe('standalone')

  const saved = await page.evaluate(async () => {
    const urls: string[] = []
    for (const name of await caches.keys()) {
      for (const request of await (await caches.open(name)).keys()) urls.push(request.url)
    }
    return urls
  })
  expect(saved.some((url) => url.includes('/assets/'))).toBe(true)
  expect(saved.filter((url) => url.includes('/api/'))).toEqual([])

  await context.setOffline(true)
  await page.reload() // sem o service worker, isto era a página de erro do browser
  await expect(page.getByText('Sem ligação à internet.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'DriveNow' })).toBeVisible()

  await context.setOffline(false) // a sessão volta sozinha, no ecrã onde estava
  await expect(page.getByRole('heading', { name: 'As minhas encomendas' })).toBeVisible()
  await expect(page.getByText('Sem ligação à internet.')).toBeHidden()
  expect(errors).toEqual([])
})
