-- Este archivo esta en UTF-8. La siguiente linea evita errores de codificacion
-- con psql en Windows (que usa WIN1252 por defecto). Debe ir antes de cualquier tilde.
SET client_encoding = 'UTF8';

-- Pruebas de integridad del modelo físico (se ejecutan con psql y NO dejan datos: terminan en ROLLBACK).
--   psql -U swgi -d inmobiliaria -v ON_ERROR_STOP=1 -f db/pruebas_integridad.sql
-- Cada prueba "debe_fallar" confirma que la base RECHAZA un dato inválido; "debe_pasar" confirma que acepta uno válido.
\set ON_ERROR_STOP on
\o /dev/null
BEGIN;

CREATE FUNCTION pg_temp.debe_fallar(p_desc text, p_sql text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        RAISE NOTICE 'OK     rechazado: %  [%]', p_desc, SQLSTATE;
        RETURN;
    END;
    RAISE EXCEPTION 'FALLO: la base aceptó un dato inválido -> %', p_desc;
END $$;

CREATE FUNCTION pg_temp.debe_pasar(p_desc text, p_sql text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE p_sql;
    RAISE NOTICE 'OK     aceptado:  %', p_desc;
EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'FALLO: la base rechazó un dato válido -> % (%)', p_desc, SQLERRM;
END $$;

-- ---------- datos base ----------
INSERT INTO personas (email, nombre_persona) VALUES ('prueba@swgi.test', 'Prueba');
INSERT INTO usuarios (id_rol, id_persona, nombre_usuario, contrasena)
    SELECT r.id_rol, p.id_persona, 'Prueba', 'x' FROM roles r, personas p
    WHERE r.nombre_roles = 'Propietario' AND p.email = 'prueba@swgi.test';
INSERT INTO propiedades (id_estado, id_tipo_inmueble, id_usuario, nombre_propiedad)
    SELECT e.id_estado, t.id_tipo_inmueble, u.id_usuario, 'Prop de prueba'
    FROM estados e, tipos_inmueble t, usuarios u
    WHERE e.entidad_estados = 'PROPIEDAD' AND e.nombre_estado = 'Activa' AND t.nombre_tipo = 'Casa' AND u.id_persona = (SELECT id_persona FROM personas WHERE email = 'prueba@swgi.test');
INSERT INTO documentos (id_propiedad, ruta, tamano) SELECT id_propiedad, 'contratos/1/a.pdf', 1000 FROM propiedades WHERE nombre_propiedad = 'Prop de prueba';
INSERT INTO documentos (id_propiedad, ruta, tamano) SELECT id_propiedad, 'informes/1/b.pdf', 1000 FROM propiedades WHERE nombre_propiedad = 'Prop de prueba';
INSERT INTO contratos (id_estado, id_documento, fecha_firma, fecha_inicio, fecha_fin)
    SELECT e.id_estado, d.id_documento, DATE '2026-01-01', DATE '2026-01-01', DATE '2027-01-01'
    FROM estados e, documentos d WHERE e.entidad_estados = 'CONTRATO' AND e.nombre_estado = 'Vigente' AND d.ruta = 'contratos/1/a.pdf';
INSERT INTO personas (ci_ruc, nombre_persona) VALUES ('0999999999', 'Administrador de prueba');
INSERT INTO usuarios_externos (id_persona) SELECT id_persona FROM personas WHERE ci_ruc = '0999999999';
INSERT INTO administradores_externos (id_usuario_externo)
    SELECT ue.id_externo FROM usuarios_externos ue JOIN personas p ON p.id_persona = ue.id_persona WHERE p.ci_ruc = '0999999999';
INSERT INTO periodos_mensuales (anio, mes) VALUES (2026, 11);

-- ---------- RN-01: comisión entre 0 y 100 (la aplicación limita a 20/25/30 y a los porcentajes habilitados) ----------
SELECT pg_temp.debe_fallar('contrato de administración con comisión 0 %',
 $$INSERT INTO contrato_administracion (id_contrato, id_administrador_externo, porcentaje_comision)
   SELECT c.id_contrato, a.id_administrador_externo, 0 FROM contratos c, administradores_externos a$$);
SELECT pg_temp.debe_fallar('contrato de administración con comisión 100 %',
 $$INSERT INTO contrato_administracion (id_contrato, id_administrador_externo, porcentaje_comision)
   SELECT c.id_contrato, a.id_administrador_externo, 100 FROM contratos c, administradores_externos a$$);
SELECT pg_temp.debe_pasar('contrato de administración con comisión 25 %',
 $$INSERT INTO contrato_administracion (id_contrato, id_administrador_externo, porcentaje_comision)
   SELECT c.id_contrato, a.id_administrador_externo, 25 FROM contratos c, administradores_externos a$$);
SELECT pg_temp.debe_fallar('segundo contrato de administración sobre el mismo contrato (1:1)',
 $$INSERT INTO contrato_administracion (id_contrato, id_administrador_externo, porcentaje_comision)
   SELECT c.id_contrato, a.id_administrador_externo, 20 FROM contratos c, administradores_externos a$$);

-- ---------- contratos ----------
SELECT pg_temp.debe_fallar('contrato con fecha_fin <= fecha_inicio',
 $$INSERT INTO contratos (id_estado, id_documento, fecha_firma, fecha_inicio, fecha_fin)
   SELECT e.id_estado, d.id_documento, DATE '2026-01-01', DATE '2026-06-01', DATE '2026-06-01'
   FROM estados e, documentos d WHERE e.entidad_estados='CONTRATO' AND e.nombre_estado='Vigente' AND d.ruta='informes/1/b.pdf'$$);
SELECT pg_temp.debe_fallar('contrato con dias_alerta <= 0',
 $$UPDATE contratos SET dias_alerta = 0$$);

-- ---------- documentos ----------
SELECT pg_temp.debe_fallar('documento con ruta repetida',
 $$INSERT INTO documentos (id_propiedad, ruta, tamano) SELECT id_propiedad, 'contratos/1/a.pdf', 5 FROM propiedades$$);
SELECT pg_temp.debe_fallar('documento de tamaño 0',
 $$INSERT INTO documentos (id_propiedad, ruta, tamano) SELECT id_propiedad, 'x/y.pdf', 0 FROM propiedades$$);

-- ---------- RN-05: una sola modalidad vigente y cierre a fin de mes ----------
SELECT pg_temp.debe_pasar('primera modalidad abierta',
 $$INSERT INTO propiedad_modalidad_renta (id_modalidad, id_propiedad, fecha_inicio)
   SELECT m.id_modalidad, p.id_propiedad, DATE '2026-01-01' FROM modalidad_renta m, propiedades p WHERE m.nombre_modalidad='Tradicional'$$);
SELECT pg_temp.debe_fallar('segunda modalidad abierta en la misma propiedad',
 $$INSERT INTO propiedad_modalidad_renta (id_modalidad, id_propiedad, fecha_inicio)
   SELECT m.id_modalidad, p.id_propiedad, DATE '2026-03-01' FROM modalidad_renta m, propiedades p WHERE m.nombre_modalidad='Temporal'$$);
SELECT pg_temp.debe_fallar('cierre de modalidad a mitad de mes',
 $$UPDATE propiedad_modalidad_renta SET fecha_fin = DATE '2026-06-15'$$);
SELECT pg_temp.debe_pasar('cierre de modalidad el último día del mes',
 $$UPDATE propiedad_modalidad_renta SET fecha_fin = DATE '2026-06-30'$$);

-- ---------- períodos ----------
SELECT pg_temp.debe_fallar('período con mes 13', $$INSERT INTO periodos_mensuales (anio, mes) VALUES (2026, 13)$$);
SELECT pg_temp.debe_fallar('período repetido',   $$INSERT INTO periodos_mensuales (anio, mes) VALUES (2026, 11)$$);

-- ---------- movimientos financieros ----------
SELECT pg_temp.debe_fallar('movimiento con monto 0',
 $$INSERT INTO movimientos_financieros (id_estado, id_periodo, id_propiedad, id_categoria, tipo_movimiento, fecha_efectiva, monto)
   SELECT e.id_estado, pe.id_periodo, p.id_propiedad, c.id_categoria, 'EGRESO', DATE '2026-11-05', 0
   FROM estados e, periodos_mensuales pe, propiedades p, categorias c
   WHERE e.nombre_estado='Activo' AND e.entidad_estados='MOVIMIENTO' AND pe.mes=11 AND pe.anio=2026 AND c.nombre_categoria='Luz'$$);
SELECT pg_temp.debe_fallar('movimiento con tipo desconocido',
 $$INSERT INTO movimientos_financieros (id_estado, id_periodo, id_propiedad, id_categoria, tipo_movimiento, fecha_efectiva, monto)
   SELECT e.id_estado, pe.id_periodo, p.id_propiedad, c.id_categoria, 'OTRO', DATE '2026-11-05', 10
   FROM estados e, periodos_mensuales pe, propiedades p, categorias c
   WHERE e.nombre_estado='Activo' AND e.entidad_estados='MOVIMIENTO' AND pe.mes=11 AND pe.anio=2026 AND c.nombre_categoria='Luz'$$);
SELECT pg_temp.debe_pasar('egreso válido',
 $$INSERT INTO movimientos_financieros (id_estado, id_periodo, id_propiedad, id_categoria, tipo_movimiento, fecha_efectiva, monto)
   SELECT e.id_estado, pe.id_periodo, p.id_propiedad, c.id_categoria, 'EGRESO', DATE '2026-11-05', 45.50
   FROM estados e, periodos_mensuales pe, propiedades p, categorias c
   WHERE e.nombre_estado='Activo' AND e.entidad_estados='MOVIMIENTO' AND pe.mes=11 AND pe.anio=2026 AND c.nombre_categoria='Luz'$$);
SELECT pg_temp.debe_fallar('anulación con fecha pero sin motivo',
 $$UPDATE movimientos_financieros SET fecha_anulacion = now()$$);
SELECT pg_temp.debe_pasar('anulación con fecha y motivo',
 $$UPDATE movimientos_financieros SET fecha_anulacion = now(), motivo_anulacion = 'Error de captura'$$);

-- ---------- saldos a favor ----------
INSERT INTO contratos (id_estado, id_documento, fecha_firma, fecha_inicio, fecha_fin)
    SELECT e.id_estado, d.id_documento, DATE '2026-01-01', DATE '2026-01-01', DATE '2027-01-01'
    FROM estados e, documentos d WHERE e.entidad_estados='CONTRATO' AND e.nombre_estado='Vigente' AND d.ruta='informes/1/b.pdf';
INSERT INTO personas (ci_ruc, nombre_persona) VALUES ('0888888888', 'Inquilino de prueba');
INSERT INTO usuarios_externos (id_persona) SELECT id_persona FROM personas WHERE ci_ruc = '0888888888';
INSERT INTO inquilinos (id_externo)
    SELECT ue.id_externo FROM usuarios_externos ue JOIN personas p ON p.id_persona = ue.id_persona WHERE p.ci_ruc = '0888888888';
INSERT INTO contrato_arrendamiento (id_contrato, id_inquilino, garantia, pago_mensual, dia_pago)
    SELECT (SELECT max(id_contrato) FROM contratos), i.id_inquilino, 450, 450, 5 FROM inquilinos i;
INSERT INTO movimientos_financieros (id_estado, id_periodo, id_propiedad, id_categoria, tipo_movimiento, fecha_efectiva, monto)
    SELECT e.id_estado, pe.id_periodo, p.id_propiedad, c.id_categoria, 'INGRESO', DATE '2026-11-05', 500
    FROM estados e, periodos_mensuales pe, propiedades p, categorias c
    WHERE e.nombre_estado='Activo' AND e.entidad_estados='MOVIMIENTO' AND pe.mes=11 AND pe.anio=2026 AND c.nombre_categoria='Canon de arrendamiento';
INSERT INTO pago_arrendamiento (id_movimiento, id_contrato_arrendamiento, numero_recibo, fecha_pago, importe_pagado)
    SELECT (SELECT max(id_movimiento) FROM movimientos_financieros), ca.id_contrato_arrendamiento, 'R-2026-000001', DATE '2026-11-05', 500 FROM contrato_arrendamiento ca;
SELECT pg_temp.debe_fallar('pago con importe 0',
 $$UPDATE pago_arrendamiento SET importe_pagado = 0$$);
SELECT pg_temp.debe_pasar('saldo a favor de 50',
 $$INSERT INTO saldos_favor (id_pago_arrendamiento, importe_favor) SELECT id_pago_arrendamiento, 50 FROM pago_arrendamiento$$);
SELECT pg_temp.debe_fallar('saldo aplicado mayor que el saldo a favor',
 $$UPDATE saldos_favor SET importe_aplicado = 60$$);
SELECT pg_temp.debe_pasar('saldo aplicado parcial',
 $$UPDATE saldos_favor SET importe_aplicado = 20$$);
SELECT pg_temp.debe_fallar('segundo saldo a favor para el mismo pago (1:1)',
 $$INSERT INTO saldos_favor (id_pago_arrendamiento, importe_favor) SELECT id_pago_arrendamiento, 10 FROM pago_arrendamiento$$);

-- ---------- informes y comisiones ----------
INSERT INTO informes_mensuales (id_plataforma, id_estado, id_periodo, id_administrador_externo, id_documento, id_propiedad, ingresos_brutos)
    SELECT pl.id_plataforma, e.id_estado, pe.id_periodo, a.id_administrador_externo, d.id_documento, p.id_propiedad, 1000
    FROM plataformas pl, estados e, periodos_mensuales pe, administradores_externos a, documentos d, propiedades p
    WHERE pl.nombre_plataforma='Airbnb' AND e.entidad_estados='INFORME' AND e.nombre_estado='Confirmado'
      AND pe.mes=11 AND pe.anio=2026 AND d.ruta='informes/1/b.pdf';
SELECT pg_temp.debe_fallar('segundo informe de la misma propiedad, período y plataforma',
 $$INSERT INTO informes_mensuales (id_plataforma, id_estado, id_periodo, id_administrador_externo, id_documento, id_propiedad, ingresos_brutos)
   SELECT pl.id_plataforma, e.id_estado, pe.id_periodo, a.id_administrador_externo, d.id_documento, p.id_propiedad, 5
   FROM plataformas pl, estados e, periodos_mensuales pe, administradores_externos a, documentos d, propiedades p
   WHERE pl.nombre_plataforma='Airbnb' AND e.entidad_estados='INFORME' AND e.nombre_estado='Confirmado'
     AND pe.mes=11 AND pe.anio=2026 AND d.ruta='informes/1/b.pdf'$$);
SELECT pg_temp.debe_fallar('informe con ingreso bruto negativo', $$UPDATE informes_mensuales SET ingresos_brutos = -1$$);
SELECT pg_temp.debe_fallar('comisión con porcentaje 120 %',
 $$INSERT INTO comisiones (id_estado, id_informe, id_contrato_administracion, importe_comision, importe_restante, porcentaje_aplicado)
   SELECT e.id_estado, i.id_informe, ca.id_contrato_administracion, 180, 820, 120
   FROM estados e, informes_mensuales i, contrato_administracion ca WHERE e.entidad_estados='COMISION' AND e.nombre_estado='Calculada'$$);
SELECT pg_temp.debe_pasar('comisión 25 % = 250 y restante 750',
 $$INSERT INTO comisiones (id_estado, id_informe, id_contrato_administracion, importe_comision, importe_restante, porcentaje_aplicado)
   SELECT e.id_estado, i.id_informe, ca.id_contrato_administracion, 250, 750, 25
   FROM estados e, informes_mensuales i, contrato_administracion ca WHERE e.entidad_estados='COMISION' AND e.nombre_estado='Calculada'$$);
SELECT pg_temp.debe_fallar('segunda comisión para el mismo informe (1:1)',
 $$INSERT INTO comisiones (id_estado, id_informe, id_contrato_administracion, importe_comision, importe_restante, porcentaje_aplicado)
   SELECT e.id_estado, i.id_informe, ca.id_contrato_administracion, 250, 750, 25
   FROM estados e, informes_mensuales i, contrato_administracion ca WHERE e.entidad_estados='COMISION' AND e.nombre_estado='Calculada'$$);

-- ---------- facturas ----------
SELECT pg_temp.debe_pasar('factura del administrador',
 $$INSERT INTO facturas_administrador (id_administrador_externo, id_documento, numero_factura, fecha_emision, importe_facturas)
   SELECT a.id_administrador_externo, d.id_documento, '001-001-000000001', DATE '2026-11-30', 250
   FROM administradores_externos a, documentos d WHERE d.ruta='informes/1/b.pdf'$$);
SELECT pg_temp.debe_fallar('factura repetida del mismo administrador',
 $$INSERT INTO facturas_administrador (id_administrador_externo, id_documento, numero_factura, fecha_emision, importe_facturas)
   SELECT a.id_administrador_externo, d.id_documento, '001-001-000000001', DATE '2026-11-30', 250
   FROM administradores_externos a, documentos d WHERE d.ruta='informes/1/b.pdf'$$);

-- ---------- inventario ----------
SELECT pg_temp.debe_fallar('ítem con cantidad 0',
 $$INSERT INTO items_inventario (id_estado, id_propiedad, id_categoria, descripcion_item, cantidad, valor_unitario)
   SELECT e.id_estado, p.id_propiedad, c.id_categoria, 'Silla', 0, 10 FROM estados e, propiedades p, categorias c
   WHERE e.entidad_estados='ITEM' AND e.nombre_estado='Nuevo' AND c.nombre_categoria='Mobiliario'$$);
SELECT pg_temp.debe_fallar('ítem con valor unitario negativo',
 $$INSERT INTO items_inventario (id_estado, id_propiedad, id_categoria, descripcion_item, cantidad, valor_unitario)
   SELECT e.id_estado, p.id_propiedad, c.id_categoria, 'Silla', 1, -1 FROM estados e, propiedades p, categorias c
   WHERE e.entidad_estados='ITEM' AND e.nombre_estado='Nuevo' AND c.nombre_categoria='Mobiliario'$$);
SELECT pg_temp.debe_pasar('ítem válido',
 $$INSERT INTO items_inventario (id_estado, id_propiedad, id_categoria, descripcion_item, cantidad, valor_unitario)
   SELECT e.id_estado, p.id_propiedad, c.id_categoria, 'Silla', 4, 25.00 FROM estados e, propiedades p, categorias c
   WHERE e.entidad_estados='ITEM' AND e.nombre_estado='Nuevo' AND c.nombre_categoria='Mobiliario'$$);
SELECT pg_temp.debe_fallar('ítem que se reemplaza a sí mismo', $$UPDATE items_inventario SET id_item_remplazo = id_item$$);

-- ---------- usuarios, catálogos y borrado ----------
SELECT pg_temp.debe_fallar('correo de persona repetido', $$INSERT INTO personas (email, nombre_persona) VALUES ('prueba@swgi.test', 'Otro')$$);
SELECT pg_temp.debe_fallar('cédula/RUC repetida', $$INSERT INTO personas (ci_ruc, nombre_persona) VALUES ('0999999999', 'Duplicado')$$);
SELECT pg_temp.debe_fallar('dos usuarios con la misma persona (1:1)',
 $$INSERT INTO usuarios (id_rol, id_persona, nombre_usuario, contrasena)
   SELECT r.id_rol, p.id_persona, 'Doble', 'x' FROM roles r, personas p WHERE p.email = 'prueba@swgi.test' LIMIT 1$$);
SELECT pg_temp.debe_fallar('dos registros externos con la misma persona (1:1)',
 $$INSERT INTO usuarios_externos (id_persona) SELECT id_persona FROM personas WHERE ci_ruc = '0999999999'$$);
SELECT pg_temp.debe_fallar('teléfono repetido para la misma persona',
 $$INSERT INTO telefonos_usuarios_externos (id_persona, telefono) SELECT id_persona, '0990000000' FROM personas WHERE ci_ruc = '0999999999' UNION ALL SELECT id_persona, '0990000000' FROM personas WHERE ci_ruc = '0999999999'$$);
SELECT pg_temp.debe_pasar('varias personas sin cédula (NULL no cuenta como repetido)',
 $$INSERT INTO personas (email, nombre_persona) VALUES ('a@swgi.test', 'A'), ('b@swgi.test', 'B')$$);
SELECT pg_temp.debe_fallar('estado con entidad inválida', $$INSERT INTO estados (entidad_estados, nombre_estado) VALUES ('OTRA', 'X')$$);
SELECT pg_temp.debe_fallar('borrar una propiedad con documentos y contratos (sin cascada)', $$DELETE FROM propiedades$$);
SELECT pg_temp.debe_fallar('borrar un rol en uso', $$DELETE FROM roles$$);

\o
\echo
\echo 'TODAS LAS PRUEBAS DE INTEGRIDAD PASARON (se revierte todo con ROLLBACK).'
ROLLBACK;
