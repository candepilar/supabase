# -*- coding: utf-8 -*-
import pytest

import parser_whatsapp
import zonas


@pytest.mark.parametrize('texto, esperado', [
    ('Fisherton', 'fisherton'),
    ('Zona Pichincha', 'pichincha'),
    ('Zona Sur', 'sur'),
    ('Rosario, zona sur', 'sur'),
    ('Zona Sudoeste de Rosario', 'sudoeste'),
    ('Macrocentro', 'centro'),
    ('Echesortu/Pichincha', 'echesortu'),
    ('Funes y Fisherton', 'funes'),
    ('Granadero Baigorria y Rosario Zona Norte', 'granadero baigorria'),
    ('Sucursal Funes', 'funes'),
    ('Rosario-Piñeiro', 'pinero'),
    ('Zona Puerto Norte/Alto Rosario Shopping', 'puerto norte'),
    ('San Nicolás', 'san nicolas'),
    ('Villa Gobernador Gálvez', 'villa gobernador galvez'),
    ('Puerto Gral. San Martín', 'puerto general san martin'),
])
def test_reconoce_zonas_escritas_de_muchas_formas(texto, esperado):
    assert zonas.ubicar_zona(texto) == zonas.ZONAS[esperado]


def test_las_localidades_de_afuera_no_caen_en_rosario():
    """El bug: San Lorenzo, San Nicolás o Roldán aparecían en la calle
    homónima de Rosario. Tienen que quedar lejos del centro."""
    centro = zonas.ZONAS['centro']
    for localidad in ('San Lorenzo', 'San Nicolás', 'Roldán', 'Venado Tuerto', 'Villa Constitución'):
        lat, lon = zonas.ubicar_zona(localidad)
        assert abs(lat - centro[0]) + abs(lon - centro[1]) > 0.15, localidad


@pytest.mark.parametrize('texto', ['Ricardone', 'Timbúes', 'Alvear', 'Zavalla, Pérez, Soldini'])
def test_localidades_sin_coordenadas_no_van_al_mapa(texto):
    # Zavalla es la primera parte: aunque después diga Pérez, no se adivina.
    assert zonas.ubicar_zona(texto) is False


@pytest.mark.parametrize('texto', ['', None, 'Rosario', 'Villa General Savio', 'Moza/Mozo'])
def test_lo_que_no_se_reconoce_devuelve_none(texto):
    assert zonas.ubicar_zona(texto) is None


def test_completar_ubicacion_con_zona_no_llama_a_nominatim(monkeypatch):
    llamadas = []
    monkeypatch.setattr(parser_whatsapp, 'geocodificar', lambda *a, **k: llamadas.append(a) or (1, 1))
    oferta = parser_whatsapp.completar_ubicacion({'puesto': 'Mozo', 'barrio': 'San Lorenzo'})
    assert (oferta['latitud'], oferta['longitud']) == zonas.ZONAS['san lorenzo']
    assert llamadas == []

    oferta = parser_whatsapp.completar_ubicacion({'puesto': 'Mozo', 'barrio': 'Ricardone'})
    assert 'latitud' not in oferta and llamadas == []


def test_completar_ubicacion_con_direccion_sigue_usando_nominatim(monkeypatch):
    monkeypatch.setattr(parser_whatsapp, 'geocodificar', lambda *a, **k: (-32.95, -60.65))
    oferta = parser_whatsapp.completar_ubicacion({'puesto': 'Mozo', 'direccion': 'Mitre 1198', 'barrio': 'Centro'})
    assert (oferta['latitud'], oferta['longitud']) == (-32.95, -60.65)
