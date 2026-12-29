// src/composables/__tests__/useOnline.spec.ts — segue os eventos do browser e limpa-os ao sair.
import { effectScope } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { useOnline } from '@/composables/useOnline'

function go(online: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(online)
  window.dispatchEvent(new Event(online ? 'online' : 'offline'))
}

describe('useOnline', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('muda quando a rede cai e quando volta; depois de sair do ecrã, já não ouve', () => {
    const scope = effectScope()
    const online = scope.run(() => useOnline())!
    expect(online.value).toBe(true)
    go(false)
    expect(online.value).toBe(false)
    go(true)
    expect(online.value).toBe(true)

    scope.stop()
    go(false)
    expect(online.value).toBe(true)
  })
})
