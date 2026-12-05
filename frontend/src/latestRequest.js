// Every reader receives a ticket. A newer read, mutation or unmount invalidates it.
export function createRequestGate() {
  let revision = 0
  return {
    begin() { const ticket = ++revision; return () => ticket === revision },
    invalidate() { revision++ },
  }
}
