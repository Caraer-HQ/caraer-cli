import type {ReactNode, FC} from "react";
export type Mode = "detail" | "sidebar";
export type Target = {object: string; recordUuid: string; mode: Mode};
export type RowData = {uuid:string; object:string; title:string; value?:number};
export type PropertyOption = {name:string;label?:string|null;color?:string|null;icon?:string|null};
/** Zero-based position in a bound record-content field, including text items. */
export type RelatedRecordsOptions = {field:string; index?:number};
export type CreateOptions = {object:string;relation?:string};
export type CreatedRecord = {object:string;uuid:string;linkToCurrent?:()=>Promise<void>};
export type ViewRecord = { object:string; uuid:string; fields:Record<string,unknown> };
export type ModuleView = {
  id?:string|null; object:string; search:string;
  filters:{groups?:Array<{items?:Array<{property?:string;object?:string;relation?:string;operator?:string;value?:unknown}>}>};
  sort:Array<{property:string; direction:string; object?:string|null; relation?:string|null}>;
  columns:string[]; pagination:{page:number;limit:number};
};
export function useView(): ModuleView | null;
export function useRecord(): ViewRecord | null;
/** Page restricted to the configured property. Requires viewRecords in module.json. */
export function useViewRecords(): ViewRecord[];
export const ViewSummary:FC, RecordSummary:FC;
export type Context = {
  view?:ModuleView;
  detail?:ViewRecord;
  viewRecords?:ViewRecord[];
  /** Ordered options keyed by the bound property name, limited to readable bindings. */
  propertyOptions?:Record<string,PropertyOption[]>;
  record:RowData;
  settings:Record<string,unknown>;
  fields:Record<string,unknown>;
  rows:RowData[];
  aggregate:number|null;
  navigation:{
    openRecord(target:Target):void;
    /** Open the host's searchable list for a related record item. Requires a user gesture. */
    openRelatedRecords?:(options:RelatedRecordsOptions)=>void;
    /** Present when the preview host supports interactive creation. Cancel resolves to null. */
    openCreate?:(options:CreateOptions)=>Promise<CreatedRecord|null>;
  };
};
export function useCaraer():Context;
export type DashboardBucket = PropertyOption & {label:string;count:number};
/** Aggregated, permission-scoped data. Independent of view pagination. */
export function useDashboard():{buckets:DashboardBucket[];aggregate:number};
export const CreateRecordButton: FC<{children:ReactNode;disabled?:boolean;onClick:()=>void}>;
type Content = {children?:ReactNode};
export const Card:FC<Content>, Row:FC<Content & {layout?:'identity'|'line'|'stack'}>, Text:FC<Content>, Badge:FC<Content>;
export const Field:FC<{name:string;display?:'image'|'heading'|'status'|'content'|'email'}>;
export const Metric:FC<{label:string}>;
/** Render the +N action for a related record item with additional links. */
export const RelatedRecordsButton:FC<{field:string;index?:string|number}>;
export const RelatedRecords:FC<{mode?:Mode; alternate?:Mode}>;
export const RevenueChart3D:FC<{mode?:Mode}>;
export const RecordLink:FC<Content & {mode:Mode;display?:'menu';object?:string;recordUuid?:string}>;
