-- Revisión compartida entre procesos de la API; se incrementa con cada escritura.
CREATE TABLE IF NOT EXISTS revision_datos (
    id TINYINT PRIMARY KEY,
    version BIGINT NOT NULL DEFAULT 1
) ENGINE=InnoDB;
INSERT IGNORE INTO revision_datos(id,version) VALUES (1,1);
