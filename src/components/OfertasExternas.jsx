// Ofertas de otros portales (Computrabajo, ZonaJobs, Bumeran, Indeed y sitios
// oficiales), cargadas cada 2 días por el backend. Se muestran aparte de las
// de Senda y llevan a la publicación original: ahí se postula.
// El corazón no puede ir adentro del link (un botón dentro de un <a> no es
// válido): la tarjeta es un div con dos links y el botón entre medio.
function OfertasExternas({ ofertas, guardados = [], onFavorito }) {
  return (
    <ul className="ext-lista">
      {ofertas.map(o => {
        const guardado = guardados.includes(o.id)
        return (
          <li key={o.url} className="ext-fila">
            <a className="ext-link" href={o.url} target="_blank" rel="noreferrer">
              <div className="ext-cabeza">
                <span className="ext-puesto">{o.puesto}</span>
                <span className="ext-fuente">{o.fuente}</span>
              </div>
              <p className="ext-detalle">{[o.empresa, o.ubicacion, o.publicada].filter(Boolean).join(' · ')}</p>
              {o._razon && <p className="ext-razon">{o._razon}</p>}
            </a>
            <div className="ext-pie">
              {o.confianza === 'alta' && <span className="ext-sello">✓ Empresa identificada</span>}
              {onFavorito && (
                <button
                  type="button"
                  className={`exp-fav ext-fav${guardado ? ' on' : ''}`}
                  aria-pressed={guardado}
                  aria-label={guardado ? `Quitar ${o.puesto} de guardados` : `Guardar ${o.puesto}`}
                  onClick={() => onFavorito(o)}
                >
                  <svg width="22" height="22" viewBox="0 0 24 24" fill={guardado ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true">
                    <path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.5-7 10-7 10z" />
                  </svg>
                </button>
              )}
              <a className="ext-ir" href={o.url} target="_blank" rel="noreferrer">Ver en {o.fuente} →</a>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

export default OfertasExternas
