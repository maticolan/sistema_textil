import { jsPDF } from 'jspdf'
import { autoTable } from 'jspdf-autotable'

export function createCapacityPdf(data) {
  const doc = new jsPDF({ format: 'a4' })
  const fmt = value => value == null ? 'Pendiente' : Number(value).toLocaleString('es-PE', { maximumFractionDigits: 2 })
  doc.setFontSize(18)
  doc.text(`Capacidad del pedido ${data.pedido.numero_orden}`, 14, 20)
  doc.setFontSize(10)
  doc.text(`Wallo & Lily | Año ${data.pedido.anio}`, 14, 28)
  doc.text(doc.splitTextToSize(data.calendario.regla + '. Jornadas de 8 horas.', 180), 14, 36)
  autoTable(doc, {
    startY: 49, head: [['Periodo', 'Desde', 'Hasta', 'Días laborables']],
    body: ['semana','mes','anio'].map(key => {const p=data.calendario.periodos[key];return [key === 'anio' ? 'Año' : key === 'mes' ? 'Mes' : 'Semana',p.inicio,p.fin,p.dias]}),
    styles: { fontSize: 9 }, headStyles: { fillColor: [125,48,70] },
  })
  autoTable(doc, {
    startY: doc.lastAutoTable.finalY + 10,
    head: [['Combinación', 'Solicitadas', 'Programadas', 'Tejido / 8 h', 'Unidad', 'Acabado / 8 h', 'Telares / responsables']],
    body: data.filas.map(r => [r.producto,fmt(r.solicitadas),fmt(r.programadas),fmt(r.meta_tejido),r.unidad_tejido,fmt(r.meta_acabado),`${r.telares.join(', ')} / ${r.trabajadoras.join(', ')}`]),
    styles: { fontSize: 8, cellPadding: 2.5 }, headStyles: { fillColor: [125,48,70] }, margin: { bottom: 22 },
  })
  autoTable(doc, {
    startY: doc.lastAutoTable.finalY + 14,
    head: [['Ciclos completos', 'Al fin de semana', 'Al fin de mes', 'Al fin de año', 'Estado']],
    body: data.filas.map(r => [r.producto,fmt(r.semana),fmt(r.mes),fmt(r.anio),r.pendiente || 'Según la cola programada']),
    styles: { fontSize: 8, cellPadding: 2.5 }, headStyles: { fillColor: [125,48,70] }, margin: { bottom: 22 },
  })
  let y=doc.lastAutoTable.finalY + 10
  if(y>250){ doc.addPage(); y=20 }
  doc.setFontSize(9)
  doc.text(doc.splitTextToSize(data.formula,180),14,y)
  const pages=doc.getNumberOfPages()
  for(let i=1;i<=pages;i++){
    doc.setPage(i);doc.setFontSize(8);doc.text(`Wallo & Lily | ${i} / ${pages}`,14,288)
  }
  return doc
}

export function createSchedulePdf({ schedule, version, date }) {
  const doc = new jsPDF({ orientation: 'landscape', format: 'a4' })
  doc.setFontSize(17)
  doc.text(`Programación anual ${schedule.anio} - ${version === 'cliente' ? 'Cliente (fija)' : 'Empresa (ajustable)'}`, 14, 18)
  doc.setFontSize(9)
  doc.text(`Wallo & Lily | Emitido: ${date}`, 14, 25)
  autoTable(doc, {
    startY: 32,
    head: [['Tarjeta', 'Telar', 'Pedido / combinación', 'Unidad', 'Etapa', 'Cantidad', 'Responsables', 'Turnos', 'Inicio', 'Fin']],
    body: schedule.tareas.map(r => [r.numero_tarjeta || '-', String(r.telar).replaceAll('—', '-'), `${r.numero_orden} / ${r.producto}`, r.unidad_plan || r.parte, r.etapa, r.cantidad, [r.trabajadora_1_nombre, r.trabajadora_2_nombre].filter(Boolean).join(' / '), r.turnos, r.inicio || 'Pendiente', r.fin || 'Pendiente']),
    styles: { fontSize: 8, cellPadding: 2.5 }, headStyles: { fillColor: [125, 48, 70] }, margin: { bottom: 32 },
  })
  const pages = doc.getNumberOfPages()
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i); doc.setFontSize(8)
    doc.text(doc.splitTextToSize(schedule.supuesto, 265), 14, 188)
    doc.text(`Wallo & Lily | ${i} / ${pages}`, 14, 202)
  }
  return doc
}
