import { useQuery } from "@tanstack/react-query";
import { useApi } from "../app/api-context";
import type { SettingLabels } from "../format/labels";

/** The plain name of each setting, from the service's method list (the same query the New job form uses).
 *  `pending` is true until that list has arrived or failed, so a caller can wait instead of showing raw keys. */
export function useSettingLabelState(): { labels: SettingLabels; pending: boolean; failed: boolean } {
  const api = useApi();
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  const labels = Object.fromEntries([
    ...(list.data?.defaults ?? []).map((d) => [d.key, d.label] as const),
    ...Object.entries(list.data?.uv_vis_labels ?? {}).map(([k, label]) => [`uv_vis.${k}`, label] as const),
  ]);
  return { labels, pending: list.isPending, failed: list.isError };
}

export function useSettingLabels(): SettingLabels {
  return useSettingLabelState().labels;
}
