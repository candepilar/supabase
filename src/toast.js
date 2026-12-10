// Estado de los avisos flotantes, separado del componente <Toaster> para que
// Fast Refresh pueda recargar Toast.jsx sin perder la página.
let listeners = []
let idCounter = 0

export function toast(message, type = 'info') {
  const id = ++idCounter
  listeners.forEach(setToasts => setToasts(prev => [...prev, { id, message, type }]))
  setTimeout(() => {
    listeners.forEach(setToasts => setToasts(prev => prev.filter(t => t.id !== id)))
  }, 3200)
}

export function suscribirToasts(setToasts) {
  listeners.push(setToasts)
  return () => { listeners = listeners.filter(fn => fn !== setToasts) }
}
