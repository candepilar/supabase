# Senda

Plataforma de búsqueda y publicación de empleos, con frontend React/Vite y una
API Python que usa Supabase.

## Requisitos

- Node.js 20 o superior
- Python 3.10 o superior
- Una instancia de Supabase

## Instalación

```powershell
npm install
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copia `.env.example` a `.env` y completa las variables necesarias. El archivo
`.env` está ignorado por Git y no debe subirse al repositorio.

Variables principales:

- `SUPABASE_URL` y `SUPABASE_KEY`: conexión del backend con Supabase.
- `VITE_API_URL`: URL pública del backend; déjala vacía para desarrollo local.
- `GOOGLE_CLIENT_ID` y `VITE_GOOGLE_CLIENT_ID`: autenticación con Google.
- `VITE_CARTO_API_KEY`: clave para los mapas de CARTO.
- `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` y `VAPID_CONTACT_EMAIL`: notificaciones push.

## Desarrollo

En una terminal inicia la API:

```powershell
python main.py
```

En otra terminal inicia Vite:

```powershell
npm run dev
```

La interfaz queda disponible en la URL que muestre Vite (normalmente
`http://localhost:5173`).

## Validaciones

```powershell
npm run lint
npm run build
python -m pytest -q
```

La suite actual cubre la API y el matching. Los archivos de conversaciones de
WhatsApp se mantienen fuera del control de versiones porque pueden contener
datos personales.

## Render

El servicio está configurado actualmente con el plan `free`. Render puede
suspenderlo cuando no recibe tráfico; la primera solicitud posterior tarda más
porque debe iniciar Python y cargar las dependencias. El servidor usa
procesamiento concurrente y la lista pública de empleos tiene una cache HTTP
breve para reducir consultas repetidas. Para eliminar los arranques en frío de
forma garantizada hay que mantener el servicio activo con un plan de pago.
Además, las dependencias pesadas de matching, lectura de CV, análisis de flyers
y notificaciones se cargan de forma diferida: el endpoint `/health` y las rutas
básicas no esperan a inicializarlas.

## Avisos desde la tablet (lectura de notificaciones)

Una tablet Android con WhatsApp vinculado a la cuenta de Cande lee las
notificaciones del grupo con [MacroDroid](https://www.macrodroid.com) y se las
manda a `POST /avisos/notificacion` (`avisos_tablet.py`). Sólo lee: no manda
nada a WhatsApp, así que no hay riesgo de bloqueo del número. Cada aviso
aparece en Senda unos segundos después de llegar al grupo. Los flyers no vienen
en la notificación: por ahora sólo texto.

Backend, una sola vez:

1. Generar una clave: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Cargar en Render `AVISOS_CLAVE` (esa clave), `ANTHROPIC_API_KEY` y
   `AVISOS_GRUPOS` con el nombre del grupo (o una parte). Es obligatorio:
   vacío no se acepta ningún grupo, así un chat personal nunca llega a Senda.

Tablet:

1. Instalar WhatsApp, elegir *Vincular a una cuenta existente* y escanear el
   QR desde el iPhone (*Configuración > Dispositivos vinculados*). El iPhone
   tiene que usarse al menos una vez cada 14 días o WhatsApp desvincula la
   tablet.
2. El grupo no puede estar silenciado (sin notificación no hay nada que leer).
3. Instalar MacroDroid y darle acceso a las notificaciones. En *Ajustes >
   Batería*, sacarle la optimización de batería a MacroDroid (y a WhatsApp)
   para que Android no los cierre. Dejar la tablet enchufada y con wifi.
4. Crear una macro:
   - **Disparador:** *Notificación recibida* → app WhatsApp → texto
     *Cualquiera*. En las opciones, filtrar por título que contenga el nombre
     del grupo.
   - **Acción:** *Solicitud HTTP*
     - Método `POST`, URL `https://<backend en Render>/avisos/notificacion`
     - Parámetro de consulta `grupo` = `[notification_title]`
     - Encabezado `X-Senda-Clave` = la clave
     - Cuerpo: tipo `text/plain`, contenido `[notification]`
     - Tiempo de espera: 90 s (si Render está dormido tarda ~1 minuto en
       despertar).
5. Probar mandando un aviso al grupo y mirar los logs de Render
   (`[tablet] ...`).

El backend descarta resúmenes («3 mensajes nuevos»), fotos sin texto, llamadas
y textos ya vistos antes de llamar a Claude, y los índices únicos de `empleos`
frenan los repetidos.

## Avisos del grupo por Green API (texto y flyers)

El WhatsApp Business de la tablet se vincula a una instancia de Green API,
como un WhatsApp Web. Green API le manda a Senda cada mensaje que entra, y
`green_api.py` publica los avisos del grupo: el texto con el mismo parser que
la tablet y los flyers leyéndolos con `analizar_flyer.py`. Reemplaza a
MacroDroid, que sólo veía el texto de las notificaciones.

1. En console.green-api.com, crear una instancia Developer (gratis, hasta 3
   chats) y escanear el QR desde WhatsApp Business → Dispositivos vinculados.
2. En Render tienen que estar `AVISOS_CLAVE`, `AVISOS_GRUPOS` (parte del nombre
   del grupo, por ejemplo `Gowther`) y `ANTHROPIC_API_KEY`. Son las mismas que
   usa la tablet.
3. En la configuración de la instancia:
   - URL del webhook: `https://sandbox-czro.onrender.com/avisos/green`
   - Token del webhook (`webhookUrlToken`): el valor de `AVISOS_CLAVE`.
   - Recibir notificaciones de mensajes entrantes (`incomingWebhook`): sí. Las
     demás notificaciones se pueden apagar.
4. Probar con un aviso de otra persona en el grupo y mirar los logs de Render:
   aparece `[green] texto de ...` o `[green] imagen de ...`.

Se ignora todo lo que no sea un mensaje entrante de un grupo habilitado. Si
Render está dormido, Green API reintenta cada minuto hasta 24 horas; los
reintentos y los flyers reenviados se reconocen para no pagarle a Claude dos
veces. Green API es una vía no oficial: usar el número de la tablet, nunca uno
personal.

## Número de WhatsApp

Senda tiene un número propio con la Cloud API de Meta (`whatsapp_bot.py`).
Quien le reenvía un aviso de texto o un flyer recibe la respuesta con lo que
quedó publicado. La API oficial no lee grupos, así que los avisos de los grupos
llegan cuando alguien se los reenvía al número; `parser_whatsapp.py` sigue
sirviendo para cargar un export completo.

Configuración, una sola vez:

1. En [developers.facebook.com](https://developers.facebook.com) crear una app
   de tipo *Business* y agregarle el producto **WhatsApp**. Meta da un número
   de prueba gratis que puede escribirle hasta a 5 números verificados.
2. En *WhatsApp > Configuración*, webhook:
   - URL de devolución: `https://<backend en Render>/webhook/whatsapp`
   - Token de verificación: el mismo valor que `WHATSAPP_VERIFY_TOKEN`
   - Suscribirse al campo `messages`.
3. Cargar en Render `WHATSAPP_TOKEN`, `WHATSAPP_APP_SECRET`,
   `WHATSAPP_VERIFY_TOKEN`, `ANTHROPIC_API_KEY` y, si se quiere limitar quién
   publica, `WHATSAPP_REMITENTES` (ver `.env.example`).
4. Para el número definitivo: una línea que no esté usando la app de
   WhatsApp, agregada en *WhatsApp > Configuración de la API*, y un token
   permanente de un usuario del sistema en el Business Manager (el token de la
   página de prueba vence a las 24 h).

Responder a quien escribió primero (dentro de las 24 h) no tiene costo para
Meta. Si Render está dormido, Meta reintenta el webhook hasta que el servidor
arranca; los mensajes repetidos se descartan por id y por los índices únicos
de `empleos`.
