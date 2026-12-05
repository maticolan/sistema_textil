-- La demanda y los telares se consultan desde las tarjetas. Solo se guardan ajustes.
CREATE TABLE IF NOT EXISTS ajuste_cola_tarjeta (
    plan_id INT NOT NULL,
    blanca_id INT NOT NULL,
    prioridad INT NULL,
    turnos TINYINT NOT NULL DEFAULT 1,
    PRIMARY KEY(plan_id,blanca_id),
    FOREIGN KEY(plan_id) REFERENCES programacion_anual(plan_id),
    FOREIGN KEY(blanca_id) REFERENCES tarjeta_blanca(blanca_id),
    CHECK(turnos IN (1,2))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
-- cola_telar se conserva como histórico de la versión manual; no se duplican sus cantidades.
