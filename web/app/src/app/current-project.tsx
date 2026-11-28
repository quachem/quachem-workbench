// The project the researcher is working in, so the side navigation's New job can preselect it.
// The project, job set and job pages set it while they are open and clear it when they close.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

interface CurrentProject {
  projectId: string | null;
  setProjectId: (id: string | null) => void;
}

const NONE: CurrentProject = { projectId: null, setProjectId: () => {} };
const Context = createContext<CurrentProject>(NONE);

export function CurrentProjectProvider({ children }: { children: ReactNode }) {
  const [projectId, setProjectId] = useState<string | null>(null);
  const value = useMemo(() => ({ projectId, setProjectId }), [projectId]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useCurrentProject(): CurrentProject {
  return useContext(Context);
}

/** Marks `projectId` as the current project for as long as the calling page is open. */
export function useRememberProject(projectId: string | null | undefined): void {
  const { setProjectId } = useCurrentProject();
  useEffect(() => {
    if (!projectId) return;
    setProjectId(projectId);
    return () => setProjectId(null);
  }, [projectId, setProjectId]);
}
