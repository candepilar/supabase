# -*- coding: utf-8 -*-
"""Avisos del grupo de WhatsApp que llegan por Green API.

El WhatsApp Business de la tablet está vinculado a una instancia de Green API
(como un WhatsApp Web). Green API le hace POST a /avisos/green con cada
mensaje que entra al número, texto o imagen. Acá se descarta todo lo que no
sea un mensaje del grupo habilitado (AVISOS_GRUPOS) y se publica lo que sea
una oferta: el texto con el mismo parser que la tablet y los flyers con
analizar_flyer.py. Sólo se lee: no se manda nada a WhatsApp.

Green API manda en el header Authorization el token configurado en
webhookUrlToken. Se usa la misma AVISOS_CLAVE que la tablet. Si Senda no
contesta (Render dormido), Green API reintenta cada minuto durante 24 horas,
así que el mismo idMessage puede llegar más de una vez.
"""
import base64
import hashlib
import hmac
import ipaddress
import threading
import urllib.parse
import urllib.request
from collections import OrderedDict

import avisos_tablet

EXTENSIONES = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}
# Green API sirve los archivos desde su dominio o desde almacenamientos en la
# nube que cambian (Yandex, DigitalOcean...), así que no se puede fijar una
# lista de hosts. El pedido ya viene autenticado con la clave; igual sólo se
# baja por https y nunca de direcciones internas (localhost, la red de Render).
MAX_BYTES_IMAGEN = 8 * 1024 * 1024

# Reintentos de Green API (mismo idMessage) y flyers reenviados al grupo
# (mismos bytes con otro idMessage): se recuerdan para no pagarle a Claude
# dos veces. Los índices únicos de `empleos` son la segunda barrera.
_vistos = OrderedDict()
_vistos_lock = threading.Lock()
MAX_VISTOS = 2000


def _ya_visto(clave):
    with _vistos_lock:
        if clave in _vistos:
            return True
        _vistos[clave] = True
        if len(_vistos) > MAX_VISTOS:
            _vistos.popitem(last=False)
        return False


def token_valido(header):
    """Authorization tiene que ser «Bearer <AVISOS_CLAVE>» (o la clave sola)."""
    clave = avisos_tablet._env('AVISOS_CLAVE')
    token = (header or '').strip()
    if token.lower().startswith('bearer '):
        token = token[7:].strip()
    if not clave or not token:
        return False
    return hmac.compare_digest(token, clave)


def extraer_mensaje(payload):
    """Devuelve {id, grupo, tipo, texto, url, mime} si el webhook es un
    mensaje entrante de un grupo, o None para todo lo demás (estados,
    mensajes salientes, chats personales, audios, etc.)."""
    if not isinstance(payload, dict) or payload.get('typeWebhook') != 'incomingMessageReceived':
        return None
    remitente = payload.get('senderData') or {}
    if not str(remitente.get('chatId', '')).endswith('@g.us'):
        return None
    datos = payload.get('messageData') or {}
    tipo = datos.get('typeMessage')
    mensaje = {'id': payload.get('idMessage') or '', 'grupo': remitente.get('chatName') or '',
               'tipo': None, 'texto': '', 'url': None, 'mime': None}
    if tipo == 'textMessage':
        mensaje.update(tipo='texto', texto=(datos.get('textMessageData') or {}).get('textMessage') or '')
    elif tipo == 'extendedTextMessage':
        mensaje.update(tipo='texto', texto=(datos.get('extendedTextMessageData') or {}).get('text') or '')
    elif tipo == 'imageMessage':
        archivo = datos.get('fileMessageData') or {}
        mensaje.update(tipo='imagen', texto=archivo.get('caption') or '',
                       url=archivo.get('downloadUrl'), mime=archivo.get('mimeType') or 'image/jpeg')
    else:
        return None
    return mensaje


def url_permitida(url):
    partes = urllib.parse.urlsplit(url or '')
    host = (partes.hostname or '').lower().rstrip('.')
    if partes.scheme != 'https' or not host or '.' not in host:
        return False
    if host == 'localhost' or host.endswith('.localhost') or host.endswith('.internal'):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def descargar_imagen(url):
    if not url_permitida(url):
        raise ValueError('URL de descarga no permitida')
    with urllib.request.urlopen(url, timeout=30) as r:
        contenido = r.read(MAX_BYTES_IMAGEN + 1)
    if len(contenido) > MAX_BYTES_IMAGEN:
        raise ValueError('imagen demasiado grande')
    return contenido


def _guardar(ofertas, sb, imagen_url=None, mensaje_original=None):
    import parser_whatsapp as parser
    estados = []
    for oferta in ofertas:
        parser.completar_ubicacion(oferta)
        estados.append(parser.guardar_en_supabase(oferta, imagen_url=imagen_url,
                                                  mensaje_original=mensaje_original, sb=sb))
    return estados


def procesar_mensaje(mensaje, sb):
    """Analiza un mensaje del grupo y guarda las ofertas. Devuelve la lista
    de estados (vacía si se descartó o no era una oferta)."""
    import parser_whatsapp as parser
    import analizar_flyer

    if not avisos_tablet.grupo_permitido(mensaje['grupo']):
        print(f"  [green] grupo no habilitado: {mensaje['grupo']!r}")
        return []

    if mensaje['tipo'] == 'texto':
        texto = mensaje['texto'].strip()
        if avisos_tablet.es_ruido(texto):
            return []
        if avisos_tablet._ya_visto(texto):
            print(f"  [green] texto repetido de {mensaje['grupo']!r}, se saltea")
            return []
        estados = _guardar(parser.analizar_texto(texto), sb, mensaje_original=texto)
    else:
        contenido = descargar_imagen(mensaje['url'])
        huella = hashlib.sha256(contenido).hexdigest()
        if _ya_visto('img:' + huella):
            print(f"  [green] flyer repetido de {mensaje['grupo']!r}, se saltea")
            return []
        b64 = base64.standard_b64encode(contenido).decode()
        ofertas = analizar_flyer.analizar_imagen_flyer(b64, mensaje['mime'])
        imagen_url = mensaje_original = None
        if ofertas:
            # Nombre fijo por contenido: el mismo flyer reenviado pisa el
            # mismo archivo y el índice (puesto, imagen_url) frena el duplicado.
            nombre = f"ga_{huella[:24]}{EXTENSIONES.get(mensaje['mime'], '.jpg')}"
            imagen_url = analizar_flyer.subir_imagen_bytes(sb, contenido, nombre, mensaje['mime'])
        elif len(mensaje['texto'].strip()) >= 10:
            mensaje_original = mensaje['texto'].strip()
            ofertas = parser.analizar_texto(mensaje_original)
        estados = _guardar(ofertas, sb, imagen_url=imagen_url, mensaje_original=mensaje_original)

    print(f"  [green] {mensaje['tipo']} de {mensaje['grupo']!r}: {estados or 'no era una oferta (la IA lo descartó)'}")
    return estados


def procesar_payload(payload, sb):
    mensaje = extraer_mensaje(payload)
    if not mensaje or not mensaje['id']:
        return []
    if _ya_visto('id:' + mensaje['id']):
        print(f"  [green] reintento de {mensaje['id']}, ya procesado")
        return []
    try:
        return procesar_mensaje(mensaje, sb)
    except Exception as e:
        print(f"  [green] error procesando {mensaje['id']}: {type(e).__name__}")
        return []


def procesar_en_segundo_plano(payload, sb):
    """Claude + geocodificar tardan varios segundos: se le contesta a Green
    API enseguida y se procesa en un hilo aparte."""
    threading.Thread(target=procesar_payload, args=(payload, sb), daemon=True).start()
