# E-RV-08 · Re-verificación de los criterios «No ejecutado» (13/12/2026)

**Quién y dónde.** La ejecutó Claude, a pedido de Emanuel Alejandro Jácome Pineda. No se usó la VM del equipo: se usó un contenedor Linux de verificación (4 vCPU, 15 GB de RAM). Ahí se levantó el `docker-compose.yml` del paquete (PostgreSQL 17.12, backend con gunicorn y nginx en 127.0.0.1:8080). El `.env` era de prueba, con IA desactivada y sin SMTP. Los datos de partida eran los de `seed_demo` y sobre ellos se registraron los casos de prueba.

**Código.** El código es el paquete `SWGI_Incremento_1_Ronda12_Coherencia`, que ya no tiene la cuenta «Administrador externo». Tiene además estos cambios (detalle en CAMBIOS_13-12-2026.md):

- los 5 textos esperados corregidos en `tests_django` (solo pruebas);
- `crear_usuario` acepta solo los tres roles internos, con 2 pruebas nuevas (cambio de aplicación);
- el comando nuevo `cotejar_esquema` (cambio de aplicación).

**Navegador.** Las capturas se tomaron con Google Chrome sin interfaz gráfica, controlado con Playwright. Los scripts están en `scripts/` y los resultados en bruto en `scripts/*.json`.

**Pendiente.** Repetir en la VM del equipo y sobre el commit definitivo antes del cierre de I1.

## Pruebas automáticas

| Prueba | Resultado | Archivo |
|---|---|---|
| Suite Django completa en PostgreSQL 17.12 (contenedor backend) | **Ran 257 tests … OK** (218 s), ejecutada desde el ZIP final descomprimido | `logs/django_tests_pg17_zip_final.log` (y `logs/django_tests_pg17.log`, corrida previa desde la copia de trabajo) |
| Suite Django en PostgreSQL 16 (local) | **Ran 257 tests … OK** (189 s) | `logs/django_tests_pg16.log` |
| Pruebas de lógica (`pytest tests`) | 140 passed | `logs/pytest_logica.log` |
| `db/pruebas_integridad.sql` en una base nueva de PostgreSQL 17.12 | 44 comprobaciones OK y ROLLBACK | `logs/integridad_pg17.log` |
| Cotejo de tablas y columnas contra models.py (`python manage.py cotejar_esquema`) | 32 tablas y 173 columnas, sin diferencias | `logs/cotejo_esquema_pg17.log` y `.json` |

## Criterios de la matriz del RV

| Criterio (matriz RV §4) | Estado nuevo | Evidencia |
|---|---|---|
| MER-01 · cotejo de tablas y columnas | **Conforme**: 32 tablas y 173 columnas en PostgreSQL 17.12. El RV de la VM reportaba 171 columnas en PostgreSQL 16 | `logs/cotejo_esquema_pg17.*` |
| RF-01 a 06 · 11 propiedades, filtros y cambio al mes siguiente | **Conforme**: 11 propiedades. El filtro Temporal muestra 4 y el filtro Casa muestra 4. El cambio queda «programado desde 01/01/2027» y un segundo cambio se rechaza | capturas 01–08 |
| RF-01 a 06 · propiedad inactiva (CR-13) | **No conforme** (INC-13). Ver el detalle debajo de esta tabla | capturas 09–19, 54, 68–71; `r2c/r2d/r2e/r2f.json`; `15_inactiva_ingreso_forzado.html` |
| RF-08 · vigencia superpuesta | **Conforme**. La pantalla deshabilita «Revisar contrato» con el mensaje del SRS. Un POST directo al servidor también se rechaza y no crea el contrato | captura 20; `r3.json`, `r3b.json` |
| RF-14, 15 · renovación e historial | **Conforme**: el contrato 1 se renovó con el contrato 4 y el historial aparece en ambos. El contrato registrado aparece en el listado | capturas 21–25 |
| RF-18 · excedente (saldo a favor y devolución) | **Conforme**. Un pago de 300 con 250 pendientes guardó 50 de saldo, que se aplicaron solos al mes siguiente. El excedente de 30 marcado para devolución generó el egreso de devolución 30 vinculado al recibo. Después, el pago ya no se ofrece para devolver | capturas 26–31; `r4.json` |
| RF-18, 19 · pendiente por contrato y recibo antes/después | **Conforme**: canon 400, pendiente 400 → 250 → 0, con la misma cifra en el mensaje, en pantalla y en el PDF. Observación de formato en INC-12 | capturas 26–28, `57_recibo_R-2026-000009.pdf` |
| RF-20, 23 · alta de categoría y anulación | **Conforme**. El administrador creó «Jardinería» y se usó en un gasto. Otro gasto se anuló con motivo: queda en estado Anulado, con fecha y motivo | capturas 32–38 |
| RF-21 · Gemini real | **No ejecutado**: necesita la clave real de Gemini (`GEMINI_API_KEY`) | — |
| RF-20, 21 · «Adjuntar documento» | **Conforme**. El documento se adjuntó al movimiento 11 sin crear otro movimiento y quedó auditado como MODIFICAR. Los duplicados, los meses cerrados y los movimientos anulados los cubre la suite (257 OK) | capturas 35–36; `rnf13_auditoria.log` |
| RF-24 · asignación a renta temporal | **Conforme**. En la tradicional se rechaza («solo aplica a propiedades de renta temporal») y en la temporal se registra | capturas 39–40 |
| RF-33 · rechazo de reposición en temporal | **Conforme**. No aparece el botón y la URL directa se rechaza con el aviso del administrador externo | capturas 44–46 |
| RF-35 · acta con ítems | **Conforme**. El acta lista los 2 ítems activos, excluye la baja y suma un total de 770,00 | `47_acta_entrega_p5.pdf/.png` |
| RF-42 · exclusión de la cuenta externa (CR-07) | **Conforme**. Una cuenta heredada con el rol retirado no inicia sesión, ni por correo ni por usuario. El alta solo ofrece los 3 roles, la lista de usuarios no la muestra y `crear_usuario` por consola rechaza el rol retirado aunque la fila exista | capturas 48–49; `logs/crear_usuario_rol_retirado.log` |
| Permisos del contador y documentos de otro propietario | **Conforme**. Sin autorización, el contador recibe 404. Ya autorizado, usuarios, catálogos, categorías, alta o edición de propiedad, modalidad y activación responden 403. Lo que le corresponde responde 200. Las propiedades y documentos de otro propietario responden 404 | capturas 16, 50–55; `r7b.json` |
| RNF-01 · comprobantes, recibos y actas de otro propietario | **Conforme** en el alcance de I1: las 10 URL de otro propietario responden 404. Los informes son de I2 | `r7b.json` |
| RNF-04 · rendimiento | **Conforme en el entorno de verificación**, con 21 propiedades del propietario, 1.453 movimientos y 24 períodos. Las páginas tardan entre 0,015 y 0,084 s y el navegador completo ≤ 0,09 s. Hay que repetirlo en la VM de 1 GB | `logs/rnf04_rendimiento.json`, captura 56 |
| RNF-07 · captura inicial con 3 personas | **No ejecutado**: necesita 3 personas sin capacitación previa | — |
| RNF-10 · documentos fuera de la base | **Conforme**. No hay columnas bytea ni oid. La tabla `documentos` solo guarda ruta y tamaño, y los archivos están en el volumen `documentos` | `logs/rnf10_documentos.log` |
| RNF-12 · mensajes de error | **No conforme** (INC-12). Ver el detalle debajo de esta tabla | capturas 60–67; `logs/rnf12_mensajes.json` |
| RNF-13 · auditoría | **Conforme**. Quedan auditados los contratos (CREAR y RENOVAR), los pagos, los egresos, la devolución, la categoría, la anulación, el adjunto (MODIFICAR), los ítems (CREAR y ESTADO), la activación y las descargas | `logs/rnf13_auditoria.log` |
| CV-07 a CV-10, RNF-03 (I2) | **No ejecutado**: son del Incremento 2 | — |

**Detalle de CR-13 (propiedad inactiva).** Lo siguiente funciona como pide el SRS:

- se rechazan el contrato, la renovación, el inventario nuevo, la reposición, la modalidad, el cobro, la devolución y el ingreso (este último también con un POST directo);
- el gasto se registra;
- el contador no ve el botón de activar y el POST le responde 403;
- el administrador y el propietario sí pueden activarla.

Lo que **no** cumple es el inventario: en una propiedad inactiva, el formulario «Cambiar estado» de un ítem abre y guarda. El ítem 7 pasó de Bueno a Regular. Eso permite cambios de estado y bajas, que el SRS (RN-05 y HU-24) prohíbe.

**Detalle de RNF-12 (mensajes de error).** Los mensajes del servidor están en español y se entienden. Los problemas son estos:

- Los mensajes genéricos de validación en pantalla (campo obligatorio, mínimo y máximo) se toman del navegador (`validationMessage`), así que salen en el idioma del navegador. En Chrome en inglés aparecieron como «Please fill out this field.».
- Los importes tienen formato mixto: «$ 0.00» y «$ 250.00» junto a «$ 0,00».
- El mensaje «Revisa y confirma el resumen…» aparece duplicado.

## Incidencias nuevas

- **INC-12 (baja), RNF-12.** Tiene tres partes:
  1. Los mensajes genéricos de validación del cliente dependen del idioma del navegador.
  2. El formato de importe es inconsistente:
     - en el recibo en pantalla, «Excedente guardado como saldo a favor $ 0.00»;
     - en el mensaje de cobro, «$ 250.00»;
     - en el PDF la fecha sale en formato ISO.
  3. El mensaje de confirmación del contrato aparece duplicado.

  Corrección sugerida: mensajes propios en español para `valueMissing`, `rangeUnderflow` y `rangeOverflow` en `validacion-formularios.js`, y el filtro de moneda en esas dos salidas.
- **INC-13 (media), CR-13.** En una propiedad inactiva se permiten cambios de estado y bajas de inventario (`inventario/views.py: cambiar_estado`, sin el control de estado de la propiedad). Corrección sugerida: hacer la misma comprobación que ya tienen `nuevo_item` y `reponer`.

## Notas

- Para RF-42 se creó, desde la consola de Django, una cuenta heredada `externo.heredado` con el rol retirado. Simula datos de una versión anterior.
- Para probar como otro propietario se creó `pedro.salas` desde la pantalla del administrador. Su propiedad 13 se creó desde la consola.
- Para RNF-04 se generaron 8 propiedades y 1.440 movimientos de volumen desde la consola, con el servicio `registrar_movimiento`.
- Para comprobar el contador y los flujos de renovación e inventario, la inactivación de las propiedades 3, 5 y 12 se hizo por SQL (la de la propiedad 12 se creó inactiva desde la pantalla). Después se volvieron a activar las propiedades 3 y 5.
