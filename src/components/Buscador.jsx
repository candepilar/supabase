function Buscador({ onBuscar, placeholder = "Buscar puesto o barrio...", children }) {

  return (
    <div style={{ marginBottom: '16px' }}>
      <div style={{ position: 'relative' }}>
        <div style={{
          position: 'absolute',
          left: '14px',
          top: '50%',
          transform: 'translateY(-50%)',
          pointerEvents: 'none',
          color: 'var(--text-muted)',
        }}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <circle cx="11" cy="11" r="7"/>
            <path d="m21 21-4.35-4.35"/>
          </svg>
        </div>
        <input
          type="text"
          placeholder={placeholder}
          style={{ paddingLeft: '40px' }}
          onChange={(e) => onBuscar(e.target.value)}
        />
      </div>
      {children}
    </div>
  )
}

export default Buscador
