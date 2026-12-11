import test from 'node:test';
import assert from 'node:assert/strict';
import {readSplitPanePreferences,writeSplitPanePreferences} from '../src/split-pane-state.ts';

test('split-pane model and context preferences persist independently per conversation',()=>{
  const values=new Map();
  const storage={getItem:key=>values.get(key)??null,setItem:(key,value)=>values.set(key,value)};
  writeSplitPanePreferences(storage,'chat-a',{model:'llama3.2:latest',useContext:true});
  writeSplitPanePreferences(storage,'chat-b',{model:'qwen2.5vl:3b',useContext:false});
  assert.deepEqual(readSplitPanePreferences(storage,'chat-a'),{model:'llama3.2:latest',useContext:true});
  assert.deepEqual(readSplitPanePreferences(storage,'chat-b'),{model:'qwen2.5vl:3b',useContext:false});
  assert.equal(readSplitPanePreferences(storage,'chat-c'),null);
});

test('invalid and unavailable browser storage safely falls back to defaults',()=>{
  assert.equal(readSplitPanePreferences({getItem:()=>'{broken'},'chat-a'),null);
  assert.equal(readSplitPanePreferences({getItem:()=>JSON.stringify({model:'x'.repeat(201),useContext:true})},'chat-a'),null);
  assert.doesNotThrow(()=>writeSplitPanePreferences({setItem(){throw Error('blocked');}},'chat-a',{model:'',useContext:false}));
});
