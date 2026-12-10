function Navbar({ active, onNavigate }) {

  const tabs = [
    { id: 'explorar', label: 'Explorar', icon: (active) => (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={active ? 2.2 : 1.8} strokeLinecap="round" strokeLinejoin="round">
        <circle cx="11" cy="11" r="7"/>
        <path d="m21 21-4.35-4.35"/>
      </svg>
    )},
    { id: 'buscar', label: 'Mapa', icon: (active) => (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={active ? 2.2 : 1.8} strokeLinecap="round" strokeLinejoin="round">
        <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>
        <circle cx="12" cy="10" r="3"/>
      </svg>
    )},
    { id: 'postulaciones', label: 'Postulaciones', icon: (active) => (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={active ? 2.2 : 1.8} strokeLinecap="round" strokeLinejoin="round">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
        <polyline points="14 2 14 8 20 8"/>
        <line x1="9" y1="13" x2="15" y2="13"/>
        <line x1="9" y1="17" x2="12" y2="17"/>
      </svg>
    )},
    { id: 'perfil', label: 'Perfil', icon: (active) => (
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={active ? 2.2 : 1.8} strokeLinecap="round" strokeLinejoin="round">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
        <circle cx="12" cy="7" r="4"/>
      </svg>
    )},
  ]

  return (
    <nav style={{
      // Barra flotante en cápsula (como iOS 26), siempre en petróleo.
      position: 'fixed',
      bottom: 'calc(14px + env(safe-area-inset-bottom))',
      left: '50%',
      transform: 'translateX(-50%)',
      width: 'calc(100% - 32px)',
      maxWidth: '398px',
      backgroundColor: 'rgba(10,31,31,0.94)',
      backdropFilter: 'blur(16px)',
      WebkitBackdropFilter: 'blur(16px)',
      borderRadius: '999px',
      display: 'flex',
      justifyContent: 'space-between',
      padding: '6px',
      zIndex: 100,
    }}>
      {tabs.map((tab) => {
        const isActive = active === tab.id
        return (
          <button
            key={tab.id}
            className="nav-btn"
            onClick={() => onNavigate(tab.id)}
            aria-current={isActive ? 'page' : undefined}
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: '2px',
              background: isActive ? 'rgba(77,184,168,0.18)' : 'transparent',
              border: 'none',
              borderRadius: '999px',
              padding: '7px 0',
              cursor: 'pointer',
              color: isActive ? '#ffffff' : '#8fb0aa',
            }}
          >
            {tab.icon(isActive)}
            <span style={{
              fontSize: '12px',
              fontFamily: "'DM Sans', sans-serif",
              fontWeight: isActive ? 600 : 500,
            }}>
              {tab.label}
            </span>
          </button>
        )
      })}
    </nav>
  )
}

export default Navbar
