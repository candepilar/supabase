# -*- coding: utf-8 -*-
"""Coordenadas de barrios de Rosario y localidades de la región.

Cuando un aviso sólo dice la zona ("Fisherton", "San Lorenzo", "Zona Sur"),
Senda le preguntaba a Nominatim por "<zona>, Rosario, Argentina". Para las
localidades de afuera eso encontraba la *calle* con ese nombre dentro de
Rosario: los avisos de San Nicolás, San Lorenzo, Roldán o Venado Tuerto
aparecían en el mapa en pleno Rosario. Esta lista resuelve las zonas sin
preguntarle a nadie; Nominatim queda sólo para direcciones con número.

Fuentes: localidades, GeoNames (paquete geonamescache); barrios de Rosario y
localidades chicas, la mediana de las ofertas que Nominatim ya había ubicado
bien. Son puntos de referencia de la zona, no direcciones exactas.
"""
import re
import unicodedata

_CENTRO = (-32.94589, -60.64029)
_NORTE = (-32.91235, -60.68199)
_SUR = (-32.99914, -60.62289)

ZONAS = {
    # Rosario
    'centro': _CENTRO, 'macrocentro': _CENTRO, 'macro centro': _CENTRO,
    'microcentro': _CENTRO, 'rosario centro': _CENTRO, 'centro rosario': _CENTRO,
    'centro de rosario': _CENTRO,
    'norte': _NORTE, 'rosario norte': _NORTE,
    'sur': _SUR, 'sur de rosario': _SUR,
    'oeste': (-32.96943, -60.69045),
    'noroeste': (-32.93544, -60.68934),
    'sudoeste': (-32.98500, -60.68500), 'suroeste': (-32.98500, -60.68500),
    'alberdi': (-32.89509, -60.69318),
    'fisherton': (-32.91857, -60.73818),
    'pichincha': (-32.93821, -60.65968),
    'echesortu': (-32.94360, -60.68237),
    'abasto': (-32.96164, -60.64705),
    'puerto norte': (-32.92804, -60.66083),
    'alto rosario': (-32.92857, -60.67066),
    'belgrano': (-32.94097, -60.71336),
    'republica de la sexta': (-32.96562, -60.63072),
    # Gran Rosario y región (GeoNames)
    'funes': (-32.91568, -60.80995),
    'perez': (-32.99835, -60.76791),
    'parque industrial de perez': (-32.98731, -60.73487),
    'granadero baigorria': (-32.85683, -60.71754), 'baigorria': (-32.85683, -60.71754),
    'villa gobernador galvez': (-33.03016, -60.64045), 'gobernador galvez': (-33.03016, -60.64045),
    'capitan bermudez': (-32.82262, -60.71852),
    'fray luis beltran': (-32.79122, -60.72819),
    'roldan': (-32.89846, -60.90681),
    'arroyo seco': (-33.15365, -60.51168),
    'carcarana': (-32.85704, -61.15114),
    'san lorenzo': (-32.74341, -60.73613),
    'villa constitucion': (-33.22795, -60.32994),
    'venado tuerto': (-33.74585, -61.96711),
    'canada de gomez': (-32.82033, -61.39513),
    'san nicolas': (-33.33425, -60.21080), 'san nicolas de los arroyos': (-33.33425, -60.21080),
    'pinero': (-33.10921, -60.79664), 'pineiro': (-33.10921, -60.79664),
    'pueblo esther': (-33.07886, -60.56408),
    'fighiera': (-33.19375, -60.46948),
    'soldini': (-33.02422, -60.75530),
    'ibarlucea': (-32.85236, -60.78936),
    'puerto general san martin': (-32.71162, -60.73412),
    'puerto gral san martin': (-32.71162, -60.73412),
}

# Localidades de la región que no están en la lista: si el aviso dice sólo
# eso, mejor no ponerlo en el mapa que ponerlo en una calle de Rosario.
SIN_COORDENADAS = {'ricardone', 'timbues', 'alvear', 'zavalla', 'oliveros', 'andino',
                   'serodino', 'general lagos', 'coronda', 'santa fe'}

_PREFIJOS = re.compile(r'^(zona|barrio|localidad de|ciudad de|sucursal|rosario)\s+')
_SUFIJOS = re.compile(r'\s+(de rosario|rosario|y alrededores|shopping)$')


def _normalizar(texto):
    texto = unicodedata.normalize('NFD', texto.lower())
    texto = ''.join(c for c in texto if unicodedata.category(c) != 'Mn')
    texto = re.sub(r'[.\-]', ' ', texto)
    return re.sub(r'\s+', ' ', texto).strip()


def _limpiar(parte):
    anterior = None
    while anterior != parte:
        anterior = parte
        parte = _SUFIJOS.sub('', _PREFIJOS.sub('', parte)).strip()
    return parte


def ubicar_zona(texto):
    """Devuelve (lat, lon) de la primera zona conocida en `texto`, None si
    ninguna parte se reconoce, o False si es una localidad conocida sin
    coordenadas (no hay que preguntarle a Nominatim)."""
    if not texto:
        return None
    normal = _normalizar(texto)
    partes = [normal] + [p.strip() for p in re.split(r'/|,|\by\b', normal) if p.strip()]
    for parte in partes:
        for candidato in (parte, _limpiar(parte)):
            if candidato in ZONAS:
                return ZONAS[candidato]
            if candidato in SIN_COORDENADAS:
                return False
    return None
