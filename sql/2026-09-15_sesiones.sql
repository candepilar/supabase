-- Autenticación real: antes el token de login/registro se generaba pero
-- nunca se guardaba en ningún lado, así que ningún endpoint podía
-- verificarlo -- cualquiera podía actuar como cualquier usuario con solo
-- mandar su id en el body de un request. Ver main.py::crear_sesion y
-- MiServidor._usuario_autenticado / _requerir_auth.
create table public.sesiones (
  token text primary key,
  usuario_id integer not null references public.usuarios(id) on delete cascade,
  creado_en timestamptz not null default now()
);

create index sesiones_usuario_id_idx on public.sesiones(usuario_id);

alter table public.sesiones enable row level security;
