ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS completa_proceso TINYINT(1) NULL;
-- Marcar el cierre de remetido histórico una sola vez.
UPDATE registro_proceso r
JOIN (SELECT ps.tarjeta_proceso_id, MAX(rp.registro_id) ultimo
      FROM tarjeta_proceso ps JOIN proceso p ON ps.proceso_id=p.proceso_id
      JOIN registro_proceso rp ON ps.tarjeta_proceso_id=rp.tarjeta_proceso_id
      WHERE p.codigo='REMETIDO' AND ps.estado='COMPLETO'
      GROUP BY ps.tarjeta_proceso_id) fin ON r.registro_id=fin.ultimo
SET r.completa_proceso=1 WHERE r.completa_proceso IS NULL;
UPDATE registro_proceso SET completa_proceso=0 WHERE completa_proceso IS NULL;
CREATE TABLE IF NOT EXISTS correccion_registro (
  correccion_id INT AUTO_INCREMENT PRIMARY KEY,
  registro_id INT NOT NULL,
  admin_id INT NOT NULL,
  motivo VARCHAR(500) NOT NULL,
  anterior LONGTEXT NOT NULL,
  nuevo LONGTEXT NOT NULL,
  fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (registro_id) REFERENCES registro_proceso(registro_id),
  FOREIGN KEY (admin_id) REFERENCES usuario(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
