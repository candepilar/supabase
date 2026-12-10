# -*- coding: utf-8 -*-
import gc
import hashlib
import os
import re
import unicodedata
import numpy as np
from dotenv import load_dotenv
from fastembed import TextEmbedding

load_dotenv()

_modelo = None
_cache_empleos = {"ids": None, "empleos": None, "corto": None, "completo": None}

# El campo `experiencia` de un candidato no es texto libre: son estos tres
# valores fijos que carga el onboarding. Los transformamos en una frase para
# que el modelo de embeddings tenga algo más que una palabra suelta.
NIVEL_EXPERIENCIA = {
    "con experiencia": "candidato con experiencia laboral previa",
    "poca experiencia": "candidato con poca experiencia laboral",
    "sin experiencia": "candidato sin experiencia laboral, busca su primer empleo",
}

BONUS_MISMO_RUBRO = 0.25
BONUS_PALABRA_CLAVE = 0.12  # por cada palabra del texto que aparece literal en el puesto del aviso
MAX_PALABRAS_CLAVE = 2  # tope de palabras que suman bonus, para no dejar que una búsqueda larga se vaya de escala
# Palabras frecuentes en cómo la gente describe que busca trabajo, no en qué
# trabajo busca. Sin este filtro "busco trabajo full time con experiencia"
# le da bonus a cualquier aviso que también diga "full time", ahogando la
# palabra que sí importa (el oficio/rubro).
PALABRAS_VACIAS_BUSQUEDA = {
    'busco', 'buscando', 'busca', 'trabajo', 'trabajar', 'empleo', 'puesto',
    'changa', 'changas', 'full', 'time', 'medio', 'tiempo', 'completo',
    'parcial', 'jornada', 'con', 'sin', 'para', 'del', 'los', 'las', 'una',
    'uno', 'algo', 'alguna', 'algun', 'alguno', 'mucho', 'mucha', 'muy',
    'soy', 'tengo', 'experiencia', 'rubro', 'oficio', 'disponibilidad',
    'inmediata', 'cualquier', 'previa', 'laboral',
}
UMBRAL_DUPLICADO = 0.93  # empleos con similitud por encima de esto se tratan como el mismo aviso
UMBRAL_PERFIL_RICO = 60  # caracteres: bio/CV corto no cuenta como "perfil rico"
MAX_CHARS_PERFIL = 3000  # cap para no mandar un CV entero al modelo en cada request
PESO_COMPORTAMIENTO = 0.4  # cuánto pesa lo que el candidato le dio me gusta/postuló frente a su perfil declarado
TABLA_EMBEDDINGS = 'empleo_embeddings'  # cache persistente: evita recalcular con el modelo en cada arranque en frío (ver _obtener_embeddings)
BATCH_SIZE_ENCODE = 4  # medido localmente (823 empleos activos, sentence-transformers/all-MiniLM-L6-v2):
                        # el pico de RAM del proceso escala con este número, no con la cantidad total de
                        # empleos (batch=64 -> ~580MB, pasa el límite de 512MB de Render; batch=4 -> ~290MB).
                        # el tiempo de encodear todo, en cambio, no depende del batch_size (~40s en ambos
                        # casos, atado al CPU de la instancia) — así que achicarlo es gratis en latencia.


def _cargar_modelo():
    global _modelo
    if _modelo is None:
        # threads=1: onnxruntime por defecto reserva buffers por hilo: en una
        # instancia de 512MB de RAM el paralelismo no vale la memoria que cuesta.
        _modelo = TextEmbedding('sentence-transformers/all-MiniLM-L6-v2', threads=1)
    return _modelo


def _codificar(modelo, textos):
    """fastembed (ONNX, sin torch) en vez de sentence-transformers: mismo
    modelo exacto, resultados verificados idénticos, pero sin arrastrar
    ~1.5GB de dependencias de PyTorch/CUDA que hacían que el backend se
    quedara sin memoria en el plan free de Render. batch_size chico para
    acotar el pico de memoria al procesar cientos de empleos de una vez."""
    vectores = np.array(list(modelo.embed(textos, batch_size=BATCH_SIZE_ENCODE)))
    normas = np.linalg.norm(vectores, axis=1, keepdims=True)
    normas[normas == 0] = 1
    resultado = vectores / normas
    gc.collect()
    return resultado


def _palabras_clave(texto):
    """Palabras de 4+ letras, sin tildes ni mayúsculas, descartando las que
    describen la búsqueda en sí (ver PALABRAS_VACIAS_BUSQUEDA) en vez del
    oficio/rubro buscado."""
    sin_tildes = unicodedata.normalize('NFD', (texto or '').lower())
    sin_tildes = ''.join(c for c in sin_tildes if unicodedata.category(c) != 'Mn')
    palabras = re.findall(r'[a-z0-9]+', sin_tildes)
    return {p for p in palabras if len(p) >= 4 and p not in PALABRAS_VACIAS_BUSQUEDA}


def _hash_texto(texto):
    return hashlib.sha256(texto.encode('utf-8')).hexdigest()


def _texto_empleo_corto(empleo):
    partes = [empleo.get('puesto') or '', empleo.get('rubro') or '']
    return ' '.join(p for p in partes if p)


def _texto_empleo_completo(empleo):
    partes = [empleo.get('puesto') or '', empleo.get('descripcion') or '', empleo.get('rubro') or '']
    return ' '.join(p for p in partes if p)


def _texto_candidato(usuario):
    """Perfil rico (bio + texto extraído del CV) si existe; si no, la frase
    genérica de rubro + nivel de experiencia. Medimos en la evaluación que
    comparar un perfil genérico contra descripciones largas de empleo sesga
    el ranking hacia avisos cortos por pura forma — por eso la elección de
    qué representación de empleo usar (ver _embeddings_corto/_completo)
    depende de cuál de las dos ramas se use acá."""
    partes_ricas = [usuario.get('bio') or '', usuario.get('cv_texto') or '']
    texto_rico = ' '.join(p for p in partes_ricas if p).strip()
    if texto_rico:
        return texto_rico[:MAX_CHARS_PERFIL]

    rubro = usuario.get('rubro_preferido') or 'cualquier rubro'
    experiencia = NIVEL_EXPERIENCIA.get(usuario.get('experiencia'), '')
    return f"Busca trabajo en {rubro}. {experiencia}".strip()


def _refrescar_empleos_activos(supabase):
    """Trae los empleos activos y, si cambió el conjunto respecto de la
    última vez, invalida los embeddings cacheados (se recalculan al vuelo,
    ver _embeddings_corto/_embeddings_completo)."""
    empleos = supabase.table('empleos').select('*').eq('activo', True).execute().data
    ids_actuales = tuple(e['id'] for e in empleos)

    if _cache_empleos['ids'] != ids_actuales:
        _cache_empleos['empleos'] = empleos
        _cache_empleos['ids'] = ids_actuales
        _cache_empleos['corto'] = None
        _cache_empleos['completo'] = None

    return _cache_empleos['empleos']


def _obtener_embeddings(supabase, empleos, fn_texto, campo_hash, campo_vector):
    """Resuelve los embeddings de `empleos` usando la tabla TABLA_EMBEDDINGS
    como cache persistente entre reinicios del proceso: en un arranque en
    frío (proceso recién levantado en Render), trae los vectores ya
    calculados de la base en una sola consulta en vez de recalcular los 823
    con el modelo — eso es lo que se comía la RAM/CPU y hacía caer la
    instancia. El modelo solo se carga y corre para los avisos nuevos o
    cuyo texto cambió desde el último cálculo (detectado por hash), que en
    el caso común son pocos o ninguno."""
    ids = [e['id'] for e in empleos]
    textos = {e['id']: fn_texto(e) for e in empleos}
    hashes = {eid: _hash_texto(t) for eid, t in textos.items()}

    # select('*') y no solo las columnas que nos interesan: si una fila ya
    # existe (por ej. con embedding_corto de un cálculo previo) y acá solo
    # actualizamos embedding_completo, necesitamos los valores existentes
    # para no pisarlos con NULL al hacer upsert (ver más abajo).
    filas = supabase.table(TABLA_EMBEDDINGS).select('*').in_('empleo_id', ids).execute().data
    filas_por_id = {f['empleo_id']: f for f in filas}

    persistidos = {
        eid: fila[campo_vector]
        for eid, fila in filas_por_id.items()
        if fila.get(campo_vector) is not None and fila.get(campo_hash) == hashes.get(eid)
    }

    faltantes = [eid for eid in ids if eid not in persistidos]
    if faltantes:
        modelo = _cargar_modelo()
        textos_faltantes = [textos[eid] for eid in faltantes]
        vectores_nuevos = _codificar(modelo, textos_faltantes)

        filas_upsert = []
        for eid, vector in zip(faltantes, vectores_nuevos):
            # partir de la fila existente (si hay) para no perder la otra
            # representación (corto/completo) que ya estuviera calculada
            fila = {k: v for k, v in filas_por_id.get(eid, {}).items() if k != 'updated_at'}
            fila['empleo_id'] = eid
            fila[campo_hash] = hashes[eid]
            fila[campo_vector] = vector.tolist()
            filas_upsert.append(fila)

        for i in range(0, len(filas_upsert), 200):
            supabase.table(TABLA_EMBEDDINGS).upsert(filas_upsert[i:i + 200], on_conflict='empleo_id').execute()

        for eid, vector in zip(faltantes, vectores_nuevos):
            persistidos[eid] = vector.tolist()

    return np.array([persistidos[eid] for eid in ids])


def _embeddings_corto(supabase):
    """Título+rubro de cada empleo activo. Es la representación que usa la
    gran mayoría de los pedidos (perfil declarado corto), así que es la
    única que se calcula en el caso común — la completa se calcula aparte,
    bajo demanda, para no pagar el doble de memoria/tiempo en cada refresco
    del cache cuando casi nunca hace falta."""
    empleos = _refrescar_empleos_activos(supabase)
    if _cache_empleos['corto'] is None:
        _cache_empleos['corto'] = _obtener_embeddings(
            supabase, empleos, _texto_empleo_corto, 'texto_corto_hash', 'embedding_corto')
    return empleos, _cache_empleos['corto']


def _embeddings_completo(supabase):
    """Título+descripción+rubro. Solo se calcula la primera vez que alguien
    con perfil rico (bio, CV, o una búsqueda de texto libre larga) la
    necesita."""
    empleos = _refrescar_empleos_activos(supabase)
    if _cache_empleos['completo'] is None:
        _cache_empleos['completo'] = _obtener_embeddings(
            supabase, empleos, _texto_empleo_completo, 'texto_completo_hash', 'embedding_completo')
    return empleos, _cache_empleos['completo']


def _embeddings_para_perfil(supabase, texto):
    perfil_rico = len(texto) >= UMBRAL_PERFIL_RICO
    if perfil_rico:
        empleos, embeddings_empleos = _embeddings_completo(supabase)
    else:
        empleos, embeddings_empleos = _embeddings_corto(supabase)
    return empleos, embeddings_empleos, perfil_rico


def _vector_comportamiento(supabase, usuario_id, empleos_por_id, embeddings_empleos):
    """Promedio normalizado de los embeddings de los empleos con los que el
    candidato interactuó (me gusta + postulaciones). Solo cuenta empleos que
    siguen activos, porque no cacheamos embeddings de los inactivos — un like
    a una oferta ya cerrada se pierde como señal, una simplificación
    razonable dado el volumen de datos actual. Devuelve None si no hay
    ninguna interacción aprovechable (el caso de hoy: cero favoritos)."""
    favoritos = supabase.table('favoritos').select('empleo_id').eq('usuario_id', usuario_id).execute().data
    postulaciones = supabase.table('postulaciones').select('empleo_id').eq('usuario_id', usuario_id).execute().data
    ids_interes = {f['empleo_id'] for f in favoritos} | {p['empleo_id'] for p in postulaciones}

    indices = [empleos_por_id[eid] for eid in ids_interes if eid in empleos_por_id]
    if not indices:
        return None

    promedio = embeddings_empleos[indices].mean(axis=0)
    norma = np.linalg.norm(promedio)
    return promedio / norma if norma > 0 else None


def _filtrar_duplicados(candidatos, embeddings_empleos, top):
    """candidatos: tuplas (indice, empleo, ...) ya ordenadas por score
    descendente. Descarta las que sean casi idénticas a una ya elegida
    (la misma oferta republicada por otra fuente) — el segundo no le suma
    información nueva."""
    seleccionados = []
    for item in candidatos:
        i = item[0]
        vector = embeddings_empleos[i]
        es_duplicado = any(vector @ embeddings_empleos[j] > UMBRAL_DUPLICADO for j, *_ in seleccionados)
        if es_duplicado:
            continue
        seleccionados.append(item)
        if len(seleccionados) >= top:
            break
    return seleccionados


def buscar_por_texto(supabase, texto, top=8):
    """Como recomendar_para_candidato, pero para una búsqueda puntual con
    texto libre en vez del perfil guardado de un usuario — no se persiste
    en ningún lado, solo se usa para esta consulta.

    Limitación conocida (medida): con textos cortos, frases genéricas tipo
    "full time" o "con experiencia" pueden pesar más que las palabras
    específicas del rubro en el embedding, porque son una fracción grande
    del texto total. Ej: "busco electricista full time" empataba en
    similitud pura con un aviso de fiambrería que también decía "full time"
    y "con experiencia", aunque el rubro no tuviera nada que ver. Mitigado
    con un bonus por coincidencia literal de palabras clave contra el
    puesto (ver BONUS_PALABRA_CLAVE/_palabras_clave) — no reemplaza al
    embedding, solo lo empuja cuando el título dice la palabra exacta que
    escribió el candidato."""
    texto = (texto or '').strip()[:MAX_CHARS_PERFIL]
    if not texto:
        return []

    empleos, embeddings_empleos, _ = _embeddings_para_perfil(supabase, texto)
    if not empleos:
        return []

    modelo = _cargar_modelo()
    vector = _codificar(modelo, [texto])[0]
    similitudes = embeddings_empleos @ vector

    palabras_texto = _palabras_clave(texto)

    candidatos = []
    for i, (empleo, sim) in enumerate(zip(empleos, similitudes)):
        coincidencias = palabras_texto & _palabras_clave(empleo.get('puesto'))
        bonus = min(len(coincidencias), MAX_PALABRAS_CLAVE) * BONUS_PALABRA_CLAVE
        candidatos.append((i, empleo, float(sim) + bonus, float(sim), bool(coincidencias)))

    candidatos.sort(key=lambda c: c[2], reverse=True)

    seleccionados = _filtrar_duplicados(candidatos, embeddings_empleos, top)

    resultados = []
    for _, empleo, score, sim, coincide_puesto in seleccionados:
        if coincide_puesto:
            razon = f"el puesto coincide con lo que escribiste (similitud {sim:.2f})"
        else:
            razon = f"coincide con lo que escribiste (similitud {sim:.2f})"
        resultados.append({"empleo": empleo, "score": round(score, 3), "razon": razon})
    return resultados


def recomendar_para_candidato(supabase, usuario_id, top=5):
    usuario_res = supabase.table('usuarios').select('*').eq('id', usuario_id).limit(1).execute()
    if not usuario_res.data:
        return []
    usuario = usuario_res.data[0]

    texto_candidato = _texto_candidato(usuario)
    empleos, embeddings_empleos, perfil_rico = _embeddings_para_perfil(supabase, texto_candidato)
    if not empleos:
        return []

    empleos_por_id = {e['id']: i for i, e in enumerate(empleos)}
    vector_comportamiento = _vector_comportamiento(supabase, usuario_id, empleos_por_id, embeddings_empleos)

    modelo = _cargar_modelo()
    vector_perfil = _codificar(modelo, [texto_candidato])[0]

    if vector_comportamiento is not None:
        vector_candidato = (1 - PESO_COMPORTAMIENTO) * vector_perfil + PESO_COMPORTAMIENTO * vector_comportamiento
        norma = np.linalg.norm(vector_candidato)
        vector_candidato = vector_candidato / norma if norma > 0 else vector_perfil
    else:
        vector_candidato = vector_perfil

    similitudes = embeddings_empleos @ vector_candidato  # ambos normalizados -> producto punto = coseno

    rubro_candidato = usuario.get('rubro_preferido')
    candidatos = []
    for i, (empleo, sim) in enumerate(zip(empleos, similitudes)):
        mismo_rubro = bool(rubro_candidato) and empleo.get('rubro') == rubro_candidato
        score = float(sim) + (BONUS_MISMO_RUBRO if mismo_rubro else 0.0)
        candidatos.append((i, empleo, score, mismo_rubro, float(sim)))

    candidatos.sort(key=lambda c: c[2], reverse=True)

    seleccionados = _filtrar_duplicados(candidatos, embeddings_empleos, top)

    sufijo_comportamiento = ', ajustado por tu actividad reciente' if vector_comportamiento is not None else ''

    resultados = []
    for _, empleo, score, mismo_rubro, sim in seleccionados:
        if mismo_rubro:
            razon = f"coincide con tu rubro preferido ({empleo.get('rubro')})"
        elif perfil_rico:
            razon = f"tu CV/perfil coincide con este puesto (similitud {sim:.2f})"
        else:
            razon = f"descripción similar a tu perfil (similitud {sim:.2f})"
        razon += sufijo_comportamiento
        resultados.append({
            "empleo": empleo,
            "score": round(score, 3),
            "razon": razon,
        })

    return resultados
