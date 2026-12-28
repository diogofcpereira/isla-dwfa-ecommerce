// src/components/__tests__/ExportOrders.spec.ts — a exportação vista da SPA (M3): 202, progresso,
// ficheiro; e o que acontece quando o worker falha, a sessão expira ou se sai do ecrã.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ExportOrders from '@/components/ExportOrders.vue'
import { json, requestAt, stubFetch } from '@/test/helpers'
import type { OrderStatus, TaskStatus } from '@/types'
import { saveFile } from '@/utils/download'

vi.mock('@/utils/download', () => ({ saveFile: vi.fn<typeof saveFile>() }))

const accepted = () => json({ id: 'abc', status_url: '/api/v1/tasks/abc/' }, 202)
const task = (change: Partial<TaskStatus>) =>
  json({ id: 'abc', state: 'running', progress: null, file_url: null, error: null, ...change })

const mountExport = (status: OrderStatus | '' = '') => mount(ExportOrders, { props: { status } })

async function tick() {
  await vi.advanceTimersByTimeAsync(1000)
  await flushPromises()
}

describe('ExportOrders', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    vi.mocked(saveFile).mockClear()
  })

  it('pede com o filtro do ecrã, mostra o progresso e descarrega com o nome da API', async () => {
    const fetch = stubFetch(
      accepted(),
      task({ progress: { current: 500, total: 2000 } }),
      task({ state: 'done', file_url: '/api/v1/reports/orders/abc/file/' }),
      new Response('Encomenda;Data', {
        headers: {
          'Content-Type': 'text/csv',
          'Content-Disposition': 'attachment; filename="encomendas-2026-12-28.csv"',
        },
      }),
    )
    const wrapper = mountExport('paid')

    await wrapper.find('button').trigger('click')
    await flushPromises()
    expect(await requestAt(fetch, 0).json()).toEqual({ status: 'paid' })
    expect(wrapper.find('button').attributes('disabled')).toBeDefined() // não se pede duas vezes

    await tick()
    expect(wrapper.find('progress').attributes('value')).toBe('25')
    expect(wrapper.text()).toContain('500 de 2000 encomendas')

    await tick()
    expect(new URL(requestAt(fetch, 3).url).pathname).toBe('/api/v1/reports/orders/abc/file/')
    const [file, name] = vi.mocked(saveFile).mock.calls[0]!
    expect(await file.text()).toBe('Encomenda;Data')
    expect(name).toBe('encomendas-2026-12-28.csv')
    expect(wrapper.find('[role="status"]').text()).toBe('Ficheiro descarregado.')
  })

  it('se o worker falhar, mostra o erro e "Tentar de novo" pede outra exportação', async () => {
    const error = 'A exportação falhou. Tenta outra vez.'
    const fetch = stubFetch(accepted(), task({ state: 'failed', error }), accepted())
    const wrapper = mountExport()

    await wrapper.find('button').trigger('click')
    await flushPromises()
    await tick()
    expect(wrapper.find('[role="alert"]').text()).toContain(error)
    expect(saveFile).not.toHaveBeenCalled()

    await wrapper.find('[role="alert"] button').trigger('click')
    await flushPromises()
    expect(requestAt(fetch, 2).method).toBe('POST')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('uma exportação que já expirou (404) mostra a mensagem da API', async () => {
    const detail = 'Exportação não encontrada ou já expirada.'
    stubFetch(accepted(), json({ title: 'Not Found', status: 404, detail }, 404))
    const wrapper = mountExport()

    await wrapper.find('button').trigger('click')
    await flushPromises()
    await tick()
    expect(wrapper.find('[role="alert"]').text()).toContain(detail)
  })

  it('sair do ecrã a meio pára as perguntas à API', async () => {
    const fetch = stubFetch(accepted(), task({}))
    const wrapper = mountExport()

    await wrapper.find('button').trigger('click')
    await flushPromises()
    wrapper.unmount()
    await tick()
    await tick()
    expect(fetch).toHaveBeenCalledTimes(1) // só o POST
  })
})
