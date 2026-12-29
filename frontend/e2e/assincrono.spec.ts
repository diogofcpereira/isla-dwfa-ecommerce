// e2e/assincrono.spec.ts — M3 (extra): o que passa pelo worker, visto por quem usa a aplicação.
// Os testes do backend correm as tarefas no próprio processo (modo eager); estes são os únicos
// que provam que o Redis, o worker e a SPA se entendem: se o worker não arrancar, falham.
import { readFile } from 'node:fs/promises'

import { expect, test, type Page } from '@playwright/test'

import { signIn, watchErrors } from './helpers'

/** A Ana encomenda uma viatura pelo seletor; devolve o cartão da encomenda nova. */
async function orderACar(page: Page, search: string, name: RegExp) {
  await page.goto('/orders/new')
  await signIn(page, 'ana')
  await page.getByRole('combobox', { name: 'Viatura' }).fill(search)
  await page.getByRole('option', { name }).click()
  await page.getByRole('button', { name: 'Criar encomenda' }).click()
  await expect(page).toHaveURL(/created=\d+$/)
  const id = new URL(page.url()).searchParams.get('created') ?? ''
  return { id, card: page.locator('article.order', { hasText: new RegExp(`#${id}(?!\\d)`) }) }
}

test('pagar põe o recibo na fila e o ecrã mostra quando o worker o enviou', async ({ page }) => {
  const errors = watchErrors(page)
  const { card } = await orderACar(page, 'clio', /Renault Clio/)
  await expect(card).toContainText('Paga até') // o prazo de 48 horas

  await card.getByLabel('Pagamento').selectOption({ label: 'Cartão' })
  await card.getByRole('button', { name: 'Pagar', exact: true }).click()
  await expect(card).toContainText('Recibo enviado por email em', { timeout: 15_000 })
  expect(errors).toEqual([])
})

test('exportar descarrega um CSV só com as encomendas de quem o pediu', async ({ page }) => {
  const errors = watchErrors(page)
  await page.goto('/orders?status=paid')
  await signIn(page, 'ana')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Exportar para CSV' }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/^encomendas-\d{4}-\d{2}-\d{2}\.csv$/)

  const [header, ...rows] = (await readFile(await file.path(), 'utf8')).trim().split('\r\n')
  expect(header).toContain('Encomenda;Data;Cliente;Estado')
  expect(rows.length).toBeGreaterThan(0)
  for (const row of rows) expect(row.split(';').slice(2, 4)).toEqual(['ana', 'Paga'])
  await expect(page.getByText('Ficheiro descarregado.')).toBeVisible()
  expect(errors).toEqual([]) // a CSP deixa guardar um ficheiro criado na página
})

test('cancelar devolve a viatura ao stock e a encomenda fica no histórico', async ({ page }) => {
  const stock = async () => {
    const r = await page.request.get('/api/v1/cars/?search=corolla')
    return (await r.json()).results[0].stock as number
  }
  const before = await stock()
  const { card } = await orderACar(page, 'corolla', /Toyota Corolla/)
  expect(await stock()).toBe(before - 1)

  await card.getByRole('button', { name: 'Cancelar encomenda' }).click()
  await card.getByRole('button', { name: 'Sim, cancelar' }).click()
  await expect(card).toContainText('Cancelada')
  expect(await stock()).toBe(before)
})
