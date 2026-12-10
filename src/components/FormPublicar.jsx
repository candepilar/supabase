import { useState } from 'react'
import { toast } from '../toast'
import { apiFetch } from '../api'

const barriosRosario = ['Centro', 'Pichincha', 'Echesortu', 'Sur', 'Norte', 'Alberdi', 'Arroyito', 'Fisherton']
const RUBROS = ['Gastronomía', 'Ventas', 'Construcción', 'Diseño', 'Tecnología', 'Administración', 'Limpieza', 'Cuidados', 'Transporte', 'Marketing', 'Servicios', 'Industria', 'Producción', 'Agro', 'Salud', 'Técnico', 'Seguridad', 'Otros']

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('No se pudo leer la imagen.'))
    reader.readAsDataURL(file)
  })
}

function FormPublicar({ onAgregar }) {
  const [nuevoPuesto, setNuevoPuesto] = useState('')
  const [nuevoSueldo, setNuevoSueldo] = useState('')
  const [nuevoBarrio, setNuevoBarrio] = useState('Centro')
  const [nuevoRubro, setNuevoRubro] = useState('Otros')
  const [nuevaDescripcion, setNuevaDescripcion] = useState('')
  const [nuevaJornada, setNuevaJornada] = useState('')
  const [nuevaExperiencia, setNuevaExperiencia] = useState('')
  const [imagenUrl, setImagenUrl] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [exito, setExito] = useState(false)
  const [analizandoFlyer, setAnalizandoFlyer] = useState(false)
  const [errorFlyer, setErrorFlyer] = useState('')

  const manejarFlyer = async (event) => {
    const archivo = event.target.files?.[0]
    if (!archivo) return
    event.target.value = ''

    setAnalizandoFlyer(true)
    setErrorFlyer('')
    try {
      const dataUrl = await fileToDataUrl(archivo)
      const res = await apiFetch(`/api/empleos/extraer-flyer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ imagen_base64: dataUrl }),
      })
      const data = await res.json()

      if (!res.ok) {
        setErrorFlyer(data.error || 'No se pudo leer el flyer.')
        return
      }
      if (!data.encontrado) {
        setErrorFlyer('No pudimos leer una oferta en esa imagen. Completá los datos a mano.')
        return
      }

      const oferta = data.oferta
      if (oferta.puesto) setNuevoPuesto(oferta.puesto)
      if (oferta.paga) setNuevoSueldo(oferta.paga)
      if (oferta.rubro && RUBROS.includes(oferta.rubro)) setNuevoRubro(oferta.rubro)
      if (oferta.descripcion) setNuevaDescripcion(oferta.descripcion)
      if (oferta.jornada) setNuevaJornada(oferta.jornada)
      if (oferta.experiencia_requerida) setNuevaExperiencia(oferta.experiencia_requerida)
      if (oferta.imagen_url) setImagenUrl(oferta.imagen_url)

      const barrioEncontrado = barriosRosario.find(
        b => b.toLowerCase() === (oferta.barrio || '').toLowerCase()
      )
      if (barrioEncontrado) setNuevoBarrio(barrioEncontrado)
    } catch {
      setErrorFlyer('Sin conexión al servidor')
    } finally {
      setAnalizandoFlyer(false)
    }
  }

  const handleSubmit = async () => {
    if (!nuevoPuesto.trim() || !nuevoSueldo.trim()) {
      toast('Completá todos los campos', 'error')
      return
    }

    setEnviando(true)
    try {
      await onAgregar({
        puesto: nuevoPuesto,
        barrio: nuevoBarrio,
        paga: nuevoSueldo,
        rubro: nuevoRubro,
        descripcion: nuevaDescripcion || undefined,
        jornada: nuevaJornada || undefined,
        experiencia_requerida: nuevaExperiencia || undefined,
        imagen_url: imagenUrl || undefined,
        estrellas: 5,
      })
      setNuevoPuesto('')
      setNuevoSueldo('')
      setNuevaDescripcion('')
      setImagenUrl('')
      setExito(true)
      setTimeout(() => setExito(false), 3000)
    } catch (e) {
      toast(e.message || 'No se pudo publicar la oferta', 'error')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div style={{
      backgroundColor: 'var(--bg-card)',
      borderRadius: 'var(--radius-card)',
      border: '1px solid var(--border)',
      borderTop: '2px solid var(--mustard)',
      padding: '20px',
      marginTop: '8px',
    }}>
      <div style={{ marginBottom: '20px' }}>
        <h2 style={{
          color: 'var(--text-primary)',
          fontSize: '16px',
          fontFamily: "'Sora', sans-serif",
          fontWeight: 600,
          marginBottom: '4px',
        }}>
          Publicar oferta
        </h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '13px' }}>
          Tu oferta llega a trabajadores de Rosario
        </p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>

        <div>
          <label style={{
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px',
            minHeight: '46px', borderRadius: '14px', border: '1px dashed var(--border)',
            backgroundColor: 'var(--bg-card-alt)', color: 'var(--text-primary)',
            fontSize: '13px', cursor: analizandoFlyer ? 'wait' : 'pointer', padding: '0 14px',
          }}>
            <input type="file" accept="image/*" onChange={manejarFlyer} disabled={analizandoFlyer} style={{ display: 'none' }} />
            <span>{analizandoFlyer ? 'Leyendo el flyer...' : '📷 Subir flyer y autocompletar'}</span>
          </label>
          {errorFlyer && (
            <p style={{ color: '#f87171', fontSize: '12px', marginTop: '6px' }}>{errorFlyer}</p>
          )}
        </div>

        <div>
          <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
            Puesto
          </label>
          <input
            type="text"
            placeholder="ej: Cajero/a, Pintor, Desarrollador..."
            value={nuevoPuesto}
            onChange={(e) => setNuevoPuesto(e.target.value)}
          />
        </div>

        <div>
          <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
            Rubro
          </label>
          <select value={nuevoRubro} onChange={(e) => setNuevoRubro(e.target.value)}>
            {RUBROS.map(r => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>

        <div>
          <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
            Barrio
          </label>
          <select value={nuevoBarrio} onChange={(e) => setNuevoBarrio(e.target.value)}>
            {barriosRosario.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </div>

        <div>
          <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
            Remuneración
          </label>
          <input
            type="text"
            placeholder="ej: $350.000 / mes"
            value={nuevoSueldo}
            onChange={(e) => setNuevoSueldo(e.target.value)}
          />
        </div>

        <div>
          <label style={{ display: 'block', color: 'var(--text-secondary)', fontSize: '11px', fontFamily: "'Sora', sans-serif", fontWeight: 600, letterSpacing: '0.8px', textTransform: 'uppercase', marginBottom: '6px' }}>
            Descripción (opcional)
          </label>
          <textarea
            placeholder="Detalles del puesto..."
            value={nuevaDescripcion}
            onChange={(e) => setNuevaDescripcion(e.target.value)}
            rows={3}
            style={{ resize: 'vertical', fontFamily: 'inherit' }}
          />
        </div>

        <div style={{ marginTop: '8px' }}>
          {exito ? (
            <div style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px',
              padding: '14px',
              backgroundColor: 'rgba(77,184,168,0.1)',
              border: '1px solid rgba(77,184,168,0.3)',
              borderRadius: 'var(--radius-sm)',
              color: 'var(--teal)',
              fontSize: '14px',
              fontFamily: "'Sora', sans-serif",
              fontWeight: 500,
            }}>
              ✓ Oferta publicada en Rosario
            </div>
          ) : (
            <button
              className="btn-primary"
              onClick={handleSubmit}
              disabled={enviando}
              style={{ opacity: enviando ? 0.7 : 1 }}
            >
              {enviando ? 'Publicando...' : 'Publicar oferta'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

export default FormPublicar
