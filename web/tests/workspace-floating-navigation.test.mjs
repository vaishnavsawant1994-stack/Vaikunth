import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const main=readFileSync(new URL('../src/main.tsx',import.meta.url),'utf8');
const css=readFileSync(new URL('../src/styles.css',import.meta.url),'utf8');

test('dashboard navigation keeps eligible floating split views in the existing keyed component tree',()=>{
  assert.ok(main.includes("(page!=='chat'?\x22 workspace-floating-only\x22:\x22\x22)"));
  assert.ok(main.includes("hidden={page!=='chat'&&(compact||!splitChatIds.some(id=>!!floatingSplitPanes[id]))}"));
  assert.ok(main.includes('splitChatIds.map((paneId,index)=><div key={paneId} className="workspace-split-item" data-workspace-panel-id={`split-${paneId}`} data-dock-preview={workspaceDropPreview?.panelId===`split-${paneId}`?workspaceDropPreview.direction:undefined}'));
  assert.ok(main.includes('function workspacePanelDragOver(event:ReactDragEvent<HTMLElement>,targetPanelId:string)'));
  assert.ok(main.includes('function workspacePanelDrop(event:ReactDragEvent<HTMLElement>,targetPanelId:string)'));
  assert.ok(main.includes("if(event.key==='Escape'&&workspaceDraggedPanelId){event.preventDefault();workspacePanelDragEnd();setSavedNotice('Dock cancelled. The panel stayed in its original place.');}"));
  assert.ok(main.includes("function workspacePanelDragEnd(){setWorkspaceDraggedPanelId('');setWorkspaceDropPreview(null);}"));
  assert.ok(main.includes('draggable aria-label={"Drag "+panel.kind+" panel to dock beside another panel"}'));
  assert.ok(main.includes('function workspacePanelPointerDown(event:ReactPointerEvent<HTMLButtonElement>,panelId:string)'));
  assert.ok(main.includes("if((event.pointerType!=='touch'&&event.pointerType!=='pen')||event.button!==0)return;"));
  assert.ok(main.includes("const target= document.elementFromPoint(event.clientX,event.clientY)?.closest<HTMLElement>('[data-workspace-panel-id]')"));
  assert.ok(main.includes('function workspacePanelPointerCancel(event:ReactPointerEvent<HTMLButtonElement>)'));
  assert.ok(css.includes('.workspace-module-panel[data-dock-preview="left"]::after'));
  assert.ok(css.includes('.workspace-module-panel[data-dock-preview="bottom"]::after'));
  assert.ok(main.includes("focusMode={page==='chat'&&splitFocus}"));
  assert.ok(css.includes('.chat-workspace-layout.workspace-floating-only:not([hidden]){display:contents!important}'));
  assert.ok(css.includes('.chat-workspace-layout.workspace-floating-only[hidden]{display:none!important}'));
  assert.ok(css.includes('.workspace-floating-only>.workspace-split-item>.split-chat-pane:not(.floating){display:none!important}'));
});

test('dashboard floating dock returns to Chat without bypassing navigation guards',()=>{
  assert.ok(main.includes("if(page==='chat')return true;"));
  assert.ok(main.includes("if(navigationBlocked){setSavedNotice('Finish the active capture or save before returning to Chat.');return false;}"));
  assert.ok(main.includes("navigate('chat');return true;"));
  assert.ok(main.includes('function dockSplitPane(id:string){if(!showChatForFloatingAction())return false;'));
  assert.ok(main.includes('if(!dockSplitPane(id))return;setWorkspaceLayoutOverride(null);setWorkspacePanelOrder(order);'));
  assert.ok(main.includes('function dockWorkspacePanelBeside(id:string,targetPanelId:string,direction:DockDirection)'));
  assert.ok(main.includes('setWorkspaceLayoutOverride(null);setWorkspacePanelOrder(order);setWorkspaceArrangement(dockArrangement(direction));'));
  assert.ok(main.includes('<WorkspacePanelDockControls panelId={panel.id}'));
});

test('floating pane transfer keeps its recovery copy until the destination is prepared',()=>{
  const start=main.indexOf('async function moveFloatingPaneToTab(');
  const end=main.indexOf('\n  function swapSplitPane(',start);
  assert.ok(start>=0&&end>start,'transfer handler exists');
  const transfer=main.slice(start,end);
  const promote=transfer.indexOf("'/drafts/'+encodeURIComponent(conversationId),'PUT'");
  const destination=transfer.indexOf('replaceTabs(orderWorkspaceTabs([...tabsRef.current,tab]');
  const cleanup=transfer.indexOf("'/drafts/'+encodeURIComponent(state.recoveryId),'DELETE'");
  const sourceClose=transfer.indexOf('closeSplitPane(index)');
  assert.ok(promote>=0&&destination>promote&&cleanup>destination&&sourceClose>cleanup,
    'promote recovery, prepare destination, remove split recovery, then close source');
  assert.ok(transfer.includes('The destination is ready, but split draft cleanup failed. The floating pane remains open with its recovery copy.'));
});


test('module panels expose keyboard-accessible directional docking controls',()=>{
  const controls=readFileSync(new URL('../src/workspace-panel-dock-controls.tsx',import.meta.url),'utf8');
  for(const direction of ['left','right','top','bottom'])assert.ok(controls.includes(`<option value=\"${direction}\">`));
  assert.ok(controls.includes('aria-label={`Dock ${label} beside`}'));
  assert.ok(controls.includes('aria-label={`Dock ${label} position`}'));
  assert.ok(controls.includes('onClick={()=>onDock(panelId,targetId,direction)}'));
});
