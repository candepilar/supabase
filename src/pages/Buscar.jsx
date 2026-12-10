import { useEffect, useState, useCallback } from 'react'
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet'
import JobCard from '../components/JobCard'
import { toast } from '../toast'
import L from 'leaflet'
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png'
import markerIcon from 'leaflet/dist/images/marker-icon.png'
import markerShadow from 'leaflet/dist/images/marker-shadow.png'
import { API, apiFetch, fetchConReintento } from '../api'
import { buscar } from '../busqueda'

// Con clave usa el endpoint de CARTO con clave; sin clave, el público (no pide API key).
const CARTO_KEY = import.meta.env.VITE_CARTO_API_KEY
const CARTO_TILES = CARTO_KEY
  ? `https://basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key=${CARTO_KEY}`
  : 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png'

delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconUrl: markerIcon,
  iconRetinaUrl: markerIcon2x,
  shadowUrl: markerShadow,
})

const RUBROS = ['Gastronomía', 'Ventas', 'Construcción', 'Diseño', 'Tecnología', 'Administración', 'Limpieza', 'Cuidados', 'Transporte', 'Marketing', 'Servicios', 'Industria', 'Producción', 'Agro', 'Salud', 'Técnico', 'Seguridad']

const iconExacto = new L.DivIcon({
  className: '',
  html: `<div style="width:12px;height:12px;background:#c9a84c;border-radius:50%;border:2.5px solid #f7f4ef;box-shadow:0 0 0 1.5px #c9a84c;"></div>`,
  iconSize: [12, 12],
  iconAnchor: [6, 6],
  popupAnchor: [0, -10],
})

const iconZona = new L.DivIcon({
  className: '',
  html: `<div style="width:12px;height:12px;background:#4db8a8;border-radius:50%;border:2.5px solid #f7f4ef;box-shadow:0 0 0 1.5px #4db8a8;"></div>`,
  iconSize: [12, 12],
  iconAnchor: [6, 6],
  popupAnchor: [0, -10],
})

const iconYo = new L.DivIcon({
  className: '',
  html: `<div style="width:14px;height:14px;background:#5b8dee;border-radius:50%;border:2.5px solid #f7f4ef;box-shadow:0 0 0 2px #5b8dee,0 2px 8px rgba(91,141,238,0.4);"></div>`,
  iconSize: [14, 14],
  iconAnchor: [7, 7],
  popupAnchor: [0, -10],
})

const BARRIOS_COORDS = {
  'Pichincha': [-32.935, -60.653],
  'Centro': [-32.9442, -60.6505],
  'Echesortu': [-32.944, -60.680],
  'Alberdi': [-32.9530, -60.6620],
  'Belgrano': [-32.940, -60.712],
  'Arroyito': [-32.9240, -60.6380],
  'Fisherton': [-32.921, -60.741],
  'La Florida': [-32.881, -60.687],
  'Refinería': [-32.9310, -60.6490],
  'Tablada': [-32.9800, -60.6600],
  'Zona Norte': [-32.894, -60.692],
  'Zona Sur': [-33.0000, -60.6500],
  'Zona Oeste': [-32.9500, -60.7200],
}

const ROSARIO_CENTER = [-32.9468, -60.6393]

const popupStyle = `
  .leaflet-popup-content-wrapper {
    background: #f7f4ef;
    border: 1.5px solid #4db8a8;
    border-radius: 12px;
    color: #1a2e2e;
    box-shadow: 0 4px 20px rgba(0,0,0,0.08);
  }
  .leaflet-popup-tip { background: #f7f4ef; }
  .leaflet-popup-close-button { color: #4db8a8 !important; font-size: 16px !important; top: 8px !important; right: 10px !important; }
  .leaflet-popup-content { margin: 14px 16px; }
`



function Buscar({ onRequireAuth, usuario }) {
  const [empleos, setEmpleos] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [demorado, setDemorado] = useState(false)
  const [ofertasSeleccionadas, setOfertasSeleccionadas] = useState([])
  const [zonaSeleccionada, setZonaSeleccionada] = useState('')
  const [jobModal, setJobModal] = useState(null)
  const [textoBusqueda, setTextoBusqueda] = useState('')
  const [rubroActivo, setRubroActivo] = useState(null)
  const [ubicacion, setUbicacion] = useState(null)
  const [inputUbicacion, setInputUbicacion] = useState('')
  const [loadingUbicacion, setLoadingUbicacion] = useState(false)
  const [radioKm, setRadioKm] = useState(5)

  // Sin esto, un fetch fallido dejaba loading en false con la lista vacia y
  // el encabezado anunciaba "0 ofertas en Rosario": el error se disfrazaba
  // de respuesta correcta. Ahora se distingue no-hay-datos de no-pudimos-
  // cargarlos, y el visitante tiene como reintentar.
  const cargarEmpleos = useCallback(() => {
    setLoading(true)
    setError(false)
    setDemorado(false)
    const avisoDemora = setTimeout(() => setDemorado(true), 3500)
    fetchConReintento('/api/empleos')
      .then(data => setEmpleos(data))
      .catch(() => setError(true))
      .finally(() => {
        clearTimeout(avisoDemora)
        setLoading(false)
        setDemorado(false)
      })
  }, [])

  useEffect(() => { cargarEmpleos() }, [cargarEmpleos])

  const normalizar = (str) =>
    str?.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim() || ""

  const ALIAS_LOCALIDAD = {
    'ciudad de rosario': 'rosario',
    'gran rosario': 'rosario',
  }

  const normalizarLocalidad = (str) => {
    const base = normalizar(str).replace(/\s+/g, ' ')
    return ALIAS_LOCALIDAD[base] || base
  }

  const capitalizar = (s) => s.replace(/\b\w/g, c => c.toUpperCase())

  const empleosFiltrados = buscar(empleos, textoBusqueda, e => ({ titulo: e.puesto, rubro: e.rubro, zona: e.barrio, texto: e.descripcion }))
    .filter(e => !rubroActivo || e.rubro === rubroActivo)

  const esExacto = (e) => /\d/.test(e.barrio || '')

  const BARRIOS_POR_NOMBRE_NORMALIZADO = Object.keys(BARRIOS_COORDS).reduce((acc, nombre) => {
    acc[normalizarLocalidad(nombre)] = nombre
    return acc
  }, {})

  const canonizarBarrio = (b) => {
    const sinPrefijo = b.replace(/^(Zona|Gran|Rosario)\s+/i, '')
    const clave = normalizarLocalidad(sinPrefijo)
    return BARRIOS_POR_NOMBRE_NORMALIZADO[clave] || capitalizar(clave)
  }

  const haversineKm = (lat1, lon1, lat2, lon2) => {
    const R = 6371
    const dLat = (lat2 - lat1) * Math.PI / 180
    const dLon = (lon2 - lon1) * Math.PI / 180
    const a = Math.sin(dLat / 2) ** 2 +
      Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLon / 2) ** 2
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  }

  const coordsDeEmpleo = (e) => {
    if (e.latitud != null && e.longitud != null) return [e.latitud, e.longitud]
    const coordsBarrio = e.barrio ? BARRIOS_COORDS[canonizarBarrio(e.barrio)] : null
    return coordsBarrio || null
  }

  const empleosCercanos = empleosFiltrados.filter(e => {
    if (!ubicacion || !radioKm) return true
    const coords = coordsDeEmpleo(e)
    if (!coords) return false
    return haversineKm(ubicacion.lat, ubicacion.lon, coords[0], coords[1]) <= radioKm
  })

  const empleosConCoords = empleosCercanos.filter(e =>
    e.latitud != null && e.longitud != null && esExacto(e)
  )

  const empleosPorBarrio = empleosCercanos
    .filter(e => e.barrio != null && (!esExacto(e) || e.latitud == null || e.longitud == null))
    .reduce((acc, empleo) => {
      const barrio = canonizarBarrio(empleo.barrio)
      if (!acc[barrio]) acc[barrio] = []
      acc[barrio].push(empleo)
      return acc
    }, {})

  const esInterseccion = (texto) => /\s(y|esquina|esq)\s|\//i.test(texto)

  const normalizarConsulta = (texto) => {
    if (esInterseccion(texto)) {
      return texto
        .replace(/\s*\/\s*/g, ' & ')
        .replace(/\s+(esquina|esq|y)\s+/gi, ' & ')
        + ', Rosario, Argentina'
    }
    return texto + ', Rosario, Argentina'
  }

  const buscarDireccion = async () => {
    if (!inputUbicacion.trim()) return
    setLoadingUbicacion(true)
    try {
      const q = encodeURIComponent(normalizarConsulta(inputUbicacion))
      const res = await fetch(`https://nominatim.openstreetmap.org/search?q=${q}&format=json&limit=1`, {
        headers: { 'Accept-Language': 'es' }
      })
      const data = await res.json()
      if (data.length > 0) {
        setUbicacion({ lat: parseFloat(data[0].lat), lon: parseFloat(data[0].lon) })
        setOfertasSeleccionadas([])
      }
    } finally {
      setLoadingUbicacion(false)
    }
  }

  const usarMiUbicacion = () => {
    if (!navigator.geolocation) return
    setLoadingUbicacion(true)
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUbicacion({ lat: pos.coords.latitude, lon: pos.coords.longitude })
        setInputUbicacion('')
        setOfertasSeleccionadas([])
        setLoadingUbicacion(false)
      },
      () => setLoadingUbicacion(false),
      { enableHighAccuracy: true, timeout: 10000 }
    )
  }

  const limpiarUbicacion = () => {
    setUbicacion(null)
    setInputUbicacion('')
  }

  const handleRubro = (rubro) => {
    setRubroActivo(prev => prev === rubro ? null : rubro)
    setOfertasSeleccionadas([])
    setZonaSeleccionada('')
  }

  const handlePostular = async (empleoId) => {
    if (!usuario) { onRequireAuth?.(); return }
    try {
      const res = await apiFetch(`/api/postulaciones`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ empleo_id: empleoId }),
      })
      const data = await res.json()
      if (res.ok) {
        toast('¡Te postulaste exitosamente!', 'success')
      } else {
        toast(data.error || 'No se pudo postular', 'error')
      }
    } catch {
      toast('Sin conexión al servidor', 'error')
    }
  }

  return (
    <div style={{
      minHeight: '100svh',
      display: 'flex',
      flexDirection: 'column',
      paddingBottom: 'calc(76px + env(safe-area-inset-bottom))',
      boxSizing: 'border-box',
    }}>
      <style>{popupStyle}</style>

      {/* Header */}
      <div style={{
        flexShrink: 0,
        padding: '14px 16px 10px',
        background: '#f7f4ef',
        borderBottom: '1px solid rgba(77,184,168,0.2)',
      }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '10px' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '16px', fontWeight: '600', color: '#1a2e2e', fontFamily: 'Sora, sans-serif', letterSpacing: '-0.2px' }}>
              Empleos cerca tuyo
            </h2>
            <p style={{ margin: '2px 0 0', fontSize: '12px', color: error ? '#c0392b' : '#4db8a8' }}>
              {loading
                ? (demorado ? 'Despertando el servidor...' : 'Cargando...')
                : error
                  ? 'No pudimos cargar las ofertas'
                  : ubicacion
                    ? `${empleosCercanos.length} ofertas a menos de ${radioKm} km`
                    : `${empleosCercanos.length} ofertas en Rosario`}
            </p>
            {error && (
              <button
                onClick={cargarEmpleos}
                style={{
                  marginTop: '6px',
                  padding: '5px 14px',
                  borderRadius: '14px',
                  border: 'none',
                  background: '#4db8a8',
                  color: '#0a1f1f',
                  fontFamily: 'Sora, sans-serif',
                  fontWeight: '600',
                  fontSize: '11px',
                  cursor: 'pointer',
                }}
              >
                Reintentar
              </button>
            )}
          </div>
          <div style={{
            background: 'rgba(77,184,168,0.1)',
            border: '1px solid rgba(77,184,168,0.25)',
            borderRadius: '20px',
            padding: '4px 12px',
            fontSize: '12px',
            color: '#4db8a8',
            fontFamily: 'Sora, sans-serif',
            fontWeight: '500',
          }}>
            {Object.keys(empleosPorBarrio).length} barrios
          </div>
        </div>

        {/* Buscador de puesto/barrio */}
        <input
          type="text"
          placeholder="Buscar por puesto o barrio..."
          value={textoBusqueda}
          onChange={e => { setTextoBusqueda(e.target.value); setOfertasSeleccionadas([]); setZonaSeleccionada('') }}
          style={{
            width: '100%',
            padding: '9px 14px',
            borderRadius: '10px',
            border: '1px solid rgba(77,184,168,0.3)',
            background: 'rgba(77,184,168,0.06)',
            color: '#1a2e2e',
            fontSize: '13px',
            fontFamily: 'Sora, sans-serif',
            outline: 'none',
            boxSizing: 'border-box',
            marginBottom: '8px',
          }}
        />

        {/* Buscador de ubicación */}
        <div style={{ display: 'flex', gap: '6px', marginBottom: '10px' }}>
          <div style={{ position: 'relative', flex: 1 }}>
            <input
              type="text"
              placeholder="Ej: San Martín 1234"
              value={inputUbicacion}
              onChange={e => setInputUbicacion(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && buscarDireccion()}
              style={{
                width: '100%',
                padding: '9px 14px',
                paddingRight: ubicacion ? '32px' : '14px',
                borderRadius: '10px',
                border: ubicacion ? '1px solid rgba(91,141,238,0.5)' : '1px solid rgba(77,184,168,0.3)',
                background: ubicacion ? 'rgba(91,141,238,0.06)' : 'rgba(77,184,168,0.06)',
                color: '#1a2e2e',
                fontSize: '13px',
                fontFamily: 'Sora, sans-serif',
                outline: 'none',
                boxSizing: 'border-box',
              }}
            />
            {ubicacion && (
              <button
                onClick={limpiarUbicacion}
                style={{
                  position: 'absolute',
                  right: '10px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  color: '#5b8dee',
                  fontSize: '16px',
                  lineHeight: 1,
                  padding: 0,
                }}
              >×</button>
            )}
          </div>
          <button
            onClick={buscarDireccion}
            disabled={loadingUbicacion}
            style={{
              padding: '9px 12px',
              borderRadius: '10px',
              border: '1px solid rgba(77,184,168,0.3)',
              background: 'rgba(77,184,168,0.06)',
              color: '#4db8a8',
              fontSize: '13px',
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            {loadingUbicacion ? '...' : 'Buscar'}
          </button>
          <button
            onClick={usarMiUbicacion}
            disabled={loadingUbicacion}
            title="Usar mi ubicación"
            style={{
              padding: '9px 12px',
              borderRadius: '10px',
              border: '1px solid rgba(91,141,238,0.4)',
              background: 'rgba(91,141,238,0.08)',
              color: '#5b8dee',
              fontSize: '13px',
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            📍
          </button>
        </div>

        {/* Radio de búsqueda */}
        {ubicacion && (
          <div style={{ display: 'flex', gap: '6px', marginBottom: '10px' }}>
            {[1, 5, 10, 20].map(km => (
              <button
                key={km}
                onClick={() => { setRadioKm(km); setOfertasSeleccionadas([]) }}
                style={{
                  flex: 1,
                  padding: '6px 0',
                  borderRadius: '10px',
                  border: radioKm === km ? '1px solid #5b8dee' : '1px solid rgba(77,184,168,0.3)',
                  background: radioKm === km ? 'rgba(91,141,238,0.12)' : 'rgba(77,184,168,0.06)',
                  color: radioKm === km ? '#5b8dee' : '#1a2e2e',
                  fontSize: '12px',
                  fontFamily: 'Sora, sans-serif',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {km} km
              </button>
            ))}
          </div>
        )}

        {/* Filtros de rubro */}
        <div style={{ display: 'flex', gap: '8px', overflowX: 'auto', paddingBottom: '4px', scrollbarWidth: 'none' }}>
          {RUBROS.map(rubro => (
            <button
              key={rubro}
              onClick={() => handleRubro(rubro)}
              style={{
                flexShrink: 0,
                padding: '5px 12px',
                borderRadius: '999px',
                border: rubroActivo === rubro ? '1px solid #2dd4c4' : '1px solid rgba(77,184,168,0.3)',
                backgroundColor: rubroActivo === rubro ? 'rgba(45,212,196,0.15)' : 'rgba(77,184,168,0.06)',
                color: rubroActivo === rubro ? '#1a8f82' : '#1a2e2e',
                fontSize: '12px',
                fontFamily: 'Sora, sans-serif',
                fontWeight: 600,
                cursor: 'pointer',
                whiteSpace: 'nowrap',
              }}
            >
              {rubro}
            </button>
          ))}
        </div>

        {/* Leyenda */}
        <div style={{ display: 'flex', gap: '16px', marginTop: '8px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: '#1a2e2e' }}>
            <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#c9a84c' }} />
            Dirección exacta
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: '#1a2e2e' }}>
            <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#4db8a8' }} />
            Zona aproximada
          </div>
          {ubicacion && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '11px', color: '#1a2e2e' }}>
              <div style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#5b8dee' }} />
              Tu ubicación
            </div>
          )}
        </div>
      </div>

      {/* Mapa */}
      <div style={{ flexShrink: 0, height: 'min(45svh, 380px)', minHeight: 0 }}>
        <MapContainer
          center={ROSARIO_CENTER}
          zoom={13}
          style={{ height: '100%', width: '100%' }}
          zoomControl={false}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>, &copy; <a href="https://carto.com/attributions">CARTO</a>'
            url={CARTO_TILES}
          />

          {ubicacion && (
            <Marker position={[ubicacion.lat, ubicacion.lon]} icon={iconYo}>
              <Popup>
                <div style={{ minWidth: '120px', fontFamily: 'Sora, sans-serif', fontSize: '13px', color: '#1a2e2e' }}>
                  Tu ubicación
                </div>
              </Popup>
            </Marker>
          )}

          {empleosConCoords.map(e => (
            <Marker
              key={`exact-${e.id}`}
              position={[e.latitud, e.longitud]}
              icon={iconExacto}
              eventHandlers={{ click: () => { setOfertasSeleccionadas([e]); setZonaSeleccionada(e.barrio || '') } }}
            >
              <Popup>
                <div style={{ minWidth: '170px', fontFamily: 'DM Sans, sans-serif' }}>
                  <p style={{ margin: '0 0 2px', fontSize: '14px', fontWeight: '600', color: '#1a2e2e', fontFamily: 'Sora, sans-serif', letterSpacing: '-0.2px' }}>
                    {e.puesto}
                  </p>
                  <p style={{ margin: '0 0 10px', fontSize: '12px', color: '#4db8a8' }}>{e.barrio}</p>
                  <div style={{ padding: '7px 0', borderTop: '1px solid rgba(77,184,168,0.12)' }}>
                    <div style={{ fontSize: '12px', color: '#c9a84c' }}>{e.paga}</div>
                  </div>
                </div>
              </Popup>
            </Marker>
          ))}

          {Object.entries(empleosPorBarrio).map(([barrio, ofertas]) => {
            if (['rosario', 'santa fe', 'argentina'].includes(normalizarLocalidad(barrio))) return null
            // Gran Rosario (Funes, Roldán, San Lorenzo, Baigorria, Pérez,
            // Villa Gobernador Gálvez, Arroyo Seco): el backend ya ubica bien
            // esas localidades (zonas.py), así que no hace falta recortarlas.
            const enRosario = (lat, lon) =>
              lat >= -33.20 && lat <= -32.70 && lon >= -60.95 && lon <= -60.45
            const capitalizar = s => s.charAt(0).toUpperCase() + s.slice(1)
            const buscarCoords = (b) =>
              BARRIOS_COORDS[b] ||
              BARRIOS_COORDS[capitalizar(b.replace(/^Zona\s+/i, ''))] ||
              BARRIOS_COORDS[capitalizar(b.replace(/^Gran\s+/i, ''))]
            const conCoords = ofertas.find(e =>
              e.latitud != null && e.longitud != null && enRosario(e.latitud, e.longitud)
            )
            const coords = conCoords
              ? [conCoords.latitud, conCoords.longitud]
              : buscarCoords(barrio)
            if (!coords) return null
            return (
              <Marker
                key={barrio}
                position={coords}
                icon={iconZona}
                eventHandlers={{ click: () => { setOfertasSeleccionadas(ofertas); setZonaSeleccionada(barrio) } }}
              >
                <Popup>
                  <div style={{ minWidth: '170px', fontFamily: 'DM Sans, sans-serif' }}>
                    <p style={{ margin: '0 0 2px', fontSize: '14px', fontWeight: '600', color: '#1a2e2e', fontFamily: 'Sora, sans-serif', letterSpacing: '-0.2px' }}>
                      {barrio}
                    </p>
                    <p style={{ margin: '0 0 10px', fontSize: '12px', color: '#4db8a8' }}>
                      {ofertas.length} oferta{ofertas.length !== 1 ? 's' : ''} · Zona aproximada
                    </p>
                    {ofertas.slice(0, 3).map(o => (
                      <div key={o.id} style={{ padding: '7px 0', borderTop: '1px solid rgba(77,184,168,0.12)' }}>
                        <div style={{ fontSize: '13px', color: '#1a2e2e', fontWeight: '500' }}>{o.puesto}</div>
                        <div style={{ fontSize: '12px', color: '#c9a84c', marginTop: '2px' }}>{o.paga}</div>
                      </div>
                    ))}
                    {ofertas.length > 3 && (
                      <p style={{ margin: '8px 0 0', fontSize: '11px', color: '#4db8a8' }}>+{ofertas.length - 3} más</p>
                    )}
                  </div>
                </Popup>
              </Marker>
            )
          })}
        </MapContainer>
      </div>

      {/* Lista */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '1rem', background: '#f7f4ef' }}>

        {/* Modo: selección del mapa */}
        {ofertasSeleccionadas.length > 0 && (
          <>
            <p style={{ color: '#4db8a8', fontSize: '13px', marginBottom: '0.75rem' }}>
              {ofertasSeleccionadas.length} oferta{ofertasSeleccionadas.length !== 1 ? 's' : ''} en {zonaSeleccionada}
            </p>
            {ofertasSeleccionadas.map(oferta => (
              <div
                key={oferta.id}
                onClick={() => setJobModal(oferta)}
                style={{
                  background: 'var(--bg-card)',
                  borderRadius: '10px',
                  padding: '0.75rem 1rem',
                  marginBottom: '0.5rem',
                  borderLeft: '3px solid var(--mustard)',
                  cursor: 'pointer',
                }}
              >
                <p style={{ fontWeight: 600, margin: 0 }}>{oferta.puesto}</p>
                <p style={{ color: 'var(--text-secondary)', fontSize: '13px', margin: '4px 0 0' }}>
                  {oferta.barrio} · {oferta.paga}
                </p>
              </div>
            ))}
          </>
        )}

        {/* Estado vacío */}
        {ofertasSeleccionadas.length === 0 && (
          <p style={{ color: 'var(--text-muted)', fontSize: '13px', textAlign: 'center', marginTop: '16px' }}>
            Tocá un punto para ver las ofertas, o ingresá tu calle y número arriba
          </p>
        )}

        {jobModal && (
          <div style={{ marginTop: '12px' }}>
            <JobCard
              job={jobModal}
              defaultAbierto={true}
              onClose={() => setJobModal(null)}
              onPostular={handlePostular}
              onRequireAuth={!usuario ? onRequireAuth : undefined}
              usuario={usuario}
            />
          </div>
        )}
      </div>
    </div>
  )
}

export default Buscar
