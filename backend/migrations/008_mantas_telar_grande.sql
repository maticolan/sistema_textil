-- Confirmado: las mantas solo pueden tejerse en telares grandes.
-- NULL no impone una restricción de tamaño a los demás tipos de prenda.
ALTER TABLE tipo_prenda ADD COLUMN IF NOT EXISTS tamano_telar_requerido ENUM('CHICO','GRANDE') NULL;
UPDATE tipo_prenda SET tamano_telar_requerido='GRANDE' WHERE LOWER(TRIM(nombre)) IN ('manta','mantas');
