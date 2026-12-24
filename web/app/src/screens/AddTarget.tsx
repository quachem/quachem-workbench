// The two ways to add a target: the workbench finds a Slurm cluster's settings, or the researcher
// enters every setting.
import { useState } from "react";
import { Panel } from "@/components/app/layout";
import type { TargetOut } from "../api/types";
import { AddRemoteTarget } from "./RemoteTargets";
import { StartClusterSetup } from "./ClusterSetup";

export function AddTarget({ framed, onStarted, onSaved }: {
  framed?: boolean; onStarted?: (name: string) => void; onSaved?: (t: TargetOut) => void;
}) {
  const [find, setFind] = useState(true);
  const choices = (
    <div role="radiogroup" aria-label="How to add a target">
      {([[true, "Slurm cluster: find the settings for me"], [false, "Cluster or workstation: enter the settings myself"]] as const).map(([v, label]) => (
        <label key={label} className="my-1 flex items-start gap-2">
          <input type="radio" name="add-target" className="mt-0.5 shrink-0" checked={find === v} onChange={() => setFind(v)} /><span>{label}</span>
        </label>
      ))}
    </div>
  );
  return (
    <>
      {framed ? choices : <Panel aria-labelledby="add-target-title"><h2 id="add-target-title">Add a target</h2>{choices}</Panel>}
      {find ? <StartClusterSetup framed={framed} onStarted={onStarted} /> : <AddRemoteTarget framed={framed} onSaved={onSaved} />}
    </>
  );
}
