<!-- views/NewDeliveryView.vue — só gestores (meta.requiresGestor): agendar a entrega de uma
     encomenda paga. Os erros da API (encomenda não paga ou já agendada, data no passado,
     morada em falta) aparecem ao lado do campo respetivo.
     M3: só lista as encomendas por agendar, das mais antigas para as mais recentes, e
     ?order=12 (vindo das entregas) já traz essa escolhida. -->
<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError, api, errorMessage, unwrap } from '@/api/client'
import AsyncState from '@/components/AsyncState.vue'
import { useFetch } from '@/composables/useFetch'
import type { Order } from '@/types'
import { localToIso, money } from '@/utils/format'

type Field = 'order' | 'scheduled_for' | 'address' | 'notes'

const route = useRoute()
const router = useRouter()

// As encomendas pagas e ainda sem entrega. Uma encomenda agendada sai desta lista, por isso
// as 20 mais antigas chegam sempre: a seguir a essas vêm as próximas.
const wanted = Number(route.query.order)
const {
  data: orders,
  status,
  error,
  reload,
} = useFetch(async () => {
  const waiting = await unwrap(
    api.GET('/api/v1/orders/', {
      params: { query: { status: 'paid', has_delivery: false, ordering: 'created_at' } },
    }),
  )
  const list: Order[] = waiting.results
  // A encomenda pedida no URL pode não estar entre as 20 mais antigas: pede-se à parte.
  if (Number.isInteger(wanted) && wanted > 0 && !list.some((o) => o.id === wanted)) {
    const { data: extra } = await api.GET('/api/v1/orders/{id}/', {
      params: { path: { id: wanted } },
    })
    if (extra?.status === 'paid') list.unshift(extra)
  }
  return { list, count: waiting.count }
})

const form = reactive({ order: null as number | null, scheduled_for: '', address: '', notes: '' })
const errors = reactive<Record<Field, string | null>>({
  order: null,
  scheduled_for: null,
  address: null,
  notes: null,
})
watch(orders, (value) => {
  if (value?.list.some((o) => o.id === wanted)) form.order = wanted
})
const formError = ref<string | null>(null)
const submitting = ref(false)

async function submit() {
  submitting.value = true
  formError.value = null
  for (const key of Object.keys(errors) as Field[]) errors[key] = null
  try {
    await unwrap(
      api.POST('/api/v1/deliveries/', {
        body: {
          order: form.order ?? 0, // sem escolha → a API devolve o erro no campo "order"
          scheduled_for: form.scheduled_for ? localToIso(form.scheduled_for) : '',
          address: form.address,
          notes: form.notes,
        },
      }),
    )
    await router.push({ name: 'deliveries', query: { order: form.order } })
  } catch (e) {
    if (e instanceof ApiError && e.status === 400) {
      for (const key of Object.keys(errors) as Field[]) errors[key] = e.field(key)
      if (!Object.values(errors).some(Boolean)) formError.value = e.detail
    } else {
      formError.value = errorMessage(e) // 403: a sessão já não é de um gestor
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section>
    <RouterLink :to="{ name: 'deliveries' }">← Entregas</RouterLink>
    <h1>Agendar entrega</h1>

    <AsyncState
      :status="status"
      :error="error"
      :empty="(orders?.list.length ?? 0) === 0"
      empty-text="Não há encomendas pagas à espera de entrega."
      @retry="reload"
    >
      <form novalidate @submit.prevent="submit">
        <label>
          Encomenda paga
          <select
            v-model="form.order"
            name="order"
            :aria-invalid="errors.order !== null"
            aria-describedby="order-error"
          >
            <option :value="null" disabled>Escolher…</option>
            <option v-for="o in orders?.list" :key="o.id" :value="o.id">
              #{{ o.id }} — cliente {{ o.customer }} — {{ money(o.total) }}
            </option>
          </select>
        </label>
        <p v-if="errors.order" id="order-error" class="field-error">{{ errors.order }}</p>

        <label>
          Data e hora
          <input
            v-model="form.scheduled_for"
            name="scheduled_for"
            type="datetime-local"
            :aria-invalid="errors.scheduled_for !== null"
            aria-describedby="scheduled-error"
          />
        </label>
        <p v-if="errors.scheduled_for" id="scheduled-error" class="field-error">
          {{ errors.scheduled_for }}
        </p>

        <label>
          Morada
          <input
            v-model.trim="form.address"
            name="address"
            autocomplete="street-address"
            :aria-invalid="errors.address !== null"
            aria-describedby="address-error"
          />
        </label>
        <p v-if="errors.address" id="address-error" class="field-error">{{ errors.address }}</p>

        <label>
          Notas (opcional)
          <textarea v-model.trim="form.notes" name="notes" rows="2"></textarea>
        </label>
        <p v-if="errors.notes" class="field-error">{{ errors.notes }}</p>

        <p v-if="formError" role="alert" class="field-error">{{ formError }}</p>
        <!-- Extra do M2: deliveries/notifications.py, depois do commit. -->
        <p class="hint">O cliente recebe um email com a data e a morada da entrega.</p>
        <button type="submit" :disabled="submitting">
          {{ submitting ? 'A agendar…' : 'Agendar' }}
        </button>
      </form>
    </AsyncState>
  </section>
</template>

<style scoped>
form {
  display: grid;
  gap: 0.5rem;
  max-width: 28rem;
}
label {
  display: grid;
  gap: 0.25rem;
}
input,
select,
textarea {
  padding: 0.4rem;
  font: inherit;
}
.field-error {
  margin: 0;
  color: #b00020;
  font-size: 0.9rem;
}
.hint {
  margin: 0;
  color: #6b6b6b;
  font-size: 0.9rem;
}
</style>
