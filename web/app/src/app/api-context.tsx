import { createContext, useContext, type ReactNode } from "react";
import type { WorkbenchApi } from "../api/port";

const ApiContext = createContext<WorkbenchApi | null>(null);

export function ApiProvider({ api, children }: { api: WorkbenchApi; children: ReactNode }) {
  return <ApiContext.Provider value={api}>{children}</ApiContext.Provider>;
}

export function useApi(): WorkbenchApi {
  const api = useContext(ApiContext);
  if (api === null) throw new Error("useApi needs an ApiProvider");
  return api;
}
