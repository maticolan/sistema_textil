import test from 'node:test'
import assert from 'node:assert/strict'
import { createNotifications } from './notifications.js'

function clock(){let sequence=0;const timers=new Map();return {timers,schedule(fn,ms){const id=++sequence;timers.set(id,{fn,ms});return id},cancel(id){timers.delete(id)}}}
test('a new notification replaces the old one and its timer cannot dismiss the replacement',()=>{
  const c=clock(),store=createNotifications(c)
  store.show({text:'Lote guardado',error:false},'produccion')
  const old=[...c.timers.values()][0].fn
  assert.equal([...c.timers.values()][0].ms,5000)
  store.show({text:'Revisa la fecha',error:true},'planificacion')
  old()
  assert.equal(store.getSnapshot().text,'Revisa la fecha')
  assert.equal(c.timers.size,1)
  const timer=[...c.timers.values()][0]
  assert.equal(timer.ms,8000)
  timer.fn();assert.equal(store.getSnapshot(),null)
})
test('repeated background errors do not reappear continuously, but a new action can notify again',()=>{
  const c=clock(),store=createNotifications(c),error={text:'Sin conexión',error:true}
  store.show(error,'sync',{dedupe:true})
  const id=store.getSnapshot().id
  store.show(error,'sync',{dedupe:true});assert.equal(store.getSnapshot().id,id)
  store.dismiss();store.show(error,'sync',{dedupe:true});assert.equal(store.getSnapshot(),null)
  store.show(error,'formulario');assert.equal(store.getSnapshot().source,'formulario')
  store.show('','sync');assert.equal(store.getSnapshot().source,'formulario')
  store.dismiss();assert.equal(store.getSnapshot(),null)
})
