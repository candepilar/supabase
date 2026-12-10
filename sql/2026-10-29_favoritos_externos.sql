-- "Me gusta" en las ofertas de otras fuentes. Aparte de `favoritos` porque
-- esa apunta a `empleos`. Cuando una oferta externa vence y se borra, su
-- favorito se va con ella.
create table if not exists public.favoritos_externos (
  id bigint generated always as identity primary key,
  usuario_id integer not null,
  oferta_id bigint not null references public.ofertas_externas(id) on delete cascade,
  created_at timestamptz not null default now(),
  unique (usuario_id, oferta_id)
);
alter table public.favoritos_externos enable row level security;
