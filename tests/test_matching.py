# -*- coding: utf-8 -*-
import numpy as np
import pytest

import matching


# ── _hash_texto ──────────────────────────────────────────────────────

def test_hash_texto_es_determinista():
    assert matching._hash_texto("Cocinero Gastronomía") == matching._hash_texto("Cocinero Gastronomía")


def test_hash_texto_distingue_textos_distintos():
    assert matching._hash_texto("Cocinero") != matching._hash_texto("Cocinera")


# ── _palabras_clave ──────────────────────────────────────────────────

def test_palabras_clave_ignora_relleno_y_normaliza_tildes():
    palabras = matching._palabras_clave("Busco trabajo de Albañil full time con experiencia")
    assert palabras == {"albanil"}


def test_palabras_clave_descarta_palabras_cortas():
    palabras = matching._palabras_clave("soy de acá y busco")
    assert palabras == set()


def test_palabras_clave_texto_vacio():
    assert matching._palabras_clave(None) == set()
    assert matching._palabras_clave("") == set()


# ── _filtrar_duplicados ──────────────────────────────────────────────

def test_filtrar_duplicados_descarta_avisos_casi_identicos():
    embeddings = np.array([
        [1.0, 0.0],
        [0.999, 0.045],  # casi idéntico al primero -> por encima de UMBRAL_DUPLICADO
        [0.0, 1.0],       # bien distinto -> se mantiene
    ])
    candidatos = [
        (0, {"id": 1}, 0.9),
        (1, {"id": 2}, 0.8),
        (2, {"id": 3}, 0.7),
    ]
    seleccionados = matching._filtrar_duplicados(candidatos, embeddings, top=5)
    ids = [c[1]["id"] for c in seleccionados]
    assert ids == [1, 3]


def test_filtrar_duplicados_respeta_el_top():
    embeddings = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0]])
    candidatos = [(i, {"id": i}, 1.0) for i in range(3)]
    seleccionados = matching._filtrar_duplicados(candidatos, embeddings, top=2)
    assert len(seleccionados) == 2


# ── _obtener_embeddings: regresión del bug de upsert parcial ─────────
# (encontrado en producción: guardar embedding_completo pisaba con NULL
# el embedding_corto ya calculado, porque el upsert no traía la fila
# completa existente antes de mergear)

def test_obtener_embeddings_no_pisa_la_otra_representacion_al_guardar(fake_sb, fake_encoder):
    empleos = [
        {"id": 1, "puesto": "Cocinero", "rubro": "Gastronomía", "descripcion": "cocina caliente"},
        {"id": 2, "puesto": "Albañil", "rubro": "Construcción", "descripcion": "obra en general"},
    ]

    matching._obtener_embeddings(
        fake_sb, empleos, matching._texto_empleo_corto, 'texto_corto_hash', 'embedding_corto'
    )
    matching._obtener_embeddings(
        fake_sb, empleos, matching._texto_empleo_completo, 'texto_completo_hash', 'embedding_completo'
    )

    filas = fake_sb.table('empleo_embeddings').select('*').execute().data
    assert len(filas) == 2
    for fila in filas:
        assert fila['embedding_corto'] is not None
        assert fila['texto_corto_hash'] is not None
        assert fila['embedding_completo'] is not None
        assert fila['texto_completo_hash'] is not None


def test_obtener_embeddings_no_recalcula_si_el_texto_no_cambio(fake_sb, fake_encoder, monkeypatch):
    empleos = [{"id": 1, "puesto": "Cocinero", "rubro": "Gastronomía"}]

    llamadas = {"n": 0}
    original = matching._codificar

    def contar_llamadas(modelo, textos):
        llamadas["n"] += 1
        return original(modelo, textos)

    monkeypatch.setattr(matching, '_codificar', contar_llamadas)

    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_corto, 'texto_corto_hash', 'embedding_corto')
    assert llamadas["n"] == 1

    # segunda vez, mismo texto -> no debería volver a llamar al modelo
    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_corto, 'texto_corto_hash', 'embedding_corto')
    assert llamadas["n"] == 1


def test_obtener_embeddings_recalcula_si_cambia_el_texto_del_empleo(fake_sb, fake_encoder):
    empleos = [{"id": 1, "puesto": "Cocinero", "rubro": "Gastronomía"}]
    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_corto, 'texto_corto_hash', 'embedding_corto')

    hash_antes = fake_sb.table('empleo_embeddings').select('*').eq('empleo_id', 1).execute().data[0]['texto_corto_hash']

    empleos[0]['puesto'] = 'Cocinero Senior'  # el aviso se edita
    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_corto, 'texto_corto_hash', 'embedding_corto')

    hash_despues = fake_sb.table('empleo_embeddings').select('*').eq('empleo_id', 1).execute().data[0]['texto_corto_hash']
    assert hash_antes != hash_despues


# ── buscar_por_texto: bonus por palabra clave ─────────────────────────
# (el fix de "no anda el matching escribiendo de forma abierta": sin el
# bonus, frases genéricas como "busco trabajo" empataban en similitud a
# avisos sin nada que ver con lo buscado)

def test_buscar_por_texto_prioriza_coincidencia_literal_en_el_puesto(fake_sb, fake_encoder):
    empleos = [
        {"id": 1, "puesto": "Vendedor", "rubro": "Ventas", "activo": True},
        {"id": 2, "puesto": "Cajero", "rubro": "Ventas", "activo": True},
    ]
    fake_sb.store['empleos'] = empleos

    texto_busqueda = "busco trabajo de vendedor"
    # similitud "cruda" empatada entre los dos avisos: la única diferencia
    # posible en el resultado tiene que venir del bonus por palabra clave
    fake_encoder["Vendedor Ventas"] = [0.6, 0.8]
    fake_encoder["Cajero Ventas"] = [0.6, -0.8]
    fake_encoder[texto_busqueda] = [1.0, 0.0]

    resultados = matching.buscar_por_texto(fake_sb, texto_busqueda, top=2)

    assert resultados[0]["empleo"]["id"] == 1
    assert "puesto coincide" in resultados[0]["razon"]


def test_buscar_por_texto_sin_coincidencia_de_palabra_usa_solo_similitud(fake_sb, fake_encoder):
    empleos = [
        {"id": 1, "puesto": "Recepcionista", "rubro": "Administración", "activo": True},
        {"id": 2, "puesto": "Cajero", "rubro": "Ventas", "activo": True},
    ]
    fake_sb.store['empleos'] = empleos

    texto_busqueda = "atencion al publico"
    fake_encoder["Recepcionista Administración"] = [0.9, 0.1]
    fake_encoder["Cajero Ventas"] = [0.3, 0.7]
    fake_encoder[texto_busqueda] = [1.0, 0.0]

    resultados = matching.buscar_por_texto(fake_sb, texto_busqueda, top=2)

    assert resultados[0]["empleo"]["id"] == 1
    assert resultados[0]["razon"] == f"coincide con lo que escribiste (similitud {resultados[0]['score']:.2f})" \
        or "puesto coincide" not in resultados[0]["razon"]


def test_buscar_por_texto_vacio_no_llama_al_modelo(fake_sb, fake_encoder):
    assert matching.buscar_por_texto(fake_sb, "   ", top=5) == []


# ── recomendar_para_candidato: bonus por rubro preferido ──────────────

def test_recomendar_da_bonus_por_mismo_rubro_preferido(fake_sb, fake_encoder):
    fake_sb.store['usuarios'] = [
        {"id": 10, "rubro_preferido": "Construcción", "experiencia": "con experiencia"},
    ]
    fake_sb.store['empleos'] = [
        {"id": 1, "puesto": "Albañil", "rubro": "Construcción", "activo": True},
        {"id": 2, "puesto": "Vendedor", "rubro": "Ventas", "activo": True},
    ]
    fake_sb.store['favoritos'] = []
    fake_sb.store['postulaciones'] = []

    texto_candidato = "Busca trabajo en Construcción. candidato con experiencia laboral previa"
    fake_encoder[texto_candidato] = [0.5, 0.866]      # perfil del candidato
    fake_encoder["Albañil Construcción"] = [0.6, 0.8]  # rubro distinto de rubro_preferido en similitud pura, pero coincide en texto
    fake_encoder["Vendedor Ventas"] = [0.6, 0.8]       # misma similitud pura que el de arriba, a propósito

    resultados = matching.recomendar_para_candidato(fake_sb, 10, top=2)

    assert resultados[0]["empleo"]["id"] == 1
    assert "rubro preferido" in resultados[0]["razon"]


def test_recomendar_usuario_inexistente_devuelve_lista_vacia(fake_sb, fake_encoder):
    fake_sb.store['usuarios'] = []
    assert matching.recomendar_para_candidato(fake_sb, 999) == []


def test_aviso_nuevo_pedido_primero_en_version_completa_se_guarda_sin_la_corta(fake_sb, fake_encoder):
    """Regresión: un aviso sin fila previa, calculado primero en su versión
    completa, se guarda sin la corta (antes el NOT NULL lo rechazaba) y la
    corta se completa después sin pisar la completa."""
    empleos = [{'id': 7, 'puesto': 'Mozo', 'rubro': 'Gastronomía', 'descripcion': 'Turno noche'}]
    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_completo,
                                 'texto_completo_hash', 'embedding_completo')
    fila, = fake_sb.table('empleo_embeddings').select('*').execute().data
    assert fila.get('embedding_corto') is None and fila['embedding_completo'] is not None

    matching._obtener_embeddings(fake_sb, empleos, matching._texto_empleo_corto,
                                 'texto_corto_hash', 'embedding_corto')
    fila, = fake_sb.table('empleo_embeddings').select('*').execute().data
    assert fila['embedding_corto'] is not None and fila['embedding_completo'] is not None
