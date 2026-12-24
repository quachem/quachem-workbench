// File sizes in words. A kibibyte is 1024 bytes and a mebibyte 1024 kibibytes, the units of the
// service's limits for script jobs (256 KiB for a script, 10 MiB for its input files).

export function fileSize(bytes: number): string {
  if (bytes < 1024) return bytes === 1 ? "1 byte" : `${bytes} bytes`;
  if (bytes < 1024 * 1024) return `${trim(bytes / 1024)} KiB`;
  return `${trim(bytes / (1024 * 1024))} MiB`;
}

/** One decimal below 10, whole numbers above, and no trailing ".0". */
function trim(value: number): string {
  const text = value < 10 ? value.toFixed(1) : value.toFixed(0);
  return text.replace(/\.0$/, "");
}
