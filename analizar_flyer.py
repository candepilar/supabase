# -*- coding: utf-8 -*-
"""Lectura de flyers de ofertas laborales con Claude (visión). Lo usan tanto
el parser de WhatsApp (parser_whatsapp.py) como el endpoint de subida de
flyer desde el formulario de publicar (main.py), para no mantener el mismo
prompt duplicado en dos lugares."""
import json
import os
import unicodedata
from dotenv import load_dotenv
import anthropic

load_dotenv()

_cliente = None

MEDIA_TYPES = {
    '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp',
}

PROMPT_IMAGEN = """Analizá esta imagen de un flyer o anuncio de oferta laboral de Rosario, Argentina.

SOLO es una oferta laboral si:
- Alguien busca empleados o trabajadores para un puesto concreto
- Hay una posición disponible para cubrir

NO es una oferta laboral si es:
- Un curso, taller, capacitación o formación
- Una búsqueda de empleo (alguien que busca trabajo para sí mismo)
- Un servicio o producto a la venta
- Una noticia, anuncio o información general
- Una convocatoria a voluntarios

Si ES un flyer o anuncio de oferta laboral, devolvé SOLO un array JSON (sin explicaciones, sin markdown, sin backticks).
Si hay múltiples puestos en el flyer, devolvé un objeto por cada puesto.
Ejemplo con un puesto: [{...}]
Ejemplo con varios: [{...}, {...}, {...}]

Cada objeto debe tener:
[
  {
    "puesto": "nombre del puesto",
    "rubro": "uno de: Gastronomía, Ventas, Construcción, Diseño, Tecnología, Administración, Limpieza, Cuidados, Transporte, Marketing, Servicios, Industria, Producción, Agro, Salud, Técnico, Seguridad, Otros. Usar Ventas para: vendedores, atención al público, cajeros, repositores, asesores comerciales. Usar Producción para: responsable de producción, supervisor de fábrica, operario, encargado de planta, jefe de línea. Usar Industria para: ingenieros, técnicos especializados, profesionales de ciencias aplicadas. Usar Construcción para: albañiles, electricistas, plomeros, carpinteros, pintores. Usar Agro para: agronomía, campo, ganadería, agricultura, agroexportación. Usar Salud para: médicos, enfermeros, farmacéuticos, kinesiólogos, nutricionistas, coordinadores de salud. Usar Técnico para: técnicos en celulares, informática, ascensores, mecánica, control de plagas, equipamiento. Usar Seguridad para: vigiladores, porteros, personal de seguridad, guardias.",
    "barrio": "nombre del barrio o zona (ej: 'Centro', 'Fisherton', 'Zona Norte'). Solo el nombre sin número de calle. Si hay calle y número, ponelo en `direccion`. null si no se menciona",
    "direccion": "calle real y número de calle (ej: 'Mitre 1198', 'San Martín 450', 'Barra 709 bis'). Si el texto tiene calle + número aunque parezca un barrio, ponerlo acá. NO poner nombres de locales o empresas aunque tengan número. null si no hay dirección real.",
    "paga": "monto o condición de pago, null si no se menciona",
    "descripcion": "descripción breve en una oración",
    "contacto_telefono": "número de teléfono, null si no hay",
    "contacto_email": "email tal cual está escrito en la imagen, letra por letra — NO lo adaptes para que coincida con la ortografía de un nombre propio que aparezca en otra parte del flyer (ej: si el logo dice 'Matías' pero el email dice 'matiascarino@...', va sin tilde, como está escrito el email). null si no hay",
    "jornada": "una de: full-time, part-time, null. SOLO completar si el aviso lo dice con estas palabras exactas o equivalentes claras ('tiempo completo', 'medio tiempo', 'turno mañana/tarde/noche' NO cuenta). Si no lo dice, null.",
    "experiencia_requerida": "sin experiencia" si el aviso dice explícitamente que no se requiere experiencia (frases como 'sin experiencia', 'no excluyente', 'no es necesaria experiencia'), "con experiencia" si la pide, null si no se menciona
  }
]

Si NO es una oferta laboral, devolvé exactamente: null
"""


def _normalizar_email(email):
    """Saca tildes/ñ de un email extraído por el modelo. Un dominio real
    prácticamente nunca los tiene (no son válidos sin punycode) — cuando
    aparecen es porque el modelo "corrigió" el email leído para que
    coincida con la ortografía de un nombre propio visible en otra parte
    del flyer, en vez de transcribir el texto tal cual estaba escrito
    (medido: 'psmatiascarino.com' salió como 'psmatíascarino.com' por el
    nombre 'Matías' en el logo)."""
    if not email:
        return email
    sin_tildes = unicodedata.normalize('NFD', email)
    sin_tildes = ''.join(c for c in sin_tildes if unicodedata.category(c) != 'Mn')
    return sin_tildes


def _cargar_cliente():
    global _cliente
    if _cliente is None:
        _cliente = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    return _cliente


def analizar_imagen_flyer(imagen_b64, media_type):
    """Le pide a Claude que lea un flyer y devuelva los campos estructurados
    de la(s) oferta(s) que encuentre. Devuelve una lista (puede ser vacía si
    no detecta ninguna oferta laboral real)."""
    cliente = _cargar_cliente()
    contenido = [
        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": imagen_b64}},
        {"type": "text", "text": PROMPT_IMAGEN},
    ]

    try:
        respuesta = cliente.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=400,
            messages=[{"role": "user", "content": contenido}],
        )
        texto_resp = respuesta.content[0].text.strip()
        texto_resp = texto_resp.replace("```json", "").replace("```", "").strip()

        if texto_resp.lower() == 'null' or not texto_resp:
            return []

        resultado = json.loads(texto_resp)
        if isinstance(resultado, dict):
            ofertas = [resultado] if resultado.get('puesto') else []
        elif isinstance(resultado, list):
            ofertas = [o for o in resultado if o and o.get('puesto')]
        else:
            ofertas = []

        for oferta in ofertas:
            oferta['contacto_email'] = _normalizar_email(oferta.get('contacto_email'))
        return ofertas
    except json.JSONDecodeError:
        return []
    except Exception as e:
        print(f"  Error analizando flyer: {e}")
        return []


def subir_imagen_bytes(supabase, contenido_bytes, nombre, media_type):
    """Sube el flyer (ya en bytes, no un path de archivo) al mismo bucket
    que usa el parser de WhatsApp, para que se vea igual en la oferta."""
    try:
        supabase.storage.from_('Flyers').upload(
            path=nombre,
            file=contenido_bytes,
            file_options={"content-type": media_type, "upsert": "true"},
        )
        return supabase.storage.from_('Flyers').get_public_url(nombre)
    except Exception as e:
        print(f"  No se pudo subir el flyer: {e}")
        return None
