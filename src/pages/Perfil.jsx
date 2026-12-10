import { useEffect, useState } from 'react'
import { suscribirsePush, desuscribirsePush, estaSuscripto } from '../push.js'
import { apiFetch } from '../api'
const DATOS_INICIALES = {
  ciudad: 'Rosario, Santa Fe',
  direccion: '',
  cvNombre: '',
  cvArchivo: '',
  cvTipo: '',
  bio: '',
}

function obtenerUbicacionBase(usuario) {
  if (usuario?.ciudad) {
    return {
      ciudad: usuario.ciudad,
      direccion: usuario.direccion || '',
    }
  }

  return {
    ciudad: usuario?.ubicacion || DATOS_INICIALES.ciudad,
    direccion: '',
  }
}

function obtenerUbicacionVisible(usuario) {
  if (!usuario?.direccion) {
    return usuario?.ciudad || DATOS_INICIALES.ciudad
  }

  return `${usuario.ciudad} - ${usuario.direccion}`
}

function construirUsuario(usuario) {
  const ubicacion = obtenerUbicacionBase(usuario)

  return {
    ...DATOS_INICIALES,
    ...usuario,
    nombre: usuario?.nombre || 'Usuario',
    email: usuario?.email || 'Sin email',
    rol: usuario?.rol || 'candidato',
    ciudad: ubicacion.ciudad,
    direccion: ubicacion.direccion,
    cvNombre: usuario?.cvNombre || '',
    cvArchivo: usuario?.cvArchivo || '',
    cvTipo: usuario?.cvTipo || '',
    ubicacion: obtenerUbicacionVisible(ubicacion),
  }
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('No se pudo leer el archivo.'))
    reader.readAsDataURL(file)
  })
}

function Avatar({ iniciales, size = 72 }) {
  return (
    <div style={{
      width: size,
      height: size,
      borderRadius: '50%',
      background: 'linear-gradient(135deg, #2dd4c4 0%, #17a094 100%)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      fontFamily: "'Sora', sans-serif",
      fontWeight: 700,
      fontSize: size * 0.3,
      color: '#0a1f1f',
      flexShrink: 0,
      boxShadow: '0 0 0 3px rgba(45,212,196,0.2)',
    }}>
      {iniciales}
    </div>
  )
}

function StatCard({ number, label, helper }) {
  return (
    <div style={{
      flex: 1,
      backgroundColor: 'var(--bg-card)',
      borderRadius: 'var(--radius-card)',
      border: '1px solid var(--border-soft)',
      padding: '16px',
      textAlign: 'center',
    }}>
      <p style={{
        color: 'var(--mustard)',
        fontFamily: "'Sora', sans-serif",
        fontWeight: 700,
        fontSize: '28px',
        letterSpacing: '-1px',
        marginBottom: '4px',
      }}>
        {number}
      </p>
      <p style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>
        {label}
      </p>
      {helper && (
        <p style={{ color: 'var(--text-muted)', fontSize: '11px', marginTop: '6px' }}>
          {helper}
        </p>
      )}
    </div>
  )
}

function RolePill({ rol }) {
  const esEmpleador = rol === 'empleador'

  return (
    <span style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: '6px',
      padding: '6px 12px',
      borderRadius: '999px',
      backgroundColor: esEmpleador ? 'rgba(77,184,168,0.12)' : 'var(--mustard-dim)',
      border: `1px solid ${esEmpleador ? 'rgba(77,184,168,0.3)' : 'rgba(45,212,196,0.25)'}`,
      color: esEmpleador ? 'var(--teal)' : 'var(--mustard)',
      fontSize: '11px',
      fontFamily: "'Sora', sans-serif",
      fontWeight: 600,
      letterSpacing: '0.4px',
      textTransform: 'uppercase',
    }}>
      {esEmpleador ? 'Ofrezco trabajo' : 'Busco trabajo'}
    </span>
  )
}

function MenuItem({ label, icon, onPress, danger = false }) {
  const [pressed, setPressed] = useState(false)
  return (
    <div
      onClick={onPress}
      onMouseEnter={() => setPressed(true)}
      onMouseLeave={() => setPressed(false)}
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '15px 16px',
        backgroundColor: pressed ? 'var(--bg-card-alt)' : 'var(--bg-card)',
        borderRadius: 'var(--radius-sm)',
        border: '1px solid var(--border-soft)',
        marginBottom: '8px',
        cursor: 'pointer',
        transition: 'background 0.15s',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
        <div style={{
          width: '32px',
          height: '32px',
          borderRadius: '8px',
          backgroundColor: danger ? 'rgba(239,68,68,0.1)' : 'var(--mustard-dim)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          color: danger ? '#f87171' : 'var(--mustard)',
        }}>
          {icon}
        </div>
        <span style={{
          color: danger ? '#f87171' : 'var(--text-primary)',
          fontSize: '14px',
          fontFamily: "'Sora', sans-serif",
          fontWeight: 500,
        }}>
          {label}
        </span>
      </div>
      {!danger && (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="2">
          <polyline points="9 18 15 12 9 6"/>
        </svg>
      )}
    </div>
  )
}

function SectionLabel({ children }) {
  return (
    <p style={{
      color: 'var(--text-muted)',
      fontSize: '11px',
      fontFamily: "'Sora', sans-serif",
      fontWeight: 600,
      letterSpacing: '0.8px',
      textTransform: 'uppercase',
      marginBottom: '10px',
      marginTop: '4px',
    }}>
      {children}
    </p>
  )
}

function InfoCard({ label, value, icon }) {
  return (
    <div style={{
      backgroundColor: 'var(--bg-card)',
      borderRadius: 'var(--radius-sm)',
      border: '1px solid var(--border-soft)',
      padding: '14px 16px',
      marginBottom: '8px',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '6px' }}>
        <div style={{
          width: '28px',
          height: '28px',
          borderRadius: '8px',
          backgroundColor: 'var(--bg-card-alt)',
          color: 'var(--mustard)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}>
          {icon}
        </div>
        <span style={{
          color: 'var(--text-muted)',
          fontSize: '11px',
          fontFamily: "'Sora', sans-serif",
          fontWeight: 600,
          letterSpacing: '0.8px',
          textTransform: 'uppercase',
        }}>
          {label}
        </span>
      </div>
      <div style={{ color: 'var(--text-primary)', fontSize: '14px', lineHeight: 1.5 }}>
        {value}
      </div>
    </div>
  )
}

function EditarPerfil({ onCerrar, datos, onGuardar }) {
  const [nombre, setNombre] = useState(datos.nombre)
  const [ciudad, setCiudad] = useState(datos.ciudad)
  const [direccion, setDireccion] = useState(datos.direccion || '')
  const [cvNombre, setCvNombre] = useState(datos.cvNombre || '')
  const [cvArchivo, setCvArchivo] = useState(datos.cvArchivo || '')
  const [cvTipo, setCvTipo] = useState(datos.cvTipo || '')
  const [bio, setBio] = useState(datos.bio || '')
  const [errorCv, setErrorCv] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [errorGuardado, setErrorGuardado] = useState('')

  const manejarCv = async (event) => {
    const archivo = event.target.files?.[0]

    if (!archivo) return

    if (archivo.size > 2 * 1024 * 1024) {
      setErrorCv('El CV debe pesar menos de 2 MB.')
      event.target.value = ''
      return
    }

    try {
      const archivoBase64 = await fileToDataUrl(archivo)
      setCvNombre(archivo.name)
      setCvArchivo(archivoBase64)
      setCvTipo(archivo.type || 'application/octet-stream')
      setErrorCv('')
    } catch {
      setErrorCv('No se pudo cargar el CV.')
    }

    event.target.value = ''
  }

  return (
    <div style={{
      position: 'fixed',
      inset: 0,
      backgroundColor: 'rgba(0,0,0,0.7)',
      zIndex: 200,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      padding: '20px',
      overflowY: 'auto',
    }}>
      <div style={{
        backgroundColor: 'var(--bg-card)',
        borderRadius: '20px',
        border: '1px solid var(--border)',
        padding: '24px 20px 32px',
        width: '100%',
        maxWidth: '390px',
        animation: 'fadeIn 0.2s ease',
      }}>
        <style>{`@keyframes fadeIn { from { opacity: 0; transform: scale(0.97); } to { opacity: 1; transform: scale(1); } }`}</style>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
          <h2 style={{ color: 'var(--text-primary)', fontFamily: "'Sora', sans-serif", fontSize: '17px', fontWeight: 600 }}>
            Editar perfil
          </h2>
          <button onClick={onCerrar} style={{ background: 'transparent', border: 'none', color: 'var(--text-muted)', cursor: 'pointer', padding: '4px' }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
            </svg>
          </button>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginBottom: '20px' }}>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Nombre completo
            </label>
            <input value={nombre} onChange={e => setNombre(e.target.value)} />
          </div>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Email
            </label>
            <input value={datos.email} disabled />
          </div>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Ciudad
            </label>
            <input value={ciudad} onChange={e => setCiudad(e.target.value)} />
          </div>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Dirección opcional
            </label>
            <input value={direccion} onChange={e => setDireccion(e.target.value)} placeholder="Calle y altura" />
          </div>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              CV
            </label>
            <label style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px',
              minHeight: '46px',
              borderRadius: '14px',
              border: '1px dashed var(--border)',
              backgroundColor: 'var(--bg-card-alt)',
              color: 'var(--text-primary)',
              fontSize: '14px',
              cursor: 'pointer',
              padding: '0 14px',
            }}>
              <input type="file" accept=".pdf,.doc,.docx,application/pdf,.doc,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={manejarCv} style={{ display: 'none' }} />
              <span>{cvNombre ? 'Reemplazar CV' : 'Cargar CV'}</span>
            </label>
            {cvNombre && (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', marginTop: '8px' }}>
                <span style={{ color: 'var(--text-secondary)', fontSize: '13px', wordBreak: 'break-word' }}>{cvNombre}</span>
                <button
                  type="button"
                  onClick={() => {
                    setCvNombre('')
                    setCvArchivo('')
                    setCvTipo('')
                    setErrorCv('')
                  }}
                  style={{
                    border: 'none',
                    background: 'transparent',
                    color: '#f87171',
                    cursor: 'pointer',
                    fontSize: '13px',
                    padding: 0,
                  }}
                >
                  Quitar
                </button>
              </div>
            )}
            {errorCv && (
              <p style={{ color: '#f87171', fontSize: '12px', marginTop: '8px' }}>{errorCv}</p>
            )}
          </div>
          <div>
            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
              Contanos tu experiencia (o pegá tu LinkedIn)
            </label>
            <textarea
              value={bio}
              onChange={e => setBio(e.target.value)}
              placeholder="Ej: 3 años como administrativa contable, manejo de Excel avanzado, atención al cliente..."
              rows={4}
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
            />
            <p style={{ color: 'var(--text-muted)', fontSize: '11px', marginTop: '6px', lineHeight: 1.4 }}>
              Cuanto más contás, mejores las recomendaciones que te mostramos.
            </p>
          </div>
        </div>

        <button
          className="btn-primary"
          disabled={guardando}
          style={{ opacity: guardando ? 0.75 : 1 }}
          onClick={async () => {
            const ciudadLimpia = ciudad.trim() || DATOS_INICIALES.ciudad
            const direccionLimpia = direccion.trim()

            setGuardando(true)
            setErrorGuardado('')

            try {
              await onGuardar({
                nombre,
                ciudad: ciudadLimpia,
                direccion: direccionLimpia,
                ubicacion: direccionLimpia ? `${ciudadLimpia} - ${direccionLimpia}` : ciudadLimpia,
                cvNombre,
                cvArchivo,
                cvTipo,
                bio: bio.trim(),
              })
              onCerrar()
            } catch (error) {
              setErrorGuardado(error.message || 'No se pudo guardar el perfil.')
            } finally {
              setGuardando(false)
            }
          }}
        >
          {guardando ? 'Guardando...' : 'Guardar cambios'}
        </button>
        {errorGuardado && (
          <p style={{ color: '#f87171', fontSize: '12px', marginTop: '10px' }}>{errorGuardado}</p>
        )}
      </div>
    </div>
  )
}

function Perfil({ usuario: usuarioProp, onLogout, onUpdateUser }) {
  const [usuario, setUsuario] = useState(() => construirUsuario(usuarioProp))
  const [editando, setEditando] = useState(false)
  const [stats, setStats] = useState({
    principal: 0,
    principalLabel: 'Postulaciones',
    secondary: 0,
    secondaryLabel: 'Actividad',
  })
  const [cargandoStats, setCargandoStats] = useState(true)
  const [notifSuscripto, setNotifSuscripto] = useState(false)
  const [notifCargando, setNotifCargando] = useState(false)

  useEffect(() => {
    setUsuario(construirUsuario(usuarioProp))
  }, [usuarioProp])

  useEffect(() => {
    estaSuscripto().then(setNotifSuscripto)
  }, [])

  const alternarNotificaciones = async () => {
    setNotifCargando(true)
    if (notifSuscripto) {
      await desuscribirsePush()
      setNotifSuscripto(false)
    } else {
      const resultado = await suscribirsePush()
      if (resultado.ok) {
        setNotifSuscripto(true)
      } else if (resultado.error === 'ios-sin-instalar') {
        alert('En iPhone, agregá Senda a tu pantalla de inicio (compartir → "Agregar a inicio") para poder activar las notificaciones.')
      } else if (resultado.error === 'permiso-denegado') {
        alert('Bloqueaste el permiso de notificaciones del navegador. Podés habilitarlo desde la configuración del sitio.')
      }
    }
    setNotifCargando(false)
  }

  useEffect(() => {
    let cancelado = false

    const cargarStats = async () => {
      setCargandoStats(true)

      try {
        if (usuarioProp?.rol === 'empleador') {
          const [respPostulaciones, respEmpleos] = await Promise.all([
            apiFetch(`/api/postulaciones/empleador/${usuarioProp.id}`),
            apiFetch(`/api/empleos/empleador/${usuarioProp.id}`),
          ])
          const postulaciones = await respPostulaciones.json()
          const empleos = await respEmpleos.json()

          if (cancelado) return

          const misEmpleos = Array.isArray(empleos) ? empleos : []
          const aceptadas = (Array.isArray(postulaciones) ? postulaciones : []).filter(
            postulacion => postulacion.estado === 'aceptado'
          )

          setStats({
            principal: misEmpleos.length,
            principalLabel: 'Publicadas',
            secondary: aceptadas.length,
            secondaryLabel: 'Contrataciones',
          })
          setCargandoStats(false)
          return
        }

        const response = await apiFetch(`/api/postulaciones/candidato/${usuarioProp.id}`)
        const postulaciones = await response.json()

        if (cancelado) return

        const lista = Array.isArray(postulaciones) ? postulaciones : []
        const aceptadas = lista.filter(postulacion => postulacion.estado === 'aceptado')

        setStats({
          principal: lista.length,
          principalLabel: 'Postulaciones',
          secondary: aceptadas.length,
          secondaryLabel: 'Actividad',
        })
      } catch {
        if (!cancelado) {
          setStats({
            principal: 0,
            principalLabel: usuarioProp?.rol === 'empleador' ? 'Publicadas' : 'Postulaciones',
            secondary: 0,
            secondaryLabel: usuarioProp?.rol === 'empleador' ? 'Contrataciones' : 'Actividad',
          })
        }
      }

      if (!cancelado) {
        setCargandoStats(false)
      }
    }

    if (usuarioProp?.id) {
      cargarStats()
    }

    return () => {
      cancelado = true
    }
  }, [usuarioProp])

  const iniciales = usuario.nombre.split(' ').map(p => p[0]).join('').slice(0, 2).toUpperCase()
  const ubicacionVisible = obtenerUbicacionVisible(usuario)

  return (
    <div className="page-enter" style={{ paddingBottom: '100px' }}>

      {/* Header */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        padding: '20px 20px 0',
        marginBottom: '24px',
      }}>
        <span style={{
          fontFamily: "'Sora', sans-serif",
          fontWeight: 700,
          fontSize: '20px',
          color: 'var(--text-primary)',
          letterSpacing: '-0.5px',
        }}>
          SENDA
        </span>
      </div>

      <div style={{ padding: '0 20px' }}>

        {/* Avatar + Nombre */}
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', marginBottom: '28px' }}>
          <Avatar iniciales={iniciales} size={80} />
          <h2 style={{
            color: 'var(--text-primary)',
            fontFamily: "'Sora', sans-serif",
            fontSize: '20px',
            fontWeight: 600,
            marginTop: '14px',
            marginBottom: '4px',
            letterSpacing: '-0.3px',
          }}>
            {usuario.nombre}
          </h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="2">
              <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>
            </svg>
            <p style={{ color: 'var(--text-muted)', fontSize: '13px' }}>{ubicacionVisible}</p>
          </div>
          <div style={{ marginTop: '12px' }}>
            <RolePill rol={usuario.rol} />
          </div>
        </div>

        {/* Stats */}
        {usuario.rol === 'empleador' && (
          <div style={{ display: 'flex', gap: '12px', marginBottom: '28px' }}>
            <StatCard
              number={cargandoStats ? '—' : stats.principal}
              label={stats.principalLabel}
            />
            <StatCard
              number={cargandoStats ? '—' : stats.secondary}
              label={stats.secondaryLabel}
            />
          </div>
        )}

        {/* Cuenta */}
        <SectionLabel>Mi cuenta</SectionLabel>
        <InfoCard
          label="Email"
          value={usuario.email}
          icon={
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M4 4h16v16H4z" opacity="0"/>
              <path d="M4 6h16v12H4z"/>
              <path d="m22 6-10 7L2 6"/>
            </svg>
          }
        />
        <InfoCard
          label="Perfil"
          value={usuario.rol === 'empleador' ? 'Cuenta para publicar ofertas y gestionar postulantes.' : 'Cuenta para explorar ofertas y seguir tus postulaciones.'}
          icon={
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
              <circle cx="12" cy="7" r="4"/>
            </svg>
          }
        />
        <InfoCard
          label="Ubicación"
          value={
            <>
              <span>{usuario.ciudad}</span>
              {usuario.direccion ? (
                <span style={{ display: 'block', color: 'var(--text-muted)', marginTop: '4px' }}>{usuario.direccion}</span>
              ) : null}
            </>
          }
          icon={
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>
              <circle cx="12" cy="10" r="3"/>
            </svg>
          }
        />
        <InfoCard
          label="CV"
          value={
            usuario.cvArchivo ? (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap' }}>
                <span>{usuario.cvNombre}</span>
                <a
                  href={usuario.cvArchivo}
                  download={usuario.cvNombre || 'cv'}
                  style={{
                    color: 'var(--mustard)',
                    textDecoration: 'none',
                    fontFamily: "'Sora', sans-serif",
                    fontSize: '12px',
                    fontWeight: 600,
                  }}
                >
                  Descargar
                </a>
              </div>
            ) : 'Todavía no cargaste un CV.'
          }
          icon={
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
              <path d="M14 2v6h6"/>
              <path d="M12 18v-6"/>
              <path d="m9 15 3 3 3-3"/>
            </svg>
          }
        />

        <div style={{ marginTop: '20px' }}>
          <SectionLabel>Acciones</SectionLabel>
        </div>
        <MenuItem
          label="Editar perfil"
          onPress={() => setEditando(true)}
          icon={
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>
              <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
            </svg>
          }
        />
        <MenuItem
          label={notifCargando ? 'Actualizando...' : notifSuscripto ? 'Desactivar notificaciones' : 'Activar notificaciones'}
          onPress={notifCargando ? () => {} : alternarNotificaciones}
          icon={
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/>
              <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>
            </svg>
          }
        />
        <MenuItem
          label={usuario.rol === 'empleador' ? 'Cuenta empleadora activa' : 'Cuenta candidata activa'}
          icon={
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M9 12l2 2 4-4"/>
              <circle cx="12" cy="12" r="9"/>
            </svg>
          }
          onPress={() => {}}
        />

        {/* Cerrar sesión */}
        <div style={{ marginTop: '20px' }}>
          <MenuItem
            label="Cerrar sesión"
            danger
            onPress={onLogout}
            icon={
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>
              </svg>
            }
          />
        </div>

      </div>

      {/* Modal editar */}
      {editando && (
        <EditarPerfil
          datos={usuario}
          onCerrar={() => setEditando(false)}
          onGuardar={async (nuevos) => {
            const response = await apiFetch(`/api/usuarios/${usuario.id}`, {
              method: 'PUT',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(nuevos),
            })

            const data = await response.json()

            if (!response.ok) {
              throw new Error(data.error || 'No se pudo guardar el perfil.')
            }

            setUsuario(construirUsuario(data.usuario))
            onUpdateUser?.(data.usuario)
          }}
        />
      )}
    </div>
  )
}

export default Perfil