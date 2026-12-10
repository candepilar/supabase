-- Importación automática de exportaciones de WhatsApp (importar_exportaciones.py).
-- Hasta qué mensaje se procesó cada grupo, y qué archivos de Drive ya se vieron.
-- RLS activado y sin políticas: sólo las usa el backend con la clave de servicio.

create table if not exists public.importaciones_whatsapp (
  grupo              text primary key,
  ultimo_mensaje     timestamptz not null,
  actualizado        timestamptz not null default now(),
  ofertas_ultima_vez integer not null default 0
);
comment on table public.importaciones_whatsapp is
  'Por grupo de WhatsApp: fecha del último mensaje ya procesado. Cada export trae todo el historial; se analizan sólo los mensajes posteriores.';

create table if not exists public.importaciones_archivos (
  id        text primary key,           -- id del archivo en Google Drive
  nombre    text not null,
  grupo     text,
  procesado timestamptz not null default now(),
  resumen   jsonb
);
comment on table public.importaciones_archivos is
  'Exportaciones de Drive ya procesadas, para no repetirlas aunque no se hayan podido mover a Procesados.';

alter table public.importaciones_whatsapp enable row level security;
alter table public.importaciones_archivos enable row level security;

-- Punto de partida: la última carga manual de «Clasificados Gowther» fue el 03/10/2026.
-- Se arranca un día antes; lo que ya estaba publicado lo frena el índice único.
insert into public.importaciones_whatsapp (grupo, ultimo_mensaje)
values ('Clasificados Gowther', '2026-10-02 00:00:00-03')
on conflict (grupo) do nothing;
