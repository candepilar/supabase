import JobCard from './JobCard'

function JobList({ empleos, cargando, error, onCalificar, onPostular, onRequireAuth, usuario, favoritos = [], onToggleFavorito, ocultarContador = false }) {
  if (cargando || error) return null

  const empleosReales = empleos.filter(empleo => !empleo._separador)

  if (!empleosReales.length) {
    return (
      <div style={{
        padding: '40px 20px',
        textAlign: 'center',
        color: 'var(--text-muted)',
        fontSize: '14px',
      }}>
        <div style={{ marginBottom: '8px', fontSize: '24px' }}>🔍</div>
        No hay resultados para tu búsqueda
      </div>
    )
  }

  return (
    <div>
      {!ocultarContador && (
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: '12px',
        }}>
          <span style={{
            color: 'var(--text-muted)',
            fontSize: '11px',
            fontFamily: "'Sora', sans-serif",
            fontWeight: 600,
            letterSpacing: '0.8px',
            textTransform: 'uppercase',
          }}>
            {empleosReales.length} {empleosReales.length === 1 ? 'resultado' : 'resultados'}
          </span>
        </div>
      )}
      {empleos.map((empleo, index) =>
        empleo._separador ? (
          <div key={`separador-${index}`} style={{
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            margin: '16px 0',
          }}>
            <div style={{ flex: 1, height: '1px', backgroundColor: 'var(--border-soft)' }} />
            <span style={{ color: 'var(--text-secondary)', fontSize: '11px', whiteSpace: 'nowrap' }}>
              Otros
            </span>
            <div style={{ flex: 1, height: '1px', backgroundColor: 'var(--border-soft)' }} />
          </div>
        ) : (
          <JobCard key={empleo.id} job={empleo} animIndex={index} onCalificar={onCalificar} onPostular={onPostular} onRequireAuth={onRequireAuth} usuario={usuario} meGustaInicial={favoritos.includes(empleo.id)} onToggleFavorito={onToggleFavorito} />
        )
      )}
    </div>
  )
}

export default JobList
