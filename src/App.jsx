import { useState, useEffect } from 'react'
import Explorar from './pages/Explorar'
import Buscar from './pages/Buscar'
import Postulaciones from './pages/Postulaciones'
import Perfil from './pages/Perfil'
import Navbar from './components/Navbar'
import Login from './pages/Login'
import Onboarding from './components/Onboarding'
import { Toaster } from './components/Toast'
import { toast } from './toast'
import { apiFetch, onNoAutorizado } from './api'

function AvisoInicial({ onAceptar }) {
  return (
    <div style={{
      position: 'fixed',
      inset: 0,
      backgroundColor: 'rgba(0,0,0,0.75)',
      display: 'flex',
      alignItems: 'flex-end',
      justifyContent: 'center',
      zIndex: 200,
      padding: '0 0 env(safe-area-inset-bottom)',
    }}>
      <div style={{
        backgroundColor: 'var(--bg-card)',
        borderRadius: '20px 20px 0 0',
        padding: '28px 24px 32px',
        width: '100%',
        maxWidth: '430px',
        borderTop: '1px solid var(--border-soft)',
      }}>
        <div style={{
          width: '36px',
          height: '4px',
          backgroundColor: 'var(--border)',
          borderRadius: '2px',
          margin: '0 auto 24px',
        }} />

        <div style={{
          width: '48px',
          height: '48px',
          borderRadius: '12px',
          backgroundColor: 'var(--teal-dim)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: '16px',
        }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="var(--teal)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="12" cy="12" r="10"/>
            <line x1="12" y1="8" x2="12" y2="12"/>
            <line x1="12" y1="16" x2="12.01" y2="16"/>
          </svg>
        </div>

        <h2 style={{
          fontFamily: "'Sora', sans-serif",
          fontWeight: 700,
          fontSize: '18px',
          color: 'var(--text-primary)',
          marginBottom: '12px',
          letterSpacing: '-0.3px',
        }}>
          Antes de continuar
        </h2>

        <p style={{
          color: 'var(--text-secondary)',
          fontSize: '14px',
          lineHeight: 1.6,
          marginBottom: '10px',
        }}>
          <strong style={{ color: 'var(--text-primary)' }}>SENDA es un intermediario.</strong> No somos el empleador ni garantizamos los puestos publicados. Conectamos personas con oportunidades laborales en Rosario.
        </p>

        <p style={{
          color: 'var(--text-secondary)',
          fontSize: '14px',
          lineHeight: 1.6,
          marginBottom: '24px',
        }}>
          Al continuar confirmás que sos <strong style={{ color: 'var(--text-primary)' }}>mayor de 18 años</strong>.
        </p>

        <button
          onClick={onAceptar}
          style={{
            width: '100%',
            padding: '14px 20px',
            borderRadius: 'var(--radius-sm)',
            border: 'none',
            backgroundColor: 'var(--teal)',
            color: '#0a1f1f',
            fontFamily: "'Sora', sans-serif",
            fontWeight: 600,
            fontSize: '14px',
            letterSpacing: '0.3px',
            cursor: 'pointer',
          }}
        >
          Entendido, tengo +18
        </button>
      </div>
    </div>
  )
}

function leerUsuarioGuardado() {
  const token = localStorage.getItem('senda_token')
  const usuarioGuardado = localStorage.getItem('senda_usuario')
  if (!token || !usuarioGuardado) return null
  try {
    return JSON.parse(usuarioGuardado)
  } catch (error) {
    console.warn('Sesión guardada ilegible, se ignora:', error)
    return null
  }
}

function App() {
  const [vistaActiva, setVistaActiva] = useState('explorar')
  // La sesión guardada se lee al crear el estado: así el primer render ya
  // sabe si hay usuario y no hace falta una pantalla de carga intermedia.
  const [usuario, setUsuario] = useState(leerUsuarioGuardado)
  const [mostrarAviso, setMostrarAviso] = useState(
    () => !localStorage.getItem('senda_aviso_aceptado')
  )
  const [mostrarOnboarding, setMostrarOnboarding] = useState(false)

  // El backend rechazó el token guardado (sesión de antes de la migración,
  // invalidada, etc.) — cerramos sesión localmente en vez de dejar al
  // usuario "logueado" viendo fallar cada acción en silencio.
  useEffect(() => onNoAutorizado(() => {
    localStorage.removeItem('senda_token')
    localStorage.removeItem('senda_usuario')
    setUsuario(null)
    setVistaActiva('perfil')
    toast('Tu sesión expiró, iniciá sesión de nuevo', 'info')
  }), [])

  const handleLogin = (usuarioData, esNuevo = false) => {
    setUsuario(usuarioData)
    const skipKey = `senda_onboarding_${usuarioData.id}`
    if (esNuevo && !usuarioData.onboardingCompletado && !localStorage.getItem(skipKey)) {
      setMostrarOnboarding(true)
    }
  }

  const handleUpdateUser = (updates) => {
    setUsuario(prev => {
      const nextUser = { ...prev, ...updates }
      localStorage.setItem('senda_usuario', JSON.stringify(nextUser))
      return nextUser
    })
  }

  const handleAceptarAviso = () => {
    localStorage.setItem('senda_aviso_aceptado', '1')
    setMostrarAviso(false)
  }

  const handleLogout = () => {
    apiFetch('/api/logout', { method: 'POST' }).catch(() => {})
    localStorage.removeItem('senda_token')
    localStorage.removeItem('senda_usuario')
    setUsuario(null)
    setVistaActiva('explorar')
  }

  const requireAuth = usuario ? undefined : () => setVistaActiva('perfil')

  // Pantallas ya rediseñadas (blanco roto). Sin sesión, Postulaciones muestra
  // el Login, que sigue en el diseño oscuro.
  const fondoClaro = vistaActiva === 'explorar' || (vistaActiva === 'postulaciones' && usuario)

  // Con o sin sesión → App principal
  const renderVista = () => {
    if (vistaActiva === 'buscar') return <Buscar onRequireAuth={requireAuth} usuario={usuario} />
    if (vistaActiva === 'postulaciones') {
      if (!usuario) return <Login onLogin={handleLogin} />
      return <Postulaciones usuario={usuario} />
    }
    if (vistaActiva === 'perfil') {
      if (!usuario) return <Login onLogin={handleLogin} />
      return <Perfil usuario={usuario} onLogout={handleLogout} onUpdateUser={handleUpdateUser} />
    }
    return <Explorar usuario={usuario} onRequireAuth={requireAuth} />
  }

  return (
    <div style={{ backgroundColor: fondoClaro ? 'var(--roto)' : 'var(--bg-deep)', minHeight: '100svh', paddingBottom: '96px' }}>
      {renderVista()}
      <Navbar active={vistaActiva} onNavigate={setVistaActiva} />
      <Toaster />
      {mostrarAviso && <AvisoInicial onAceptar={handleAceptarAviso} />}
      {mostrarOnboarding && usuario && (
        <Onboarding
          usuario={usuario}
          onComplete={(prefs) => {
            setMostrarOnboarding(false)
            if (prefs.rubroPreferido) handleUpdateUser(prefs)
          }}
        />
      )}
    </div>
  )
}

export default App
