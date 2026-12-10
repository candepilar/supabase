-- Ofertas de otros portales (Computrabajo, ZonaJobs, Bumeran, Indeed, sitios
-- oficiales) que trae buscador_web.actualizar_portales cada 2 días. Van en
-- una tabla aparte de `empleos` para no mezclarlas con las de Senda: no
-- tienen contacto propio, se postula en el portal original (url).
create table if not exists public.ofertas_externas (
  id bigint generated always as identity primary key,
  url text not null unique,
  puesto text not null,
  empresa text,
  ubicacion text,
  publicada text,
  fecha_publicacion date not null,
  resumen text,
  fuente text not null,
  confianza text not null,
  rubro text,
  actualizada_at timestamptz not null default now(),
  created_at timestamptz not null default now()
);
create index if not exists idx_ofertas_externas_fecha on public.ofertas_externas (fecha_publicacion);
alter table public.ofertas_externas enable row level security;
