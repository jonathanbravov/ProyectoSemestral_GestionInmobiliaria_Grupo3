# SWGI — Sistema Web de Gestión Inmobiliaria (Grupo 3)

Aplicación web para que propietarios y contadores gestionen propiedades, contratos, movimientos financieros e inventario, con lectura asistida de facturas y comprobantes mediante IA.

Python 3.12 · Django 5.2 · PostgreSQL 17 · Nginx · Docker Compose.
Implementa lo descrito en el SRS, el DAS y el DADS (`docs/`), con el modelo lógico y físico de `database/` y `db/`.

**Alcance de este paquete: Incremento 1 (entrega parcial).** Incluye propiedades, contratos, personas externas, movimientos, inventario y usuarios y roles. No incluye visitas, plataformas, terminación de contratos, liquidaciones y comisiones, ni reportes y cierre de período (Incremento 2). El esquema de la base de datos ya contiene las tablas del Incremento 2, pero esta entrega no habilita sus pantallas ni sus procesos. El mapa de requisitos está en `INCREMENTOS.md`.

## Contenido

1. [Estado y verificación](#1-estado-y-verificación)
2. [Ejecutar con Docker (recomendado)](#2-ejecutar-con-docker-recomendado)
3. [Ejecutar sin Docker](#3-ejecutar-sin-docker)
4. [Configuración (`.env`)](#4-configuración-env)
5. [Lectura de documentos con IA (Gemini)](#5-lectura-de-documentos-con-ia-gemini)
6. [Correo y avisos](#6-correo-y-avisos)
7. [Actualizar una instalación existente](#7-actualizar-una-instalación-existente)
8. [Cómo se usa](#8-cómo-se-usa)
9. [Arquitectura y estructura del proyecto](#9-arquitectura-y-estructura-del-proyecto)
10. [Pruebas](#10-pruebas)
11. [Comandos útiles](#11-comandos-útiles)
12. [Supuestos y huecos del modelo](#12-supuestos-y-huecos-del-modelo)

## 1. Estado y verificación

**Versión:** 1.2.0 (16/12/2026). El esquema de la base de datos es el modelo lógico «Respaldo»: **40 tablas**. El detalle de la adaptación está en `ACTUALIZAR_MODELO_RESPALDO.md`.

| Verificación | Resultado | Cuándo |
|---|---|---|
| Pruebas de lógica (`python -m pytest -q tests`) | 140 aprobadas | 19/12/2026, sobre este código |
| Pruebas Django (`tests_django`) | 257 aprobadas en PostgreSQL 16 y en PostgreSQL 17.12 (E-RV-08) | 13/12/2026 |
| `db/pruebas_integridad.sql` | 44 comprobaciones aprobadas en una base nueva de PostgreSQL 17.12 (E-RV-08) | 13/12/2026 |
| `python manage.py cotejar_esquema` | 32 tablas y 173 columnas sin diferencias (E-RV-08) | 13/12/2026 |

**Documentación del proyecto** (en `docs/`): SRS, DAS, DADS, acta de inicio, acta de validación, RV (`docs/verificacion/Grupo3_RV.docx`) y RVAL. Los diagramas están en `modelos/` (casos de uso, dominio, componentes, contexto, despliegue, actividades, secuencia, interfaces) y los modelos de datos en `database/` (modelo lógico y modelo entidad–relación en draw.io).

## 2. Ejecutar con Docker (recomendado)

Docker inicia PostgreSQL, Django y Nginx en tres contenedores y crea la base de datos solo. No hay que instalar Python ni PostgreSQL.

**Requisitos:** Git y Docker (Docker Desktop en Windows; Docker Engine con el plugin Compose en Ubuntu). Compruébelos con `git --version` y `docker compose version`. En Windows, Docker Desktop debe estar **abierto y en ejecución**.

**1. Descargar el proyecto.**

```bash
git clone --config core.autocrlf=false https://github.com/jonathanbravov/ProyectoSemestral_GestionInmobiliaria_Grupo3.git
cd ProyectoSemestral_GestionInmobiliaria_Grupo3
```

La opción `core.autocrlf=false` importa en Windows: evita que Git convierta los saltos de línea de `deploy/backend-entrypoint.sh`, que con saltos de línea de Windows no arranca dentro del contenedor. Si descarga el ZIP en lugar de clonar, extraiga y entre a la carpeta que contiene `docker-compose.yml`.

**2. Crear el `.env`** (debe quedar en la misma carpeta que `docker-compose.yml`). Complete como mínimo `DB_PASSWORD` y `DJANGO_SECRET_KEY`; el resto de variables está en la [sección 4](#4-configuración-env).

Windows (PowerShell):
```powershell
Copy-Item .env.example .env
notepad .env
```
Ubuntu:
```bash
cp .env.example .env
nano .env
```

**3. Arrancar.** La primera vez descarga imágenes y construye el backend; puede tardar varios minutos.

```bash
docker compose up -d --build
```

**4. Comprobar que está en marcha.**

```bash
docker compose ps
```

Deben aparecer `db` (healthy), `backend` y `frontend` en estado *Up* o *running*. Si el backend se reinicia, vea el motivo con `docker compose logs backend`.

**5. Cargar datos de demostración** (opcional, no usar en producción):

```bash
docker compose exec backend python manage.py seed_demo
```

**6. Abrir** <http://127.0.0.1:8080> e iniciar sesión.

En Ubuntu escriba `sudo` antes de cada comando `docker` si su usuario no está en el grupo `docker`.

**Cuentas de demostración** (solo con `seed_demo`). Se inicia sesión con el correo o con el nombre de usuario. La contraseña es el valor de `SEED_PASSWORD` del `.env`

| Rol | Correo | Usuario |
|---|---|---|
| Propietario | `propietario@swgi.test` | `laura.mendoza` |
| Contador/Asistente | `contador@swgi.test` | `carlos.vera` |
| Administrador del sistema | `admin@swgi.test` | `admin` |

**Usuarios reales.** Cualquier persona puede registrarse desde «Crear una cuenta» (Propietario o Contador/asistente); para desactivar el registro público ponga `SWGI_REGISTRO_ABIERTO=0`. El administrador del sistema se crea por consola:

```bash
docker compose exec backend python manage.py crear_usuario correo@dominio.com "Nombre" "Administrador del sistema" --password '...'
```

Los roles válidos son tres: Propietario, Contador/Asistente y Administrador del sistema. El administrador externo es un contacto sin cuenta.

**Vincular un contador.** El propietario abre «Acceso de contadores», escribe el correo de una cuenta de contador ya registrada y pulsa «Autorizar acceso». El contador abre «Elegir propietario» y pulsa «Gestionar». Cada propietario autoriza o revoca su acceso.

**Uso diario**

```bash
docker compose down          # apaga; los datos se conservan en los volúmenes pgdata y documentos
docker compose up -d         # vuelve a encender
docker compose logs -f backend   # ver los registros del sistema (Ctrl + C para salir)
docker compose down -v       # ¡borra la base de datos y los documentos!
```

Después de cambiar el `.env` o de actualizar el código, aplique con `docker compose up -d --build`.

**Problemas frecuentes con Docker**

| Qué pasa | Qué hacer |
|---|---|
| `Cannot connect to the Docker daemon` o `docker` no responde | Abra Docker Desktop y espere a que indique que está en ejecución. En Ubuntu: `sudo systemctl start docker`. |
| «Defina DB_PASSWORD en el archivo .env» | El `.env` no existe o no está junto a `docker-compose.yml`, o `DB_PASSWORD` está vacío. |
| El puerto 8080 está ocupado | Ponga otro valor en `SWGI_PUERTO` (por ejemplo `8081`), ejecute `docker compose up -d` y abra ese puerto. |
| Cambió `DB_PASSWORD` y el backend ya no entra a la base | PostgreSQL guarda la contraseña la primera vez que crea el volumen. Vuelva al valor original o, si no hay datos que conservar, ejecute `docker compose down -v` y arranque de nuevo. |
| El contenedor `backend` se reinicia sin parar y el log menciona `\r` o «no such file» | El script de arranque quedó con saltos de línea de Windows. Vuelva a clonar con `--config core.autocrlf=false`. |
| «Bad Request (400)» o error CSRF al entrar por un dominio o por la IP de la máquina | Agregue el nombre a `DJANGO_ALLOWED_HOSTS` y, si usa HTTPS, a `DJANGO_CSRF_TRUSTED_ORIGINS` (ver «Servidor con Apache2»). |
| La IA no lee los documentos | Ver la [sección 5](#5-lectura-de-documentos-con-ia-gemini). |

**Servidor con Apache2.** Apache sigue en los puertos 80/443 y no se modifica el resto del sitio: agregue un VirtualHost que reenvíe a `127.0.0.1:8080` (ejemplo en `deploy/apache-swgi.conf.example`). Con HTTPS ponga `DJANGO_HTTPS=1` y `DJANGO_CSRF_TRUSTED_ORIGINS=https://su-dominio` en `.env`.

**Paquetes por incremento.** Con `SWGI_INCREMENTO=1` el menú muestra Rentabilidad (inicio), Propiedades, Contratos (con la pestaña Inquilinos y administradores), Movimientos (con la pestaña Categorías) e Inventario; el administrador ve además Usuarios y roles, Catálogos, Soporte y Correo y avisos. Las pantallas de Incremento 2 solo se activan con `SWGI_INCREMENTO=2` y su carpeta existente en el paquete del Incremento 2.

## 3. Ejecutar sin Docker

Sirve para desarrollar o para equipos donde no se puede usar Docker. Usted instala PostgreSQL y Python, y arranca Django directamente.

**Requisitos:** Git, **PostgreSQL 16 o 17** y **Python 3.12** (la versión con la que se probó). El sistema necesita su propia base de datos PostgreSQL; no funciona con SQLite.

**1. Descargar el proyecto** (igual que en la sección 2) y abrir una terminal en la carpeta que contiene `docker-compose.yml`. A esa carpeta la llamamos «raíz».

**2. Instalar PostgreSQL y crear la base de datos.**

* Windows: instale PostgreSQL desde <https://www.postgresql.org/download/windows/>. Anote la contraseña del usuario `postgres` y el puerto (5432 por defecto; si usa otro, anótelo, lo necesitará en `DB_PORT`). Abra «SQL Shell (psql)» o PowerShell con `psql` en el PATH (por ejemplo `C:\Program Files\PostgreSQL\17\bin`).
* Ubuntu: `sudo apt install postgresql` y entre con `sudo -u postgres psql`.

En `psql`, cree el usuario y la base (elija su propia contraseña y use la misma en `DB_PASSWORD`):

```sql
CREATE USER swgi WITH PASSWORD 'su_clave';
CREATE DATABASE inmobiliaria OWNER swgi;
\q
```

**3. Cargar el esquema** (desde la raíz). El script crea las 40 tablas y los datos iniciales (roles, estados, categorías, catálogos). **Borra las tablas del proyecto si ya existen**, así que úselo solo en una base nueva.

```bash
psql -U swgi -h localhost -p 5432 -d inmobiliaria -f db/Modelo_Fisico_PostgreSQL_Inmobiliaria.sql
```

**4. Preparar Python.** Dentro de `backend`:

Windows (PowerShell):
```powershell
cd backend
py -3.12 -m venv venv
venv\Scripts\Activate.ps1          # si PowerShell lo bloquea: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements.txt
```
Ubuntu:
```bash
cd backend
sudo apt install python3-venv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**5. Variables de entorno.** Django **no lee el archivo `.env` por sí mismo** (lo hace Docker): hay que cargar las variables en la terminal. Cree el `.env` en la raíz como en la sección 2 (`DB_PASSWORD` debe ser la del paso 2) y cárguelo; después agregue las tres variables propias de la ejecución local. Estas órdenes se repiten en cada terminal nueva.

Windows (PowerShell, dentro de `backend`):
```powershell
Get-Content ..\.env | Where-Object { $_ -match '^\s*[A-Za-z_][A-Za-z0-9_]*=' } | ForEach-Object { $n,$v = $_ -split '=',2; Set-Item "env:$($n.Trim())" $v.Trim() }
$env:DB_HOST="localhost"; $env:DB_PORT="5432"; $env:DJANGO_DEBUG="1"
```
Ubuntu (dentro de `backend`):
```bash
set -a; source ../.env; set +a
export DB_HOST=localhost DB_PORT=5432 DJANGO_DEBUG=1
```

`DB_HOST` es obligatorio sin Docker: su valor por defecto es `db`, el nombre del contenedor. Cambie `DB_PORT` si su PostgreSQL usa otro puerto.

**6. Preparar la aplicación** (las mismas tareas que hace el arranque del contenedor):

```bash
python manage.py migrate
python manage.py sincronizar_esquema
python manage.py importar_metadatos_anteriores
python manage.py seed_demo        # opcional: datos de demostración (no usar en producción)
```

**7. Arrancar.**

```bash
python manage.py runserver 127.0.0.1:8080
```

Abra <http://127.0.0.1:8080>. Las cuentas de demostración son las de la sección 2. Los documentos que se suban se guardan en `backend/documentos` (otra ruta con `DOCUMENTOS_DIR`).

**Avisos de contratos por correo.** En Docker se revisan solos. Sin Docker, déjelos corriendo en otra terminal (con las mismas variables cargadas): `python manage.py enviar_alertas_contratos --cada 360`.

**Servidor más parecido a producción (solo Linux).** Con `DJANGO_DEBUG=0`:

```bash
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 127.0.0.1:8080 --workers 2 --timeout 90
```

WhiteNoise sirve los archivos estáticos. Con `DJANGO_DEBUG=0` ponga en `DJANGO_ALLOWED_HOSTS` el nombre con el que se accede.

**Problemas frecuentes sin Docker**

| Qué pasa | Qué hacer |
|---|---|
| `could not translate host name "db"` | Falta `DB_HOST=localhost` (paso 5). |
| `password authentication failed` o `connection refused` | Revise `DB_USER`, `DB_PASSWORD` y `DB_PORT`, y que el servicio PostgreSQL esté encendido. |
| `relation "roles" does not exist` o tablas que faltan | No se cargó el esquema (paso 3) en la base que está usando. |
| La página sale sin estilos | Use `DJANGO_DEBUG=1` con `runserver`, o ejecute `collectstatic` si usa `DJANGO_DEBUG=0`. |
| `ModuleNotFoundError` | No está activado el entorno virtual (`venv`) o falta `pip install -r requirements.txt`. |

## 4. Configuración (`.env`)

El archivo `.env` **no se sube a GitHub** (está en `.gitignore`) y contiene claves reales: no lo comparta por canales abiertos. `.env.example` es la plantilla.

| Variable | Para qué sirve | Por defecto |
|---|---|---|
| `DB_NAME`, `DB_USER` | Base de datos y usuario de PostgreSQL | `inmobiliaria`, `swgi` |
| `DB_PASSWORD` | Contraseña de PostgreSQL (**obligatoria**) | — |
| `DJANGO_SECRET_KEY` | Clave secreta de Django (cadena larga y aleatoria) | — |
| `DJANGO_DEBUG` | `1` solo en desarrollo | `0` |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos | `localhost,127.0.0.1,backend` |
| `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_HTTPS` | Para acceso por dominio con HTTPS | vacío, `0` |
| `SWGI_INCREMENTO` | Incremento a ejecutar (1 o 2) | `1` |
| `SWGI_PUERTO` | Puerto local de la aplicación | `8080` |
| `SWGI_REGISTRO_ABIERTO` | `0` desactiva el registro público | `1` |
| `SEED_PASSWORD` | Contraseña de las cuentas de `seed_demo` | `Swgi2026!` |
| `IA_PROVEEDOR`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `IA_URL`, `IA_API_KEY`, `IA_TIMEOUT` | Lectura con IA (sección 5) | `gemini`, vacío, `gemini-3.5-flash`, vacío, vacío, `45` |
| `SMTP_USUARIO`, `SMTP_CLAVE`, `SWGI_SOPORTE_CORREO`, `SWGI_SOPORTE_TELEFONO`, `SWGI_URL_BASE` | Correo (sección 6) | vacío |
| `SWGI_ALERTAS_CADA_MINUTOS`, `SWGI_AVISOS_AUTOMATICOS` | Revisión automática de contratos | `360`, `1` |
| `SWGI_VERIFICAR_CORREO` | Al crear cuentas, comprueba que el dominio del correo exista (DNS). `0` lo desactiva | `1` |

Consejos para los valores: use cadenas largas y distintas para `DB_PASSWORD`, `DJANGO_SECRET_KEY` y `SEED_PASSWORD`, **sin espacios ni los símbolos `$`, `#`, comillas simples o dobles**, porque Docker Compose los interpreta. Después de cambiar el `.env`, aplique con `docker compose up -d --build`.

Las claves también pueden entregarse como archivos de secretos de solo lectura montados en el contenedor, con `GEMINI_API_KEY_FILE`, `SMTP_CLAVE_FILE` e `IA_API_KEY_FILE` (rutas internas al contenedor).

## 5. Lectura de documentos con IA (Gemini)

Al subir una factura, comprobante o recibo en **Movimientos → + Registrar movimiento**, la IA identifica si es factura, comprobante de pago o recibo, si es gasto o ingreso, y sugiere importe, fecha, número, descripción y categoría. **Nada se registra sin que la persona lo revise y lo confirme.**

1. Entre a <https://aistudio.google.com/apikey> con una cuenta de Google y pulse **Create API key** (no pide tarjeta).
2. Pegue la clave en `GEMINI_API_KEY` del `.env` y reinicie con `docker compose up -d`.

**Cómo se procesa.** Las facturas PDF con texto, un total etiquetado y una fecha inequívoca se leen localmente. Los escaneos, las fotos y las capturas (PDF, PNG, JPG, JPEG, WEBP) se envían a Gemini. Si la lectura obtiene solo parte de los campos, la pantalla conserva el documento para completar la revisión manual. HEIC (fotos de iPhone sin convertir) no está soportado. La respuesta de la IA se trata como dato no confiable: se validan tipos, rangos y longitudes, y el tipo de documento, el sentido y la categoría solo se aceptan si están en las listas permitidas.

**Si la IA falla** (sin clave, sin internet, límite agotado, modelo inexistente), el sistema deja los campos vacíos y la persona los captura a mano. Con la clave puesta, la VM o el equipo necesita salida a internet hacia `generativelanguage.googleapis.com`.

* **Límites.** El nivel gratuito tiene un tope de solicitudes por minuto y por día (se ve en Google AI Studio y puede cambiar).
* **Modelo.** `GEMINI_MODEL` (por defecto `gemini-3.5-flash`). Google retira o redirige modelos con el tiempo. Si aparece «el modelo ya no existe», cambie el nombre por uno vigente de <https://ai.google.dev/gemini-api/docs/pricing>. Para ver los modelos que acepta su clave en PowerShell:
  `(Invoke-RestMethod -Uri "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100" -Headers @{"x-goog-api-key"=$env:GEMINI_API_KEY}).models | Where-Object { $_.supportedGenerationMethods -contains "generateContent" } | ForEach-Object name`
* **Privacidad.** Según la página oficial de precios, en el nivel gratuito Google puede usar el contenido enviado para mejorar sus productos. No suba documentos que no deban salir de la empresa, o use un proyecto con facturación.
* **Otros proveedores.** `IA_PROVEEDOR=ninguno` desactiva la IA (captura manual). `IA_PROVEEDOR=http` usa un servicio propio en `IA_URL` (HTTPS, o HTTP solo en la máquina local) que responda JSON con importe, fecha, número, descripción y confianza.
* El código del adaptador está en `backend/apps/nucleo/servicios/ia.py`.

## 6. Correo y avisos

Configure en `.env` `SMTP_USUARIO` (una cuenta de Gmail) y `SMTP_CLAVE` (**contraseña de aplicación** de 16 letras, que exige la verificación en dos pasos; se puede escribir con o sin espacios), además de `SWGI_SOPORTE_CORREO` y, para que los correos lleven botón, `SWGI_URL_BASE` (dirección pública del sistema, sin barra final). Reinicie con `docker compose up -d --build`. Las contraseñas de aplicación se crean en <https://myaccount.google.com/apppasswords>.

El administrador comprueba el envío en **Correo y avisos** (menú lateral): estado, correo de prueba y revisión de contratos al instante. Si Gmail rechaza la clave, esa página muestra el motivo.

**Qué avisos salen**
1. Al propietario, por cada contrato vigente: un correo al entrar en su plazo de alerta, otro cuando faltan 3 días o menos y otro el día del vencimiento. Cada uno se envía una sola vez por vencimiento (si el contrato se renueva, vuelve a avisar).
2. Al contador, cuando un propietario le autoriza o le retira el acceso.
3. Al usuario, cuando el administrador activa o desactiva su cuenta.
4. Las solicitudes de **Soporte** llegan a `SWGI_SOPORTE_CORREO` o, si está vacío, a los administradores activos. Si el servidor no puede enviar, la pantalla ofrece «Abrir en Gmail» con el texto ya escrito.

**Revisión automática.** El contenedor revisa los contratos cada `SWGI_ALERTAS_CADA_MINUTOS` (360 por defecto); `SWGI_AVISOS_AUTOMATICOS=0` la apaga. No hace falta `crontab`. Para forzarla: `docker compose exec backend python manage.py enviar_alertas_contratos`. Los fallos de SMTP no se marcan como enviados y se reintentan en la siguiente revisión.

## 7. Actualizar una instalación existente

1. **Respalde** PostgreSQL y el volumen de documentos antes de actualizar, y pruebe primero sobre una copia.
2. Extraiga o descargue esta versión en una carpeta nueva y copie a ella el `.env` de la instalación anterior (el ZIP no contiene `.env`).
3. Mantenga el nombre de proyecto Compose (`swgi`, definido en `docker-compose.yml`) y los volúmenes `pgdata` y `documentos`.
4. Desde la carpeta que contiene `docker-compose.yml`:
   ```bash
   docker compose up -d --build
   ```

Al arrancar, el backend ejecuta `migrate`, `sincronizar_esquema` e `importar_metadatos_anteriores`. `sincronizar_esquema` aplica `db/adaptacion_modelo_respaldo.sql` sobre una base existente y traslada los datos que versiones anteriores guardaban como eventos de auditoría a sus tablas propias. La actualización es transaccional y se puede repetir.

* **Base nueva:** Docker inicializa el esquema con `db/Modelo_Fisico_PostgreSQL_Inmobiliaria.sql`, que solo se ejecuta la primera vez, cuando el volumen `pgdata` está vacío. Contiene operaciones de reinicio: **no lo ejecute a mano sobre una base con datos**.
* Los cierres globales de la versión anterior pasan a los propietarios existentes. Los saldos aplicados históricos conservan sus totales y recibos; no se generan aplicaciones de saldo por suposición.
* Tablas que antes eran eventos de auditoría y ahora son propias: `accesos_usuario` (acceso de contadores), `porcentajes_comision`, `soporte`, `devoluciones`, `aplicaciones_saldo`, `reposiciones`, `avisos_contrato` y `cierres_periodo` (por propietario).

**Recuperar al administrador.** Si el administrador fue degradado y no queda otra cuenta administradora, inicie el contenedor y ejecute con el correo de la cuenta que se va a recuperar:

```bash
docker compose exec backend python manage.py recuperar_admin admin@swgi.test
```

El comando conserva la contraseña de la cuenta. Si ya queda otro administrador, el cambio se hace desde **Usuarios y roles**.

## 8. Cómo se usa

* **Propiedades.** Alta con tipo, modalidad (renta tradicional o temporal), ubicación (provincia, cantón y parroquia del catálogo del INEC) y al menos un identificador catastral. Calle principal, calle secundaria y referencia no pueden repetir el mismo texto. El cambio de modalidad se programa desde el mes siguiente (uno por mes). Una propiedad **inactiva** solo admite el registro de gastos: no admite ingresos ni cambios de estado o baja de ítems.
* **Contratos → pestaña «Inquilinos y administradores».** Una sola pantalla para ambos tipos de persona: se registra la persona una vez y se marca su tipo (Inquilino, Administrador externo o ambos; solo uno al crearla). Un tipo no se puede quitar si ya tiene contratos. Los teléfonos tienen exactamente 10 dígitos.
* **Contratos.** Contrato de arrendamiento = propiedad de renta tradicional; contrato de administración = renta temporal. Antes de confirmar se muestran un resumen y una vista previa del PDF. Una vez registrado, el contrato queda fijo; la renovación conserva la versión anterior y registra una nueva. Los contratos de arrendamiento de una misma propiedad no pueden tener vigencias superpuestas. Solo se aceptan PDF de hasta 10 MB.
* **Movimientos → + Registrar movimiento** es la única entrada para registrar dinero:
  1. *Con documento:* se carga la factura, comprobante o recibo; la IA lo identifica y se abre la pantalla de registro con el documento a la vista. Desde ahí se confirma como gasto o ingreso, o se usa el mismo documento para el cobro de un canon o una devolución de pago en exceso.
  2. *Sin documento:* se elige directamente gasto/ingreso, cobro de canon o devolución (en todos se puede adjuntar un documento opcional, y después se puede usar «Adjuntar documento»).
* **Cobro de canon.** El resumen toma el pendiente del contrato en el período, descuenta el saldo de períodos anteriores y lo compara con el efectivo recibido. Un excedente exige elegir saldo a favor o devolución. Un mes cubierto impide otro cobro. Se genera un recibo en PDF.
* **Devoluciones.** Se seleccionan por cobro y persona, se calculan en el servidor y se registran como egreso cuando se confirma el desembolso. Esta versión gestiona devoluciones del canon de arrendatarios.
* **Movimientos → Categorías.** Lista por tipo (Ingreso, Egreso, Inventario) con cuántos movimientos o ítems las usan; se crean, renombran y eliminan solo si nadie las usa. Las categorías que el sistema usa en sus cálculos (canon, devolución, comisión, renta temporal) están marcadas como **Sistema**: no se editan y no aparecen en el formulario de gasto/ingreso.
* **Anular o reactivar un movimiento.** Exige motivo y confirmación, un período abierto y se audita. Se conserva el comprobante.
* **Inventario.** El nombre de cada ítem abre su ficha (características, fechas, vínculos de baja y reposición, historial). La fecha de incorporación es obligatoria. Las bajas parciales y las reposiciones conservan el historial y el valor activo se recalcula. El **acta de entrega valorizada** es exclusiva de renta temporal.
* **Administrador del sistema.** *Usuarios y roles* (activar o desactivar cuentas, cambiar roles; su propio rol está protegido), *Catálogos* (tipos de inmueble, estados de propiedad e inventario, categorías, porcentajes de comisión y plataformas; las opciones en uso o del sistema no se eliminan), *Soporte* y *Correo y avisos*.
* **Soporte.** El usuario elige módulo, campo o lista y la opción que necesita; el correo al administrador trae un enlace que abre Catálogos con los datos ya completados.
* **Perfil.** Cada cuenta puede cambiar nombre, apellido, correo y contraseña; para el correo o la contraseña se pide la contraseña actual.

**Reglas de fechas**

| Fecha | Regla |
|---|---|
| Modalidad inicial | Hoy o anterior. El cambio de modalidad programado puede entrar en vigencia después. |
| Firma del contrato | Hoy o anterior, y hasta la fecha de inicio. |
| Inicio y vencimiento de contrato | Pueden ser futuros. El vencimiento es posterior al inicio. |
| Registro e incorporación de un bien | Registro automático. Incorporación hoy o anterior. |
| Movimiento, cobro y devolución | Fecha efectiva hoy o anterior, en un período abierto. La devolución tampoco puede anteceder al cobro original. |

**Ubicación.** El catálogo territorial se carga localmente desde el Clasificador Geográfico Estadístico 2025 del INEC (corte al 31 de diciembre de 2024): <https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2025.pdf>. El control de duplicados compara cada tipo de identificador dentro del cantón, sin distinguir espacios, guiones, puntos ni mayúsculas. El identificador se guarda en `propiedades.identificador` como `PREDIO:<valor>` o `CATASTRAL:<valor>`. Los inmuebles anteriores pueden editarse conservando su ubicación original.

## 9. Arquitectura y estructura del proyecto

| Contenedor | Imagen | Función | Memoria |
|---|---|---|---|
| `frontend` | nginx:1.27-alpine | Proxy inverso en `127.0.0.1:8080`, límite de carga 12 MB | 64 MB |
| `backend` | python:3.12-slim | Django + Gunicorn (2 workers), ReportLab, OpenPyXL, pypdf, Requests | 400 MB |
| `db` | postgres:17-alpine | Base de datos; ejecuta el script SQL al crear el volumen | 300 MB |

Los documentos (contratos, informes, facturas, comprobantes) se guardan en el volumen `documentos`, **fuera de la base de datos**; la tabla `documentos` solo guarda la ruta y el tamaño. La descarga pasa siempre por una vista que exige sesión y permiso.

```
backend/apps/<módulo>/   rutas, formularios, reglas de negocio, permisos y modelos
                         (nucleo, propiedades, contratos, personas, movimientos, inventario)
backend/tests/           pruebas de lógica (sin base de datos)
backend/tests_django/    pruebas de integración (necesitan PostgreSQL)
frontend/templates/      plantillas HTML que renderiza Django, por módulo
frontend/static/         css y js, servidos por WhiteNoise a través de Nginx
db/                      esquema físico (Modelo_Fisico_PostgreSQL_Inmobiliaria.sql),
                         adaptación del esquema (adaptacion_modelo_respaldo.sql) y pruebas de integridad
database/                modelo lógico y modelo entidad–relación (draw.io)
deploy/                  imagen del backend, arranque, Nginx y ejemplo de Apache2
docs/                    SRS, DAS, DADS, actas, RV, RVAL y evidencias de verificación
modelos/                 diagramas UML y de proceso (casos de uso, dominio, componentes, etc.)
```

Archivos de apoyo en la raíz: `INCREMENTOS.md` (requisitos → código → ruta), `ACTUALIZAR_MODELO_RESPALDO.md`, `CAMBIOS_08-12-2026.md`, `CAMBIOS_10-12-2026.md`, `CAMBIOS_13-12-2026.md` y `CAMBIOS_ANTERIORES.md` (notas antiguas del README).

**Rutas principales (Incremento 1):** `/acceso/`, `/registro/`, `/propiedades/`, `/contratos/`, `/contratos/personas/`, `/movimientos/`, `/movimientos/categorias/`, `/inventario/`, `/usuarios/`, `/catalogos/`, `/soporte/`, `/correo/`.

### Decisiones de implementación

* **El script SQL es la fuente de verdad del esquema.** Los modelos Django son `managed = False` (40 tablas), así Django no crea ni altera las tablas del negocio y se conservan sus restricciones (CHECK, UNIQUE, índices parciales, etc.). `migrate` solo crea las tablas internas de Django (`django_*`, `auth_*`) para sesiones y permisos. Si cambia el modelo, se cambia el script SQL y `apps/nucleo/models.py`, y se comprueba con `cotejar_esquema`.
* **Usuarios y personas.** Modelo propio sobre la tabla `usuarios` (contraseña con hash de Django). La identidad (cédula/RUC, correo, nombre, apellido) vive en `personas` y se relaciona 1:1 con `usuarios` y con `usuarios_externos`; los teléfonos de inquilinos y administradores cuelgan de `usuarios_externos` (`telefonos_usuarios_externos`). El inicio de sesión es por correo o por nombre de usuario (`apps/nucleo/autenticacion.py`), con sesiones y CSRF de Django.
* **Roles y permisos.** Matriz única en `apps/nucleo/permisos.py` (Propietario, Contador/Asistente y Administrador del sistema). Un usuario sin permiso recibe 403; un anónimo es enviado a `/acceso/`.
* **Importes.** `Decimal` con 2 decimales y redondeo half-up (`apps/nucleo/servicios/calculos.py`), columnas `NUMERIC(14,2)`; se muestran como `$ 1.234,50`.
* **IA.** Proveedor, validación y modos: ver la [sección 5](#5-lectura-de-documentos-con-ia-gemini).
* **Incrementos.** `SWGI_INCREMENTO` (1 o 2). Las apps del Incremento 2 solo se activan si la variable es 2 *y* su carpeta existe.
* **Avisos en pantalla.** Los mensajes del sistema flotan con fondo translúcido y se desvanecen solos; el aviso de una acción bloqueada sale junto al botón pulsado.

## 10. Pruebas

```bash
# Lógica pura (no necesita Django ni base de datos)
cd backend && pip install pytest pypdf reportlab && python -m pytest -q tests

# Pruebas de Django (crean una base de prueba y cargan el script SQL)
docker compose exec backend python manage.py test tests_django

# Integridad del esquema SQL (termina en ROLLBACK, no deja datos)
docker compose exec -T db psql -U swgi -d inmobiliaria -v ON_ERROR_STOP=1 < db/pruebas_integridad.sql

# Cotejo de tablas y columnas de models.py contra la base conectada (sale con código 1 si hay diferencias)
docker compose exec backend python manage.py cotejar_esquema
```

En PowerShell, la tercera orden se escribe: `Get-Content db/pruebas_integridad.sql | docker compose exec -T db psql -U swgi -d inmobiliaria -v ON_ERROR_STOP=1`.

## 11. Comandos útiles

Todos se ejecutan con `docker compose exec backend python manage.py <comando>`.

| Comando | Qué hace |
|---|---|
| `seed_demo` | Carga usuarios, propiedades, contratos, movimientos e inventario de ejemplo. Es idempotente y **no es para producción**. |
| `crear_usuario` | Crea un usuario real (`correo "Nombre" "Rol" --password '...'`; opcionales `--apellido` y `--usuario`). Solo acepta los tres roles internos. |
| `recuperar_admin <correo>` | Restablece el rol de administrador de una cuenta existente cuando ningún administrador puede ingresar. |
| `sincronizar_esquema` | Adapta una base existente al esquema vigente (se ejecuta solo al arrancar; repetible). |
| `importar_metadatos_anteriores` | Importa autorizaciones y metadatos de instalaciones anteriores (se ejecuta al arrancar; repetible). |
| `cotejar_esquema` | Compara `models.py` con la base conectada. |
| `actualizar_contratos` | Marca contratos vencidos (programable a diario). |
| `enviar_alertas_contratos` | Revisa contratos y envía los avisos por vencer. |
| `limpiar_temporales` | Borra cargas sin confirmar de más de 24 horas. |

## 12. Supuestos y huecos del modelo

Se marcaron como **pendientes** en lugar de inventar reglas de negocio. Para validar con el cliente o el docente.

**Resueltos con el esquema de 40 tablas (v1.2.0).** Antes eran supuestos y ahora tienen tabla propia: la devolución de pago en exceso (`devoluciones`, vinculada al pago original), el saldo a favor aplicado a un pago (`aplicaciones_saldo`), el acceso contable de un contador (`accesos_usuario`), el cierre de período por propietario (`cierres_periodo`), la reposición de inventario (`reposiciones`) y los porcentajes de comisión habilitados (`porcentajes_comision`).

1. **Motivo de salida, penalidad y salida justificada:** el esquema tiene las columnas (`salida_justificada`, `fecha_salida`, `motivo_salida`, `penalidad_aplicada`), pero la terminación de contratos es del Incremento 2. La fórmula de la penalidad depende del contrato y está sin definir: se aplica la penalización pactada (`contrato_administracion.penalizacion`) solo si la salida es sin justificación.
2. **Comprobante del pago de comisión:** `pago_comision` no tiene `id_documento`; el comprobante se asocia al movimiento (`movimientos_financieros.id_documento`).
3. **Formatos y límites de documentos:** se propone PDF/PNG/JPG (facturas y comprobantes), PDF/XLSX/CSV (informes), 10 MB.
4. **Alerta de vencimiento:** sin valor por defecto: si el contrato no define `dias_alerta`, no hay alerta.
5. **Contrato de arrendamiento ⇒ propiedad de renta tradicional; contrato de administración ⇒ renta temporal**. `contratos.renueva` no se usa (significado por confirmar).
6. **Ítem dado de baja:** conserva su historial. En renta fija, al reponerlo se abre un egreso de la misma propiedad con la categoría «Reposición de inventario» y el valor calculado; el usuario puede corregirlos antes de guardar. En renta temporal la reposición la gestiona el administrador externo. El **acta de entrega valorizada** se mantiene exclusiva de renta temporal porque se define como respaldo de la entrega al administrador externo; habilitarla para renta fija requeriría retirar esa validación y ajustar la prueba.
7. **Período de un pago de canon:** es el mes de su fecha de pago (no hay columna de «mes cubierto»).
8. **Figma:** el enlace del prototipo no es accesible desde el entorno de desarrollo. El diseño se tomó de las capturas de las siete pantallas incluidas en el DADS; no se pudo comparar la navegación interactiva ni pantallas que no estén en esas capturas. Se omitió la etiqueta «PANT-0X ·» de los subtítulos y se conservaron las alertas de vencimiento en el panel.
9. **Registro de usuarios:** el registro público admite Propietario y Contador/asistente. El administrador del sistema se gestiona desde una cuenta administrativa. El administrador externo es un contacto sin cuenta (el SRS y el DAS lo definen así).
10. **IA de lectura:** es una sugerencia provisional y puede equivocarse (fotos borrosas, documentos raros): siempre se compara con el original. Depende de internet y de un servicio de terceros gratuito (límites y modelos pueden cambiar; ver sección 5). Los informes CSV/XLSX del Incremento 2 se envían como texto.
11. **Tabla `personas`:** el diagrama no define nulabilidad ni unicidad. Se propuso `ci_ruc` y `email` como UNIQUE (el correo identifica al usuario al iniciar sesión) y **`ci_ruc` opcional** para que quien se registra no deba tener cédula; para inquilinos y administradores externos la aplicación sí la exige. Confirmar con el docente. Una misma persona puede ser a la vez usuario, inquilino y administrador.
12. **Tipo de documento sin columna:** `documentos` no tiene una columna de tipo. El tipo (factura, comprobante, recibo, otro) se conserva en la carpeta donde se guarda el archivo (`movimientos/facturas/…`, `movimientos/comprobantes/…`) y la pantalla lo deduce de la ruta. Si el docente prefiere una columna o una tabla de tipos, se agrega al modelo y se reemplaza `etiqueta_tipo` (`nucleo/servicios/archivos.py`).
13. **Categorías reservadas:** `categorias` no distingue las que usa el sistema. Se reservan por nombre (`movimientos/servicios.CATEGORIAS_SISTEMA`); si se renombraran, los cálculos dejarían de encontrarlas.
14. **Saldo a favor del administrador (sin tablas nuevas, Incremento 2):** `saldos_favor` solo se vincula a pagos de arrendamiento, así que el saldo del administrador no se guarda: se **deriva** de sus pagos de comisión (`importe pagado − comisión`, `nucleo/servicios/saldos.py`). Límite: una comisión no puede quedar cubierta al 100 % por saldo, porque `pago_comision` exige un importe mayor que 0 (se propone un mínimo de 0,01).
15. **Nombres de FK en el modelo lógico:** `usuarios_externos` tiene `id_externo` como clave primaria; `inquilinos` la referencia como `id_externo`, pero `administradores_externos` la llama `id_usuario_externo`. Se respetaron ambos nombres tal como están en el diagrama; conviene unificarlos.