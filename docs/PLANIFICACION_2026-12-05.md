# Programación desde pedidos e hitos comunes

Esta revisión sustituye el diseño previo que exigía tarjetas para proyectar.
La previsión de cliente nace antes de producir, con las cantidades del pedido,
los estándares de cada combinación y las trabajadoras asignadas a los telares.
Las tarjetas conservan su papel de registro real; no determinan la demanda prevista.

## Entradas y tandas

- Pedido del año/campaña, sus combinaciones y cantidades completas solicitadas.
- Prendas completas por lote, meta de tejido por jornada de ocho horas,
  días de remetido por lote y meta de acabado por jornada.
- Telar, tamaño y asignaciones anuales de primer/segundo turno.
- Capacidad del equipo de acabado, independiente de las tejedoras.
- Días laborables adicionales para preparar el despacho, si corresponde.

Un lote de veinte ponchos se divide en veinte caras A y veinte B: son cuarenta
caras trabajadas, pero veinte prendas en el pedido, acabado y despacho previsto.
Las caras empiezan el mismo día en dos telares distintos. Si un recurso está
ocupado, ambos esperan a estar disponibles; no se ponen las caras en secuencia.
Las metas de tejido se expresan por trabajadora en caras A+B por ocho horas.

La generación reparte el pedido en tandas con la cantidad estándar de cada lote.
El último puede ser parcial para no superar la demanda. Alterna combinaciones
compatibles y distribuye recursos disponibles; no pretende ser un optimizador
matemático global. Mantas solo en telar grande. Con una única combinación
compatible no puede garantizarse alternancia de modelo en ese telar.

Las tandas se agrupan por objetivo 60, 80 y 100 %. El tejido del siguiente grupo
espera a completar el tejido del anterior. Acabado trabaja en paralelo al tejido
y reserva puestos del equipo independiente, sin solapar dos lotes en un puesto.
El siguiente grupo de acabado espera al anterior. La asignación interna de
prioridad opera entre tandas del mismo objetivo y mantiene sincronizadas las caras.

## Fechas e hitos

Días por cara/lote = techo((días de remetido + cantidad / meta de tejido) / turnos).
El acabado de cada lote reserva una trabajadora: techo(cantidad / meta de acabado).
Se respetan domingos y feriados nacionales del Perú, con jornadas de ocho horas.
El acabado espera a ambas caras. Cero días extra de despacho equivale a despacho
previsto en la fecha de fin de acabado; un valor mayor agrega días laborables.
No se incluye transporte ni se afirma que exista un despacho real registrado.
La estimación no incorpora una tasa de rechazo porque aún no se ha definido.

Para cada combinación e hito se necesitan techo(cantidad solicitada × porcentaje)
prendas acabadas previstas para despacho. La fecha común es la más tardía entre
las fechas de cumplimiento de todas las combinaciones. Así no se usa un promedio
que esconda una combinación atrasada. Un lote completo puede exceder ligeramente
un objetivo intermedio. Las quincenas terminan el 15 y el último día de cada mes,
mostrando cantidades, porcentajes individuales y su mínimo común.

Si un recurso o un estándar impide calcular, se muestra pendiente en lugar de
inventar una fecha o un porcentaje cero. Como el equipo de acabado aún se estima
en dos o tres personas, el borrador usa dos como escenario explícito y editable.
Guardar la capacidad elegida es un paso previo a fijar la versión del cliente;
no se ha confirmado automáticamente una cantidad de personal de la empresa.

## Versiones y ejecución

Las consultas generan propuestas en memoria y no escriben en la base. Guardar
tandas permite ajustar la versión interna. Fijar la versión del cliente guarda
su copia con fechas, recursos, estándares, hitos y quincenas; no se sustituye
después por cambios internos, tarjetas ni nuevos pedidos. El borrador del cliente
usa las asignaciones base de las tandas, antes de ajustes internos de telar/turno.
Los registros históricos por tarjetas y las copias antiguas permanecen compatibles.

El PDF distingue borrador y copia fija, e incluye lista, hitos, quincenas y Gantt
por recurso. Acabado se muestra en carriles separados de los telares.

## Base de datos y comprobación

La migración 013 agrega tandas/piezas previstas, origen de programación y capacidad
de acabado/despacho. Se aplicó con respaldo únicamente a la base habitual de
pruebas y al entorno Docker `textil_tester`. La base oficial no se modificó y las
tarjetas y asignaciones ingresadas por el usuario se conservaron.

Se probaron previsiones sin tarjetas, dos caras simultáneas, mantas en telar
grande, recursos sin solapamientos, calendario peruano, lotes finales parciales,
porcentajes mínimos por combinación, quincenas, permisos, generación idempotente,
traslados compatibles y copia fija inmutable. Se conserva la batería histórica
del modo por tarjetas. El ensayo Docker utiliza exclusivamente datos sintéticos.
