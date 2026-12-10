-- unique_imagen_url hacia unica la imagen sola, por lo que un flyer que
-- publica varios puestos ("Implementacion", "Repositor", ...) solo podia
-- guardar el primero: los demas fallaban con duplicate key y el parser los
-- descartaba como "Ya existe". Visto el 2026-10-03 procesando el export del
-- 22/9 al 2/10.
--
-- Los duplicados reales siguen bloqueados por los indices mas especificos:
--   unique_oferta_telefono (puesto, contacto_telefono)
--   unique_oferta_imagen   (puesto, imagen_url)  -- sin telefono
-- asi que solo se deja pasar a puestos distintos del mismo flyer.

drop index if exists unique_imagen_url;
