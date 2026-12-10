-- Suscripciones a notificaciones push del navegador (Web Push API).
-- Un usuario puede tener varias (un dispositivo/navegador por fila).
CREATE TABLE IF NOT EXISTS public.push_subscriptions (
    id          bigserial PRIMARY KEY,
    usuario_id  bigint NOT NULL REFERENCES public.usuarios(id) ON DELETE CASCADE,
    endpoint    text NOT NULL,
    p256dh      text NOT NULL,
    auth        text NOT NULL,
    user_agent  text,
    creado_en   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT push_subscriptions_endpoint_key UNIQUE (endpoint)
);

CREATE INDEX IF NOT EXISTS idx_push_subscriptions_usuario_id
ON public.push_subscriptions (usuario_id);

ALTER TABLE public.push_subscriptions ENABLE ROW LEVEL SECURITY;
