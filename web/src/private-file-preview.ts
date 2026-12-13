export type PrivatePreviewKind='image'|'audio'|'video'|'document'|null;

/** Only render protected content with native browser viewers that are useful here. */
export function privatePreviewKind(mediaType:string):PrivatePreviewKind{
 const normalized=mediaType.trim().toLowerCase().split(';',1)[0];
 if(normalized.startsWith('image/'))return'image';
 if(normalized.startsWith('audio/'))return'audio';
 if(normalized.startsWith('video/'))return'video';
 if(normalized==='application/pdf'||normalized.startsWith('text/'))return'document';
 return null;
}
