<!-- components/ExportOrders.vue — exportar as encomendas para CSV (M3, Filipe).
     O pedido responde logo (202) e o worker faz o trabalho; aqui pergunta-se pelo progresso de
     segundo a segundo e, no fim, descarrega-se o ficheiro. O utilizador pode continuar a usar
     a lista enquanto espera. Uso: <ExportOrders :status="statusFilter" /> -->
<script setup lang="ts">
import { computed, ref } from 'vue'

import { ApiError, api, errorMessage, unwrap } from '@/api/client'
import { usePolling } from '@/composables/usePolling'
import type { OrderStatus, TaskStatus } from '@/types'
import { saveFile } from '@/utils/download'

const props = defineProps<{ status: OrderStatus | '' }>() // exporta o que o filtro mostra

const MAX_TRIES = 300 // × 1 s: o mesmo limite de 5 minutos que o worker dá à tarefa
const { until } = usePolling(1000)

const running = ref(false)
const task = ref<TaskStatus | null>(null)
const failure = ref<string | null>(null)
const done = ref(false)

const percent = computed(() => {
  const p = task.value?.progress
  return p && p.total > 0 ? Math.round((p.current / p.total) * 100) : null
})

async function check(id: string): Promise<boolean> {
  task.value = await unwrap(
    api.GET('/api/v1/tasks/{task_id}/', { params: { path: { task_id: id } } }),
  )
  return task.value.state === 'done' || task.value.state === 'failed'
}

/** O ficheiro pede-se com o token no cabeçalho: um <a href> simples dava 401. */
async function download(id: string) {
  const { data, error, response } = await api.GET('/api/v1/reports/orders/{task_id}/file/', {
    params: { path: { task_id: id } },
    parseAs: 'blob',
  })
  if (!response.ok || !data) throw new ApiError(response.status, error ?? null)
  const header = response.headers.get('Content-Disposition') ?? ''
  saveFile(data as Blob, /filename="([^"]+)"/.exec(header)?.[1] ?? 'encomendas.csv')
}

function reset() {
  done.value = false
  failure.value = null
  task.value = null
}

async function run() {
  reset()
  running.value = true
  try {
    const { id } = await unwrap(
      api.POST('/api/v1/reports/orders/', { body: { status: props.status || undefined } }),
    )
    const finished = await until(() => check(id), MAX_TRIES)
    if (!finished) throw new Error('timeout')
    if (task.value?.state === 'failed') {
      failure.value = task.value.error
      return
    }
    await download(id)
    done.value = true
  } catch (e) {
    failure.value =
      e instanceof Error && e.message === 'timeout'
        ? 'A exportação está a demorar mais do que o normal. Tenta outra vez daqui a pouco.'
        : errorMessage(e)
  } finally {
    running.value = false
  }
}
</script>

<template>
  <div class="export">
    <button type="button" :disabled="running" @click="run">
      {{ running ? 'A exportar…' : 'Exportar para CSV' }}
    </button>
    <template v-if="running">
      <progress :value="percent ?? undefined" max="100" aria-label="Progresso da exportação" />
      <span v-if="task?.progress" class="muted">
        {{ task.progress.current }} de {{ task.progress.total }} encomendas
      </span>
    </template>
    <span v-else-if="done" role="status" class="ok">Ficheiro descarregado.</span>
    <span v-else-if="failure" role="alert" class="field-error">
      {{ failure }} <button type="button" @click="run">Tentar de novo</button>
    </span>
  </div>
</template>

<style scoped>
.export {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  margin-bottom: 1rem;
}
.muted {
  color: #666;
  font-size: 0.9rem;
}
.ok {
  color: #2c7a5b;
}
.field-error {
  color: #b00020;
}
</style>
