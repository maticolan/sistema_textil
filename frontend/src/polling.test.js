import test from 'node:test'
import assert from 'node:assert/strict'
import { startPolling } from './polling.js'

test('a slow request finishes before another poll is scheduled, and unmount stops further polls',async()=>{
  let finish,calls=0;const timers=[]
  const stop=startPolling(()=>{calls++;return new Promise(resolve=>{finish=resolve})},{schedule(fn,ms){timers.push({fn,ms});return timers.length},cancel(){}})
  await Promise.resolve()
  assert.equal(calls,1);assert.equal(timers.length,0)
  finish();await Promise.resolve()
  assert.equal(timers[0].ms,1000)
  const next=timers[0].fn()
  assert.equal(calls,2);assert.equal(timers.length,1)
  stop();finish();await next
  assert.equal(timers.length,1)
})
test('hidden pages skip requests and resume on the next visible poll',async()=>{
  let visible=false,calls=0;const timers=[]
  const stop=startPolling(async()=>{calls++},{visible:()=>visible,schedule(fn){timers.push(fn);return timers.length},cancel(){}})
  await Promise.resolve();assert.equal(calls,0)
  visible=true;await timers[0]();assert.equal(calls,1)
  stop();await timers[1]();assert.equal(calls,1)
})
