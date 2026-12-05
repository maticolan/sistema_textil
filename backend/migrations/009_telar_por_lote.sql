-- Destino del rollo. Los registros existentes quedan pendientes de asignación.
ALTER TABLE tarjeta_produccion ADD COLUMN IF NOT EXISTS telar_id INT NULL;
ALTER TABLE tarjeta_produccion ADD COLUMN IF NOT EXISTS tejido_externo TINYINT NOT NULL DEFAULT 0;
SET @tarjeta_telar_ddl = IF(
    EXISTS(SELECT 1 FROM information_schema.TABLE_CONSTRAINTS
        WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='tarjeta_produccion' AND CONSTRAINT_NAME='fk_tarjeta_telar'),
    'SELECT 1',
    'ALTER TABLE tarjeta_produccion ADD CONSTRAINT fk_tarjeta_telar FOREIGN KEY (telar_id) REFERENCES telar(telar_id)'
);
PREPARE tarjeta_telar_stmt FROM @tarjeta_telar_ddl;
EXECUTE tarjeta_telar_stmt;
DEALLOCATE PREPARE tarjeta_telar_stmt;
