export type VisionTransientState<TFile,TResult>={file:TFile|null;result:TResult|null;resultQuestion:string;consent:boolean};

/** Drop file, processed preview/result, question, and one-shot cloud consent together. */
export function clearVisionTransientState<TFile,TResult>(state:VisionTransientState<TFile,TResult>):VisionTransientState<TFile,TResult>{
 return {...state,file:null,result:null,resultQuestion:'',consent:false};
}
