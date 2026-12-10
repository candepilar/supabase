import { useState } from 'react'
import { suscribirsePush } from '../push.js'
import { apiFetch } from '../api'

const RUBROS = [
  'Gastronomía', 'Ventas', 'Construcción', 'Administración',
  'Limpieza', 'Cuidados', 'Transporte', 'Servicios',
  'Técnico', 'Salud', 'Diseño', 'Tecnología',
  'Marketing', 'Industria', 'Producción', 'Seguridad', 'Otros',
]

const EXPERIENCIAS = [
  { value: 'sin experiencia', label: 'Sin experiencia', sub: 'Primer empleo o cambio de rubro' },
  { value: 'poca experiencia', label: 'Algo de experiencia', sub: 'Trabajé antes en algo similar' },
  { value: 'con experiencia', label: 'Tengo experiencia', sub: 'Soy experimentado/a en mi área' },
]

export default function Onboarding({ usuario, onComplete }) {
  const [paso, setPaso] = useState(0)
  const [rubro, setRubro] = useState('')
  const [experiencia, setExperiencia] = useState('')
  const [telefono, setTelefono] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [notifEstado, setNotifEstado] = useState('inicial')

  const activarNotificaciones = async () => {
    setNotifEstado('pidiendo')
    const resultado = await suscribirsePush()
    setNotifEstado(resultado.ok ? 'activadas' : resultado.error)
  }

  const guardar = async () => {
    setGuardando(true)
    try {
      await apiFetch(`/api/usuarios/${usuario.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rubroPreferido: rubro || 'Otros',
          experiencia: experiencia || null,
          telefonoWhatsapp: telefono || null,
        }),
      })
    } catch (error) {
      console.warn('No se pudieron guardar las preferencias del onboarding:', error)
    }
    setGuardando(false)
  }

  const siguiente = async () => {
    if (paso === 2) {
      await guardar()
      onComplete({ rubroPreferido: rubro || 'Otros', experiencia, telefonoWhatsapp: telefono })
    } else {
      setPaso(p => p + 1)
    }
  }

  const saltar = () => {
    localStorage.setItem(`senda_onboarding_${usuario.id}`, '1')
    onComplete({})
  }

  const puedeAvanzar = paso === 0 ? !!rubro : paso === 1 ? !!experiencia : true

  return (
    <div style={{
      position: 'fixed', inset: 0,
      backgroundColor: 'rgba(0,0,0,0.75)',
      display: 'flex', alignItems: 'flex-end', justifyContent: 'center',
      zIndex: 200, padding: '0 0 env(safe-area-inset-bottom)',
    }}>
      <div style={{
        backgroundColor: 'var(--bg-card)',
        borderRadius: '20px 20px 0 0',
        padding: '28px 24px 32px',
        width: '100%', maxWidth: '430px',
        borderTop: '1px solid var(--border-soft)',
        maxHeight: '90svh', overflowY: 'auto',
      }}>
        <div style={{ width: '36px', height: '4px', backgroundColor: 'var(--border)', borderRadius: '2px', margin: '0 auto 24px' }} />

        <div style={{ display: 'flex', gap: '6px', marginBottom: '24px' }}>
          {[0, 1, 2].map(i => (
            <div key={i} style={{
              flex: 1, height: '3px', borderRadius: '2px',
              backgroundColor: i <= paso ? 'var(--teal)' : 'var(--border)',
              transition: 'background-color 0.3s',
            }} />
          ))}
        </div>

        {paso === 0 && (
          <>
            <h2 style={{ fontFamily: "'Sora', sans-serif", fontWeight: 700, fontSize: '18px', color: 'var(--text-primary)', marginBottom: '6px', letterSpacing: '-0.3px' }}>
              ¿Qué tipo de trabajo buscás?
            </h2>
            <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginBottom: '20px' }}>
              Te mostramos primero lo que más te sirve
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
              {RUBROS.map(r => (
                <button key={r} onClick={() => setRubro(r)} style={{
                  padding: '8px 14px', borderRadius: '20px',
                  border: `1.5px solid ${rubro === r ? 'var(--teal)' : 'var(--border-soft)'}`,
                  background: rubro === r ? 'var(--teal-dim)' : 'transparent',
                  color: rubro === r ? 'var(--teal)' : 'var(--text-secondary)',
                  fontFamily: "'Sora', sans-serif", fontWeight: 600, fontSize: '13px',
                  cursor: 'pointer', transition: 'all 0.15s',
                }}>
                  {r}
                </button>
              ))}
            </div>
          </>
        )}

        {paso === 1 && (
          <>
            <h2 style={{ fontFamily: "'Sora', sans-serif", fontWeight: 700, fontSize: '18px', color: 'var(--text-primary)', marginBottom: '6px', letterSpacing: '-0.3px' }}>
              ¿Qué experiencia tenés?
            </h2>
            <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginBottom: '20px' }}>
              Para mostrarte los avisos adecuados
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {EXPERIENCIAS.map(e => (
                <button key={e.value} onClick={() => setExperiencia(e.value)} style={{
                  padding: '14px 16px', borderRadius: '10px', textAlign: 'left',
                  border: `1.5px solid ${experiencia === e.value ? 'var(--teal)' : 'var(--border-soft)'}`,
                  background: experiencia === e.value ? 'var(--teal-dim)' : 'transparent',
                  cursor: 'pointer', transition: 'all 0.15s',
                }}>
                  <div style={{ fontFamily: "'Sora', sans-serif", fontWeight: 600, fontSize: '14px', color: experiencia === e.value ? 'var(--teal)' : 'var(--text-primary)', marginBottom: '2px' }}>
                    {e.label}
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{e.sub}</div>
                </button>
              ))}
            </div>
          </>
        )}

        {paso === 2 && (
          <>
            <h2 style={{ fontFamily: "'Sora', sans-serif", fontWeight: 700, fontSize: '18px', color: 'var(--text-primary)', marginBottom: '6px', letterSpacing: '-0.3px' }}>
              ¿Querés que te avisemos?
            </h2>
            <p style={{ color: 'var(--text-muted)', fontSize: '13px', marginBottom: '20px' }}>
              Cuando salga algo nuevo en {rubro || 'tu rubro'}, te avisamos con una notificación
            </p>

            <button
              type="button"
              onClick={activarNotificaciones}
              disabled={notifEstado === 'pidiendo' || notifEstado === 'activadas'}
              style={{
                width: '100%', padding: '12px 16px', borderRadius: '10px',
                border: `1.5px solid ${notifEstado === 'activadas' ? 'var(--teal)' : 'var(--border-soft)'}`,
                background: notifEstado === 'activadas' ? 'var(--teal-dim)' : 'transparent',
                color: notifEstado === 'activadas' ? 'var(--teal)' : 'var(--text-primary)',
                fontFamily: "'Sora', sans-serif", fontWeight: 600, fontSize: '14px',
                cursor: notifEstado === 'pidiendo' ? 'wait' : 'pointer', marginBottom: '8px',
              }}
            >
              {notifEstado === 'activadas' ? 'Notificaciones activadas ✓'
                : notifEstado === 'pidiendo' ? 'Activando...'
                : 'Activar notificaciones'}
            </button>
            {notifEstado === 'ios-sin-instalar' && (
              <p style={{ color: 'var(--text-muted)', fontSize: '12px', marginBottom: '8px' }}>
                En iPhone, agregá Senda a tu pantalla de inicio (compartir → "Agregar a inicio") para poder activar las notificaciones.
              </p>
            )}
            {notifEstado === 'permiso-denegado' && (
              <p style={{ color: 'var(--text-muted)', fontSize: '12px', marginBottom: '8px' }}>
                Bloqueaste el permiso de notificaciones del navegador. Podés habilitarlo desde la configuración del sitio.
              </p>
            )}
            {(notifEstado === 'no-soportado' || notifEstado === 'error-suscripcion') && (
              <p style={{ color: 'var(--text-muted)', fontSize: '12px', marginBottom: '8px' }}>
                No pudimos activar las notificaciones en este navegador. Podés intentarlo de nuevo después desde tu perfil.
              </p>
            )}

            <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', margin: '16px 0 6px' }}>
              Tu número de WhatsApp
            </label>
            <input
              type="tel"
              placeholder="3411234567"
              value={telefono}
              onChange={e => setTelefono(e.target.value)}
              style={{ marginBottom: '8px' }}
            />
            <p style={{ color: 'var(--text-muted)', fontSize: '12px' }}>
              Opcional.
            </p>
          </>
        )}

        <button
          className="btn-primary"
          onClick={siguiente}
          disabled={!puedeAvanzar || guardando}
          style={{ marginTop: '24px', opacity: (!puedeAvanzar || guardando) ? 0.5 : 1 }}
        >
          {guardando ? 'Guardando...' : paso === 2 ? 'Listo' : 'Siguiente'}
        </button>

        <button onClick={saltar} style={{
          display: 'block', width: '100%', marginTop: '14px',
          background: 'none', border: 'none',
          color: 'var(--text-muted)', fontSize: '13px',
          fontFamily: "'Sora', sans-serif", cursor: 'pointer',
        }}>
          Saltar por ahora
        </button>
      </div>
    </div>
  )
}
