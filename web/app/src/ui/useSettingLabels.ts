import { useQuery } from "@tanstack/react-query";
import { useApi } from "../app/api-context";
import { settingLabels, type SettingLabels } from "../format/labels";

/** The plain name of each setting, the UV-Vis step's included, from the service's method list (the same query the New job form uses). */
export function useSettingLabels(): SettingLabels {
  const api = useApi();
  const list = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  return list.data ? settingLabels(list.data) : {};
}
