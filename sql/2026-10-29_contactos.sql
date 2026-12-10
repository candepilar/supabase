-- Cada toque en "Contactar por WhatsApp" o "Enviar email" de una oferta.
-- Es la métrica de uso real de Senda: las ofertas de los grupos no tienen
-- postulación, la gente contacta directo, y eso antes no quedaba en ningún lado.
create table if not exists public.contactos (
  id bigint generated always as identity primary key,
  empleo_id integer references public.empleos(id) on delete set null,
  usuario_id integer,
  canal text not null check (canal in ('whatsapp', 'email')),
  created_at timestamptz not null default now()
);
create index if not exists idx_contactos_created_at on public.contactos (created_at);
alter table public.contactos enable row level security;
