-- La previsión se calcula antes de producir, sin depender de tarjetas reales.
ALTER TABLE programacion_anual ADD COLUMN IF NOT EXISTS origen VARCHAR(12) NOT NULL DEFAULT 'PEDIDOS';
ALTER TABLE programacion_anual ADD COLUMN IF NOT EXISTS trabajadoras_acabado INT NULL;
ALTER TABLE programacion_anual ADD COLUMN IF NOT EXISTS dias_despacho INT NOT NULL DEFAULT 0;
CREATE TABLE IF NOT EXISTS tanda_programada (
    tanda_id INT AUTO_INCREMENT PRIMARY KEY,
    plan_id INT NOT NULL,
    detalle_id INT NOT NULL,
    secuencia INT NOT NULL,
    cantidad INT NOT NULL,
    hito INT NOT NULL,
    prioridad INT NOT NULL,
    prioridad_base INT NOT NULL,
    UNIQUE KEY uq_tanda(plan_id,detalle_id,secuencia),
    FOREIGN KEY(plan_id) REFERENCES programacion_anual(plan_id),
    FOREIGN KEY(detalle_id) REFERENCES detalle_orden(detalle_id),
    CHECK(cantidad>0), CHECK(hito IN (60,80,100))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS pieza_programada (
    item_id INT AUTO_INCREMENT PRIMARY KEY,
    tanda_id INT NOT NULL,
    parte VARCHAR(5) NOT NULL,
    telar_id INT NULL,
    telar_base_id INT NULL,
    turnos INT NOT NULL DEFAULT 1,
    turnos_base INT NOT NULL DEFAULT 1,
    UNIQUE KEY uq_pieza_tanda(tanda_id,parte),
    FOREIGN KEY(tanda_id) REFERENCES tanda_programada(tanda_id),
    FOREIGN KEY(telar_id) REFERENCES telar(telar_id),
    FOREIGN KEY(telar_base_id) REFERENCES telar(telar_id),
    CHECK(parte IN ('UNICA','A','B')), CHECK(turnos IN (1,2)), CHECK(turnos_base IN (1,2))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
