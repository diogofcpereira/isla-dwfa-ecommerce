// src/composables/usePolling.ts — voltar a perguntar à API até uma tarefa do worker acabar.
// Usam-no o recibo (OrdersView) e a exportação (ExportOrders). Pára sozinho em três casos:
// a resposta chegou, acabaram as tentativas, ou o utilizador saiu do ecrã.
import { onScopeDispose } from 'vue'

export function usePolling(everyMs: number) {
  let stopped = false
  let timer: ReturnType<typeof setTimeout> | undefined

  // Sem isto, sair do ecrã a meio deixava os pedidos a correr para um componente que já não existe.
  onScopeDispose(() => {
    stopped = true
    clearTimeout(timer)
  })

  const wait = () =>
    new Promise<void>((resolve) => {
      timer = setTimeout(resolve, everyMs)
    })

  /**
   * Espera, chama `check`, e repete até ele devolver true ou acabarem as `tries` tentativas.
   * Devolve true se acabou bem, false se desistiu. Um erro do `check` passa para quem chamou.
   */
  async function until(check: () => Promise<boolean>, tries: number): Promise<boolean> {
    for (let i = 0; i < tries && !stopped; i++) {
      await wait()
      if (await check()) return true
    }
    return false
  }

  return { until }
}
