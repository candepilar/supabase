# -*- coding: utf-8 -*-
import os
import re
import json
import base64
import shutil
import tempfile
import urllib.request
import urllib.parse
import zipfile
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from supabase import create_client
import anthropic

from notificaciones_push import notificar_nuevo_empleo
from analizar_flyer import analizar_imagen_flyer

load_dotenv()

# Con guardas para poder importar el módulo sin credenciales (tests, o el
# bot de whatsapp_bot.py, que le pasa su propio cliente de supabase).
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")) if os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_KEY") else None
cliente = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY")) if os.getenv("ANTHROPIC_API_KEY") else None

EXTENSIONES_IMAGEN = ('.jpg', '.jpeg', '.png', '.webp')

BARRIOS_GENERICOS = {
    'rosario', 'zona rosario', 'gran rosario', 'santa fe', 'argentina',
    'provincia de santa fe', 'rosario, santa fe',
}
MEDIA_TYPES = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
}

PROMPT_TEXTO = """Sos un asistente que analiza mensajes de grupos de WhatsApp de trabajo en Rosario, Argentina.

Tu tarea: detectar si el mensaje contiene una oferta laboral ACTIVA donde alguien busca contratar a una persona.

SOLO es una oferta laboral si:
- Alguien busca empleados o trabajadores para un puesto concreto
- Hay una posición disponible para cubrir

NO es una oferta laboral si es:
- Un curso, taller, capacitación o formación
- Una búsqueda de empleo (alguien que busca trabajo para sí mismo)
- Un servicio o producto a la venta
- Una noticia, anuncio o información general
- Una convocatoria a voluntarios

Si ES una oferta laboral, devolvé SOLO un array JSON (sin explicaciones, sin markdown, sin backticks).
Si hay múltiples puestos en el mismo mensaje, devolvé un objeto por cada puesto.
Ejemplo con un puesto: [{{...}}]
Ejemplo con varios: [{{...}}, {{...}}, {{...}}]

Cada objeto debe tener:
[
  {{
    "puesto": "nombre del puesto",
    "rubro": "uno de: Gastronomía, Ventas, Construcción, Diseño, Tecnología, Administración, Limpieza, Cuidados, Transporte, Marketing, Servicios, Industria, Producción, Agro, Salud, Técnico, Seguridad, Otros. Usar Ventas para: vendedores, atención al público, cajeros, repositores, asesores comerciales. Usar Producción para: responsable de producción, supervisor de fábrica, operario, encargado de planta, jefe de línea. Usar Industria para: ingenieros, técnicos especializados, profesionales de ciencias aplicadas. Usar Construcción para: albañiles, electricistas, plomeros, carpinteros, pintores. Usar Agro para: agronomía, campo, ganadería, agricultura, agroexportación. Usar Salud para: médicos, enfermeros, farmacéuticos, kinesiólogos, nutricionistas, coordinadores de salud. Usar Técnico para: técnicos en celulares, informática, ascensores, mecánica, control de plagas, equipamiento. Usar Seguridad para: vigiladores, porteros, personal de seguridad, guardias.",
    "barrio": "nombre del barrio o zona (ej: 'Centro', 'Fisherton', 'Zona Norte'). Solo el nombre sin número de calle. Si hay calle y número, ponelo en `direccion`. null si no se menciona",
    "direccion": "calle real y número de calle (ej: 'Mitre 1198', 'San Martín 450', 'Barra 709 bis'). Si el texto tiene calle + número aunque parezca un barrio, ponerlo acá. NO poner nombres de locales o empresas aunque tengan número. null si no hay dirección real.",
    "paga": "monto o condición de pago, null si no se menciona",
    "descripcion": "descripción breve en una oración",
    "contacto_telefono": "número de teléfono, null si no hay",
    "contacto_email": "email, null si no hay",
    "jornada": "una de: full-time, part-time, null. SOLO completar si el aviso lo dice con estas palabras exactas o equivalentes claras ('tiempo completo', 'medio tiempo', 'turno mañana/tarde/noche' NO cuenta). Si no lo dice, null.",
    "experiencia_requerida": "sin experiencia" si el aviso dice explícitamente que no se requiere experiencia (frases como 'sin experiencia', 'no excluyente', 'no es necesaria experiencia'), "con experiencia" si la pide, null si no se menciona
  }}
]

Si NO es una oferta laboral, devolvé exactamente: null

Mensaje: "{mensaje}"
"""

PATRON_MENSAJE = re.compile(
    r'^\[?\d{1,2}/\d{1,2}/\d{2,4},\s\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.??\s?m\.?)?\]?\s(?:[-\u2013]\s)?',
    re.IGNORECASE
)
PATRON_PREFIJO = re.compile(
    r'^\[?\d{1,2}/\d{1,2}/\d{2,4},\s\d{1,2}:\d{2}(?::\d{2})?(?:\s?[ap]\.??\s?m\.?)?\]?\s(?:[-\u2013]\s)?[^:]+:\s',
    re.IGNORECASE
)


# Fecha y hora al principio de cada mensaje, en los dos formatos que exporta
# WhatsApp: iPhone "[20/8/26, 9:42:12 p. m.] Nombre:" y Android "20/8/26, 21:42 - Nombre:".
PATRON_FECHA = re.compile(
    r'^\[?(\d{1,2})/(\d{1,2})/(\d{2,4}),\s(\d{1,2}):(\d{2})(?::(\d{2}))?\s?([ap])?\.?\s?(?:m\.?)?',
    re.IGNORECASE
)
ZONA_ARGENTINA = timezone(timedelta(hours=-3))


def fecha_de_linea(linea):
    """Devuelve la fecha del mensaje (hora de Argentina) o None si la línea no
    empieza con una fecha. Los grupos son de Rosario: día/mes/año."""
    m = PATRON_FECHA.match(normalizar_linea(linea))
    if not m:
        return None
    dia, mes, anio, hora, minuto, segundo, ampm = m.groups()
    anio = int(anio) + (2000 if len(anio) == 2 else 0)
    hora = int(hora)
    if ampm:
        hora = hora % 12 + (12 if ampm.lower() == 'p' else 0)
    try:
        return datetime(anio, int(mes), int(dia), hora, int(minuto), int(segundo or 0), tzinfo=ZONA_ARGENTINA)
    except ValueError:
        return None


def normalizar_linea(linea):
    return linea.replace('\u200e', '').replace('\u202f', ' ').replace('\xa0', ' ').rstrip('\n')


def resolver_adjunto(texto, carpeta):
    imagen_path = None
    match_adjunto = re.search(r'<adjunto:\s*(.+?)>', texto, re.IGNORECASE)
    if not match_adjunto:
        return None

    nombre = match_adjunto.group(1).strip()
    candidato = os.path.join(carpeta, nombre)
    if os.path.exists(candidato) and candidato.lower().endswith(EXTENSIONES_IMAGEN):
        return candidato

    nombre_corregido = re.sub(r'\.jjpg$', '.jpg', nombre, flags=re.IGNORECASE)
    nombre_corregido = re.sub(r'(\d{4}-\d{2}-0)(\d{2})-(\d{2}-)', r'\g<1>\2-\3', nombre_corregido)
    candidato2 = os.path.join(carpeta, nombre_corregido)
    if os.path.exists(candidato2) and candidato2.lower().endswith(EXTENSIONES_IMAGEN):
        return candidato2

    prefijo = nombre.split('-')[0]
    for archivo in os.listdir(carpeta):
        if archivo.startswith(prefijo + '-') and archivo.lower().endswith(EXTENSIONES_IMAGEN):
            imagen_path = os.path.join(carpeta, archivo)
            break

    return imagen_path


def dividir_bloques_texto(lineas):
    bloques = []
    actual = []

    for linea in lineas:
        texto = normalizar_linea(linea).strip()
        if not texto:
            if actual:
                bloques.append({'texto': ' '.join(actual), 'imagen': None})
                actual = []
            continue

        actual.append(texto)

    if actual:
        bloques.append({'texto': ' '.join(actual), 'imagen': None})

    return bloques


def parsear_formato_whatsapp(lineas, carpeta):
    mensajes = []
    actual = None

    for linea in lineas:
        linea = normalizar_linea(linea)
        if PATRON_MENSAJE.match(linea):
            if actual and (len(actual.get('texto', '')) > 5 or actual.get('imagen')):
                mensajes.append(actual)

            texto = PATRON_PREFIJO.sub('', linea).strip()
            actual = {
                'texto': texto,
                'imagen': resolver_adjunto(texto, carpeta),
                'fecha': fecha_de_linea(linea),
            }
        elif actual and linea.strip():
            actual['texto'] += ' ' + linea.strip()

    if actual and (len(actual.get('texto', '')) > 5 or actual.get('imagen')):
        mensajes.append(actual)

    return mensajes


def parsear_mensajes(archivo_txt):
    carpeta = os.path.dirname(os.path.abspath(archivo_txt))

    with open(archivo_txt, 'r', encoding='utf-8') as f:
        lineas = f.readlines()

    indice_primer_mensaje = next(
        (indice for indice, linea in enumerate(lineas) if PATRON_MENSAJE.match(normalizar_linea(linea))),
        None
    )

    if indice_primer_mensaje is None:
        return dividir_bloques_texto(lineas), carpeta

    mensajes = []
    if indice_primer_mensaje > 0:
        mensajes.extend(dividir_bloques_texto(lineas[:indice_primer_mensaje]))

    mensajes.extend(parsear_formato_whatsapp(lineas[indice_primer_mensaje:], carpeta))
    return mensajes, carpeta


def geocodificar(direccion, barrio=None):
    try:
        if barrio and barrio not in direccion:
            query = f"{direccion}, {barrio}, Rosario, Argentina"
        else:
            query = f"{direccion}, Rosario, Argentina"

        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "limit": 1
        })
        req = urllib.request.Request(url, headers={"User-Agent": "Senda/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read())
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print(f"  No se pudo geocodificar: {e}")
    return None, None


def analizar_texto(texto):
    """Le pide a Claude las ofertas de un mensaje de texto. Devuelve una
    lista (vacía si no es una oferta laboral)."""
    texto = (texto or '').strip()
    if len(texto) < 10:
        return []
    contenido = [{"type": "text", "text": PROMPT_TEXTO.format(mensaje=texto.replace('"', "'"))}]

    try:
        respuesta = cliente.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{"role": "user", "content": contenido}]
        )
        texto_resp = respuesta.content[0].text.strip()
        texto_resp = texto_resp.replace("```json", "").replace("```", "").strip()

        if texto_resp.lower() == 'null' or not texto_resp:
            return []

        resultado = json.loads(texto_resp)

        if isinstance(resultado, dict):
            return [resultado] if resultado.get('puesto') else []
        elif isinstance(resultado, list):
            return [o for o in resultado if o and o.get('puesto')]
        return []

    except json.JSONDecodeError:
        print(f"  JSON invalido recibido")
        return []
    except Exception as e:
        print(f"  Error en API: {e}")
        return []


def analizar_mensaje(mensaje):
    if mensaje.get('imagen') and os.path.exists(mensaje['imagen']):
        ext = os.path.splitext(mensaje['imagen'])[1].lower()
        media_type = MEDIA_TYPES.get(ext, 'image/jpeg')

        with open(mensaje['imagen'], 'rb') as f:
            imagen_b64 = base64.standard_b64encode(f.read()).decode('utf-8')

        return analizar_imagen_flyer(imagen_b64, media_type)

    return analizar_texto(mensaje.get('texto', ''))


def subir_imagen(ruta_imagen):
    try:
        nombre = os.path.basename(ruta_imagen)
        ext = os.path.splitext(nombre)[1].lower()
        media_type = MEDIA_TYPES.get(ext, 'image/jpeg')

        with open(ruta_imagen, 'rb') as f:
            supabase.storage.from_('Flyers').upload(
                path=nombre,
                file=f,
                file_options={"content-type": media_type, "upsert": "true"}
            )

        url = supabase.storage.from_('Flyers').get_public_url(nombre)
        return url
    except Exception as e:
        print(f"  No se pudo subir la imagen: {e}")
        return None


GUARDADA, DUPLICADA, ERROR = 'guardada', 'duplicada', 'error'


def _es_duplicado(error):
    texto = str(error)
    return 'unique_oferta' in texto or 'duplicate key value' in texto or '23505' in texto


# Días hacia atrás en los que una oferta con el mismo puesto y el mismo email
# se considera la misma, venga del canal que venga (importación del chat,
# Green API, tablet). Los índices únicos sólo frenan duplicados con teléfono
# o con el mismo flyer/texto, y el mismo aviso llega por varios canales.
DIAS_DUPLICADO = 30


def _ya_publicada(sb, oferta):
    """True si ya hay una oferta con el mismo puesto y el mismo email de
    contacto publicada en los últimos DIAS_DUPLICADO días."""
    puesto = (oferta.get('puesto') or '').strip()
    email = (oferta.get('contacto_email') or '').strip().lower()
    if not puesto or not email or oferta.get('contacto_telefono'):
        return False
    try:
        filas = (sb.table('empleos').select('id, contacto_email, created_at')
                 .eq('puesto', puesto).limit(500).execute().data) or []
    except Exception as e:
        print(f"  [duplicados] no se pudo chequear: {type(e).__name__}")
        return False
    limite = datetime.now(timezone.utc) - timedelta(days=DIAS_DUPLICADO)
    for fila in filas:
        if (fila.get('contacto_email') or '').strip().lower() != email:
            continue
        creada = fila.get('created_at')
        if creada:
            try:
                if datetime.fromisoformat(str(creada).replace('Z', '+00:00')) < limite:
                    continue
            except ValueError:
                pass
        return True
    return False


def guardar_en_supabase(oferta, imagen_url=None, mensaje_original=None, sb=None, fecha=None):
    """Inserta la oferta en `empleos`. Devuelve GUARDADA, DUPLICADA (la
    frenó un índice único: ya estaba publicada) o ERROR. `fecha` es cuándo se
    publicó el aviso en el grupo; sin ella se usa el momento de la carga."""
    sb = sb or supabase
    if _ya_publicada(sb, oferta):
        print(f"  Ya existe (mismo puesto y email): {oferta.get('puesto')}")
        return DUPLICADA
    payload = {
        "puesto":            oferta.get('puesto'),
        "rubro":             oferta.get('rubro') or 'Otros',
        "fecha_publicacion": (fecha or datetime.now(timezone.utc)).isoformat(),
        "barrio":            oferta.get('barrio'),
        "paga":              oferta.get('paga') or 'No especificada',
        "descripcion":       oferta.get('descripcion'),
        "fuente":            "parser",
        "empleador_id":      None,
        "contacto_telefono": oferta.get('contacto_telefono'),
        "contacto_email":    oferta.get('contacto_email'),
        "imagen_url":        imagen_url,
        "mensaje_original":  mensaje_original,
        "jornada":               oferta.get('jornada'),
        "experiencia_requerida": oferta.get('experiencia_requerida'),
    }

    latitud = oferta.get('latitud')
    longitud = oferta.get('longitud')
    if latitud is not None and longitud is not None:
        payload['latitud'] = latitud
        payload['longitud'] = longitud

    def _insertar(datos):
        resultado = sb.table('empleos').insert(datos).execute()
        try:
            notificar_nuevo_empleo(sb, resultado.data[0])
        except Exception as e:
            print(f"  [push] fallo no bloqueante: {e}")
        return GUARDADA

    try:
        return _insertar(payload)
    except Exception as e:
        if _es_duplicado(e):
            print(f"  Ya existe: {oferta.get('puesto')}")
            return DUPLICADA
        # Si la tabla aun no tiene columnas de coordenadas, reintenta sin ellas.
        if 'latitud' not in payload:
            print(f"  Error Supabase: {e}")
            return ERROR
        print(f"  Error al guardar con coords: {e}")
        payload.pop('latitud', None)
        payload.pop('longitud', None)
        try:
            return _insertar(payload)
        except Exception as e2:
            if _es_duplicado(e2):
                print(f"  Ya existe: {oferta.get('puesto')}")
                return DUPLICADA
            print(f"  Error Supabase: {e2}")
            return ERROR


def completar_ubicacion(oferta):
    """Limpia barrio/dirección de lo que devolvió Claude y agrega
    latitud/longitud si se pueden geocodificar. Modifica `oferta`."""
    direccion_raw = (oferta.get('direccion') or '').strip()
    barrio_raw = (oferta.get('barrio') or '').strip()

    # Fallback: si Claude puso la dirección en barrio (tiene número de calle)
    if not direccion_raw and re.search(r'\b\d+\s*(bis|ter)?\b', barrio_raw):
        palabras_zona = {'zona', 'norte', 'sur', 'este', 'oeste', 'centro', 'gran', 'piso', 'local'}
        if not any(p in barrio_raw.lower() for p in palabras_zona):
            direccion_raw = barrio_raw

    direccion_exacta = direccion_raw if any(c.isdigit() for c in direccion_raw) else ''

    if barrio_raw.lower() in BARRIOS_GENERICOS:
        oferta['barrio'] = None

    if not oferta.get('barrio') and direccion_exacta:
        oferta['barrio'] = direccion_exacta

    print(f"  Oferta: {oferta.get('puesto')} - {oferta.get('barrio')}")

    barrio = (oferta.get('barrio') or '').strip()
    if not direccion_exacta:
        # Sólo la zona: se ubica con la lista de zonas.py. Preguntarle a
        # Nominatim por "<zona>, Rosario" mandaba las localidades de afuera
        # a la calle homónima de Rosario.
        from zonas import ubicar_zona
        punto = ubicar_zona(barrio)
        if punto:
            oferta['latitud'], oferta['longitud'] = punto
            print(f"  Coordenadas (zona): {punto[0]:.5f}, {punto[1]:.5f}")
        return oferta
    direccion_geo = direccion_exacta
    if direccion_geo:
        latitud, longitud = geocodificar(direccion_geo, barrio if direccion_exacta else None)
        if latitud is not None and longitud is not None:
            oferta['latitud'] = latitud
            oferta['longitud'] = longitud
            tipo_geo = 'exacta' if direccion_exacta else 'zona'
            print(f"  Coordenadas ({tipo_geo}): {latitud:.6f}, {longitud:.6f}")
    return oferta


def obtener_archivos_chat(base_dir):
    candidatos = []

    for nombre in os.listdir(base_dir):
        ruta = os.path.join(base_dir, nombre)
        if os.path.isfile(ruta) and nombre.lower() in {'_chat.txt', 'chat.txt'}:
            candidatos.append(ruta)
            continue

        if not os.path.isdir(ruta):
            continue

        chat_path = os.path.join(ruta, '_chat.txt')
        if os.path.exists(chat_path):
            candidatos.append(chat_path)

    return sorted(candidatos, key=os.path.getmtime, reverse=True)


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARCHIVOS_CHAT = obtener_archivos_chat(BASE_DIR)
CARPETA_DEFAULT = ARCHIVOS_CHAT[0] if ARCHIVOS_CHAT else ''

def resolver_ruta_chat(ruta):
    ruta = ruta.strip().strip('"').strip("'")

    if not os.path.exists(ruta):
        return None, None

    # Carpeta → buscar _chat.txt adentro
    if os.path.isdir(ruta):
        candidato = os.path.join(ruta, '_chat.txt')
        if os.path.exists(candidato):
            return candidato, None
        candidato2 = os.path.join(ruta, 'chat.txt')
        if os.path.exists(candidato2):
            return candidato2, None
        print(f"No encontre _chat.txt dentro de la carpeta: {ruta}")
        return None, None

    # Zip → descomprimir en carpeta temporal y volver a llamar
    if ruta.lower().endswith('.zip'):
        tmp = tempfile.mkdtemp(prefix='senda_chat_')
        try:
            with zipfile.ZipFile(ruta, 'r') as z:
                z.extractall(tmp)
        except zipfile.BadZipFile:
            shutil.rmtree(tmp, ignore_errors=True)
            print(f"El archivo no es un zip válido: {ruta}")
            return None, None

        # Buscar _chat.txt en la carpeta extraída (nivel raíz o una subcarpeta)
        for dirpath, _, filenames in os.walk(tmp):
            for nombre in ('_chat.txt', 'chat.txt'):
                if nombre in filenames:
                    return os.path.join(dirpath, nombre), tmp

        shutil.rmtree(tmp, ignore_errors=True)
        print(f"No encontre _chat.txt dentro del zip: {ruta}")
        return None, None

    # Archivo .txt directo
    return ruta, None


def main():
    prompt = f"Ruta al archivo .txt, carpeta o .zip de WhatsApp [{CARPETA_DEFAULT}]: "
    entrada = input(prompt).strip()
    if not entrada:
        archivo = CARPETA_DEFAULT
        carpeta_tmp = None
    else:
        archivo, carpeta_tmp = resolver_ruta_chat(entrada)
        if not archivo:
            return

    if not archivo:
        print("No encontre ningun export de WhatsApp. Agrega un archivo chat.txt, una carpeta con _chat.txt, o un .zip.")
        return

    if not os.path.exists(archivo):
        print(f"No encontre el archivo: {archivo}")
        return

    mensajes, _ = parsear_mensajes(archivo)
    print(f"\nEncontre {len(mensajes)} mensajes. Analizando...\n")

    if not mensajes:
        print("No se parseo ningun mensaje.")
        return

    encontradas = 0
    guardadas = 0

    for i, mensaje in enumerate(mensajes, 1):
        es_imagen = bool(mensaje.get('imagen'))
        tipo = "Imagen" if es_imagen else "Texto"
        preview = (mensaje.get('texto', '')[:50] or os.path.basename(mensaje.get('imagen', ''))).encode('ascii', errors='replace').decode('ascii')
        print(f"[{i}/{len(mensajes)}] {tipo}: {preview}...")

        ofertas = analizar_mensaje(mensaje)

        if ofertas:
            encontradas += len(ofertas)

            imagen_url = None
            if es_imagen:
                imagen_url = subir_imagen(mensaje['imagen'])
                if imagen_url:
                    print(f"  Imagen subida al storage")

            for oferta in ofertas:
                completar_ubicacion(oferta)
                estado = guardar_en_supabase(
                    oferta,
                    imagen_url=imagen_url,
                    mensaje_original=mensaje.get('texto') if not es_imagen else None,
                    fecha=mensaje.get('fecha'),
                )
                if estado == GUARDADA:
                    guardadas += 1
                    print(f"  Guardada en Senda")

    print(f"\nListo. {encontradas} ofertas detectadas, {guardadas} guardadas en Senda.")

    if carpeta_tmp:
        shutil.rmtree(carpeta_tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
