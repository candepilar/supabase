export const API = (import.meta.env.VITE_API_URL || 'https://sandbox-czro.onrender.com').replace(/\/+$/, '').replace(/\/api$/, '')

let listenersNoAutorizado = []

// App.jsx se suscribe para cerrar la sesión y avisarle al usuario cuando
// el backend rechaza el token (sesión vieja de antes de la migración,
// token invalidado, etc.) — sin esto, el usuario queda "logueado" en el
// localStorage pero con cada acción fallando en silencio.
export function onNoAutorizado(fn) {
  listenersNoAutorizado.push(fn)
  return () => { listenersNoAutorizado = listenersNoAutorizado.filter(f => f !== fn) }
}

// Igual que fetch(`${API}${path}`, options), pero agrega el header
// Authorization con el token de sesión guardado en el login/registro —
// antes ese token se generaba pero nunca se mandaba a ningún lado, así
// que el backend no tenía forma de saber quién hacía cada request.
export async function apiFetch(path, options = {}) {
  const token = localStorage.getItem('senda_token')
  const headers = { ...(options.headers || {}) }
  if (token) headers['Authorization'] = `Bearer ${token}`
  const res = await fetch(`${API}${path}`, { ...options, headers })
  if (res.status === 401 && token) {
    listenersNoAutorizado.forEach(fn => fn())
  }
  return res
}

// Render (plan free) apaga el backend cuando pasa un rato sin trafico. El
// primer request despues de esa siesta puede tardar 40-50s, o fallar con un
// 502 mientras el servicio todavia esta levantando. Antes un unico fallo
// dejaba la pantalla muerta hasta que el visitante recargara a mano, cosa
// que nadie hace: se va y listo. Reintenta con espera creciente y avisa por
// onIntento en que vuelta va, para que la UI pueda explicar la demora en vez
// de mostrar puntitos en silencio.
export async function fetchConReintento(path, { intentos = 3, onIntento } = {}) {
  let ultimoError
  for (let intento = 1; intento <= intentos; intento++) {
    onIntento?.(intento)
    try {
      const res = await fetch(`${API}${path}`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      return await res.json()
    } catch (err) {
      ultimoError = err
      if (intento < intentos) {
        await new Promise(resolver => setTimeout(resolver, intento * 4000))
      }
    }
  }
  throw ultimoError
}


// Registra que alguien tocó "Contactar" en una oferta (la métrica de uso de
// Senda). keepalive: el navegador lo manda aunque la pestaña se vaya a
// WhatsApp. Nunca tira error: no puede romper el botón.
export function registrarContacto(empleoId, canal) {
  try {
    apiFetch('/api/contactos', {
      method: 'POST',
      keepalive: true,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ empleo_id: empleoId, canal }),
    }).catch(() => {})
  } catch { /* métrica: se ignora */ }
}
