# -*- coding: utf-8 -*-
"""
Re-analiza con Claude las imágenes de empleos que tienen jornada o
experiencia_requerida en NULL. Solo toca campos que están vacíos.
"""
import os
import base64
import json
import urllib.request
from dotenv import load_dotenv
from supabase import create_client
import anthropic

load_dotenv()
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
cliente = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

PROMPT = """Analizá esta imagen de un grupo de WhatsApp de trabajo de Rosario, Argentina.

Si ES un flyer o anuncio de oferta laboral, devolvé SOLO un objeto JSON (sin explicaciones, sin markdown, sin backticks) con estos campos:
{
  "jornada": "una de: full-time, part-time, null. SOLO si el aviso lo dice con estas palabras exactas o equivalentes claras ('tiempo completo', 'medio tiempo'). Si no lo dice, null.",
  "experiencia_requerida": "\"sin experiencia\" si dice explícitamente que no se requiere (frases como 'sin experiencia', 'no excluyente'), \"con experiencia\" si la pide, null si no se menciona"
}

Si NO es una oferta laboral, devolvé exactamente: null
"""


def descargar_imagen_b64(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Senda/1.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
            return base64.standard_b64encode(data).decode('utf-8')
    except Exception as e:
        print(f"    No se pudo descargar imagen: {e}")
        return None


def detectar_media_type(url):
    url_lower = url.lower().split('?')[0]
    if url_lower.endswith('.png'):
        return 'image/png'
    if url_lower.endswith('.webp'):
        return 'image/webp'
    return 'image/jpeg'


def analizar_imagen(imagen_url):
    imagen_b64 = descargar_imagen_b64(imagen_url)
    if not imagen_b64:
        return None

    media_type = detectar_media_type(imagen_url)

    try:
        respuesta = cliente.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=150,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": imagen_b64}},
                    {"type": "text", "text": PROMPT}
                ]
            }]
        )
        texto = respuesta.content[0].text.strip().replace("```json", "").replace("```", "").strip()
        if texto.lower() == 'null' or not texto:
            return None
        return json.loads(texto)
    except (json.JSONDecodeError, Exception) as e:
        print(f"    Error API/JSON: {e}")
        return None


def main():
    print("Cargando empleos de imagen con campos faltantes...")
    res = supabase.table("empleos").select(
        "id, puesto, jornada, experiencia_requerida, imagen_url"
    ).is_("mensaje_original", "null").not_.is_("imagen_url", "null").execute()

    pendientes = [
        e for e in res.data
        if e.get("jornada") is None or e.get("experiencia_requerida") is None
    ]

    print(f"{len(pendientes)} empleos de imagen con campos faltantes.\n")

    stats = {"actualizados": 0, "sin_datos": 0, "error": 0}

    for i, empleo in enumerate(pendientes, 1):
        print(f"[{i}/{len(pendientes)}] {empleo['puesto'][:45]}")

        parsed = analizar_imagen(empleo["imagen_url"])
        if not parsed:
            print("    -> No detectado o error")
            stats["error"] += 1
            continue

        update = {}
        if empleo.get("jornada") is None and parsed.get("jornada"):
            update["jornada"] = parsed["jornada"]
        if empleo.get("experiencia_requerida") is None and parsed.get("experiencia_requerida"):
            update["experiencia_requerida"] = parsed["experiencia_requerida"]

        if update:
            supabase.table("empleos").update(update).eq("id", empleo["id"]).execute()
            campos = ", ".join(f"{k}: {v}" for k, v in update.items())
            print(f"    -> {campos}")
            stats["actualizados"] += 1
        else:
            print("    -> Sin datos nuevos en la imagen")
            stats["sin_datos"] += 1

    print(f"\n--- Resultado ---")
    print(f"Actualizados: {stats['actualizados']}")
    print(f"Sin datos nuevos: {stats['sin_datos']}")
    print(f"Errores: {stats['error']}")


if __name__ == "__main__":
    main()
