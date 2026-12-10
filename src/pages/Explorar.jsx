import { useState, useEffect, useCallback, useMemo } from 'react'
import Filas, { IconoRubro } from '../components/FilasEmpleo'
import DetalleOferta from '../components/DetalleOferta'
import FormPublicar from '../components/FormPublicar'
import OfertasExternas from '../components/OfertasExternas'
import { cambiarFavoritoExterno, cargarFavoritosExternos } from '../favoritosExternos'
import { toast } from '../toast'
import { suscribirsePush, desuscribirsePush, estaSuscripto } from '../push.js'
import { apiFetch, fetchConReintento } from '../api'
import { lineaDetalle } from '../formato'
import { buscar } from '../busqueda'
import { postularse } from '../postular'
import './explorar.css'

// La lista de abajo se muestra de a tandas: renderizar los ~600 avisos de una
// vez hacía la página de 68.000 px y trababa los celulares de gama baja.
const TANDA = 30

const IconoFlecha = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
    <path d="M5 12h14M13 6l6 6-6 6" />
  </svg>
)

function Header({ usuario, onRequireAuth }) {
  const [notifSuscripto, setNotifSuscripto] = useState(false)
  const [notifCargando, setNotifCargando] = useState(false)
  const [panelAbierto, setPanelAbierto] = useState(false)

  const iniciales = usuario?.nombre
    ?.split(' ')
    .map(p => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase() || '?'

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

  return (
    <header className="exp-top">
      <span className="exp-logo">SENDA</span>
      <div className="exp-top-acciones">
        <button
          className={`exp-icono${notifSuscripto ? ' on' : ''}`}
          aria-label="Avisos"
          onClick={() => {
            if (!usuario) { onRequireAuth?.(); return }
            setPanelAbierto(!panelAbierto)
          }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
            <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
          </svg>
        </button>
        <span className="exp-avatar" aria-hidden="true">{iniciales}</span>
        {panelAbierto && (
          <div className="exp-panel">
            <h3>Avisos</h3>
            <p>Te avisamos en el celular cuando aparezca un trabajo de lo tuyo.</p>
            <button className="exp-mas" style={{ marginTop: 0 }} onClick={alternarNotificaciones} disabled={notifCargando}>
              {notifCargando ? 'Un momento…' : notifSuscripto ? 'Dejar de recibir avisos' : 'Recibir avisos'}
            </button>
          </div>
        )}
      </div>
    </header>
  )
}

// "Para vos": tarjetas petróleo iguales entre sí; el flyer real va como miniatura,
// así los flyers (cada uno con sus colores) no desordenan la pantalla.
function Carrusel({ empleos, onSelect }) {
  const [actual, setActual] = useState(0)
  if (!empleos.length) return null

  // Qué tarjeta está a la vista: la más cercana al borde izquierdo del carrusel.
  const alDeslizar = (e) => {
    const rail = e.currentTarget
    const ancho = rail.firstElementChild?.offsetWidth || 1
    setActual(Math.round(rail.scrollLeft / (ancho + 12)))
  }

  return (
    <div className="exp-carrusel">
      <div className="exp-rail" onScroll={alDeslizar}>
        {empleos.map(job => (
          <button key={job.id} className="exp-feat" onClick={() => onSelect(job)}>
            <span className="exp-feat-txt">
              <span className="exp-feat-rubro">{job.rubro && job.rubro !== 'Otros' ? job.rubro : 'Trabajo'}</span>
              <span className="exp-feat-t">{job.puesto}</span>
              <span className="exp-feat-m">{job._razon || lineaDetalle(job)}</span>
              <span className="exp-feat-ver">Ver oferta <IconoFlecha /></span>
            </span>
            {job.imagen_url && <img className="exp-feat-mini" src={job.imagen_url} alt="" loading="lazy" />}
          </button>
        ))}
      </div>
      {empleos.length > 1 && (
        <div className="exp-puntos" aria-hidden="true">
          {empleos.map((job, i) => <span key={job.id} className={i === actual ? 'on' : ''} />)}
        </div>
      )}
    </div>
  )
}

function Explorar({ usuario, onRequireAuth }) {
  const [empleos, setEmpleos] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState(false)
  const [demorado, setDemorado] = useState(false)
  const [mostrarForm, setMostrarForm] = useState(false)
  const [favoritos, setFavoritos] = useState([])
  const [jobModal, setJobModal] = useState(null)
  const [recomendaciones, setRecomendaciones] = useState([])
  const [texto, setTexto] = useState('')
  const [buscandoTextoLibre, setBuscandoTextoLibre] = useState(false)
  const [resultadosTextoLibre, setResultadosTextoLibre] = useState(null)
  const [otrasContexto, setOtrasContexto] = useState([])
  const [entendimos, setEntendimos] = useState(null)
  const [visibles, setVisibles] = useState(TANDA)
  const [rubroActivo, setRubroActivo] = useState(null)
  const [jornadaActiva, setJornadaActiva] = useState(null)
  const [soloSinExperiencia, setSoloSinExperiencia] = useState(false)
  const [pestana, setPestana] = useState('senda') // senda | otras
  const [externas, setExternas] = useState([])
  const [favExternos, setFavExternos] = useState([])

  // Si el backend estaba dormido esto puede tardar bastante, asi que a los
  // 3,5s marcamos "demorado" para explicar la espera en vez de dejar al
  // visitante mirando tres puntitos sin saber si se rompio algo.
  const cargarEmpleos = useCallback(() => {
    setCargando(true)
    setError(false)
    setDemorado(false)
    const avisoDemora = setTimeout(() => setDemorado(true), 3500)
    fetchConReintento('/api/empleos')
      .then(data => setEmpleos(data))
      .catch(() => setError(true))
      .finally(() => {
        clearTimeout(avisoDemora)
        setCargando(false)
        setDemorado(false)
      })
  }, [])

  useEffect(() => { cargarEmpleos() }, [cargarEmpleos])

  // Ofertas de otros portales: aparte, en su pestaña. Si fallan, la pestaña
  // queda vacía y Senda funciona igual.
  useEffect(() => {
    fetchConReintento('/api/ofertas-externas')
      .then(data => setExternas(Array.isArray(data) ? data : []))
      .catch(() => setExternas([]))
  }, [])

  useEffect(() => {
    if (!usuario?.id) return
    apiFetch(`/api/favoritos/${usuario.id}`)
      .then(r => r.json())
      .then(data => setFavoritos(Array.isArray(data) ? data.map(j => j.id) : []))
      .catch(() => {})
  }, [usuario?.id])

  useEffect(() => {
    if (!usuario?.id || usuario.rol !== 'candidato') { setRecomendaciones([]); return }
    apiFetch(`/api/recomendaciones/${usuario.id}`)
      .then(r => r.json())
      .then(data => setRecomendaciones(Array.isArray(data) ? data : []))
      .catch(() => setRecomendaciones([]))
  }, [usuario?.id, usuario?.rol])

  // Rubros con su cantidad de trabajos, de mayor a menor, calculados de los datos.
  const rubros = useMemo(() => {
    const cuenta = new Map()
    for (const e of empleos) {
      if (!e.rubro || e.rubro === 'Otros') continue
      cuenta.set(e.rubro, (cuenta.get(e.rubro) || 0) + 1)
    }
    return [...cuenta.entries()].sort((a, b) => b[1] - a[1])
  }, [empleos])

  // Un solo campo: mientras escribís filtra al instante; la flecha hace la búsqueda inteligente.
  const filtrados = useMemo(() => {
    let r = buscar(empleos, texto, e => ({ titulo: e.puesto, rubro: e.rubro, zona: e.barrio, texto: e.descripcion }))
    if (rubroActivo) r = r.filter(e => e.rubro === rubroActivo)
    if (jornadaActiva) r = r.filter(e => e.jornada === jornadaActiva)
    if (soloSinExperiencia) r = r.filter(e => e.experiencia_requerida === 'sin experiencia')
    return r
  }, [empleos, texto, rubroActivo, jornadaActiva, soloSinExperiencia])

  useEffect(() => {
    if (!usuario) { setFavExternos([]); return }
    cargarFavoritosExternos().then(lista => setFavExternos(lista.map(o => o.id)))
  }, [usuario])

  const marcarFavoritoExterno = async (oferta) => {
    if (!usuario) { onRequireAuth(); return }
    const nuevo = !favExternos.includes(oferta.id)
    const aplicar = (val) => setFavExternos(prev => val ? [...prev, oferta.id] : prev.filter(id => id !== oferta.id))
    aplicar(nuevo)
    if (!(await cambiarFavoritoExterno(oferta.id, nuevo))) {
      aplicar(!nuevo)
      toast(nuevo ? 'No se pudo guardar. Probá de nuevo.' : 'No se pudo quitar de guardados. Probá de nuevo.', 'error')
    }
  }

  // Las de otras fuentes no tienen jornada ni experiencia: sólo texto y rubro.
  const externasFiltradas = useMemo(() => {
    let r = buscar(externas, texto, e => ({ titulo: e.puesto, rubro: e.rubro, zona: e.ubicacion, texto: `${e.empresa || ''} ${e.resumen || ''}` }))
    if (rubroActivo) r = r.filter(e => e.rubro === rubroActivo)
    return r
  }, [externas, texto, rubroActivo])

  const cambiarFiltro = (fn) => { fn(); setVisibles(TANDA) }

  const buscarConTextoLibre = async () => {
    if (!usuario) { onRequireAuth?.(); return }
    const t = texto.trim()
    if (!t) return

    setBuscandoTextoLibre(true)
    try {
      const res = await apiFetch(`/api/buscar-con-contexto`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ texto: t }),
      })
      const data = await res.json()
      if (!res.ok) {
        toast(data.error || 'No se pudo buscar', 'error')
        return
      }
      setEntendimos(data.entendimos || null)
      setOtrasContexto((data.otras || []).map(r => ({ ...r.oferta, _razon: r.razon })))
      setResultadosTextoLibre((data.senda || []).map(r => ({ ...r.empleo, _razon: r.razon })))
    } catch {
      toast('Sin conexión al servidor', 'error')
    } finally {
      setBuscandoTextoLibre(false)
    }
  }

  const volverATodos = () => {
    setTexto('')
    setResultadosTextoLibre(null)
  }

  const handlePostular = (empleoId) => {
    if (!localStorage.getItem('senda_usuario')) { onRequireAuth?.(); return }
    postularse(empleoId)
  }

  const handleAgregar = async (nuevoEmpleo) => {
    if (!usuario?.id) throw new Error('Iniciá sesión para publicar una oferta')

    let res
    try {
      res = await apiFetch(`/api/empleos`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(nuevoEmpleo),
      })
    } catch {
      throw new Error('Sin conexión al servidor')
    }

    const creado = await res.json()
    if (!res.ok) throw new Error(creado.error || 'No se pudo publicar la oferta')

    setEmpleos(prev => [creado, ...prev])
    setMostrarForm(false)
  }

  const toggleFavorito = (id, val) => setFavoritos(prev => val ? [...prev, id] : prev.filter(f => f !== id))

  // El corazón de la lista: se marca al instante y, si el backend no lo guarda,
  // vuelve a como estaba.
  const marcarFavorito = async (job) => {
    if (!usuario) { onRequireAuth(); return }
    const nuevo = !favoritos.includes(job.id)
    toggleFavorito(job.id, nuevo)
    try {
      const res = nuevo
        ? await apiFetch('/api/favoritos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ empleo_id: job.id }),
          })
        : await apiFetch(`/api/favoritos/${usuario.id}/${job.id}`, { method: 'DELETE' })
      if (!res.ok) throw new Error(`favoritos ${res.status}`)
    } catch {
      toggleFavorito(job.id, !nuevo)
    }
  }

  const haceUnaSemana = Date.now() - 7 * 24 * 36e5
  const nuevosSemana = empleos.filter(e => new Date(e.fecha_publicacion).getTime() >= haceUnaSemana).length
  const nombre = usuario?.nombre?.split(' ')[0]
  const filtrando = Boolean(texto.trim() || rubroActivo || jornadaActiva || soloSinExperiencia)

  // "Para vos" usa las recomendaciones; sin sesión mostramos los últimos con flyer.
  const paraVos = recomendaciones.length
    ? recomendaciones.map(r => ({ ...r.empleo, _razon: r.razon }))
    : empleos.filter(e => e.imagen_url).slice(0, 8)

  const tituloLista = rubroActivo || (texto.trim() ? 'Resultados' : 'Recién publicados')

  return (
    <div className="exp">
      <Header usuario={usuario} onRequireAuth={onRequireAuth} />

      <section className="exp-hero" aria-live="polite">
        <p className="exp-hero-ctx">{nombre ? `Hola, ${nombre}` : 'Hola'} · Rosario, esta semana</p>
        {cargando
          ? <p className="exp-hero-sub">Buscando trabajos…</p>
          : (
            <p className="exp-hero-num">
              <b>{nuevosSemana}</b>
              <span>trabajos<br />nuevos</span>
            </p>
          )}
      </section>

      <div className="exp-ask">
        <label htmlFor="texto-libre">Contá con tus palabras qué buscás</label>
        <div className="exp-ask-campo">
          <textarea
            id="texto-libre"
            rows={2}
            value={texto}
            onChange={e => { setTexto(e.target.value); setResultadosTextoLibre(null); setVisibles(TANDA) }}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); buscarConTextoLibre() } }}
            placeholder="Por ejemplo: cocina, de noche, cerca de Fisherton"
          />
          <button
            className="exp-ask-ir"
            aria-label="Buscar trabajos que encajen con lo que contaste"
            onClick={buscarConTextoLibre}
            disabled={buscandoTextoLibre || !texto.trim()}
          >
            <IconoFlecha />
          </button>
        </div>
        {texto.trim() && resultadosTextoLibre === null && (
          <p className="exp-ask-ayuda">
            {buscandoTextoLibre
              ? 'Leyendo lo que contaste y eligiendo lo que te sirve…'
              : 'Contá qué sabés hacer, dónde vivís y qué horario podés. Tocá la flecha y elegimos lo que te sirve.'}
          </p>
        )}
        {resultadosTextoLibre !== null && (
          <button className="exp-ask-volver" onClick={volverATodos}>Volver a todos los trabajos</button>
        )}
      </div>

      {resultadosTextoLibre !== null ? (
        <>
          {entendimos && (
            <p className="exp-entendimos"><b>Entendimos:</b> {entendimos}</p>
          )}
          <div className="exp-sec">
            <h2>Elegidas para vos</h2>
            <span>{resultadosTextoLibre.length} trabajo{resultadosTextoLibre.length !== 1 ? 's' : ''}</span>
          </div>
          {resultadosTextoLibre.length === 0
            ? <div className="exp-estado">No encontramos ofertas en Senda que te sirvan de verdad. Probá contando un poco más sobre vos.</div>
            : <Filas empleos={resultadosTextoLibre} onSelect={setJobModal} favoritos={favoritos} onFavorito={marcarFavorito} />}
          {otrasContexto.length > 0 && (
            <>
              <div className="exp-sec">
                <h2>En otras fuentes</h2>
                <span>{otrasContexto.length} trabajo{otrasContexto.length !== 1 ? 's' : ''}</span>
              </div>
              <OfertasExternas ofertas={otrasContexto} guardados={favExternos} onFavorito={marcarFavoritoExterno} />
            </>
          )}
        </>
      ) : (
        <>
          {rubros.length > 0 && (
            <>
              <p className="exp-chips-lbl">Por rubro</p>
              <div className="exp-chips">
                {rubros.map(([r]) => (
                  <button
                    key={r}
                    className={`exp-chip${rubroActivo === r ? ' on' : ''}`}
                    onClick={() => cambiarFiltro(() => setRubroActivo(rubroActivo === r ? null : r))}
                  >
                    <IconoRubro rubro={r} chico />
                    {r}
                  </button>
                ))}
              </div>
              <div className="exp-chips exp-chips-2">
                {[['full-time', 'Full-time'], ['part-time', 'Part-time']].map(([id, label]) => (
                  <button
                    key={id}
                    className={`exp-chip${jornadaActiva === id ? ' on' : ''}`}
                    onClick={() => cambiarFiltro(() => setJornadaActiva(jornadaActiva === id ? null : id))}
                  >
                    {label}
                  </button>
                ))}
                <button
                  className={`exp-chip${soloSinExperiencia ? ' on' : ''}`}
                  onClick={() => cambiarFiltro(() => setSoloSinExperiencia(!soloSinExperiencia))}
                >
                  Sin experiencia
                </button>
              </div>
            </>
          )}

          {externas.length > 0 && (
            <div className="exp-tabs" role="tablist" aria-label="Origen de las ofertas">
              <button role="tab" aria-selected={pestana === 'senda'} className={`exp-tab${pestana === 'senda' ? ' on' : ''}`}
                onClick={() => cambiarFiltro(() => setPestana('senda'))}>
                En Senda<span className="n">{filtrados.length}</span>
              </button>
              <button role="tab" aria-selected={pestana === 'otras'} className={`exp-tab${pestana === 'otras' ? ' on' : ''}`}
                onClick={() => cambiarFiltro(() => setPestana('otras'))}>
                Otras fuentes<span className="n">{externasFiltradas.length}</span>
              </button>
            </div>
          )}

          {pestana === 'otras' && externas.length > 0 ? (
            <>
              <div className="exp-sec">
                <h2>Otras fuentes</h2>
                <span>{externasFiltradas.length} trabajo{externasFiltradas.length !== 1 ? 's' : ''}</span>
              </div>
              <div className="exp-etiquetas-ext" aria-label="Filtros de estas ofertas">
                <span>Rosario y alrededores</span>
                <span>Último mes</span>
              </div>
              {externasFiltradas.length === 0
                ? <div className="exp-estado">No hay ofertas de otras fuentes con ese filtro.</div>
                : <OfertasExternas ofertas={externasFiltradas.slice(0, visibles)} guardados={favExternos} onFavorito={marcarFavoritoExterno} />}
              {visibles < externasFiltradas.length && (
                <button className="exp-mas" onClick={() => setVisibles(v => v + TANDA)}>Ver más</button>
              )}
            </>
          ) : (
          <>
          {!filtrando && paraVos.length > 0 && (
            <>
              <div className="exp-sec">
                <h2>Para vos</h2>
                <span>{recomendaciones.length ? 'según lo que contaste' : 'los últimos con flyer'}</span>
              </div>
              <Carrusel empleos={paraVos} onSelect={setJobModal} />
            </>
          )}

          <div className="exp-sec">
            <h2>{tituloLista}</h2>
            {!cargando && !error && <span>{filtrados.length} trabajo{filtrados.length !== 1 ? 's' : ''}</span>}
          </div>

          {cargando && (
            <div className="exp-estado">
              {demorado
                ? <>Estamos despertando el servidor.<br />La primera carga del día tarda unos segundos.</>
                : 'Cargando trabajos…'}
            </div>
          )}
          {error && (
            <div className="exp-estado">
              No pudimos cargar los trabajos. Puede ser una demora del servidor.
              <br /><button onClick={cargarEmpleos}>Probar de nuevo</button>
            </div>
          )}
          {!cargando && !error && (
            <>
              {filtrados.length === 0 && (
                <div className="exp-estado">No hay trabajos con ese filtro. Probá con otro rubro o buscá otra cosa.</div>
              )}
              <Filas empleos={filtrados.slice(0, visibles)} onSelect={setJobModal} favoritos={favoritos} onFavorito={marcarFavorito} />
              {visibles < filtrados.length && (
                <button className="exp-mas" onClick={() => setVisibles(v => v + TANDA)}>
                  Ver más trabajos
                </button>
              )}
            </>
          )}

          <button
            className="exp-publicar"
            onClick={() => {
              if (!usuario) { onRequireAuth?.(); return }
              setMostrarForm(!mostrarForm)
            }}
          >
            {mostrarForm ? 'Cancelar publicación' : '¿Tenés un trabajo para ofrecer? Publicalo'}
          </button>
          {mostrarForm && <FormPublicar onAgregar={handleAgregar} />}
          </>
          )}
        </>
      )}

      {jobModal && (
        <DetalleOferta
          job={jobModal}
          usuario={usuario}
          guardado={favoritos.includes(jobModal.id)}
          onFavorito={marcarFavorito}
          onPostular={handlePostular}
          onRequireAuth={!usuario ? onRequireAuth : undefined}
          onClose={() => setJobModal(null)}
        />
      )}
    </div>
  )
}

export default Explorar
