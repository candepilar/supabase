// Búsqueda instantánea de ofertas (Explorar, Otras fuentes y Mapa).
//
// Antes se buscaba el texto exacto dentro del título: "mozos" no encontraba
// "Mozo/a", "camarero" no encontraba "Mozo", "cosinero" no encontraba nada y
// "mozo fisherton" buscaba la frase entera pegada. Ahora:
//   - cada palabra se busca por separado (todas tienen que aparecer),
//   - se comparan raíces: sin plural ni género (mozos, moza, mozo → moz),
//   - se aceptan sinónimos del oficio (mozo ~ camarero ~ mesero),
//   - se perdona un error de tipeo en palabras de 5 letras o más,
//   - se ordena por relevancia: pesa más el título que la descripción.
// Corre en el navegador, sin servidor: filtra mientras escribís.

const SIN_SIGNIFICADO = new Set([
  'a', 'al', 'con', 'de', 'del', 'el', 'en', 'la', 'las', 'lo', 'los', 'o', 'para', 'por', 'un', 'una', 'y',
  'busco', 'buscando', 'quiero', 'trabajo', 'trabajar', 'empleo', 'puesto', 'algo', 'de', 'como', 'cerca',
])

// Grupos de raíces que significan lo mismo para quien busca trabajo.
const SINONIMOS = [
  ['moz', 'camarer', 'meser'],
  ['cocin', 'cociner', 'chef'],
  ['vendedor', 'vent', 'comercial', 'asesor', 'promotor'],
  ['chofer', 'conductor', 'camioner', 'transportist', 'remiser'],
  ['repartidor', 'repart', 'cadet', 'delivery', 'distribuidor'],
  ['limpiez', 'maestranz', 'mucam', 'limpiador'],
  ['administrativ', 'administracion', 'secretari'],
  ['recepcionist', 'recepcion'],
  ['programador', 'desarrollador', 'developer', 'softwar'],
  ['enfermer', 'enfermeri'],
  ['cajer', 'caj'],
  ['operari', 'fabric'],
  ['peluquer', 'barber'],
  ['niner', 'cuidador', 'acompanant'],
  ['albanil', 'construccion', 'obrer'],
  ['electricist', 'electric'],
  ['deposit', 'logistic', 'almacen'],
  ['contador', 'contabl'],
]
const GRUPO = new Map()
SINONIMOS.forEach((grupo, i) => grupo.forEach(r => GRUPO.set(r, i)))

export function normalizar(texto) {
  return String(texto ?? '')
    .toLowerCase()
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/ñ/g, 'n')
}

// Raíz de una palabra: sin plural y sin la vocal de género. Alcanza para
// los títulos de avisos, que son cortos y casi siempre sustantivos.
export function raiz(palabra) {
  let p = normalizar(palabra).replace(/[@x]$/, '')
  if (p.length > 4 && /[^aeiou]es$/.test(p)) p = p.slice(0, -2)      // choferes → chofer
  else if (p.length > 3 && p.endsWith('s')) p = p.slice(0, -1)        // mozos → mozo
  if (p.length > 3 && /[aoe]$/.test(p)) p = p.slice(0, -1)            // mozo, moza → moz
  return p
}

export function palabras(texto) {
  return normalizar(texto)
    .split(/[^a-z0-9@]+/)
    .filter(p => p && !SIN_SIGNIFICADO.has(p))
    .map(raiz)
    .filter(Boolean)
}

function unaLetraDeDiferencia(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false
  let i = 0, j = 0, diferencias = 0
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i++; j++; continue }
    if (++diferencias > 1) return false
    if (a.length > b.length) i++
    else if (b.length > a.length) j++
    else { i++; j++ }
  }
  return diferencias + (a.length - i) + (b.length - j) <= 1
}

// ¿La raíz buscada coincide con la raíz de una palabra del aviso?
export function coincide(buscada, delAviso) {
  if (buscada === delAviso) return true
  const corta = Math.min(buscada.length, delAviso.length)
  if (corta >= 4 && (delAviso.startsWith(buscada) || buscada.startsWith(delAviso))) return true
  const g1 = GRUPO.get(buscada), g2 = GRUPO.get(delAviso)
  if (g1 !== undefined && g1 === g2) return true
  if (corta >= 5 && unaLetraDeDiferencia(buscada, delAviso)) return true
  return false
}

const PESOS = { titulo: 3, rubro: 2, zona: 2, texto: 1 }

// Devuelve los avisos que tienen todas las palabras buscadas, ordenados por
// relevancia. `campos(aviso)` dice de dónde sacar título, rubro, zona y texto.
// Sin búsqueda, devuelve la lista tal cual (con su orden original).
export function buscar(lista, consulta, campos) {
  const buscadas = palabras(consulta)
  if (!buscadas.length) return lista
  const resultados = []
  lista.forEach((aviso, posicion) => {
    const c = campos(aviso)
    const porCampo = Object.entries(PESOS).map(([campo, peso]) => [palabras(c[campo]), peso])
    let puntaje = 0
    for (const b of buscadas) {
      let mejor = 0
      for (const [lista, peso] of porCampo) {
        if (peso > mejor && lista.some(p => coincide(b, p))) mejor = peso
      }
      if (!mejor) return
      puntaje += mejor
    }
    resultados.push({ aviso, puntaje, posicion })
  })
  resultados.sort((x, y) => y.puntaje - x.puntaje || x.posicion - y.posicion)
  return resultados.map(r => r.aviso)
}
