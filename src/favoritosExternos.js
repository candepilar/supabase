import { apiFetch } from './api'

// "Me gusta" en ofertas de otras fuentes. Devuelve true si el servidor lo
// guardó o lo quitó; la pantalla marca al instante y vuelve atrás si no.
export async function cambiarFavoritoExterno(ofertaId, guardar) {
  try {
    const res = guardar
      ? await apiFetch('/api/favoritos-externos', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ oferta_id: ofertaId }),
        })
      : await apiFetch(`/api/favoritos-externos/${ofertaId}`, { method: 'DELETE' })
    return res.ok
  } catch {
    return false
  }
}

export async function cargarFavoritosExternos() {
  try {
    const res = await apiFetch('/api/favoritos-externos')
    const data = await res.json()
    return Array.isArray(data) ? data : []
  } catch {
    return []
  }
}
