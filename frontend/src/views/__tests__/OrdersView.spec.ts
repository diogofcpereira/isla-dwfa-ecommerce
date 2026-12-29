// src/views/__tests__/OrdersView.spec.ts — pagar envia o método; um 409 mostra a mensagem da API.
// M3: depois de pagar, o ecrã pergunta à API até o worker enviar o recibo.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { json, loginAs, page, requestAt, stubFetch, testOrder, testRouter } from '@/test/helpers'
import type { Order } from '@/types'
import OrdersView from '@/views/OrdersView.vue'

const pending = testOrder({
  id: 28,
  status: 'pending',
  items: [{ id: 39, car: 3, car_name: 'Volkswagen Polo', quantity: 1, unit_price: '24900.00' }],
  total: '24900.00',
})

async function mountOrders(url = '/orders') {
  loginAs('ana')
  const router = testRouter([{ path: '/orders', name: 'orders', component: OrdersView }])
  await router.push(url)
  const wrapper = mount(OrdersView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

const button = (wrapper: Awaited<ReturnType<typeof mountOrders>>, text: string) =>
  wrapper.findAll('button').find((b) => b.text() === text)!

describe('OrdersView', () => {
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('o filtro de estado do URL vai para o pedido; pagar envia o método escolhido', async () => {
    const fetch = stubFetch(json(page([pending])), json({ ...pending, status: 'paid' }))
    const wrapper = await mountOrders('/orders?status=pending')

    expect(new URL(requestAt(fetch, 0).url).searchParams.get('status')).toBe('pending')
    const pay = wrapper.findAll('button').find((b) => b.text() === 'Pagar')!
    expect(pay.attributes('disabled')).toBeDefined() // sem método escolhido não paga

    await wrapper.find('select[name="method-28"]').setValue('mbway')
    await pay.trigger('click')
    await flushPromises()

    const post = requestAt(fetch, 1)
    expect(new URL(post.url).pathname).toBe('/api/v1/orders/28/pay/')
    expect(await post.json()).toEqual({ method: 'mbway' })
    expect(wrapper.text()).toContain('Paga')
    expect(wrapper.find('[role="status"]').text()).toContain('Encomenda #28 paga')
  })

  it('um 409 (já paga noutra janela) mostra a mensagem da API na linha', async () => {
    stubFetch(
      json(page([pending])),
      json(
        {
          type: 'about:blank',
          title: 'Conflict',
          status: 409,
          detail: "A encomenda está 'Paga' e não pode ser paga.",
        },
        409,
      ),
    )
    const wrapper = await mountOrders()

    await wrapper.find('select[name="method-28"]').setValue('card')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === 'Pagar')!
      .trigger('click')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toBe(
      "A encomenda está 'Paga' e não pode ser paga.",
    )
  })

  it('depois de pagar pergunta pelo recibo até ele sair, e depois pára', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    const paid: Order = { ...pending, status: 'paid' }
    const fetch = stubFetch(
      json(page([pending])),
      json(paid),
      json(paid), // 1.ª pergunta: o worker ainda não enviou
      json({ ...paid, receipt_sent_at: '2026-12-28T10:32:00Z' }), // 2.ª: já saiu
    )
    const wrapper = await mountOrders()
    await wrapper.find('select[name="method-28"]').setValue('mbway')
    await button(wrapper, 'Pagar').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('A enviar o recibo por email…')

    await vi.advanceTimersByTimeAsync(1500)
    await vi.advanceTimersByTimeAsync(1500)
    await flushPromises()

    expect(new URL(requestAt(fetch, 3).url).pathname).toBe('/api/v1/orders/28/')
    expect(wrapper.text()).toContain('Recibo enviado por email em 28/12/26')
    await vi.advanceTimersByTimeAsync(10_000)
    expect(fetch).toHaveBeenCalledTimes(4) // já não pergunta mais
  })

  it('um recibo por enviar pede-se outra vez; o 409 da API aparece na linha', async () => {
    const fetch = stubFetch(
      json(page([{ ...pending, status: 'paid' }])),
      json(
        { title: 'Conflict', status: 409, detail: 'O recibo desta encomenda já foi enviado.' },
        409,
      ),
    )
    const wrapper = await mountOrders()

    expect(wrapper.text()).toContain('O recibo ainda não saiu.')
    await button(wrapper, 'Enviar recibo').trigger('click')
    await flushPromises()

    expect(new URL(requestAt(fetch, 1).url).pathname).toBe('/api/v1/orders/28/receipt/')
    expect(wrapper.find('[role="alert"]').text()).toBe('O recibo desta encomenda já foi enviado.')
  })

  it('cancelar pede confirmação; a encomenda fica na lista como "Cancelada"', async () => {
    const fetch = stubFetch(
      json(page([pending])),
      json({ ...pending, status: 'cancelled' } satisfies Order),
    )
    const wrapper = await mountOrders()

    await button(wrapper, 'Cancelar encomenda').trigger('click')
    expect(fetch).toHaveBeenCalledTimes(1) // ainda não foi à API
    await button(wrapper, 'Sim, cancelar').trigger('click')
    await flushPromises()

    expect(new URL(requestAt(fetch, 1).url).pathname).toBe('/api/v1/orders/28/cancel/')
    expect(wrapper.find('article').text()).toContain('Cancelada')
    expect(wrapper.find('article').findAll('button')).toHaveLength(0) // já não há ações
  })

  it('cancelar uma encomenda que entretanto foi paga: o 409 aparece na linha', async () => {
    const detail = "A encomenda está 'Paga' e não pode ser cancelada."
    stubFetch(json(page([pending])), json({ title: 'Conflict', status: 409, detail }, 409))
    const wrapper = await mountOrders()

    await button(wrapper, 'Cancelar encomenda').trigger('click')
    await button(wrapper, 'Sim, cancelar').trigger('click')
    await flushPromises()

    expect(wrapper.find('article [role="alert"]').text()).toBe(detail)
  })

  it('uma encomenda pendente diz até quando se pode pagar; uma cancelada já não', async () => {
    stubFetch(json(page([pending, testOrder({ id: 29, status: 'cancelled', expires_at: null })])))
    const wrapper = await mountOrders()
    const [open, closed] = wrapper.findAll('article')

    expect(open!.text()).toContain('Paga até 22/11/26')
    expect(closed!.text()).not.toContain('Paga até')
  })
})
