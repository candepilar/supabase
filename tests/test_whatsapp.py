# -*- coding: utf-8 -*-
"""Tests del número de WhatsApp: levantan el MiServidor real y le mandan
webhooks firmados como los de Meta. Claude, Nominatim, la Graph API y el
storage se reemplazan por dobles: no sale nada a internet."""
import hashlib
import hmac
import json
import socketserver
import threading
import urllib.error
import urllib.request

import pytest

import main
import parser_whatsapp
import whatsapp_bot
from tests.fake_supabase import FakeSupabase

SECRETO = 'secreto-de-prueba'
PHONE_ID = '1111'


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setenv('WHATSAPP_APP_SECRET', SECRETO)
    monkeypatch.setenv('WHATSAPP_VERIFY_TOKEN', 'token-verificacion')
    monkeypatch.setenv('WHATSAPP_REMITENTES', '')
    whatsapp_bot._vistos.clear()

    fake_sb = FakeSupabase()
    monkeypatch.setattr(main, 'supabase', fake_sb)

    enviados = []
    monkeypatch.setattr(whatsapp_bot, 'enviar_texto', lambda pid, a, texto: enviados.append((pid, a, texto)))
    # Sincrónico, para poder mirar el resultado apenas vuelve la respuesta.
    monkeypatch.setattr(whatsapp_bot, 'procesar_en_segundo_plano', whatsapp_bot.procesar_payload)
    monkeypatch.setattr(parser_whatsapp, 'geocodificar', lambda *a, **k: (None, None))
    monkeypatch.setattr(parser_whatsapp, 'notificar_nuevo_empleo', lambda *a, **k: None)

    httpd = socketserver.TCPServer(('127.0.0.1', 0), main.MiServidor)
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()
    yield f'http://127.0.0.1:{httpd.server_address[1]}', fake_sb, enviados
    httpd.shutdown()
    httpd.server_close()


def _webhook(mensajes):
    return {'object': 'whatsapp_business_account', 'entry': [{'changes': [{'value': {
        'messaging_product': 'whatsapp',
        'metadata': {'phone_number_id': PHONE_ID},
        'messages': mensajes,
    }}]}]}


def _texto(mid, cuerpo, de='5493410000000'):
    return {'id': mid, 'from': de, 'type': 'text', 'text': {'body': cuerpo}}


def _post(base, payload, secreto=SECRETO):
    body = json.dumps(payload).encode()
    firma = 'sha256=' + hmac.new(secreto.encode(), body, hashlib.sha256).hexdigest()
    req = urllib.request.Request(f'{base}/webhook/whatsapp', data=body, method='POST',
                                 headers={'Content-Type': 'application/json', 'X-Hub-Signature-256': firma})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


# ── verificación ─────────────────────────────────────────────────────

def test_meta_verifica_el_webhook_con_el_token_correcto(entorno):
    base, _, _ = entorno
    url = f'{base}/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=token-verificacion&hub.challenge=12345'
    assert _get(url) == (200, '12345')


def test_token_de_verificacion_incorrecto_da_403(entorno):
    base, _, _ = entorno
    url = f'{base}/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=otro&hub.challenge=12345'
    assert _get(url)[0] == 403


def test_post_con_firma_invalida_no_publica_nada(entorno, monkeypatch):
    base, fake_sb, enviados = entorno
    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', lambda t: [{'puesto': 'Cocinero'}])
    assert _post(base, _webhook([_texto('m1', 'Busco cocinero')]), secreto='otro') == 403
    assert fake_sb.store.get('empleos', []) == []
    assert enviados == []


def test_sin_app_secret_configurado_se_rechaza_todo(entorno, monkeypatch):
    base, _, _ = entorno
    monkeypatch.setenv('WHATSAPP_APP_SECRET', '')
    assert _post(base, _webhook([])) == 403


# ── mensajes ─────────────────────────────────────────────────────────

def test_aviso_de_texto_se_publica_y_se_responde(entorno, monkeypatch):
    base, fake_sb, enviados = entorno
    monkeypatch.setattr(parser_whatsapp, 'analizar_texto',
                        lambda t: [{'puesto': 'Cocinero', 'barrio': 'Centro', 'rubro': 'Gastronomía'}])

    assert _post(base, _webhook([_texto('m1', 'Se busca cocinero en el Centro, llamar al 341...')])) == 200

    empleos = fake_sb.store['empleos']
    assert [e['puesto'] for e in empleos] == ['Cocinero']
    assert empleos[0]['mensaje_original'].startswith('Se busca cocinero')
    assert empleos[0]['fuente'] == 'parser'
    (pid, a, texto), = enviados
    assert (pid, a) == (PHONE_ID, '5493410000000')
    assert 'Publicado en Senda' in texto and 'Cocinero (Centro)' in texto


def test_un_reintento_de_meta_no_duplica_la_oferta(entorno, monkeypatch):
    base, fake_sb, enviados = entorno
    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', lambda t: [{'puesto': 'Mozo'}])
    payload = _webhook([_texto('m1', 'Se busca mozo para fin de semana')])

    _post(base, payload)
    _post(base, payload)

    assert len(fake_sb.store['empleos']) == 1
    assert len(enviados) == 1


def test_mensaje_que_no_es_oferta_avisa_y_no_publica(entorno, monkeypatch):
    base, fake_sb, enviados = entorno
    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', lambda t: [])
    _post(base, _webhook([_texto('m1', 'Hola, ¿cómo andan?')]))
    assert fake_sb.store.get('empleos', []) == []
    assert 'No encontré una oferta' in enviados[0][2]


def test_flyer_se_descarga_analiza_y_guarda_con_su_imagen(entorno, monkeypatch):
    import analizar_flyer
    base, fake_sb, enviados = entorno
    monkeypatch.setattr(whatsapp_bot, 'descargar_media', lambda mid: b'bytes-del-flyer')
    monkeypatch.setattr(analizar_flyer, 'analizar_imagen_flyer',
                        lambda b64, mime: [{'puesto': 'Repositor'}, {'puesto': 'Cajero'}])
    subidas = []
    monkeypatch.setattr(analizar_flyer, 'subir_imagen_bytes',
                        lambda sb, contenido, nombre, mime: subidas.append((contenido, nombre)) or f'https://cdn/{nombre}')

    imagen = {'id': 'm1', 'from': '5493410000000', 'type': 'image',
              'image': {'id': 'MEDIA9', 'mime_type': 'image/jpeg'}}
    _post(base, _webhook([imagen]))

    assert subidas == [(b'bytes-del-flyer', 'wa_MEDIA9.jpg')]
    empleos = fake_sb.store['empleos']
    assert [e['puesto'] for e in empleos] == ['Repositor', 'Cajero']
    assert {e['imagen_url'] for e in empleos} == {'https://cdn/wa_MEDIA9.jpg'}
    assert 'Repositor' in enviados[0][2] and 'Cajero' in enviados[0][2]


def test_audio_u_otros_tipos_reciben_una_explicacion(entorno):
    base, fake_sb, enviados = entorno
    _post(base, _webhook([{'id': 'm1', 'from': '5493410000000', 'type': 'audio', 'audio': {'id': 'A'}}]))
    assert fake_sb.store.get('empleos', []) == []
    assert 'texto o flyers' in enviados[0][2]


def test_con_lista_de_remitentes_se_ignora_a_los_demas(entorno, monkeypatch):
    base, fake_sb, enviados = entorno
    monkeypatch.setenv('WHATSAPP_REMITENTES', '5493419999999, +5493418888888')
    monkeypatch.setattr(parser_whatsapp, 'analizar_texto', lambda t: [{'puesto': 'Chofer'}])

    _post(base, _webhook([_texto('m1', 'Busco chofer con registro', de='5493410000000')]))
    assert fake_sb.store.get('empleos', []) == []
    assert enviados == []

    _post(base, _webhook([_texto('m2', 'Busco chofer con registro', de='5493418888888')]))
    assert len(fake_sb.store['empleos']) == 1


def test_estados_de_entrega_no_cuentan_como_mensajes():
    payload = {'entry': [{'changes': [{'value': {
        'metadata': {'phone_number_id': PHONE_ID},
        'statuses': [{'id': 'x', 'status': 'delivered'}],
    }}]}]}
    assert whatsapp_bot.extraer_mensajes(payload) == []


def test_respuesta_distingue_publicadas_y_repetidas():
    texto = whatsapp_bot.respuesta_para([
        ({'puesto': 'Cocinero'}, parser_whatsapp.GUARDADA),
        ({'puesto': 'Mozo', 'barrio': 'Pichincha'}, parser_whatsapp.DUPLICADA),
    ])
    assert 'Publicado en Senda ✅\n• Cocinero' in texto
    assert 'Ya estaba publicado:\n• Mozo (Pichincha)' in texto


def test_numeros_argentinos_se_normalizan_sin_el_9():
    assert whatsapp_bot.normalizar_numero('5493364599024') == '543364599024'
    assert whatsapp_bot.normalizar_numero('+54 336 459-9024') == '543364599024'
    assert whatsapp_bot.normalizar_numero('15551234567') == '15551234567'


def test_la_respuesta_sale_al_numero_sin_el_9(monkeypatch):
    llamadas = []
    monkeypatch.setattr(whatsapp_bot, '_graph', lambda url, data=None: llamadas.append((url, data)))
    whatsapp_bot.enviar_texto(PHONE_ID, '5493364599024', 'hola')
    (url, data), = llamadas
    assert url.endswith(f'/{PHONE_ID}/messages')
    assert data['to'] == '543364599024'


def test_remitentes_permitidos_con_o_sin_el_9(monkeypatch):
    monkeypatch.setenv('WHATSAPP_REMITENTES', '543364599024')
    assert whatsapp_bot.remitente_permitido('5493364599024')
    monkeypatch.setenv('WHATSAPP_REMITENTES', '5493364599024')
    assert whatsapp_bot.remitente_permitido('543364599024')
    assert not whatsapp_bot.remitente_permitido('5493410000000')
