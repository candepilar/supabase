import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { IconoRubro } from './FilasEmpleo'
import { haceCuanto } from '../formato'
import { registrarContacto } from '../api'
import './detalle.css'

// Las ofertas que entraron desde grupos de WhatsApp no tienen un empleador en
// Senda: en vez de postularse, se contacta directo a quien publicó.
const esImportada = (job) => job.fuente === 'ia' || job.fuente === 'parser'

const conMayuscula = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : t)

function contacto(job) {
  if (job.contacto_telefono) {
    const numero = String(job.contacto_telefono).replace(/\D/g, '')
    return { href: `https://wa.me/54${numero}`, label: 'Contactar por WhatsApp', whatsapp: true }
  }
  if (job.contacto_email) {
    return { href: `https://mail.google.com/mail/?view=cm&to=${job.contacto_email}`, label: 'Enviar email' }
  }
  return null
}

const IconoWhatsapp = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2c-1.5 0-3-.4-4.3-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.3-.2-.5-.3z" />
  </svg>
)

// El botón de abajo: postularse a una oferta de Senda o contactar por una
// importada. La oferta propia de un empleador no muestra ninguno (null).
function botonAccion({ job, usuario, postulado, onPostular, onRequireAuth }) {
  if (esImportada(job)) {
    const c = contacto(job)
    if (!c) return null
    const clase = `det-accion${c.whatsapp ? ' wa' : ''}`
    const contenido = <>{c.whatsapp && <IconoWhatsapp />}{c.label}</>
    if (onRequireAuth) return <button className={clase} onClick={onRequireAuth}>{contenido}</button>
    return <a className={clase} href={c.href} target="_blank" rel="noreferrer"
      onClick={() => registrarContacto(job.id, c.whatsapp ? 'whatsapp' : 'email')}>{contenido}</a>
  }

  if (!job.empleador_id) return null
  const esPropia = usuario?.id != null && String(usuario.id) === String(job.empleador_id)
  if (esPropia) return null
  if (postulado) return <p className="det-hecho">Ya te postulaste a esta oferta</p>
  return <button className="det-accion" onClick={() => onPostular(job.id)}>Postularme</button>
}

// Detalle de una oferta a pantalla completa, con el formato de Explorar.
function DetalleOferta({ job, usuario, guardado = false, postulado = false, onFavorito, onPostular, onRequireAuth, onClose }) {
  // Quien abre el detalle suele pasar una función nueva en cada render; el ref
  // evita rearmar el bloqueo de scroll cada vez.
  const cerrar = useRef(onClose)
  useEffect(() => { cerrar.current = onClose })

  // Capa a pantalla completa: sin scroll de fondo, y Escape la cierra.
  useEffect(() => {
    const previo = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const alTeclear = (e) => { if (e.key === 'Escape') cerrar.current() }
    window.addEventListener('keydown', alTeclear)
    return () => {
      document.body.style.overflow = previo
      window.removeEventListener('keydown', alTeclear)
    }
  }, [])

  const rubro = job.rubro && job.rubro !== 'Otros' ? job.rubro : 'Trabajo'
  const datos = [
    ['Barrio', job.barrio || 'Rosario'],
    ['Jornada', conMayuscula(job.jornada)],
    ['Experiencia', conMayuscula(job.experiencia_requerida)],
    ['Publicado', conMayuscula(haceCuanto(job.fecha_publicacion))],
    ['Origen', esImportada(job) ? 'Grupo de WhatsApp' : 'Publicado en Senda'],
  ].filter(([, valor]) => valor)
  const accion = botonAccion({ job, usuario, postulado, onPostular, onRequireAuth })

  // Va directo a <body>: dentro de una pantalla con animación de entrada
  // (transform) la capa quedaba atrapada debajo de la barra de navegación.
  return createPortal(
    <div className="det" role="dialog" aria-modal="true" aria-labelledby="det-titulo">
      <div className="det-in">
        <div className="det-barra">
          <button className="det-btn" aria-label="Volver" onClick={onClose}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M15 5l-7 7 7 7" />
            </svg>
          </button>
          {onFavorito && (
            <button
              className={`det-btn det-fav${guardado ? ' on' : ''}`}
              aria-pressed={guardado}
              aria-label={guardado ? 'Quitar de guardados' : 'Guardar oferta'}
              onClick={() => onFavorito(job)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill={guardado ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z" />
              </svg>
            </button>
          )}
        </div>

        <div className="det-rubro">
          <IconoRubro rubro={job.rubro} />
          <span>{rubro}</span>
        </div>
        <h1 id="det-titulo" className="det-titulo">{job.puesto}</h1>
        {job.paga && job.paga !== 'No especificada' && <p className="det-paga">{job.paga}</p>}

        <dl className="det-datos">
          {datos.map(([etiqueta, valor]) => (
            <div key={etiqueta} className="det-dato">
              <dt>{etiqueta}</dt>
              <dd>{valor}</dd>
            </div>
          ))}
        </dl>

        {job.descripcion && (
          <section className="det-sec">
            <h2>Descripción</h2>
            <p className="det-texto">{job.descripcion}</p>
          </section>
        )}

        {job.mensaje_original && !job.imagen_url && (
          <section className="det-sec">
            <h2>Mensaje original</h2>
            <p className="det-caja">{job.mensaje_original}</p>
          </section>
        )}

        {job.imagen_url && (
          <section className="det-sec">
            <h2>Flyer original</h2>
            <img className="det-flyer" src={job.imagen_url} alt={`Flyer de la oferta ${job.puesto}`} />
          </section>
        )}

        {job.estrellas > 0 && (
          <section className="det-sec det-valoracion">
            <h2>Valoración</h2>
            <span className="det-estrellas" aria-label={`${job.estrellas} de 5 estrellas`}>
              {[1, 2, 3, 4, 5].map(n => <span key={n} className={n <= job.estrellas ? 'on' : ''} aria-hidden="true">★</span>)}
            </span>
          </section>
        )}

        {accion && <div className="det-pie">{accion}</div>}
      </div>
    </div>,
    document.body
  )
}

export default DetalleOferta
