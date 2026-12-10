import { useState, useEffect, useCallback } from 'react'
import { createPortal } from 'react-dom'
import { toast } from '../toast'
import { apiFetch } from '../api'
import { postularse } from '../postular'
import Filas, { IconoRubro } from '../components/FilasEmpleo'
import DetalleOferta from '../components/DetalleOferta'
import OfertasExternas from '../components/OfertasExternas'
import { cambiarFavoritoExterno, cargarFavoritosExternos } from '../favoritosExternos'
import './explorar.css'
import './postulaciones.css'

const RUBROS = ['Gastronomía', 'Ventas', 'Construcción', 'Diseño', 'Tecnología', 'Administración', 'Limpieza', 'Cuidados', 'Transporte', 'Marketing', 'Servicios', 'Industria', 'Producción', 'Agro', 'Salud', 'Técnico', 'Seguridad']

const ESTADOS = {
  enviado: 'Enviado',
  visto: 'Visto',
  aceptado: 'Aceptado',
  rechazado: 'Rechazado',
}

function Badge({ estado }) {
  return <span className={`pos-estado ${ESTADOS[estado] ? estado : 'otro'}`}>{ESTADOS[estado] || 'Guardado'}</span>
}

function Seccion({ titulo, cantidad }) {
  return (
    <div className="exp-sec">
      <h2>{titulo}</h2>
      {cantidad !== undefined && <span>{cantidad}</span>}
    </div>
  )
}

function EmptyState({ titulo = 'Sin postulaciones', mensaje }) {
  return (
    <div className="pos-vacio">
      <span className="pos-vacio-ico" aria-hidden="true">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <path d="M14 2v6h6" />
        </svg>
      </span>
      <p className="pos-vacio-t">{titulo}</p>
      <p>{mensaje}</p>
    </div>
  )
}

const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`

const Cargando = () => <div className="exp-estado">Cargando…</div>

// Pestañas con el mismo formato que los filtros de Explorar.
function Pestanas({ opciones, activa, onCambiar }) {
  return (
    <div className="exp-chips pos-tabs" role="tablist">
      {opciones.map(o => (
        <button
          key={o.id}
          role="tab"
          aria-selected={activa === o.id}
          className={`exp-chip${activa === o.id ? ' on' : ''}`}
          onClick={() => onCambiar(o.id)}
        >
          {o.label}
          {o.cantidad !== undefined && <span className="n">{o.cantidad}</span>}
        </button>
      ))}
    </div>
  )
}

function BloqueValoracion({ postulacion, onCalificada }) {
  const [hovered, setHovered] = useState(null)
  const [guardando, setGuardando] = useState(false)

  if (postulacion.estado !== 'aceptado' || !postulacion.empleos?.id) {
    return null
  }

  const valorActual = postulacion.empleos?.estrellas ?? 0

  const calificar = async (stars) => {
    setGuardando(true)
    try {
      const res = await apiFetch(`/api/empleos/${postulacion.empleos.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ estrellas: stars }),
      })
      const data = await res.json()

      if (!res.ok) {
        toast(data.error || 'No se pudo guardar la valoración', 'error')
        return
      }

      onCalificada(postulacion.id, stars)
    } catch {
      toast('Sin conexión al servidor', 'error')
    } finally {
      // En finally: con el return de arriba quedaba "Guardando…" para siempre.
      setGuardando(false)
    }
  }

  return (
    <div className="pos-valorar">
      <span>{guardando ? 'Guardando valoración…' : 'Valorá esta contratación'}</span>
      <div className="pos-estrellas">
        {[1, 2, 3, 4, 5].map(star => (
          <button
            key={star}
            aria-label={`${star} de 5 estrellas`}
            className={star <= (hovered ?? valorActual) ? 'on' : ''}
            onClick={() => calificar(star)}
            onMouseEnter={() => setHovered(star)}
            onMouseLeave={() => setHovered(null)}
            disabled={guardando}
          >★</button>
        ))}
      </div>
    </div>
  )
}

// ─── ACCIONES EMPLEADOR ────────────────────────────────────────

function AccionesEmpleador({ postulacion, onCambioEstado }) {
  const [loading, setLoading] = useState(false)

  const cambiarEstado = async (nuevoEstado) => {
    setLoading(true)
    try {
      const res = await apiFetch(`/api/postulaciones/${postulacion.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ estado: nuevoEstado })
      })
      // apiFetch no lanza ante un error del servidor: sin mirar res.ok la
      // tarjeta mostraba "Aceptado" aunque no se hubiera guardado.
      if (!res.ok) throw new Error(`postulaciones ${res.status}`)
      onCambioEstado(postulacion.id, nuevoEstado)
    } catch (e) {
      console.error(e)
      toast('No se pudo actualizar la postulación. Probá de nuevo.', 'error')
    }
    setLoading(false)
  }

  if (postulacion.estado === 'aceptado' || postulacion.estado === 'rechazado') return null

  return (
    <div className="pos-acciones">
      <button className="pos-btn si" onClick={() => cambiarEstado('aceptado')} disabled={loading}>
        {loading ? 'Guardando…' : 'Aceptar'}
      </button>
      <button className="pos-btn" onClick={() => cambiarEstado('rechazado')} disabled={loading}>Rechazar</button>
    </div>
  )
}

// ─── CARD CANDIDATO ────────────────────────────────────────────

function CardCandidato({ p, onCambioEstado }) {
  return (
    <article className="pos-card">
      <div className="pos-card-cab">
        <span className="pos-inicial" aria-hidden="true">{p.usuarios?.nombre?.charAt(0).toUpperCase() || '?'}</span>
        <div className="pos-card-txt">
          <h3>{p.usuarios?.nombre || 'Candidato'}</h3>
        </div>
        <Badge estado={p.estado} />
      </div>
      <p className="pos-card-linea">Se postuló a <b>{p.empleos?.puesto || '—'}</b></p>
      {p.usuarios?.email && <p className="pos-card-linea pos-mail">{p.usuarios.email}</p>}
      <AccionesEmpleador postulacion={p} onCambioEstado={onCambioEstado} />
    </article>
  )
}

// ─── VISTA CANDIDATO ───────────────────────────────────────────

function VistaCandidato({ usuario }) {
  const [postulaciones, setPostulaciones] = useState([])
  const [guardados, setGuardados] = useState([])
  const [guardadosExt, setGuardadosExt] = useState([])
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('postulaciones')
  const [detalle, setDetalle] = useState(null)

  const cargarPostulaciones = useCallback(() =>
    apiFetch(`/api/postulaciones/candidato/${usuario.id}`)
      .then(res => res.json())
      .then(data => setPostulaciones(Array.isArray(data) ? data : []))
      .catch(() => {})
      .finally(() => setLoading(false))
  , [usuario.id])

  useEffect(() => { cargarPostulaciones() }, [cargarPostulaciones])

  useEffect(() => {
    apiFetch(`/api/favoritos/${usuario.id}`)
      .then(res => res.json())
      .then(data => setGuardados(Array.isArray(data) ? data : []))
      .catch(() => {})
  }, [usuario.id])

  useEffect(() => { cargarFavoritosExternos().then(setGuardadosExt) }, [usuario.id])

  // Quitar una oferta de otra fuente de guardados (acá sólo se puede quitar).
  const quitarGuardadoExterno = async (oferta) => {
    const antes = guardadosExt
    setGuardadosExt(prev => prev.filter(o => o.id !== oferta.id))
    if (!(await cambiarFavoritoExterno(oferta.id, false))) {
      setGuardadosExt(antes)
      toast('No se pudo quitar de guardados. Probá de nuevo.', 'error')
    }
  }

  // El corazón se marca al instante; si el servidor no lo guarda, la lista
  // vuelve a como estaba (antes desaparecia igual y reaparecia al recargar).
  const alternarGuardado = async (job) => {
    const antes = guardados
    const estaba = guardados.some(g => g.id === job.id)
    setGuardados(prev => estaba ? prev.filter(g => g.id !== job.id) : [job, ...prev])
    try {
      const res = estaba
        ? await apiFetch(`/api/favoritos/${usuario.id}/${job.id}`, { method: 'DELETE' })
        : await apiFetch('/api/favoritos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ empleo_id: job.id }),
          })
      if (!res.ok) throw new Error(`favoritos ${res.status}`)
    } catch {
      setGuardados(antes)
      toast(estaba ? 'No se pudo quitar de guardados. Probá de nuevo.' : 'No se pudo guardar. Probá de nuevo.', 'error')
    }
  }

  // Las postulaciones viejas pueden apuntar a una oferta ya borrada.
  const abrirPostulacion = (p) => {
    if (!p.empleos?.id) { toast('Esta oferta ya no está disponible.', 'info'); return }
    setDetalle(p.empleos)
  }

  const postularDesdeDetalle = async (empleoId) => {
    if (await postularse(empleoId)) cargarPostulaciones()
  }

  const handleCalificada = (postulacionId, stars) => {
    setPostulaciones(prev =>
      prev.map(p =>
        p.id === postulacionId
          ? { ...p, empleos: { ...p.empleos, estrellas: stars } }
          : p
      )
    )
  }

  if (loading) return <Cargando />

  return (
    <>
      <h1 className="pos-titulo">Mis postulaciones</h1>
      <Pestanas
        activa={tab}
        onCambiar={setTab}
        opciones={[
          { id: 'postulaciones', label: 'Postulaciones', cantidad: postulaciones.length },
          { id: 'guardados', label: 'Guardados', cantidad: guardados.length + guardadosExt.length },
        ]}
      />

      {tab === 'guardados' ? (
        guardados.length + guardadosExt.length === 0 ? (
          <EmptyState titulo="Sin guardados" mensaje="Tocá el corazón de una oferta para guardarla y verla acá." />
        ) : (
          <>
            {guardados.length > 0 && (
              <>
                <Seccion titulo="Guardados" cantidad={plural(guardados.length, 'trabajo', 'trabajos')} />
                <Filas empleos={guardados} onSelect={setDetalle} favoritos={guardados.map(g => g.id)} onFavorito={alternarGuardado} />
              </>
            )}
            {guardadosExt.length > 0 && (
              <>
                <Seccion titulo="De otras fuentes" cantidad={plural(guardadosExt.length, 'trabajo', 'trabajos')} />
                <OfertasExternas ofertas={guardadosExt} guardados={guardadosExt.map(o => o.id)} onFavorito={quitarGuardadoExterno} />
              </>
            )}
          </>
        )
      ) : postulaciones.length === 0 ? (
        <EmptyState mensaje="Explorá ofertas y postulate para verlas acá." />
      ) : (
        <>
          <Seccion titulo="En curso" cantidad={plural(postulaciones.length, 'postulación', 'postulaciones')} />
          <div className="exp-filas">
            {postulaciones.map(p => {
              const paga = p.empleos?.paga && p.empleos.paga !== 'No especificada' ? p.empleos.paga : null
              return (
                <div key={p.id} className="pos-fila">
                  <div
                    className="pos-fila-cab"
                    role="button"
                    tabIndex={0}
                    aria-label={`Ver ${p.empleos?.puesto || 'la oferta'}`}
                    onClick={() => abrirPostulacion(p)}
                    onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); abrirPostulacion(p) } }}
                  >
                    <IconoRubro rubro={p.empleos?.rubro} />
                    <span className="t">{p.empleos?.puesto || 'Puesto no disponible'}</span>
                    <span className="m">{[p.empleos?.barrio || 'Rosario', paga].filter(Boolean).join(' · ')}</span>
                    <Badge estado={p.estado} />
                  </div>
                  <BloqueValoracion postulacion={p} onCalificada={handleCalificada} />
                </div>
              )
            })}
          </div>
        </>
      )}

      {detalle && (
        <DetalleOferta
          job={detalle}
          usuario={usuario}
          guardado={guardados.some(g => g.id === detalle.id)}
          onFavorito={alternarGuardado}
          onPostular={postularDesdeDetalle}
          postulado={postulaciones.some(p => p.empleos?.id === detalle.id)}
          onClose={() => setDetalle(null)}
        />
      )}
    </>
  )
}

// ─── EDICIÓN DE OFERTAS (EMPLEADOR) ─────────────────────────────

function EditarEmpleoModal({ empleo, onCerrar, onGuardar }) {
  const [puesto, setPuesto] = useState(empleo.puesto || '')
  const [barrio, setBarrio] = useState(empleo.barrio || '')
  const [paga, setPaga] = useState(empleo.paga || '')
  const [rubro, setRubro] = useState(empleo.rubro || '')
  const [jornada, setJornada] = useState(empleo.jornada || '')
  const [descripcion, setDescripcion] = useState(empleo.descripcion || '')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')

  const guardar = async () => {
    if (!puesto.trim()) {
      setError('El puesto es obligatorio')
      return
    }
    setGuardando(true)
    setError('')
    try {
      await onGuardar({ puesto: puesto.trim(), barrio: barrio.trim(), paga: paga.trim(), rubro, jornada, descripcion })
      onCerrar()
    } catch (e) {
      setError(e.message || 'No se pudo guardar la oferta.')
    } finally {
      setGuardando(false)
    }
  }

  // En <body>, por el mismo motivo que DetalleOferta: la pantalla anima con
  // transform y eso dejaba la hoja debajo de la barra de navegación.
  return createPortal(
    <div className="pos-modal" role="dialog" aria-modal="true" aria-labelledby="editar-oferta-titulo">
      <div className="pos-hoja">
        <div className="pos-hoja-cab">
          <h2 id="editar-oferta-titulo">Editar oferta</h2>
          <button className="det-btn" aria-label="Cerrar" onClick={onCerrar}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="pos-campos">
          <label className="pos-campo">
            <span>Puesto</span>
            <input value={puesto} onChange={e => setPuesto(e.target.value)} />
          </label>
          <label className="pos-campo">
            <span>Barrio</span>
            <input value={barrio} onChange={e => setBarrio(e.target.value)} />
          </label>
          <label className="pos-campo">
            <span>Remuneración</span>
            <input value={paga} onChange={e => setPaga(e.target.value)} />
          </label>
          <label className="pos-campo">
            <span>Rubro</span>
            <select value={rubro} onChange={e => setRubro(e.target.value)}>
              <option value="">Sin especificar</option>
              {RUBROS.map(r => <option key={r} value={r}>{r}</option>)}
            </select>
          </label>
          <label className="pos-campo">
            <span>Jornada</span>
            <select value={jornada} onChange={e => setJornada(e.target.value)}>
              <option value="">Sin especificar</option>
              <option value="full-time">Full-time</option>
              <option value="part-time">Part-time</option>
            </select>
          </label>
          <label className="pos-campo">
            <span>Descripción</span>
            <textarea value={descripcion} onChange={e => setDescripcion(e.target.value)} rows={4} />
          </label>
        </div>

        <button className="exp-mas" disabled={guardando} onClick={guardar}>
          {guardando ? 'Guardando…' : 'Guardar cambios'}
        </button>
        {error && <p className="pos-error" role="alert">{error}</p>}
      </div>
    </div>,
    document.body
  )
}

function CardOferta({ empleo, onEditar, onTogglePausa, onEliminar }) {
  const [loading, setLoading] = useState(false)
  const activo = empleo.activo !== false

  const togglePausa = async () => {
    setLoading(true)
    try {
      await onTogglePausa(empleo)
    } finally {
      setLoading(false)
    }
  }

  const eliminar = async () => {
    if (!window.confirm(`¿Eliminar la oferta "${empleo.puesto}"? Esta acción no se puede deshacer.`)) return
    setLoading(true)
    try {
      await onEliminar(empleo)
    } finally {
      setLoading(false)
    }
  }

  return (
    <article className={`pos-card${activo ? '' : ' pausada'}`}>
      <div className="pos-card-cab">
        <IconoRubro rubro={empleo.rubro} />
        <div className="pos-card-txt">
          <h3>{empleo.puesto}</h3>
          <p>{[empleo.barrio || 'Rosario', empleo.paga].filter(Boolean).join(' · ')}</p>
        </div>
        {!activo && <span className="pos-estado otro">Pausada</span>}
      </div>
      <div className="pos-acciones">
        <button className="pos-btn" onClick={() => onEditar(empleo)} disabled={loading}>Editar</button>
        <button className="pos-btn" onClick={togglePausa} disabled={loading}>{activo ? 'Pausar' : 'Reactivar'}</button>
        <button className="pos-btn peligro" onClick={eliminar} disabled={loading}>Eliminar</button>
      </div>
    </article>
  )
}

function MisOfertas({ usuario }) {
  const [empleos, setEmpleos] = useState([])
  const [loading, setLoading] = useState(true)
  const [editando, setEditando] = useState(null)

  useEffect(() => {
    apiFetch(`/api/empleos/empleador/${usuario.id}`)
      .then(res => res.json())
      .then(data => {
        setEmpleos(Array.isArray(data) ? data : [])
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [usuario.id])

  const guardarEdicion = async (cambios) => {
    // empleador_id acá ya no se usa para autorizar (eso lo decide el
    // Authorization header contra la sesión) — solo hace que el backend
    // reconozca esta rama como "edición de oferta" y no otra.
    const res = await apiFetch(`/api/empleos/${editando.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ empleador_id: usuario.id, ...cambios }),
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.error || 'No se pudo guardar la oferta.')
    setEmpleos(prev => prev.map(e => e.id === editando.id ? data.empleo : e))
  }

  const togglePausa = async (empleo) => {
    const res = await apiFetch(`/api/empleos/${empleo.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ empleador_id: usuario.id, activo: !(empleo.activo !== false) }),
    })
    const data = await res.json()
    if (!res.ok) {
      toast(data.error || 'No se pudo actualizar la oferta.', 'error')
      return
    }
    setEmpleos(prev => prev.map(e => e.id === empleo.id ? data.empleo : e))
  }

  const eliminar = async (empleo) => {
    const res = await apiFetch(`/api/empleos/${empleo.id}`, {
      method: 'DELETE',
    })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      toast(data.error || 'No se pudo eliminar la oferta.', 'error')
      return
    }
    setEmpleos(prev => prev.filter(e => e.id !== empleo.id))
  }

  if (loading) return <Cargando />

  return (
    <div className="pos-lista">
      {empleos.length === 0 ? (
        <EmptyState titulo="Sin ofertas" mensaje="Todavía no publicaste ninguna oferta." />
      ) : (
        empleos.map(empleo => (
          <CardOferta
            key={empleo.id}
            empleo={empleo}
            onEditar={setEditando}
            onTogglePausa={togglePausa}
            onEliminar={eliminar}
          />
        ))
      )}
      {editando && (
        <EditarEmpleoModal
          empleo={editando}
          onCerrar={() => setEditando(null)}
          onGuardar={guardarEdicion}
        />
      )}
    </div>
  )
}

// ─── VISTA EMPLEADOR ───────────────────────────────────────────

function VistaEmpleador({ usuario }) {
  const [postulaciones, setPostulaciones] = useState([])
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('candidatos')

  useEffect(() => {
    apiFetch(`/api/postulaciones/empleador/${usuario.id}`)
      .then(res => res.json())
      .then(data => {
        setPostulaciones(Array.isArray(data) ? data : [])
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [usuario.id])

  const handleCambioEstado = (postId, nuevoEstado) => {
    setPostulaciones(prev =>
      prev.map(p => p.id === postId ? { ...p, estado: nuevoEstado } : p)
    )
  }

  const pendientes = postulaciones.filter(p => p.estado === 'enviado' || p.estado === 'visto')
  const resueltas = postulaciones.filter(p => p.estado === 'aceptado' || p.estado === 'rechazado')

  return (
    <>
      <h1 className="pos-titulo">Candidatos</h1>
      <p className="pos-sub">
        {postulaciones.length === 0 ? 'Nadie se postuló todavía' : plural(postulaciones.length, 'postulación', 'postulaciones')}
      </p>
      <Pestanas
        activa={tab}
        onCambiar={setTab}
        opciones={[
          { id: 'candidatos', label: 'Candidatos', cantidad: postulaciones.length },
          { id: 'ofertas', label: 'Mis ofertas' },
        ]}
      />

      {tab === 'ofertas' ? (
        <MisOfertas usuario={usuario} />
      ) : loading ? (
        <Cargando />
      ) : postulaciones.length === 0 ? (
        <EmptyState titulo="Sin candidatos" mensaje="Cuando alguien se postule a tus ofertas, aparecerá acá." />
      ) : (
        <>
          {pendientes.length > 0 && (
            <>
              <Seccion titulo="Por revisar" cantidad={pendientes.length} />
              {pendientes.map(p => <CardCandidato key={p.id} p={p} onCambioEstado={handleCambioEstado} />)}
            </>
          )}
          {resueltas.length > 0 && (
            <>
              <Seccion titulo="Resueltas" cantidad={resueltas.length} />
              {resueltas.map(p => <CardCandidato key={p.id} p={p} onCambioEstado={handleCambioEstado} />)}
            </>
          )}
        </>
      )}
    </>
  )
}

// ─── COMPONENTE PRINCIPAL ──────────────────────────────────────

function Postulaciones({ usuario }) {
  const iniciales = usuario?.nombre
    ?.split(' ')
    .map(p => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase() || '?'

  return (
    <div className="exp pos page-enter">
      <header className="exp-top">
        <span className="exp-logo">SENDA</span>
        <span className="exp-avatar" aria-hidden="true">{iniciales}</span>
      </header>

      {usuario?.rol === 'empleador'
        ? <VistaEmpleador usuario={usuario} />
        : <VistaCandidato usuario={usuario} />
      }
    </div>
  )
}

export default Postulaciones
