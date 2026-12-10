# -*- coding: utf-8 -*-
"""Corrida única: precalcula embeddings (corto y completo) de todos los
empleos activos y los persiste en empleo_embeddings, para que el próximo
arranque en frío del backend no tenga que calcularlos con el modelo."""
import os
from dotenv import load_dotenv
from supabase import create_client

from matching import _embeddings_corto, _embeddings_completo

load_dotenv()
sb = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

empleos, _ = _embeddings_corto(sb)
print(f"embedding_corto: {len(empleos)} empleos calculados/persistidos")

empleos, _ = _embeddings_completo(sb)
print(f"embedding_completo: {len(empleos)} empleos calculados/persistidos")
