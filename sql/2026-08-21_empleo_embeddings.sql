-- Cache persistente de embeddings de empleos: evita recalcular con el
-- modelo (fastembed/ONNX) en cada arranque en frío del backend en Render,
-- que se comía la RAM/CPU del plan free y hacía caer la instancia.
-- Ver matching.py::_obtener_embeddings.
create table public.empleo_embeddings (
  empleo_id integer primary key references public.empleos(id) on delete cascade,
  texto_corto_hash text not null,
  embedding_corto double precision[] not null,
  texto_completo_hash text,
  embedding_completo double precision[],
  updated_at timestamptz not null default now()
);

alter table public.empleo_embeddings enable row level security;
