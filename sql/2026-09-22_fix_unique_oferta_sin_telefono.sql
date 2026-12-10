-- unique_oferta_sin_telefono hacia unico el puesto solo (sin telefono),
-- por lo que la primera oferta con un titulo generico ("Cocinero",
-- "Vendedor", etc.) bloqueaba para siempre cualquier otra oferta distinta
-- que compartiera ese mismo titulo -- el parser detecto 111 ofertas y solo
-- guardo 3. Lo reemplazamos por una clave mas especifica: puesto + el
-- texto/imagen original del aviso, que sigue evitando reprocesar el mismo
-- mensaje dos veces sin bloquear avisos genuinamente distintos.

drop index if exists unique_oferta_sin_telefono;

create unique index unique_oferta_texto
  on public.empleos (puesto, mensaje_original)
  where contacto_telefono is null and mensaje_original is not null;

create unique index unique_oferta_imagen
  on public.empleos (puesto, imagen_url)
  where contacto_telefono is null and imagen_url is not null;
