// Correr con: npm run test:js
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { buscar, raiz, coincide } from '../../src/busqueda.js'

const AVISOS = [
  { puesto: 'Mozo/a', rubro: 'Gastronomía', barrio: 'Centro' },
  { puesto: 'Mozos', rubro: 'Gastronomía', barrio: 'Fisherton', descripcion: 'Restaurante Ramona' },
  { puesto: 'Camarero', rubro: 'Gastronomía', barrio: null, descripcion: 'Chichilo’s Funes' },
  { puesto: 'Mozx y Cocinero', rubro: 'Gastronomía', barrio: null },
  { puesto: 'Cocinero/a', rubro: 'Gastronomía', barrio: 'Génova 1465' },
  { puesto: 'Cocinera Sandwichera', rubro: 'Gastronomía', barrio: null },
  { puesto: 'Chófer para camión con hidrogrúas', rubro: 'Transporte', barrio: null },
  { puesto: 'Conductor profesional', rubro: 'Transporte', barrio: 'Pueblo Esther' },
  { puesto: 'Asesor comercial', rubro: 'Ventas', barrio: null },
  { puesto: 'Repositor/a', rubro: 'Ventas', barrio: null },
  { puesto: 'Peluquer@', rubro: 'Servicios', barrio: null },
  { puesto: 'Desarrollador/ Líder técnico', rubro: 'Tecnología', barrio: null },
  { puesto: 'Niñera', rubro: 'Cuidados', barrio: 'Pueblo Esther' },
  { puesto: 'Operario de Limpieza Integral', rubro: 'Limpieza', barrio: 'Alvear' },
  { puesto: 'Electricista Industrial', rubro: 'Construcción', barrio: 'Timbúes' },
]
const campos = a => ({ titulo: a.puesto, rubro: a.rubro, zona: a.barrio, texto: a.descripcion })
const titulos = q => buscar(AVISOS, q, campos).map(a => a.puesto)

test('raíces sin plural ni género', () => {
  assert.equal(raiz('Mozos'), 'moz')
  assert.equal(raiz('moza'), 'moz')
  assert.equal(raiz('Mozx'), 'moz')
  assert.equal(raiz('choferes'), 'chofer')
  assert.equal(raiz('Cocineras'), 'cociner')
  assert.equal(raiz('Peluquer@'), 'peluquer')
})

test('plural, género y sinónimos del oficio', () => {
  for (const q of ['mozo', 'mozos', 'moza', 'camarero', 'mesero']) {
    const r = titulos(q)
    assert.ok(r.includes('Mozo/a') && r.includes('Mozos') && r.includes('Camarero') && r.includes('Mozx y Cocinero'), q)
  }
  assert.deepEqual(titulos('cocinera').slice(0, 3).sort(), ['Cocinera Sandwichera', 'Cocinero/a', 'Mozx y Cocinero'].sort())
})

test('errores de tipeo', () => {
  assert.ok(titulos('cosinero').includes('Cocinero/a'))
  assert.ok(titulos('repocitor').includes('Repositor/a'))
  assert.ok(titulos('electrisista').includes('Electricista Industrial'))
})

test('acentos y ñ', () => {
  assert.ok(titulos('chofer').includes('Chófer para camión con hidrogrúas'))
  assert.ok(titulos('ninera').includes('Niñera'))
  assert.ok(titulos('timbues').includes('Electricista Industrial'))
})

test('varias palabras: todas tienen que aparecer, en cualquier campo', () => {
  assert.deepEqual(titulos('mozo fisherton'), ['Mozos'])
  assert.deepEqual(titulos('busco trabajo de chofer'), ['Chófer para camión con hidrogrúas', 'Conductor profesional'])
  assert.deepEqual(titulos('mozo funes'), ['Camarero'])
})

test('el título pesa más que el rubro o la descripción', () => {
  assert.equal(titulos('vendedor')[0], 'Asesor comercial')
  assert.equal(titulos('limpieza')[0], 'Operario de Limpieza Integral')
})

test('no inventa coincidencias', () => {
  assert.deepEqual(titulos('enfermera'), [])
  assert.deepEqual(titulos('programador').length, 1)
  assert.ok(!coincide('moz', 'mozzarell'))
})

test('sin búsqueda devuelve la lista tal cual', () => {
  assert.equal(buscar(AVISOS, '   ', campos), AVISOS)
  assert.equal(buscar(AVISOS, 'de la', campos), AVISOS)
})
