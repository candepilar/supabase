-- Permite a un empleador pausar/reactivar sus ofertas sin borrarlas.
ALTER TABLE public.empleos
ADD COLUMN IF NOT EXISTS activo boolean NOT NULL DEFAULT true;

CREATE INDEX IF NOT EXISTS idx_empleos_activo
ON public.empleos (activo);
