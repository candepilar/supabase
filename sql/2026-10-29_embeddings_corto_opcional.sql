-- La representación corta y la completa se calculan por separado
-- (matching.py::_embeddings_corto / _embeddings_completo). Si un aviso nuevo
-- se pedía primero en su versión completa (perfil con CV o búsqueda larga),
-- la fila se creaba sin texto_corto_hash y el NOT NULL la rechazaba: esas
-- recomendaciones fallaban. Las dos representaciones pasan a ser opcionales;
-- el código ya trata un vector NULL como "falta calcular".
alter table public.empleo_embeddings alter column texto_corto_hash drop not null;
alter table public.empleo_embeddings alter column embedding_corto drop not null;
