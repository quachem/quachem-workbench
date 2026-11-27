/** Offer `text` to the browser as a file download. */
export function downloadText(filename: string, text: string, type = "text/plain"): void {
  downloadBlob(filename, new Blob([text], { type: `${type};charset=utf-8` }));
}

/**
 * Download a file by following a link: the browser fetches it itself and writes it to disk as it
 * arrives, so a file of any size is never held in memory here. For the service's single-use archive
 * links, which carry their own token.
 */
export function downloadUrl(filename: string, url: string): void {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  a.click();
}

/** Offer a file the service sent, such as a project archive, as a download. */
export function downloadBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  // Safari and older Firefox cancel the download if the URL is revoked at once.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
