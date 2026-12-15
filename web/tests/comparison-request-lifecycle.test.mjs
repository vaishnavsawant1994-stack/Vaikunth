import test from 'node:test';
import assert from 'node:assert/strict';
import {isCurrentComparisonRequest} from '../src/comparison-request-lifecycle.ts';

test('comparison response is current only while its controller owns the request slot',()=>{
 const first=new AbortController();
 assert.equal(isCurrentComparisonRequest(first,first),true);
 assert.equal(isCurrentComparisonRequest(null,first),false);
 const replacement=new AbortController();
 assert.equal(isCurrentComparisonRequest(replacement,first),false);
});

test('an aborted comparison cannot publish a late response',()=>{
 const request=new AbortController();
 request.abort();
 assert.equal(isCurrentComparisonRequest(request,request),false);
});
