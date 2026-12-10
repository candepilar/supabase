# -*- coding: utf-8 -*-
"""
Recupera jornada y experiencia_requerida de empleos existentes usando keywords
sobre mensaje_original. Sin llamadas a la API de Claude.
Solo actualiza campos que están en NULL.
"""
import os
import re
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

KEYWORDS_FULLTIME = [
    r'\bfull[\s-]?time\b',
    r'\btiempo completo\b',
    r'\bjornada completa\b',
    r'\b8 horas\b',
    r'\bhorario completo\b',
]

KEYWORDS_PARTTIME = [
    r'\bpart[\s-]?time\b',
    r'\bmedio tiempo\b',
    r'\bjornada parcial\b',
    r'\bmedia jornada\b',
]

KEYWORDS_SIN_EXP = [
    r'\bsin experiencia\b',
    r'\bno excluyente\b',
    r'\bno es necesari[ao] experiencia\b',
    r'\bno requiere experiencia\b',
    r'\bno se requiere experiencia\b',
    r'\bexperiencia no requerida\b',
    r'\bpara aprender\b',
    r'\bprimer empleo\b',
]

KEYWORDS_CON_EXP = [
    r'\bcon experiencia\b',
    r'\bexperiencia requerida\b',
    r'\bexperiencia comprobable\b',
    r'\bexperiencia en el rubro\b',
    r'\bse requiere experiencia\b',
    r'\bexperiencia mínima\b',
    r'\baños de experiencia\b',
    r'\bexperiencia previa\b',
]


def detectar(texto, keywords):
    texto = texto.lower()
    return any(re.search(k, texto) for k in keywords)


def main():
    print("Cargando empleos con mensaje_original...")
    res = supabase.table("empleos").select(
        "id, puesto, jornada, experiencia_requerida, mensaje_original"
    ).not_.is_("mensaje_original", "null").execute()

    pendientes = [
        e for e in res.data
        if e.get("jornada") is None or e.get("experiencia_requerida") is None
    ]

    print(f"{len(pendientes)} empleos con campos faltantes.\n")

    stats = {"actualizados": 0, "sin_datos": 0}

    for empleo in pendientes:
        texto = empleo["mensaje_original"]
        update = {}

        if empleo.get("jornada") is None:
            if detectar(texto, KEYWORDS_FULLTIME):
                update["jornada"] = "full-time"
            elif detectar(texto, KEYWORDS_PARTTIME):
                update["jornada"] = "part-time"

        if empleo.get("experiencia_requerida") is None:
            if detectar(texto, KEYWORDS_SIN_EXP):
                update["experiencia_requerida"] = "sin experiencia"
            elif detectar(texto, KEYWORDS_CON_EXP):
                update["experiencia_requerida"] = "con experiencia"

        if update:
            supabase.table("empleos").update(update).eq("id", empleo["id"]).execute()
            campos = ", ".join(f"{k}: {v}" for k, v in update.items())
            print(f"  {empleo['puesto'][:40]} -> {campos}")
            stats["actualizados"] += 1
        else:
            stats["sin_datos"] += 1

    print(f"\n--- Resultado ---")
    print(f"Actualizados: {stats['actualizados']}")
    print(f"Sin datos detectables: {stats['sin_datos']}")


if __name__ == "__main__":
    main()
