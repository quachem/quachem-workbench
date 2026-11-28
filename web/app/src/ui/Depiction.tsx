// A 2D drawing of a structure, drawn by the service with RDKit. The service answers an SVG; it is
// shown through an <img> element from a blob: URL, so no script in it runs (the page policy allows
// img-src blob:, docs/decisions.md). The URL is revoked when the structure changes and when the
// component goes away.
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { DepictIn } from "../api/types";
import { useApi } from "../app/api-context";
import { useAppearance } from "../app/appearance";

export interface DepictionSource {
  format: DepictIn["format"];
  text: string;
}

export function Depiction({ source, label, size = 240 }: { source: DepictionSource; label: string; size?: number }) {
  const api = useApi();
  const { resolved } = useAppearance();
  const drawing = useQuery({
    queryKey: ["depiction", source.format, source.text, resolved],
    queryFn: ({ signal }) => api.depict({ format: source.format, text: source.text, theme: resolved }, signal),
    // The previous drawing stays until the new one arrives, so the form does not jump.
    staleTime: Infinity, retry: false, placeholderData: keepPreviousData });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!drawing.data) { setUrl(null); return; }
    const made = URL.createObjectURL(drawing.data);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [drawing.data]);
  if (url === null) return null;
  return <img src={url} alt={label} width={size} height={size} style={{ width: size, height: size }}
    className="my-1 rounded-md border border-border bg-surface" />;
}
