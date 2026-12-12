/** Guards asynchronous split-pane history pages against duplicate and stale requests. */
export class SplitHistoryGate {
  private activeToken: number | null = null;
  private nextToken = 0;

  switchConversation(): void {
    this.activeToken = null;
  }

  begin(): number | null {
    if (this.activeToken !== null) return null;
    const token = ++this.nextToken;
    this.activeToken = token;
    return token;
  }

  isCurrent(token: number): boolean {
    return token === this.activeToken;
  }

  finish(token: number): boolean {
    if (!this.isCurrent(token)) return false;
    this.activeToken = null;
    return true;
  }
}

/** A split pane must not combine pages from different conversation revisions. */
export function isSplitHistoryRevisionCurrent(expected: string, received: string): boolean {
  return !!expected && expected === received;
}
