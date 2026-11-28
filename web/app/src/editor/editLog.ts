// What the interface reads from a 3D editor log itself: how many commands it holds, and the line
// that says so under the structure.

/** The number of commands in an editor log: its lines that are not comments. */
export function logCommands(log: string): number {
  return log.split(/\r?\n/).filter((line) => line.trim() !== "" && !line.trim().startsWith("#")).length;
}

/** The line under a structure that came from the editor, for example "Edited in the 3D editor (12 commands)." */
export function editedOrigin(log: string): string {
  const n = logCommands(log);
  return n === 0 ? "Opened in the 3D editor, with no edits." : `Edited in the 3D editor (${n} command${n === 1 ? "" : "s"}).`;
}
