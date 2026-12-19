import test from 'node:test';
import assert from 'node:assert/strict';
import {filterWorkspaceCommands,resolveWorkspaceShortcut} from '../src/workspace-command-state.ts';

const command=(id,title,description='',disabled=false)=>({id,title,description,disabled,run(){}});

test('palette search matches every term across title and keywords and excludes unavailable actions',()=>{
 const commands=[{...command('new','New Chat','Open a fresh conversation'),keywords:['tab']},command('search','Search Chats','Find messages'),{...command('disabled','Detach window','Native only',true)}];
 assert.deepEqual(filterWorkspaceCommands(commands,'new tab').map(item=>item.id),['new']);
 assert.deepEqual(filterWorkspaceCommands(commands,'native'),[]);
 assert.deepEqual(filterWorkspaceCommands(commands,'').map(item=>item.id),['new','search']);
});

test('global shortcuts avoid stealing new-chat keystrokes from text entry',()=>{
 assert.equal(resolveWorkspaceShortcut({key:'p',ctrlKey:true,shiftKey:true},true),'palette');
 assert.equal(resolveWorkspaceShortcut({key:'n',ctrlKey:true},true),null);
 assert.equal(resolveWorkspaceShortcut({key:'n',metaKey:true},false),'new-chat');
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true},false),'next-tab');
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true,shiftKey:true},false),'previous-tab');
 assert.equal(resolveWorkspaceShortcut({key:'n',ctrlKey:true,altKey:true},false),null);
 assert.equal(resolveWorkspaceShortcut({key:'f',ctrlKey:true,altKey:true,shiftKey:true},false),'toggle-focus-mode');
 assert.equal(resolveWorkspaceShortcut({key:'f',ctrlKey:true,altKey:true,shiftKey:true},true),null);
 assert.equal(resolveWorkspaceShortcut({key:'f',ctrlKey:true,altKey:true},false),null);
});

test('Ctrl+Tab workspace navigation does not steal tab input from editable controls',()=>{
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true},true),null);
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true,shiftKey:true},true),null);
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true},false),'next-tab');
 assert.equal(resolveWorkspaceShortcut({key:'Tab',ctrlKey:true,shiftKey:true},false),'previous-tab');
});

test('command palette exposes the grid arrangement for live workspace panels',()=>{
 const commands=['balanced','primary-stack','columns','rows','grid'].map(arrangement=>command('layout-'+arrangement,'Change layout: '+arrangement,'Arrange the currently visible workspace panels'));
 assert.deepEqual(filterWorkspaceCommands(commands,'grid').map(item=>item.id),['layout-grid']);
});
