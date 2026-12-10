# -*- coding: utf-8 -*-
"""Tests de la búsqueda por contexto. Claude y los embeddings se reemplazan
por dobles: se prueba lo que Senda hace con sus respuestas."""
import json

import pytest

import asesor_ia
import busqueda_texto
import matching

EMPLEOS = [
    {'id': 1, 'puesto': 'Cajera', 'rubro': 'Ventas', 'barrio': 'Echesortu', 'jornada': 'part-time'},
    {'id': 2, 'puesto': 'Vendedor/a de salón', 'rubro': 'Ventas', 'barrio': 'Centro'},
    {'id': 3, 'puesto': 'Soldador', 'rubro': 'Construcción', 'barrio': 'Alvear'},
    {'id': 4, 'puesto': 'Recepcionista', 'rubro': 'Administración', 'barrio': None},
]
EXTERNAS = [
    {'id': 10, 'puesto': 'Cajero/a Eventual', 'rubro': 'Ventas', 'ubicacion': 'Rosario, Santa Fe', 'empresa': 'Manpower'},
    {'id': 11, 'puesto': 'Operario trefilador', 'rubro': 'Producción', 'ubicacion': 'Rosario', 'empresa': 'X'},
]
TEXTO = 'Trabajé 5 años en un kiosco, vivo en zona oeste y solo puedo a la tarde'


@pytest.fixture
def claude(monkeypatch):
    llamadas = []
    respuestas = []

    def falso(prompt, max_tokens):
        llamadas.append(prompt)
        return respuestas.pop(0)

    monkeypatch.setattr(asesor_ia, '_claude', falso)
    monkeypatch.setattr(matching, 'buscar_por_texto', lambda sb, texto, top=8: [{'empleo': EMPLEOS[3], 'razon': 'x'}])
    return llamadas, respuestas


def test_entiende_junta_candidatas_y_elige_con_razones(claude):
    llamadas, respuestas = claude
    respuestas.append({'oficios': ['cajera', 'vendedora'], 'zonas': ['zona oeste'], 'horario': 'tarde',
                       'tiene_experiencia': True, 'evitar': [], 'resumen': 'Buscás atención al público, de tarde.'})
    respuestas.append([
        {'id': 's1', 'razon': 'Es part-time en Echesortu, cerca tuyo.'},
        {'id': 'w10', 'razon': 'Piden cajeros y tenés experiencia.'},
        {'id': 's2', 'razon': 'Vendedora de salón en el centro.'},
        {'id': 's999', 'razon': 'inventada'},           # no estaba entre las candidatas
        {'id': 's1', 'razon': 'repetida'},
    ])
    r = asesor_ia.buscar_con_contexto(None, TEXTO, EMPLEOS, EXTERNAS)

    assert r['ia'] is True and r['entendimos'] == 'Buscás atención al público, de tarde.'
    assert [x['empleo']['id'] for x in r['senda']] == [1, 2]
    assert r['senda'][0]['razon'] == 'Es part-time en Echesortu, cerca tuyo.'
    assert [x['oferta']['id'] for x in r['otras']] == [10]

    candidatas = llamadas[1]
    assert 's1 | Cajera' in candidatas and 's2 | Vendedor' in candidatas
    assert 's4 | Recepcionista' in candidatas      # vino por parecido de texto
    assert 's3 | Soldador' not in candidatas       # no tiene nada que ver
    assert 'w10 | Cajero' in candidatas and 'w11' not in candidatas


def test_si_la_ia_falla_usa_la_busqueda_por_parecido(claude):
    _, respuestas = claude
    respuestas.append(json.JSONDecodeError('x', '', 0))

    def explota(prompt, max_tokens):
        raise RuntimeError('sin red')

    asesor_ia._claude, original = explota, asesor_ia._claude
    try:
        r = asesor_ia.buscar_con_contexto(None, TEXTO, EMPLEOS, EXTERNAS)
    finally:
        asesor_ia._claude = original
    assert r['ia'] is False and r['entendimos'] is None
    assert [x['empleo']['id'] for x in r['senda']] == [4] and r['otras'] == []


def test_si_ninguna_sirve_no_inventa(claude):
    _, respuestas = claude
    respuestas.append({'oficios': ['astronauta'], 'resumen': 'Buscás ser astronauta.'})
    respuestas.append([])
    r = asesor_ia.buscar_con_contexto(None, 'quiero ser astronauta', EMPLEOS, EXTERNAS)
    assert r['ia'] is True and r['senda'] == [] and r['otras'] == []


@pytest.mark.parametrize('consulta, esperado', [
    ('mozos', ['Mozo/a', 'Camarero']), ('cosinero', ['Cocinero/a']), ('chofer', ['Chófer', 'Conductor']),
    ('mozo fisherton', ['Mozo/a']), ('enfermera', []),
])
def test_busqueda_texto_igual_que_la_de_la_app(consulta, esperado):
    avisos = [{'puesto': 'Mozo/a', 'barrio': 'Fisherton'}, {'puesto': 'Camarero'}, {'puesto': 'Cocinero/a'},
              {'puesto': 'Chófer'}, {'puesto': 'Conductor'}]
    r = busqueda_texto.buscar(avisos, consulta, lambda a: {'titulo': a['puesto'], 'zona': a.get('barrio')})
    assert [a['puesto'] for a in r] == esperado
