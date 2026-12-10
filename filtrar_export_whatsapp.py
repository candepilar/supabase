# -*- coding: utf-8 -*-
"""Los exports de WhatsApp con medios no son incrementales: cada vez que
Cande vuelve a exportar el chat, arranca desde bastante atrás y se
solapa con lo que ya se procesó (los mensajes de siempre vuelven a
aparecer). Sin filtrar esto, cada corrida del parser reprocesa cientos de
mensajes viejos: gasta llamadas a Claude de más en avisos que van a salir
"Ya existe" igual.

Este script recorta el export a partir de la fecha/hora del último aviso
que ya está en la base (columna fuente='parser'), y arma una carpeta
nueva con el _chat.txt filtrado + solo los adjuntos que hacen falta, lista
para pasarle a parser_whatsapp.py.

Uso:
    python filtrar_export_whatsapp.py "WhatsApp Chat - Clasificados Gowther (4)" WhatsApp Chat - Filtrado

Si no se pasa una carpeta de destino, usa "WhatsApp Chat - Filtrado".
Si no se pasa la carpeta origen, toma automáticamente la más reciente que
haya en este mismo directorio (buscando "WhatsApp Chat*/_chat.txt").
"""
import glob
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

PATRON_INICIO = re.compile(
    r'^\[?(\d{1,2})/(\d{1,2})/(\d{2,4}),\s(\d{1,2}):(\d{2})(?::(\d{2}))?\s?([ap])\.?\s?m\.?\]?',
    re.IGNORECASE
)


def normalizar(linea):
    return linea.replace('‎', '').replace(' ', ' ').replace('\xa0', ' ').rstrip('\n')


def parsear_fecha(linea):
    m = PATRON_INICIO.match(linea)
    if not m:
        return None
    dia, mes, anio, hora, minuto, segundo, ampm = m.groups()
    anio = int(anio)
    if anio < 100:
        anio += 2000
    hora = int(hora)
    if ampm.lower() == 'p' and hora != 12:
        hora += 12
    if ampm.lower() == 'a' and hora == 12:
        hora = 0
    return datetime(anio, int(mes), int(dia), hora, int(minuto), int(segundo or 0))


def encontrar_export_mas_reciente():
    candidatos = glob.glob(os.path.join(os.path.dirname(__file__), 'WhatsApp Chat*', '_chat.txt'))
    candidatos = [c for c in candidatos if 'Filtrado' not in c]
    if not candidatos:
        return None
    return max(candidatos, key=os.path.getmtime)


def obtener_corte_desde_supabase():
    """Hora local (Argentina, UTC-3) del último empleo cargado por el
    parser -- todo lo anterior a esto ya está en la base."""
    sb = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
    r = sb.table('empleos').select('created_at').eq('fuente', 'parser') \
        .order('created_at', desc=True).limit(1).execute()
    if not r.data:
        return None
    ts = datetime.fromisoformat(r.data[0]['created_at'])
    return ts.astimezone(timezone(timedelta(hours=-3))).replace(tzinfo=None)


def filtrar(origen, corte, destino):
    carpeta_origen = os.path.dirname(os.path.abspath(origen))
    os.makedirs(destino, exist_ok=True)

    with open(origen, 'r', encoding='utf-8') as f:
        lineas = f.readlines()

    incluidas = []
    incluir_actual = False
    total, incluidos = 0, 0
    for linea in lineas:
        fecha = parsear_fecha(normalizar(linea))
        if fecha is not None:
            total += 1
            incluir_actual = fecha >= corte
            if incluir_actual:
                incluidos += 1
        if incluir_actual:
            incluidas.append(linea)

    with open(os.path.join(destino, '_chat.txt'), 'w', encoding='utf-8') as f:
        f.writelines(incluidas)

    adjuntos = set()
    for linea in incluidas:
        m = re.search(r'<adjunto:\s*(.+?)>', linea, re.IGNORECASE)
        if m:
            adjuntos.add(m.group(1).strip())

    copiados = 0
    for nombre in adjuntos:
        src = os.path.join(carpeta_origen, nombre)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(destino, nombre))
            copiados += 1

    return total, incluidos, len(adjuntos), copiados


def main():
    origen_arg = sys.argv[1] if len(sys.argv) > 1 else None
    destino = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), 'WhatsApp Chat - Filtrado')

    if origen_arg:
        origen = origen_arg if origen_arg.endswith('_chat.txt') else os.path.join(origen_arg, '_chat.txt')
    else:
        origen = encontrar_export_mas_reciente()
        if not origen:
            print("No encontré ningún export de WhatsApp (carpeta 'WhatsApp Chat*/_chat.txt') acá adentro.")
            return

    if not os.path.exists(origen):
        print(f"No existe: {origen}")
        return

    corte = obtener_corte_desde_supabase()
    if corte is None:
        print("No hay ningún aviso con fuente='parser' en la base todavía -- no hay corte que aplicar, se procesaría todo.")
        return

    print(f"Origen: {origen}")
    print(f"Corte (hora local, último aviso ya cargado): {corte}")

    total, incluidos, adjuntos, copiados = filtrar(origen, corte, destino)

    print(f"Mensajes con fecha: {total}, posteriores al corte: {incluidos}")
    print(f"Adjuntos referenciados: {adjuntos}, copiados: {copiados}")
    print(f"Listo: {os.path.join(destino, '_chat.txt')}")


if __name__ == '__main__':
    main()
