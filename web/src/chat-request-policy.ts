import type {Meta} from './chat-workspace';

/** A chat marked local-only, protected, temporary, or auto-routed must never reach a cloud provider. */
export function requiresLocalInference(meta:Pick<Meta,'local_only'|'auto_model'>,temporary:boolean,protectedChat:boolean):boolean{
 return temporary||protectedChat||meta.local_only||meta.auto_model;
}

/** Keep cloud denial and opt-in routing flags identical across primary and split composers. */
export function chatInferencePolicy(meta:Pick<Meta,'local_only'|'auto_model'|'provider_preference'>,temporary:boolean,protectedChat:boolean){
 const localOnly=requiresLocalInference(meta,temporary,protectedChat);
 return{local_only:localOnly,auto_select_local_model:meta.auto_model&&!temporary,provider_preference:localOnly?'local':meta.provider_preference||'default'};
}

export function airContextConflict(meta:Pick<Meta,'local_only'|'auto_model'|'provider_preference'>,temporary:boolean,protectedChat:boolean,includeLocalContext:boolean,hasSourceChats:boolean):boolean{
 if(meta.provider_preference!=='air'||temporary||protectedChat||meta.local_only)return false;
 return meta.auto_model||includeLocalContext||hasSourceChats;
}
