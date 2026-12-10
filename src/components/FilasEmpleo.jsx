import { haceCuanto, lineaDetalle } from '../formato'

// Un ícono por rubro: ayuda a reconocer el tipo de trabajo sin leer.
const ICONOS_RUBRO = {
  'Gastronomía': <><path d="M7 3v8a2 2 0 0 0 2 2v8M5 3v5M9 3v5" /><path d="M17 21V3c-2 1-3 4-3 7h3" /></>,
  'Ventas': <><path d="M20.6 13.4 12 22l-9-9V3h10z" /><circle cx="7.5" cy="7.5" r="1.5" /></>,
  'Construcción': <><path d="M4 18h16M6 18v-3a6 6 0 0 1 12 0v3" /><path d="M10 9V6h4v3" /></>,
  'Salud': <path d="M12 5v14M5 12h14" />,
  'Cuidados': <path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z" />,
  'Transporte': <><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7" /><circle cx="7" cy="18" r="1.6" /><circle cx="17" cy="18" r="1.6" /></>,
  'Limpieza': <><path d="M12 3v7" /><path d="M7 10h10l1 11H6z" /></>,
  'Tecnología': <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8" /></>,
  'Educación': <><path d="M2 9l10-5 10 5-10 5z" /><path d="M6 11v5c3 2 9 2 12 0v-5" /></>,
  'Administración': <><path d="M7 3h7l5 5v13H7z" /><path d="M14 3v5h5M10 13h6M10 17h4" /></>,
  'Industria': <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" /></>,
  'Producción': <><path d="M3 21V10l6 4V10l6 4V6l6 4v11z" /></>,
  'Técnico': <path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-.5-.5-2.5z" />,
  'Marketing': <><path d="M3 11v2a1 1 0 0 0 1 1h3l6 4V6L7 10H4a1 1 0 0 0-1 1z" /><path d="M17 9a4 4 0 0 1 0 6" /></>,
  'Seguridad': <path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" />,
  'Diseño': <><path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z" /></>,
  'Agro': <path d="M5 21c0-9 5-14 15-16-1 9-6 14-15 16zM5 21l7-7" />,
}
const ICONO_DEFAULT = <><rect x="3" y="7" width="18" height="13" rx="2" /><path d="M9 7V5h6v2" /></>

export function IconoRubro({ rubro, chico = false }) {
  const t = chico ? 16 : 20
  return (
    <span className={chico ? 'ico-chico' : 'ico'} aria-hidden="true">
      <svg width={t} height={t} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
        {ICONOS_RUBRO[rubro] || ICONO_DEFAULT}
      </svg>
    </span>
  )
}

// Lista de texto: puesto, rubro, zona, horario y antigüedad. El flyer se ve al entrar.
// La fila no es un <button> porque adentro va el corazón, que es otro botón.
export default function Filas({ empleos, onSelect, favoritos = [], onFavorito }) {
  return (
    <div className="exp-filas">
      {empleos.map((job, i) => {
        if (job._separador) return <p key={`sep-${i}`} className="exp-fila-sep">Otros trabajos</p>
        const guardado = favoritos.includes(job.id)
        return (
          <div
            key={job.id}
            className="exp-fila"
            role="button"
            tabIndex={0}
            onClick={() => onSelect(job)}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(job) } }}
          >
            <IconoRubro rubro={job.rubro} />
            <span className="t">{job.puesto}</span>
            <span className="w">{haceCuanto(job.fecha_publicacion)}</span>
            <span className="m">{[job.rubro && job.rubro !== 'Otros' ? job.rubro : null, lineaDetalle(job)].filter(Boolean).join(' · ')}</span>
            {job._razon && <span className="r">{job._razon}</span>}
            <button
              type="button"
              className={`exp-fav${guardado ? ' on' : ''}`}
              aria-pressed={guardado}
              aria-label={guardado ? `Quitar ${job.puesto} de guardados` : `Guardar ${job.puesto}`}
              onClick={e => { e.stopPropagation(); onFavorito?.(job) }}
            >
              <svg width="22" height="22" viewBox="0 0 24 24" fill={guardado ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
                <path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z" />
              </svg>
            </button>
          </div>
        )
      })}
    </div>
  )
}
