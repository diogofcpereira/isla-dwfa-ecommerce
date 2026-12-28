// src/views/__tests__/TestDrivesView.spec.ts — marcar com erros no campo, pesquisar e confirmar.
// M3: horário ocupado com 409, todas as ações do gestor (e as recusas) e a API em baixo.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { json, loginAs, page, problem400, requestAt, stubFetch, testRouter } from '@/test/helpers'
import type { Car, TestDrive } from '@/types'
import TestDrivesView from '@/views/TestDrivesView.vue'

const golf: Car = {
  id: 1,
  brand: 1,
  brand_name: 'Volkswagen',
  code: 'DN-0001',
  model: 'Golf',
  version: '1.5 eTSI Life',
  year: 2025,
  fuel: 'petrol',
  fuel_display: 'Gasolina',
  price: '32500.00',
  stock: 10,
  is_active: true,
  created_at: '2026-11-20T10:00:00Z',
}
const requested: TestDrive = {
  id: 4,
  car: 1,
  car_name: 'Volkswagen Golf 1.5 eTSI Life',
  customer: 1,
  scheduled_for: '2026-11-28T10:00:00Z',
  status: 'requested',
  status_display: 'Pedido',
  notes: '',
  created_at: '2026-11-20T10:00:00Z',
}

async function mountAs(groups: string[], url: string, ...responses: Response[]) {
  loginAs(groups.length ? 'gestor' : 'ana', groups)
  const fetch = stubFetch(...responses)
  const router = testRouter([
    { path: '/test-drives', name: 'test-drives', component: TestDrivesView },
  ])
  await router.push(url)
  const wrapper = mount(TestDrivesView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, fetch, router }
}

const urlOf = (fetch: ReturnType<typeof stubFetch>, n: number) => new URL(requestAt(fetch, n).url)

const button = (wrapper: VueWrapper, text: string) =>
  wrapper.findAll('button').find((b) => b.text() === text)!

/** Preenche o formulário de marcação (o Golf, 28/11 às 15:00) e envia-o. */
async function book(wrapper: VueWrapper) {
  await wrapper.find('input[name="car"]').trigger('focus') // abre a lista de viaturas
  await flushPromises()
  await wrapper.find('[role="option"]').trigger('click')
  await wrapper.find('input[name="day"]').setValue('2026-11-28')
  await wrapper.find('select[name="hour"]').setValue(15)
  await wrapper.find('input[name="notes"]').setValue('Levo o meu irmão.')
  await wrapper.find('form.card').trigger('submit')
  await flushPromises()
}

const problem = (status: number, detail: string) => json({ title: '', status, detail }, status)

describe('TestDrivesView', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('o cliente marca dia + hora certa; um horário ocupado (400) mostra o erro no campo', async () => {
    const { wrapper, fetch } = await mountAs(
      [],
      '/test-drives',
      json(page([])), // a lista
      json(page([golf])), // as viaturas, só quando se abre o seletor
      problem400({ scheduled_for: ['Este horário já está marcado para esta viatura.'] }),
    )
    await book(wrapper)

    expect(await requestAt(fetch, 2).json()).toEqual({
      car: 1,
      scheduled_for: new Date('2026-11-28T15:00').toISOString(),
      notes: 'Levo o meu irmão.',
    })
    expect(wrapper.find('#scheduled-error').text()).toBe(
      'Este horário já está marcado para esta viatura.',
    )
  })

  it('409: outro cliente ficou com o horário agora; o erro vai para a hora e nada se perde', async () => {
    const detail = 'Este horário acabou de ser marcado por outro cliente.'
    const { wrapper, fetch } = await mountAs(
      [],
      '/test-drives',
      json(page([])),
      json(page([golf])),
      problem(409, detail),
      json({ ...requested, scheduled_for: '2026-11-28T16:00:00Z' }, 201),
      json(page([requested])),
    )
    await book(wrapper)

    expect(wrapper.find('#scheduled-error').text()).toBe(detail)
    expect(wrapper.find('input[name="day"]').attributes('aria-invalid')).toBe('true')
    const notes = wrapper.find('input[name="notes"]').element as HTMLInputElement
    expect(notes.value).toBe('Levo o meu irmão.')

    // Basta mudar a hora e voltar a enviar.
    await wrapper.find('select[name="hour"]').setValue(16)
    await wrapper.find('form.card').trigger('submit')
    await flushPromises()
    expect((await requestAt(fetch, 3).json()).car).toBe(1)
    expect(wrapper.find('#scheduled-error').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').text()).toContain('Pedido enviado')
  })

  it('a pesquisa do URL vai para a API (?search=) e pesquisar volta à página 1', async () => {
    const { wrapper, fetch, router } = await mountAs(
      ['gestores'],
      '/test-drives?search=golf&page=2',
      json(page([requested], 25)),
      json(page([])),
    )

    expect(urlOf(fetch, 0).searchParams.get('search')).toBe('golf')
    expect(urlOf(fetch, 0).searchParams.get('page')).toBe('2')
    expect(wrapper.find('form.card').exists()).toBe(false) // o gestor não marca

    await wrapper.find('input[name="search"]').setValue('ana')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ search: 'ana' })
    expect(urlOf(fetch, 1).searchParams.get('search')).toBe('ana')
  })

  it('o gestor confirma um pedido: POST /confirm/ e o estado muda na linha', async () => {
    const { wrapper, fetch } = await mountAs(
      ['gestores'],
      '/test-drives',
      json(page([requested])),
      json({ ...requested, status: 'confirmed', status_display: 'Confirmado' }),
    )

    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Confirmar')!
      .trigger('click')
    await flushPromises()

    expect(urlOf(fetch, 1).pathname).toBe('/api/v1/test-drives/4/confirm/')
    expect(wrapper.text()).toContain('Confirmado')
    expect(wrapper.findAll('button').some((b) => b.text() === 'Confirmar')).toBe(false)
  })

  it('o gestor recusa um pedido: POST /decline/ e a linha fica sem ações', async () => {
    const { wrapper, fetch } = await mountAs(
      ['gestores'],
      '/test-drives',
      json(page([requested])),
      json({ ...requested, status: 'declined', status_display: 'Recusado' }),
    )

    await button(wrapper, 'Recusar').trigger('click')
    await flushPromises()

    expect(urlOf(fetch, 1).pathname).toBe('/api/v1/test-drives/4/decline/')
    expect(wrapper.find('article').text()).toContain('Recusado')
    expect(wrapper.find('article').findAll('button')).toHaveLength(0)
  })

  it('confirmar um pedido que o cliente cancelou (409): a mensagem e o estado verdadeiro', async () => {
    const detail = "O test drive está 'Cancelado' e já não pode mudar assim."
    const { wrapper } = await mountAs(
      ['gestores'],
      '/test-drives',
      json(page([requested])),
      problem(409, detail),
      json(page([{ ...requested, status: 'cancelled', status_display: 'Cancelado' }])),
    )

    await button(wrapper, 'Confirmar').trigger('click')
    await flushPromises()

    expect(wrapper.find('article [role="alert"]').text()).toBe(detail)
    expect(button(wrapper, 'Confirmar')).toBeUndefined() // a lista atualizou-se
  })

  it('um 403 numa ação do gestor aparece na linha, e o pedido continua por decidir', async () => {
    const detail = 'Não tens permissão para fazer isto.'
    const { wrapper } = await mountAs(
      ['gestores'],
      '/test-drives',
      json(page([requested])),
      problem(403, detail),
    )

    await button(wrapper, 'Confirmar').trigger('click')
    await flushPromises()

    expect(wrapper.find('article [role="alert"]').text()).toBe(detail)
    expect(button(wrapper, 'Confirmar').attributes('disabled')).toBeUndefined()
  })

  it('com a API em baixo mostra o erro, e "Tentar de novo" repete com os mesmos filtros', async () => {
    const { wrapper, fetch } = await mountAs(
      ['gestores'],
      '/test-drives?status=requested',
      new Response('', { status: 502 }),
      json(page([requested])),
    )

    expect(wrapper.find('[role="alert"]').text()).toContain('A API não está a responder')
    await button(wrapper, 'Tentar de novo').trigger('click')
    await flushPromises()

    expect(urlOf(fetch, 1).searchParams.get('status')).toBe('requested')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.find('article').text()).toContain('Volkswagen Golf')
  })
})
