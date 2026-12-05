// La cookie de sesión es HttpOnly. Solo se lee la cookie CSRF, que no autentica.
export async function sessionFetch(url,options={}) {
  const headers=new Headers(options.headers)
  const method=(options.method||'GET').toUpperCase()
  if(!['GET','HEAD','OPTIONS'].includes(method)){
    const csrf=document.cookie.split('; ').find(v=>v.startsWith('textil_csrf='))?.slice('textil_csrf='.length)
    if(csrf)headers.set('X-CSRF-TOKEN',decodeURIComponent(csrf))
  }
  return fetch(url,{...options,headers,credentials:'same-origin',signal:options.signal||AbortSignal.timeout(15000)})
}
