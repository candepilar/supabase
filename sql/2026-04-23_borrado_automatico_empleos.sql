-- Borrado automático de empleos con más de 30 días.
-- Ejecutar en el SQL editor de Supabase.
-- Requiere que pg_cron esté habilitado (Extensions → pg_cron).

SELECT cron.schedule(
  'borrar-empleos-viejos',
  '0 3 * * *',
  $$
    DELETE FROM public.empleos
    WHERE fuente = 'parser'
      AND fecha_publicacion < now() - interval '30 days';
  $$
);
