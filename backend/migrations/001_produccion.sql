-- MariaDB 10.4. Aplicar sobre taller_textil_rosas_pruebas después del respaldo.
-- Permitir varios rollos/tarjetas por línea de pedido conservando la FK.
ALTER TABLE tarjeta_produccion ADD INDEX IF NOT EXISTS idx_tarjeta_detalle (detalle_id);
ALTER TABLE tarjeta_produccion DROP INDEX IF EXISTS uq_tarjeta_detalle;
ALTER TABLE tarjeta_produccion ADD COLUMN IF NOT EXISTS planta VARCHAR(80) NOT NULL DEFAULT 'Planta propia';
ALTER TABLE tarjeta_produccion ADD COLUMN IF NOT EXISTS fecha_urdido DATE NULL;
ALTER TABLE tarjeta_produccion ADD COLUMN IF NOT EXISTS responsable_urdido INT NULL;
ALTER TABLE proceso ADD COLUMN IF NOT EXISTS requiere_lote_completo TINYINT(1) NOT NULL DEFAULT 0;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS meta_diaria_aplicada DECIMAL(10,2) NULL;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS dias_remetido_aplicados DECIMAL(10,2) NULL;
CREATE TABLE IF NOT EXISTS estandar_combinacion (
  estandar_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  combina_id INT NOT NULL,
  meta_tejido_diaria DECIMAL(10,2) NOT NULL,
  dias_remetido DECIMAL(10,2) NOT NULL,
  unidades_por_lote INT NOT NULL,
  vigente_desde DATE NOT NULL,
  UNIQUE KEY uq_estandar_fecha (combina_id, vigente_desde),
  FOREIGN KEY (combina_id) REFERENCES combinacion_prenda(combina_id),
  CHECK (meta_tejido_diaria > 0), CHECK (dias_remetido >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
