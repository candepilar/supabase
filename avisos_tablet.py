# -*- coding: utf-8 -*-
"""Avisos que llegan desde la tablet que lee las notificaciones del grupo.

Una tablet Android con WhatsApp vinculado a la cuenta de Cande y MacroDroid
le hace POST a /avisos/notificacion cada vez que entra una notificación del
grupo. Sólo se lee: no se manda nada a WhatsApp. El texto pasa por el mismo
pipeline que parser_whatsapp.py y se publica en `empleos`.

MacroDroid no escapa comillas ni saltos de línea al armar un JSON, así que
el cuerpo se acepta como texto plano (el mensaje tal cual) con el grupo en
`?grupo=`, o como JSON {"grupo", "texto"}.

Los flyers no vienen en la notificación: por ahora sólo texto.
"""
import hashlib
import hmac
import json
import os
import re
import threading
from collections import OrderedDict

# Android re-publica la notificación del grupo cada vez que entra otro
# mensaje, y MacroDroid la vuelve a mandar: se recuerdan los textos vistos
# para no pagarle a Claude dos veces por el mismo aviso. Los índices únicos
# de `empleos` son la segunda barrera (por ejemplo después de un reinicio).
_vistos = OrderedDict()
_vistos_lock = threading.Lock()
MAX_VISTOS = 2000

# Notificaciones que no son un mensaje: resúmenes, llamadas, borrados.
PATRON_RUIDO = re.compile(
    r'^(\d+ mensajes?( nuevos?)?( de \d+ chats?)?|'
    r'se eliminó este mensaje|este mensaje fue eliminado|'
    r'llamada( de voz| de video)?( perdida| entrante)?|'
    r'(📷|🎥|🎤|📄|🎵|📎)\s*\S+)$',
    re.IGNORECASE,
)


def _env(nombre):
    return (os.getenv(nombre) or '').strip()


def clave_valida(header):
    """X-Senda-Clave tiene que coincidir con AVISOS_CLAVE. Sin clave
    configurada no se acepta nada."""
    clave = _env('AVISOS_CLAVE')
    if not clave or not header:
        return False
    return hmac.compare_digest(header.strip(), clave)


def grupo_permitido(grupo):
    """AVISOS_GRUPOS = parte del nombre del grupo (o de varios, separados por
    coma), sin distinguir mayúsculas. Vacío = no se acepta ninguno: si la
    regla de MacroDroid quedara mal filtrada, los chats personales no pueden
    terminar en Claude ni en Senda. Se busca dentro del título porque Android
    a veces le agrega «(3 mensajes)»."""
    permitidos = [g.strip().lower() for g in _env('AVISOS_GRUPOS').split(',') if g.strip()]
    titulo = (grupo or '').lower()
    return any(p in titulo for p in permitidos)


def leer_pedido(body, content_type, grupo_query):
    """Devuelve (grupo, texto) a partir del cuerpo crudo."""
    texto_crudo = body.decode('utf-8', errors='replace')
    if 'json' in (content_type or '').lower():
        try:
            datos = json.loads(texto_crudo)
        except ValueError:
            datos = None
        if isinstance(datos, dict):
            return (str(datos.get('grupo') or grupo_query or ''),
                    str(datos.get('texto') or ''))
    return grupo_query or '', texto_crudo


def es_ruido(texto):
    return len(texto) < 10 or bool(PATRON_RUIDO.match(texto))


def _ya_visto(texto):
    clave = hashlib.sha256(' '.join(texto.split()).lower().encode()).hexdigest()
    with _vistos_lock:
        if clave in _vistos:
            return True
        _vistos[clave] = True
        if len(_vistos) > MAX_VISTOS:
            _vistos.popitem(last=False)
        return False


def procesar_aviso(grupo, texto, sb):
    """Analiza el texto y guarda las ofertas. Devuelve la lista de estados
    (vacía si se descartó o no era una oferta)."""
    import parser_whatsapp as parser

    texto = (texto or '').strip()
    if not grupo_permitido(grupo):
        print(f"  [tablet] grupo no habilitado: {grupo!r}")
        return []
    if es_ruido(texto) or _ya_visto(texto):
        return []

    estados = []
    for oferta in parser.analizar_texto(texto):
        parser.completar_ubicacion(oferta)
        estados.append(parser.guardar_en_supabase(oferta, mensaje_original=texto, sb=sb))
    print(f"  [tablet] {grupo!r}: {estados or 'no era una oferta'}")
    return estados


def _procesar_seguro(grupo, texto, sb):
    try:
        procesar_aviso(grupo, texto, sb)
    except Exception as e:
        print(f"  [tablet] error procesando aviso: {type(e).__name__}")


def procesar_en_segundo_plano(grupo, texto, sb):
    """Claude + geocodificar tardan varios segundos: se le contesta a
    MacroDroid enseguida y se procesa en un hilo aparte."""
    threading.Thread(target=_procesar_seguro, args=(grupo, texto, sb), daemon=True).start()
