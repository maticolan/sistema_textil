import { useState, useEffect } from 'react' 
import logo from './WALLO_LILY.avif'
import Produccion from './Produccion.jsx'
import Equipo from './Equipo.jsx'
import Cuenta from './Cuenta.jsx'
import SectionIntro from './SectionIntro.jsx'
import { sessionFetch } from './apiClient.js'
import { useNotice, useDismissNotices } from './useNotice.js'
import './App.css'

// Paleta de Colores Corporativa - Wallo & Lily
const TEMA = {
  bg: '#FBF7F8',           
  card: '#FFFFFF',         
  primary: '#9C4857',
  primaryHover: '#9C4857', 
  text: '#2B2325',         
  subtext: '#6E6165',      
  border: '#EBDCE0',
  errorBg: '#FDF0F2',      
  errorText: '#D32F2F',    
  successText: '#2E7D32',
  warningText: '#E65100',
  warning: '#FFFFFF',
  danger: '#FFFFFF',
};

const ADMIN_INTROS = {
  trabajadoras: { title: 'Cuentas', description: 'Administra las cuentas y los accesos al sistema.' },
  areas: { title: 'Áreas', description: 'Organiza las áreas de trabajo de la empresa.' },
  tipos: { title: 'Tipos de prenda', description: 'Administra los tipos de prenda y sus prefijos.' },
  modelos: { title: 'Modelos', description: 'Registra los modelos de cada tipo de prenda.' },
  combinaciones: { title: 'Combinaciones', description: 'Administra las combinaciones de cada modelo.' },
}

function App() {
  const [usuario, setUsuario] = useState('')
  const [contrasena, setContrasena] = useState('')
  const setMensaje = useNotice('acceso')
  const [logeado, setLogeado] = useState(false)

  const [rolActivo, setRolActivo] = useState('')
  const [nombreActivo, setNombreActivo] = useState('')

  const [nuevoNombre, setNuevoNombre] = useState('')
  const [nuevoUsername, setNuevoUsername] = useState('')
  const [nuevoDni, setNuevoDni] = useState('')
  const [nuevaClave, setNuevaClave] = useState('')
  const [credencial, setCredencial] = useState(null)
  const [requiereClave, setRequiereClave] = useState(false)
  const [cuenta, setCuenta] = useState(false)
  const [nuevoRol, setNuevoRol] = useState('Trabajadora')
  const setMensajeRegistro = useNotice('cuentas')

  const [modoEdicion, setModoEdicion] = useState(false)
  const [idEdicion, setIdEdicion] = useState(null)

  const [listaUsuarios, setListaUsuarios] = useState([])
  const [vistaAdmin, setVistaAdmin] = useState('trabajadoras')
  const [vistaPrincipalAdmin, setVistaPrincipalAdmin] = useState('produccion')
  
  const dismissNotices=useDismissNotices()
  useEffect(()=>dismissNotices(),[dismissNotices,vistaPrincipalAdmin,vistaAdmin])

  // Estados para Áreas
  const [nuevaArea, setNuevaArea] = useState('')
  const [listaAreas, setListaAreas] = useState([])
  const setMensajeArea = useNotice('areas')

  // Estados para Tipos de Prenda
  const [nuevoTipoNombre, setNuevoTipoNombre] = useState('')
  const [nuevoTipoPrefijo, setNuevoTipoPrefijo] = useState('')
  const [listaTiposPrenda, setListaTiposPrenda] = useState([])
  const setMensajeTipoPrenda = useNotice('tipos')

  // Estados para Modelos de Prenda
  const [nuevoModeloNombre, setNuevoModeloNombre] = useState('')
  const [nuevoModeloTipoId, setNuevoModeloTipoId] = useState('')
  const [listaModelosPrenda, setListaModelosPrenda] = useState([])
  const setMensajeModeloPrenda = useNotice('modelos')

  // Estados para Combinaciones de Prenda
  const [nuevoCombinacionNombre, setNuevoCombinacionNombre] = useState('')
  const [nuevoCombinacionModeloId, setNuevoCombinacionModeloId] = useState('')
  const [listaCombinacionesPrenda, setListaCombinacionesPrenda] = useState([])
  const setMensajeCombinacionPrenda = useNotice('combinaciones')

  const manejarCierreSesion = async (expirada = false) => {
    if (!expirada) {
      try {
        const r=await sessionFetch(`${API_URL}/auth/logout`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
        if(!r.ok&&![401,422].includes(r.status)){setMensaje('No se pudo cerrar la sesión. Intenta nuevamente.');return}
      } catch {setMensaje('No se pudo conectar para cerrar la sesión. Intenta nuevamente.');return}
    }
    setRequiereClave(false);setCuenta(false);
    setLogeado(false);
    setUsuario('');
    setContrasena('');
    localStorage.removeItem('token_rosas'); // <--- NUEVO: Limpiamos la memoria
    setNombreActivo('');
    setRolActivo('');

    setMensajeRegistro('');
    setListaUsuarios([]);

    if (expirada) {
      setMensaje('⏳ Tu sesión ha expirado por seguridad. Vuelve a ingresar.');
    } else {
      setMensaje('');
    }
  };

const fetchConToken = async (url, opciones = {}) => {
    let respuesta;
    try {
      respuesta = await sessionFetch(url, opciones);
    } catch {
      throw new Error('No se pudo conectar con el servidor. Revisa la conexión e inténtalo de nuevo.');
    }

    if (respuesta.status === 401 || respuesta.status === 422) {
      manejarCierreSesion(true);
      throw new Error("Sesión expirada o token corrupto");
    }

    return respuesta;
  };

  // ESTADO RESPONSIVE
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 768);

  const API_URL = import.meta.env.VITE_API_URL || '/api';

  useEffect(() => {
    localStorage.removeItem('token_rosas');
    let active = true;
    sessionFetch(`${API_URL}/produccion/sesion`)
      .then(async response => {
        if ([401, 422].includes(response.status)) {
          if (active) localStorage.removeItem('token_rosas');
          return;
        }
        const session = await response.json();
        if (active && response.ok && session.estado === 'exito') {
          setNombreActivo(session.nombre); setRolActivo(session.rol); setRequiereClave(Boolean(session.requiere_cambio_clave)); setLogeado(true);
        }
      }).catch(() => { if (active) setMensaje('No se pudo conectar con el servidor.'); });
    return () => { active = false; };
  }, [API_URL,setMensaje]);

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth <= 768);
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const fetchUsuarios = async () => {
    try {
      const response = await fetchConToken(`${API_URL}/usuarios`);
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setListaUsuarios(datos.usuarios);
      }
    } catch (error) {
      console.error("Error al obtener usuarios:", error);
    }
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setMensaje({text:'Ingresando…',error:false});
    try {
      const response = await sessionFetch(`${API_URL}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: usuario, password: contrasena }),
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setNombreActivo(datos.nombre);
        setRolActivo(datos.rol);

        setRequiereClave(Boolean(datos.requiere_cambio_clave));setContrasena('');
        setLogeado(true);
        setMensaje(''); 
      } else {
        setMensaje(datos.mensaje);
      }
    } catch {
      setMensaje('Error al conectar con el servidor');
    }
  };

  const handleGuardarUsuario = async (e) => {
    e.preventDefault();
    setMensajeRegistro({text:'Guardando…',error:false});

    const url = modoEdicion 
    ? `${API_URL}/usuarios/${idEdicion}`
    : `${API_URL}/usuarios`;
    const method = modoEdicion ? 'PUT' : 'POST';

    try {
      const response = await fetchConToken(url, {
        method: method,
        headers: { 'Content-Type': 'application/json'},
        body: JSON.stringify({
          nombre: nuevoNombre, username: nuevoUsername, tipo: nuevoRol, usuario_ingreso: nuevoDni, password: nuevaClave
        }),
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setMensajeRegistro("✅ " + datos.mensaje);
        setNuevoNombre(''); setNuevoUsername(''); setNuevoDni(''); setNuevaClave('');
        fetchUsuarios();
      } else {
        setMensajeRegistro("❌ " + datos.mensaje);
      }
    } catch {
      setMensajeRegistro('❌ Error al conectar con el servidor');
    }
  };

  const activarEdicion = (user) => {
    setModoEdicion(true);
    setIdEdicion(user.user_id);
    setNuevoNombre(user.nombre);
    setNuevoUsername(user.username);
    setNuevoDni(user.usuario_ingreso || '');setNuevoRol(user.tipo);
    setMensajeRegistro('');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const cancelarEdicion = () => {
    setModoEdicion(false);
    setIdEdicion(null);
    setNuevoNombre(''); 
    setNuevoUsername(''); 
    setNuevoDni('');
  }

  const handleEliminarUsuario = async (userId) => {
    if (window.confirm("¿Estás seguro de que deseas eliminar esta trabajadora?")) {
     try {
        const response = await fetchConToken(`${API_URL}/usuarios/${userId}`, {
          method: 'DELETE',
          headers: { 'Content-Type': 'application/json'},
        });
        const datos = await response.json();

        if (datos.estado === 'exito') {
          setMensajeRegistro("✅ " + datos.mensaje);
          fetchUsuarios();
        } else {
          setMensajeRegistro("❌ " + datos.mensaje);
        }
      } catch {
        setMensajeRegistro('❌ Error al conectar con el servidor');
      }
    }
  };

  const fetchAreas = async () => {
    try {
      const response = await fetchConToken(`${API_URL}/areas`);
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setListaAreas(datos.areas); 
      }
    } catch (error) {
      console.error('Error al obtener las áreas:', error);
    }
  };

  const fetchTiposPrenda = async () => {
    try {
        const response = await fetchConToken(`${API_URL}/tipos_prendas`);
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setListaTiposPrenda(datos.tipos_prendas);
      }
    } catch (error) {
      console.error('Error al obtener los tipos de prendas:', error);
    }
  };

  const fetchModelosPrenda = async () => {
    try {
      const response = await fetchConToken(`${API_URL}/modelos_prendas`);
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setListaModelosPrenda(datos.modelos_prendas);
      }
    } catch (error) {
      console.error('Error al obtener los modelos:', error);
    }
  }

  const fetchCombinacionesPrenda = async () => {
    try {
      const response = await fetchConToken(`${API_URL}/combinaciones_prendas`);
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setListaCombinacionesPrenda(datos.combinaciones_prendas);
      }
    } catch (error) {
      console.error('Error al obtener las combinaciones:', error);
    }
  }

  useEffect(() => {
    if (!logeado || requiereClave || rolActivo !== 'Admin' || vistaPrincipalAdmin !== 'administracion') return;
    let active = true;
    const requests = {
      trabajadoras: [['usuarios', d => setListaUsuarios(d.usuarios)]],
      areas: [['areas', d => setListaAreas(d.areas)]],
      tipos: [['tipos_prendas', d => setListaTiposPrenda(d.tipos_prendas)]],
      modelos: [['tipos_prendas', d => setListaTiposPrenda(d.tipos_prendas)], ['modelos_prendas', d => setListaModelosPrenda(d.modelos_prendas)]],
      combinaciones: [['modelos_prendas', d => setListaModelosPrenda(d.modelos_prendas)], ['combinaciones_prendas', d => setListaCombinacionesPrenda(d.combinaciones_prendas)]],
    };
    for (const [path, apply] of requests[vistaAdmin] || []) {
      sessionFetch(`${API_URL}/${path}`)
        .then(async response => {
          if ([401, 422].includes(response.status)) {
            if (active) { localStorage.removeItem('token_rosas'); setLogeado(false); setMensaje('Tu sesión ha expirado. Vuelve a ingresar.'); }
            return;
          }
          const result = await response.json();
          if (active && result.estado === 'exito') apply(result);
        }).catch(error => console.error('Error al cargar administración:', error));
    }
    return () => { active = false; };
  }, [rolActivo, vistaPrincipalAdmin, vistaAdmin, logeado, requiereClave, API_URL,setMensaje]);

  const handleGuardarArea = async (e) => {
    e.preventDefault();
    setMensajeArea({text:'Guardando…',error:false});

    try {
      const response = await fetchConToken(`${API_URL}/areas`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json'},
        body: JSON.stringify({ nombre: nuevaArea }), 
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setMensajeArea("✅ " + datos.mensaje);
        setNuevaArea('');
        fetchAreas();
      } else {
        setMensajeArea("❌ " + datos.mensaje);
      }
    } catch {
      setMensajeArea('❌ Error al conectar con el servidor');
    }
  };

  const handleGuardarTipoPrenda = async (e) => {
    e.preventDefault();
    setMensajeTipoPrenda({text:'Guardando…',error:false});

    try {
      const response = await fetchConToken(`${API_URL}/tipos_prendas`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json'},
        body: JSON.stringify({ nombre: nuevoTipoNombre, cod_prefijo: nuevoTipoPrefijo }),
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setMensajeTipoPrenda("✅ " + datos.mensaje);
        setNuevoTipoNombre('');
        setNuevoTipoPrefijo('');
        fetchTiposPrenda();
      } else {
        setMensajeTipoPrenda("❌ " + datos.mensaje);
      }
    } catch {
      setMensajeTipoPrenda('❌ Error al conectar con el servidor');
    }
  };

  const handleGuardarModeloPrenda = async (e) => {
    e.preventDefault();
    setMensajeModeloPrenda({text:'Guardando…',error:false});

    try {
      const response = await fetchConToken(`${API_URL}/modelos_prendas`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json'},
        body: JSON.stringify({ nombre: nuevoModeloNombre, tipo_id: nuevoModeloTipoId }),
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setMensajeModeloPrenda("✅ " + datos.mensaje);
        setNuevoModeloNombre('');
        setNuevoModeloTipoId('');
        fetchModelosPrenda();
      } else {
        setMensajeModeloPrenda("❌ " + datos.mensaje);
      }
    } catch {
      setMensajeModeloPrenda('❌ Error al conectar con el servidor');
    }
  };

  const handleGuardarCombinacionPrenda = async (e) => {
    e.preventDefault();
    setMensajeCombinacionPrenda({text:'Guardando…',error:false});

    try {
      const response = await fetchConToken(`${API_URL}/combinaciones_prendas`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json'},
        body: JSON.stringify({
          nombre: nuevoCombinacionNombre,
          modelo_id: nuevoCombinacionModeloId
        }),
      });
      const datos = await response.json();
      if (datos.estado === 'exito') {
        setMensajeCombinacionPrenda("✅ " + datos.mensaje);
        setNuevoCombinacionNombre('');
        setNuevoCombinacionModeloId('');
        fetchCombinacionesPrenda();
      } else {
        setMensajeCombinacionPrenda("❌ " + datos.mensaje);
      }
    } catch {
      setMensajeCombinacionPrenda('❌ Error al conectar con el servidor');
    }
  };


  return (
    <div className="textil-app" style={{ minHeight: '100vh', fontFamily: 'sans-serif', backgroundColor: TEMA.bg, color: TEMA.text, padding: isMobile ? '10px' : '20px', boxSizing: 'border-box' }}>
      
      {!logeado ? (
        /* PANTALLA DE LOGIN */
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '90vh' }}>
          <form onSubmit={handleLogin} style={{ backgroundColor: TEMA.card, padding: '40px', borderRadius: '14px', boxShadow: '0 10px 25px rgba(43, 35, 37, 0.08)', width: '100%', maxWidth: '320px', border: `1px solid ${TEMA.border}` }}>
            
            {/* LOGO EN EL LOGIN */}
            <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '15px' }}>
              <img src={logo} alt="Wallo & Lily" style={{ width: '200px', borderRadius: '0%' }} />
            </div>

            <h2 style={{ textAlign: 'center', marginBottom: '25px', color: TEMA.primary, fontSize: '26px', fontWeight: '600' }}>Wallo & Lily</h2>
            
            <div style={{ marginBottom: '18px' }}>
              <label style={{ display: 'block', marginBottom: '8px', fontWeight: '500', color: TEMA.subtext, fontSize: '14px' }}>Usuario:</label>
              <input type="text" value={usuario} onChange={(e) => setUsuario(e.target.value)} style={{ width: '100%', padding: '11px', boxSizing: 'border-box', border: `1px solid ${TEMA.border}`, borderRadius: '8px', fontSize: '15px', color: TEMA.text, backgroundColor: TEMA.card, outline: 'none' }} required />
            </div>

            <div style={{ marginBottom: '25px' }}>
              <label style={{ display: 'block', marginBottom: '8px', fontWeight: '500', color: TEMA.subtext, fontSize: '14px' }}>Contraseña:</label>
              <input type="password" value={contrasena} onChange={(e) => setContrasena(e.target.value)} style={{ width: '100%', padding: '11px', boxSizing: 'border-box', border: `1px solid ${TEMA.border}`, borderRadius: '8px', fontSize: '15px', color: TEMA.text, backgroundColor: TEMA.card, outline: 'none' }} required />
            </div>

            <button type="submit" style={{ width: '100%', padding: '12px', backgroundColor: TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', cursor: 'pointer', fontSize: '16px', fontWeight: '600', transition: 'background 0.3s' }}>Ingresar</button>

          </form>
        </div>
      ) : (
        /* DASHBOARD */
        <div className="app-shell">
          
          <div className="app-header" style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'space-between', alignItems: isMobile ? 'flex-start' : 'center', gap: '15px', backgroundColor: TEMA.card, padding: '20px 30px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', marginBottom: '25px', border: `1px solid ${TEMA.border}` }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '15px' }}>
              {/* LOGO EN EL HEADER */}
              <img src={logo} alt="Logo" style={{ width: '45px', borderRadius: '50%' }} />
              <h2 style={{ margin: 0, color: TEMA.primary, lineHeight: '1.4', fontSize: '20px', fontWeight: '600' }}>Hola, {nombreActivo} ({rolActivo})</h2>
            </div>
            <div className="app-actions"><button onClick={() => setCuenta(true)}>Mi cuenta</button><button onClick={() => manejarCierreSesion(false)} style={{ width: isMobile ? '100%' : 'auto', padding: '9px 18px', cursor: 'pointer', backgroundColor: TEMA.card, border: `2px solid ${TEMA.primary}`, color: TEMA.primary, borderRadius: '8px', fontWeight: '600', fontSize: '14px' }}>Cerrar sesión</button></div>
          </div>

          {(requiereClave || cuenta) ? <Cuenta apiUrl={API_URL} fetchConToken={fetchConToken} required={requiereClave} onCancel={() => setCuenta(false)} onDone={() => { manejarCierreSesion(true);setMensaje('Contraseña actualizada. Vuelve a ingresar.')}}/> : <>
          {rolActivo === 'Admin' && <nav className="app-nav" aria-label="Secciones principales">{[['produccion','Producción'],['administracion','Administración'],['desempeno','Desempeño']].map(([id,label])=><button key={id} aria-pressed={vistaPrincipalAdmin===id} onClick={() => setVistaPrincipalAdmin(id)}>{label}</button>)}</nav>}
          {/* SUB-MENÚ DE ADMINISTRACIÓN */}
          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && (
            <nav className="app-subnav" aria-label="Administración">{[['trabajadoras','Cuentas'],['areas','Áreas'],['tipos','Tipos'],['modelos','Modelos'],['combinaciones','Combinaciones'],['pedidos','Pedidos']].map(([id,label])=><button key={id} aria-pressed={vistaAdmin===id} onClick={()=>setVistaAdmin(id)}>{label}</button>)}</nav>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && ADMIN_INTROS[vistaAdmin] && (
            <SectionIntro section="ADMINISTRACIÓN" {...ADMIN_INTROS[vistaAdmin]} />
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'trabajadoras' && (
            <>
              {/* FORMULARIO DE REGISTRO */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}`, marginBottom: '25px' }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>
                  {modoEdicion ? 'Editar cuenta' : 'Registrar cuenta'}
                </h3>
                {/* RESPONSIVE: gridTemplateColumns se adapta al celular */}
                <form onSubmit={handleGuardarUsuario} style={{ display: 'grid', gap: '18px', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Nombre Completo:</label>
                    <input type="text" value={nuevoNombre} onChange={(e) => setNuevoNombre(e.target.value)} required style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Nombre de Usuario (Username):</label>
                    <input type="text" value={nuevoUsername} onChange={(e) => setNuevoUsername(e.target.value)} required style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>DNI (8 dígitos):</label>
                    <input disabled={nuevoRol==='Pantalla'} type="text" value={nuevoDni} onChange={(e) => setNuevoDni(e.target.value)} required={nuevoRol==='Trabajadora'} maxLength="8" style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Rol:</label>
                    <select disabled={modoEdicion} value={nuevoRol} onChange={(e) => setNuevoRol(e.target.value)} style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }}>
                      <option value="Trabajadora">Trabajadora</option><option value="Pantalla">Pantalla de planta · solo lectura</option>
                    </select>
                  </div>
                  {!modoEdicion && <label className="app-field">Contraseña temporal (mínimo 12 caracteres)<input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={nuevaClave} onChange={e=>setNuevaClave(e.target.value)}/><small>Se solicitará cambiarla al primer ingreso. Las cuentas de pantalla no usan DNI.</small></label>}
                  <div style={{ gridColumn: isMobile ? 'span 1' : 'span 2', textAlign: 'center', marginTop: '10px', display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'center', gap: '15px' }}>
                    {modoEdicion && (
                      <button type="button" onClick={cancelarEdicion} style={{ padding: '12px 25px', backgroundColor: '#FFFFFF', color: TEMA.subtext, border: `1px solid ${TEMA.border}`, borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px' }}>
                        Cancelar
                      </button>
                    )}
                    <button type="submit" style={{ padding: '12px 35px', backgroundColor: modoEdicion ? TEMA.warningText : TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px' }}>
                      {modoEdicion ? 'Actualizar Datos' : 'Guardar cuenta'}
                    </button>
                  </div> 
                </form>

              </div>

              {credencial && <form className="app-card" onSubmit={async e=>{e.preventDefault();try{const r=await fetchConToken(`${API_URL}/usuarios/${credencial.user_id}/credencial`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:credencial.password})});const d=await r.json();setMensajeRegistro(d.mensaje);if(r.ok)setCredencial(null)}catch{setMensajeRegistro('No se pudo restablecer la contraseña.')}}}><h3>Contraseña temporal · {credencial.nombre}</h3><label className="app-field">Nueva contraseña temporal<input type="password" required autoComplete="new-password" minLength={12} maxLength={128} value={credencial.password} onChange={e=>setCredencial({...credencial,password:e.target.value})}/></label><div className="app-actions"><button>Guardar contraseña temporal</button><button type="button" onClick={()=>setCredencial(null)}>Cancelar</button></div></form>}
              {/* LISTA DE TRABAJADORAS CON SCROLL HORIZONTAL */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}` }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>Cuentas registradas</h3>
                
                <div style={{ overflowX: 'auto', width: '100%' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '600px' }}>
                    <thead>
                      <tr style={{ backgroundColor: TEMA.bg, borderBottom: `2px solid ${TEMA.border}` }}>
                        <th style={{ padding: '12px', textAlign: 'center', color: TEMA.subtext, fontWeight: '600' }}>Nombre</th>
                        <th style={{ padding: '12px', textAlign: 'center', color: TEMA.subtext, fontWeight: '600' }}>Usuario</th>
                        <th style={{ padding: '12px', textAlign: 'center', color: TEMA.subtext, fontWeight: '600' }}>DNI</th>
                        <th style={{ padding: '12px', textAlign: 'center', color: TEMA.subtext, fontWeight: '600' }}>Acciones</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listaUsuarios.map((user) => (
                        <tr key={user.user_id} style={{ borderBottom: `1px solid ${TEMA.border}` }}>
                          <td style={{ padding: '12px', fontWeight: '500' }}>{user.nombre}</td>
                          <td style={{ padding: '12px' }}>{user.username}</td>
                          <td style={{ padding: '12px' }}>{user.tipo==='Pantalla'?'Pantalla · solo lectura':user.usuario_ingreso}</td>
                          <td style={{ padding: '12px', textAlign: 'center' }}>
                            {user.tipo==='Trabajadora' && <button type="button" onClick={() => activarEdicion(user)} style={{ padding: '8px 16px', backgroundColor: TEMA.warning, color: TEMA.primary, border: 'none', borderRadius: '4px', fontWeight: '600', cursor: 'pointer', marginRight: '10px', marginBottom: isMobile ? '10px' : '0' }}>
                              Editar
                            </button>}
                            {user.tipo==='Trabajadora' && <button type="button" onClick={() => handleEliminarUsuario(user.user_id)} style={{ padding: '8px 16px', backgroundColor: TEMA.danger, color: TEMA.errorText, border: 'none', borderRadius: '4px', fontWeight: '600', cursor: 'pointer' }}>
                              Eliminar
                            </button>}
                            <button type="button" onClick={()=>setCredencial({user_id:user.user_id,nombre:user.nombre,password:''})}>Restablecer contraseña</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'areas' && (
            <>
              {/* === MÓDULO DE ÁREAS === */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}`, marginBottom: '25px' }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>➕ Registrar Nueva Área</h3>
                
                <form onSubmit={handleGuardarArea} style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', gap: '15px', alignItems: isMobile ? 'stretch' : 'flex-end' }}>
                  <div style={{ flex: '1' }}>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Nombre del Área:</label>
                    <input type="text" value={nuevaArea} onChange={(e) => setNuevaArea(e.target.value)} required placeholder="Ej. Corte, Costura, Remalle..." style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <button type="submit" style={{ padding: '11px 25px', backgroundColor: TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px' }}>
                    Guardar Área
                  </button>
                </form>

              </div>

              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}` }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>🏭 Áreas Registradas</h3>
                
                <div style={{ overflowX: 'auto', width: '100%' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '300px' }}>
                    <thead>
                      <tr style={{ backgroundColor: TEMA.bg, borderBottom: `2px solid ${TEMA.border}` }}>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Nombre del Área</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listaAreas.map((area) => (
                        <tr key={area.area_id} style={{ borderBottom: `1px solid ${TEMA.border}` }}>
                          <td style={{ padding: '12px' }}>{area.nombre}</td>
                        </tr>
                      ))}
                      {listaAreas.length === 0 && (
                        <tr>
                          <td colSpan="1" style={{ padding: '20px', textAlign: 'center', color: TEMA.subtext }}>No hay áreas registradas aún.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'tipos' && (
            <>
              {/* === MÓDULO TIPOS DE PRENDA === */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}`, marginBottom: '25px' }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>➕ Registrar Tipo de Prenda</h3>
                
                <form onSubmit={handleGuardarTipoPrenda} style={{ display: 'grid', gap: '15px', gridTemplateColumns: isMobile ? '1fr' : '2fr 1fr auto', alignItems: isMobile ? 'stretch' : 'flex-end' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Nombre:</label>
                    <input type="text" value={nuevoTipoNombre} onChange={(e) => setNuevoTipoNombre(e.target.value)} required placeholder="Ej. Chalina, Guantes..." style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Prefijo:</label>
                    <input type="text" value={nuevoTipoPrefijo} onChange={(e) => setNuevoTipoPrefijo(e.target.value)} required maxLength="1" placeholder="Ej. P" style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box', textTransform: 'uppercase' }} />
                  </div>
                  <button type="submit" style={{ padding: '11px 25px', backgroundColor: TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px', height: isMobile ? 'auto' : '42px' }}>
                    Guardar Tipo
                  </button>
                </form>

              </div>

              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}` }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>👕 Tipos Registrados</h3>
                
                <div style={{ overflowX: 'auto', width: '100%' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '400px' }}>
                    <thead>
                      <tr style={{ backgroundColor: TEMA.bg, borderBottom: `2px solid ${TEMA.border}` }}>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600', width: '30%' }}>Prefijo</th>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Tipo de Prenda</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listaTiposPrenda.map((tipo) => (
                        <tr key={tipo.tipo_id} style={{ borderBottom: `1px solid ${TEMA.border}` }}>
                          <td style={{ padding: '12px', fontWeight: 'bold' }}>{tipo.cod_prefijo}</td>
                          <td style={{ padding: '12px' }}>{tipo.nombre}</td>
                        </tr>
                      ))}
                      {listaTiposPrenda.length === 0 && (
                        <tr>
                          <td colSpan="2" style={{ padding: '20px', textAlign: 'center', color: TEMA.subtext }}>No hay tipos de prenda registrados aún.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'modelos' && (
            <>
              {/* === MÓDULO MODELOS DE PRENDA === */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}`, marginBottom: '25px' }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>➕ Registrar Modelo de Prenda</h3>
                
                <form onSubmit={handleGuardarModeloPrenda} style={{ display: 'grid', gap: '15px', gridTemplateColumns: isMobile ? '1fr' : '2fr 2fr auto', alignItems: isMobile ? 'stretch' : 'flex-end' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Nombre del Modelo:</label>
                    <input type="text" value={nuevoModeloNombre} onChange={(e) => setNuevoModeloNombre(e.target.value)} required placeholder="Ej. Modelo Trenzado, Jacquard..." style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Tipo de Prenda:</label>
                    <select value={nuevoModeloTipoId} onChange={(e) => setNuevoModeloTipoId(e.target.value)} required style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }}>
                      <option value="">Seleccione un tipo...</option>
                      {listaTiposPrenda.map((tipo) => (
                        <option key={tipo.tipo_id} value={tipo.tipo_id}>{tipo.nombre} - {tipo.cod_prefijo}</option>
                      ))}
                    </select>
                  </div>
                  <button type="submit" style={{ padding: '11px 25px', backgroundColor: TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px', height: isMobile ? 'auto' : '42px' }}>
                    Guardar Modelo
                  </button>
                </form>

              </div>

              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}` }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>👗 Modelos Registrados</h3>
                
                <div style={{ overflowX: 'auto', width: '100%' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '500px' }}>
                    <thead>
                      <tr style={{ backgroundColor: TEMA.bg, borderBottom: `2px solid ${TEMA.border}` }}>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Tipo de Prenda</th>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Nombre del Modelo</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listaModelosPrenda.map((mod) => (
                        <tr key={mod.modelo_id} style={{ borderBottom: `1px solid ${TEMA.border}` }}>
                          <td style={{ padding: '12px' }}>{mod.tipo_nombre}</td>
                          <td style={{ padding: '12px', fontWeight: '500' }}>{mod.modelo_nombre}</td>
                        </tr>
                      ))}
                      {listaModelosPrenda.length === 0 && (
                        <tr>
                          <td colSpan="2" style={{ padding: '20px', textAlign: 'center', color: TEMA.subtext }}>No hay modelos registrados aún.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'combinaciones' && (
            <>
              {/* === MÓDULO COMBINACIONES DE PRENDA === */}
              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}`, marginBottom: '25px' }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>➕ Registrar Combinación de Prenda</h3>
                
                <form onSubmit={handleGuardarCombinacionPrenda} style={{ display: 'grid', gap: '15px', gridTemplateColumns: isMobile ? '1fr' : '2fr 2fr auto', alignItems: isMobile ? 'stretch' : 'flex-end' }}>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Código / Nombre de la Combinación:</label>
                    <input type="text" value={nuevoCombinacionNombre} onChange={(e) => setNuevoCombinacionNombre(e.target.value)} required placeholder="Ej. CH-TRENZ-ROJO" style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }} />
                  </div>
                  <div>
                    <label style={{ display: 'block', marginBottom: '6px', color: TEMA.subtext, fontSize: '14px', fontWeight: '500' }}>Modelo de Prenda:</label>
                    <select value={nuevoCombinacionModeloId} onChange={(e) => setNuevoCombinacionModeloId(e.target.value)} required style={{ width: '100%', padding: '10px', border: `1px solid ${TEMA.border}`, borderRadius: '8px', backgroundColor: TEMA.card, color: TEMA.text, boxSizing: 'border-box' }}>
                      <option value="">Seleccione un modelo...</option>
                      {listaModelosPrenda.map((mod) => (
                        <option key={mod.modelo_id} value={mod.modelo_id}>{mod.modelo_nombre}</option>
                      ))}
                    </select>
                  </div>
                  <button type="submit" style={{ padding: '11px 25px', backgroundColor: TEMA.primary, color: '#FFFFFF', border: 'none', borderRadius: '8px', fontWeight: '600', cursor: 'pointer', fontSize: '15px', height: isMobile ? 'auto' : '42px' }}>
                    Guardar
                  </button>
                </form>

              </div>

              <div style={{ backgroundColor: TEMA.card, padding: isMobile ? '20px' : '35px', borderRadius: '14px', boxShadow: '0 4px 15px rgba(43, 35, 37, 0.04)', border: `1px solid ${TEMA.border}` }}>
                <h3 style={{ color: TEMA.primary, marginTop: 0, marginBottom: '20px', fontSize: '20px' }}>🧥 Combinaciones Registradas</h3>
                
                <div style={{ overflowX: 'auto', width: '100%' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', minWidth: '400px' }}>
                    <thead>
                      <tr style={{ backgroundColor: TEMA.bg, borderBottom: `2px solid ${TEMA.border}` }}>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Modelo de Prenda</th>
                        <th style={{ padding: '12px', color: TEMA.subtext, fontWeight: '600' }}>Nombre / Código</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listaCombinacionesPrenda.map((comb) => (
                        <tr key={comb.combinacion_id} style={{ borderBottom: `1px solid ${TEMA.border}` }}>
                          <td style={{ padding: '12px' }}>{comb.modelo_nombre}</td>
                          <td style={{ padding: '12px', fontWeight: '500' }}>
                            {comb.nombre}
                          </td>
                        </tr>
                      ))}
                      {listaCombinacionesPrenda.length === 0 && (
                        <tr>
                          <td colSpan="2" style={{ padding: '20px', textAlign: 'center', color: TEMA.subtext }}>No hay combinaciones registradas aún.</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}

          {rolActivo === 'Admin' && vistaPrincipalAdmin === 'administracion' && vistaAdmin === 'pedidos' && (
            <Produccion key="pedidos" initialTab="pedidos" apiUrl={API_URL} fetchConToken={fetchConToken} admin />
          )}

          {rolActivo === 'Pantalla' && <Equipo apiUrl={API_URL}/>}
{/* === VISTA PRINCIPAL: DESEMPEÑO === */}
          {(rolActivo === 'Trabajadora' || (rolActivo === 'Admin' && ['produccion', 'desempeno'].includes(vistaPrincipalAdmin))) && (
            <Produccion key={vistaPrincipalAdmin} initialTab={vistaPrincipalAdmin === 'desempeno' ? 'rendimiento' : 'registro'} apiUrl={API_URL} fetchConToken={fetchConToken} admin={rolActivo === 'Admin'} onPedidos={()=>{setVistaPrincipalAdmin('administracion');setVistaAdmin('pedidos')}} />
          )}


          </>}
        </div>
      )}
    </div>
  )
}

export default App
