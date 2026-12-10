# -*- coding: utf-8 -*-
"""Compara el recomendador semántico contra una base trivial (sin IA):
   "los N empleos más recientes de mi rubro". Si el modelo no le gana a
   esto, la complejidad de embeddings no se justifica.

   No medimos precision@k contra clicks/postulaciones reales porque casi
   no hay datos de uso todavía (cold start) — ver hallazgo en el chat."""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from dotenv import load_dotenv
import os
from supabase import create_client
from matching import recomendar_para_candidato

load_dotenv()
sb = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

CANDIDATOS_MUESTRA = [31, 33, 40, 27, 45]  # distintos rubros y niveles de experiencia


def baseline_mas_reciente(rubro, top=5):
    empleos = sb.table('empleos').select('*') \
        .eq('activo', True).eq('rubro', rubro) \
        .order('fecha_publicacion', desc=True).limit(top).execute().data
    return empleos


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if (a | b) else 0.0


for uid in CANDIDATOS_MUESTRA:
    usuario = sb.table('usuarios').select('*').eq('id', uid).limit(1).execute().data
    if not usuario:
        continue
    usuario = usuario[0]
    rubro = usuario.get('rubro_preferido')
    if not rubro:
        continue

    modelo_resultados = recomendar_para_candidato(sb, uid, top=5)
    modelo_ids = [r['empleo']['id'] for r in modelo_resultados]

    base_resultados = baseline_mas_reciente(rubro, top=5)
    base_ids = [e['id'] for e in base_resultados]

    overlap = jaccard(modelo_ids, base_ids)

    print(f"\n=== {usuario['nombre']} (rubro: {rubro}, exp: {usuario.get('experiencia')}) ===")
    print(f"Superposición modelo vs. 'más reciente' (Jaccard): {overlap:.2f}")
    print("Modelo semántico:")
    for r in modelo_resultados:
        print(f"  [{r['score']:.3f}] {r['empleo']['puesto']}")
    print("Baseline (más reciente del rubro):")
    for e in base_resultados:
        print(f"  [{e['fecha_publicacion'][:10]}] {e['puesto']}")
