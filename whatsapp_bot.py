# -*- coding: utf-8 -*-
"""Número de WhatsApp de Senda (Cloud API de Meta).

Meta llama a /webhook/whatsapp cada vez que alguien le escribe al número.
Si el mensaje es un aviso de trabajo (texto) o un flyer (imagen), se analiza
con el mismo pipeline que parser_whatsapp.py, se publica en `empleos` y se
le contesta a quien lo mandó con lo que quedó publicado.

La API oficial no puede leer grupos: los avisos llegan porque alguien se los
reenvía al número.
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import urllib.request
from collections import OrderedDict

GRAPH_URL = f"https://graph.facebook.com/{os.getenv('WHATSAPP_GRAPH_VERSION', 'v25.0')}"
SENDA_URL = os.getenv('SENDA_URL', 'https://sandbox-zeta-silk.vercel.app')

EXTENSIONES = {
    'image/jpeg': '.jpg',
    'image/png': '.png',
    'image/webp': '.webp',
}

# Meta reintenta el mismo evento si no le contestamos 200 a tiempo (pasa
# seguido con Render dormido): recordamos los últimos ids para no procesar
# dos veces. Los índices únicos de `empleos` son la segunda barrera.
_vistos = OrderedDict()
_vistos_lock = threading.Lock()
MAX_VISTOS = 1000


def _env(nombre):
    return (os.getenv(nombre) or '').strip()


def _ya_visto(mensaje_id):
    with _vistos_lock:
        if mensaje_id in _vistos:
            return True
        _vistos[mensaje_id] = True
        if len(_vistos) > MAX_VISTOS:
            _vistos.popitem(last=False)
        return False


# ── verificación ────────────────────────────────────────────────────────

def verificar_suscripcion(params):
    """GET de Meta al configurar el webhook. Devuelve el challenge a
    responder si el token coincide, o None."""
    token_esperado = _env('WHATSAPP_VERIFY_TOKEN')
    if not token_esperado:
        return None
    if params.get('hub.mode') != 'subscribe':
        return None
    if not hmac.compare_digest(params.get('hub.verify_token', ''), token_esperado):
        return None
    return params.get('hub.challenge')


def firma_valida(body, header):
    """X-Hub-Signature-256 = HMAC-SHA256 del body crudo con el App Secret.
    Sin secreto configurado no se acepta nada."""
    secreto = _env('WHATSAPP_APP_SECRET')
    if not secreto or not header or not header.startswith('sha256='):
        return False
    esperado = hmac.new(secreto.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header[len('sha256='):], esperado)


def normalizar_numero(numero):
    """Celulares argentinos: el webhook los manda con el 9 (549 + área +
    número) pero Meta los registra y les entrega sin el 9 (54 + área +
    número); mandarle al 549... falla con "número no permitido". Se usa
    siempre la forma sin el 9."""
    numero = ''.join(c for c in (numero or '') if c.isdigit())
    if numero.startswith('549') and len(numero) == 13:
        return '54' + numero[3:]
    return numero


def remitente_permitido(numero):
    """WHATSAPP_REMITENTES = números separados por coma, con o sin el 9
    (ej. 5493411234567). Vacío = cualquiera puede mandar avisos."""
    permitidos = {normalizar_numero(n) for n in _env('WHATSAPP_REMITENTES').split(',') if n.strip()}
    return not permitidos or normalizar_numero(numero) in permitidos


# ── payload ─────────────────────────────────────────────────────────────

def extraer_mensajes(payload):
    """Aplana el webhook de Meta a una lista de mensajes entrantes. Ignora
    los avisos de estado (entregado/leído) que llegan por el mismo canal."""
    mensajes = []
    for entry in payload.get('entry') or []:
        for change in entry.get('changes') or []:
            value = change.get('value') or {}
            phone_number_id = (value.get('metadata') or {}).get('phone_number_id')
            for m in value.get('messages') or []:
                tipo = m.get('type')
                mensaje = {
                    'id': m.get('id'),
                    'de': m.get('from'),
                    'tipo': tipo,
                    'phone_number_id': phone_number_id,
                    'texto': None,
                    'media_id': None,
                    'mime': None,
                }
                if tipo == 'text':
                    mensaje['texto'] = (m.get('text') or {}).get('body')
                elif tipo == 'image':
                    imagen = m.get('image') or {}
                    mensaje['media_id'] = imagen.get('id')
                    mensaje['mime'] = (imagen.get('mime_type') or 'image/jpeg').split(';')[0]
                    mensaje['texto'] = imagen.get('caption')
                mensajes.append(mensaje)
    return mensajes


# ── Graph API ───────────────────────────────────────────────────────────

def _graph(url, data=None):
    headers = {'Authorization': f"Bearer {_env('WHATSAPP_TOKEN')}"}
    if data is not None:
        data = json.dumps(data).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def descargar_media(media_id):
    """Dos pasos: el id da una URL temporal, y la URL (con el mismo token)
    da los bytes."""
    info = json.loads(_graph(f"{GRAPH_URL}/{media_id}"))
    return _graph(info['url'])


def enviar_texto(phone_number_id, a, texto):
    try:
        _graph(f"{GRAPH_URL}/{phone_number_id}/messages", {
            'messaging_product': 'whatsapp',
            'to': normalizar_numero(a),
            'type': 'text',
            'text': {'body': texto, 'preview_url': True},
        })
    except Exception as e:
        print(f"  [whatsapp] no se pudo responder a {a}: {e}")


# ── procesamiento ───────────────────────────────────────────────────────

def respuesta_para(estados):
    """Arma el texto que se le contesta a quien mandó el aviso a partir de
    [(oferta, estado)]."""
    from parser_whatsapp import GUARDADA, DUPLICADA

    if not estados:
        return ("No encontré una oferta de trabajo en este mensaje. "
                "Mandame el aviso o el flyer tal como se publicó.")

    publicadas = [o for o, e in estados if e == GUARDADA]
    repetidas = [o for o, e in estados if e == DUPLICADA]
    fallidas = len(estados) - len(publicadas) - len(repetidas)

    def _linea(o):
        return f"• {o.get('puesto')}" + (f" ({o['barrio']})" if o.get('barrio') else '')

    partes = []
    if publicadas:
        partes.append("Publicado en Senda ✅\n" + "\n".join(_linea(o) for o in publicadas))
    if repetidas:
        partes.append("Ya estaba publicado:\n" + "\n".join(_linea(o) for o in repetidas))
    if fallidas:
        partes.append(f"No pude guardar {fallidas} puesto(s); probá mandarlo de nuevo en un rato.")
    if publicadas:
        partes.append(SENDA_URL)
    return "\n\n".join(partes)


def procesar_mensaje(mensaje, sb):
    """Analiza un mensaje entrante, guarda las ofertas y devuelve el texto
    a responder (o None si no hay que responder)."""
    import parser_whatsapp as parser
    from analizar_flyer import analizar_imagen_flyer, subir_imagen_bytes

    if not remitente_permitido(mensaje['de']):
        print(f"  [whatsapp] remitente no habilitado: {mensaje['de']}")
        return None

    imagen_url = None
    mensaje_original = None

    if mensaje['tipo'] == 'image' and mensaje['media_id']:
        contenido = descargar_media(mensaje['media_id'])
        ofertas = analizar_imagen_flyer(base64.standard_b64encode(contenido).decode(), mensaje['mime'])
        if not ofertas and mensaje['texto']:
            ofertas = parser.analizar_texto(mensaje['texto'])
            mensaje_original = mensaje['texto']
        if ofertas:
            # Nombre fijo por media_id: si Meta reenvía el evento, se pisa el
            # mismo archivo y el índice (puesto, imagen_url) frena el duplicado.
            nombre = f"wa_{mensaje['media_id']}{EXTENSIONES.get(mensaje['mime'], '.jpg')}"
            imagen_url = subir_imagen_bytes(sb, contenido, nombre, mensaje['mime'])
    elif mensaje['tipo'] == 'text':
        ofertas = parser.analizar_texto(mensaje['texto'])
        mensaje_original = mensaje['texto']
    else:
        return "Por ahora leo avisos en texto o flyers en imagen. Mandámelo así y lo publico."

    estados = []
    for oferta in ofertas:
        parser.completar_ubicacion(oferta)
        estado = parser.guardar_en_supabase(oferta, imagen_url=imagen_url,
                                            mensaje_original=mensaje_original, sb=sb)
        estados.append((oferta, estado))
    return respuesta_para(estados)


def procesar_payload(payload, sb):
    for mensaje in extraer_mensajes(payload):
        if not mensaje['id'] or _ya_visto(mensaje['id']):
            continue
        print(f"  [whatsapp] {mensaje['tipo']} de {mensaje['de']}")
        try:
            respuesta = procesar_mensaje(mensaje, sb)
        except Exception as e:
            print(f"  [whatsapp] error procesando {mensaje['id']}: {e}")
            respuesta = "Tuve un problema leyendo este mensaje. Probá mandarlo de nuevo en un rato."
        if respuesta and mensaje['phone_number_id']:
            enviar_texto(mensaje['phone_number_id'], mensaje['de'], respuesta)


def procesar_en_segundo_plano(payload, sb):
    """Meta espera el 200 en pocos segundos y Claude + geocodificar tardan
    más: se contesta primero y se procesa en un hilo aparte."""
    threading.Thread(target=procesar_payload, args=(payload, sb), daemon=True).start()
