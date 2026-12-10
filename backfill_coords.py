# -*- coding: utf-8 -*-
import os
import time
import urllib.request
import urllib.parse
import json
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))


def geocodificar(direccion, barrio=None):
    try:
        if barrio and barrio not in direccion:
            query = f"{direccion}, {barrio}, Rosario, Argentina"
        else:
            query = f"{direccion}, Rosario, Argentina"

        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "limit": 1
        })
        req = urllib.request.Request(url, headers={"User-Agent": "Senda/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read())
            if data:
                return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print(f"  Error geocodificando: {e}")
    return None, None


ROSARIO_LAT_MIN, ROSARIO_LAT_MAX = -33.10, -32.85
ROSARIO_LON_MIN, ROSARIO_LON_MAX = -60.85, -60.55

def coords_validas(lat, lon):
    if lat is None or lon is None:
        return False
    return ROSARIO_LAT_MIN <= lat <= ROSARIO_LAT_MAX and ROSARIO_LON_MIN <= lon <= ROSARIO_LON_MAX

def main():
    res = supabase.table("empleos").select("id, puesto, barrio, latitud, longitud").execute()
    empleos = [
        e for e in res.data
        if e.get("barrio") and any(c.isdigit() for c in e["barrio"])
        and not coords_validas(e.get("latitud"), e.get("longitud"))
    ]

    print(f"{len(empleos)} empleos con dirección exacta sin coordenadas válidas. Geocodificando...\n")

    ok = 0
    for empleo in empleos:
        barrio = empleo["barrio"].strip()
        lat, lon = geocodificar(barrio)
        if lat is not None:
            supabase.table("empleos").update({"latitud": lat, "longitud": lon}).eq("id", empleo["id"]).execute()
            print(f"  OK: {empleo['puesto'][:40]} - {lat:.4f}, {lon:.4f}")
            ok += 1
        else:
            print(f"  Sin coords: {empleo['puesto'][:40]} ({barrio})")
        # Respetar rate limit de Nominatim (1 req/seg)
        time.sleep(1)

    print(f"\nListo. {ok}/{len(empleos)} actualizados.")


if __name__ == "__main__":
    main()
