-- Este archivo esta en UTF-8. La siguiente linea evita errores de codificacion
-- con psql en Windows (que usa WIN1252 por defecto). Debe ir antes de cualquier tilde.
SET client_encoding = 'UTF8';

-- =====================================================================
--  Sistema Web de Gestión Inmobiliaria — MODELO FÍSICO (PostgreSQL)
--  Basado en: Modelo_Logico.drawio (versión corregida con la tabla Personas) y SRS v1.x
--  Probado en PostgreSQL 16; compatible con PostgreSQL 17.
--
--  Cómo ejecutarlo (se recomienda una base de datos nueva o vacía;
--  si ya existían estas tablas, el script las borra y las vuelve a crear):
--     createdb -U <usuario> inmobiliaria
--     psql -U <usuario> -d inmobiliaria -f Modelo_Fisico_PostgreSQL_Inmobiliaria.sql
--  En pgAdmin: abrir Query Tool sobre la base y ejecutar todo el archivo.
--
--  Convenciones:
--     * Claves primarias: INTEGER GENERATED ALWAYS AS IDENTITY.
--     * Importes: NUMERIC(14,2)  (RNF-02: tipo NUMERIC de 2 decimales).
--     * Las relaciones 1:1 del modelo lógico se implementan con UNIQUE
--       en la clave foránea de la tabla dependiente.
--     * Nombres de restricciones: pk_, fk_, uq_, ck_ + tabla.
--  Los comentarios [PROPUESTO] marcan decisiones que el SRS no define y
--  que conviene confirmar con el docente.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- 0. LIMPIEZA: borra las 32 tablas de este proyecto si ya existen, para que
--    el script se pueda volver a ejecutar sin el error "la relación ya existe".
--    ATENCIÓN: elimina también los datos que tengan esas tablas.
--    No toca ninguna otra tabla de la base.
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS
    roles,
    personas,
    usuarios,
    tipos_inmueble,
    estados,
    categorias,
    modalidad_renta,
    plataformas,
    periodos_mensuales,
    usuarios_externos,
    telefonos_usuarios_externos,
    inquilinos,
    administradores_externos,
    propiedades,
    propiedad_modalidad_renta,
    visitas,
    items_inventario,
    historial_inventario,
    documentos,
    contratos,
    contrato_administracion,
    contrato_arrendamiento,
    informes_mensuales,
    movimientos_financieros,
    resumenes_mensuales,
    facturas_administrador,
    comisiones,
    pago_comision,
    pago_arrendamiento,
    saldos_favor,
    auditorias,
    accion_auditorias
CASCADE;

-- ---------------------------------------------------------------------
-- 1. CATÁLOGOS Y SEGURIDAD
-- ---------------------------------------------------------------------

CREATE TABLE roles (
    id_rol            INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_roles      VARCHAR(50)  NOT NULL,
    descripcion_roles VARCHAR(200),
    CONSTRAINT pk_roles PRIMARY KEY (id_rol),
    CONSTRAINT uq_roles_nombre UNIQUE (nombre_roles)
);

-- Datos de identidad compartidos por los usuarios del sistema y por las
-- personas externas (inquilinos y administradores externos).
-- [PROPUESTO] ci_ruc admite NULL porque un usuario del sistema que se registra
-- no siempre tiene su cédula cargada; para las personas externas la
-- aplicación la exige. UNIQUE no se rompe con varios NULL en PostgreSQL.
-- [PROPUESTO] email es UNIQUE (antes lo era usuarios.email_usuario) porque
-- identifica al usuario al iniciar sesión; admite NULL para personas externas
-- sin correo.
CREATE TABLE personas (
    id_persona     INTEGER GENERATED ALWAYS AS IDENTITY,
    ci_ruc         VARCHAR(20),             -- en el diagrama: "ci/ruc"
    email          VARCHAR(150),
    nombre_persona VARCHAR(100) NOT NULL,
    apellido       VARCHAR(100),            -- puede ser vacío si es empresa (RUC)
    CONSTRAINT pk_personas PRIMARY KEY (id_persona),
    CONSTRAINT uq_personas_ci_ruc UNIQUE (ci_ruc),
    CONSTRAINT uq_personas_email UNIQUE (email)
);

-- Datos de la persona (nombre, apellido, correo, CI/RUC): ver tabla personas.
-- Relación 1:1 usuarios — personas (UNIQUE en la FK). El correo para iniciar
-- sesión se toma de personas.email.
CREATE TABLE usuarios (
    id_usuario     INTEGER GENERATED ALWAYS AS IDENTITY,
    id_rol         INTEGER      NOT NULL,
    id_persona     INTEGER      NOT NULL,
    nombre_usuario VARCHAR(100) NOT NULL,
    -- Se guarda el HASH de la contraseña (RNF-15), nunca el texto plano.
    contrasena     VARCHAR(255) NOT NULL,
    CONSTRAINT pk_usuarios PRIMARY KEY (id_usuario),
    CONSTRAINT uq_usuarios_persona UNIQUE (id_persona),
    CONSTRAINT fk_usuarios_roles FOREIGN KEY (id_rol) REFERENCES roles (id_rol),
    CONSTRAINT fk_usuarios_personas FOREIGN KEY (id_persona) REFERENCES personas (id_persona)
);

CREATE TABLE tipos_inmueble (
    id_tipo_inmueble     INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_tipo          VARCHAR(50) NOT NULL,
    descripcion_inmueble VARCHAR(200),
    CONSTRAINT pk_tipos_inmueble PRIMARY KEY (id_tipo_inmueble),
    CONSTRAINT uq_tipos_inmueble_nombre UNIQUE (nombre_tipo)
);

-- Catálogo único de estados; 'entidad_estados' dice a qué tabla aplica cada
-- estado (por ejemplo, 'CONTRATO' o 'ITEM'). La aplicación debe usar solo
-- los estados de la entidad correspondiente.
CREATE TABLE estados (
    id_estado        INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_estado    VARCHAR(50) NOT NULL,
    entidad_estados  VARCHAR(20) NOT NULL,
    descripcion_estado VARCHAR(200),
    CONSTRAINT pk_estados PRIMARY KEY (id_estado),
    CONSTRAINT uq_estados_entidad_nombre UNIQUE (entidad_estados, nombre_estado),
    CONSTRAINT ck_estados_entidad CHECK (entidad_estados IN
        ('PROPIEDAD', 'CONTRATO', 'ITEM', 'INFORME', 'MOVIMIENTO', 'COMISION'))
);

CREATE TABLE categorias (
    id_categoria          INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_categoria      VARCHAR(80) NOT NULL,
    descripcion_categoria VARCHAR(200),
    -- INGRESO / EGRESO: categorías de movimientos; INVENTARIO: tipo de bien.
    entidad_categoria     VARCHAR(20) NOT NULL,
    CONSTRAINT pk_categorias PRIMARY KEY (id_categoria),
    CONSTRAINT uq_categorias_entidad_nombre UNIQUE (entidad_categoria, nombre_categoria),
    CONSTRAINT ck_categorias_entidad CHECK (entidad_categoria IN
        ('INGRESO', 'EGRESO', 'INVENTARIO'))
);

CREATE TABLE modalidad_renta (
    id_modalidad     INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_modalidad VARCHAR(50) NOT NULL,
    CONSTRAINT pk_modalidad_renta PRIMARY KEY (id_modalidad),
    CONSTRAINT uq_modalidad_renta_nombre UNIQUE (nombre_modalidad)
);

CREATE TABLE plataformas (
    id_plataforma     INTEGER GENERATED ALWAYS AS IDENTITY,
    nombre_plataforma VARCHAR(80) NOT NULL,
    CONSTRAINT pk_plataformas PRIMARY KEY (id_plataforma),
    CONSTRAINT uq_plataformas_nombre UNIQUE (nombre_plataforma)
);

-- Un período es un mes del calendario (cierre mensual de todo el portafolio).
CREATE TABLE periodos_mensuales (
    id_periodo   INTEGER GENERATED ALWAYS AS IDENTITY,
    anio         SMALLINT NOT NULL,
    mes          SMALLINT NOT NULL,
    -- NULL = período abierto; con fecha = período cerrado e irreversible (RN-10).
    fecha_cierre DATE,
    CONSTRAINT pk_periodos_mensuales PRIMARY KEY (id_periodo),
    CONSTRAINT uq_periodos_anio_mes UNIQUE (anio, mes),
    CONSTRAINT ck_periodos_anio CHECK (anio BETWEEN 2000 AND 2100),
    CONSTRAINT ck_periodos_mes CHECK (mes BETWEEN 1 AND 12)
);

-- ---------------------------------------------------------------------
-- 2. PERSONAS Y PERSONAS EXTERNAS (inquilinos y administradores externos)
-- ---------------------------------------------------------------------

-- Persona externa (inquilino o administrador externo). Relación 1:1 con
-- personas (UNIQUE en la FK): los datos de identidad viven en personas.
CREATE TABLE usuarios_externos (
    id_externo INTEGER GENERATED ALWAYS AS IDENTITY,
    id_persona INTEGER NOT NULL,
    CONSTRAINT pk_usuarios_externos PRIMARY KEY (id_externo),
    CONSTRAINT uq_usuarios_externos_persona UNIQUE (id_persona),
    CONSTRAINT fk_usuarios_externos_personas FOREIGN KEY (id_persona)
        REFERENCES personas (id_persona)
);

-- Los teléfonos pertenecen a la persona (usuario del sistema o externo).
CREATE TABLE telefonos_usuarios_externos (
    id_telefono INTEGER GENERATED ALWAYS AS IDENTITY,
    id_persona  INTEGER     NOT NULL,
    telefono    VARCHAR(20) NOT NULL,
    CONSTRAINT pk_telefonos_usuarios_externos PRIMARY KEY (id_telefono),
    CONSTRAINT uq_telefonos_persona_telefono UNIQUE (id_persona, telefono),
    CONSTRAINT fk_telefonos_personas FOREIGN KEY (id_persona)
        REFERENCES personas (id_persona)
);

-- Relación 1:1 con usuarios_externos (UNIQUE en la FK).
CREATE TABLE inquilinos (
    id_inquilino INTEGER GENERATED ALWAYS AS IDENTITY,
    id_externo   INTEGER NOT NULL,
    CONSTRAINT pk_inquilinos PRIMARY KEY (id_inquilino),
    CONSTRAINT uq_inquilinos_externo UNIQUE (id_externo),
    CONSTRAINT fk_inquilinos_usuarios_externos FOREIGN KEY (id_externo)
        REFERENCES usuarios_externos (id_externo)
);

-- Relación 1:1 con usuarios_externos (UNIQUE en la FK). La columna se llama
-- id_usuario_externo como en el modelo lógico, aunque referencia a
-- usuarios_externos.id_externo (en inquilinos la misma FK se llama id_externo).
CREATE TABLE administradores_externos (
    id_administrador_externo INTEGER GENERATED ALWAYS AS IDENTITY,
    id_usuario_externo       INTEGER NOT NULL,
    CONSTRAINT pk_administradores_externos PRIMARY KEY (id_administrador_externo),
    CONSTRAINT uq_administradores_usuario_externo UNIQUE (id_usuario_externo),
    CONSTRAINT fk_administradores_usuarios_externos FOREIGN KEY (id_usuario_externo)
        REFERENCES usuarios_externos (id_externo)
);

-- ---------------------------------------------------------------------
-- 3. PROPIEDADES
-- ---------------------------------------------------------------------

CREATE TABLE propiedades (
    id_propiedad          INTEGER GENERATED ALWAYS AS IDENTITY,
    id_estado             INTEGER      NOT NULL,
    id_tipo_inmueble      INTEGER      NOT NULL,
    id_usuario            INTEGER      NOT NULL,   -- usuario propietario de la propiedad
    nombre_propiedad      VARCHAR(120) NOT NULL,
    descripcion_propiedad TEXT,
    provincia             VARCHAR(80),
    ciudad                VARCHAR(80),
    parroquia             VARCHAR(80),
    calle_principal       VARCHAR(120),
    calle_secundaria      VARCHAR(120),
    direccion             VARCHAR(250),
    -- Número de predio o clave catastral, según lo que elija el usuario. Se guarda con el
    -- prefijo del tipo elegido: 'PREDIO:<valor>' o 'CATASTRAL:<valor>'.
    identificador         VARCHAR(60),
    CONSTRAINT pk_propiedades PRIMARY KEY (id_propiedad),
    CONSTRAINT fk_propiedades_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_propiedades_tipos_inmueble FOREIGN KEY (id_tipo_inmueble)
        REFERENCES tipos_inmueble (id_tipo_inmueble),
    CONSTRAINT fk_propiedades_usuarios FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario)
);

-- Historial de modalidades de una propiedad (RN-05: una sola vigente, con
-- corte a fin de mes y conservando el historial).
CREATE TABLE propiedad_modalidad_renta (
    id_propiedad_modalidad INTEGER GENERATED ALWAYS AS IDENTITY,
    id_modalidad           INTEGER NOT NULL,
    id_propiedad           INTEGER NOT NULL,
    fecha_inicio           DATE    NOT NULL,
    fecha_fin              DATE,   -- NULL = modalidad vigente
    CONSTRAINT pk_propiedad_modalidad_renta PRIMARY KEY (id_propiedad_modalidad),
    CONSTRAINT uq_prop_modalidad_inicio UNIQUE (id_propiedad, fecha_inicio),
    CONSTRAINT fk_prop_modalidad_modalidad FOREIGN KEY (id_modalidad)
        REFERENCES modalidad_renta (id_modalidad),
    CONSTRAINT fk_prop_modalidad_propiedad FOREIGN KEY (id_propiedad)
        REFERENCES propiedades (id_propiedad),
    CONSTRAINT ck_prop_modalidad_fechas CHECK (fecha_fin IS NULL OR fecha_fin >= fecha_inicio),
    -- El cierre de una modalidad ocurre siempre el último día del mes.
    CONSTRAINT ck_prop_modalidad_fin_de_mes CHECK (
        fecha_fin IS NULL OR
        fecha_fin = (date_trunc('month', fecha_fin::timestamp) + INTERVAL '1 month' - INTERVAL '1 day')::date)
);
-- Una propiedad solo puede tener UNA modalidad vigente a la vez.
CREATE UNIQUE INDEX uq_prop_modalidad_vigente
    ON propiedad_modalidad_renta (id_propiedad) WHERE fecha_fin IS NULL;

CREATE TABLE visitas (
    id_visita             INTEGER GENERATED ALWAYS AS IDENTITY,
    id_usuario            INTEGER NOT NULL,
    id_propiedad          INTEGER NOT NULL,
    fecha_visita          DATE    NOT NULL,
    observaciones_visitas TEXT,
    CONSTRAINT pk_visitas PRIMARY KEY (id_visita),
    CONSTRAINT fk_visitas_usuarios FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario),
    CONSTRAINT fk_visitas_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad)
);

-- ---------------------------------------------------------------------
-- 4. INVENTARIO
-- ---------------------------------------------------------------------

CREATE TABLE items_inventario (
    id_item            INTEGER GENERATED ALWAYS AS IDENTITY,
    id_estado          INTEGER        NOT NULL,
    id_propiedad       INTEGER        NOT NULL,
    id_categoria       INTEGER        NOT NULL,
    -- Ítem que reemplaza a este cuando se da de baja (RN-20); puede ser NULL.
    id_item_remplazo   INTEGER,
    descripcion_item   VARCHAR(250)   NOT NULL,
    observaciones_item TEXT,
    cantidad           INTEGER        NOT NULL,
    valor_unitario     NUMERIC(14,2)  NOT NULL,
    fecha_registro     DATE           NOT NULL DEFAULT CURRENT_DATE,
    -- Fecha en que el bien empezó a formar parte de la propiedad (hoy o anterior).
    fecha_incorporacion DATE          NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT pk_items_inventario PRIMARY KEY (id_item),
    CONSTRAINT fk_items_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_items_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad),
    CONSTRAINT fk_items_categorias FOREIGN KEY (id_categoria) REFERENCES categorias (id_categoria),
    CONSTRAINT fk_items_remplazo FOREIGN KEY (id_item_remplazo) REFERENCES items_inventario (id_item),
    CONSTRAINT ck_items_cantidad CHECK (cantidad > 0),
    CONSTRAINT ck_items_valor CHECK (valor_unitario >= 0),
    CONSTRAINT ck_items_remplazo_distinto CHECK (id_item_remplazo IS NULL OR id_item_remplazo <> id_item)
);

CREATE TABLE historial_inventario (
    id_historial_inventario INTEGER GENERATED ALWAYS AS IDENTITY,
    id_item                 INTEGER     NOT NULL,
    id_estado               INTEGER     NOT NULL,
    id_usuario              INTEGER     NOT NULL,
    fecha_cambio            TIMESTAMPTZ NOT NULL DEFAULT now(),
    observaciones_historial TEXT,
    CONSTRAINT pk_historial_inventario PRIMARY KEY (id_historial_inventario),
    CONSTRAINT fk_historial_items FOREIGN KEY (id_item) REFERENCES items_inventario (id_item),
    CONSTRAINT fk_historial_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_historial_usuarios FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario)
);

-- ---------------------------------------------------------------------
-- 5. DOCUMENTOS Y CONTRATOS
-- ---------------------------------------------------------------------

-- Los archivos viven fuera de la base (RNF-10); aquí solo metadatos y ruta.
-- El formato y el límite de tamaño (10 MB para contratos, RNF-06) los valida
-- la aplicación, porque informes y facturas admiten otros formatos (PD-05).
CREATE TABLE documentos (
    id_documento INTEGER GENERATED ALWAYS AS IDENTITY,
    id_propiedad INTEGER      NOT NULL,
    fecha_carga  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    ruta         VARCHAR(500) NOT NULL,
    tamano       BIGINT       NOT NULL,   -- en bytes
    CONSTRAINT pk_documentos PRIMARY KEY (id_documento),
    CONSTRAINT uq_documentos_ruta UNIQUE (ruta),
    CONSTRAINT fk_documentos_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad),
    CONSTRAINT ck_documentos_tamano CHECK (tamano > 0)
);

CREATE TABLE contratos (
    id_contrato        INTEGER GENERATED ALWAYS AS IDENTITY,
    id_estado          INTEGER NOT NULL,
    id_documento       INTEGER NOT NULL,
    -- Contrato anterior al renovarse o modificarse (RN-04); NULL si es el primero.
    id_contrato_renueva INTEGER,
    fecha_firma        DATE    NOT NULL,
    fecha_inicio       DATE    NOT NULL,
    fecha_fin          DATE    NOT NULL,
    -- Días de anticipación de la alerta de vencimiento; el valor por defecto
    -- está pendiente de confirmar (PD-01), por eso admite NULL.
    dias_alerta        INTEGER,
    -- [PROPUESTO] Indicador de contrato que se renueva (significado por confirmar).
    renueva            BOOLEAN NOT NULL DEFAULT FALSE,
    -- Solo aplica a terminaciones anticipadas de contratos de administración;
    -- NULL = no aplica.
    salida_justificada BOOLEAN,
    CONSTRAINT pk_contratos PRIMARY KEY (id_contrato),
    CONSTRAINT fk_contratos_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_contratos_documentos FOREIGN KEY (id_documento) REFERENCES documentos (id_documento),
    CONSTRAINT fk_contratos_renueva FOREIGN KEY (id_contrato_renueva) REFERENCES contratos (id_contrato),
    CONSTRAINT ck_contratos_fechas CHECK (fecha_fin > fecha_inicio),
    CONSTRAINT ck_contratos_dias_alerta CHECK (dias_alerta IS NULL OR dias_alerta > 0),
    CONSTRAINT ck_contratos_renueva_distinto CHECK (id_contrato_renueva IS NULL OR id_contrato_renueva <> id_contrato)
);

-- Contrato de administración (renta temporal) — 1:1 con contratos.
CREATE TABLE contrato_administracion (
    id_contrato_administracion INTEGER GENERATED ALWAYS AS IDENTITY,
    id_contrato                INTEGER       NOT NULL,
    id_administrador_externo   INTEGER       NOT NULL,
    -- Penalidad por terminación anticipada sin justificación (RN-09); NULL si no aplica.
    penalizacion               NUMERIC(14,2),
    porcentaje_comision        NUMERIC(5,2)  NOT NULL,
    CONSTRAINT pk_contrato_administracion PRIMARY KEY (id_contrato_administracion),
    CONSTRAINT uq_contrato_administracion_contrato UNIQUE (id_contrato),
    CONSTRAINT fk_contrato_admin_contratos FOREIGN KEY (id_contrato) REFERENCES contratos (id_contrato),
    CONSTRAINT fk_contrato_admin_administrador FOREIGN KEY (id_administrador_externo)
        REFERENCES administradores_externos (id_administrador_externo),
    CONSTRAINT ck_contrato_admin_penalizacion CHECK (penalizacion IS NULL OR penalizacion >= 0),
    -- RN-01: 20, 25 y 30 % de base; el administrador del sistema puede habilitar otros porcentajes.
    CONSTRAINT ck_contrato_admin_porcentaje CHECK (porcentaje_comision > 0 AND porcentaje_comision < 100)
);

-- Contrato de arrendamiento (renta tradicional) — 1:1 con contratos.
CREATE TABLE contrato_arrendamiento (
    id_contrato_arrendamiento INTEGER GENERATED ALWAYS AS IDENTITY,
    id_contrato               INTEGER       NOT NULL,
    id_inquilino              INTEGER       NOT NULL,
    garantia                  NUMERIC(14,2) NOT NULL,   -- RN-17 (0 si no hay garantía)
    pago_mensual              NUMERIC(14,2) NOT NULL,
    dia_pago                  SMALLINT      NOT NULL,   -- RN-08: primeros días de cada mes
    CONSTRAINT pk_contrato_arrendamiento PRIMARY KEY (id_contrato_arrendamiento),
    CONSTRAINT uq_contrato_arrendamiento_contrato UNIQUE (id_contrato),
    CONSTRAINT fk_contrato_arrend_contratos FOREIGN KEY (id_contrato) REFERENCES contratos (id_contrato),
    CONSTRAINT fk_contrato_arrend_inquilino FOREIGN KEY (id_inquilino) REFERENCES inquilinos (id_inquilino),
    CONSTRAINT ck_contrato_arrend_garantia CHECK (garantia >= 0),
    CONSTRAINT ck_contrato_arrend_pago CHECK (pago_mensual > 0),
    CONSTRAINT ck_contrato_arrend_dia_pago CHECK (dia_pago BETWEEN 1 AND 31)
);

-- ---------------------------------------------------------------------
-- 6. INFORMES, MOVIMIENTOS Y RESÚMENES
-- ---------------------------------------------------------------------

CREATE TABLE informes_mensuales (
    id_informe               INTEGER GENERATED ALWAYS AS IDENTITY,
    id_plataforma            INTEGER       NOT NULL,
    id_estado                INTEGER       NOT NULL,
    id_periodo               INTEGER       NOT NULL,
    id_administrador_externo INTEGER       NOT NULL,   -- quién entregó el informe
    id_documento             INTEGER       NOT NULL,   -- archivo cargado
    id_propiedad             INTEGER       NOT NULL,
    fecha_generacion         DATE          NOT NULL DEFAULT CURRENT_DATE,
    ingresos_brutos          NUMERIC(14,2) NOT NULL,
    CONSTRAINT pk_informes_mensuales PRIMARY KEY (id_informe),
    -- [PROPUESTO] Un informe por propiedad, mes y plataforma. Si el docente
    -- confirma un solo informe por propiedad y mes, quitar id_plataforma.
    CONSTRAINT uq_informes_propiedad_periodo_plataforma UNIQUE (id_propiedad, id_periodo, id_plataforma),
    CONSTRAINT fk_informes_plataformas FOREIGN KEY (id_plataforma) REFERENCES plataformas (id_plataforma),
    CONSTRAINT fk_informes_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_informes_periodos FOREIGN KEY (id_periodo) REFERENCES periodos_mensuales (id_periodo),
    CONSTRAINT fk_informes_administrador FOREIGN KEY (id_administrador_externo)
        REFERENCES administradores_externos (id_administrador_externo),
    CONSTRAINT fk_informes_documentos FOREIGN KEY (id_documento) REFERENCES documentos (id_documento),
    CONSTRAINT fk_informes_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad),
    CONSTRAINT ck_informes_ingresos CHECK (ingresos_brutos >= 0)
);

CREATE TABLE movimientos_financieros (
    id_movimiento          INTEGER GENERATED ALWAYS AS IDENTITY,
    id_estado              INTEGER       NOT NULL,   -- Activo / Anulado
    id_periodo             INTEGER       NOT NULL,
    id_propiedad           INTEGER       NOT NULL,
    id_categoria           INTEGER       NOT NULL,
    -- Comprobante PDF del movimiento (RF-21). Opcional: no todo movimiento
    -- tiene respaldo (por ejemplo, rentas fijas que no se facturan).
    id_documento           INTEGER,
    tipo_movimiento        VARCHAR(10)   NOT NULL,
    descripcion_movimiento VARCHAR(250),
    fecha_efectiva         DATE          NOT NULL,
    -- Anulación con trazabilidad (RF-23): ambos campos o ninguno.
    fecha_anulacion        TIMESTAMPTZ,
    motivo_anulacion       VARCHAR(250),
    monto                  NUMERIC(14,2) NOT NULL,
    CONSTRAINT pk_movimientos_financieros PRIMARY KEY (id_movimiento),
    CONSTRAINT fk_movimientos_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_movimientos_periodos FOREIGN KEY (id_periodo) REFERENCES periodos_mensuales (id_periodo),
    CONSTRAINT fk_movimientos_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad),
    CONSTRAINT fk_movimientos_categorias FOREIGN KEY (id_categoria) REFERENCES categorias (id_categoria),
    CONSTRAINT fk_movimientos_documentos FOREIGN KEY (id_documento) REFERENCES documentos (id_documento),
    CONSTRAINT ck_movimientos_tipo CHECK (tipo_movimiento IN ('INGRESO', 'EGRESO')),
    CONSTRAINT ck_movimientos_monto CHECK (monto > 0),
    CONSTRAINT ck_movimientos_anulacion CHECK ((fecha_anulacion IS NULL) = (motivo_anulacion IS NULL))
);

CREATE TABLE resumenes_mensuales (
    id_resumen        INTEGER GENERATED ALWAYS AS IDENTITY,
    id_propiedad      INTEGER       NOT NULL,
    id_periodo        INTEGER       NOT NULL,
    total_ingresos    NUMERIC(14,2) NOT NULL DEFAULT 0,
    total_comisiones  NUMERIC(14,2) NOT NULL DEFAULT 0,
    total_egresos     NUMERIC(14,2) NOT NULL DEFAULT 0,
    utilidad_neta     NUMERIC(14,2) NOT NULL DEFAULT 0,   -- puede ser negativa
    -- Significado por confirmar con el equipo (relacionado con saldos a favor).
    ingresos_saldos   NUMERIC(14,2) NOT NULL DEFAULT 0,
    fecha_generacion  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT pk_resumenes_mensuales PRIMARY KEY (id_resumen),
    CONSTRAINT uq_resumenes_propiedad_periodo UNIQUE (id_propiedad, id_periodo),
    CONSTRAINT fk_resumenes_propiedades FOREIGN KEY (id_propiedad) REFERENCES propiedades (id_propiedad),
    CONSTRAINT fk_resumenes_periodos FOREIGN KEY (id_periodo) REFERENCES periodos_mensuales (id_periodo),
    CONSTRAINT ck_resumenes_totales CHECK (total_ingresos >= 0 AND total_comisiones >= 0 AND total_egresos >= 0)
);

-- ---------------------------------------------------------------------
-- 7. COMISIONES Y PAGOS
-- ---------------------------------------------------------------------

CREATE TABLE facturas_administrador (
    id_factura               INTEGER GENERATED ALWAYS AS IDENTITY,
    id_administrador_externo INTEGER       NOT NULL,
    id_documento             INTEGER       NOT NULL,   -- archivo de la factura (HU-22)
    numero_factura           VARCHAR(50)   NOT NULL,
    fecha_emision            DATE          NOT NULL,
    importe_facturas         NUMERIC(14,2) NOT NULL,
    CONSTRAINT pk_facturas_administrador PRIMARY KEY (id_factura),
    CONSTRAINT uq_facturas_administrador_numero UNIQUE (id_administrador_externo, numero_factura),
    CONSTRAINT fk_facturas_administrador FOREIGN KEY (id_administrador_externo)
        REFERENCES administradores_externos (id_administrador_externo),
    CONSTRAINT fk_facturas_documentos FOREIGN KEY (id_documento) REFERENCES documentos (id_documento),
    CONSTRAINT ck_facturas_importe CHECK (importe_facturas > 0)
);

-- Una comisión por informe (1:1) y por contrato de administración (N:1).
CREATE TABLE comisiones (
    id_comision                INTEGER GENERATED ALWAYS AS IDENTITY,
    id_estado                  INTEGER       NOT NULL,
    id_informe                 INTEGER       NOT NULL,
    id_contrato_administracion INTEGER       NOT NULL,
    importe_comision           NUMERIC(14,2) NOT NULL,
    importe_restante           NUMERIC(14,2) NOT NULL,   -- ingreso bruto menos comisión
    porcentaje_aplicado        NUMERIC(5,2)  NOT NULL,
    CONSTRAINT pk_comisiones PRIMARY KEY (id_comision),
    CONSTRAINT uq_comisiones_informe UNIQUE (id_informe),
    CONSTRAINT fk_comisiones_estados FOREIGN KEY (id_estado) REFERENCES estados (id_estado),
    CONSTRAINT fk_comisiones_informes FOREIGN KEY (id_informe) REFERENCES informes_mensuales (id_informe),
    CONSTRAINT fk_comisiones_contrato_admin FOREIGN KEY (id_contrato_administracion)
        REFERENCES contrato_administracion (id_contrato_administracion),
    CONSTRAINT ck_comisiones_importes CHECK (importe_comision >= 0 AND importe_restante >= 0),
    CONSTRAINT ck_comisiones_porcentaje CHECK (porcentaje_aplicado > 0 AND porcentaje_aplicado < 100)
);

-- RN-19: el pago se registra con su factura, su comisión y su movimiento
-- financiero (egreso). Cada uno se relaciona 1:1 con el pago.
CREATE TABLE pago_comision (
    id_pago_comision INTEGER GENERATED ALWAYS AS IDENTITY,
    id_movimiento    INTEGER       NOT NULL,
    id_factura       INTEGER       NOT NULL,
    id_comision      INTEGER       NOT NULL,
    fecha_desembolso DATE          NOT NULL,
    importe_pago     NUMERIC(14,2) NOT NULL,
    CONSTRAINT pk_pago_comision PRIMARY KEY (id_pago_comision),
    CONSTRAINT uq_pago_comision_movimiento UNIQUE (id_movimiento),
    CONSTRAINT uq_pago_comision_factura UNIQUE (id_factura),
    CONSTRAINT uq_pago_comision_comision UNIQUE (id_comision),
    CONSTRAINT fk_pago_comision_movimientos FOREIGN KEY (id_movimiento)
        REFERENCES movimientos_financieros (id_movimiento),
    CONSTRAINT fk_pago_comision_facturas FOREIGN KEY (id_factura)
        REFERENCES facturas_administrador (id_factura),
    CONSTRAINT fk_pago_comision_comisiones FOREIGN KEY (id_comision)
        REFERENCES comisiones (id_comision),
    CONSTRAINT ck_pago_comision_importe CHECK (importe_pago > 0)
);

CREATE TABLE pago_arrendamiento (
    id_pago_arrendamiento     INTEGER GENERATED ALWAYS AS IDENTITY,
    id_movimiento             INTEGER       NOT NULL,   -- ingreso asociado
    id_contrato_arrendamiento INTEGER       NOT NULL,
    numero_recibo             VARCHAR(30)   NOT NULL,   -- recibo en PDF (RN-08)
    fecha_pago                DATE          NOT NULL,
    importe_pagado            NUMERIC(14,2) NOT NULL,   -- puede ser un pago parcial
    CONSTRAINT pk_pago_arrendamiento PRIMARY KEY (id_pago_arrendamiento),
    CONSTRAINT uq_pago_arrendamiento_movimiento UNIQUE (id_movimiento),
    CONSTRAINT uq_pago_arrendamiento_recibo UNIQUE (numero_recibo),
    CONSTRAINT fk_pago_arrend_movimientos FOREIGN KEY (id_movimiento)
        REFERENCES movimientos_financieros (id_movimiento),
    CONSTRAINT fk_pago_arrend_contrato FOREIGN KEY (id_contrato_arrendamiento)
        REFERENCES contrato_arrendamiento (id_contrato_arrendamiento),
    CONSTRAINT ck_pago_arrend_importe CHECK (importe_pagado > 0)
);

-- Excedente de un pago de canon que se aplicará al canon siguiente (HU-12).
-- Relación 1:1 con el pago de origen. El saldo pendiente se calcula:
-- importe_favor - importe_aplicado.
CREATE TABLE saldos_favor (
    id_saldo              INTEGER GENERATED ALWAYS AS IDENTITY,
    id_pago_arrendamiento INTEGER       NOT NULL,
    importe_favor         NUMERIC(14,2) NOT NULL,
    importe_aplicado      NUMERIC(14,2) NOT NULL DEFAULT 0,
    CONSTRAINT pk_saldos_favor PRIMARY KEY (id_saldo),
    CONSTRAINT uq_saldos_favor_pago UNIQUE (id_pago_arrendamiento),
    CONSTRAINT fk_saldos_favor_pago FOREIGN KEY (id_pago_arrendamiento)
        REFERENCES pago_arrendamiento (id_pago_arrendamiento),
    CONSTRAINT ck_saldos_favor_importes CHECK (
        importe_favor > 0 AND importe_aplicado >= 0 AND importe_aplicado <= importe_favor)
);

-- ---------------------------------------------------------------------
-- 8. AUDITORÍA (RNF-13)
-- ---------------------------------------------------------------------

CREATE TABLE auditorias (
    id_auditoria          INTEGER GENERATED ALWAYS AS IDENTITY,
    id_usuario            INTEGER     NOT NULL,
    descripcion_auditoria TEXT,
    fecha_cambio          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_auditorias PRIMARY KEY (id_auditoria),
    CONSTRAINT fk_auditorias_usuarios FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario)
);

CREATE TABLE accion_auditorias (
    id_accion    INTEGER GENERATED ALWAYS AS IDENTITY,
    id_auditoria INTEGER     NOT NULL,
    accion       VARCHAR(50) NOT NULL,   -- por ejemplo: ALTA, MODIFICACION, ANULACION
    CONSTRAINT pk_accion_auditorias PRIMARY KEY (id_accion),
    CONSTRAINT fk_accion_auditorias FOREIGN KEY (id_auditoria) REFERENCES auditorias (id_auditoria)
);

-- ---------------------------------------------------------------------
-- 9. ÍNDICES EN CLAVES FORÁNEAS (PostgreSQL no los crea automáticamente)
-- ---------------------------------------------------------------------
-- Las claves PRIMARY KEY y UNIQUE ya tienen índice propio; aquí se crean los demás.
CREATE INDEX idx_usuarios_rol ON usuarios (id_rol);
CREATE INDEX idx_propiedades_estado ON propiedades (id_estado);
CREATE INDEX idx_propiedades_tipo_inmueble ON propiedades (id_tipo_inmueble);
CREATE INDEX idx_propiedades_usuario ON propiedades (id_usuario);
CREATE INDEX idx_propiedad_modalidad_renta_modalidad ON propiedad_modalidad_renta (id_modalidad);
CREATE INDEX idx_visitas_propiedad ON visitas (id_propiedad);
CREATE INDEX idx_visitas_usuario ON visitas (id_usuario);
CREATE INDEX idx_items_inventario_categoria ON items_inventario (id_categoria);
CREATE INDEX idx_items_inventario_estado ON items_inventario (id_estado);
CREATE INDEX idx_items_inventario_item_remplazo ON items_inventario (id_item_remplazo);
CREATE INDEX idx_items_inventario_propiedad ON items_inventario (id_propiedad);
CREATE INDEX idx_historial_inventario_estado ON historial_inventario (id_estado);
CREATE INDEX idx_historial_inventario_item ON historial_inventario (id_item);
CREATE INDEX idx_historial_inventario_usuario ON historial_inventario (id_usuario);
CREATE INDEX idx_documentos_propiedad ON documentos (id_propiedad);
CREATE INDEX idx_contratos_contrato_renueva ON contratos (id_contrato_renueva);
CREATE INDEX idx_contratos_documento ON contratos (id_documento);
CREATE INDEX idx_contratos_estado ON contratos (id_estado);
CREATE INDEX idx_contrato_administracion_administrador_externo ON contrato_administracion (id_administrador_externo);
CREATE INDEX idx_contrato_arrendamiento_inquilino ON contrato_arrendamiento (id_inquilino);
CREATE INDEX idx_informes_mensuales_administrador_externo ON informes_mensuales (id_administrador_externo);
CREATE INDEX idx_informes_mensuales_documento ON informes_mensuales (id_documento);
CREATE INDEX idx_informes_mensuales_estado ON informes_mensuales (id_estado);
CREATE INDEX idx_informes_mensuales_periodo ON informes_mensuales (id_periodo);
CREATE INDEX idx_informes_mensuales_plataforma ON informes_mensuales (id_plataforma);
CREATE INDEX idx_movimientos_financieros_categoria ON movimientos_financieros (id_categoria);
CREATE INDEX idx_movimientos_financieros_estado ON movimientos_financieros (id_estado);
CREATE INDEX idx_movimientos_financieros_periodo ON movimientos_financieros (id_periodo);
CREATE INDEX idx_movimientos_propiedad_periodo ON movimientos_financieros (id_propiedad, id_periodo);  -- reportes por propiedad y mes
CREATE INDEX idx_movimientos_financieros_documento ON movimientos_financieros (id_documento);
CREATE INDEX idx_facturas_administrador_documento ON facturas_administrador (id_documento);
CREATE INDEX idx_resumenes_mensuales_periodo ON resumenes_mensuales (id_periodo);
CREATE INDEX idx_comisiones_contrato_administracion ON comisiones (id_contrato_administracion);
CREATE INDEX idx_comisiones_estado ON comisiones (id_estado);
CREATE INDEX idx_pago_arrendamiento_contrato_arrendamiento ON pago_arrendamiento (id_contrato_arrendamiento);
CREATE INDEX idx_auditorias_usuario ON auditorias (id_usuario);
CREATE INDEX idx_accion_auditorias_auditoria ON accion_auditorias (id_auditoria);

-- ---------------------------------------------------------------------
-- 10. DATOS INICIALES DE CATÁLOGOS
-- ---------------------------------------------------------------------

INSERT INTO roles (nombre_roles, descripcion_roles) VALUES
    ('Propietario',               'Gestiona sus propiedades, contratos, movimientos y reportes'),
    ('Contador/Asistente',        'Carga comprobantes, facturas y contratos; no modifica propiedades ni comisiones'),
    ('Administrador del sistema', 'Gestiona usuarios y roles y consulta todas las propiedades'),
    ('Administrador externo',     'Cuenta de un administrador externo; la asigna el administrador del sistema (permisos por definir)');

INSERT INTO tipos_inmueble (nombre_tipo) VALUES
    ('Departamento'), ('Casa'), ('Local comercial');

INSERT INTO modalidad_renta (nombre_modalidad) VALUES
    ('Tradicional'), ('Temporal');

INSERT INTO plataformas (nombre_plataforma) VALUES
    ('Airbnb'), ('Booking'), ('Reserva directa');

-- Estados definidos en el SRS: CONTRATO (HU-09) e ITEM (HU-24).
-- [PROPUESTO] el resto (PROPIEDAD, INFORME, MOVIMIENTO, COMISION).
INSERT INTO estados (entidad_estados, nombre_estado) VALUES
    ('CONTRATO',   'Vigente'),
    ('CONTRATO',   'Vencido'),
    ('CONTRATO',   'Terminado'),
    ('ITEM',       'Nuevo'),
    ('ITEM',       'Bueno'),
    ('ITEM',       'Regular'),
    ('ITEM',       'Dañado'),
    ('ITEM',       'Dado de baja'),
    ('PROPIEDAD',  'Activa'),
    ('PROPIEDAD',  'Inactiva'),
    ('INFORME',    'Pendiente de revisión'),
    ('INFORME',    'Confirmado'),
    ('MOVIMIENTO', 'Activo'),
    ('MOVIMIENTO', 'Anulado'),
    ('COMISION',   'Calculada'),
    ('COMISION',   'Pagada');

-- Categorías de egreso según RF-20; la de comisión se agrega por RN-19 y la de devolución es de uso del sistema (RF-20).
INSERT INTO categorias (entidad_categoria, nombre_categoria) VALUES
    ('EGRESO',     'Luz'),
    ('EGRESO',     'Agua potable'),
    ('EGRESO',     'Alícuota condominial'),
    ('EGRESO',     'Internet'),
    ('EGRESO',     'Reparación o mantenimiento'),
    ('EGRESO',     'Reposición de inventario'),
    ('EGRESO',     'Devolución de pago en exceso'),
    ('EGRESO',     'Otros gastos'),
    ('EGRESO',     'Comisión de administrador'),
    ('INGRESO',    'Canon de arrendamiento'),
    ('INGRESO',    'Ingreso de renta temporal'),
    ('INGRESO',    'Otros ingresos'),
    ('INVENTARIO', 'Mobiliario'),
    ('INVENTARIO', 'Equipamiento');

COMMIT;
