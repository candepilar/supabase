// Textos cortos que comparten la lista y el detalle de una oferta.

export function haceCuanto(fechaISO) {
  if (!fechaISO) return ''
  const fecha = new Date(fechaISO)
  if (isNaN(fecha)) return ''
  const horas = (Date.now() - fecha.getTime()) / 36e5
  if (horas < 24) return 'hoy'
  const dias = Math.floor(horas / 24)
  if (dias === 1) return 'ayer'
  if (dias < 30) return `hace ${dias} días`
  return fecha.toLocaleDateString('es-AR', { day: 'numeric', month: 'short' })
}

export function lineaDetalle(job) {
  return [job.barrio || 'Rosario', job.jornada].filter(Boolean).join(' · ')
}
