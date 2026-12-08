import test from 'node:test';
import assert from 'node:assert/strict';
import {inheritedFolderModel} from '../src/folder-model.ts';

test('folder model preference uses the closest configured ancestor',()=>{
 const folders=[
  {id:'root',parent:'',preferred_model:' llama3.2:latest '},
  {id:'child',parent:'root',preferred_model:''},
  {id:'leaf',parent:'child',preferred_model:'qwen2.5vl:3b'},
 ];
 assert.equal(inheritedFolderModel(folders,'child'),'llama3.2:latest');
 assert.equal(inheritedFolderModel(folders,'leaf'),'qwen2.5vl:3b');
});

test('folder model preference safely falls back when unset or cyclic',()=>{
 assert.equal(inheritedFolderModel([{id:'empty',parent:'',preferred_model:''}],'empty'),'');
 assert.equal(inheritedFolderModel([
  {id:'a',parent:'b',preferred_model:''},
  {id:'b',parent:'a',preferred_model:''},
 ],'a'),'');
});
