// Base64 text for the files of a script job. POST /submissions takes the script and its input files in
// script_files, each as base64 text keyed by its file name (api/models.py, SubmissionIn).

/** The bytes as base64 text, built a slice at a time so that a large file does not overflow the call stack. */
export function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  const SLICE = 0x8000;
  for (let i = 0; i < bytes.length; i += SLICE) {
    binary += String.fromCharCode(...bytes.subarray(i, i + SLICE));
  }
  return btoa(binary);
}

/** Text as UTF-8, then as base64 text, as the service decodes a script. */
export function textToBase64(text: string): string {
  return bytesToBase64(new TextEncoder().encode(text));
}

/** The size of text in UTF-8 bytes, which is how the service measures a script against its limit. */
export function utf8Length(text: string): number {
  return new TextEncoder().encode(text).length;
}

/** A file the researcher chose, read as bytes: its size and its base64 text. */
export async function readFileBase64(file: Blob): Promise<{ bytes: number; base64: string }> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  return { bytes: bytes.length, base64: bytesToBase64(bytes) };
}
