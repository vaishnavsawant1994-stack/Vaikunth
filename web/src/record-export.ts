export type ExportableRecord={id:string;module:string;kind:string;title:string;content:string;tags:string;status:string;due:string};
export type RecordExportFormat='txt'|'md'|'json';

function filenamePart(value:string):string{
  return value.normalize('NFKD').replace(/[^A-Za-z0-9_-]+/g,'-').replace(/^-+|-+$/g,'').slice(0,64)||'record';
}

export function exportRecord(record:ExportableRecord,format:RecordExportFormat):{filename:string;mimeType:string;content:string}{
  const base=`vaikunth-${filenamePart(record.module)}-${filenamePart(record.title)}`;
  if(format==='json')return{filename:`${base}.json`,mimeType:'application/json;charset=utf-8',content:JSON.stringify(record,null,2)+'\n'};
  if(format==='md')return{filename:`${base}.md`,mimeType:'text/markdown;charset=utf-8',content:`# ${record.title}\n\n${record.content}${record.content.endsWith('\n')?'':'\n'}`};
  return{filename:`${base}.txt`,mimeType:'text/plain;charset=utf-8',content:record.content};
}
