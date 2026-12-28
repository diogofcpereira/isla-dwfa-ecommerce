// src/components/__tests__/CarPicker.spec.ts — a pesquisa remota do seletor de viaturas (M3).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import CarPicker from '@/components/CarPicker.vue'
import { a11yViolations, json, page, requestAt, stubFetch } from '@/test/helpers'
import type { Car } from '@/types'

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

function mountPicker() {
  const wrapper = mount(CarPicker, {
    attachTo: document.body,
    props: {
      modelValue: null,
      name: 'car',
      'onUpdate:modelValue': (value: Car | null) => wrapper.setProps({ modelValue: value }),
    },
  })
  return wrapper
}
const paramsOf = (fetch: ReturnType<typeof stubFetch>, n: number) =>
  new URL(requestAt(fetch, n).url).searchParams

describe('CarPicker', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    document.body.innerHTML = ''
  })

  it('escrever "golf" depressa faz um só pedido, com a pesquisa e só viaturas à venda', async () => {
    const fetch = stubFetch(json(page([car(1, 'Golf')])))
    const wrapper = mountPicker()
    expect(fetch).not.toHaveBeenCalled() // montar o campo não pede nada

    for (const text of ['g', 'go', 'gol', 'golf']) {
      await wrapper.find('input').setValue(text)
      await vi.advanceTimersByTimeAsync(100) // menos do que os 300 ms da pausa
    }
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(fetch).toHaveBeenCalledTimes(1)
    expect(paramsOf(fetch, 0).get('search')).toBe('golf')
    expect(paramsOf(fetch, 0).get('is_active')).toBe('true')
    expect(wrapper.findAll('[role="option"]')).toHaveLength(1)
  })

  it('só com o teclado: seta para baixo, Enter escolhe; voltar a escrever desfaz a escolha', async () => {
    vi.useRealTimers() // o axe-core também usa setTimeout
    stubFetch(json(page([car(1, 'Golf'), car(2, 'Polo')], 45)))
    const wrapper = mountPicker()
    const input = wrapper.find('input')

    await input.trigger('focus') // abre com as primeiras 20
    await flushPromises()
    expect(wrapper.text()).toContain('Mais 43 viaturas')
    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'ArrowDown' })
    const second = wrapper.findAll('[role="option"]')[1]!
    expect(input.attributes('aria-activedescendant')).toBe(second.attributes('id'))
    expect(await a11yViolations(wrapper.element)).toEqual([])

    await input.trigger('keydown', { key: 'Enter' })
    expect(wrapper.props('modelValue')?.id).toBe(2)
    expect((input.element as HTMLInputElement).value).toBe('Volkswagen Polo')
    expect(input.attributes('aria-expanded')).toBe('false')

    await input.setValue('Volkswagen Pol')
    expect(wrapper.props('modelValue')).toBeNull()
  })

  it('uma resposta lenta de uma pesquisa antiga não apaga a da pesquisa nova', async () => {
    let answerOld: (r: Response) => void = () => {}
    const fetch = stubFetch()
    fetch.mockImplementationOnce(() => new Promise((resolve) => (answerOld = resolve)))
    fetch.mockResolvedValueOnce(json(page([car(2, 'Polo')])))
    const wrapper = mountPicker()

    await wrapper.find('input').setValue('golf')
    await vi.advanceTimersByTimeAsync(300)
    await wrapper.find('input').setValue('polo')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    answerOld(json(page([car(1, 'Golf')]))) // chega depois da nova
    await flushPromises()

    expect(wrapper.find('[role="listbox"]').text()).toContain('Polo')
    expect(wrapper.find('[role="listbox"]').text()).not.toContain('Golf')
  })

  it('sem API mostra o erro, e "Tentar de novo" repete a mesma pesquisa', async () => {
    const fetch = stubFetch(new Response('', { status: 502 }), json(page([car(1, 'Golf')])))
    const wrapper = mountPicker()

    await wrapper.find('input').setValue('golf')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
    expect(wrapper.find('[role="alert"]').text()).toContain('A API não está a responder')

    await wrapper.find('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(paramsOf(fetch, 1).get('search')).toBe('golf')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.findAll('[role="option"]')).toHaveLength(1)
  })
})
