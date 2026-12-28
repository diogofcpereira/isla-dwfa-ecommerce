<!-- components/CarPicker.vue — escolher uma viatura com pesquisa remota (M3, Diogo).
     Quem filtra é a API (GET /cars/?search=golf&is_active=true): o browser só recebe 20
     viaturas de cada vez, seja o catálogo de 20 ou de 20 000.
     Segue o padrão "combobox" do WAI-ARIA: setas para percorrer, Enter escolhe, Esc fecha.
     Uso: <CarPicker v-model="line.car" name="car-0" :error="…" /> -->
<script setup lang="ts">
import { computed, onScopeDispose, ref, useId, watch } from 'vue'

import { api, unwrap } from '@/api/client'
import { useFetch } from '@/composables/useFetch'
import type { Car } from '@/types'
import { money } from '@/utils/format'

const DEBOUNCE_MS = 300

const props = defineProps<{ name: string; error?: string | null }>()
const picked = defineModel<Car | null>({ required: true })

const id = useId()
const open = ref(false)
const active = ref(-1) // a opção realçada pelas setas; -1 = nenhuma
const text = ref('')

const label = (car: Car) => [car.brand_name, car.model, car.version].filter(Boolean).join(' ')

// A viatura também pode chegar de fora (?car=7): o campo mostra sempre a escolhida.
watch(
  picked,
  (car) => {
    if (car) text.value = label(car)
  },
  { immediate: true },
)

// ---- a pesquisa ----
// `asked` é o que já se pediu à API; null = o campo ainda não foi aberto (nenhum pedido).
const asked = ref<string | null>(null)
const {
  data,
  status,
  error: failure,
  reload,
} = useFetch(async () => {
  const search = asked.value
  if (search === null) return null
  return unwrap(
    api.GET('/api/v1/cars/', {
      params: { query: { search: search || undefined, is_active: true } },
    }),
  )
})
const cars = computed(() => data.value?.results ?? [])
const more = computed(() => (data.value?.count ?? 0) - cars.value.length)
watch(cars, () => (active.value = -1)) // a lista mudou: a posição antiga já não quer dizer nada

// Só se pergunta à API quando quem escreve pára 300 ms: "golf" é um pedido, não quatro.
let timer: ReturnType<typeof setTimeout> | undefined
onScopeDispose(() => clearTimeout(timer))

function onInput() {
  picked.value = null // o texto mudou: a escolha anterior deixou de valer
  open.value = true
  clearTimeout(timer)
  timer = setTimeout(() => (asked.value = text.value.trim()), DEBOUNCE_MS)
}

function show() {
  open.value = true
  asked.value ??= '' // na primeira vez, as primeiras 20 viaturas
}

function choose(car: Car) {
  picked.value = car
  open.value = false
}

function onKey(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    open.value = false
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault() // sem isto, a seta também movia o cursor no texto
    if (!open.value) return show()
    const n = cars.value.length
    if (n === 0) return
    const step = event.key === 'ArrowDown' ? 1 : -1
    active.value = active.value < 0 && step < 0 ? n - 1 : (active.value + step + n) % n
  } else if (event.key === 'Enter' && open.value) {
    event.preventDefault() // com a lista aberta, Enter escolhe; não envia o formulário
    const car = cars.value[active.value]
    if (car) choose(car)
  }
}
</script>

<template>
  <div class="picker">
    <label :for="id">Viatura</label>
    <input
      :id="id"
      v-model="text"
      :name="props.name"
      type="text"
      role="combobox"
      autocomplete="off"
      placeholder="Escreve a marca, o modelo ou o código"
      aria-autocomplete="list"
      :aria-expanded="open"
      :aria-controls="`${id}-list`"
      :aria-activedescendant="open && active >= 0 ? `${id}-${active}` : undefined"
      :aria-invalid="Boolean(props.error)"
      :aria-describedby="`${id}-hint`"
      @input="onInput"
      @focus="show"
      @click="show"
      @blur="open = false"
      @keydown="onKey"
    />

    <p :id="`${id}-hint`" class="hint" aria-live="polite">
      <template v-if="picked">{{ money(picked.price) }} · stock {{ picked.stock }}</template>
      <template v-else-if="open && status === 'loading'">A procurar…</template>
      <template v-else-if="open && status === 'ok' && data && cars.length === 0">
        Nenhuma viatura à venda corresponde a "{{ asked }}".
      </template>
      <template v-else-if="open && more > 0">
        Mais {{ more }} viaturas: escreve para encontrar a que procuras.
      </template>
    </p>

    <!-- mousedown.prevent: carregar numa opção não tira o foco do campo antes do click. -->
    <ul
      v-show="open && cars.length > 0"
      :id="`${id}-list`"
      role="listbox"
      aria-label="Viaturas"
      @mousedown.prevent
    >
      <li
        v-for="(car, i) in cars"
        :id="`${id}-${i}`"
        :key="car.id"
        role="option"
        tabindex="-1"
        :aria-selected="i === active"
        :class="{ active: i === active }"
        @click="choose(car)"
        @keydown.enter="choose(car)"
      >
        {{ label(car) }}
        <span class="muted">{{ money(car.price) }} · stock {{ car.stock }}</span>
      </li>
    </ul>

    <p v-if="status === 'error'" role="alert" class="field-error">
      {{ failure }} <button type="button" @click="reload">Tentar de novo</button>
    </p>
    <p v-if="props.error" class="field-error">{{ props.error }}</p>
  </div>
</template>

<style scoped>
.picker {
  position: relative;
  display: grid;
  gap: 0.25rem;
}
input {
  padding: 0.4rem;
  font: inherit;
}
ul {
  position: absolute;
  top: 5.4rem; /* por baixo da etiqueta, do campo e da dica */
  right: 0;
  left: 0;
  z-index: 5;
  max-height: 16rem;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  border: 1px solid #999;
  border-radius: 6px;
  background: #fff;
  list-style: none;
}
li {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.4rem 0.6rem;
  cursor: pointer;
}
li:hover,
li.active {
  background: #e3f0fb;
}
.muted,
.hint {
  color: #666;
  font-size: 0.9rem;
}
.hint {
  min-height: 1.35rem; /* o formulário não salta quando o texto aparece */
  margin: 0;
}
.field-error {
  margin: 0;
  color: #b00020;
  font-size: 0.9rem;
}
</style>
