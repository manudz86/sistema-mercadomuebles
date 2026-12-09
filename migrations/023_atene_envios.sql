-- Atené Logistic — envíos Flex cargados en FlexSelect (atene_flex.py).
-- Solo crea una tabla nueva; no modifica ninguna existente. El código funciona aunque la tabla no
-- exista (la carga falla con error en el log y la pantalla sigue igual).
-- Datos personales: no se guardan nombres ni direcciones (están en ventas / Atené).

CREATE TABLE IF NOT EXISTS atene_envios (
    id                 INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
    venta_id           INT          NOT NULL,
    ambiente           VARCHAR(10)  NOT NULL DEFAULT 'staging' COMMENT 'staging | prod',
    numero_venta       VARCHAR(100) NOT NULL,
    sale_number        VARCHAR(40)  NOT NULL COMMENT 'nro de venta ML sin ML- (el que ve Atené)',
    ml_shipment_id     BIGINT       NULL,
    fecha_entrega      DATE         NULL COMMENT 'estimated_delivery_time de ML',
    atene_order_id     INT          NULL COMMENT 'NULL = el alta falló (ver error); se reintenta',
    servicio           VARCHAR(20)  NOT NULL DEFAULT 'flex_select',
    con_etiqueta_ml    TINYINT(1)   NOT NULL DEFAULT 0,
    bultos             INT          NULL,
    precio             DECIMAL(12,2) NULL COMMENT 'total_price de Atené al crear',
    origen             VARCHAR(10)  NOT NULL COMMENT 'auto | manual',
    usuario            VARCHAR(100) NULL,
    estado_ml          VARCHAR(40)  NULL COMMENT 'último status de ML visto',
    estado_enviado     VARCHAR(40)  NULL COMMENT 'último estado informado a Atené',
    estado_atene       VARCHAR(40)  NULL,
    intentos           INT          NOT NULL DEFAULT 0,
    error              VARCHAR(500) NULL,
    creado             DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'hora del servidor (UTC)',
    ultimo_sync        DATETIME     NULL COMMENT 'UTC',
    actualizado        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_atene_venta (venta_id, ambiente),
    KEY idx_atene_order (atene_order_id),
    KEY idx_atene_sale (sale_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
