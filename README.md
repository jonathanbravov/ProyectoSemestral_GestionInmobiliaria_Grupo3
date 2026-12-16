# SWGI — Sistema Web de Gestión Inmobiliaria (Grupo 3)

**Paquete: Incremento 1 — entrega parcial (27 RF).** No incluye visitas, plataformas, terminación de contratos, liquidaciones/comisiones ni reportes y cierre de período (Incremento 2).

Implementación del sistema descrito en el SRS, DAS y DADS (DD-01 / DCOMP-01 / modelo lógico y físico).
Python 3.12 · Django 5.2 · PostgreSQL 17 · Nginx · Docker Compose.

**Ronda 10 (10/12/2026):** contratos de arrendamiento sin vigencias superpuestas, cobro del canon por contrato, «Adjuntar documento» en movimientos sin comprobante, nota visual en la corrección inmediata de modalidad. Detalle en `CAMBIOS_10-12-2026.md`.

**Ronda 12 (13/12/2026):** propiedad inactiva que solo admite gastos, avisos flotantes translúcidos y aviso de acción bloqueada junto al botón. Se retira el rol de cuenta «Administrador externo» (CR-07 retirado): solo Propietario, Contador/Asistente y Administrador del sistema inician sesión; el administrador externo es un contacto sin cuenta. Detalle en `CAMBIOS_13-12-2026.md`.

**Verificación vigente (13/12/2026):** 140 pruebas de lógica aprobadas (`python -m pytest -q tests`); suite Django `tests_django`: 257 pruebas aprobadas en PostgreSQL 16 y en PostgreSQL 17.12 (E-RV-08); las correcciones de INC-12 e INC-13 son posteriores a esa corrida y no están incluidas en la cifra (las 5 que fallaban tenían textos esperados desactualizados y se corrigieron en las pruebas; los cambios de aplicación de esta entrega están en CAMBIOS_13-12-2026.md); `db/pruebas_integridad.sql` pasa sus 44 comprobaciones en una base nueva de PostgreSQL 17.12; `python manage.py cotejar_esquema` coteja 32 tablas y 173 columnas sin diferencias. Las cifras de las secciones siguientes son de verificaciones anteriores.

## Actualizar una instalación anterior del Incremento 1

Extraiga esta versión en una carpeta nueva y copie a ella el `.env` de la instalación anterior. Mantenga el nombre de proyecto Compose `swgi` para reutilizar la cuenta, la base de datos y los documentos. El ZIP no contiene el archivo `.env`.

Desde la carpeta nueva que contiene `docker-compose.yml`, ejecute:

```powershell
docker compose up -d --build
```

Al arrancar, el backend importa las autorizaciones y los metadatos de instalaciones anteriores a la auditoría existente. La importación se puede repetir y no crea, elimina ni altera tablas o columnas. Mantenga los volúmenes de la instalación anterior.

### Cambios de esta actualización (validaciones, inventario y catálogos)

**Base de datos.** El modelo físico incluye las dos columnas nuevas del diagrama:

| Tabla | Columna | Uso en el sistema |
|---|---|---|
| `propiedades` | `identificador VARCHAR(60)` | Número de predio o clave catastral. El usuario elige primero el tipo y el valor se guarda como `PREDIO:<valor>` o `CATASTRAL:<valor>`. |
| `items_inventario` | `fecha_incorporacion DATE NOT NULL` | Fecha de incorporación del bien. |

Ya no se usa la tabla de auditoría para estos dos datos. Al arrancar, `python manage.py sincronizar_esquema` agrega las columnas solo si faltan (si ya las agregó a mano, no cambia su tipo). Después copia a las columnas los valores que versiones anteriores guardaron en auditoría. El comando se puede ejecutar varias veces sin duplicar datos. La fecha de adquisición sigue guardándose como evento de inventario porque el diagrama no tiene una columna para ella. Ahora es obligatoria.

**Porcentajes de comisión.** El administrador del sistema puede habilitar porcentajes además de 20, 25 y 30 %. Por eso el CHECK de `contrato_administracion.porcentaje_comision` y `comisiones.porcentaje_aplicado` pasa a ser «mayor que 0 y menor que 100», y `sincronizar_esquema` lo actualiza en bases existentes. Los porcentajes habilitados se registran como eventos globales, igual que las demás relaciones de aplicación, porque el modelo no tiene un catálogo de porcentajes.

**Pantallas.**
- En la ficha de la propiedad, «＋ Nueva propiedad» es un enlace con icono junto a «✎ Editar». Los accesos Modalidad, Inventario, Movimientos y Añadir contrato tienen icono.
- Calle principal, calle secundaria y referencia no pueden repetir el mismo texto. La comparación ignora mayúsculas, minúsculas y espacios repetidos.
- En el inventario, el nombre de cada ítem abre su ficha con características, fechas, vínculos de baja y reposición, e historial.
- Teléfonos de inquilinos y administradores: cada uno debe tener exactamente 10 dígitos.
- Nuevo inquilino o administrador: solo se puede marcar un tipo. Los registros anteriores que ya tenían los dos tipos los conservan.
- Soporte: el usuario elige módulo, campo o lista y la opción que necesita, sin descripción libre. El correo indica al administrador dónde verá el usuario la opción, dónde agregarla y un enlace que abre Catálogos con los datos ya completados.
- Catálogos del administrador: agrega y elimina opciones no usadas de tipos de inmueble, estados de propiedad e inventario, categorías de ingreso, egreso e inventario, porcentajes de comisión y plataformas. Lo que agrega aparece para todos los usuarios. Las opciones del sistema y las que están en uso no se eliminan.

**Verificación de estos cambios.** El script SQL y `db/pruebas_integridad.sql` se ejecutaron en PostgreSQL 16 (44 comprobaciones correctas). También se probaron los cambios de columnas y del CHECK sobre una base con el esquema anterior. Pasaron las pruebas de cálculo (`pytest tests/test_calculos.py`). El código Python compila sin nombres sin definir y el JavaScript pasa `node --check`. Las pruebas Django se actualizaron y ampliaron, pero no se ejecutaron en este entorno. Ejecútelas con `docker compose exec backend python manage.py test tests_django`.

### Verificación de esta actualización

- Pasaron 75 pruebas de integración Django en PostgreSQL 17.9 y 89 pruebas de lógica.
- `compileall` completó sin errores; Pyflakes no encontró nombres sin definir.
- El SQL original se cargó dos veces en una base temporal. Tras cada carga quedaron exactamente las 32 tablas de negocio del XML.
- Se comprobó una actualización sobre el esquema ampliado: se importaron permisos, propietarios de contactos y metadatos de inventario; volver a importar no duplicó eventos ni recuperó permisos revocados.

### Modelo original

El SQL de negocio es idéntico al anterior y crea 32 tablas. `usuarios`, `personas` y `usuarios_externos` identifican cuentas y contactos. La propiedad del contrato se conoce por su documento y la propiedad de este. Ninguna de esas relaciones registra una autorización contable ni el titular de un contacto nuevo sin contrato, por lo que se guardan como eventos de auditoría usando columnas existentes. La fecha de incorporación y la referencia al lote original de una baja parcial también se conservan como eventos de inventario.

En una base nueva solo se instala el esquema original. Al actualizar una base procedente de una versión ampliada, el arranque copia los datos que ya existían en esa estructura a los eventos originales. La aplicación deja de depender de las estructuras anteriores, que no se eliminan físicamente de esa base porque la actualización no ejecuta cambios de esquema.

### Revisión de contratos, cobros y fechas

El registro y la renovación muestran un resumen de los datos y una vista previa local del PDF antes de confirmar. Una vez registrado, el contrato queda fijo. La renovación conserva la versión anterior y registra una nueva.

El resumen del canon toma el pendiente del período, descuenta el saldo de períodos anteriores y compara el resultado con el efectivo recibido. Un excedente requiere elegir saldo a favor o devolución. Las devoluciones se seleccionan por cobro y persona, se calculan en el servidor y se registran como egreso cuando se confirma el desembolso. Los pagos anteriores sin una devolución pendiente identificable se mantienen para revisión. Esta versión gestiona devoluciones del canon de arrendatarios. Los excedentes de administradores externos siguen dependiendo del flujo y la regla contable del Incremento 2. La aplicación de un saldo que cubre el 100 % sin un cobro positivo no crea un ingreso.

| Fecha | Regla |
|---|---|
| Modalidad inicial | Hoy o anterior. El cambio de modalidad programado puede entrar en vigencia después. |
| Firma del contrato | Hoy o anterior, y hasta la fecha de inicio. |
| Inicio y vencimiento de contrato | Pueden ser futuros. El vencimiento es posterior al inicio. |
| Registro e incorporación de un bien | Registro automático. Incorporación hoy o anterior. |
| Movimiento, cobro y devolución | Fecha efectiva hoy o anterior, en un período abierto. La devolución tampoco puede anteceder al cobro original. |

Las facturas PDF con texto, un total etiquetado y una fecha inequívoca se pueden leer localmente. Los escaneos y las imágenes siguen usando Gemini. Si una lectura solo obtiene parte de los campos, la pantalla conserva el documento para completar la revisión manual.

### Recuperación del administrador

El perfil muestra un campo de nombre completo. El administrador puede editar otros roles, y su propio rol está protegido.

Si el administrador fue degradado y no queda otra cuenta administradora, actualice e inicie primero el contenedor. Después ejecute el comando con el correo de la cuenta que se va a recuperar:

```powershell
docker compose exec backend python manage.py recuperar_admin admin@swgi.test
```

El comando actúa sobre una cuenta existente y conserva su contraseña. Si ya queda otro administrador, ese cambio debe hacerse desde **Usuarios y roles**.

### Perfiles, contactos y movimientos

- El formulario de contactos valida nombres y apellidos con letras y espacios, y cédula/RUC con dígitos. Las listas de contratos muestran los nombres completos de las personas.
- Los movimientos requieren motivo y confirmación para anular o reactivar. La reactivación se verifica contra el período, las dependencias y los registros activos. Se conserva el comprobante y se audita el cambio.
- El cobro de canon aparece dentro de Ingresos y mantiene su formulario de contrato, aplicación de saldo y recibo.
- El contenedor aplica la actualización de cuentas sobre la base existente. Copie su `.env` y mantenga el proyecto Compose `swgi` para conservar los datos. Evite eliminar los volúmenes durante la actualización.

### Guardado después de extraer datos con IA

Al guardar un movimiento se abre el período de la fecha confirmada, aunque sea anterior al mes actual. Si falta una categoría compatible u otro dato obligatorio, el formulario muestra por qué no se guardó y mantiene el documento listo para corregirlo. Si el documento de la revisión ya fue descartado o reemplazado, vuelve a cargarlo antes de guardar.

Esta corrección parte del ZIP v2 y conserva la navegación contextual entre Movimientos y Categorías. Puede reutilizar el mismo `.env` y los volúmenes existentes.

### Cambios en esta actualización

- Desde la ficha puede iniciar inventario, contrato o movimiento y regresar al paso anterior. Si abre Movimientos desde el menú lateral, el formulario permite elegir la propiedad.
- El formulario de inventario pide la fecha de incorporación. El servidor registra automáticamente el día de alta. Las bajas parciales y las reposiciones conservan el historial y el valor activo se recalcula.
- Los movimientos aceptan la fecha actual o una anterior en un período abierto. Se rechazan fechas futuras incluso cuando la sugerencia proviene del procesamiento del documento.
- El formulario de modalidad presenta las opciones en un grupo de radio con su etiqueta al lado. Los desplegables reservan espacio para la flecha.

## Verificación de esta versión

- Pasaron las 73 pruebas de integración en PostgreSQL 17.9, incluidas las bajas parciales, las fechas futuras rechazadas y el regreso entre pantallas.
- Se aplicó la actualización dos veces sobre una base con el esquema anterior. Conservó los registros y sus cantidades.
- Pasaron 88 pruebas de lógica. Con la configuración de la instalación se probó Gemini con un PDF ficticio. Extrajo importe, fecha y sentido del movimiento en unos 6 segundos.
- La espera en pantalla muestra mensajes orientativos y bloquea el doble envío. Los reintentos de Gemini comparten el tiempo configurado.

## 1. Arranque rápido

En Windows instale y abra Docker Desktop. Compose inicia PostgreSQL, Django y Nginx en contenedores. Extraiga el ZIP y abra PowerShell en la carpeta que contiene `docker-compose.yml`. Defina una contraseña de base de datos y una clave secreta de Django en `.env` antes de iniciar los contenedores.

```powershell
Copy-Item .env.example .env
notepad .env                     # defina DB_PASSWORD y DJANGO_SECRET_KEY y guarde el archivo
docker compose up -d --build
docker compose exec backend python manage.py seed_demo  # opcional: genera datos de demostración
```

Abra <http://127.0.0.1:8080>. Con `seed_demo`: `propietario@swgi.test` (usuario `laura.mendoza`), `contador@swgi.test` (`carlos.vera`), `admin@swgi.test` (`admin`). Se puede iniciar sesión con el correo o con el nombre de usuario
(contraseña en `SEED_PASSWORD`, por defecto `Swgi2026!` — **solo para demostración**).
Para un usuario real: `docker compose exec backend python manage.py crear_usuario correo@dominio.com "Nombre" "Propietario" --password '...'`.
**Registro desde la plataforma.** En «Crear una cuenta» elija Propietario o Contador/asistente. Para desactivar el registro público, configure `SWGI_REGISTRO_ABIERTO=0`.

**Vincular un contador.** El propietario abre «Acceso de contadores», escribe el correo de una cuenta de contador ya registrada y pulsa «Autorizar acceso». El contador abre «Elegir propietario» y pulsa «Gestionar» para trabajar con ese propietario. Cada propietario autoriza o revoca su acceso. Las cuentas de demostración también siguen este flujo.

**Actualizar perfil.** Cada cuenta puede cambiar su nombre, apellido, correo y contraseña desde la opción del menú. Para cambiar correo o contraseña, el formulario verifica la contraseña actual.

Detener: `docker compose down` (los datos persisten en los volúmenes `pgdata` y `documentos`). Mantenga los mismos volúmenes para conservar los datos al pasar a esta estructura.

### 1.1 Ejecución local sin Docker (Windows)
1. **PostgreSQL:** cree el usuario y la base y cargue el esquema (`psql -U postgres -p <puerto> ...`, ver `db/`). El puerto de su instalación
   puede no ser 5432: defina `DB_PORT`.
2. **Python 3.12+** y, dentro de `backend`: `python -m venv venv`, `venv\Scripts\Activate.ps1`, `pip install -r requirements.txt`.
3. **IA (lectura de facturas y comprobantes):** cree una clave gratuita de Google Gemini (ver §1.2) y defínala con
   `$env:GEMINI_API_KEY="su-clave"`. Sin clave todo funciona, pero los datos se capturan a mano (el sistema lo avisa).
4. Variables: `DB_HOST=localhost DB_PORT DB_NAME DB_USER DB_PASSWORD DJANGO_DEBUG=1 SWGI_INCREMENTO GEMINI_API_KEY` y luego
   `python manage.py migrate`, `collectstatic --noinput`, `seed_demo`, `runserver`.

### 1.2 Clave gratuita de la IA (Google Gemini)
1. Entre a <https://aistudio.google.com/apikey> con una cuenta de Google y pulse **Create API key** (no pide tarjeta).
2. Con Docker, pegue la clave en `.env` (`GEMINI_API_KEY=...`) y reinicie (`docker compose up -d`). Sin Docker, `$env:GEMINI_API_KEY="..."` antes de `runserver`.
3. Suba una foto, captura o PDF en **Movimientos → + Registrar movimiento**: la IA identifica si es factura, comprobante de pago o recibo, si es gasto o ingreso, y sugiere importe, fecha, número, descripción y categoría; usted confirma.
* **Límites:** el nivel gratuito tiene un tope de solicitudes por minuto y por día (se ve en Google AI Studio y puede cambiar). Si se agota, el sistema avisa
  y se captura a mano.
* **Modelo:** `GEMINI_MODEL` (por defecto `gemini-3.5-flash`). Google retira modelos con el tiempo: `gemini-2.5-flash` ya responde «no existe» a las cuentas nuevas.
  Si aparece «el modelo ya no existe», cambie el nombre por uno vigente de <https://ai.google.dev/gemini-api/docs/pricing>
  (con nivel gratuito figuran `gemini-3.5-flash` y `gemini-3.1-flash-lite`). Para ver los modelos que acepta su clave en PowerShell:
  `(Invoke-RestMethod -Uri "https://generativelanguage.googleapis.com/v1beta/models?pageSize=100" -Headers @{"x-goog-api-key"=$env:GEMINI_API_KEY}).models | Where-Object { $_.supportedGenerationMethods -contains "generateContent" } | ForEach-Object name`.
* **Privacidad:** según la página oficial de precios, en el nivel gratuito Google puede usar el contenido enviado para mejorar sus productos. No suba
  documentos con datos que no deban salir de la empresa, o use un proyecto con facturación (nivel de pago, donde no se usan para mejorar productos).

### 1.3 Qué módulos ve en cada paquete
* **Paquete Incremento 1** (`SWGI_INCREMENTO=1`): Rentabilidad (inicio), Propiedades, Contratos (con la pestaña Inquilinos y administradores), Movimientos
  (con la pestaña Categorías) e Inventario; el Administrador del sistema ve además Usuarios y roles. Es la entrega parcial (27 RF).
* **Paquete Incremento 2** (`SWGI_INCREMENTO=2`): agrega Liquidaciones, Plataformas, Reportes y Cierre de períodos, y dentro de las fichas las
  Visitas y la Terminación de contratos. Para ver el sistema completo hay que ejecutar ese paquete, no el del Incremento 1.

### 1.4 Cómo se usa (flujo de trabajo)
* **Contratos → pestaña «Inquilinos y administradores»** (no es un módulo del menú lateral): una sola pantalla para ambos tipos de persona. Se registra la persona una vez y se marca su tipo
  (*Inquilino*, *Administrador externo* o ambos); el tipo se puede ampliar después. Un tipo no se puede quitar si ya tiene contratos.
  Los contratos solo ofrecen a las personas con el tipo correspondiente.
* **Movimientos → + Registrar movimiento** es la única entrada para registrar dinero:
  1. *Con documento:* se carga la factura, comprobante o recibo; la IA lo identifica y se abre la pantalla de registro con el documento a la vista.
     Desde ahí se confirma como **gasto o ingreso**, o se usa el mismo documento para el **cobro de un canon** o una **devolución de pago en exceso**.
  2. *Sin documento:* se elige directamente gasto/ingreso, cobro de canon o devolución (en todos se puede adjuntar un documento opcional).
  El documento queda guardado según su tipo (factura, comprobante, recibo u otro) y la lista de movimientos muestra una columna **Documento**.
* **Movimientos → Categorías:** lista por tipo (Ingreso, Egreso, Inventario) con cuántos movimientos o ítems las usan; se crean, renombran y eliminan
  (solo si nadie las usa). Las categorías que el sistema usa en sus cálculos (canon, devolución, comisión, renta temporal) están marcadas como **Sistema**,
  no se editan y no aparecen en el formulario de gasto/ingreso, porque tienen su propio registro.

### Servidor con Apache2 (RNF-11)
Apache sigue en los puertos 80/443 y no se modifica el resto del sitio: solo agregue un VirtualHost que reenvíe a
`127.0.0.1:8080` (ejemplo en `deploy/apache-swgi.conf.example`). Con HTTPS ponga `DJANGO_HTTPS=1` y
`DJANGO_CSRF_TRUSTED_ORIGINS=https://su-dominio` en `.env`.

## 2. Arquitectura (según DADS / DD-01)

| Contenedor | Imagen | Función | Memoria |
|---|---|---|---|
| `frontend` | nginx:1.27-alpine | Proxy inverso en `127.0.0.1:8080`, límite de carga 12 MB | 64 MB |
| `backend` | python:3.12-slim | Django + Gunicorn (2 workers), ReportLab, OpenPyXL, pypdf, Requests | 300 MB |
| `db` | postgres:17-alpine | Base de datos; ejecuta el script SQL al crear el volumen | 300 MB |

Los límites configurados en Compose suman 664 MB. Los documentos (contratos, informes, facturas, comprobantes) se guardan en el volumen `documentos`,
**fuera de la base de datos**; en la tabla `documentos` solo se guarda la ruta y el tamaño. La descarga pasa siempre por una
vista que exige sesión y permiso (RF-11, RNF-01).

### Decisiones de implementación
* **El script SQL es la fuente de verdad del esquema.** Los modelos Django son `managed = False` (se generaron desde la base),
  así Django no crea ni altera las 32 tablas y se conservan sus restricciones (CHECK, UNIQUE, índice parcial de modalidad, etc.).
  `migrate` solo crea las tablas internas de Django (`django_*`, `auth_*`) para sesiones y permisos. Si cambia el modelo, se
  cambia el script SQL y `apps/nucleo/models.py` (el DADS menciona migraciones de Django: conviene aclarar allí que el esquema
  lo gestiona el script versionado).
* **Usuarios y personas:** modelo propio sobre la tabla `usuarios` (contraseña con hash de Django, columna `contrasena`). Desde el modelo lógico
  corregido, la identidad (CI/RUC, correo, nombre, apellido) vive en `personas` y se relaciona 1:1 con `usuarios` y con `usuarios_externos`; los
  teléfonos cuelgan de `personas`. El inicio de sesión sigue siendo por correo (`personas.email`) mediante `apps/nucleo/autenticacion.py`.
  Sesiones y CSRF de Django.
* **Roles y permisos:** matriz única en `apps/nucleo/permisos.py` (Propietario / Contador-Asistente / Administrador del sistema).
  Un usuario sin permiso recibe 403; un anónimo es enviado a `/acceso/`.
* **Importes:** `Decimal` con 2 decimales y redondeo half-up (`apps/nucleo/servicios/calculos.py`), columnas `NUMERIC(14,2)`.
* **Lectura de documentos con IA (EXT-01):** el DADS dejó el proveedor sin definir; se usa la **API gratuita de Google Gemini**, que lee PDF, fotos y
  capturas (PNG, JPG, JPEG, WEBP) y devuelve importe, fecha, número de comprobante y descripción. La respuesta se valida como dato no confiable
  (tipos, rangos, longitudes; el tipo de documento, el sentido y la categoría solo se aceptan si están en las listas permitidas). En la pantalla de registro se ve el documento original junto al formulario. `IA_PROVEEDOR=ninguno` = captura manual;
  `http` = servicio propio. **Nada se registra sin revisión y confirmación.** Si la IA falla (sin clave, sin internet, límite agotado), se captura a mano.
* **Incrementos:** `SWGI_INCREMENTO` (1 o 2). Las apps del I2 solo se activan si la variable es 2 *y* su carpeta existe.

### Organización del proyecto

- `frontend/templates/<módulo>/`: plantillas HTML que renderiza Django.
- `frontend/static/css/` y `frontend/static/js/`: estilos y JavaScript, servidos por WhiteNoise a través de Nginx.
- `backend/apps/<módulo>/`: rutas, formularios, reglas de negocio, permisos y modelos Python. El adaptador de IA está en `backend/apps/nucleo/servicios/ia.py`.
- `backend/tests/` y `backend/tests_django/`: pruebas existentes.
- `deploy/`: imagen del backend, arranque, Nginx y configuración de ejemplo de Apache2.
- `db/`: esquema e integridad de PostgreSQL.

## 3. Mapa de módulos
Ver `INCREMENTOS.md` (RF → incremento → archivos → ruta → prueba). Rutas principales: `/acceso/`, `/registro/`, `/propiedades/`, `/contratos/`,
`/movimientos/`, `/movimientos/categorias/`, `/inventario/`, `/contratos/personas/`, `/usuarios/` (I1) y `/visitas/`, `/plataformas/`,
`/terminaciones/`, `/liquidaciones/`, `/informes/`, `/reportes/`, `/periodos/` (I2).

## 4. Pruebas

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

## 5. Supuestos y huecos del modelo (para validar con el cliente / docente)
Se marcaron como **pendientes** en lugar de inventar reglas de negocio:

1. **Devolución de pago en exceso (RF-20):** el modelo no tiene columnas para vincularla al inquilino y al pago original. Se registra como
   egreso en la categoría «Devolución de pago en exceso» y la asociación queda en la descripción (`[devolucion_pago=ID]`).
2. **Saldo a favor aplicado a un pago (RF-18):** no hay columna en `pago_arrendamiento`; se descuenta del saldo (`saldos_favor.importe_aplicado`)
   y se anota en la descripción del movimiento (`[saldo_aplicado=…]`). `resumenes_mensuales.ingresos_saldos` queda en 0 (significado sin definir).
3. **Motivo de salida (RF-16):** no tiene columna; se guarda en la auditoría. La clasificación sí está en `contratos.salida_justificada`.
4. **Penalidad (RF-17 / RN-09):** la fórmula depende del contrato y está sin definir. Se aplica la penalización pactada (`contrato_administracion.penalizacion`)
   solo si la salida es sin justificación; se muestran las comisiones registradas como referencia.
5. **Comprobante del pago de comisión:** `pago_comision` no tiene `id_documento`; el comprobante se asocia al movimiento (`movimientos_financieros.id_documento`).
6. **Acceso contable:** una autorización o revocación se registra en `auditorias` y `accion_auditorias`. El autor es el propietario y el evento contiene el identificador del contador. Rige el último evento de cada par. La sesión guarda solo la selección y se revalida al entrar en cada solicitud. Los contactos recién creados quedan asociados al titular mediante un evento. Los contactos antiguos comunes conservan el tratamiento de la versión anterior.
7. **Cierre de período:** `periodos_mensuales` no tiene propietario; el cierre es global del sistema (pensado para un único propietario/portafolio).
8. **Formatos y límites de informes, facturas y comprobantes (PD-05):** se propone PDF/PNG/JPG (facturas y comprobantes), PDF/XLSX/CSV (informes), 10 MB.
9. **Alerta de vencimiento (PD-01):** sin valor por defecto: si el contrato no define `dias_alerta`, no hay alerta.
10. **Contrato de arrendamiento ⇒ propiedad de renta tradicional; contrato de administración ⇒ renta temporal** (RF-24, RN-02). `contratos.renueva` no se usa (significado por confirmar).
11. Un ítem **dado de baja** conserva su historial. En renta fija, al reponerlo se abre un egreso de la misma propiedad con la categoría Reposición de inventario y el valor calculado. El usuario puede corregirlos antes de guardar. En renta temporal la reposición la gestiona el administrador externo.
    
    **Acta de entrega valorizada (RF-35).** Se mantiene exclusiva de renta temporal porque HU-25 la describe como respaldo de la entrega al administrador externo. Habilitarla para renta fija requeriría retirar esa validación y ajustar la prueba de acta.
12. El **período** de un pago de canon es el mes de su fecha de pago (no hay columna de «mes cubierto»).
13. **Figma:** el enlace del prototipo no es accesible desde el entorno de desarrollo (bloquea lectores automáticos). El diseño (menú lateral azul petróleo,
    tarjetas de indicadores, barras de ingresos/egresos por propiedad, acceso en pantalla dividida, colores y textos) se tomó de las **capturas de las
    siete pantallas incluidas en el DADS**. No se pudo comparar la navegación interactiva ni pantallas que no estén en esas capturas. Se omitió la
    etiqueta «PANT-0X ·» de los subtítulos (es una marca del prototipo) y se conservaron las alertas de vencimiento (RF-13) en el panel.
14. **Registro de usuarios:** el registro público admite Propietario y Contador/asistente. El administrador del sistema se gestiona desde una cuenta administrativa. La autorización del propietario habilita el acceso contable a sus propiedades.
15. **IA de lectura (EXT-01):** es una sugerencia provisional y puede equivocarse (fotos borrosas, documentos raros): siempre se compara con el original.
    Propone el tipo de documento, si es gasto o ingreso y la categoría (solo entre las que existen), pero el usuario siempre confirma o corrige. HEIC (fotos de iPhone sin convertir) no está soportado. Depende de internet y de
    un servicio de terceros gratuito (límites y modelos pueden cambiar; ver §1.2). Los informes CSV/XLSX del Incremento 2 se envían como texto.
16. **Tabla `personas` (modelo lógico corregido):** el diagrama no define nulabilidad ni unicidad. Se propuso `ci_ruc` y `email` como UNIQUE
    (el correo identifica al usuario al iniciar sesión) y **`ci_ruc` opcional** para que un usuario que se registra no deba tener cédula; para
    inquilinos y administradores externos la aplicación sí la exige. Confirmar con el docente. Una misma persona puede ser a la vez usuario,
    inquilino y administrador (el modelo no lo impide).
17. **Tipo de documento sin columna:** `documentos` no tiene una columna de tipo. El tipo (factura, comprobante, recibo, otro) se conserva en la carpeta
    donde se guarda el archivo (`movimientos/facturas/…`, `movimientos/comprobantes/…`) y la pantalla lo deduce de la ruta. Si el docente prefiere una columna
    o una tabla de tipos, se agrega al modelo y se reemplaza `etiqueta_tipo` (`nucleo/servicios/archivos.py`).
18. **Categorías reservadas:** `categorias` no distingue las que usa el sistema. Se reservan por nombre (`movimientos/servicios.CATEGORIAS_SISTEMA`); si se
    renombraran, los cálculos dejarían de encontrarlas.
19. **Saldo a favor del administrador (sin tablas nuevas):** `saldos_favor` solo se vincula a pagos de arrendamiento, así que el saldo del administrador no se
    guarda: se **deriva** de sus pagos de comisión (`importe pagado − comisión`, `nucleo/servicios/saldos.py`). Positivo = se le pagó de más (se descuenta de la
    próxima comisión, que se propone ya rebajada); negativo = se le pagó de menos (se suma a la próxima). Se ve en Contratos → Inquilinos y administradores y en
    la pantalla de pago de la comisión. Límite: una comisión no puede quedar cubierta al 100 % por saldo, porque `pago_comision` exige un importe mayor que 0
    (se propone un mínimo de 0,01). Si se prefiere que el saldo sea un dato propio con historial, habría que agregar una tabla.
20. **Nombres de FK en el modelo lógico:** `usuarios_externos` tiene `id_externo` como clave primaria; `inquilinos` la referencia como `id_externo`,
    pero `administradores_externos` la llama `id_usuario_externo`. Se respetaron ambos nombres tal como están en el diagrama; conviene unificarlos.

## 6. Comandos útiles
`seed_demo` · `crear_usuario` · `actualizar_contratos` (marca Vencidos; programable a diario) · `limpiar_temporales` (borra cargas sin confirmar de más de 24 h).


## Ubicación, catálogos y correo

- El catálogo territorial se carga localmente desde el Clasificador Geográfico Estadístico 2025 del INEC (corte al 31 de diciembre de 2024).
  Fuente: https://aplicaciones2.ecuadorencifras.gob.ec/SIN/descargas/cge2025.pdf
- El registro de propiedades requiere provincia, cantón, parroquia y al menos un identificador catastral. El control de duplicados compara
  cada tipo de identificador dentro del cantón, sin distinguir espacios, guiones, puntos ni mayúsculas. Los inmuebles anteriores al cambio
  pueden editarse conservando su ubicación original. Ingresa sus identificadores para incorporarlos al cotejo.
- El número de predio, clave catastral y la fecha de adquisición se guardan en la auditoría existente, como los metadatos de incorporación.
  Los bienes anteriores no reciben fechas de compra inferidas.
- El administrador del sistema accede a Catálogos. Los propietarios y contadores consumen las opciones habilitadas.
- **Correo (Gmail).** Configura en `.env` `SMTP_USUARIO` (la cuenta de Gmail) y `SMTP_CLAVE` (contraseña de aplicación de 16 letras; puede
  llevar espacios), además de `SWGI_SOPORTE_CORREO`, `SWGI_SOPORTE_TELEFONO` y, para que los correos lleven botón, `SWGI_URL_BASE`. Reinicia con
  `docker compose up -d --build`. El administrador comprueba el envío en **Correo y avisos** (menú lateral): estado, correo de prueba y revisión
  de contratos al instante. Si Gmail rechaza la clave, esa página muestra el motivo.
- **Qué avisos salen.** (1) Al propietario, por cada contrato vigente: un correo al entrar en su plazo de alerta, otro cuando faltan 3 días o menos
  y otro el día del vencimiento; cada uno se envía una sola vez por vencimiento (si el contrato se renueva, vuelve a avisar). (2) Al contador, cuando
  un propietario lo autoriza o le retira el acceso. (3) Al usuario, cuando el administrador activa o desactiva su cuenta. (4) Las solicitudes de
  Soporte llegan a `SWGI_SOPORTE_CORREO` o, si está vacío, a los administradores activos; si el servidor no puede enviar, la pantalla ofrece
  «Abrir en Gmail» con el texto ya escrito.
- **Revisión automática.** El contenedor revisa los contratos cada `SWGI_ALERTAS_CADA_MINUTOS` (360 por defecto); `SWGI_AVISOS_AUTOMATICOS=0` la apaga.
  No hace falta `crontab`. Para forzarla: `docker compose exec backend python manage.py enviar_alertas_contratos`.
  Los fallos de SMTP no se marcan como enviados: se reintentan en la siguiente revisión.
- **Cuentas.** El administrador activa o desactiva cuentas en *Usuarios y roles*. La decisión se guarda como evento de auditoría (la tabla
  `usuarios` no tiene columna de estado) y una cuenta desactivada no inicia sesión ni conserva la sesión abierta. No puede desactivar su propia cuenta.


## Ronda 4 · Catálogos, cobro de canon y correo

- Catálogos protege las opciones que ya tienen referencias y señala las opciones
  requeridas por un flujo automático como «en uso por el sistema». Las opciones
  libres pueden agregarse, editarse o retirarse. El catálogo de porcentajes
  conserva los cambios mediante los eventos de auditoría existentes.
- Al escoger contrato y fecha, Cobro de canon consulta el saldo del mes. Un mes
  cubierto impide otro cobro, incluso si se envía el formulario directamente o
  el importe proviene de un comprobante leído por IA.
- El servicio de IA mantiene la revisión humana, descarta marcas contables de
  la descripción y evita seguir redirecciones. Gemini usa el servidor HTTPS
  oficial. El proveedor HTTP propio acepta HTTPS o HTTP en loopback.
- Las contraseñas de cuentas se guardan con el hash de Django. Las claves de
  Gemini, SMTP y del proveedor propio deben permanecer en la configuración
  privada. Si el despliegue monta archivos de secretos de solo lectura, se
  pueden usar GEMINI_API_KEY_FILE, SMTP_CLAVE_FILE e IA_API_KEY_FILE con rutas
  internas al contenedor. El almacén del despliegue protege esos archivos en
  reposo. Para verificar el SMTP real, usa «Correo y avisos» y envía un correo
  de prueba a una dirección autorizada.
