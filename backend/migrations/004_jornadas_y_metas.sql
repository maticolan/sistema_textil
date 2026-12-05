-- Metas confirmadas por jornada de ocho horas. Los datos no recibidos quedan NULL.
ALTER TABLE estandar_combinacion MODIFY dias_remetido DECIMAL(10,2) NULL;
ALTER TABLE estandar_combinacion MODIFY unidades_por_lote INT NULL;
ALTER TABLE estandar_combinacion ADD COLUMN IF NOT EXISTS jornada_horas DECIMAL(4,2) NOT NULL DEFAULT 8;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS turno TINYINT NOT NULL DEFAULT 1;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS unidad_meta VARCHAR(10) NOT NULL DEFAULT 'prendas';
CREATE TABLE IF NOT EXISTS ficha_combinacion (
  combina_id INT PRIMARY KEY,
  articulo VARCHAR(20) NOT NULL,
  descripcion VARCHAR(255) NULL,
  composicion VARCHAR(255) NULL,
  titulo_hilo VARCHAR(80) NULL,
  medidas VARCHAR(120) NULL,
  flecos TEXT NULL,
  archivo_origen VARCHAR(255) NOT NULL,
  referencia_origen VARCHAR(80) NOT NULL,
  FOREIGN KEY(combina_id) REFERENCES combinacion_prenda(combina_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
