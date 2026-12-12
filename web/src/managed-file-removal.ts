/** Explain the full effect of removing a managed file before confirmation. */
export function managedFileRemovalConfirmation(filename:string):string{
  return `Permanently delete ${filename}? This also deletes its Knowledge record and unlinks it from saved chats.`;
}
