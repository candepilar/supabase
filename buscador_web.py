# -*- coding: utf-8 -*-
"""Ofertas de otros portales de empleo para Senda, con Firecrawl.

Cada 2 días (actualizar_portales) Senda busca los rubros más pedidos en
portales de empleo reconocidos, lee cada página de resultados, extrae las
ofertas una por una y guarda en `ofertas_externas` sólo las que pasan los
filtros:

- Fuente confiable: sólo portales de empleo conocidos y sitios oficiales
  (FUENTES_CONFIABLES). Nada de redes sociales ni blogs.
- Región: Rosario y alrededores (las localidades de zonas.py).
- Vigencia: publicadas hace 30 días o menos. Si la fecha no se entiende
  ("Fecha no disponible"), la oferta no entra.
- Sin señales de estafa: se descartan las que piden plata, prometen ganancias
  fáciles o son reventa / multinivel (PATRON_ESTAFA).

No hay búsqueda en vivo pública: cada consulta gasta créditos de Firecrawl.
buscar() queda para pruebas, con una hora de memoria por consulta.
Necesita FIRECRAWL_API_KEY en el entorno.
"""
import json
import os
import re
import threading
import time
import unicodedata
import urllib.request
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import zonas

FIRECRAWL_URL = 'https://api.firecrawl.dev/v2/search'

FUENTES_CONFIABLES = {
    'computrabajo.com': 'Computrabajo',
    'zonajobs.com.ar': 'ZonaJobs',
    'bumeran.com.ar': 'Bumeran',
    'indeed.com': 'Indeed',
    'santafe.gob.ar': 'Gobierno de Santa Fe',
    'rosario.gob.ar': 'Municipalidad de Rosario',
}

ESQUEMA = {
    'type': 'object',
    'properties': {
        'ofertas': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'puesto': {'type': 'string'},
                    'empresa': {'type': 'string'},
                    'ubicacion': {'type': 'string'},
                    'publicada': {'type': 'string', 'description': 'tal cual figura: "Hace 3 días", "5 de octubre"'},
                    'url': {'type': 'string', 'description': 'link a la oferta'},
                    'resumen': {'type': 'string'},
                },
            },
        },
    },
}
# Las páginas de resultados de los portales mezclan oficios (Indeed muestra
# "moza, limpieza, repositor" en la misma página): sin pedirle a la IA que
# filtre por lo buscado, "mozo" traía Data Scientists y operarios de limpieza.
PROMPT = ('La persona busca trabajo de: "{consulta}". Extraé SOLO las ofertas de la '
          'página que correspondan a ese trabajo o a uno equivalente (sinónimos, mismo '
          'oficio, variantes de género o de nombre del puesto). No incluyas ofertas de '
          'otros oficios aunque aparezcan en la página. Para cada una, el link a la '
          'oferta y la fecha de publicación tal cual figura. Si ninguna corresponde, '
          'devolvé la lista vacía.')

PATRON_ESTAFA = re.compile(
    r'(abonar|pag(ar|ás|as) (una )?(inscripci|matr[ií]cula|kit|curso)|costo de (inscripci|ingreso)'
    r'|inversi[oó]n (inicial|m[ií]nima)|gan[aá] (dinero|plata|\$)|ingresos? (extra )?desde (tu|su) casa'
    r'|multinivel|network marketing|venta por cat[aá]logo|revendedor|criptomoneda|trading'
    r'|sin experiencia.{0,20}\$\s?\d)',
    re.IGNORECASE)

# Nombres que esconden a la empresa ("Importante empresa del sector",
# "Confidencial", "Consultora"). "Grupo Oll" es una empresa real: "grupo" solo
# no alcanza para marcarla como no identificada.
EMPRESA_GENERICA = re.compile(
    r'^(importante|reconocida|prestigiosa|destacada|empresa|confidencial|consultor(a|es)?\b'
    r'|grupo consultor|l[ií]der)', re.IGNORECASE)

MESES = {m: i for i, m in enumerate(
    ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
     'septiembre', 'octubre', 'noviembre', 'diciembre'], start=1)}
MESES['setiembre'] = 9

DIAS_VIGENCIA = 30
TTL_CACHE = 3600
MAX_CACHE = 200
_cache = OrderedDict()
_cache_lock = threading.Lock()


class SinClave(Exception):
    """No hay FIRECRAWL_API_KEY configurada."""


def _normalizar(texto):
    texto = unicodedata.normalize('NFD', (texto or '').lower())
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn').strip()


def fuente_de(url):
    host = (urlsplit(url or '').hostname or '').lower()
    for dominio, nombre in FUENTES_CONFIABLES.items():
        if host == dominio or host.endswith('.' + dominio):
            return nombre
    return None


def dias_desde(publicada, hoy=None):
    """Días desde la publicación a partir del texto del portal, o None si no
    se entiende. "Más de 30 días" devuelve 31."""
    texto = _normalizar(publicada)
    hoy = hoy or datetime.now(timezone.utc).date()
    if not texto:
        return None
    if 'mas de' in texto:
        return 31
    if any(p in texto for p in ('hoy', 'hora', 'minuto', 'recien')):
        return 0
    if 'ayer' in texto:
        return 1
    m = re.search(r'(\d+)\s*(dia|semana|mes)', texto)
    if m:
        n = int(m.group(1))
        return n * {'dia': 1, 'semana': 7, 'mes': 30}[m.group(2)]
    # "5 de octubre", "25 junio 2013", "12 de diciembre de 2019", "15/11/2020"
    m = re.search(r'(\d{1,2})(?: de)? ([a-z]+)(?:,? (?:de |del )?(\d{4}))?', texto)
    if m and m.group(2) in MESES:
        dia, mes, anio = int(m.group(1)), MESES[m.group(2)], m.group(3)
    else:
        m = re.search(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})', texto)
        if not m:
            return None
        dia, mes, anio = int(m.group(1)), int(m.group(2)), m.group(3)
        if len(anio) == 2:
            anio = '20' + anio
    try:
        fecha = hoy.replace(year=int(anio) if anio else hoy.year, month=mes, day=dia)
    except ValueError:
        return None
    if not anio and fecha > hoy:  # "20 de diciembre" leído en enero: es del año pasado
        fecha = fecha.replace(year=fecha.year - 1)
    return (hoy - fecha).days


def en_la_region(ubicacion):
    texto = _normalizar(ubicacion)
    if not texto:
        return False
    if 'rosario' in texto:
        return True
    return bool(zonas.ubicar_zona(ubicacion))


def confianza(oferta):
    empresa = (oferta.get('empresa') or '').strip()
    if empresa and not EMPRESA_GENERICA.match(empresa):
        return 'alta'
    return 'media'


def filtrar(ofertas, hoy=None):
    """Aplica región, vigencia, estafa y duplicados. Devuelve las ofertas
    limpias, con fuente, días y nivel de confianza."""
    vistos, resultado = set(), []
    for o in ofertas:
        url = (o.get('url') or '').split('#')[0]
        fuente = fuente_de(url)
        if not fuente or not o.get('puesto') or url in vistos:
            continue
        if not en_la_region(o.get('ubicacion')):
            continue
        # Sin fecha entendible no entra: "Fecha no disponible" o un formato
        # raro escondían avisos de 2013 que se mostraban como nuevos.
        dias = dias_desde(o.get('publicada'), hoy)
        if dias is None or dias < 0 or dias > DIAS_VIGENCIA:
            continue
        if PATRON_ESTAFA.search(f"{o.get('puesto', '')} {o.get('resumen', '')}"):
            continue
        vistos.add(url)
        resultado.append({
            'puesto': o['puesto'].strip(),
            'empresa': (o.get('empresa') or '').strip() or None,
            'ubicacion': (o.get('ubicacion') or '').strip(),
            'publicada': (o.get('publicada') or '').strip() or None,
            'dias': dias,
            'resumen': (o.get('resumen') or '').strip()[:280] or None,
            'url': url,
            'fuente': fuente,
            'confianza': confianza(o),
        })
    resultado.sort(key=lambda o: o['dias'])
    return resultado


def _llamar_firecrawl(consulta, limite=4):
    clave = (os.getenv('FIRECRAWL_API_KEY') or '').strip()
    if not clave:
        raise SinClave()
    cuerpo = {
        'query': f'{consulta} empleo Rosario',
        'limit': limite,
        'location': 'Argentina',
        'includeDomains': list(FUENTES_CONFIABLES),
        'scrapeOptions': {
            'formats': [{'type': 'json', 'schema': ESQUEMA, 'prompt': PROMPT.format(consulta=consulta)}],
            'onlyMainContent': True,
        },
    }
    req = urllib.request.Request(
        FIRECRAWL_URL, data=json.dumps(cuerpo).encode(), method='POST',
        headers={'Authorization': f'Bearer {clave}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def _ofertas_de_respuesta(respuesta):
    ofertas = []
    for pagina in ((respuesta or {}).get('data') or {}).get('web') or []:
        extraidas = ((pagina.get('json') or {}).get('ofertas')) or []
        if extraidas:
            ofertas.extend(extraidas)
    return ofertas


def normalizar_consulta(q):
    return re.sub(r'\s+', ' ', (q or '').strip().lower())[:80]


def buscar(q):
    """Devuelve las ofertas de la web para la consulta `q`."""
    consulta = normalizar_consulta(q)
    if len(consulta) < 3:
        return []
    ahora = time.time()
    with _cache_lock:
        guardado = _cache.get(consulta)
        if guardado and ahora - guardado[0] < TTL_CACHE:
            return guardado[1]
    resultado = filtrar(_ofertas_de_respuesta(_llamar_firecrawl(consulta)))
    print(f"  [web] {consulta!r}: {len(resultado)} ofertas")
    with _cache_lock:
        _cache[consulta] = (ahora, resultado)
        while len(_cache) > MAX_CACHE:
            _cache.popitem(last=False)
    return resultado


# ── Carga automática (cada 2 días, ver .github/workflows/portales.yml) ──────
# (rubro de Senda, qué se busca en los portales). Los rubros son los mismos
# de Senda para que los filtros de Explorar sirvan también acá.
RUBROS_PORTALES = [
    ('Gastronomía', 'mozo'),
    ('Gastronomía', 'cocinero'),
    ('Administración', 'administrativo'),
    ('Administración', 'recepcionista'),
    ('Ventas', 'vendedor'),
    ('Ventas', 'cajero'),
    ('Transporte', 'chofer'),
    ('Transporte', 'repartidor'),
    ('Limpieza', 'limpieza'),
    ('Producción', 'operario'),
    ('Salud', 'enfermero'),
    ('Tecnología', 'programador'),
]


def _fila(oferta, rubro, hoy):
    dias = oferta['dias']
    return {
        'url': oferta['url'],
        'puesto': oferta['puesto'],
        'empresa': oferta['empresa'],
        'ubicacion': oferta['ubicacion'],
        'publicada': oferta['publicada'],
        'fecha_publicacion': (hoy - timedelta(days=dias)).isoformat(),
        'resumen': oferta['resumen'],
        'fuente': oferta['fuente'],
        'confianza': oferta['confianza'],
        'rubro': rubro,
        'actualizada_at': datetime.now(timezone.utc).isoformat(),
    }


def actualizar_portales(sb, rubros=None, hoy=None):
    """Trae las ofertas de cada rubro de los portales, las guarda (una fila
    por url) y borra las de más de DIAS_VIGENCIA días. Un rubro que falla no
    frena a los demás. Devuelve {'guardadas', 'borradas', 'errores'}."""
    hoy = hoy or datetime.now(timezone.utc).date()
    filas = {}
    errores = 0
    for rubro, consulta in rubros or RUBROS_PORTALES:
        try:
            # 2 páginas por rubro: ~12 créditos de Firecrawl (2 de búsqueda + 5 por página)
            for oferta in filtrar(_ofertas_de_respuesta(_llamar_firecrawl(consulta, limite=2)), hoy):
                filas.setdefault(oferta['url'], _fila(oferta, rubro, hoy))
        except SinClave:
            raise
        except Exception as e:
            errores += 1
            print(f"  [portales] {consulta!r}: error {type(e).__name__}")
    if filas:
        sb.table('ofertas_externas').upsert(list(filas.values()), on_conflict='url').execute()

    limite = (hoy - timedelta(days=DIAS_VIGENCIA)).isoformat()
    viejas = [f['id'] for f in sb.table('ofertas_externas').select('id, fecha_publicacion').execute().data
              if str(f.get('fecha_publicacion')) < limite]
    if viejas:
        sb.table('ofertas_externas').delete().in_('id', viejas).execute()
    print(f"  [portales] {len(filas)} guardadas, {len(viejas)} vencidas borradas, {errores} errores")
    return {'guardadas': len(filas), 'borradas': len(viejas), 'errores': errores}


def vigentes_externas(filas, hoy=None):
    hoy = hoy or datetime.now(timezone.utc).date()
    limite = (hoy - timedelta(days=DIAS_VIGENCIA)).isoformat()
    filas = [f for f in filas if str(f.get('fecha_publicacion') or '') >= limite]
    return sorted(filas, key=lambda f: str(f.get('fecha_publicacion') or ''), reverse=True)
