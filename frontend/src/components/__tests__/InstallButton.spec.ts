// src/components/__tests__/InstallButton.spec.ts — o botão só existe quando dá para instalar.
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { describe, expect, it, vi } from 'vitest'

import InstallButton from '@/components/InstallButton.vue'

function offerInstall() {
  const prompt = vi.fn<() => Promise<void>>().mockResolvedValue()
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt })
  window.dispatchEvent(event)
  return { event, prompt }
}

describe('InstallButton', () => {
  it('aparece quando o browser oferece a instalação, e carregar nele abre o pedido', async () => {
    const wrapper = mount(InstallButton)
    expect(wrapper.find('button').exists()).toBe(false)

    const { event, prompt } = offerInstall()
    await nextTick()
    expect(event.defaultPrevented).toBe(true) // a barra do browser não aparece

    await wrapper.find('button').trigger('click')
    expect(prompt).toHaveBeenCalledTimes(1)
    expect(wrapper.find('button').exists()).toBe(false) // o evento só serve uma vez
  })

  it('desaparece se a aplicação for instalada por outro caminho (menu do browser)', async () => {
    const wrapper = mount(InstallButton)
    offerInstall()
    await nextTick()
    window.dispatchEvent(new Event('appinstalled'))
    await nextTick()
    expect(wrapper.find('button').exists()).toBe(false)
  })
})
