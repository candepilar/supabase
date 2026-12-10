import { apiFetch } from './api'
import { toast } from './toast'

// Postularse a una oferta desde cualquier pantalla. Avisa el resultado con un
// toast y devuelve true si quedó registrada.
export async function postularse(empleoId) {
  try {
    const res = await apiFetch('/api/postulaciones', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ empleo_id: empleoId }),
    })
    const data = await res.json()
    if (res.ok) {
      toast('¡Te postulaste!', 'success')
      return true
    }
    toast(data.error || 'No se pudo postular', 'error')
  } catch {
    toast('Sin conexión al servidor', 'error')
  }
  return false
}
