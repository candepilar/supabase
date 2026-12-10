# -*- coding: utf-8 -*-
import hashlib
import math

import numpy as np
import pytest

from tests.fake_supabase import FakeSupabase


@pytest.fixture
def fake_sb():
    return FakeSupabase()


@pytest.fixture(autouse=True)
def _limpiar_cache_de_matching():
    """matching._cache_empleos es un dict global al módulo: sin este reset
    entre tests, el embedding calculado en un test (con su propio
    fake_encoder) puede quedar cacheado y filtrarse a otro test que use los
    mismos ids de empleo con datos distintos."""
    import matching
    matching._cache_empleos.update({"ids": None, "empleos": None, "corto": None, "completo": None})
    yield
    matching._cache_empleos.update({"ids": None, "empleos": None, "corto": None, "completo": None})


def _vector_por_hash(texto, dim=2):
    """Vector unitario determinístico a partir del texto (mismo texto ->
    mismo vector siempre, sin usar el modelo real). Sirve de default para
    cualquier texto que un test no controle explícitamente."""
    angulo = (int(hashlib.md5(texto.encode()).hexdigest(), 16) % 360) * math.pi / 180
    return [math.cos(angulo), math.sin(angulo)] + [0.0] * (dim - 2)


@pytest.fixture
def fake_encoder(monkeypatch):
    """Reemplaza matching._cargar_modelo/_codificar por una versión sin
    modelo real: determinística por texto, con la opción de fijar vectores
    exactos para textos puntuales (mapa) cuando un test necesita controlar
    a mano la similitud coseno resultante."""
    import matching

    mapa = {}

    def fake_cargar_modelo():
        return object()

    def fake_codificar(_modelo, textos):
        vectores = np.array([mapa.get(t, _vector_por_hash(t)) for t in textos], dtype=float)
        normas = np.linalg.norm(vectores, axis=1, keepdims=True)
        normas[normas == 0] = 1
        return vectores / normas

    monkeypatch.setattr(matching, '_cargar_modelo', fake_cargar_modelo)
    monkeypatch.setattr(matching, '_codificar', fake_codificar)
    return mapa
