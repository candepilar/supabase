# -*- coding: utf-8 -*-
"""Tests de integración: levantan el MiServidor real de main.py en un
puerto efímero, contra un supabase falso (fake_supabase.py), y le pegan
por HTTP de verdad. No tocan la base de datos real ni requieren el modelo
de embeddings (no se testean acá los endpoints que lo usan: /api/recomendaciones
y /api/empleos/buscar-por-texto ya están cubiertos en test_matching.py)."""
import json
import secrets
import socketserver
import threading
import urllib.error
import urllib.request

import pytest

import main
from tests.fake_supabase import FakeSupabase


@pytest.fixture
def servidor(monkeypatch):
    fake_sb = FakeSupabase()
    monkeypatch.setattr(main, 'supabase', fake_sb)

    httpd = socketserver.TCPServer(('127.0.0.1', 0), main.MiServidor)
    puerto = httpd.server_address[1]
    hilo = threading.Thread(target=httpd.serve_forever, daemon=True)
    hilo.start()

    yield f'http://127.0.0.1:{puerto}', fake_sb

    httpd.shutdown()
    httpd.server_close()


def _pedir(url, method='GET', body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {'Content-Type': 'application/json'} if data is not None else {}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def _sesion(fake_sb, usuario_id, **campos_usuario):
    """Da de alta (o actualiza) un usuario en el fake y le crea una sesión
    válida -- equivalente a lo que hace crear_sesion() en un login real.
    Devuelve el token para mandarlo como Authorization: Bearer <token>."""
    usuarios = fake_sb.store.setdefault('usuarios', [])
    existente = next((u for u in usuarios if u['id'] == usuario_id), None)
    if existente:
        existente.update(campos_usuario)
    else:
        usuarios.append({'id': usuario_id, **campos_usuario})

    token = f"test-token-{usuario_id}-{secrets.token_hex(4)}"
    fake_sb.store.setdefault('sesiones', []).append({'token': token, 'usuario_id': usuario_id})
    return token


# ── registro / login ──────────────────────────────────────────────────

def test_registro_crea_usuario_y_una_sesion_real(servidor):
    base, fake_sb = servidor
    status, data = _pedir(f'{base}/api/registro', 'POST', {
        'nombre': 'Ana', 'email': 'ana@test.com', 'password': '123456',
    })
    assert status == 201
    assert data['usuario']['email'] == 'ana@test.com'
    assert 'token' in data

    # el token que devuelve no es de mentira: tiene que poder usarse
    sesiones = fake_sb.store.get('sesiones', [])
    assert any(s['token'] == data['token'] and s['usuario_id'] == data['usuario']['id'] for s in sesiones)


def test_registro_rechaza_email_duplicado(servidor):
    base, _ = servidor
    _pedir(f'{base}/api/registro', 'POST', {'nombre': 'Ana', 'email': 'ana@test.com', 'password': '123456'})
    status, _ = _pedir(f'{base}/api/registro', 'POST', {'nombre': 'Ana', 'email': 'ana@test.com', 'password': '654321'})
    assert status == 409


def test_registro_rechaza_campos_faltantes(servidor):
    base, _ = servidor
    status, _ = _pedir(f'{base}/api/registro', 'POST', {'nombre': 'Ana', 'email': '', 'password': '123456'})
    assert status == 400


def test_registro_rechaza_password_corta(servidor):
    base, _ = servidor
    status, _ = _pedir(f'{base}/api/registro', 'POST', {'nombre': 'Ana', 'email': 'x@test.com', 'password': '123'})
    assert status == 400


def test_login_credenciales_correctas_e_incorrectas(servidor):
    base, _ = servidor
    _pedir(f'{base}/api/registro', 'POST', {'nombre': 'Ana', 'email': 'ana@test.com', 'password': 'correcta1'})

    status_ok, _ = _pedir(f'{base}/api/login', 'POST', {'email': 'ana@test.com', 'password': 'correcta1'})
    assert status_ok == 200

    status_mal, _ = _pedir(f'{base}/api/login', 'POST', {'email': 'ana@test.com', 'password': 'incorrecta'})
    assert status_mal == 401


def test_login_usuario_inexistente(servidor):
    base, _ = servidor
    status, _ = _pedir(f'{base}/api/login', 'POST', {'email': 'nadie@test.com', 'password': 'lo-que-sea'})
    assert status == 401


def test_logout_invalida_la_sesion(servidor):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 1, rol='candidato')

    status, _ = _pedir(f'{base}/api/logout', 'POST', token=token)
    assert status == 200
    assert not any(s['token'] == token for s in fake_sb.store.get('sesiones', []))

    # el token ya no sirve para nada protegido
    status_favoritos, _ = _pedir(f'{base}/api/favoritos/1', 'GET', token=token)
    assert status_favoritos == 401


# ── autenticación: esto es lo que antes no existía ─────────────────────
# (cualquiera podía mandar un usuario_id/empleador_id suelto en el body y
# el backend le creía)

def test_endpoint_protegido_sin_token_da_401(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    status, _ = _pedir(f'{base}/api/postulaciones', 'POST', {'empleo_id': 100})
    assert status == 401


def test_endpoint_protegido_con_token_invalido_da_401(servidor):
    base, _ = servidor
    status, _ = _pedir(f'{base}/api/favoritos/1', 'GET', token='esto-no-es-un-token-real')
    assert status == 401


def _sesiones_que_fallan(monkeypatch, fake_sb, veces):
    """Las primeras `veces` consultas a `sesiones` explotan como un corte de red."""
    tabla_original = fake_sb.table
    restantes = [veces]

    def table(nombre):
        if nombre == 'sesiones' and restantes[0] > 0:
            restantes[0] -= 1
            raise ConnectionError('Server disconnected')
        return tabla_original(nombre)

    monkeypatch.setattr(fake_sb, 'table', table)


def test_si_la_base_no_responde_da_503_y_no_cierra_la_sesion(servidor, monkeypatch):
    # Con 401 el front borra el token: un corte de red deslogueaba a gente
    # con la sesion valida.
    base, fake_sb = servidor
    token = _sesion(fake_sb, 1, rol='candidato')
    _sesiones_que_fallan(monkeypatch, fake_sb, veces=99)

    status, cuerpo = _pedir(f'{base}/api/favoritos/1', 'GET', token=token)
    assert status == 503
    assert 'sesión' in cuerpo['error']


def test_un_error_interno_no_le_muestra_el_detalle_al_navegador(servidor, monkeypatch, capsys):
    # El texto de una excepcion de la base puede traer tablas, columnas o
    # datos: va al log del servidor, no a la respuesta.
    base, fake_sb = servidor

    def table(nombre):
        raise RuntimeError('relation "empleos" detalle-secreto-de-la-base')

    monkeypatch.setattr(fake_sb, 'table', table)

    status, cuerpo = _pedir(f'{base}/api/empleos')
    assert status == 500
    assert 'detalle-secreto' not in json.dumps(cuerpo)
    assert cuerpo['error'].startswith('Algo falló')
    assert 'detalle-secreto-de-la-base' in capsys.readouterr().out


def _favoritos_con_insert_que_falla(monkeypatch, fake_sb, mensaje):
    """El fake no aplica indices unicos: simula la respuesta de Postgres."""
    tabla_original = fake_sb.table

    class InsertQueFalla:
        def insert(self, _payload):
            return self

        def execute(self):
            raise Exception(mensaje)

    monkeypatch.setattr(fake_sb, 'table', lambda n: InsertQueFalla() if n == 'favoritos' else tabla_original(n))


def test_guardar_una_oferta_que_ya_estaba_guardada_no_es_error(servidor, monkeypatch):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 1, rol='candidato')
    _favoritos_con_insert_que_falla(
        monkeypatch, fake_sb,
        "{'code': '23505', 'message': 'duplicate key value violates unique constraint "
        "\"favoritos_usuario_id_empleo_id_key\"'}")

    status, cuerpo = _pedir(f'{base}/api/favoritos', 'POST', {'empleo_id': 100}, token=token)
    assert status == 200
    assert cuerpo['status'] == 'ya estaba'


def test_guardar_favorito_con_otro_error_sigue_siendo_error(servidor, monkeypatch):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 1, rol='candidato')
    _favoritos_con_insert_que_falla(monkeypatch, fake_sb, 'Server disconnected')

    status, _ = _pedir(f'{base}/api/favoritos', 'POST', {'empleo_id': 100}, token=token)
    assert status == 500


def test_un_corte_de_red_aislado_se_reintenta(servidor, monkeypatch):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 1, rol='candidato')
    _sesiones_que_fallan(monkeypatch, fake_sb, veces=1)

    status, _ = _pedir(f'{base}/api/favoritos/1', 'GET', token=token)
    assert status == 200


def test_no_puede_pisar_el_perfil_de_otro_usuario(servidor):
    base, fake_sb = servidor
    _sesion(fake_sb, 1, nombre='Ana')
    token_de_otro = _sesion(fake_sb, 2, nombre='Bruno')

    status, _ = _pedir(f'{base}/api/usuarios/1', 'PUT', {'nombre': 'Hackeado'}, token=token_de_otro)
    assert status == 403

    # el perfil de 1 sigue intacto
    usuario_1 = next(u for u in fake_sb.store['usuarios'] if u['id'] == 1)
    assert usuario_1['nombre'] == 'Ana'


def test_no_puede_ver_los_favoritos_de_otro_usuario(servidor):
    base, fake_sb = servidor
    token_de_otro = _sesion(fake_sb, 2)
    status, _ = _pedir(f'{base}/api/favoritos/1', 'GET', token=token_de_otro)
    assert status == 403


def test_id_en_el_body_ya_no_alcanza_para_postularse_como_otro(servidor):
    """Antes: mandar {"usuario_id": 999} en el body alcanzaba para
    postularse en nombre de cualquiera. Ahora la identidad sale del
    token, y el usuario_id del body (si se manda) se ignora."""
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    token = _sesion(fake_sb, 2)

    status, _ = _pedir(f'{base}/api/postulaciones', 'POST', {'usuario_id': 999, 'empleo_id': 100}, token=token)
    assert status == 201

    postulaciones = fake_sb.store.get('postulaciones', [])
    assert postulaciones[0]['usuario_id'] == 2  # el del token, no el 999 inventado


# ── postulaciones ─────────────────────────────────────────────────────

def test_no_puede_postularse_a_su_propia_oferta(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    token = _sesion(fake_sb, 1, rol='empleador')

    status, _ = _pedir(f'{base}/api/postulaciones', 'POST', {'empleo_id': 100}, token=token)
    assert status == 403


def test_no_puede_postularse_dos_veces_a_la_misma_oferta(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    token = _sesion(fake_sb, 2, rol='candidato')

    status1, _ = _pedir(f'{base}/api/postulaciones', 'POST', {'empleo_id': 100}, token=token)
    status2, _ = _pedir(f'{base}/api/postulaciones', 'POST', {'empleo_id': 100}, token=token)
    assert status1 == 201
    assert status2 == 409


def test_postulacion_falla_sin_empleo_id(servidor):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 2)
    status, _ = _pedir(f'{base}/api/postulaciones', 'POST', {}, token=token)
    assert status == 400


def test_solo_el_empleador_dueno_cambia_el_estado_de_una_postulacion(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    fake_sb.store['postulaciones'] = [{'id': 500, 'empleo_id': 100, 'usuario_id': 2, 'estado': 'enviado'}]

    token_ajeno = _sesion(fake_sb, 3, rol='empleador')
    status_ajeno, _ = _pedir(f'{base}/api/postulaciones/500', 'PUT', {'estado': 'visto'}, token=token_ajeno)
    assert status_ajeno == 403

    token_dueno = _sesion(fake_sb, 1, rol='empleador')
    status_dueno, _ = _pedir(f'{base}/api/postulaciones/500', 'PUT', {'estado': 'visto'}, token=token_dueno)
    assert status_dueno == 200


# ── dueño de la oferta (empleos) ──────────────────────────────────────

def test_solo_el_dueno_puede_editar_su_oferta(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1, 'puesto': 'Cocinero'}]
    token_ajeno = _sesion(fake_sb, 2, rol='empleador')
    token_dueno = _sesion(fake_sb, 1, rol='empleador')

    status_ajeno, _ = _pedir(f'{base}/api/empleos/100', 'PUT', {'empleador_id': 2, 'puesto': 'Hackeado'}, token=token_ajeno)
    assert status_ajeno == 403

    status_dueno, data = _pedir(f'{base}/api/empleos/100', 'PUT', {'empleador_id': 1, 'puesto': 'Cocinero Senior'}, token=token_dueno)
    assert status_dueno == 200
    assert data['empleo']['puesto'] == 'Cocinero Senior'


def test_solo_el_dueno_puede_borrar_su_oferta(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [{'id': 100, 'empleador_id': 1}]
    token_ajeno = _sesion(fake_sb, 2, rol='empleador')
    token_dueno = _sesion(fake_sb, 1, rol='empleador')

    status_ajeno, _ = _pedir(f'{base}/api/empleos/100', 'DELETE', token=token_ajeno)
    assert status_ajeno == 403

    status_dueno, _ = _pedir(f'{base}/api/empleos/100', 'DELETE', token=token_dueno)
    assert status_dueno == 200


def test_solo_empleadores_pueden_publicar_ofertas(servidor):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 5, rol='candidato')
    status, _ = _pedir(f'{base}/api/empleos', 'POST', {'puesto': 'Test'}, token=token)
    assert status == 403


def test_empleador_id_en_el_body_no_permite_publicar_como_otro(servidor):
    """Antes: mandar {"empleador_id": 1} alcanzaba para publicar en nombre
    de ese empleador aunque el request lo hiciera cualquier otra cuenta."""
    base, fake_sb = servidor
    _sesion(fake_sb, 1, rol='empleador')  # empleador real, no autenticado en este request
    token_atacante = _sesion(fake_sb, 2, rol='empleador')

    status, data = _pedir(f'{base}/api/empleos', 'POST', {'empleador_id': 1, 'puesto': 'Test'}, token=token_atacante)
    assert status == 201
    assert data['empleador_id'] == 2  # quedó a nombre de quien hizo el request, no del id inventado


# ── casos generales ───────────────────────────────────────────────────

def test_endpoint_inexistente_devuelve_404(servidor):
    base, _ = servidor
    status, _ = _pedir(f'{base}/api/no-existe', 'GET')
    assert status == 404


def test_json_invalido_devuelve_400(servidor):
    base, _ = servidor
    req = urllib.request.Request(
        f'{base}/api/registro', data=b'esto no es json',
        method='POST', headers={'Content-Type': 'application/json'},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            status = resp.status
    except urllib.error.HTTPError as e:
        status = e.code
    assert status == 400


def test_listar_empleos_activos_es_publico(servidor):
    base, fake_sb = servidor
    fake_sb.store['empleos'] = [
        {'id': 1, 'activo': True, 'fecha_publicacion': '2026-01-01'},
        {'id': 2, 'activo': False, 'fecha_publicacion': '2026-01-02'},
    ]
    status, data = _pedir(f'{base}/api/empleos', 'GET')
    assert status == 200
    assert [e['id'] for e in data] == [1]


def test_los_avisos_de_grupos_vencen_a_los_30_dias_y_los_de_empleadores_no():
    from datetime import datetime, timezone
    ahora = datetime(2026, 10, 29, tzinfo=timezone.utc)
    empleos = [
        {'id': 1, 'fuente': 'parser', 'fecha_publicacion': '2026-10-20T10:00:00+00:00'},
        {'id': 2, 'fuente': 'parser', 'fecha_publicacion': '2026-09-01T10:00:00+00:00'},
        {'id': 3, 'fuente': 'empleador', 'fecha_publicacion': '2026-09-01T10:00:00+00:00'},
        {'id': 4, 'fuente': 'parser', 'fecha_publicacion': None},
    ]
    assert [e['id'] for e in main.vigentes(empleos, ahora)] == [1, 3, 4]


def test_registrar_contacto_es_publico_y_valida_el_canal(servidor):
    base, fake_sb = servidor
    assert _pedir(f'{base}/api/contactos', 'POST', {'empleo_id': 5, 'canal': 'whatsapp'})[0] == 200
    assert _pedir(f'{base}/api/contactos', 'POST', {'empleo_id': 5, 'canal': 'sms'})[0] == 400
    assert _pedir(f'{base}/api/contactos', 'POST', {'canal': 'email'})[0] == 400
    fila, = fake_sb.store['contactos']
    assert fila['canal'] == 'whatsapp' and fila['usuario_id'] is None and fila['empleo_id'] == 5


def test_registrar_contacto_guarda_quien_fue_si_hay_sesion(servidor):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 9, nombre='Ana')
    _pedir(f'{base}/api/contactos', 'POST', {'empleo_id': 5, 'canal': 'email'}, token=token)
    assert fake_sb.store['contactos'][0]['usuario_id'] == 9


# ── me gusta en ofertas de otras fuentes ─────────────────────────────

def test_favoritos_externos_guardar_listar_y_quitar(servidor):
    base, fake_sb = servidor
    token = _sesion(fake_sb, 3, nombre='Ana')
    assert _pedir(f'{base}/api/favoritos-externos', 'POST', {'oferta_id': 7})[0] == 401
    assert _pedir(f'{base}/api/favoritos-externos', 'POST', {'oferta_id': 7}, token=token)[0] == 201
    assert _pedir(f'{base}/api/favoritos-externos', 'POST', {}, token=token)[0] == 400
    fila, = fake_sb.store['favoritos_externos']
    assert fila == {'usuario_id': 3, 'oferta_id': 7, 'id': 1}

    fila['ofertas_externas'] = {'id': 7, 'puesto': 'Moza'}   # el join que resuelve Supabase
    status, datos = _pedir(f'{base}/api/favoritos-externos', token=token)
    assert status == 200 and datos == [{'id': 7, 'puesto': 'Moza'}]

    assert _pedir(f'{base}/api/favoritos-externos/7', 'DELETE', token=token)[0] == 200
    assert fake_sb.store['favoritos_externos'] == []


def test_no_se_puede_borrar_el_favorito_externo_de_otro(servidor):
    base, fake_sb = servidor
    fake_sb.store['favoritos_externos'] = [{'id': 1, 'usuario_id': 3, 'oferta_id': 7}]
    otro = _sesion(fake_sb, 4, nombre='Beto')
    _pedir(f'{base}/api/favoritos-externos/7', 'DELETE', token=otro)
    assert len(fake_sb.store['favoritos_externos']) == 1
