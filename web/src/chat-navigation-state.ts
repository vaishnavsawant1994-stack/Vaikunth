/** Speech playback is cancellable and must not lock the workspace UI. */
export function isChatNavigationBlocked(state:{saving:boolean;recording:boolean;captureBusy:boolean}):boolean{
  return state.saving||state.recording||state.captureBusy;
}
