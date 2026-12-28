// src/views/__tests__/NewDeliveryView.spec.ts — agendar (gestor): erros ao lado dos campos.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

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
import NewDeliveryView from '@/views/NewDeliveryView.vue'

const paid = testOrder({ status: 'paid' })

async function mountForm(url = '/deliveries/new') {
  loginAs('gestor', ['gestores'])
  const router = testRouter([
    { path: '/deliveries/new', name: 'new-delivery', component: NewDeliveryView },
  ])
  await router.push(url)
  const wrapper = mount(NewDeliveryView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

describe('NewDeliveryView', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('um 400 mostra cada erro ao lado do seu campo', async () => {
    const fetch = stubFetch(
      json(page([paid])),
      problem400({
        scheduled_for: ['A data da entrega tem de ser no futuro.'],
        address: ['Este campo não pode ser em branco.'],
      }),
    )
    const { wrapper } = await mountForm()

    const query = new URL(requestAt(fetch, 0).url).searchParams
    expect(query.get('status')).toBe('paid')
    expect(query.get('has_delivery')).toBe('false') // M3: só as que faltam agendar
    await wrapper.find('select[name="order"]').setValue(12)
    await wrapper.find('input[name="scheduled_for"]').setValue('2020-01-01T10:00')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    const body = await requestAt(fetch, 1).json()
    expect(body.order).toBe(12)
    expect(body.scheduled_for).toBe(new Date('2020-01-01T10:00').toISOString())
    expect(wrapper.find('#scheduled-error').text()).toBe('A data da entrega tem de ser no futuro.')
    expect(wrapper.find('#address-error').text()).toBe('Este campo não pode ser em branco.')
    expect(wrapper.find('#order-error').exists()).toBe(false)
  })

  it('com sucesso vai para a entrega dessa encomenda', async () => {
    stubFetch(json(page([paid])), json({ id: 9 }, 201))
    const { wrapper, router } = await mountForm()

    await wrapper.find('select[name="order"]').setValue(12)
    await wrapper.find('input[name="scheduled_for"]').setValue('2026-12-01T10:00')
    await wrapper.find('input[name="address"]').setValue('Rua das Flores, 10, Porto')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('deliveries')
    expect(router.currentRoute.value.query).toEqual({ order: '12' })
  })

  it('?order=40 vem escolhida, mesmo que não esteja entre as 20 mais antigas', async () => {
    const fetch = stubFetch(json(page([paid], 35)), json({ ...paid, id: 40 }))
    const { wrapper } = await mountForm('/deliveries/new?order=40')

    expect(new URL(requestAt(fetch, 1).url).pathname).toBe('/api/v1/orders/40/')
    expect((wrapper.find('select[name="order"]').element as HTMLSelectElement).value).toBe('40')
  })

  it('um 403 (já não é gestor) aparece no formulário e o que se escreveu fica', async () => {
    const detail = 'Não tens permissão para fazer isto.'
    stubFetch(json(page([paid])), json({ title: 'Forbidden', status: 403, detail }, 403))
    const { wrapper, router } = await mountForm()

    await wrapper.find('input[name="address"]').setValue('Rua das Flores, 10, Porto')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toBe(detail)
    const address = wrapper.find('input[name="address"]').element as HTMLInputElement
    expect(address.value).toBe('Rua das Flores, 10, Porto')
    expect(router.currentRoute.value.name).toBe('new-delivery')
  })
})
