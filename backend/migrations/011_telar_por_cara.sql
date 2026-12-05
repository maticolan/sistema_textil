-- Cada tarjeta blanca identifica el telar de la pieza/cara de tejido.
ALTER TABLE tarjeta_blanca ADD COLUMN IF NOT EXISTS telar_id INT NULL;
SET @blanca_telar_ddl = IF(
    EXISTS(SELECT 1 FROM information_schema.TABLE_CONSTRAINTS
        WHERE CONSTRAINT_SCHEMA=DATABASE() AND TABLE_NAME='tarjeta_blanca' AND CONSTRAINT_NAME='fk_blanca_telar'),
    'SELECT 1',
    'ALTER TABLE tarjeta_blanca ADD CONSTRAINT fk_blanca_telar FOREIGN KEY (telar_id) REFERENCES telar(telar_id)'
);
PREPARE blanca_telar_stmt FROM @blanca_telar_ddl;
EXECUTE blanca_telar_stmt;
DEALLOCATE PREPARE blanca_telar_stmt;

-- Solo una pieza UNICA tiene una correspondencia inequívoca con el telar previo.
-- No inventar asignaciones A/B para los ponchos existentes.
UPDATE tarjeta_blanca b JOIN tarjeta_produccion t ON b.tarjeta_id=t.tarjeta_id
SET b.telar_id=t.telar_id
WHERE b.parte='UNICA' AND b.telar_id IS NULL AND t.telar_id IS NOT NULL AND t.tejido_externo=0;
