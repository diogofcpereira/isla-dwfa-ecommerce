// src/views/__tests__/NewOrderView.spec.ts — um formulário com erros: cada erro ao lado da
// linha e do campo certos; e o sucesso leva para as encomendas.
// M3: a viatura escolhe-se no CarPicker (pesquisa remota); ?car= pede só essa viatura.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  json,
  loginAs,
  page,
  problem400,
  requestAt,
  stubFetch,
  testOrder,
  testRouter,
} from '@/test/helpers'
import type { Car } from '@/types'
import NewOrderView from '@/views/NewOrderView.vue'

const car = (id: number, model: string): Car => ({
  id,
  brand: 1,
  brand_name: 'Volkswagen',
  code: `DN-000${id}`,
  model,
  version: '',
  year: 2025,
  fuel: 'petrol',
  fuel_display: 'Gasolina',
  price: '20000.00',
  stock: 3,
  is_active: true,
  created_at: '2026-11-20T10:00:00Z',
})

async function mountForm(url = '/orders/new') {
  loginAs('ana')
  const router = testRouter([{ path: '/orders/new', name: 'new-order', component: NewOrderView }])
  await router.push(url)
  const wrapper = mount(NewOrderView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

/** Escreve no campo da linha `n`, espera a pausa de 300 ms e carrega na primeira opção. */
async function pick(wrapper: VueWrapper, n: number, text: string) {
  await wrapper.find(`input[name="car-${n}"]`).setValue(text)
  await vi.advanceTimersByTimeAsync(300)
  await flushPromises()
  await wrapper.findAll('fieldset')[n]!.find('[role="option"]').trigger('click')
}

const addLine = (wrapper: VueWrapper) =>
  wrapper
    .findAll('button')
    .find((b) => b.text().includes('Adicionar linha'))!
    .trigger('click')

describe('NewOrderView', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('um 400 mostra cada erro na linha e no campo certos', async () => {
    const fetch = stubFetch(
      json(car(1, 'Golf')), // GET /cars/1/ (vem do ?car=1)
      json(page([car(2, 'Polo')])), // GET /cars/?search=polo
      problem400({ items: { '1': { quantity: ['Só há 3 em stock.'] } } }),
    )
    const { wrapper } = await mountForm('/orders/new?car=1') // a linha 1 já vem com o Golf
    expect(new URL(requestAt(fetch, 0).url).pathname).toBe('/api/v1/cars/1/')
    expect((wrapper.find('input[name="car-0"]').element as HTMLInputElement).value).toBe(
      'Volkswagen Golf',
    )

    await addLine(wrapper)
    await pick(wrapper, 1, 'polo')
    await wrapper.find('input[name="quantity-1"]').setValue(9)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(await requestAt(fetch, 2).json()).toEqual({
      items: [
        { car: 1, quantity: 1 },
        { car: 2, quantity: 9 },
      ],
    })
    const lines = wrapper.findAll('fieldset')
    expect(lines[0]!.find('.field-error').exists()).toBe(false)
    expect(lines[1]!.find('.field-error').text()).toBe('Só há 3 em stock.')
    expect(wrapper.find('input[name="quantity-1"]').attributes('aria-invalid')).toBe('true')
  })

  it('um erro da lista inteira (viatura repetida) aparece por cima do botão', async () => {
    stubFetch(
      json(car(1, 'Golf')),
      json(page([car(1, 'Golf')])),
      problem400({ items: ['A mesma viatura aparece em duas linhas: junta-as.'] }),
    )
    const { wrapper } = await mountForm('/orders/new?car=1')

    await addLine(wrapper)
    await pick(wrapper, 1, 'golf')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toBe(
      'A mesma viatura aparece em duas linhas: junta-as.',
    )
  })

  it('escrever sem escolher não vai à API: o erro aparece na linha', async () => {
    const fetch = stubFetch()
    const { wrapper } = await mountForm()

    await wrapper.find('form').trigger('submit')

    expect(fetch).not.toHaveBeenCalled()
    expect(wrapper.find('fieldset .field-error').text()).toBe('Escolhe uma viatura da lista.')
  })

  it('um 409 (alguém comprou a última unidade) mostra a mensagem e não perde o formulário', async () => {
    const detail = 'Só há 0 em stock de Volkswagen Golf.'
    stubFetch(json(car(1, 'Golf')), json({ title: 'Conflict', status: 409, detail }, 409))
    const { wrapper, router } = await mountForm('/orders/new?car=1')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toBe(detail)
    expect((wrapper.find('input[name="car-0"]').element as HTMLInputElement).value).toBe(
      'Volkswagen Golf',
    )
    expect(router.currentRoute.value.name).toBe('new-order')
  })

  it('com sucesso vai para /orders com a encomenda nova', async () => {
    const created = testOrder({
      id: 31,
      status: 'pending',
      items: [{ id: 50, car: 1, car_name: 'Volkswagen Golf', quantity: 1, unit_price: '20000.00' }],
      total: '20000.00',
    })
    stubFetch(json(car(1, 'Golf')), json(created, 201))
    const { wrapper, router } = await mountForm('/orders/new?car=1')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('orders')
    expect(router.currentRoute.value.query).toEqual({ status: 'pending', created: '31' })
  })
})
