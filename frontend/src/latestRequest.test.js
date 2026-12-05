import test from 'node:test'
import assert from 'node:assert/strict'
import { createRequestGate } from './latestRequest.js'

test('a late older response cannot replace the newest read', async () => {
  const gate = createRequestGate()
  const old = gate.begin()
  const latest = gate.begin()
  let screen = 'initial'
  await Promise.resolve().then(() => { if (latest()) screen = 'new' })
  await Promise.resolve().then(() => { if (old()) screen = 'old' })
  assert.equal(screen, 'new')
})
test('mutations and unmount cancel pending read tickets', () => {
  const gate = createRequestGate()
  const ticket = gate.begin()
  gate.invalidate()
  assert.equal(ticket(), false)
  const refreshed = gate.begin()
  assert.equal(refreshed(), true)
})
