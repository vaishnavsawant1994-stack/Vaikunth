import assert from 'node:assert/strict';
import {test} from 'node:test';
import {isActiveVisionPreview} from '../src/vision-preview.ts';

test('preview playback failure applies only to the stream that is still active',()=>{
 const failed={id:'old'},current={id:'new'};
 assert.equal(isActiveVisionPreview(failed,current),false);
 assert.equal(isActiveVisionPreview(failed,null),false);
 assert.equal(isActiveVisionPreview(current,current),true);
});
