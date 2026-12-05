CREATE TABLE IF NOT EXISTS tarjeta_blanca (
  blanca_id INT AUTO_INCREMENT PRIMARY KEY,
  tarjeta_id INT NOT NULL,
  numero VARCHAR(20) NULL UNIQUE,
  parte VARCHAR(5) NOT NULL DEFAULT 'UNICA',
  UNIQUE KEY uq_blanca_parte(tarjeta_id,parte),
  FOREIGN KEY(tarjeta_id) REFERENCES tarjeta_produccion(tarjeta_id),
  CHECK(parte IN ('UNICA','A','B'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS blanca_id INT NULL;
ALTER TABLE estandar_combinacion ADD COLUMN IF NOT EXISTS parte VARCHAR(5) NOT NULL DEFAULT 'UNICA';
ALTER TABLE estandar_combinacion ADD INDEX IF NOT EXISTS idx_estandar_combina(combina_id);
ALTER TABLE estandar_combinacion DROP INDEX IF EXISTS uq_estandar_fecha;
ALTER TABLE estandar_combinacion ADD UNIQUE INDEX IF NOT EXISTS uq_estandar_parte_fecha(combina_id,parte,vigente_desde);
ALTER TABLE estandar_combinacion ADD COLUMN IF NOT EXISTS meta_acabado_diaria DECIMAL(10,2) NULL;
ALTER TABLE estandar_combinacion ADD COLUMN IF NOT EXISTS minutos_acabado_prenda DECIMAL(10,2) NULL;
ALTER TABLE estandar_combinacion MODIFY meta_tejido_diaria DECIMAL(10,2) NULL;
CREATE TABLE IF NOT EXISTS telar (
  telar_id INT AUTO_INCREMENT PRIMARY KEY,
  numero VARCHAR(30) NOT NULL UNIQUE,
  activo TINYINT NOT NULL DEFAULT 1
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS programacion_anual (
  plan_id INT AUTO_INCREMENT PRIMARY KEY,
  anio INT NOT NULL UNIQUE,
  inicio DATE NOT NULL,
  dias_laborables VARCHAR(20) NOT NULL DEFAULT '0,1,2,3,4',
  cliente_snapshot LONGTEXT NULL,
  congelado_en DATETIME NULL,
  congelado_por INT NULL,
  FOREIGN KEY(congelado_por) REFERENCES usuario(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS cola_telar (
  item_id INT AUTO_INCREMENT PRIMARY KEY,
  plan_id INT NOT NULL,
  telar_id INT NOT NULL,
  detalle_id INT NOT NULL,
  parte VARCHAR(5) NOT NULL DEFAULT 'UNICA',
  cantidad INT NOT NULL,
  prioridad INT NOT NULL,
  turnos INT NOT NULL DEFAULT 1,
  trabajadora_1 INT NOT NULL,
  trabajadora_2 INT NULL,
  FOREIGN KEY(plan_id) REFERENCES programacion_anual(plan_id),
  FOREIGN KEY(telar_id) REFERENCES telar(telar_id),
  FOREIGN KEY(detalle_id) REFERENCES detalle_orden(detalle_id),
  FOREIGN KEY(trabajadora_1) REFERENCES usuario(user_id),
  FOREIGN KEY(trabajadora_2) REFERENCES usuario(user_id),
  INDEX idx_cola(plan_id,telar_id,prioridad),
  CHECK(turnos IN (1,2)), CHECK(cantidad>0), CHECK(parte IN ('UNICA','A','B'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE despacho ADD COLUMN IF NOT EXISTS numero_parte VARCHAR(30) NULL;
ALTER TABLE despacho ADD UNIQUE INDEX IF NOT EXISTS uq_numero_parte(numero_parte);
ALTER TABLE despacho ADD COLUMN IF NOT EXISTS area VARCHAR(40) NOT NULL DEFAULT 'Acabados';
ALTER TABLE detalle_despacho ADD COLUMN IF NOT EXISTS almacen CHAR(1) NOT NULL DEFAULT 'A';
-- Aceptadas / fallidas vendibles / estropeadas. No confundir con partes A y B del poncho.
INSERT INTO ubicacion_produccion(codigo,nombre,activo)
VALUES ('ALMACEN_A','A - Aceptadas',1),('ALMACEN_B','B - Fallidas vendibles',1),('ALMACEN_C','C - Estropeadas y fallidas',1)
ON DUPLICATE KEY UPDATE nombre=VALUES(nombre);
