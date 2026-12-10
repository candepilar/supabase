# -*- coding: utf-8 -*-
"""Tests de /avisos/green: levantan el MiServidor real y le mandan los mismos
webhooks que manda Green API. Claude, la descarga del flyer y Nominatim se
reemplazan por dobles: no sale nada a internet."""
import json
import socketserver
import threading
import urllib.error
import urllib.request

import pytest

import analizar_flyer
import avisos_tablet
import green_api
import main
import parser_whatsapp
from tests.fake_supabase import FakeSupabase

CLAVE = 'clave-de-prueba'
GRUPO = 'Clasificados Gowther'
AVISO = 'Se busca cocinero con experiencia para el Centro. Mandar CV al 341 555-1234'
URL_FLYER = 'https://api.green-api.com/waInstance1/downloadFile/ABC'


def _webhook(id_msg, data, chat_id='120363000000@g.us', grupo=GRUPO, tipo='incomingMessageReceived'):
    return {'typeWebhook': tipo, 'idMessage': id_msg,
            'senderData': {'chatId': chat_id, 'chatName': grupo, 'sender': '549341@c.us'},
            'messageData': data}


def _texto(id_msg, texto, **kw):
    return _webhook(id_msg, {'typeMessage': 'textMessage', 'textMessageData': {'textMessage': texto}}, **kw)


def _imagen(id_msg, caption='', url=URL_FLYER, **kw):
    return _webhook(id_msg, {'typeMessage': 'imageMessage', 'fileMessageData': {
        'downloadUrl': url, 'caption': caption, 'mimeType': 'image/jpeg'}}, **kw)


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setenv('AVISOS_CLAVE', CLAVE)
    monkeypatch.setenv('AVISOS_GRUPOS', 'Gowther')
    avisos_tablet._vistos.clear()
    green_api._vistos.clear()

    fake_sb = FakeSupabase()
    monkeypatch.setattr(main, 'supabase', fake_sb)

    llamadas = {'texto': [], 'flyer': [], 'subidas': [], 'descargas': []}

    def analizar_texto(texto):
        llamadas['texto'].append(texto)
        return [{'puesto': 'Cocinero', 'barrio': 'Centro'}]

    def descargar(url):
        llamadas['descargas'].append(url)
        return b'bytes-del-flyer'

    def analizar_flyer_(b64, mime):
        llamadas['flyer'].append(mime)
        return [{'puesto': 'Repositor'}, {'puesto': 'Cajero'}]

    def subir(sb, contenido, nombre, mime):
        llamadas['subidas'].append(nombre)
        return f'https://cdn/{nombre}'

    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', analizar_texto)
    monkeypatch.setattr(green_api, 'descargar_imagen', descargar)
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer', analizar_flyer_)
    monkeypatch.setattr(analizar_flyer, 'subir_imagen_bytes', subir)
    # Sincrónico, para poder mirar el resultado apenas vuelve la respuesta.
    monkeypatch.setattr(green_api, 'procesar_en_segundo_plano', green_api.procesar_payload)
    monkeypatch.setattr(parser_whatsapp, 'geocodificar', lambda *a, **k: (None, None))
    monkeypatch.setattr(parser_whatsapp, 'notificar_nuevo_empleo', lambda *a, **k: None)

    httpd = socketserver.TCPServer(('127.0.0.1', 0), main.MiServidor)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{httpd.server_address[1]}', fake_sb, llamadas
    httpd.shutdown()
    httpd.server_close()


def _post(base, payload, auth=f'Bearer {CLAVE}', crudo=None):
    headers = {'Content-Type': 'application/json'}
    if auth is not None:
        headers['Authorization'] = auth
    body = crudo if crudo is not None else json.dumps(payload).encode()
    req = urllib.request.Request(f'{base}/avisos/green', data=body, method='POST', headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _empleos(fake_sb):
    return fake_sb.store.get('empleos', [])


# ── clave ────────────────────────────────────────────────────────────

@pytest.mark.parametrize('auth', [None, 'Bearer otra', '', 'Basic clave-de-prueba'])
def test_sin_la_clave_correcta_no_publica(entorno, auth):
    base, fake_sb, llamadas = entorno
    assert _post(base, _texto('m1', AVISO), auth=auth) == 403
    assert _empleos(fake_sb) == [] and llamadas['texto'] == []


def test_acepta_la_clave_con_o_sin_bearer(entorno):
    base, fake_sb, _ = entorno
    assert _post(base, _texto('m1', AVISO), auth=CLAVE) == 200
    assert len(_empleos(fake_sb)) == 1


def test_json_invalido_da_400(entorno):
    base, _, _ = entorno
    assert _post(base, None, crudo=b'no es json') == 400


# ── texto ────────────────────────────────────────────────────────────

def test_aviso_de_texto_del_grupo_se_publica(entorno):
    base, fake_sb, llamadas = entorno
    assert _post(base, _texto('m1', AVISO)) == 200
    assert llamadas['texto'] == [AVISO]
    empleo, = _empleos(fake_sb)
    assert empleo['puesto'] == 'Cocinero' and empleo['mensaje_original'] == AVISO


def test_texto_extendido_con_link_tambien(entorno):
    base, fake_sb, _ = entorno
    payload = _webhook('m1', {'typeMessage': 'extendedTextMessage',
                              'extendedTextMessageData': {'text': AVISO + ' https://x.com'}})
    _post(base, payload)
    assert len(_empleos(fake_sb)) == 1


def test_reintento_de_green_api_se_procesa_una_sola_vez(entorno):
    base, fake_sb, llamadas = entorno
    _post(base, _texto('m1', AVISO))
    _post(base, _texto('m1', AVISO))
    assert len(llamadas['texto']) == 1 and len(_empleos(fake_sb)) == 1


# ── qué se ignora ────────────────────────────────────────────────────

def test_chats_personales_y_otros_grupos_no_llegan_a_claude(entorno):
    base, fake_sb, llamadas = entorno
    assert _post(base, _texto('m1', AVISO, chat_id='549341@c.us', grupo='Mamá')) == 200
    assert _post(base, _texto('m2', AVISO, grupo='Familia')) == 200
    assert llamadas['texto'] == [] and _empleos(fake_sb) == []


def test_otros_eventos_y_tipos_se_ignoran(entorno):
    base, fake_sb, llamadas = entorno
    assert _post(base, {'typeWebhook': 'stateInstanceChanged', 'stateInstance': 'authorized'}) == 200
    assert _post(base, _texto('m1', AVISO, tipo='outgoingMessageReceived')) == 200
    assert _post(base, _webhook('m2', {'typeMessage': 'audioMessage'})) == 200
    assert llamadas['texto'] == [] and llamadas['descargas'] == [] and _empleos(fake_sb) == []


def test_mensajes_cortos_no_llegan_a_claude(entorno):
    base, fake_sb, llamadas = entorno
    _post(base, _texto('m1', 'Gracias!'))
    assert llamadas['texto'] == []


# ── flyers ───────────────────────────────────────────────────────────

def test_flyer_se_descarga_lee_y_publica_con_su_imagen(entorno):
    base, fake_sb, llamadas = entorno
    assert _post(base, _imagen('m1')) == 200
    assert llamadas['descargas'] == [URL_FLYER]
    assert llamadas['flyer'] == ['image/jpeg']
    nombre, = llamadas['subidas']
    assert nombre.startswith('ga_') and nombre.endswith('.jpg')
    empleos = _empleos(fake_sb)
    assert [e['puesto'] for e in empleos] == ['Repositor', 'Cajero']
    assert {e['imagen_url'] for e in empleos} == {f'https://cdn/{nombre}'}


def test_el_mismo_flyer_reenviado_no_se_paga_dos_veces(entorno):
    base, fake_sb, llamadas = entorno
    _post(base, _imagen('m1'))
    _post(base, _imagen('m2'))
    assert len(llamadas['flyer']) == 1 and len(_empleos(fake_sb)) == 2


def test_imagen_que_no_es_oferta_usa_el_epigrafe(entorno, monkeypatch):
    base, fake_sb, llamadas = entorno
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer', lambda b64, mime: [])
    _post(base, _imagen('m1', caption=AVISO))
    assert llamadas['texto'] == [AVISO] and llamadas['subidas'] == []
    empleo, = _empleos(fake_sb)
    assert empleo['puesto'] == 'Cocinero' and empleo['imagen_url'] is None


def test_imagen_que_no_es_oferta_y_sin_texto_no_publica(entorno, monkeypatch):
    base, fake_sb, llamadas = entorno
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer', lambda b64, mime: [])
    _post(base, _imagen('m1'))
    assert llamadas['texto'] == [] and _empleos(fake_sb) == []


def test_un_error_descargando_no_tira_el_servidor(entorno, monkeypatch):
    base, fake_sb, _ = entorno

    def explota(url):
        raise RuntimeError('sin red')

    monkeypatch.setattr(green_api, 'descargar_imagen', explota)
    assert _post(base, _imagen('m1')) == 200
    assert _post(base, _texto('m2', AVISO)) == 200
    assert len(_empleos(fake_sb)) == 1


# ── descarga ─────────────────────────────────────────────────────────

@pytest.mark.parametrize('url, ok', [
    ('https://api.green-api.com/waInstance1/downloadFile/A', True),
    ('https://sw-media.storage.yandexcloud.net/3100000000/a.png', True),
    ('https://do-media-7103.fra1.digitaloceanspaces.com/x', True),
    ('http://api.green-api.com/x', False),
    ('https://169.254.169.254/latest', False),
    ('https://127.0.0.1/x', False),
    ('https://10.0.0.5/x', False),
    ('https://localhost/x', False),
    ('https://srv-interno/x', False),
    ('', False),
])
def test_solo_se_descarga_por_https_y_nunca_de_la_red_interna(url, ok):
    assert green_api.url_permitida(url) is ok


# ── duplicados entre canales y logs ──────────────────────────────────

def test_la_misma_oferta_por_otro_canal_no_se_publica_dos_veces(entorno, monkeypatch):
    base, fake_sb, _ = entorno
    fake_sb.store['empleos'] = [{'id': 1, 'puesto': 'Repositor', 'contacto_email': 'RRHH@Super.com',
                                 'contacto_telefono': None, 'created_at': '2099-01-01T00:00:00+00:00'}]
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer',
                        lambda b64, mime: [{'puesto': 'Repositor', 'contacto_email': 'rrhh@super.com'},
                                           {'puesto': 'Cajero', 'contacto_email': 'rrhh@super.com'}])
    _post(base, _imagen('m1'))
    assert sorted(e['puesto'] for e in _empleos(fake_sb)) == ['Cajero', 'Repositor']


def test_mismo_puesto_con_otro_email_o_viejo_si_se_publica(entorno, monkeypatch):
    base, fake_sb, _ = entorno
    fake_sb.store['empleos'] = [
        {'id': 1, 'puesto': 'Repositor', 'contacto_email': 'otro@x.com', 'created_at': '2099-01-01T00:00:00+00:00'},
        {'id': 2, 'puesto': 'Repositor', 'contacto_email': 'rrhh@super.com', 'created_at': '2020-01-01T00:00:00+00:00'},
    ]
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer',
                        lambda b64, mime: [{'puesto': 'Repositor', 'contacto_email': 'rrhh@super.com'}])
    _post(base, _imagen('m1'))
    assert len(_empleos(fake_sb)) == 3


def test_cada_flyer_deja_una_linea_en_el_log(entorno, monkeypatch, capsys):
    base, _, _ = entorno
    _post(base, _imagen('m1'))
    _post(base, _imagen('m1'))
    _post(base, _imagen('m2'))
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer', lambda b64, mime: [])
    monkeypatch.setattr(green_api, 'descargar_imagen', lambda url: b'otro-flyer')
    _post(base, _imagen('m3'))
    salida = capsys.readouterr().out
    assert "[green] imagen de 'Clasificados Gowther'" in salida
    assert '[green] reintento de m1' in salida
    assert '[green] flyer repetido' in salida
    assert 'la IA lo descartó' in salida
