export type NativeLaunchState = 'pending' | 'launching' | 'launched' | 'failed' | 'interrupted';
export type NativeLaunchReceipt = { action:string; native_launch?:{app_id:string;status:NativeLaunchState;process_id?:number} };

function applicationName(appId:string|undefined):string {
  switch (appId) {
    case 'calculator': return 'Calculator';
    case 'notepad': return 'Notepad';
    default: return 'Built-in application';
  }
}

export function isNativeApplicationReceipt(receipt:NativeLaunchReceipt):boolean {
  return receipt.action === 'application.open';
}

export function canRetryNativeApplicationClaim(receipt:NativeLaunchReceipt):boolean {
  return isNativeApplicationReceipt(receipt) &&
    (receipt.native_launch?.status === 'pending' || receipt.native_launch?.status === 'launching');
}

export function canResumeNativeApplicationFromHistory(action:string,status:string):boolean {
  return action === 'application.open' && (status === 'pending' || status === 'launching');
}

export function nativeApplicationStatusLabel(receipt:NativeLaunchReceipt):string {
  if (!isNativeApplicationReceipt(receipt)) return '';
  const name=applicationName(receipt.native_launch?.app_id);
  switch (receipt.native_launch?.status) {
    case 'pending': return 'Approved; waiting for the native Windows launch.';
    case 'launching': return 'Launch was claimed. Checking its saved result will not start a duplicate.';
    case 'launched': return `${name} launched (process ${receipt.native_launch.process_id ?? 'unknown'}).`;
    case 'failed': return `${name} could not be launched. This receipt will not launch it again.`;
    case 'interrupted': return 'This approval was interrupted or restored and cannot launch automatically. Approve a new action to try again.';
    default: return 'Native launch status is unavailable.';
  }
}
