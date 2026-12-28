// Datos que se buscan en el momento de abrir la página, directo desde el teléfono.
// Mismas reglas que actualizar.py: si una fuente no responde, queda el último valor válido con su fecha. Nunca se estima.
const VIVO=(()=>{
const AD='https://api.argentinadatos.com/v1/', BC='https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/', D9='https://data912.com/live/', CB='https://api.exchange.coinbase.com/products/BTC-USD/';
const J=async(u,ms)=>{ const a=new AbortController(), t=setTimeout(()=>a.abort(),ms||6000); try{ const r=await fetch(u,{signal:a.signal,cache:'no-store'}); if(!r.ok) throw new Error('HTTP '+r.status); return await r.json(); } finally{ clearTimeout(t); } };
const partes=z=>{ const p={}; new Intl.DateTimeFormat('en-CA',{timeZone:z,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).formatToParts(new Date()).forEach(x=>p[x.type]=x.value); return {f:p.year+'-'+p.month+'-'+p.day,h:+p.hour%24,m:+p.minute}; };
const z=d=>+d.replace(/-/g,'').slice(0,8), dsem=d=>new Date(d+'T12:00:00Z').getUTCDay(), hab=d=>dsem(d)%6!==0, g6=v=>+(+v).toPrecision(6);
const masD=(d,n)=>new Date(Date.parse(d+'T12:00:00Z')+n*864e5).toISOString().slice(0,10);
const mesAntes=d=>{ let y=+d.slice(0,4), m=+d.slice(5,7)-1, q=+d.slice(8,10); if(!m){ m=12; y--; } q=Math.min(q,new Date(Date.UTC(y,m,0)).getUTCDate()); return y+'-'+String(m).padStart(2,'0')+'-'+String(q).padStart(2,'0'); };
const orden=(a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0;
const COLA={}, AMC={};
// agrega a una serie guardada los días nuevos (y corrige el último si la fuente lo revisó)
const unir=(s,c)=>{ if(!s||!c||!c.length) return; const m=new Map(s.t.map((t,i)=>[t,s.c[i]])); const u=s.t[s.t.length-1]; c.forEach(([d,v])=>{ if(z(d)>=u) m.set(z(d),g6(v)); }); const o=[...m].sort((a,b)=>a[0]-b[0]); s.t=o.map(x=>x[0]); s.c=o.map(x=>x[1]); };
const cola=(D,k,s)=>{ COLA[k]=s.slice(-60); unir(D.s[k],COLA[k]); };
const foto=(D,k,s,src)=>{ const [d,c]=s[s.length-1], o=D.tv[k]||{}; if(o.f&&z(o.f)>z(d)) return; if(o.c&&Math.abs(c/o.c-1)>.35) throw new Error('salto fuera de rango'); const v=s.slice(-200).map(x=>x[1]), a=s.filter(x=>x[0]<=mesAntes(d)).pop(); D.tv[k]={c,h:(c/s[s.length-2][1]-1)*100,m:v.length===200?v.reduce((x,y)=>x+y,0)/200:null,p:a?(c/a[1]-1)*100:null,f:d,src,prov:0}; };
const G={
 async dolar(D,ar){ const fer=new Set(D.meta.feriadosAR||[]), CASAS=[['contadoconliqui','CCL'],['mayorista','Mayorista'],['oficial','Oficial'],['bolsa','MEP'],['blue','Blue']]; const R=await Promise.all(CASAS.map(c=>J(AD+'cotizaciones/dolares/'+c[0]))), S={}, T=[];
  CASAS.forEach(([,nom],q)=>{ const s=R[q].filter(x=>+x.venta&&x.fecha>='2025-01-01'&&(x.fecha<ar.f||(x.fecha===ar.f&&ar.h>=18))&&hab(x.fecha)&&!fer.has(x.fecha)).map(x=>[x.fecha,+x.venta]).sort(orden);
   for(let i=s.length-1;i>Math.max(s.length-30,1);i--){ const j=Math.abs(s[i][1]/s[i-1][1]-1)>.08, sig=i===s.length-1||Math.abs(s[i+1][1]/s[i-1][1]-1)<.08, cc=new Map(S.CCL||[]), x=cc.get(s[i][0]), y=cc.get(s[i-1][0]); if(j&&sig&&!(x&&y&&Math.abs(x/y-1)>.04)) s.splice(i,1); }
   if(s.length<30) throw new Error('serie corta'); S[nom]=s; const l=s[s.length-1], fm=s.filter(x=>x[0]<l[0].slice(0,7)+'-01').pop(), fa=s.filter(x=>x[0]<l[0].slice(0,4)+'-01-01').pop(); T.push({n:nom,f:l[0],u:l[1],d:l[1]/s[s.length-2][1]-1,m:l[1]/fm[1]-1,a:l[1]/fa[1]-1,fm:fm[0],fa:fa[0]}); });
  if(T[0].f<D.ar.dol[0].f) throw new Error('dato anterior al guardado'); return ()=>{ foto(D,'USDARS',S.Mayorista,'argentinadatos.com'); D.ar.dol=T; cola(D,'CCL',S.CCL); cola(D,'OFICIAL',S.Oficial); return T[0].f; }; },
 async riesgo(D,ar){ const s=(await J(AD+'finanzas/indices/riesgo-pais')).filter(x=>+x.valor).map(x=>[x.fecha.slice(0,10),+x.valor]).filter(x=>hab(x[0])&&(x[0]<ar.f||(x[0]===ar.f&&ar.h>=18))).sort(orden); return ()=>{ cola(D,'RIESGO',s); return s[s.length-1][0]; }; },
 async bce(D){ const j=(await J('https://api.frankfurter.dev/v1/'+masD(partes('UTC').f,-400)+'..?base=USD&symbols=JPY,EUR')).rates, y=Object.entries(j).map(([d,v])=>[d,v.JPY]).sort(orden), e=Object.entries(j).map(([d,v])=>[d,1/v.EUR]).sort(orden); if(y.length<210) throw new Error('serie corta'); return ()=>{ foto(D,'USDJPY',y,'BCE, referencia diaria'); foto(D,'EURUSD',e,'BCE, referencia diaria'); cola(D,'USDJPY',y); cola(D,'EURUSD',e); return y[y.length-1][0]; }; },
 async btc(D){ const h=partes('UTC').f, s=(await J(CB+'candles?granularity=86400&start='+masD(h,-290)+'T00:00:00Z&end='+h+'T00:00:00Z')).map(x=>[new Date(x[0]*1000).toISOString().slice(0,10),+x[4]]).filter(x=>x[0]<h).sort(orden); if(s.length<210) throw new Error('serie corta');
  return ()=>{ foto(D,'BTCUSD',s,'Coinbase, cierre 21 h'); cola(D,'BTCUSD',s.filter(x=>hab(x[0]))); const t=D.liq.t, u=s[s.length-1]; t.btc=u[1]; t.dia.btc=+D.tv.BTCUSD.h.toFixed(3); t.fd.btc=u[0]; return u[0]; }; },
 async bcra(D){ const ID={tc:5,res:1,comp:78,badlar:7,tamar:44,tm20:8,adel:13,pers:14,pase:150,pf:12}, K=Object.keys(ID), B={}; const R=await Promise.all(K.map(k=>J(BC+ID[k]+'?limit=40'))); K.forEach((k,i)=>{ B[k]=R[i].results[0].detalle.filter(x=>x.valor!=null).map(x=>[x.fecha.slice(0,10),+x.valor]).sort(orden); if(!B[k].length) throw new Error('serie vacía'); });
  return ()=>{ cola(D,'RESERVAS',B.res); cola(D,'A3500',B.tc); for(const k of ['tc','res','comp','badlar','tamar','tm20','adel','pers']) AMC[k]=B[k];
   D.ar.tas=[[150,'Pases a 1 día entre terceros','pase'],[12,'Plazo fijo a 30 días','pf'],[7,'BADLAR bancos privados','badlar'],[44,'TAMAR bancos privados','tamar']].map(([id,n,k])=>{ const s=B[k], u=s[s.length-1], lim=masD(u[0],-30), a=s.filter(x=>x[0]<=lim).pop(); return {id,n,f:u[0],v:u[1],fm:a?a[0]:null,vm:a?a[1]:null}; }); D.ar.tamar={f:D.ar.tas[3].f,v:D.ar.tas[3].v}; return B.tc[B.tc.length-1][0]; }; }
};
// busca todo a la vez; cada fuente entra completa o no entra
async function cargar(D){ const ar=partes('America/Argentina/Buenos_Aires'), mal=[];
 const R=await Promise.allSettled(Object.keys(G).map(k=>G[k](D,ar).then(f=>[k,f])));
 R.forEach((r,i)=>{ const k=Object.keys(G)[i], g=D.meta.grupos[k]; const bk=JSON.stringify([D.tv,D.s,D.ar,D.liq.t]); try{ if(r.status!=='fulfilled') throw r.reason; const f=r.value[1](); if(g){ g.f=f; g.ok=1; delete g.err; g.vivo=1; } }catch(e){ [D.tv,D.s,D.ar,D.liq.t]=JSON.parse(bk); mal.push(g?g.n:k); } });
 return {mal,hora:String(ar.h).padStart(2,'0')+':'+String(ar.m).padStart(2,'0'),f:ar.f}; }
// completa los archivos que se piden después (gráficos y pestaña del BCRA)
const completar=(f,o)=>{ if(f.startsWith('series.json')) for(const k in COLA) unir(o[k],COLA[k]); if(f.startsWith('argm.json')&&o.bcra) for(const k in AMC){ const s=o.bcra[k]; if(!s) continue; const u=s.length?s[s.length-1][0]:''; AMC[k].forEach(p=>{ if(p[0]>u) s.push([p[0],+p[1].toFixed(4)]); }); } return o; };

// ---------- recuadro «Ahora»: precios del momento. No entran en el puntaje, que usa cierres ----------
const nf=(v,d)=>v.toLocaleString('es-AR',{minimumFractionDigits:d,maximumFractionDigits:d});
const hAR=t=>new Date(t).toLocaleTimeString('es-AR',{hour:'2-digit',minute:'2-digit',hour12:false,timeZone:'America/Argentina/Buenos_Aires'}), dAR=t=>new Date(t).toLocaleDateString('es-AR',{day:'2-digit',month:'2-digit',timeZone:'America/Argentina/Buenos_Aires'});
const EST={};
async function ahora(el,rueda){ const P={
  dol:()=>J('https://dolarapi.com/v1/dolares').then(a=>[['contadoconliqui','CCL'],['bolsa','MEP'],['blue','Blue'],['oficial','Oficial'],['mayorista','Mayorista']].map(([c,n])=>{ const x=a.find(y=>y.casa===c); return x&&x.venta?{n,v:nf(+x.venta,+x.venta%1?1:0),s:(dAR(x.fechaActualizacion)===dAR(Date.now())?'':dAR(x.fechaActualizacion)+' ')+hAR(x.fechaActualizacion)}:null; })),
  rp:()=>J(AD+'finanzas/indices/riesgo-pais/ultimo').then(x=>[{n:'Riesgo país',v:nf(+x.valor,0),s:'al '+x.fecha.slice(8,10)+'/'+x.fecha.slice(5,7)}]),
  btc:()=>J(CB+'stats').then(x=>[{n:'Bitcoin',v:nf(+x.last,0),h:(x.last/x.open-1)*100,s:'24 h'}]),
  bon:()=>J(D9+'arg_bonds').then(a=>['GD30D','AL30D','GD35D'].map(k=>{ const x=a.find(y=>y.symbol===k); return x&&x.c?{n:k,v:nf(x.c,2),h:x.pct_change}:null; })),
  adr:()=>Promise.all([J(D9+'usa_adrs'),J(D9+'usa_stocks',9000)]).then(([p,q])=>p.concat(q)).then(a=>['GGAL','YPF','PAM','BMA','VIST','CEPU','TGS','BBAR','SUPV','TSM'].map(k=>{ const x=a.find(y=>y.symbol===k); return x&&x.c?{n:k,v:nf(x.c,2),h:x.pct_change}:null; })),
  usa:()=>J(D9+'usa_stocks',9000).then(a=>['NVDA','AAPL','MSFT','GOOGL','AMZN','META','TSLA','JPM'].map(k=>{ const x=a.find(y=>y.symbol===k); return x&&x.c?{n:k,v:nf(x.c,2),h:x.pct_change}:null; })) };
 const pinta=()=>{ el.textContent=''; const mk=(t,c,x)=>{ const e=document.createElement(t); if(c) e.className=c; if(x!=null) e.textContent=x; return e; };
  el.append(mk('h3','','Ahora')); const ny=partes('America/New_York'), ab=rueda&&rueda(ny.f)&&ny.h*60+ny.m>=570&&ny.h<16; el.append(mk('p','s',ab?'Rueda de Nueva York abierta. Son precios del momento: no entran en el puntaje, que usa cierres.':'Rueda de Nueva York cerrada: último precio operado.'));
  [['Dólar y riesgo país',['dol','rp']],['Bonos y ADR argentinos',['bon','adr']],['Acciones de EE.UU. y bitcoin',['usa','btc']]].forEach(([t,ks])=>{ el.append(mk('h4','',t)); const g=mk('div','vg'); ks.forEach(k=>{ const e=EST[k]; if(!e){ g.append(mk('span','vx','Buscando…')); return; } if(!e.l) return; e.l.filter(Boolean).forEach(x=>{ const c=mk('div','vc'); c.append(mk('span','',x.n),mk('b','',x.v)); if(x.h!=null&&isFinite(x.h)) c.append(mk('em',x.h>0?'up':x.h<0?'dn':'',(x.h>0?'▲':x.h<0?'▼':'')+nf(Math.abs(x.h),1)+'%')); if(x.s||e.mal) c.append(mk('i','',(x.s||'')+(e.mal?' · de las '+e.t:''))); g.append(c); }); }); const f=ks.filter(k=>EST[k]&&!EST[k].l); if(f.length) g.append(mk('span','vx','Una fuente no respondió.')); el.append(g); });
  const ts=Object.values(EST).filter(e=>e.l&&!e.mal).map(e=>e.t).sort(); if(ts.length) el.append(mk('p','s','Consultado a las '+ts[ts.length-1]+'. Fuentes: dolarapi.com, argentinadatos.com, data912 y Coinbase.')); };
 pinta(); await Promise.all(Object.keys(P).map(k=>P[k]().then(l=>{ EST[k]={l,t:hAR(Date.now())}; }).catch(()=>{ EST[k]=EST[k]&&EST[k].l?Object.assign(EST[k],{mal:1}):{l:null}; }).then(pinta))); }
return {cargar,completar,ahora}; })();
