// The "Download for a paper (ZIP)" button of a job's Export tab and a job set's Export section. The
// service builds the ZIP and answers with a single-use link, which the browser follows.
import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { PaperLinkOut } from "../api/types";
import { ErrorNote } from "./Badges";
import { downloadUrl } from "./download";

export function PaperDownload({ fetchLink, children }: { fetchLink: () => Promise<PaperLinkOut>; children: string }) {
  const paper = useMutation({ mutationFn: fetchLink, onSuccess: (link) => downloadUrl(link.filename, link.url) });
  return (
    <>
      <Button type="button" onClick={() => paper.mutate()} disabled={paper.isPending}><Download />{children}</Button>
      <ErrorNote error={paper.error} />
    </>
  );
}
