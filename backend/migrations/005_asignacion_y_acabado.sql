CREATE TABLE IF NOT EXISTS asignacion_anual_telar (
  asignacion_id INT AUTO_INCREMENT PRIMARY KEY,
  plan_id INT NOT NULL,
  telar_id INT NOT NULL,
  turno TINYINT NOT NULL,
  user_id INT NOT NULL,
  UNIQUE KEY uq_asignacion_turno(plan_id,telar_id,turno),
  UNIQUE KEY uq_trabajadora_anual(plan_id,user_id),
  FOREIGN KEY(plan_id) REFERENCES programacion_anual(plan_id),
  FOREIGN KEY(telar_id) REFERENCES telar(telar_id),
  FOREIGN KEY(user_id) REFERENCES usuario(user_id),
  CHECK(turno IN(1,2))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
ALTER TABLE registro_proceso ADD COLUMN IF NOT EXISTS procesos_realizados LONGTEXT NULL;
INSERT INTO proceso(codigo,nombre,etapa,area_id,orden_referencia,activo)
SELECT 'ACABADO','Acabado','ACABADO',a.area_id,(SELECT COALESCE(MAX(p.orden_referencia),0)+1 FROM proceso p),1
FROM area a WHERE a.nombre='Acabado' AND NOT EXISTS(SELECT 1 FROM proceso WHERE codigo='ACABADO');
INSERT INTO tarjeta_proceso(tarjeta_id,proceso_id,orden_paso,obligatorio,estado)
SELECT t.tarjeta_id,p.proceso_id,p.orden_referencia,1,'PENDIENTE'
FROM tarjeta_produccion t JOIN proceso p ON p.codigo='ACABADO'
WHERE NOT EXISTS(SELECT 1 FROM tarjeta_proceso ps WHERE ps.tarjeta_id=t.tarjeta_id AND ps.proceso_id=p.proceso_id);
