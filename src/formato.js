// Textos cortos que comparten la lista y el detalle de una oferta.

// No mostramos la antigüedad de las ofertas.
export function haceCuanto() {
  return ''
}

export function lineaDetalle(job) {
  return [job.barrio || 'Rosario', job.jornada].filter(Boolean).join(' · ')
}
