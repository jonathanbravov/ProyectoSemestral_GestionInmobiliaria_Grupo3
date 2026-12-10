# Incrementos del SWGI — mapa de requisitos

**Incremento 1 (entrega parcial, 18/12/2026):** 27 RF — RF-01–06, 08–15, 18–24, 31–35, 42.
**Incremento 2 (entrega final, 01–04/02/2027):** 15 RF — RF-07, 16, 17, 25–30, 36–41.
El paquete `SWGI_Incremento_1` funciona por sí solo; `SWGI_Incremento_2` es el sistema completo (I1 + I2).

## Incremento 1
| RF | Qué hace | Código (backend/apps/…) | Ruta |
|---|---|---|---|
| RF-01 | Registrar propiedad con tipo y modalidad | `propiedades/views.crear`, `forms.py` | `/propiedades/nueva/` |
| RF-02, 03 | Listado con filtros y ficha | `propiedades/views.lista`, `ficha` | `/propiedades/`, `/propiedades/<id>/` |
| RF-04 | Modificar propiedad y corregir modalidad por error | `propiedades/views.editar`, `servicios.corregir_modalidad` | `/propiedades/<id>/editar/`, `/modalidad/` |
| RF-05, 06 | Cambio de modalidad desde el mes siguiente; una por mes | `propiedades/servicios.programar_cambio` (+ índice parcial y CHECK en SQL) | `/propiedades/<id>/modalidad/` |
| RF-08, 09, 10 | Contratos (arrendamiento/administración), 20/25/30 %, solo PDF ≤ 10 MB | `contratos/forms.py`, `nucleo/servicios/archivos.py` | `/contratos/nuevo/<tipo>/` |
| RF-11 | Descarga de PDF solo a usuarios con permiso | `nucleo/views.documento_descargar`, `permisos.py` | `/documentos/<id>/descargar/` |
| RF-12, 13 | Estado Vigente/Vencido/Terminado y alerta de vencimiento | `contratos/servicios.actualizar_estados`, `nucleo/servicios/fechas.py` | `/contratos/`, panel |
| RF-14, 15 | Renovación = contrato nuevo vinculado; el anterior queda Terminado | `contratos/servicios.registrar_contrato(anterior=…)` | `/contratos/<id>/renovar/` |
| RF-18, 19 | Pagos de canon (parcial, superior, saldo a favor) y recibo PDF | `movimientos/servicios.registrar_pago_canon`, `nucleo/servicios/pdfs.recibo_pdf` | `/movimientos/pagos/nuevo/`, `…/<id>/recibo/` |
| RF-20 | Gastos/ingresos por categoría (con o sin documento) y devoluciones; categorías administrables | `movimientos/servicios.registrar_movimiento`, `registrar_devolucion`, `views.registrar`, `categorias` | `/movimientos/registrar/`, `/devoluciones/nueva/`, `/movimientos/categorias/` |
| RF-21 | Facturas y comprobantes (PDF, fotos y capturas leídos con IA), revisión y confirmación | `movimientos/views.nuevo`, `registrar`, `nucleo/servicios/ia.py` | `/movimientos/nuevo/` → `/movimientos/registrar/` |
| RF-22 | Ingresos y egresos por propiedad y mes | `movimientos/views.lista` | `/movimientos/` |
| RF-23 | Anular movimiento (fecha, motivo, usuario) en mes abierto | `movimientos/servicios.anular_movimiento` | `/movimientos/<id>/anular/` |
| RF-24 | Personas externas (inquilino y/o administrador externo) y asignación a propiedades | `personas/`, `contratos` (contrato de administración) | `/contratos/personas/` |
| RF-31–34 | Inventario, estados, reposición, valor activo | `inventario/servicios.py` | `/inventario/` |
| RF-35 | Acta de entrega valorizada (PDF) | `inventario/views.acta` | `/inventario/propiedad/<id>/acta/` |
| RF-42 | Inicio de sesión y acceso por rol | `nucleo/views.acceso`, `nucleo/permisos.py` | `/acceso/`, `/usuarios/` |
| (extensión) | Registro de usuarios desde la plataforma (rol Propietario) — no está en el SRS | `nucleo/views.registro`, `forms.FormularioRegistro` | `/registro/` |

## Incremento 2 (carpetas que solo existen en el paquete 2)
| RF | Qué hace | Código | Ruta |
|---|---|---|---|
| RF-07 | Visitas periódicas y visita de cierre | `visitas/` | `/visitas/propiedad/<id>/` |
| RF-16, 17 | Terminación anticipada y penalidad | `terminaciones/` | `/terminaciones/contrato/<id>/` |
| RF-25 | Catálogo de plataformas | `plataformas/` | `/plataformas/` |
| RF-26, 27 | Carga de informe mensual + IA + confirmación | `liquidaciones/views.informe_*` | `/informes/cargar/`, `/informes/confirmar/` |
| RF-28, 29 | Comisión (porcentaje del contrato sobre el bruto) y liquidación | `liquidaciones/servicios.confirmar_informe`, `calculos.calcular_comision` | `/liquidaciones/` |
| RF-30 | Factura del administrador y pago de la comisión sin duplicar egresos | `liquidaciones/servicios.registrar_factura`, `registrar_pago_comision` | `/liquidaciones/<id>/factura/`, `/pagos/` |
| RF-36, 37 | Utilidad neta y reporte consolidado con gráfico | `reportes/servicios.calcular` | `/reportes/` |
| RF-38, 39 | Exportación PDF / Excel / CSV | `reportes/views.exportar` | `/reportes/exportar/?formato=pdf|xlsx|csv` |
| RF-40, 41 | Cierre de período y condiciones de bloqueo | `reportes/servicios.cerrar_periodo`, `pendientes_de_cierre` | `/periodos/` |

## Cómo se separan
`SWGI_INCREMENTO=1` (y la ausencia de las carpetas I2) desactiva rutas, menús y pantallas del Incremento 2. El código del I1 **no importa** nada del I2
(verificado automáticamente al empaquetar). El esquema SQL es el mismo en ambos: las 32 tablas se crean desde el inicio porque el modelo es único.
