import { useState, useEffect, useRef } from 'react'
import { apiFetch, registrarContacto } from '../api'

function formatearFecha(fechaISO) {
  if (!fechaISO) return null
  const fecha = new Date(fechaISO)
  if (isNaN(fecha)) return null

  const diffHoras = (Date.now() - fecha.getTime()) / (1000 * 60 * 60)
  if (diffHoras < 24) return 'Hoy'
  const diffDias = Math.floor(diffHoras / 24)
  if (diffDias === 1) return 'Ayer'
  if (diffDias < 30) return `Hace ${diffDias} días`
  return fecha.toLocaleDateString('es-AR', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

const RUBRO_COLORS = {
  'Gastronomía':    '#E07B5D',
  'Ventas':         '#5DCAA5',
  'Construcción':   '#C8963E',
  'Diseño':         '#9B7FD4',
  'Tecnología':     '#4A90D9',
  'Administración': '#6BAED6',
  'Limpieza':       '#74C0B8',
  'Cuidados':       '#E88FA0',
  'Transporte':     '#F0A050',
  'Marketing':      '#D4727A',
  'Servicios':      '#7DB87D',
}

function JobCard({ job, animIndex = 0, onCalificar, onPostular, onRequireAuth, usuario, meGustaInicial = false, onToggleFavorito, defaultAbierto = false, onClose }) {
  const [hovered, setHovered] = useState(null)
  const [abierto, setAbierto] = useState(defaultAbierto)
  const esOfertaImportada = job.fuente === 'ia' || job.fuente === 'parser'
  const puedeCalificar = typeof onCalificar === 'function'
  const rubroColor = RUBRO_COLORS[job.rubro] || 'var(--border-soft)'
  const [meGusta, setMeGusta] = useState(meGustaInicial)
  const fueAbierto = useRef(false)

  useEffect(() => {
    setMeGusta(meGustaInicial)
  }, [meGustaInicial])

  const toggleFavorito = async (e) => {
    e.stopPropagation()
    if (onRequireAuth) { onRequireAuth(); return }
    const nuevo = !meGusta
    setMeGusta(nuevo)
    onToggleFavorito?.(job.id, nuevo)
    // apiFetch no lanza ante un error del servidor: sin mirar res.ok, un
    // favorito que no se guardo quedaba marcado como guardado.
    try {
      const res = nuevo
        ? await apiFetch(`/api/favoritos`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ empleo_id: job.id }),
          })
        : await apiFetch(`/api/favoritos/${usuario.id}/${job.id}`, { method: 'DELETE' })
      if (!res.ok) throw new Error(`favoritos ${res.status}`)
    } catch {
      setMeGusta(!nuevo)
      onToggleFavorito?.(job.id, !nuevo)
    }
  }

  const getBadge = () => {
    if (job.badge === 'nuevo') return <span className="badge badge-new">Nuevo</span>
    if (job.badge === 'comercio') return <span className="badge badge-commerce">Comercio</span>
    return null
  }

  const getRubroBadge = () => {
    if (!job.rubro || !RUBRO_COLORS[job.rubro]) return null
    return (
      <span style={{
        fontSize: '11px',
        padding: '2px 8px',
        borderRadius: '20px',
        backgroundColor: `${rubroColor}26`,
        color: rubroColor,
        fontWeight: 500,
        whiteSpace: 'nowrap',
        flexShrink: 0,
      }}>
        {job.rubro}
      </span>
    )
  }

  const getWhatsappHref = () => {
    if (!job.contacto_telefono) return null
    const numero = String(job.contacto_telefono).replace(/\D/g, '')
    return `https://wa.me/54${numero}`
  }

  const renderBoton = () => {
    if (esOfertaImportada) {
      const waHref = getWhatsappHref()
      const mailHref = job.contacto_email ? `https://mail.google.com/mail/?view=cm&to=${job.contacto_email}` : null
      if (!waHref && !mailHref) return null
      const label = waHref ? '📲 Contactar por WhatsApp' : '✉️ Enviar email'
      const btnStyle = {
        display: 'block', width: '100%', padding: '10px',
        backgroundColor: waHref ? '#1D9E75' : 'rgba(77,184,168,0.15)',
        color: '#e8f0ee',
        border: 'none', borderRadius: 'var(--radius-sm)',
        fontFamily: "'Sora', sans-serif", fontWeight: 600,
        fontSize: '13px', cursor: 'pointer',
        textAlign: 'center', textDecoration: 'none', boxSizing: 'border-box',
      }
      if (onRequireAuth) {
        return (
          <button style={btnStyle} onClick={onRequireAuth}>{label}</button>
        )
      }
      return (
        <a href={waHref || mailHref} target="_blank" rel="noreferrer" style={btnStyle}
          onClick={() => registrarContacto(job.id, waHref ? 'whatsapp' : 'email')}>
          {label}
        </a>
      )
    }

    if (job.empleador_id) {
      const esPropiaOferta = usuario?.id != null && String(usuario.id) === String(job.empleador_id)
      if (esPropiaOferta) return null

      return (
        <button
          onClick={() => onPostular(job.id)}
          style={{
            width: '100%', padding: '10px',
            backgroundColor: 'var(--mustard)', color: '#0a1f1f',
            border: 'none', borderRadius: 'var(--radius-sm)',
            fontFamily: "'Sora', sans-serif", fontWeight: 600,
            fontSize: '13px', cursor: 'pointer',
          }}
        >
          Postularme
        </button>
      )
    }

    return null
  }

  const renderEstrellas = (tamano, valorBase = 0, detenerClick = false) => (
    <div style={{ display: 'flex', gap: '2px' }}>
      {[1, 2, 3, 4, 5].map(star => {
        const activa = star <= (hovered ?? valorBase)

        if (!puedeCalificar) {
          return (
            <span
              key={star}
              style={{
                fontSize: tamano,
                padding: '2px',
                opacity: activa ? 1 : 0.2,
                color: 'var(--mustard)',
              }}
            >★</span>
          )
        }

        return (
          <button
            key={star}
            onClick={e => {
              if (detenerClick) e.stopPropagation()
              onCalificar(job.id, star)
            }}
            onMouseEnter={() => setHovered(star)}
            onMouseLeave={() => setHovered(null)}
            style={{
              backgroundColor: 'transparent', border: 'none', cursor: 'pointer',
              fontSize: tamano, padding: '2px',
              opacity: activa ? 1 : 0.25,
              transition: 'opacity 0.15s',
            }}
          >★</button>
        )
      })}
    </div>
  )

  // ── Vista compacta (por defecto) ──────────────────────────────────────────
  if (!abierto) {
    return (
      <div
        onClick={() => { fueAbierto.current = true; setAbierto(true) }}
        className={fueAbierto.current ? '' : 'card-enter'}
        style={{
          backgroundColor: 'var(--bg-card)', padding: '16px',
          borderRadius: 'var(--radius-card)', marginBottom: '10px',
          boxShadow: 'var(--shadow-card)', border: '1px solid var(--border-soft)',
          borderLeft: '3px solid #4db8a8', transition: 'transform 0.15s',
          cursor: 'pointer',
          animationDelay: `${Math.min(animIndex, 10) * 0.05}s`,
        }}
        onMouseEnter={e => e.currentTarget.style.transform = 'translateY(-1px)'}
        onMouseLeave={e => e.currentTarget.style.transform = 'translateY(0)'}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px' }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
              <h3 style={{
                margin: 0, color: 'var(--text-primary)', fontSize: '15px',
                fontFamily: "'Sora', sans-serif", fontWeight: 600,
                whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
              }}>
                {job.puesto}
              </h3>
              {getBadge()}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginBottom: '8px' }}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" strokeWidth="2">
                <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>
                <circle cx="12" cy="10" r="3"/>
              </svg>
              <span style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>
                Rosario · {job.barrio || 'Sin barrio'}
                {formatearFecha(job.fecha_publicacion) && ` · ${formatearFecha(job.fecha_publicacion)}`}
              </span>
            </div>
            {job.paga && job.paga !== 'No especificada' && (
              <p style={{ color: 'var(--mustard)', fontFamily: "'Sora', sans-serif", fontWeight: 600, fontSize: '14px', margin: 0 }}>
                {job.paga}
              </p>
            )}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '6px' }}>
            <button
              onClick={toggleFavorito}
              style={{
                background: 'none', border: 'none', cursor: 'pointer',
                fontSize: '16px', padding: '2px',
                color: meGusta ? '#E07B5D' : 'var(--text-muted)',
                opacity: meGusta ? 1 : 0.4,
                transition: 'all 0.15s',
              }}
            >♥</button>
            {getRubroBadge()}
            {job.estrellas != null ? (
              <>
                {renderEstrellas('14px', job.estrellas, true)}
                <span style={{ color: 'var(--text-muted)', fontSize: '10px' }}>{job.estrellas}/5</span>
              </>
            ) : (
              renderEstrellas('14px', 0, true)
            )}
          </div>
        </div>
      </div>
    )
  }

  // ── Vista expandida (detalle) ─────────────────────────────────────────────
  return (
    <div style={{
      backgroundColor: 'var(--bg-card)', borderRadius: 'var(--radius-card)',
      marginBottom: '10px', boxShadow: 'var(--shadow-card)',
      border: '1px solid var(--border-soft)', borderLeft: '3px solid #4db8a8',
      overflow: 'hidden',
    }}>
      {/* Header con botón de cerrar */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '14px 16px', borderBottom: '1px solid var(--border-soft)',
      }}>
        <button
          onClick={() => { setAbierto(false); onClose?.() }}
          style={{
            background: 'rgba(77,184,168,0.12)', border: 'none', borderRadius: '50%',
            width: '28px', height: '28px', cursor: 'pointer', color: '#4db8a8',
            fontSize: '16px', display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}
        >‹</button>
        <span style={{ color: 'var(--text-secondary)', fontSize: '12px' }}>Detalle de oferta</span>
        <div style={{ width: '28px' }} />
      </div>

      <div style={{ padding: '16px' }}>
        {/* Título y paga */}
        <h2 style={{
          margin: '0 0 6px', color: 'var(--text-primary)',
          fontSize: '17px', fontFamily: "'Sora', sans-serif", fontWeight: 600,
        }}>
          {job.puesto}
        </h2>
        {job.paga && job.paga !== 'No especificada' && (
          <p style={{ color: 'var(--mustard)', fontWeight: 600, fontSize: '15px', margin: '0 0 14px' }}>
            {job.paga}
          </p>
        )}

        {/* Info rápida */}
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '14px' }}>
          {job.barrio && (
            <span style={{
              fontSize: '11px', padding: '3px 8px', borderRadius: '10px',
              background: 'rgba(77,184,168,0.12)', color: '#4db8a8',
            }}>
              📍 {job.barrio}
            </span>
          )}
          {formatearFecha(job.fecha_publicacion) && (
            <span style={{
              fontSize: '11px', padding: '3px 8px', borderRadius: '10px',
              background: 'rgba(125,168,160,0.1)', color: 'var(--text-secondary)',
            }}>
              🕐 {formatearFecha(job.fecha_publicacion)}
            </span>
          )}
          <span style={{
            fontSize: '11px', padding: '3px 8px', borderRadius: '10px',
            background: 'rgba(125,168,160,0.1)', color: 'var(--text-secondary)',
          }}>
            {esOfertaImportada ? 'Grupo de WhatsApp' : 'Publicado en Senda'}
          </span>
        </div>

        {/* Descripción */}
        {job.descripcion && (
          <>
            <div style={{ height: '1px', background: 'var(--border-soft)', margin: '12px 0' }} />
            <p style={{ fontSize: '10px', color: 'var(--text-muted)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: '8px' }}>
              Descripción
            </p>
            <p style={{ color: 'var(--text-secondary)', fontSize: '13px', lineHeight: 1.6, margin: 0 }}>
              {job.descripcion}
            </p>
          </>
        )}

        {/* Mensaje original */}
        {job.mensaje_original && !job.imagen_url && (
          <>
            <div style={{ height: '1px', background: 'var(--border-soft)', margin: '14px 0' }} />
            <p style={{ fontSize: '10px', color: 'var(--text-muted)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: '8px' }}>
              Mensaje original
            </p>
            <p style={{ color: 'var(--text-secondary)', fontSize: '12px', lineHeight: 1.7, margin: 0, whiteSpace: 'pre-wrap' }}>
              {job.mensaje_original}
            </p>
          </>
        )}

        {/* Flyer original */}
        {job.imagen_url && (
          <>
            <div style={{ height: '1px', background: 'var(--border-soft)', margin: '14px 0' }} />
            <p style={{ fontSize: '10px', color: 'var(--text-muted)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: '8px' }}>
              Flyer original
            </p>
            <img
              src={job.imagen_url}
              alt="Flyer de la oferta"
              style={{
                width: '100%',
                borderRadius: 'var(--radius-sm)',
                border: '1px solid var(--border-soft)',
              }}
            />
          </>
        )}

        {/* Estrellas */}
        <div style={{ height: '1px', background: 'var(--border-soft)', margin: '14px 0' }} />
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
            {puedeCalificar ? 'Calificá esta oferta' : 'Valoración de la oferta'}
          </span>
          {renderEstrellas('16px', job.estrellas ?? 0)}
        </div>

        {/* Botón de contacto */}
        {(() => { const b = renderBoton(); return b ? <div style={{ marginTop: '14px' }}>{b}</div> : null })()}
      </div>
    </div>
  )
}

export default JobCard