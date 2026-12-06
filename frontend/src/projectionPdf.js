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

export function createSchedulePdf({ schedule, version, date, draft=false }) {
  const doc = new jsPDF({ orientation: 'landscape', format: 'a4' })
  doc.setFontSize(17)
  doc.text(`Programación anual ${schedule.anio} - ${version === 'cliente' ? draft?'Cliente (borrador)':'Cliente (fija)' : 'Empresa (ajustable)'}`, 14, 18)
  doc.setFontSize(9)
  doc.text(`Wallo & Lily | Emitido: ${date}`, 14, 25)
  if(schedule.origen==='PEDIDOS')doc.text(`Acabado: ${schedule.trabajadoras_acabado} trabajadoras${schedule.acabado_sin_confirmar?' - escenario preliminar sin confirmar':''}. Despacho adicional: ${schedule.dias_despacho || 0} días laborables.`,14,31)
  autoTable(doc, {
    startY: schedule.origen==='PEDIDOS'?38:32,
    head: [[schedule.origen==='PEDIDOS'?'Tanda':'Tarjeta', 'Telar', 'Pedido / combinación', 'Unidad', 'Etapa', 'Cantidad', 'Responsables', 'Turnos', 'Inicio', 'Fin']],
    body: schedule.tareas.map(r => [r.referencia || r.numero_tarjeta || '-', String(r.telar || 'Pendiente').replaceAll('—', '-'), `${r.numero_orden} / ${r.producto}`, r.unidad_plan || r.parte, r.etapa, r.cantidad, [r.trabajadora_1_nombre, r.trabajadora_2_nombre].filter(Boolean).join(' / '), r.turnos, r.inicio || 'Pendiente', r.fin || 'Pendiente']),
    styles: { fontSize: 8, cellPadding: 2.5 }, headStyles: { fillColor: [125, 48, 70] }, margin: { bottom: 48 },
  })
  if(schedule.origen==='PEDIDOS'){
    doc.addPage();doc.setFontSize(16);doc.text('Hitos de despacho previstos y avance quincenal',14,18)
    doc.setFontSize(9);doc.text('Cada hito requiere que todas las combinaciones alcancen el porcentaje indicado.',14,26)
    autoTable(doc,{startY:33,head:[['Objetivo de cada combinación','Fecha común prevista']],body:(schedule.hitos||[]).map(h=>[`${h.porcentaje} %`,h.fecha||'Pendiente']),styles:{fontSize:9},headStyles:{fillColor:[125,48,70]},margin:{bottom:32}})
    const combinations=schedule.quincenas?.[0]?.combinaciones||[]
    autoTable(doc,{startY:doc.lastAutoTable.finalY+12,head:[['Quincena',...combinations.map(c=>`${c.numero_orden} / ${c.producto}`),'Común a todas']],body:(schedule.quincenas||[]).map(q=>[q.fecha,...q.combinaciones.map(c=>c.previstas==null?'Pendiente':`${c.previstas}/${c.solicitadas} (${c.porcentaje} %)`),q.porcentaje_comun==null?'Pendiente':`${q.porcentaje_comun} %`]),styles:{fontSize:7,cellPadding:2},headStyles:{fillColor:[125,48,70]},margin:{bottom:48}})
    appendGantt(doc,schedule)
  }
  const pages = doc.getNumberOfPages()
  for (let i = 1; i <= pages; i++) {
    doc.setPage(i); doc.setFontSize(8)
    doc.text(doc.splitTextToSize(schedule.supuesto, 265), 14, 188)
    doc.text(`Wallo & Lily | ${i} / ${pages}`, 14, 202)
  }
  return doc
}

function appendGantt(doc,schedule){
  const day=value=>Date.parse(`${value}T00:00:00Z`)/86400000
  const label=row=>row.etapa==='TEJIDO'?`Telar ${row.telar}`:row.trabajadora_1_nombre || 'Acabado'
  const rows=schedule.tareas.filter(r=>r.inicio&&r.fin)
  if(!rows.length)return
  const first=Math.min(...rows.map(r=>day(r.inicio))),last=Math.max(...rows.map(r=>day(r.fin)))
  const resources=[...new Set(rows.map(label))].sort()
  for(let begin=first;begin<=last;begin+=90){
    const end=Math.min(last,begin+89),span=end-begin+1
    for(let resourceStart=0;resourceStart<resources.length;resourceStart+=10){
      doc.addPage();doc.setFontSize(16);doc.text(`Gantt por recurso - ${schedule.anio}`,14,18)
      doc.setFontSize(9);doc.text(`${new Date(begin*86400000).toISOString().slice(0,10)} a ${new Date(end*86400000).toISOString().slice(0,10)}`,14,27)
      doc.text('Tandas de lote. Ponchos: caras A y B en dos telares, con inicio simultáneo.',14,34)
      const x=75,width=207
      doc.setFontSize(7)
      for(let tick=0;tick<span;tick+=15){
        const tx=x+tick/span*width
        doc.setDrawColor(225,215,220);doc.line(tx,46,tx,171)
        doc.text(new Date((begin+tick)*86400000).toISOString().slice(5,10),tx,43)
      }
      resources.slice(resourceStart,resourceStart+10).forEach((name,i)=>{
        const y=50+i*12
        doc.setTextColor(60);doc.text(doc.splitTextToSize(name,56),14,y+4)
        for(const row of rows.filter(r=>label(r)===name && day(r.fin)>=begin && day(r.inicio)<=end)){
          const left=Math.max(begin,day(row.inicio)),right=Math.min(end,day(row.fin))
          const bx=x+(left-begin)/span*width,bw=Math.max(.8,(right-left+1)/span*width)
          doc.setFillColor(...(row.hito===80?[83,125,115]:row.hito===100?[118,99,106]:[156,72,87]));doc.rect(bx,y,bw,8,'F')
          if(bw>12){doc.setFontSize(5);doc.setTextColor(255);doc.text(doc.splitTextToSize(`${row.producto} ${row.parte} (${row.cantidad})`,bw-1)[0],bx+.5,y+5);doc.setFontSize(7)}
        }
      })
      doc.setTextColor(60);doc.setFontSize(8);doc.text('Los detalles de cada tanda están en la lista de programación. Colores: objetivo 60 / 80 / 100 %. ',14,180)
    }
  }
}
