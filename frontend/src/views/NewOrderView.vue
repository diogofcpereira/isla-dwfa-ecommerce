<!-- views/NewOrderView.vue — criar uma encomenda com várias linhas num só pedido:
     POST /orders/ {"items": [{"car": 1, "quantity": 2}, …]} (o M1 cria tudo numa transação).
     Os erros chegam por linha (errors.items["1"].car) ou da lista toda (errors.items).
     M3: a viatura escolhe-se com pesquisa remota (CarPicker), sem descarregar o catálogo. -->
<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError, api, errorMessage, unwrap } from '@/api/client'
import AsyncState from '@/components/AsyncState.vue'
import CarPicker from '@/components/CarPicker.vue'
import { useFetch } from '@/composables/useFetch'
import type { Car } from '@/types'
import { money } from '@/utils/format'

// `key` identifica a linha no v-for: com o índice, remover a linha 1 deixava o texto da
// pesquisa dela na linha 2.
type Line = { key: number; car: Car | null; quantity: number }

const route = useRoute()
const router = useRouter()

let nextKey = 0
const newLine = (): Line => ({ key: nextKey++, car: null, quantity: 1 })
const lines = reactive<Line[]>([newLine()])

// ?car=7 (vindo do detalhe da viatura) começa com essa viatura escolhida: um só pedido.
const {
  data: preset,
  status,
  error,
  reload,
} = useFetch(async () => {
  const id = Number(route.query.car)
  if (!Number.isInteger(id) || id <= 0) return null
  try {
    return await unwrap(api.GET('/api/v1/cars/{id}/', { params: { path: { id } } }))
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null // um link antigo: começa vazio
    throw e
  }
})
watch(preset, (car) => {
  if (car && lines[0]) lines[0].car = car
})

function addLine() {
  lines.push(newLine())
}
function removeLine(index: number) {
  lines.splice(index, 1)
  lineErrors.value = {} // os índices mudaram: os erros antigos já não batem certo
}

const total = computed(() =>
  lines.reduce((sum, { car, quantity }) => sum + (car ? Number(car.price) * quantity : 0), 0),
)

// ---- submeter ----
const submitting = ref(false)
const lineErrors = ref<Record<number, Record<string, string>>>({})
const listError = ref<string | null>(null)

async function submit() {
  lineErrors.value = {}
  listError.value = null
  // Escrever "golf" não chega: é preciso escolher uma viatura da lista. Isto nem vai à API.
  lines.forEach((line, i) => {
    if (!line.car) lineErrors.value[i] = { car: 'Escolhe uma viatura da lista.' }
  })
  if (Object.keys(lineErrors.value).length > 0) return
  submitting.value = true
  try {
    const order = await unwrap(
      api.POST('/api/v1/orders/', {
        body: { items: lines.map((l) => ({ car: l.car!.id, quantity: l.quantity })) },
      }),
    )
    await router.push({ name: 'orders', query: { status: 'pending', created: String(order.id) } })
  } catch (e) {
    if (e instanceof ApiError && e.status === 400) {
      lineErrors.value = e.lines('items')
      listError.value = e.field('items') ?? (Object.keys(lineErrors.value).length ? null : e.detail)
    } else {
      listError.value = errorMessage(e) // 409: alguém comprou a última unidade entretanto
    }
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <section>
    <h1>Nova encomenda</h1>

    <AsyncState :status="status" :error="error" @retry="reload">
      <form novalidate @submit.prevent="submit">
        <fieldset v-for="(line, i) in lines" :key="line.key" class="line">
          <legend>Linha {{ i + 1 }}</legend>
          <CarPicker v-model="line.car" :name="`car-${i}`" :error="lineErrors[i]?.car" />

          <label>
            Quantidade
            <input
              v-model.number="line.quantity"
              :name="`quantity-${i}`"
              type="number"
              min="1"
              :aria-invalid="Boolean(lineErrors[i]?.quantity)"
            />
          </label>
          <p v-if="lineErrors[i]?.quantity" class="field-error">{{ lineErrors[i]?.quantity }}</p>

          <button v-if="lines.length > 1" type="button" class="remove" @click="removeLine(i)">
            Remover linha
          </button>
        </fieldset>

        <button type="button" @click="addLine">+ Adicionar linha</button>

        <p class="total">Total estimado: {{ money(total) }}</p>
        <p v-if="listError" role="alert" class="field-error">{{ listError }}</p>
        <button type="submit" :disabled="submitting">
          {{ submitting ? 'A criar…' : 'Criar encomenda' }}
        </button>
      </form>
    </AsyncState>
  </section>
</template>

<style scoped>
form {
  display: grid;
  gap: 0.75rem;
  max-width: 36rem;
}
.line {
  display: grid;
  gap: 0.4rem;
  padding: 0.75rem 1rem;
  border: 1px solid #ddd;
  border-radius: 6px;
  background: #fff;
}
.line label {
  display: grid;
  gap: 0.25rem;
}
.remove {
  justify-self: start;
}
.total {
  margin: 0;
  font-weight: 700;
}
.field-error {
  margin: 0;
  color: #b00020;
  font-size: 0.9rem;
}
</style>
