# -*- coding: utf-8 -*-
"""La misma búsqueda por palabras que src/busqueda.js, del lado del servidor
(la usa asesor_ia para juntar candidatas). Raíces sin plural ni género,
sinónimos del oficio y un error de tipeo permitido en palabras largas.
Si se cambia una, cambiar la otra: los tests de las dos usan los mismos casos."""
import re
import unicodedata

SIN_SIGNIFICADO = {
    'a', 'al', 'con', 'de', 'del', 'el', 'en', 'la', 'las', 'lo', 'los', 'o', 'para', 'por', 'un', 'una', 'y',
    'busco', 'buscando', 'quiero', 'trabajo', 'trabajar', 'empleo', 'puesto', 'algo', 'como', 'cerca',
}

SINONIMOS = [
    ['moz', 'camarer', 'meser'],
    ['cocin', 'cociner', 'chef'],
    ['vendedor', 'vent', 'comercial', 'asesor', 'promotor'],
    ['chofer', 'conductor', 'camioner', 'transportist', 'remiser'],
    ['repartidor', 'repart', 'cadet', 'delivery', 'distribuidor'],
    ['limpiez', 'maestranz', 'mucam', 'limpiador'],
    ['administrativ', 'administracion', 'secretari'],
    ['recepcionist', 'recepcion'],
    ['programador', 'desarrollador', 'developer', 'softwar'],
    ['enfermer', 'enfermeri'],
    ['cajer', 'caj'],
    ['operari', 'fabric'],
    ['peluquer', 'barber'],
    ['niner', 'cuidador', 'acompanant'],
    ['albanil', 'construccion', 'obrer'],
    ['electricist', 'electric'],
    ['deposit', 'logistic', 'almacen'],
    ['contador', 'contabl'],
]
GRUPO = {r: i for i, grupo in enumerate(SINONIMOS) for r in grupo}
PESOS = (('titulo', 3), ('rubro', 2), ('zona', 2), ('texto', 1))


def normalizar(texto):
    texto = unicodedata.normalize('NFD', str(texto or '').lower())
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn').replace('ñ', 'n')


def raiz(palabra):
    p = re.sub(r'[@x]$', '', normalizar(palabra))
    if len(p) > 4 and re.search(r'[^aeiou]es$', p):
        p = p[:-2]
    elif len(p) > 3 and p.endswith('s'):
        p = p[:-1]
    if len(p) > 3 and p[-1] in 'aoe':
        p = p[:-1]
    return p


def palabras(texto):
    return [raiz(p) for p in re.split(r'[^a-z0-9@]+', normalizar(texto)) if p and p not in SIN_SIGNIFICADO]


def _una_letra(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    i = j = dif = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        dif += 1
        if dif > 1:
            return False
        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1
    return dif + (len(a) - i) + (len(b) - j) <= 1


def coincide(buscada, del_aviso):
    if buscada == del_aviso:
        return True
    corta = min(len(buscada), len(del_aviso))
    if corta >= 4 and (del_aviso.startswith(buscada) or buscada.startswith(del_aviso)):
        return True
    g1, g2 = GRUPO.get(buscada), GRUPO.get(del_aviso)
    if g1 is not None and g1 == g2:
        return True
    return corta >= 5 and _una_letra(buscada, del_aviso)


def buscar(lista, consulta, campos):
    buscadas = palabras(consulta)
    if not buscadas:
        return list(lista)
    resultados = []
    for posicion, aviso in enumerate(lista):
        c = campos(aviso)
        por_campo = [(palabras(c.get(campo)), peso) for campo, peso in PESOS]
        puntaje = 0
        for b in buscadas:
            mejor = max((peso for ps, peso in por_campo if any(coincide(b, p) for p in ps)), default=0)
            if not mejor:
                break
            puntaje += mejor
        else:
            resultados.append((-puntaje, posicion, aviso))
    resultados.sort(key=lambda r: (r[0], r[1]))
    return [r[2] for r in resultados]
