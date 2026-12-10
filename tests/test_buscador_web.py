# -*- coding: utf-8 -*-
"""Tests del buscador web: Firecrawl se reemplaza por una respuesta grabada
(la misma forma que devuelve la API); no sale nada a internet."""
import json
import socketserver
import threading
import urllib.error
import urllib.request
from datetime import date

import pytest

import buscador_web
import main
from tests.fake_supabase import FakeSupabase

HOY = date(2026, 10, 29)
CT = 'https://ar.computrabajo.com/ofertas-de-trabajo/'


def _oferta(**kw):
    base = {'puesto': 'Mozo/a', 'empresa': 'Camilo Café', 'ubicacion': 'Rosario, Santa Fe',
            'publicada': 'Hace 3 días', 'url': CT + 'a1#lc=x', 'resumen': 'Mozo para cafetería.'}
    base.update(kw)
    return base


@pytest.mark.parametrize('texto, dias', [
    ('Hace 3 días', 3), ('Hace 1 día', 1), ('Hace 2 horas', 0), ('Hoy', 0), ('Ayer', 1),
    ('Más de 30 días', 31), ('5 de octubre', 24), ('20 de diciembre', 313), ('Hace 2 semanas', 14),
    ('25 junio 2013', 4874), ('12 de diciembre de 2019', 2513), ('15/11/2020', 2174), ('20/10/26', 9),
    ('Publicado hace 10 días', 10), ('Actualizado hace 4 horas', 0),
    ('', None), ('cualquier cosa', None), ('Fecha no disponible', None),
])
def test_entiende_las_fechas_de_los_portales(texto, dias):
    assert buscador_web.dias_desde(texto, HOY) == dias


def test_filtra_fuente_region_vigencia_estafa_y_duplicados():
    ofertas = [
        _oferta(),
        _oferta(url=CT + 'a1#otro'),                                    # duplicada
        _oferta(url='https://www.instagram.com/p/x', puesto='Moza'),    # fuente no confiable
        _oferta(url=CT + 'a2', ubicacion='Córdoba, Córdoba'),           # fuera de la región
        _oferta(url=CT + 'a3', publicada='Más de 30 días'),             # vieja
        _oferta(url=CT + 'a4', resumen='Ganá dinero desde tu casa, abonar kit'),  # estafa
        _oferta(url=CT + 'a5', ubicacion='Funes, Santa Fe', empresa='Importante empresa del sector',
                publicada='Hace 10 días'),
        _oferta(url=CT + 'a6', puesto=''),                              # sin puesto
        _oferta(url=CT + 'a7', publicada='25 junio 2013'),              # vieja, con año
        _oferta(url=CT + 'a8', publicada='Fecha no disponible'),        # sin fecha
    ]
    r = buscador_web.filtrar(ofertas, HOY)
    assert [o['url'] for o in r] == [CT + 'a1', CT + 'a5']
    assert r[0]['fuente'] == 'Computrabajo' and r[0]['confianza'] == 'alta'
    assert r[1]['confianza'] == 'media'


@pytest.mark.parametrize('url, fuente', [
    ('https://ar.computrabajo.com/x', 'Computrabajo'),
    ('https://www.zonajobs.com.ar/x', 'ZonaJobs'),
    ('https://ar.indeed.com/x', 'Indeed'),
    ('https://www.santafe.gob.ar/x', 'Gobierno de Santa Fe'),
    ('https://computrabajo.com.evil.io/x', None),
    ('https://www.facebook.com/x', None),
])
def test_solo_fuentes_confiables(url, fuente):
    assert buscador_web.fuente_de(url) == fuente


@pytest.fixture
def servidor(monkeypatch):
    buscador_web._cache.clear()
    monkeypatch.setattr(main, 'supabase', FakeSupabase())
    llamadas = []

    def firecrawl(consulta):
        llamadas.append(consulta)
        return {'success': True, 'data': {'web': [
            {'url': 'https://ar.computrabajo.com/trabajo-de-mozo', 'json': {'ofertas': [_oferta()]}},
            {'url': 'https://ar.indeed.com/q-mozo', 'json': {}},
        ]}}

    monkeypatch.setattr(buscador_web, '_llamar_firecrawl', firecrawl)
    httpd = socketserver.TCPServer(('127.0.0.1', 0), main.MiServidor)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{httpd.server_address[1]}', llamadas
    httpd.shutdown()
    httpd.server_close()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_sin_clave_no_busca(monkeypatch):
    buscador_web._cache.clear()
    monkeypatch.delenv('FIRECRAWL_API_KEY', raising=False)
    with pytest.raises(buscador_web.SinClave):
        buscador_web.buscar('mozo')


@pytest.mark.parametrize('empresa, nivel', [
    ('Grupo Oll', 'alta'), ('Laboratorios TURNER', 'alta'), ('Sushi Club', 'alta'),
    ('Importante empresa del sector', 'media'), ('Consultores de Empresas', 'media'),
    ('Grupo Consultores de Empresas', 'media'), ('Confidencial', 'media'), ('', 'media'),
])
def test_sello_de_empresa_identificada(empresa, nivel):
    assert buscador_web.confianza({'empresa': empresa}) == nivel


def test_le_pide_a_firecrawl_solo_lo_que_se_busco(monkeypatch):
    enviado = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"data": {"web": []}}'

    def urlopen(req, timeout):
        enviado.update(json.loads(req.data))
        return Resp()

    monkeypatch.setenv('FIRECRAWL_API_KEY', 'fc-test')
    monkeypatch.setattr(buscador_web.urllib.request, 'urlopen', urlopen)
    buscador_web._llamar_firecrawl('mozo')
    prompt = enviado['scrapeOptions']['formats'][0]['prompt']
    assert '"mozo"' in prompt and 'SOLO' in prompt
    assert set(enviado['includeDomains']) == set(buscador_web.FUENTES_CONFIABLES)


# ── carga automática ─────────────────────────────────────────────────

def test_actualizar_portales_guarda_por_url_y_borra_las_vencidas(monkeypatch):
    from tests.fake_supabase import FakeSupabase
    sb = FakeSupabase()
    sb.store['ofertas_externas'] = [
        {'id': 1, 'url': 'https://ar.computrabajo.com/vieja', 'fecha_publicacion': '2026-09-01'},
        {'id': 2, 'url': CT + 'a1', 'fecha_publicacion': '2026-10-20', 'puesto': 'Viejo título'},
    ]
    respuestas = {
        'mozo': [_oferta(), _oferta(url=CT + 'a2', puesto='Moza', publicada='Ayer')],
        'cocinero': [_oferta(url=CT + 'a2', puesto='Moza')],   # repetida entre rubros
    }

    def firecrawl(consulta, limite=4):
        assert limite == 2
        if consulta == 'chofer':
            raise TimeoutError()
        return {'data': {'web': [{'json': {'ofertas': respuestas.get(consulta, [])}}]}}

    monkeypatch.setattr(buscador_web, '_llamar_firecrawl', firecrawl)
    r = buscador_web.actualizar_portales(
        sb, rubros=[('Gastronomía', 'mozo'), ('Gastronomía', 'cocinero'), ('Transporte', 'chofer')], hoy=HOY)
    assert r == {'guardadas': 2, 'borradas': 1, 'errores': 1}
    por_url = {f['url']: f for f in sb.store['ofertas_externas']}
    assert set(por_url) == {CT + 'a1', CT + 'a2'}
    assert por_url[CT + 'a1']['puesto'] == 'Mozo/a'            # se actualizó
    assert por_url[CT + 'a1']['fecha_publicacion'] == '2026-10-26'
    assert por_url[CT + 'a2']['rubro'] == 'Gastronomía'


def test_vigentes_externas_ordena_y_saca_las_viejas():
    filas = [{'id': 1, 'fecha_publicacion': '2026-10-20'}, {'id': 2, 'fecha_publicacion': '2026-09-01'},
             {'id': 3, 'fecha_publicacion': '2026-10-28'}]
    assert [f['id'] for f in buscador_web.vigentes_externas(filas, HOY)] == [3, 1]


def test_endpoint_actualizar_exige_clave(servidor, monkeypatch):
    base, _ = servidor
    monkeypatch.setenv('AVISOS_CLAVE', 'clave')
    monkeypatch.setenv('FIRECRAWL_API_KEY', 'fc-x')
    llamadas = []
    monkeypatch.setattr(buscador_web, 'actualizar_portales', lambda sb: llamadas.append(1))

    def post(clave):
        req = urllib.request.Request(f'{base}/api/portales/actualizar', data=b'', method='POST',
                                     headers={'X-Senda-Clave': clave} if clave else {})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    assert post(None) == 403 and post('otra') == 403
    assert post('clave') == 202
    import time
    time.sleep(0.2)
    assert llamadas == [1]


def test_endpoint_ofertas_externas(servidor):
    base, _ = servidor
    import main
    main.supabase.store['ofertas_externas'] = [{'id': 1, 'puesto': 'Moza', 'fecha_publicacion': '2099-01-01'}]
    status, datos = _get(f'{base}/api/ofertas-externas')
    assert status == 200 and datos[0]['puesto'] == 'Moza'
