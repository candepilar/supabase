-- Agrega coordenadas geograficas para ofertas laborales parseadas.
ALTER TABLE public.empleos
ADD COLUMN IF NOT EXISTS latitud double precision,
ADD COLUMN IF NOT EXISTS longitud double precision;

-- Validaciones basicas de rango geodesico.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'empleos_latitud_rango_chk'
  ) THEN
    ALTER TABLE public.empleos
    ADD CONSTRAINT empleos_latitud_rango_chk
    CHECK (latitud IS NULL OR (latitud >= -90 AND latitud <= 90));
  END IF;
END $$;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conname = 'empleos_longitud_rango_chk'
  ) THEN
    ALTER TABLE public.empleos
    ADD CONSTRAINT empleos_longitud_rango_chk
    CHECK (longitud IS NULL OR (longitud >= -180 AND longitud <= 180));
  END IF;
END $$;

-- Indice opcional para futuras busquedas por cercania simple.
CREATE INDEX IF NOT EXISTS idx_empleos_latitud_longitud
ON public.empleos (latitud, longitud);
