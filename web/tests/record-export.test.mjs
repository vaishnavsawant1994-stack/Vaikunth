import test from 'node:test';
import assert from 'node:assert/strict';
import {exportRecord} from '../src/record-export.ts';

const sample={id:'id-1',module:'knowledge',kind:'document',title:'Release notes / QA',content:'Line one\nLine two',tags:'qa',status:'active',due:''};

test('record export creates plain text with a safe filename',()=>{
  const file=exportRecord(sample,'txt');
  assert.equal(file.filename,'vaikunth-knowledge-Release-notes-QA.txt');
  assert.equal(file.mimeType,'text/plain;charset=utf-8');
  assert.equal(file.content,sample.content);
});

test('Markdown export preserves title and document text',()=>{
  const file=exportRecord(sample,'md');
  assert.equal(file.filename,'vaikunth-knowledge-Release-notes-QA.md');
  assert.match(file.content,/^# Release notes \/ QA\n\nLine one\nLine two\n$/);
});

test('JSON export preserves the canonical record fields',()=>{
  const file=exportRecord(sample,'json');
  assert.equal(file.filename,'vaikunth-knowledge-Release-notes-QA.json');
  assert.equal(file.mimeType,'application/json;charset=utf-8');
  assert.deepEqual(JSON.parse(file.content),sample);
});
