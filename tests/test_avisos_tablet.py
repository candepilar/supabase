# -*- coding: utf-8 -*-
"""Tests de /avisos/notificacion: levantan el MiServidor real y le mandan lo
mismo que manda MacroDroid desde la tablet. Claude y Nominatim se reemplazan
por dobles: no sale nada a internet."""
import json
import socketserver
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

import avisos_tablet
import main
import parser_whatsapp
from tests.fake_supabase import FakeSupabase

CLAVE = 'clave-de-prueba'
AVISO = 'Juan: Se busca cocinero con experiencia para el Centro.\nMandar CV al 341 555-1234 "urgente"'


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setenv('AVISOS_CLAVE', CLAVE)
    monkeypatch.setenv('AVISOS_GRUPOS', 'Trabajos Rosario')
    avisos_tablet._vistos.clear()

    fake_sb = FakeSupabase()
    monkeypatch.setattr(main, 'supabase', fake_sb)

    analizados = []

    def analizar(texto):
        analizados.append(texto)
        return [{'puesto': 'Cocinero', 'barrio': 'Centro'}]

    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', analizar)
    # Sincrónico, para poder mirar el resultado apenas vuelve la respuesta.
    monkeypatch.setattr(avisos_tablet, 'procesar_en_segundo_plano', avisos_tablet._procesar_seguro)
    monkeypatch.setattr(parser_whatsapp, 'geocodificar', lambda *a, **k: (None, None))
    monkeypatch.setattr(parser_whatsapp, 'notificar_nuevo_empleo', lambda *a, **k: None)

    httpd = socketserver.TCPServer(('127.0.0.1', 0), main.MiServidor)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    yield f'http://127.0.0.1:{httpd.server_address[1]}', fake_sb, analizados
    httpd.shutdown()
    httpd.server_close()


def _post(base, body, grupo='Trabajos Rosario', clave=CLAVE, content_type='text/plain'):
    url = f'{base}/avisos/notificacion?' + urllib.parse.urlencode({'grupo': grupo})
    headers = {'Content-Type': content_type}
    if clave is not None:
        headers['X-Senda-Clave'] = clave
    req = urllib.request.Request(url, data=body.encode(), method='POST', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _empleos(fake_sb):
    return fake_sb.store.get('empleos', [])


# ── clave ────────────────────────────────────────────────────────────

def test_sin_clave_o_con_clave_incorrecta_no_publica(entorno):
    base, fake_sb, analizados = entorno
    assert _post(base, AVISO, clave=None) == 403
    assert _post(base, AVISO, clave='otra') == 403
    assert _empleos(fake_sb) == [] and analizados == []


def test_sin_clave_configurada_se_rechaza_todo(entorno, monkeypatch):
    base, _, _ = entorno
    monkeypatch.setenv('AVISOS_CLAVE', '')
    assert _post(base, AVISO, clave='') == 403


# ── avisos ───────────────────────────────────────────────────────────

def test_texto_plano_con_comillas_y_saltos_se_publica(entorno):
    base, fake_sb, analizados = entorno
    assert _post(base, AVISO) == 202
    assert analizados == [AVISO]
    empleo, = _empleos(fake_sb)
    assert empleo['puesto'] == 'Cocinero'
    assert empleo['mensaje_original'] == AVISO
    assert empleo['fuente'] == 'parser'


def test_tambien_acepta_json(entorno):
    base, fake_sb, _ = entorno
    body = json.dumps({'grupo': 'Trabajos Rosario', 'texto': AVISO})
    assert _post(base, body, grupo='', content_type='application/json') == 202
    assert len(_empleos(fake_sb)) == 1


def test_la_misma_notificacion_repetida_se_analiza_una_sola_vez(entorno):
    base, fake_sb, analizados = entorno
    _post(base, AVISO)
    _post(base, AVISO + '  ')
    assert len(analizados) == 1
    assert len(_empleos(fake_sb)) == 1


@pytest.mark.parametrize('ruido', ['📷 Foto', '3 mensajes nuevos', '5 mensajes de 2 chats',
                                    'Llamada perdida', 'Gracias!', ''])
def test_notificaciones_que_no_son_mensajes_no_llegan_a_claude(entorno, ruido):
    base, fake_sb, analizados = entorno
    assert _post(base, ruido) == 202
    assert analizados == [] and _empleos(fake_sb) == []


def test_solo_se_lee_el_grupo_configurado(entorno, monkeypatch):
    base, fake_sb, analizados = entorno
    monkeypatch.setenv('AVISOS_GRUPOS', 'trabajos rosario')

    _post(base, AVISO, grupo='Familia')
    _post(base, AVISO, grupo='')
    assert analizados == []

    _post(base, AVISO, grupo='Trabajos Rosario (3 mensajes)')
    assert len(_empleos(fake_sb)) == 1


def test_sin_grupo_configurado_no_se_lee_ninguno(entorno, monkeypatch):
    base, fake_sb, analizados = entorno
    monkeypatch.setenv('AVISOS_GRUPOS', '')
    assert _post(base, AVISO) == 202
    assert analizados == [] and _empleos(fake_sb) == []


def test_un_error_al_analizar_no_tira_el_servidor(entorno, monkeypatch):
    base, fake_sb, _ = entorno

    def explota(texto):
        raise RuntimeError('detalle interno con secretos')

    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', explota)
    assert _post(base, AVISO) == 202
    assert _empleos(fake_sb) == []
    assert _post(base, 'Se busca mozo para el finde en Pichincha') == 202
