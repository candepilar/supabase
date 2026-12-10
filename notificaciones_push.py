# -*- coding: utf-8 -*-
import os
import json
from dotenv import load_dotenv
from pywebpush import webpush, WebPushException

load_dotenv()

VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY")
VAPID_CLAIMS = {"sub": os.getenv("VAPID_CONTACT_EMAIL", "mailto:contacto@senda.app")}


def notificar_nuevo_empleo(supabase, empleo):
    """Avisa por push a los usuarios cuyo rubro_preferido coincide con
    empleo['rubro']. No lanza excepcion: un fallo de push nunca debe
    romper el alta del empleo que lo dispara."""
    resultado = {"enviadas": 0, "fallidas": 0, "eliminadas": 0}

    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        print("  [push] VAPID_PUBLIC_KEY/VAPID_PRIVATE_KEY no configuradas, se omite el envio")
        return resultado

    rubro = empleo.get('rubro')
    if not rubro:
        return resultado

    try:
        usuarios = supabase.table('usuarios').select('id').eq('rubro_preferido', rubro).execute()
        usuario_ids = [u['id'] for u in usuarios.data]
        if not usuario_ids:
            return resultado

        subs = supabase.table('push_subscriptions').select('*').in_('usuario_id', usuario_ids).execute()
    except Exception as e:
        print(f"  [push] Error buscando destinatarios: {e}")
        return resultado

    payload = json.dumps({
        "title": f"Nuevo empleo en {rubro}",
        "body": empleo.get('puesto') or 'Hay una oferta nueva para vos',
        "url": f"/empleo/{empleo.get('id')}" if empleo.get('id') else "/",
    })

    for sub in subs.data:
        subscription_info = {
            "endpoint": sub['endpoint'],
            "keys": {"p256dh": sub['p256dh'], "auth": sub['auth']},
        }
        try:
            webpush(
                subscription_info=subscription_info,
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims=dict(VAPID_CLAIMS),
            )
            resultado["enviadas"] += 1
        except WebPushException as e:
            status = e.response.status_code if e.response is not None else None
            if status in (404, 410):
                try:
                    supabase.table('push_subscriptions').delete().eq('id', sub['id']).execute()
                    resultado["eliminadas"] += 1
                except Exception:
                    pass
            else:
                resultado["fallidas"] += 1
                print(f"  [push] Error enviando a suscripcion {sub['id']}: {e}")

    return resultado
