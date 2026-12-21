// React adapter for isolated builds. Native definitions use the host component set.
import React from 'react';
import {Button} from './ui.generated.mjs';
export const Context = React.createContext(null);
export const useCaraer = () => React.useContext(Context);
export function useView(){ return useCaraer().view ?? null; }
export function useViewRecords(){ return useCaraer().viewRecords ?? []; }
export function useRecord(){
  const {detail,record,fields}=useCaraer();
  return detail ?? (record?.uuid ? {object:record.object,uuid:record.uuid,fields} : null);
}
export function ViewSummary(){
  const view=useView();
  if(!view)return null;
  const n=view.filters?.groups?.reduce((sum,g)=>sum+(g.items?.length??0),0)??0;
  return h('span',null,[view.search && 'Search “'+view.search+'”',n && n+' filter'+(n===1?'':'s'),
    !n&&!view.search&&'All records','Page '+view.pagination.page].filter(Boolean).join(' · '));
}
export function RecordSummary(){
  const record=useRecord();
  const {buckets}=useDashboard();
  if(!record)return null;
  const value=Object.values(record.fields)[0];
  return h('span',null,'Current record · '+(buckets.find(b=>b.name===value)?.label??value??'Unassigned'));
}
export function useDashboard(){
  const {buckets,aggregate}=useCaraer();
  return {buckets:buckets??[],aggregate:aggregate??0};
}
const h = React.createElement;
export function CreateRecordButton({children,onClick,disabled}){
  return h(Button,{variant:'secondary',size:'sm',type:'button',disabled,onClick},children);
}
const box = tag => ({children}) => h(tag,null,children);
export const Card=box('section'), Row=box('div'), Text=box('span'), Badge=box('strong');
export function RelatedRecordsButton({field,index=0}){
  const {navigation,fields}=useCaraer();
  const slot=Number(index);
  const count=fields.$content?.[field]?.[slot]?.count;
  if(!navigation.openRelatedRecords||!Number.isSafeInteger(slot)||slot<0||!Number.isSafeInteger(count)||count<=1)return null;
  return h(Button,{variant:'text',size:'sm',type:'button','aria-haspopup':'dialog',
    'aria-label':'Show '+(count-1)+' more linked records',
    onClick:()=>navigation.openRelatedRecords({field,index:slot})},'+'+(count-1));
}
export function Field({name,display}){
  const {fields}=useCaraer();
  const value=fields[name];
  const rich=fields.$content?.[name];
  if((display==='content'||display==='heading')&&Array.isArray(rich)&&rich.some(v=>v?.count>1))
    return rich.map((part,index)=>part==null?null:h(React.Fragment,{key:index},
      index?' ':'',String(part?.label??part),part?.count>1?h(RelatedRecordsButton,{field:name,index}):null));
  if(display==='content'||display==='heading') return [value].flat().filter(v=>v!=null).join(' ');
  if(display==='image') return null; // Hosted modules cannot load arbitrary remote images.
  return String(value??'');
}
export function Metric({label}){return h('p',null,label,' ',useCaraer().aggregate??'—')}
export function RecordLink({object,recordUuid,mode,children}){
  const {navigation,record}=useCaraer();
  return h(Button,{variant:mode==='detail'?'secondary':'text',size:'sm',wrapLabel:true,onClick:()=>navigation.openRecord({
    object:object??record.object,recordUuid:recordUuid??record.uuid,mode
  })},children??record.title);
}
export function RelatedRecords({mode='sidebar',alternate='detail'}){
  return useCaraer().rows.map(r=>h(Row,{key:r.uuid},
    h(RecordLink,{object:r.object,recordUuid:r.uuid,mode},r.title),' ',r.value,
    h(RecordLink,{object:r.object,recordUuid:r.uuid,mode:alternate},alternate)));
}
export function RevenueChart3D({mode='sidebar'}){
  const {rows}=useCaraer();
  const max=Math.max(1,...rows.map(r=>Math.abs(r.value??0)));
  return rows.map(r=>h(RecordLink,{key:r.uuid,object:r.object,recordUuid:r.uuid,mode},
    r.title,h('meter',{min:0,max,value:Math.abs(r.value??0)})));
}
