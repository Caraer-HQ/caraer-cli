import ts from 'typescript';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {join,resolve} from 'node:path';
import {build} from 'esbuild';

const registry=JSON.parse(await readFile(new URL('./registry.json',import.meta.url),'utf8'));
const sdk='@caraer/module-sdk';
const components=registry.packages[sdk].components;
const allowed={RelatedRecordsButton:['field','index'],Row:['layout'],RecordLink:['mode','display'],RelatedRecords:['mode','alternate'],RevenueChart3D:['mode'],Metric:['label'],Field:['name','display']};
function unsupported(message){throw new Error(message)}
// Both renderers share an entry. Existing Astro helpers must not opt into the SDK by name.
export function usesModuleSdk(source) {
  const file = ts.createSourceFile('preview.tsx',source,ts.ScriptTarget.Latest,false,ts.ScriptKind.TSX);
  return file.statements.some(s=>ts.isImportDeclaration(s) && !s.importClause?.isTypeOnly &&
    ts.isStringLiteral(s.moduleSpecifier) && s.moduleSpecifier.text===sdk);
}
export async function moduleOptions(dir) {
  try {return JSON.parse(await readFile(join(dir,'module.json'),'utf8'));}
  catch(e) {if(e.code==='ENOENT')return {};throw e;}
}
// The static subset is parsed, never imported or evaluated by the publisher.
export function compile(source,mode='auto'){
  if(!['auto','native','iframe'].includes(mode)) throw Error('Invalid rendering mode');
  if(source.length>131072) throw Error('Module source exceeds 128 KiB');
  const ast=ts.createSourceFile('module.tsx',source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
  if(ast.parseDiagnostics.length) throw Error('Invalid module TSX');
  const imports=ast.statements.filter(ts.isImportDeclaration).map(s=>s.moduleSpecifier.text).filter(x=>x!==sdk);
  const names=new Set();
  let count=0;
  function node(x,depth=0){
    if(depth>20 || ++count>256) throw Error('Layout exceeds runtime limits');
    if(ts.isJsxText(x))return x.text.trim();
    const el=ts.isJsxElement(x)?x.openingElement:ts.isJsxSelfClosingElement(x)?x:null;
    if(!el) unsupported('Dynamic JSX expression');
    const type=el.tagName.getText(ast);
    if(!names.has(type)) unsupported('Unregistered component '+type);
    const props={};
    for(const attr of el.attributes.properties){
      if(!ts.isJsxAttribute(attr)||!attr.initializer||!ts.isStringLiteral(attr.initializer)) unsupported('Dynamic component property');
      const key=attr.name.getText(ast),value=attr.initializer.text;
      if(!allowed[type]?.includes(key)) unsupported('Unsupported '+type+' property '+key);
      if(['mode','alternate'].includes(key)&&!['sidebar','detail'].includes(value)) throw Error('Invalid record navigation');
      if(key==='layout' && !['identity','stack','line'].includes(value)) throw Error('Invalid row layout');
      if(key==='display' && !(type==='RecordLink' ? ['menu'] : ['image','heading','status','content','email']).includes(value))
        throw Error('Invalid field display');
      props[key]=value;
    }
    if(type==='RelatedRecordsButton' && (!props.field?.trim() ||
        (props.index!==undefined && (!/^(0|[1-9][0-9]*)$/.test(props.index) || !Number.isSafeInteger(Number(props.index))))))
      throw Error('Invalid related record field or index');
    return {type,props,children:ts.isJsxElement(x)?x.children.map(c=>node(c,depth+1)).filter(Boolean):[]};
  }
  try {
    if(mode==='iframe')unsupported('Developer selected iframe');
    let layout;
    for(const s of ast.statements){
      if(ts.isImportDeclaration(s)){
        if(s.importClause?.isTypeOnly)continue;
        const imports=s.importClause?.namedBindings;
        if(s.moduleSpecifier.text!==sdk||!imports||!ts.isNamedImports(imports)||s.importClause.name)
          unsupported('Non-native import '+s.moduleSpecifier.text);
        for(const spec of imports.elements){
          if(spec.propertyName||!components.includes(spec.name.text))unsupported('Unsupported SDK import '+spec.name.text);
          names.add(spec.name.text);
        }
      }else if(ts.isExportAssignment(s)&&!s.isExportEquals&&!layout){
        let x=s.expression;
        while(ts.isParenthesizedExpression(x))x=x.expression;
        layout=node(x);
      }else unsupported('Custom module logic');
    }
    if(!layout)throw Error('Missing default export');
    return {mode:'native',runtime:registry.runtime,layout};
  }catch(err){
    if(mode==='native'||/Invalid |exceeds|Missing /.test(err.message))throw err;
    return {mode:'iframe',runtime:registry.runtime,reason:err.message,imports};
  }
}

export async function packageModule(dir,kind){
  if(!['preview','dashboard'].includes(kind))throw Error('SDK entries require preview or dashboard kind');
  const manifest=await moduleOptions(dir);
  const source=await readFile(join(dir,'module.tsx'),'utf8');
  const definition=compile(source,manifest.render);
  if(manifest.viewRecords!==undefined){
    if(kind!=="dashboard"||typeof manifest.viewRecords!=="boolean") throw Error("Invalid dashboard viewRecords option");
    if(manifest.viewRecords) definition.viewRecords=true;
  }
  if(manifest.factor!==undefined){
    const f=manifest.factor;
    if(definition.mode!=="native"||!f||!/^module-[a-z0-9-]{1,50}$/.test(f.function)
        ||![f.from,f.to].every(key=>typeof key==="string"&&/^[a-z][a-z0-9_]{0,63}$/.test(key)))
      throw Error("Invalid factor operation");
    definition.factor={function:f.function,from:f.from,to:f.to};
  }
  let body=JSON.stringify(definition);
  if(definition.mode==='iframe'){
    const result=await build({stdin:{contents:`
      import React from 'react'; import {createRoot} from 'react-dom/client';
      import {Context} from '@caraer/module-sdk'; import App from './module.tsx';
      const root=createRoot(document.getElementById('app'));
      addEventListener('message', e=>{
        if(e.source!==parent||e.data?.type!=='caraer.context')return;
        const navigation={openRecord:target=>parent.postMessage({type:'caraer.openRecord',target},'*')};
        if(e.data.canOpenRelatedRecords) navigation.openRelatedRecords=({field,index=0})=>{
          if(typeof field!=='string'||!field||!Number.isSafeInteger(index)||index<0)return;
          parent.postMessage({type:'caraer.openRelatedRecords',field,index},'*');
        };
        if(e.data.canCreate) navigation.openCreate=({object,relation})=>new Promise((resolve,reject)=>{
          const {port1:port,port2}=new MessageChannel();
          port.onmessage=({data})=>{
            if(data.cancelled){port.close();resolve(null);return;}
            if(data.error||!data.uuid||data.object!==object){port.close();reject(Error("Creation unavailable"));return;}
            const record={object,uuid:data.uuid};
            if(data.linkable){
              let used=false;
              const expiry=setTimeout(()=>{used=true;port.close()},60000);
              record.linkToCurrent=()=>new Promise((done,fail)=>{
                if(used){fail(Error("Link unavailable"));return;}
                used=true;
                clearTimeout(expiry);
                const timeout=setTimeout(()=>{port.close();fail(Error("Link status unknown"));},30000);
                port.onmessage=({data})=>{
                  clearTimeout(timeout);port.close();
                  if(data.linked)done();else fail(Error("Link unavailable"));
                };
                port.postMessage("link");
              });
            }else port.close();
            resolve(record);
          };
          parent.postMessage({type:'caraer.openCreate',object,relation},'*',[port2]);
        });
        const value={...e.data.context,navigation};
        root.render(React.createElement(Context.Provider,{value},React.isValidElement(App)?App:React.createElement(App)));
      });
      parent.postMessage({type:'caraer.ready'},'*');
    `,resolveDir:dir},jsx:'automatic',platform:'browser',format:'iife',bundle:true,minify:true,write:false,
      alias:{[sdk]:fileURLToPath(new URL('./index.mjs',import.meta.url))},
      nodePaths:[fileURLToPath(new URL('../../node_modules',import.meta.url))],
      define:{'process.env.NODE_ENV':'"production"'}});
    if(result.outputFiles.length!==1)throw Error('Expected one browser bundle');
    body=result.outputFiles[0].text;
  }
  const path='index.react.js';
  if(Buffer.byteLength(body)>2097152)throw Error('Module artifact exceeds 2 MiB');
  await writeFile(join(dir,path),body);
  return {runtimeVersion:registry.runtime,kind,definition,entry:{path,
    sha256:createHash('sha256').update(body).digest('hex'),
    integrity:'sha384-'+createHash('sha384').update(body).digest('base64')},styles:[]};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const dir=resolve(process.argv[2]);
  const source=await readFile(join(dir,'module.tsx'),'utf8');
  console.log(JSON.stringify(usesModuleSdk(source) ? compile(source,(await moduleOptions(dir)).render) : null));
}
