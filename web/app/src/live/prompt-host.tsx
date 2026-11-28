// Which targets' login prompts a dialog shows. The page banner (live/LoginPrompts.tsx) leaves a
// claimed target's prompts out, so each prompt has one answer field on screen.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const Claimed = createContext<{ claimed: ReadonlySet<string>; claim: (t: string) => () => void }>(
  { claimed: new Set(), claim: () => () => {} });

export function PromptHostProvider({ children }: { children: ReactNode }) {
  const [claimed, setClaimed] = useState<ReadonlySet<string>>(new Set());
  const claim = (t: string) => {
    setClaimed((c) => new Set([...c, t]));
    return () => setClaimed((c) => new Set([...c].filter((x) => x !== t)));
  };
  return <Claimed.Provider value={{ claimed, claim }}>{children}</Claimed.Provider>;
}

/** While mounted, the page banner leaves this target's login prompts to the caller. */
export function useClaimPrompts(target: string | null) {
  const { claim } = useContext(Claimed);
  useEffect(() => (target ? claim(target) : undefined), [target]); // eslint-disable-line react-hooks/exhaustive-deps
}

export const useClaimedTargets = () => useContext(Claimed).claimed;
