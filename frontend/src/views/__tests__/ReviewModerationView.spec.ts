// src/views/__tests__/ReviewModerationView.spec.ts — o gestor aprova e corrige sem mudar o estado.
// M3: as ações que a API recusa (403 e 409), a API em baixo e a paginação.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { json, loginAs, page, requestAt, stubFetch, testRouter } from '@/test/helpers'
import type { Review } from '@/types'
import ReviewModerationView from '@/views/ReviewModerationView.vue'

const pending: Review = {
  id: 9,
  car: 13,
  car_name: 'Toyota Yaris',
  customer: 7,
  rating: 4,
  comment: 'Liguem-me para o 912 345 678.',
  status: 'pending',
  status_display: 'Pendente',
  created_at: '2026-11-20T10:00:00Z',
  updated_at: '2026-11-20T10:00:00.123456Z',
}

async function mountModeration(url = '/reviews/moderation', ...responses: Response[]) {
  loginAs('gestor', ['gestores'])
  const fetch = stubFetch(...responses)
  const router = testRouter([
    { path: '/reviews/moderation', name: 'review-moderation', component: ReviewModerationView },
  ])
  await router.push(url)
  const wrapper = mount(ReviewModerationView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, fetch }
}

const button = (wrapper: Awaited<ReturnType<typeof mountModeration>>['wrapper'], text: string) =>
  wrapper.findAll('button').find((b) => b.text() === text)!

describe('ReviewModerationView', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('abre nas pendentes e "Aprovar" envia {"status": "approved"}', async () => {
    const { wrapper, fetch } = await mountModeration(
      '/reviews/moderation',
      json(page([pending])),
      json({ ...pending, status: 'approved', status_display: 'Aprovada' }),
    )

    expect(new URL(requestAt(fetch, 0).url).searchParams.get('status')).toBe('pending')
    await button(wrapper, 'Aprovar').trigger('click')
    await flushPromises()

    const post = requestAt(fetch, 1)
    expect(new URL(post.url).pathname).toBe('/api/v1/reviews/9/moderate/')
    expect(await post.json()).toEqual({
      status: 'approved',
      updated_at: pending.updated_at, // a versão que o gestor leu
    })
    expect(wrapper.text()).toContain('Aprovada')
  })

  it('corrigir o comentário de uma aprovada envia só o comentário e ela continua aprovada', async () => {
    const approved = { ...pending, status: 'approved' as const, status_display: 'Aprovada' }
    const { wrapper, fetch } = await mountModeration(
      '/reviews/moderation?status=approved',
      json(page([approved])),
      json({ ...approved, comment: 'Liguem-me.' }), // a API (M2) mantém o estado
    )

    await button(wrapper, 'Corrigir comentário').trigger('click')
    await wrapper.find('textarea[name="moderation-comment"]').setValue('Liguem-me.')
    await button(wrapper, 'Guardar').trigger('click')
    await flushPromises()

    expect(await requestAt(fetch, 1).json()).toEqual({ comment: 'Liguem-me.' })
    expect(wrapper.text()).toContain('Aprovada')
    expect(wrapper.text()).toContain('Liguem-me.')
  })

  it('uma ação recusada (403: quem carrega é um cliente) aparece na linha e nada muda', async () => {
    const detail = 'Não tens permissão para fazer isto.'
    const { wrapper } = await mountModeration(
      '/reviews/moderation',
      json(page([pending])),
      json({ title: 'Forbidden', status: 403, detail }, 403),
    )

    await button(wrapper, 'Aprovar').trigger('click')
    await flushPromises()

    expect(wrapper.find('article [role="alert"]').text()).toBe(detail)
    expect(wrapper.find('article').text()).toContain('Pendente')
    expect(button(wrapper, 'Aprovar').attributes('disabled')).toBeUndefined()
    expect(button(wrapper, 'Ver a versão atual')).toBeUndefined() // isso é só para o 409
  })

  it('um 409 (o autor mudou o texto) deixa ver a versão atual antes de decidir', async () => {
    const detail = 'O autor alterou esta avaliação entretanto: lê a versão atual.'
    const edited = { ...pending, comment: 'Texto novo.', updated_at: '2026-11-21T09:00:00Z' }
    const { wrapper, fetch } = await mountModeration(
      '/reviews/moderation',
      json(page([pending])),
      json({ title: 'Conflict', status: 409, detail }, 409),
      json(edited),
      json({ ...edited, status: 'approved', status_display: 'Aprovada' }),
    )

    await button(wrapper, 'Aprovar').trigger('click')
    await flushPromises()
    expect(wrapper.find('article [role="alert"]').text()).toContain(detail)

    await button(wrapper, 'Ver a versão atual').trigger('click')
    await flushPromises()
    expect(wrapper.find('article').text()).toContain('Texto novo.')
    expect(wrapper.find('article [role="alert"]').exists()).toBe(false)

    await button(wrapper, 'Aprovar').trigger('click')
    await flushPromises()
    expect((await requestAt(fetch, 3).json()).updated_at).toBe(edited.updated_at)
    expect(wrapper.find('article').text()).toContain('Aprovada')
  })

  it('com a API em baixo mostra o erro, e "Tentar de novo" traz a lista', async () => {
    const { wrapper } = await mountModeration(
      '/reviews/moderation',
      new Response('', { status: 502 }),
      json(page([pending])),
    )

    expect(wrapper.find('[role="alert"]').text()).toContain('A API não está a responder')
    await button(wrapper, 'Tentar de novo').trigger('click')
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.find('article').text()).toContain('Toyota Yaris')
  })

  it('"Seguinte" avança; se já se decidiu alguma, repete a página para não saltar nenhuma', async () => {
    const many = { ...page([pending], 45), next: 'http://api/?page=2' }
    const { wrapper, fetch } = await mountModeration(
      '/reviews/moderation',
      json(many),
      json({ ...pending, status: 'approved', status_display: 'Aprovada' }),
      json(many),
      json(many),
    )
    expect(wrapper.text()).toContain('Página 1 de 3')

    await button(wrapper, 'Aprovar').trigger('click')
    await flushPromises()
    await button(wrapper, 'Seguinte').trigger('click')
    await flushPromises()
    expect(new URL(requestAt(fetch, 2).url).searchParams.get('page')).toBe('1')

    await button(wrapper, 'Seguinte').trigger('click') // nada decidido nesta: avança
    await flushPromises()
    expect(new URL(requestAt(fetch, 3).url).searchParams.get('page')).toBe('2')
  })
})
