# -*- coding: utf-8 -*-
"""Búsqueda por contexto: la persona cuenta sobre sí misma y Senda le
encuentra oportunidades precisas.

Antes "Contá con tus palabras qué buscás" sólo medía parecido de texto
(embeddings): no sabía que "atendí un kiosco cinco años" sirve para cajera o
vendedora, ni que "sólo puedo a la tarde" o "vivo en zona oeste" importan, y
la razón que mostraba era "similitud 0.62". Ahora son tres pasos:

1. entender(): Claude lee el texto y devuelve oficios que le sirven, zonas,
   horario, experiencia, qué evitar y un resumen de lo que entendió.
2. candidatas: las ofertas que mencionan esos oficios (busqueda_texto, que
   entiende plurales, sinónimos y errores de tipeo) más las que más se
   parecen al texto (matching.buscar_por_texto). Ofertas de Senda y de otras
   fuentes, por separado.
3. elegir(): Claude revisa las candidatas contra el perfil y se queda sólo
   con las que sirven, con una razón corta en criollo.

Si Claude falla, se devuelve la búsqueda por parecido de siempre: nunca
queda la pantalla vacía por un error de la IA.
"""
import json
import os

import busqueda_texto

MODELO = 'claude-haiku-4-5-20251001'
MAX_CANDIDATAS = 40
MAX_RESULTADOS = 8

PROMPT_ENTENDER = """Una persona que busca trabajo en Rosario (Argentina) contó esto sobre sí misma:

<texto>
{texto}
</texto>

Devolvé SOLO un objeto JSON (sin markdown) con:
- "oficios": lista de 3 a 8 nombres de puestos concretos, como aparecen en avisos de empleo, que le podrían servir según lo que contó (lo que pide explícitamente y lo que encaja con su experiencia). Ej: ["cajera", "vendedora", "recepcionista"].
- "zonas": barrios o localidades que mencionó como preferencia (lista, puede ser vacía).
- "horario": "mañana", "tarde", "noche", "part-time", "full-time" o null si no dijo.
- "tiene_experiencia": true, false o null si no dijo.
- "evitar": cosas que dijo que no quiere o no puede (ej: "trabajar de noche", "sin auto"). Lista, puede ser vacía.
- "resumen": una oración corta en segunda persona, en español rioplatense, de lo que entendiste. Ej: "Buscás atención al público, de tarde, cerca de zona oeste."
"""

PROMPT_ELEGIR = """Sos un orientador laboral de Rosario. Esta persona contó:

<texto>
{texto}
</texto>

Lo que entendimos: {perfil}

Estas son ofertas candidatas (id, puesto, rubro, zona, jornada, experiencia, descripción):

<ofertas>
{ofertas}
</ofertas>

Elegí SOLO las que realmente le sirven a esta persona: que el puesto encaje con lo que sabe hacer o busca, y que no choquen con lo que dijo que no quiere o no puede. Si una zona u horario no se sabe, no la descartes por eso. Ordenalas de la que más le sirve a la que menos. Como máximo {maximo}. Si ninguna sirve, devolvé la lista vacía.

Devolvé SOLO un array JSON (sin markdown): [{{"id": "<id>", "razon": "<por qué le sirve, una oración corta en segunda persona y en criollo, con datos concretos de la oferta: zona, horario, lo que piden>"}}]
"""

_cliente = None


def _claude(prompt, max_tokens):
    global _cliente
    if _cliente is None:
        import anthropic
        _cliente = anthropic.Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY'))
    respuesta = _cliente.messages.create(
        model=MODELO, max_tokens=max_tokens, messages=[{'role': 'user', 'content': prompt}])
    texto = respuesta.content[0].text.strip()
    return json.loads(texto.replace('```json', '').replace('```', '').strip())


def entender(texto):
    perfil = _claude(PROMPT_ENTENDER.format(texto=texto), 400)
    if not isinstance(perfil, dict):
        raise ValueError('perfil inválido')
    perfil['oficios'] = [str(o) for o in perfil.get('oficios') or [] if o][:8]
    perfil['zonas'] = [str(z) for z in perfil.get('zonas') or [] if z][:5]
    perfil['evitar'] = [str(e) for e in perfil.get('evitar') or [] if e][:5]
    perfil['resumen'] = str(perfil.get('resumen') or '').strip()
    return perfil


def _corto(texto, n=160):
    texto = ' '.join(str(texto or '').split())
    return texto if len(texto) <= n else texto[:n - 1] + '…'


def _linea_senda(e):
    return ' | '.join([f"s{e['id']}", e.get('puesto') or '', e.get('rubro') or '', e.get('barrio') or '¿?',
                       e.get('jornada') or '¿?', e.get('experiencia_requerida') or '¿?', _corto(e.get('descripcion'))])


def _linea_externa(o):
    return ' | '.join([f"w{o['id']}", o.get('puesto') or '', o.get('rubro') or '', o.get('ubicacion') or '¿?',
                       '¿?', '¿?', _corto(f"{o.get('empresa') or ''}. {o.get('resumen') or ''}")])


def elegir(texto, perfil, senda, externas):
    """Le pide a Claude que elija entre las candidatas. Devuelve (senda, otras)
    como listas de (oferta, razón), en el orden que eligió."""
    lineas = [_linea_senda(e) for e in senda] + [_linea_externa(o) for o in externas]
    if not lineas:
        return [], []
    elegidas = _claude(PROMPT_ELEGIR.format(
        texto=texto, perfil=perfil.get('resumen') or json.dumps(perfil, ensure_ascii=False),
        ofertas='\n'.join(lineas), maximo=MAX_RESULTADOS * 2), 1500)
    por_id = {f"s{e['id']}": e for e in senda}
    por_id.update({f"w{o['id']}": o for o in externas})
    res_senda, res_otras, vistos = [], [], set()
    for item in elegidas if isinstance(elegidas, list) else []:
        clave = str((item or {}).get('id', '')).strip()
        if clave not in por_id or clave in vistos:
            continue
        vistos.add(clave)
        destino = res_senda if clave.startswith('s') else res_otras
        if len(destino) < MAX_RESULTADOS:
            destino.append((por_id[clave], str(item.get('razon') or '').strip()))
    return res_senda, res_otras


def candidatas(perfil, texto, empleos, externas, por_parecido):
    """Ofertas que mencionan los oficios entendidos, más las que más se
    parecen al texto. Senda y otras fuentes por separado."""
    consultas = perfil.get('oficios') or []

    def que_mencionan(lista, campos):
        encontradas = {}
        for consulta in consultas:
            for oferta in busqueda_texto.buscar(lista, consulta, campos)[:12]:
                encontradas.setdefault(oferta['id'], oferta)
        return list(encontradas.values())

    senda = que_mencionan(empleos, lambda e: {'titulo': e.get('puesto'), 'rubro': e.get('rubro'),
                                              'zona': e.get('barrio'), 'texto': e.get('descripcion')})
    ids = {e['id'] for e in senda}
    for e in por_parecido:
        if e['id'] not in ids:
            senda.append(e)
            ids.add(e['id'])
    otras = que_mencionan(externas, lambda o: {'titulo': o.get('puesto'), 'rubro': o.get('rubro'),
                                               'zona': o.get('ubicacion'), 'texto': o.get('resumen')})
    return senda[:MAX_CANDIDATAS], otras[:MAX_CANDIDATAS // 2]


def buscar_con_contexto(sb, texto, empleos, externas):
    """Devuelve {'entendimos', 'senda': [{empleo, razon}], 'otras': [{oferta, razon}], 'ia'}.
    'ia' es False cuando Claude falló y se usó la búsqueda por parecido."""
    from matching import buscar_por_texto

    por_parecido = buscar_por_texto(sb, texto, top=15)
    try:
        perfil = entender(texto)
        senda, otras = candidatas(perfil, texto, empleos, externas, [r['empleo'] for r in por_parecido])
        elegidas_senda, elegidas_otras = elegir(texto, perfil, senda, otras)
    except Exception as e:
        print(f"  [contexto] la IA falló, se usa parecido: {type(e).__name__}")
        return {
            'entendimos': None, 'ia': False, 'otras': [],
            'senda': [{'empleo': r['empleo'], 'razon': None} for r in por_parecido[:MAX_RESULTADOS]],
        }
    return {
        'entendimos': perfil.get('resumen') or None, 'ia': True,
        'senda': [{'empleo': e, 'razon': r} for e, r in elegidas_senda],
        'otras': [{'oferta': o, 'razon': r} for o, r in elegidas_otras],
    }
