import { useQuery } from "@tanstack/react-query";
import { useApi } from "../app/api-context";
import { settingLabels, type SettingLabels } from "../format/labels";

/** The plain name of each setting, the UV-Vis step's included, from the service's method list (the same query the New job
 *  form uses). `pending` is true until that list has arrived or failed, so a caller can wait instead of showing raw keys. */
export function useSettingLabelState(): { labels: SettingLabels; pending: boolean; failed: boolean } {
  const api = useApi();
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  return { labels: list.data ? settingLabels(list.data) : {}, pending: list.isPending, failed: list.isError };
}

export function useSettingLabels(): SettingLabels {
  return useSettingLabelState().labels;
}
