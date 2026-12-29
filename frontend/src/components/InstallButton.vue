<!-- components/InstallButton.vue — "Instalar" (M3, extra do Filipe).
     Só aparece quando o browser diz que a aplicação se pode instalar (Chrome e Edge disparam o
     beforeinstallprompt). No iPhone não há este evento: instala-se em Partilhar → Ecrã principal. -->
<script setup lang="ts">
import { onScopeDispose, ref } from 'vue'

// Ainda não está nos tipos do TypeScript: só existe nos browsers baseados no Chromium.
interface InstallPromptEvent extends Event {
  prompt(): Promise<unknown>
}

const offer = ref<InstallPromptEvent | null>(null)

function onOffer(event: Event) {
  event.preventDefault() // o browser não mostra a barra dele: quem decide quando é o utilizador
  offer.value = event as InstallPromptEvent
}
const onInstalled = () => (offer.value = null)

window.addEventListener('beforeinstallprompt', onOffer)
window.addEventListener('appinstalled', onInstalled)
onScopeDispose(() => {
  window.removeEventListener('beforeinstallprompt', onOffer)
  window.removeEventListener('appinstalled', onInstalled)
})

async function install() {
  const event = offer.value
  offer.value = null // cada evento só serve uma vez; se recusar, o browser volta a oferecer
  await event?.prompt()
}
</script>

<template>
  <button v-if="offer" type="button" @click="install">Instalar</button>
</template>
