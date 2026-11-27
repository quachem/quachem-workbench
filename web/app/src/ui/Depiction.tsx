// A 2D drawing of a structure, drawn by the service with RDKit. The service answers an SVG; it is
// shown through an <img> element from a blob: URL, so no script in it runs (the page policy allows
// img-src blob:, docs/decisions.md). The URL is revoked when the structure changes and when the
// component goes away.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { DepictIn } from "../api/types";
import { useApi } from "../app/api-context";
import { useAppearance } from "../app/appearance";

export interface DepictionSource {
  format: DepictIn["format"];
  text: string;
}

export function Depiction({ source, label }: { source: DepictionSource; label: string }) {
  const api = useApi();
  const { resolved } = useAppearance();
  const drawing = useQuery({
    queryKey: ["depiction", source.format, source.text, resolved],
    queryFn: () => api.depict({ format: source.format, text: source.text, theme: resolved }),
    staleTime: Infinity, retry: false });
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!drawing.data) { setUrl(null); return; }
    const made = URL.createObjectURL(drawing.data);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [drawing.data]);
  if (url === null) return null;
  return <img src={url} alt={label} width={240} height={240} className="my-1 size-[240px] rounded-md border border-border bg-surface" />;
}
