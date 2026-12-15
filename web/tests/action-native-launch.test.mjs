import test from 'node:test';
import assert from 'node:assert/strict';
import {canResumeNativeApplicationFromHistory,canRetryNativeApplicationClaim,isNativeApplicationReceipt,nativeApplicationStatusLabel} from '../src/action-native-launch.ts';

test('native app launch controls are limited to approved Notepad receipt states',()=>{
  const pending={action:'application.open',native_launch:{app_id:'notepad',status:'pending'}};
  assert.equal(isNativeApplicationReceipt(pending),true);
  assert.equal(canRetryNativeApplicationClaim(pending),true);
  assert.equal(canResumeNativeApplicationFromHistory('application.open','pending'),true);
  assert.match(nativeApplicationStatusLabel(pending),/waiting for the native Windows launch/);
  assert.equal(canResumeNativeApplicationFromHistory('task.create','pending'),false);
  for(const status of ['launched','failed','interrupted','undone']){
    assert.equal(canResumeNativeApplicationFromHistory('application.open',status),false);
    assert.equal(canRetryNativeApplicationClaim({action:'application.open',native_launch:{app_id:'notepad',status}}),false);
  }
  assert.match(nativeApplicationStatusLabel({action:'application.open',native_launch:{app_id:'notepad',status:'launching'}}),/will not start a duplicate/);
  assert.match(nativeApplicationStatusLabel({action:'application.open',native_launch:{app_id:'notepad',status:'interrupted'}}),/cannot launch automatically/);
});
