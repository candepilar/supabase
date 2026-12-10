import { apiFetch } from './api'

const VAPID_PUBLIC_KEY = import.meta.env.VITE_VAPID_PUBLIC_KEY

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4)
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/')
  const rawData = atob(base64)
  return Uint8Array.from([...rawData].map((c) => c.charCodeAt(0)))
}

export function esIOSSinInstalar() {
  const esIOS = /iphone|ipad|ipod/i.test(navigator.userAgent)
  return esIOS && navigator.standalone !== true
}

export async function registrarServiceWorker() {
  if (!('serviceWorker' in navigator)) return null
  try {
    return await navigator.serviceWorker.register('/sw.js')
  } catch (error) {
    console.warn('No se pudo registrar el service worker:', error)
    return null
  }
}

export async function suscribirsePush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
    return { ok: false, error: 'no-soportado' }
  }
  if (esIOSSinInstalar()) {
    return { ok: false, error: 'ios-sin-instalar' }
  }

  const permiso = await Notification.requestPermission()
  if (permiso !== 'granted') {
    return { ok: false, error: 'permiso-denegado' }
  }

  try {
    const registro = await navigator.serviceWorker.ready
    const subscription = await registro.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(VAPID_PUBLIC_KEY),
    })

    await apiFetch(`/api/push/suscripciones`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        subscription: subscription.toJSON(),
        user_agent: navigator.userAgent,
      }),
    })
    return { ok: true }
  } catch (error) {
    console.warn('No se pudo suscribir a las notificaciones push:', error)
    return { ok: false, error: 'error-suscripcion' }
  }
}

export async function desuscribirsePush() {
  if (!('serviceWorker' in navigator)) return
  const registro = await navigator.serviceWorker.getRegistration()
  const subscription = await registro?.pushManager.getSubscription()
  if (!subscription) return

  const endpoint = subscription.endpoint
  await subscription.unsubscribe()
  try {
    await apiFetch(`/api/push/desuscribir`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ endpoint }),
    })
  } catch (error) {
    console.warn('No se pudo avisar al servidor de la desuscripción:', error)
  }
}

export async function estaSuscripto() {
  if (!('serviceWorker' in navigator)) return false
  const registro = await navigator.serviceWorker.getRegistration()
  const subscription = await registro?.pushManager.getSubscription()
  return !!subscription
}
