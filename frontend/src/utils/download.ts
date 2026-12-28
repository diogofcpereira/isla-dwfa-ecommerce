// src/utils/download.ts — guardar no disco um ficheiro que chegou por fetch.
/** Um <a download> temporário para um URL blob: é assim que o browser o grava com este nome. */
export function saveFile(content: Blob, name: string) {
  const url = URL.createObjectURL(content)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // O download já começou; sem isto, o ficheiro ficava em memória até fechar o separador.
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
