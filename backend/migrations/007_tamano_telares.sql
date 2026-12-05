-- Inventario confirmado el 02/12/2026: seis telares chicos y uno grande.
-- Los códigos C-01...C-06 y G-01 son internos, no números físicos confirmados.
-- Los telares anteriores conservan sus datos; NULL significa sin clasificar.
ALTER TABLE telar ADD COLUMN IF NOT EXISTS tamano ENUM('CHICO','GRANDE') NULL;

INSERT INTO telar(numero,nombre,tamano,activo)
SELECT inventario.numero,inventario.nombre,inventario.tamano,1
FROM (
    SELECT 'C-01' numero,'Telar chico 1' nombre,'CHICO' tamano
    UNION ALL SELECT 'C-02','Telar chico 2','CHICO'
    UNION ALL SELECT 'C-03','Telar chico 3','CHICO'
    UNION ALL SELECT 'C-04','Telar chico 4','CHICO'
    UNION ALL SELECT 'C-05','Telar chico 5','CHICO'
    UNION ALL SELECT 'C-06','Telar chico 6','CHICO'
    UNION ALL SELECT 'G-01','Telar grande 1','GRANDE'
) inventario
WHERE NOT EXISTS (SELECT 1 FROM telar t WHERE t.numero=inventario.numero);
