export type PrivatePreviewKind='image'|'audio'|'video'|'document'|null;

/** Ignore protected attachment results once their owning chat is no longer active. */
export function isActivePrivateChat(chatId:string,activeChatId:string|undefined):boolean{
 return activeChatId===chatId;
}

/** Never display a protected file result after its chat changes or request is cancelled. */
export function isActivePrivateFileRequest(chatId:string,activeChatId:string|undefined,signal:AbortSignal):boolean{
 return !signal.aborted&&isActivePrivateChat(chatId,activeChatId);
}

/** Only render protected content with native browser viewers that are useful here. */
export function privatePreviewKind(mediaType:string):PrivatePreviewKind{
 const normalized=mediaType.trim().toLowerCase().split(';',1)[0];
 if(normalized.startsWith('image/'))return'image';
 if(normalized.startsWith('audio/'))return'audio';
 if(normalized.startsWith('video/'))return'video';
 if(normalized==='application/pdf'||normalized.startsWith('text/'))return'document';
 return null;
}

/** File types accepted by local transcription in a protected Chat. */
export function privateTranscriptionSupported(mediaType:string):boolean{
 const normalized=mediaType.trim().toLowerCase().split(';',1)[0];
 return ['audio/wav','audio/x-wav','audio/mpeg','audio/ogg','audio/webm','audio/mp4','video/mp4'].includes(normalized);
}

/** Image and PDF types supported by the local Vision/OCR preprocessing path. */
export function privateOcrSupported(mediaType:string):boolean{
 return ['image/png','image/jpeg','image/webp','image/gif','application/pdf'].includes(mediaType.trim().toLowerCase().split(';',1)[0]);
}

/** Keep protected PDF OCR requests within the Vision endpoint's bounded page range. */
export function privatePdfPageValid(page:number):boolean{
 return Number.isInteger(page)&&page>=1&&page<=1000;
}
