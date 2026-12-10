import { useEffect, useRef, useState } from 'react'

const API = (import.meta.env.VITE_API_URL || 'https://sandbox-czro.onrender.com').replace(/\/+$/, '').replace(/\/api$/, '')
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID

function Login({ onLogin }) {
  const [modo, setModo] = useState('login')
  const [nombre, setNombre] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [rol, setRol] = useState('candidato')
  const [error, setError] = useState('')
  const [cargando, setCargando] = useState(false)

  const googleBtnRef = useRef(null)
  // Google se queda con la PRIMERA copia de handleGoogleCredential (el
  // useEffect de abajo corre una sola vez), asi que esa copia ve 'rol' y
  // 'modo' congelados en su valor inicial. Los refs no se congelan: siempre
  // hay uno solo y guarda el valor actual.
  const rolRef = useRef(rol)
  rolRef.current = rol
  const modoRef = useRef(modo)
  modoRef.current = modo

  const finalizarSesion = (data, esNuevo) => {
    localStorage.setItem('senda_token', data.token)
    localStorage.setItem('senda_usuario', JSON.stringify(data.usuario))
    onLogin(data.usuario, esNuevo)
  }

  const handleGoogleCredential = async (response) => {
    setError('')
    setCargando(true)
    try {
      const res = await fetch(`${API}/api/login-google`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ credential: response.credential, rol: rolRef.current }),
      })

      const data = await res.json()

      if (!res.ok) {
        setError(data.error || 'Algo salió mal con Google')
        return
      }

      finalizarSesion(data, modoRef.current === 'registro')
    } catch {
      setError('Sin conexión al servidor')
    } finally {
      setCargando(false)
    }
  }

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || !googleBtnRef.current) return

    let cancelado = false

    const iniciar = () => {
      if (cancelado || !window.google?.accounts?.id) return
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: handleGoogleCredential,
      })
      window.google.accounts.id.renderButton(googleBtnRef.current, {
        theme: 'outline',
        size: 'large',
        width: 342,
        text: 'continue_with',
        locale: 'es',
      })
    }

    if (window.google?.accounts?.id) {
      iniciar()
    } else {
      const intervalo = setInterval(() => {
        if (window.google?.accounts?.id) {
          clearInterval(intervalo)
          iniciar()
        }
      }, 200)
      return () => { cancelado = true; clearInterval(intervalo) }
    }
    // Una sola vez a propósito: Google guarda el callback al inicializarse y
    // los valores que cambian llegan por rolRef/modoRef (ver arriba).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleSubmit = async () => {
    setError('')

    if (modo === 'registro' && !nombre.trim()) {
      setError('Ingresá tu nombre')
      return
    }
    if (!email.trim()) {
      setError('Ingresá tu email')
      return
    }
    if (!password.trim()) {
      setError('Ingresá tu contraseña')
      return
    }

    setCargando(true)

    try {
      const endpoint = modo === 'login' ? '/api/login' : '/api/registro'
      const body = modo === 'login'
        ? { email, password }
        : { nombre, email, password, rol }

      const res = await fetch(`${API}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })

      const data = await res.json()

      if (!res.ok) {
        setError(data.error || 'Algo salió mal')
        return
      }

      finalizarSesion(data, modo === 'registro')

    } catch {
      setError('Sin conexión al servidor')
    } finally {
      setCargando(false)
    }
  }

  const cambiarModo = (nuevoModo) => {
    setModo(nuevoModo)
    setError('')
    setNombre('')
    setEmail('')
    setPassword('')
    setRol('candidato')
  }

  return (
    <div className="page-enter" style={{
      minHeight: '100svh',
      backgroundColor: 'var(--bg-deep)',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '24px 20px',
      position: 'relative',
      overflow: 'hidden',
    }}>

      {/* Glow ambiental detrás del logo */}
      <div aria-hidden="true" style={{
        position: 'absolute',
        top: '-120px',
        left: '50%',
        transform: 'translateX(-50%)',
        width: '420px',
        height: '420px',
        borderRadius: '50%',
        background: 'radial-gradient(circle, var(--mustard) 0%, transparent 70%)',
        filter: 'blur(90px)',
        opacity: 0.22,
        pointerEvents: 'none',
      }} />

      {/* Logo */}
      <div style={{ marginBottom: '48px', textAlign: 'center', position: 'relative' }}>
        <h1 style={{
          fontFamily: "'Sora', sans-serif",
          fontWeight: 700,
          fontSize: '32px',
          color: 'var(--text-primary)',
          letterSpacing: '-1px',
          marginBottom: '8px',
        }}>
          SENDA
        </h1>
        <p style={{ color: 'var(--text-muted)', fontSize: '14px' }}>
          Mercado laboral de Rosario
        </p>
      </div>

      {/* Card */}
      <div style={{
        width: '100%',
        maxWidth: '390px',
        backgroundColor: 'var(--bg-card)',
        borderRadius: 'var(--radius-card)',
        border: '1px solid var(--border-soft)',
        borderTop: '2px solid var(--mustard)',
        padding: '28px 24px',
        position: 'relative',
        boxShadow: '0 40px 80px -30px rgba(0,0,0,0.55)',
      }}>

        {/* Tabs login / registro */}
        <div style={{
          display: 'flex',
          backgroundColor: 'var(--bg-deep)',
          borderRadius: '8px',
          padding: '3px',
          marginBottom: '24px',
        }}>
          {['login', 'registro'].map(m => (
            <button
              key={m}
              onClick={() => cambiarModo(m)}
              style={{
                flex: 1,
                padding: '9px',
                borderRadius: '6px',
                border: 'none',
                cursor: 'pointer',
                fontFamily: "'Sora', sans-serif",
                fontWeight: 600,
                fontSize: '13px',
                transition: 'all 0.2s',
                backgroundColor: modo === m ? 'var(--bg-card)' : 'transparent',
                color: modo === m ? 'var(--text-primary)' : 'var(--text-muted)',
                boxShadow: modo === m ? '0 1px 4px rgba(0,0,0,0.3)' : 'none',
              }}
            >
              {m === 'login' ? 'Ingresar' : 'Registrarse'}
            </button>
          ))}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginBottom: '20px' }}>

          {/* Nombre — solo en registro */}
          {modo === 'registro' && (
            <div>
              <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
                Nombre completo
              </label>
              <input
                type="text"
                placeholder="Juan Pérez"
                value={nombre}
                onChange={e => setNombre(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && handleSubmit()}
              />
            </div>
          )}

          {/* Selector de rol — solo en registro */}
          {modo === 'registro' && (
            <div>
              <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
                Soy
              </label>
              <div style={{ display: 'flex', gap: '8px' }}>
                {[
                  { value: 'candidato', label: 'Busco trabajo' },
                  { value: 'empleador', label: 'Ofrezco trabajo' },
                ].map(r => (
                  <button
                    key={r.value}
                    onClick={() => setRol(r.value)}
                    style={{
                      flex: 1,
                      padding: '10px',
                      borderRadius: '8px',
                      border: `1.5px solid ${rol === r.value ? 'var(--mustard)' : 'var(--border-soft)'}`,
                      background: rol === r.value ? 'rgba(45,212,196,0.08)' : 'transparent',
                      color: rol === r.value ? 'var(--mustard)' : 'var(--text-muted)',
                      fontFamily: "'Sora', sans-serif",
                      fontWeight: 600,
                      fontSize: '13px',
                      cursor: 'pointer',
                      transition: 'all 0.2s',
                    }}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Email */}
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Email
            </label>
            <input
              type="email"
              placeholder="ejemplo@email.com"
              value={email}
              onChange={e => setEmail(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSubmit()}
            />
          </div>

          {/* Contraseña */}
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Contraseña {modo === 'registro' && <span style={{ color: 'var(--text-muted)', fontWeight: 400, textTransform: 'none', letterSpacing: 0 }}>(mín. 6 caracteres)</span>}
            </label>
            <input
              type="password"
              placeholder="••••••••"
              value={password}
              onChange={e => setPassword(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSubmit()}
            />
          </div>
        </div>

        {/* Error */}
        {error && (
          <div style={{
            backgroundColor: 'rgba(239,68,68,0.08)',
            border: '1px solid rgba(239,68,68,0.25)',
            borderRadius: '8px',
            padding: '12px 14px',
            color: '#f87171',
            fontSize: '13px',
            marginBottom: '16px',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
          }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ flexShrink: 0 }}>
              <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
            </svg>
            {error}
          </div>
        )}

        {/* Botón */}
        <button
          className="btn-primary"
          onClick={handleSubmit}
          disabled={cargando}
          style={{ opacity: cargando ? 0.7 : 1 }}
        >
          {cargando ? 'Cargando...' : modo === 'login' ? 'Ingresar' : 'Crear cuenta'}
        </button>

        {/* Google */}
        {GOOGLE_CLIENT_ID && (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', margin: '20px 0' }}>
              <div style={{ flex: 1, height: '1px', backgroundColor: 'var(--border-soft)' }} />
              <span style={{ color: 'var(--text-muted)', fontSize: '12px' }}>o</span>
              <div style={{ flex: 1, height: '1px', backgroundColor: 'var(--border-soft)' }} />
            </div>
            <div ref={googleBtnRef} style={{ display: 'flex', justifyContent: 'center' }} />
          </>
        )}

      </div>

      {/* Footer */}
      <p style={{ color: 'var(--text-muted)', fontSize: '12px', marginTop: '32px', textAlign: 'center' }}>
        Rosario, Santa Fe · Argentina
      </p>

    </div>
  )
}

export default Login