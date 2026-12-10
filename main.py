# -*- coding: utf-8 -*-
import json
import sys
import base64
import http.server
import socketserver
import hashlib
import secrets
import threading
import traceback
import urllib.parse
from dotenv import load_dotenv
import os
from supabase import Client, create_client
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests

load_dotenv()

# Render no muestra lo que se imprime hasta juntar varios KB: los avisos de
# Green API o de la tablet aparecían en los logs con horas de atraso o nunca.
# Una línea por vez, al instante.
sys.stdout.reconfigure(line_buffering=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None

# El servidor atiende cada pedido en su propio hilo, y el cliente de supabase
# usa una conexion HTTP/2 que no aguanta varios hilos a la vez: con pedidos
# simultaneos (Explorar abre tres juntos) se cortaba con "Server disconnected".
# Por eso cada hilo usa su propio cliente.
_hilo = threading.local()


def cliente_supabase():
    if supabase is None:
        return None
    if not isinstance(supabase, Client):
        return supabase  # el doble de los tests
    if getattr(_hilo, 'sb', None) is None:
        _hilo.sb = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _hilo.sb

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")


def recomendar_para_candidato(*args, **kwargs):
    from matching import recomendar_para_candidato as recomendar
    return recomendar(*args, **kwargs)


def buscar_por_texto(*args, **kwargs):
    from matching import buscar_por_texto as buscar
    return buscar(*args, **kwargs)


def extraer_texto_cv(*args, **kwargs):
    from extraer_cv import extraer_texto_cv as extraer
    return extraer(*args, **kwargs)


def analizar_imagen_flyer(*args, **kwargs):
    from analizar_flyer import analizar_imagen_flyer as analizar
    return analizar(*args, **kwargs)


def subir_imagen_bytes(*args, **kwargs):
    from analizar_flyer import subir_imagen_bytes as subir
    return subir(*args, **kwargs)


def notificar_nuevo_empleo(*args, **kwargs):
    from notificaciones_push import notificar_nuevo_empleo as notificar
    return notificar(*args, **kwargs)


DIAS_VIGENCIA_AVISOS = 30


def vigentes(empleos, ahora=None):
    """Saca los avisos tomados de los grupos (fuente 'parser') publicados
    hace más de DIAS_VIGENCIA_AVISOS. Las ofertas que carga un empleador
    no vencen solas: las maneja él."""
    from datetime import datetime, timedelta, timezone
    limite = (ahora or datetime.now(timezone.utc)) - timedelta(days=DIAS_VIGENCIA_AVISOS)
    resultado = []
    for e in empleos:
        fecha = e.get('fecha_publicacion')
        if e.get('fuente') == 'parser' and fecha:
            try:
                if datetime.fromisoformat(str(fecha).replace('Z', '+00:00')) < limite:
                    continue
            except ValueError:
                pass
        resultado.append(e)
    return resultado


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def crear_sesion(sb, usuario_id):
    """Genera un token y lo persiste en `sesiones` — antes se generaba el
    token pero nunca se guardaba en ningún lado, así que ningún endpoint
    podía verificarlo: cualquiera podía actuar como cualquier usuario con
    solo mandar su id en el body. Ver MiServidor._usuario_autenticado."""
    token = secrets.token_hex(32)
    sb.table('sesiones').insert({"token": token, "usuario_id": usuario_id}).execute()
    return token

def serializar_usuario(usuario):
    ciudad = usuario.get('ciudad') or usuario.get('ubicacion') or 'Rosario, Santa Fe'
    direccion = usuario.get('direccion') or ''
    rubro_preferido = usuario.get('rubro_preferido')

    return {
        "id": usuario['id'],
        "nombre": usuario.get('nombre', 'Usuario'),
        "email": usuario.get('email', ''),
        "rol": usuario.get('rol', 'candidato'),
        "ciudad": ciudad,
        "direccion": direccion,
        "ubicacion": f"{ciudad} - {direccion}" if direccion else ciudad,
        "cvNombre": usuario.get('cv_nombre') or '',
        "cvArchivo": usuario.get('cv_archivo') or '',
        "cvTipo": usuario.get('cv_tipo') or '',
        "bio": usuario.get('bio') or '',
        "rubroPreferido": rubro_preferido,
        "experiencia": usuario.get('experiencia'),
        "telefonoWhatsapp": usuario.get('telefono_whatsapp'),
        "onboardingCompletado": rubro_preferido is not None,
    }

class MiServidor(http.server.SimpleHTTPRequestHandler):

    def _supabase_or_error(self):
        sb = cliente_supabase()
        if sb is None:
            self._enviar_json(500, {"error": "Faltan SUPABASE_URL o SUPABASE_KEY en el entorno"})
            return None
        return sb

    def _enviar_json(self, codigo, datos, cache_seconds=None):
        self.send_response(codigo)
        self.send_header('Content-type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        if cache_seconds is not None:
            self.send_header(
                'Cache-Control',
                f'public, max-age={cache_seconds}, stale-while-revalidate=30',
            )
        self.end_headers()
        self.wfile.write(json.dumps(datos, ensure_ascii=False).encode('utf-8'))

    def _error_interno(self, e, codigo=500):
        """El detalle de una excepcion va al log del servidor (Render), nunca
        al navegador: puede traer nombres de tablas, columnas o datos de la base."""
        print(f"  [error] {self.command} {self.path}: {type(e).__name__}: {e}")
        traceback.print_exc()
        self._enviar_json(codigo, {"error": "Algo falló de nuestro lado. Probá de nuevo en un momento."})

    def _leer_body(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        return json.loads(body.decode()) if body else {}

    def _usuario_autenticado(self, sb):
        """Header `Authorization: Bearer <token>` -> fila de `usuarios`, o
        None. El token viene de crear_sesion() en login/registro."""
        auth_header = self.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return None
        token = auth_header[len('Bearer '):].strip()
        if not token:
            return None
        # Un error de red no es "no autorizado": se reintenta una vez y, si
        # sigue fallando, la excepcion sube y _requerir_auth responde 503.
        # Antes devolvia None, el 401 hacia que el front cerrara la sesion de
        # un usuario valido, y la gente quedaba deslogueada "de la nada".
        for intento in (1, 2):
            try:
                sesion = sb.table('sesiones').select('usuario_id').eq('token', token).limit(1).execute()
                if not sesion.data:
                    return None
                usuario = sb.table('usuarios').select('*').eq('id', sesion.data[0]['usuario_id']).limit(1).execute()
                return usuario.data[0] if usuario.data else None
            except Exception:
                if intento == 2:
                    raise

    def _requerir_auth(self, sb):
        """Devuelve la fila del usuario autenticado, o manda un 401 y
        devuelve None. Usar siempre esto en vez de confiar en un
        usuario_id/empleador_id que venga suelto en el body o la URL."""
        try:
            usuario = self._usuario_autenticado(sb)
        except Exception:
            # 503 y no 401: el front solo cierra la sesion ante un 401.
            self._enviar_json(503, {"error": "No pudimos verificar tu sesión. Probá de nuevo en un momento."})
            return None
        if usuario is None:
            self._enviar_json(401, {"error": "No autorizado"})
        return usuario

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.end_headers()

    def _enviar_texto_plano(self, codigo, texto):
        self.send_response(codigo)
        self.send_header('Content-type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(texto.encode('utf-8'))

    def do_GET(self):
        # Health checks para Render
        if self.path in ['/', '/health', '/healthz']:
            self._enviar_json(200, {"status": "ok", "service": "senda-api"})

        # GET /webhook/whatsapp — Meta verifica el webhook al configurarlo
        elif urllib.parse.urlsplit(self.path).path == '/webhook/whatsapp':
            import whatsapp_bot
            params = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            challenge = whatsapp_bot.verificar_suscripcion(params)
            if challenge is None:
                self._enviar_texto_plano(403, 'forbidden')
            else:
                self._enviar_texto_plano(200, challenge)

        # GET /api/favoritos-externos — ofertas de otras fuentes que guardó el usuario
        elif self.path == '/api/favoritos-externos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                result = sb.table('favoritos_externos').select('oferta_id, ofertas_externas(*)') \
                    .eq('usuario_id', usuario_auth['id']).execute()
                self._enviar_json(200, [r['ofertas_externas'] for r in result.data if r.get('ofertas_externas')])
            except Exception as e:
                self._error_interno(e)

        # GET /api/ofertas-externas — ofertas de otros portales (aparte de Senda)
        elif self.path == '/api/ofertas-externas':
            sb = self._supabase_or_error()
            if sb is None:
                return
            try:
                import buscador_web
                filas = sb.table('ofertas_externas').select('*').execute().data
                self._enviar_json(200, buscador_web.vigentes_externas(filas), cache_seconds=60)
            except Exception as e:
                self._error_interno(e)

        # GET /api/empleos — todos los empleos activos
        elif self.path == '/api/empleos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            try:
                try:
                    response = sb.table('empleos').select('*').eq('activo', True) \
                        .order('fecha_publicacion', desc=True).execute()
                except Exception as e:
                    if 'column' in str(e).lower() and 'activo' in str(e).lower():
                        response = sb.table('empleos').select('*') \
                            .order('fecha_publicacion', desc=True).execute()
                    else:
                        raise
                # Los avisos de los grupos vencen a los DIAS_VIGENCIA_AVISOS:
                # el borrado con pg_cron nunca llegó a activarse en la base y
                # el mapa mostraba ofertas de hace dos meses.
                self._enviar_json(200, vigentes(response.data), cache_seconds=15)
            except Exception as e:
                self._error_interno(e)

        # GET /api/empleos/empleador/{id} — todas las ofertas del empleador (activas e inactivas)
        elif self.path.startswith('/api/empleos/empleador/'):
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            empleador_id = self.path.split('/')[-1]
            if str(usuario_auth['id']) != str(empleador_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                result = sb.table('empleos').select('*')\
                    .eq('empleador_id', empleador_id)\
                    .order('fecha_publicacion', desc=True)\
                    .execute()
                self._enviar_json(200, result.data)
            except Exception as e:
                self._error_interno(e)

        # GET /api/postulaciones/candidato/{id} — postulaciones del candidato
        elif self.path.startswith('/api/postulaciones/candidato/'):
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = self.path.split('/')[-1]
            if str(usuario_auth['id']) != str(usuario_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                # La oferta completa (lo mismo que ya es público en
                # /api/empleos): la candidata la abre en el detalle desde
                # Postulaciones y la fila muestra el ícono del rubro.
                result = sb.table('postulaciones')\
                    .select('*, empleos(*)')\
                    .eq('usuario_id', usuario_id)\
                    .execute()
                self._enviar_json(200, result.data)
            except Exception as e:
                self._error_interno(e)

        # GET /api/postulaciones/empleador/{id} — postulaciones a los empleos del empleador
        elif self.path.startswith('/api/postulaciones/empleador/'):
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            empleador_id = self.path.split('/')[-1]
            if str(usuario_auth['id']) != str(empleador_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                # Primero busca los empleos del empleador
                empleos = sb.table('empleos')\
                    .select('id')\
                    .eq('empleador_id', empleador_id)\
                    .execute()

                if not empleos.data:
                    self._enviar_json(200, [])
                    return

                empleo_ids = [e['id'] for e in empleos.data]

                # Luego busca postulaciones a esos empleos con datos del candidato
                result = sb.table('postulaciones')\
                    .select('*, empleos(puesto, barrio, paga), usuarios(id, nombre, email)')\
                    .in_('empleo_id', empleo_ids)\
                    .execute()

                self._enviar_json(200, result.data)
            except Exception as e:
                self._error_interno(e)

        # GET /api/favoritos/{usuario_id} — empleos guardados
        elif self.path.startswith('/api/favoritos/') and len(self.path.split('/')) == 4:
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = self.path.split('/')[3]
            if str(usuario_auth['id']) != str(usuario_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                result = sb.table('favoritos').select('empleo_id, empleos(*)').eq('usuario_id', usuario_id).execute()
                empleos = [row['empleos'] for row in result.data if row.get('empleos')]
                self._enviar_json(200, empleos)
            except Exception as e:
                self._error_interno(e)

        # GET /api/recomendaciones/{usuario_id} — empleos sugeridos por matching semántico
        elif self.path.startswith('/api/recomendaciones/'):
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = self.path.split('/')[-1]
            if str(usuario_auth['id']) != str(usuario_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                recomendaciones = recomendar_para_candidato(sb, int(usuario_id))
                self._enviar_json(200, recomendaciones)
            except Exception as e:
                self._error_interno(e)

        # GET /api/usuarios/{id} — datos del usuario
        elif self.path.startswith('/api/usuarios/'):
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = self.path.split('/')[-1]
            if str(usuario_auth['id']) != str(usuario_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                result = sb.table('usuarios').select('*').eq('id', usuario_id).limit(1).execute()

                if not result.data:
                    self._enviar_json(404, {"error": "Usuario no encontrado"})
                    return

                self._enviar_json(200, serializar_usuario(result.data[0]))
            except Exception as e:
                self._error_interno(e)

        else:
            self._enviar_json(404, {"error": "Endpoint no encontrado"})

    def do_POST(self):
        # POST /webhook/whatsapp — mensajes que llegan al número de Senda.
        # Va antes de _leer_body porque la firma se calcula sobre el body crudo.
        if self.path == '/webhook/whatsapp':
            self._webhook_whatsapp()
            return
        # POST /avisos/notificacion — la tablet que lee las notificaciones
        # del grupo. El cuerpo puede ser texto plano, no JSON.
        if urllib.parse.urlsplit(self.path).path == '/avisos/notificacion':
            self._aviso_tablet()
            return
        # POST /avisos/green — mensajes del grupo que manda Green API
        # (texto y flyers), con la clave en el header Authorization.
        if urllib.parse.urlsplit(self.path).path == '/avisos/green':
            self._aviso_green()
            return

        # POST /api/portales/actualizar — la tarea programada (GitHub Actions)
        # trae las ofertas de otros portales. Protegido con AVISOS_CLAVE.
        if self.path == '/api/portales/actualizar':
            self._actualizar_portales()
            return

        # POST /api/contactos — alguien tocó "Contactar" en una oferta. Público
        # (no hace falta cuenta) y nunca falla para el que lo manda: es una
        # métrica, no puede romper el botón.
        if self.path == '/api/contactos':
            self._registrar_contacto()
            return

        try:
            datos = self._leer_body()
        except Exception:
            self._enviar_json(400, {"error": "JSON inválido"})
            return

        # ── REGISTRO ──────────────────────────────────────────
        if self.path == '/api/registro':
            sb = self._supabase_or_error()
            if sb is None:
                return
            nombre   = datos.get('nombre', '').strip()
            email    = datos.get('email', '').strip().lower()
            password = datos.get('password', '')
            rol      = datos.get('rol', 'candidato')

            if rol not in ['candidato', 'empleador']:
                rol = 'candidato'

            if not nombre or not email or not password:
                self._enviar_json(400, {"error": "Completá todos los campos"})
                return

            if len(password) < 6:
                self._enviar_json(400, {"error": "La contraseña debe tener al menos 6 caracteres"})
                return

            try:
                existe = sb.table('usuarios').select('id').eq('email', email).execute()
                if existe.data:
                    self._enviar_json(409, {"error": "Ya existe una cuenta con ese email"})
                    return

                nuevo = sb.table('usuarios').insert({
                    "nombre": nombre,
                    "email": email,
                    "password_hash": hash_password(password),
                    "rol": rol
                }).execute()

                usuario = nuevo.data[0]
                token = crear_sesion(sb, usuario['id'])

                self._enviar_json(201, {
                    "token": token,
                    "usuario": serializar_usuario(usuario)
                })
            except Exception as e:
                self._error_interno(e)

        # ── LOGIN ─────────────────────────────────────────────
        elif self.path == '/api/login':
            sb = self._supabase_or_error()
            if sb is None:
                return
            email    = datos.get('email', '').strip().lower()
            password = datos.get('password', '')

            try:
                result = sb.table('usuarios').select('*').eq('email', email).execute()

                if not result.data or result.data[0]['password_hash'] != hash_password(password):
                    self._enviar_json(401, {"error": "Email o contraseña incorrectos"})
                    return

                usuario = result.data[0]
                token = crear_sesion(sb, usuario['id'])

                self._enviar_json(200, {
                    "token": token,
                    "usuario": serializar_usuario(usuario)
                })
            except Exception as e:
                self._error_interno(e)

        # ── LOGIN / REGISTRO CON GOOGLE ────────────────────────
        elif self.path == '/api/login-google':
            sb = self._supabase_or_error()
            if sb is None:
                return
            if not GOOGLE_CLIENT_ID:
                self._enviar_json(500, {"error": "Google login no configurado"})
                return

            credential = datos.get('credential', '')
            rol = datos.get('rol', 'candidato')
            if rol not in ['candidato', 'empleador']:
                rol = 'candidato'

            try:
                idinfo = google_id_token.verify_oauth2_token(
                    credential, google_requests.Request(), GOOGLE_CLIENT_ID
                )
            except ValueError:
                self._enviar_json(401, {"error": "Token de Google inválido"})
                return

            if not idinfo.get('email_verified'):
                self._enviar_json(401, {"error": "Tu cuenta de Google no tiene el email verificado"})
                return

            email = idinfo['email'].strip().lower()
            nombre = idinfo.get('name') or email.split('@')[0]

            try:
                existe = sb.table('usuarios').select('*').eq('email', email).execute()

                if existe.data:
                    usuario = existe.data[0]
                else:
                    nuevo = sb.table('usuarios').insert({
                        "nombre": nombre,
                        "email": email,
                        "password_hash": hash_password(secrets.token_hex(32)),
                        "rol": rol
                    }).execute()
                    usuario = nuevo.data[0]

                token = crear_sesion(sb, usuario['id'])
                self._enviar_json(200, {
                    "token": token,
                    "usuario": serializar_usuario(usuario)
                })
            except Exception as e:
                self._error_interno(e)

        # ── CERRAR SESIÓN ───────────────────────────────────────
        elif self.path == '/api/logout':
            sb = self._supabase_or_error()
            if sb is None:
                return
            auth_header = self.headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                token = auth_header[len('Bearer '):].strip()
                try:
                    sb.table('sesiones').delete().eq('token', token).execute()
                except Exception:
                    pass
            self._enviar_json(200, {"status": "ok"})

        # ── POSTULACIONES ─────────────────────────────────────────
        elif self.path == '/api/postulaciones':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = usuario_auth['id']
            empleo_id  = datos.get('empleo_id')

            if not usuario_id or not empleo_id:
                self._enviar_json(400, {"error": "Faltan datos"})
                return

            try:
                empleo = sb.table('empleos').select('empleador_id').eq('id', empleo_id).limit(1).execute()
                if empleo.data and str(empleo.data[0].get('empleador_id')) == str(usuario_id):
                    self._enviar_json(403, {"error": "No podés postularte a tu propia oferta"})
                    return

                existe = sb.table('postulaciones').select('id')\
                    .eq('usuario_id', usuario_id).eq('empleo_id', empleo_id).execute()
                if existe.data:
                    self._enviar_json(409, {"error": "Ya te postulaste a esta oferta"})
                    return

                nueva = sb.table('postulaciones').insert({
                    "usuario_id": usuario_id,
                    "empleo_id": empleo_id,
                    "estado": "enviado"
                }).execute()

                self._enviar_json(201, {"status": "success", "postulacion": nueva.data[0]})
            except Exception as e:
                self._error_interno(e)

        # POST /api/favoritos-externos — guardar una oferta de otra fuente
        elif self.path == '/api/favoritos-externos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                oferta_id = int(datos.get('oferta_id'))
            except (TypeError, ValueError):
                self._enviar_json(400, {"error": "Falta oferta_id"})
                return
            try:
                sb.table('favoritos_externos').insert({
                    "usuario_id": usuario_auth['id'], "oferta_id": oferta_id,
                }).execute()
                self._enviar_json(201, {"status": "ok"})
            except Exception as e:
                texto = str(e)
                if '23505' in texto or 'duplicate key value' in texto:
                    self._enviar_json(200, {"status": "ya estaba"})
                else:
                    self._error_interno(e)

        # POST /api/favoritos — guardar empleo
        elif self.path == '/api/favoritos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                sb.table('favoritos').insert({
                    "usuario_id": usuario_auth['id'],
                    "empleo_id": datos['empleo_id'],
                }).execute()
                self._enviar_json(201, {"status": "ok"})
            except Exception as e:
                # Ya estaba guardada (indice unico usuario_id + empleo_id): lo
                # que pidio el usuario ya se cumple, no es un error. Pasa si la
                # pantalla quedo desactualizada o si toca dos veces rapido.
                texto = str(e)
                if '23505' in texto or 'duplicate key value' in texto:
                    self._enviar_json(200, {"status": "ya estaba"})
                else:
                    self._error_interno(e)

        # ── NUEVO EMPLEO ──────────────────────────────────────
        elif self.path == '/api/empleos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            empleador_id = usuario_auth['id']
            try:
                if usuario_auth.get('rol') != 'empleador':
                    self._enviar_json(403, {"error": "Solo empleadores pueden publicar ofertas"})
                    return
                nueva_oferta = {
                    "puesto":       datos.get('puesto'),
                    "barrio":       datos.get('barrio'),
                    "paga":         datos.get('paga'),
                    "rubro":        datos.get('rubro') or 'Otros',
                    "fuente":       'empleador',
                    "estrellas":    datos.get('estrellas', 5),
                    "empleador_id": empleador_id
                }
                for campo in ['descripcion', 'jornada', 'experiencia_requerida', 'imagen_url']:
                    if datos.get(campo):
                        nueva_oferta[campo] = datos[campo]
                nuevo = sb.table('empleos').insert(nueva_oferta).execute()
                self._enviar_json(201, nuevo.data[0])
                try:
                    notificar_nuevo_empleo(sb, nuevo.data[0])
                except Exception as e:
                    print(f"  [push] fallo no bloqueante: {e}")
            except Exception as e:
                self._error_interno(e)

        # ── BUSCAR CON TEXTO LIBRE ("escribí todo de vos") ───
        elif self.path == '/api/empleos/buscar-por-texto':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return

            texto = (datos.get('texto') or '').strip()
            if not texto:
                self._enviar_json(400, {"error": "Escribí algo para buscar"})
                return

            try:
                resultados = buscar_por_texto(sb, texto)
                self._enviar_json(200, resultados)
            except Exception as e:
                self._error_interno(e)

        # POST /api/buscar-con-contexto — la persona cuenta sobre sí misma y la
        # IA entiende su perfil y elige ofertas de Senda y de otras fuentes.
        elif self.path == '/api/buscar-con-contexto':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            texto = (datos.get('texto') or '').strip()[:1500]
            if len(texto) < 3:
                self._enviar_json(400, {"error": "Contanos un poco más sobre vos"})
                return
            try:
                import asesor_ia
                import buscador_web
                empleos = vigentes(sb.table('empleos').select('*').eq('activo', True).execute().data)
                externas = buscador_web.vigentes_externas(sb.table('ofertas_externas').select('*').execute().data)
                self._enviar_json(200, asesor_ia.buscar_con_contexto(sb, texto, empleos, externas))
            except Exception as e:
                self._error_interno(e)

        # ── EXTRAER DATOS DE UN FLYER SUBIDO ─────────────────
        elif self.path == '/api/empleos/extraer-flyer':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            if usuario_auth.get('rol') != 'empleador':
                self._enviar_json(403, {"error": "Solo empleadores pueden usar esta función"})
                return

            imagen_data_url = datos.get('imagen_base64') or ''
            if ',' not in imagen_data_url:
                self._enviar_json(400, {"error": "Falta la imagen"})
                return

            cabecera, b64 = imagen_data_url.split(',', 1)
            media_type = 'image/jpeg'
            if 'image/' in cabecera:
                media_type = cabecera.split('image/')[1].split(';')[0]
                media_type = f'image/{media_type}'

            try:
                ofertas = analizar_imagen_flyer(b64, media_type)
            except Exception as e:
                self._error_interno(e)
                return

            if not ofertas:
                self._enviar_json(200, {"encontrado": False})
                return

            ext = media_type.split('/')[-1]
            nombre_archivo = f"flyer-{secrets.token_hex(8)}.{ext}"
            imagen_url = subir_imagen_bytes(sb, base64.b64decode(b64), nombre_archivo, media_type)

            oferta = ofertas[0]
            oferta['imagen_url'] = imagen_url
            self._enviar_json(200, {"encontrado": True, "oferta": oferta})

        # ── SUSCRIBIRSE A NOTIFICACIONES PUSH ────────────────
        elif self.path == '/api/push/suscripciones':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            suscripcion = datos.get('subscription') or {}
            keys = suscripcion.get('keys') or {}
            endpoint = suscripcion.get('endpoint')
            if not endpoint or not keys.get('p256dh') or not keys.get('auth'):
                self._enviar_json(400, {"error": "Faltan datos de la suscripcion"})
                return
            try:
                sb.table('push_subscriptions').upsert({
                    "usuario_id": usuario_auth['id'],
                    "endpoint":   endpoint,
                    "p256dh":     keys.get('p256dh'),
                    "auth":       keys.get('auth'),
                    "user_agent": datos.get('user_agent'),
                }, on_conflict='endpoint').execute()
                self._enviar_json(201, {"status": "ok"})
            except Exception as e:
                self._error_interno(e)

        # ── DESUSCRIBIRSE DE NOTIFICACIONES PUSH ─────────────
        elif self.path == '/api/push/desuscribir':
            sb = self._supabase_or_error()
            if sb is None:
                return
            endpoint = datos.get('endpoint')
            if not endpoint:
                self._enviar_json(400, {"error": "Falta el endpoint"})
                return
            try:
                sb.table('push_subscriptions').delete().eq('endpoint', endpoint).execute()
                self._enviar_json(200, {"status": "ok"})
            except Exception as e:
                self._error_interno(e)

        else:
            self._enviar_json(404, {"error": "Endpoint no encontrado"})

    def do_PUT(self):
        path_parts = self.path.split('/')
        try:
            datos = self._leer_body()
        except Exception:
            self._enviar_json(400, {"error": "JSON inválido"})
            return

        # PUT /api/usuarios/{id} — actualizar perfil
        if len(path_parts) >= 4 and path_parts[2] == 'usuarios':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                usuario_id = int(path_parts[3])
                if usuario_auth['id'] != usuario_id:
                    self._enviar_json(403, {"error": "No autorizado"})
                    return
                updates = {}

                if 'nombre' in datos:
                    updates['nombre'] = (datos.get('nombre') or '').strip()
                if 'ciudad' in datos:
                    updates['ciudad'] = (datos.get('ciudad') or '').strip() or 'Rosario, Santa Fe'
                if 'direccion' in datos:
                    updates['direccion'] = (datos.get('direccion') or '').strip()
                if 'cvNombre' in datos:
                    updates['cv_nombre'] = datos.get('cvNombre') or ''
                if 'cvArchivo' in datos:
                    cv_archivo = datos.get('cvArchivo') or ''
                    updates['cv_archivo'] = cv_archivo
                    updates['cv_texto'] = extraer_texto_cv(cv_archivo, datos.get('cvTipo'))
                if 'cvTipo' in datos:
                    updates['cv_tipo'] = datos.get('cvTipo') or ''
                if 'bio' in datos:
                    updates['bio'] = (datos.get('bio') or '').strip()
                if 'rubroPreferido' in datos:
                    updates['rubro_preferido'] = datos.get('rubroPreferido') or None
                if 'experiencia' in datos:
                    updates['experiencia'] = datos.get('experiencia') or None
                if 'telefonoWhatsapp' in datos:
                    updates['telefono_whatsapp'] = datos.get('telefonoWhatsapp') or None

                if not updates:
                    self._enviar_json(400, {"error": "No hay cambios para guardar"})
                    return

                sb.table('usuarios').update(updates).eq('id', usuario_id).execute()

                actualizado = sb.table('usuarios').select('*').eq('id', usuario_id).limit(1).execute()
                if not actualizado.data:
                    self._enviar_json(404, {"error": "Usuario no encontrado"})
                    return

                self._enviar_json(200, {"status": "success", "usuario": serializar_usuario(actualizado.data[0])})
            except Exception as e:
                mensaje = str(e)
                if 'column' in mensaje.lower() and 'usuarios' in mensaje.lower():
                    self._enviar_json(500, {"error": "Faltan columnas de perfil en la tabla usuarios. Ejecutá la migración SQL antes de guardar estos datos."})
                    return
                self._error_interno(e, 400)

        # PUT /api/empleos/{id} — el empleador dueño edita/pausa su oferta
        elif len(path_parts) >= 4 and path_parts[2] == 'empleos' and 'empleador_id' in datos:
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                job_id = int(path_parts[3])

                empleo = sb.table('empleos').select('empleador_id').eq('id', job_id).limit(1).execute()
                if not empleo.data:
                    self._enviar_json(404, {"error": "Oferta no encontrada"})
                    return
                if str(empleo.data[0]['empleador_id']) != str(usuario_auth['id']):
                    self._enviar_json(403, {"error": "No autorizado"})
                    return

                updates = {}
                for campo in ['puesto', 'barrio', 'paga', 'rubro', 'jornada', 'descripcion', 'activo']:
                    if campo in datos:
                        updates[campo] = datos[campo]

                if not updates:
                    self._enviar_json(400, {"error": "No hay cambios para guardar"})
                    return

                sb.table('empleos').update(updates).eq('id', job_id).execute()
                actualizado = sb.table('empleos').select('*').eq('id', job_id).limit(1).execute()
                self._enviar_json(200, {"status": "success", "empleo": actualizado.data[0]})
            except Exception as e:
                self._error_interno(e, 400)

        # PUT /api/empleos/{id} — actualizar estrellas
        elif len(path_parts) >= 4 and path_parts[2] == 'empleos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                job_id = int(path_parts[3])
                usuario_id = usuario_auth['id']

                postulacion = sb.table('postulaciones').select('id')\
                    .eq('usuario_id', usuario_id)\
                    .eq('empleo_id', job_id)\
                    .eq('estado', 'aceptado')\
                    .limit(1)\
                    .execute()

                if not postulacion.data:
                    self._enviar_json(403, {"error": "Solo podés calificar ofertas donde hubo contratación"})
                    return

                sb.table('empleos').update({
                    "estrellas": datos.get('estrellas')
                }).eq('id', job_id).execute()
                self._enviar_json(200, {"status": "success"})
            except Exception as e:
                self._error_interno(e, 400)

        # PUT /api/postulaciones/{id} — cambiar estado
        elif len(path_parts) >= 4 and path_parts[2] == 'postulaciones':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                post_id = int(path_parts[3])
                nuevo_estado = datos.get('estado')

                if nuevo_estado not in ['enviado', 'visto', 'aceptado', 'rechazado']:
                    self._enviar_json(400, {"error": "Estado inválido"})
                    return

                postulacion = sb.table('postulaciones').select('empleo_id').eq('id', post_id).limit(1).execute()
                if not postulacion.data:
                    self._enviar_json(404, {"error": "Postulación no encontrada"})
                    return

                empleo = sb.table('empleos').select('empleador_id')\
                    .eq('id', postulacion.data[0]['empleo_id']).limit(1).execute()
                if not empleo.data or str(empleo.data[0]['empleador_id']) != str(usuario_auth['id']):
                    self._enviar_json(403, {"error": "No autorizado"})
                    return

                sb.table('postulaciones').update({
                    "estado": nuevo_estado
                }).eq('id', post_id).execute()

                self._enviar_json(200, {"status": "success", "estado": nuevo_estado})
            except Exception as e:
                self._error_interno(e, 400)

        else:
            self._enviar_json(400, {"error": "Ruta inválida"})

    def do_DELETE(self):
        parts = self.path.split('/')

        # DELETE /api/favoritos-externos/{oferta_id}
        if len(parts) == 4 and parts[2] == 'favoritos-externos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            try:
                sb.table('favoritos_externos').delete().eq('usuario_id', usuario_auth['id']) \
                    .eq('oferta_id', parts[3]).execute()
                self._enviar_json(200, {"status": "ok"})
            except Exception as e:
                self._error_interno(e)

        # DELETE /api/favoritos/{usuario_id}/{empleo_id}
        elif len(parts) >= 5 and parts[2] == 'favoritos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return
            usuario_id = parts[3]
            if str(usuario_auth['id']) != str(usuario_id):
                self._enviar_json(403, {"error": "No autorizado"})
                return
            try:
                empleo_id = parts[4]
                sb.table('favoritos').delete().eq('usuario_id', usuario_id).eq('empleo_id', empleo_id).execute()
                self._enviar_json(200, {"status": "ok"})
            except Exception as e:
                self._error_interno(e)

        # DELETE /api/empleos/{id} — el empleador dueño borra su oferta
        elif len(parts) >= 4 and parts[2] == 'empleos':
            sb = self._supabase_or_error()
            if sb is None:
                return
            usuario_auth = self._requerir_auth(sb)
            if usuario_auth is None:
                return

            try:
                job_id = int(parts[3])
                empleo = sb.table('empleos').select('empleador_id').eq('id', job_id).limit(1).execute()
                if not empleo.data:
                    self._enviar_json(404, {"error": "Oferta no encontrada"})
                    return
                if str(empleo.data[0]['empleador_id']) != str(usuario_auth['id']):
                    self._enviar_json(403, {"error": "No autorizado"})
                    return

                sb.table('empleos').delete().eq('id', job_id).execute()
                self._enviar_json(200, {"status": "ok"})
            except Exception as e:
                self._error_interno(e)

        else:
            self._enviar_json(404, {"error": "Endpoint no encontrado"})

    def _webhook_whatsapp(self):
        import whatsapp_bot
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if not whatsapp_bot.firma_valida(body, self.headers.get('X-Hub-Signature-256', '')):
            self._enviar_json(403, {"error": "Firma inválida"})
            return
        try:
            payload = json.loads(body.decode())
        except Exception:
            self._enviar_json(400, {"error": "JSON inválido"})
            return
        sb = self._supabase_or_error()
        if not sb:
            return
        whatsapp_bot.procesar_en_segundo_plano(payload, sb)
        self._enviar_json(200, {"ok": True})

    def _aviso_tablet(self):
        import avisos_tablet
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if not avisos_tablet.clave_valida(self.headers.get('X-Senda-Clave', '')):
            self._enviar_json(403, {"error": "Clave inválida"})
            return
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        grupo, texto = avisos_tablet.leer_pedido(
            body, self.headers.get('Content-Type', ''), (query.get('grupo') or [''])[0])
        sb = self._supabase_or_error()
        if not sb:
            return
        avisos_tablet.procesar_en_segundo_plano(grupo, texto, sb)
        self._enviar_json(202, {"ok": True})

    def _actualizar_portales(self):
        import avisos_tablet
        import buscador_web
        self.rfile.read(int(self.headers.get('Content-Length', 0) or 0))
        if not avisos_tablet.clave_valida(self.headers.get('X-Senda-Clave', '')):
            self._enviar_json(403, {"error": "Clave inválida"})
            return
        if not (os.getenv('FIRECRAWL_API_KEY') or '').strip():
            self._enviar_json(503, {"error": "Falta FIRECRAWL_API_KEY"})
            return
        sb = self._supabase_or_error()
        if not sb:
            return

        def correr():
            try:
                buscador_web.actualizar_portales(sb)
            except Exception as e:
                print(f"  [portales] error: {type(e).__name__}")

        # Son 12 búsquedas de varios segundos: se contesta enseguida.
        threading.Thread(target=correr, daemon=True).start()
        self._enviar_json(202, {"ok": True})

    def _registrar_contacto(self):
        try:
            datos = self._leer_body()
            empleo_id = int(datos.get('empleo_id'))
            canal = datos.get('canal')
            if canal not in ('whatsapp', 'email'):
                raise ValueError('canal')
        except Exception:
            self._enviar_json(400, {"error": "Datos inválidos"})
            return
        sb = self._supabase_or_error()
        if not sb:
            return
        try:
            usuario = self._usuario_autenticado(sb)
        except Exception:
            usuario = None
        try:
            sb.table('contactos').insert({'empleo_id': empleo_id, 'canal': canal,
                                          'usuario_id': usuario['id'] if usuario else None}).execute()
        except Exception as e:
            print(f"  [contactos] no se pudo registrar: {type(e).__name__}")
        self._enviar_json(200, {"ok": True})

    def _aviso_green(self):
        import green_api
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if not green_api.token_valido(self.headers.get('Authorization', '')):
            self._enviar_json(403, {"error": "Clave inválida"})
            return
        try:
            payload = json.loads(body.decode())
        except Exception:
            self._enviar_json(400, {"error": "JSON inválido"})
            return
        sb = self._supabase_or_error()
        if not sb:
            return
        green_api.procesar_en_segundo_plano(payload, sb)
        self._enviar_json(200, {"ok": True})

    def log_message(self, format, *args):
        print(f"  {args[0]} {args[1]}")

class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    PORT = int(os.environ.get('PORT', 5001))
    with ThreadingTCPServer(("", PORT), MiServidor) as httpd:
        print(f"\nSenda API corriendo en http://127.0.0.1:{PORT}")
        print(f"   Base de datos: Supabase\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServidor detenido")
