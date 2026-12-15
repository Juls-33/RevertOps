import React, {useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import './style.css'
function App(){
 const [health,setHealth]=useState('Checking…')
 useEffect(()=>{const check=()=>fetch('/api/health').then(r=>{if(!r.ok)throw Error();return r.json()}).then(d=>setHealth(d.status)).catch(()=>setHealth('Unavailable'));check();const id=setInterval(check,5000);return ()=>clearInterval(id)},[])
 return <main className="min-h-screen bg-slate-100 p-8 text-slate-900"><div className="mx-auto max-w-5xl"><p className="text-xs font-semibold tracking-widest text-slate-500">NETWORK OPERATIONS</p><h1 className="mt-2 text-3xl font-bold">RevertOps</h1><p className="mt-2 text-slate-600">Development scaffold — no device operations implemented.</p><section className="mt-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"><h2 className="text-sm font-medium text-slate-500">Backend health</h2><p className="mt-2 text-xl font-semibold" aria-live="polite">{health}</p></section></div></main>
}
createRoot(document.getElementById('root')).render(<App/>);
