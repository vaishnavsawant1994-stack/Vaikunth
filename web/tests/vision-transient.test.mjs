import test from 'node:test';
import assert from 'node:assert/strict';
import {clearVisionTransientState} from '../src/vision-transient.ts';

test('stopping a Vision session drops the source file, processed result, question, and one-shot consent',()=>{
 const file={name:'synthetic.png'};
 const result={reply:'Synthetic OCR result',preview:'data:image/jpeg;base64,synthetic'};
 const cleared=clearVisionTransientState({file,result,resultQuestion:'Read this synthetic image',consent:true});
 assert.deepEqual(cleared,{file:null,result:null,resultQuestion:'',consent:false});
 assert.notEqual(cleared,file);
});

test('Vision cleanup returns an empty state even when no visual input was selected',()=>{
 assert.deepEqual(clearVisionTransientState({file:null,result:null,resultQuestion:'',consent:false}),{file:null,result:null,resultQuestion:'',consent:false});
});
