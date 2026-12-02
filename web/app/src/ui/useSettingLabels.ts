import { useQuery } from "@tanstack/react-query";
import { useApi } from "../app/api-context";
import type { SettingLabels } from "../format/labels";

/** The plain name of each setting, from the service's method list (the same query the New job form uses). */
export function useSettingLabels(): SettingLabels {
  const api = useApi();
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  return Object.fromEntries([
    ...(list.data?.defaults ?? []).map((d) => [d.key, d.label] as const),
    ...Object.entries(list.data?.uv_vis_labels ?? {}).map(([k, label]) => [`uv_vis.${k}`, label] as const),
  ]);
}
