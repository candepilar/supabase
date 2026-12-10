import { useEffect, useState } from 'react'
import { suscribirToasts } from '../toast'

const ACCENTS = {
  success: 'var(--mustard)',
  error: '#f87171',
  info: 'var(--teal)',
}

function ToastIcon({ type, color }) {
  if (type === 'error') {
    return (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
        <circle cx="12" cy="12" r="10" />
        <line x1="12" y1="8" x2="12" y2="12" />
        <line x1="12" y1="16" x2="12.01" y2="16" />
      </svg>
    )
  }
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{ flexShrink: 0 }}>
      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
      <polyline points="22 4 12 14.01 9 11.01" />
    </svg>
  )
}

export function Toaster() {
  const [toasts, setToasts] = useState([])

  useEffect(() => suscribirToasts(setToasts), [])

  if (toasts.length === 0) return null

  return (
    <div style={{
      position: 'fixed',
      left: '50%',
      transform: 'translateX(-50%)',
      bottom: 'calc(84px + env(safe-area-inset-bottom))',
      width: '100%',
      maxWidth: '430px',
      padding: '0 16px',
      display: 'flex',
      flexDirection: 'column',
      gap: '8px',
      zIndex: 300,
      pointerEvents: 'none',
      boxSizing: 'border-box',
    }}>
      {toasts.map(t => {
        const accent = ACCENTS[t.type] || ACCENTS.info
        return (
          <div
            key={t.id}
            className="toast-enter"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              background: 'var(--bg-card)',
              border: `1px solid ${accent}`,
              borderRadius: 'var(--radius-sm)',
              padding: '12px 14px',
              boxShadow: 'var(--shadow-card)',
              pointerEvents: 'auto',
            }}
          >
            <ToastIcon type={t.type} color={accent} />
            <span style={{ fontSize: '13px', color: 'var(--text-primary)', lineHeight: 1.4 }}>{t.message}</span>
          </div>
        )
      })}
    </div>
  )
}
