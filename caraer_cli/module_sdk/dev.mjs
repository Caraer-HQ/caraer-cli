import {createServer} from 'node:http'
import {readdir,readFile} from 'node:fs/promises'
import {join} from 'node:path'
import {build} from 'esbuild'
import {fileURLToPath} from 'node:url'
import {compile,usesModuleSdk,moduleOptions} from './compiler.mjs'
const [root,port]=process.argv.slice(2)
const names = process.argv.slice(4)
if(!names.length)names.push(...(await readdir(root)).filter(n=>/^[a-z][a-z0-9_]*$/.test(n)))
const previews=[]
for(const relative of names){
 const n=relative.split('/').at(-1)
 const entry=join(root,relative,'module.tsx')
 const source=await readFile(entry,'utf8').catch(()=>null)
 if(!source||!usesModuleSdk(source))continue
 const mode=compile(source,(await moduleOptions(join(root,relative))).render)
 previews.push({n,entry,mode})
}
const host='127.0.0.1:'+port
createServer(async(req,res)=>{
 if(req.headers.host!==host){res.writeHead(403).end();return}
 try{
 const url=new URL(req.url,'http://'+host)
 const preview=previews.find(p=>p.n===url.searchParams.get('module'))??previews[0]
 if(!preview){res.writeHead(404).end();return}
 if(url.pathname==='/preview.js'){
 const fixture=await readFile(join(root,"..","..","..","fixtures",preview.n+".json"),"utf8").then(JSON.parse).catch(()=>null);
 const result=await build({bundle:true,write:false,platform:'browser',jsx:'automatic',
   stdin:{resolveDir:root,contents:`
    import React from 'react';import {createRoot} from 'react-dom/client';
    import {Context} from '@caraer/module-sdk';import App from ${JSON.stringify(preview.entry)};
    const root=createRoot(document.getElementById('app'));
    const fixture=${JSON.stringify(fixture)};
    const rows=fixture?.rows??Array.from({length:7},(_,i)=>({object:'quote',uuid:'q'+i,title:'Quote '+(7-i),value:100*(7-i)}));
    function render(){
     const visible=rows.slice(0,Number(document.getElementById('access').value));
     const value={view:fixture?.view,detail:fixture?.detail,viewRecords:fixture?.viewRecords,record:fixture?.record??{object:'company',uuid:'fixture',title:'Example company'},fields:fixture?.fields??{},settings:fixture?.settings??{},propertyOptions:fixture?.propertyOptions??{},
      rows:visible.slice(0,Math.min(100,Number(fixture?.settings?.limit)||5)),aggregate:fixture?.operation==='count'?visible.length:visible.reduce((s,r)=>s+r.value,0),
      navigation:{openRelatedRecords:({field,index=0})=>{
        document.getElementById('action').textContent='Open related records · '+field+' ['+index+']';
      },openCreate:async({object,relation})=>{
        const action=document.getElementById('action');
        action.textContent='Mock created / '+object;
        return {object,uuid:crypto.randomUUID(),linkToCurrent:relation?async()=>{action.textContent='Mock linked / '+object+' / '+relation}:undefined};
      },openRecord:t=>document.getElementById('action').textContent=t.mode+' / '+t.object+' / '+t.recordUuid}};
     if(fixture?.buckets){
       value.buckets=fixture.buckets.slice(0,Number(document.getElementById('access').value));
       value.aggregate=value.buckets.reduce((n,b)=>n+b.count,0);
     }
     root.render(React.createElement(Context.Provider,{value},React.isValidElement(App)?App:React.createElement(App)));
    }
    document.getElementById('access').onchange=render;render();
   `},alias:{'@caraer/module-sdk':fileURLToPath(new URL('./index.mjs',import.meta.url))}})
 res.writeHead(200,{'content-type':'application/javascript'}).end(result.outputFiles[0].text);return
 }
 res.writeHead(200,{'content-type':'text/html;charset=utf-8','cache-control':'no-store'}).end(`<!doctype html><title>Caraer module fixtures</title>
 <style>html body{margin:2rem auto;max-width:48rem;padding:1rem}select{margin:.4rem;padding:.4rem}output{color:var(--color-primary)}</style>
 <h1>Module fixtures</h1>${previews.map(p=>'<a href="?module='+p.n+'">'+p.n+'</a>').join(' · ')}
 <p>${preview.mode.mode} · local fixture adapter</p>
 <label>Viewer access <select id="access"><option value="7">All seven</option><option value="2">Two</option><option value="0">None</option></select></label>
 <label>Viewport <select onchange="document.getElementById('app').style.maxWidth=this.value"><option value="100%">Desktop</option><option value="375px">Mobile</option></select></label>
 <main id="app"></main><output id="action"></output><script src="/preview.js?module=${preview.n}"></script>`)
 }catch(error){res.writeHead(500,{'content-type':'text/plain'}).end(error.message)}
}).listen(Number(port),'127.0.0.1',()=>console.log('http://'+host))
