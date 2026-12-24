// Controls for trying the interface against the mock API: they simulate an agent submitting
// from the command line, a remote target asking for a login, Docker Desktop stopping, the service link dropping and a signed-out
// browser. They are not part of the bundle the service ships, which has no mock.
import { useState } from "react";
import { Button } from "@/components/ui/button";

export function DemoControls() {
  const mock = window.__qcwMock;
  const [docker, setDocker] = useState(true);
  const [linkDown, setLinkDown] = useState(false);
  const [signedOut, setSignedOut] = useState(false);
  if (!mock) return null;
  return (
    <details className="mt-4 px-2.5 text-xs text-muted-foreground">
      <summary className="cursor-pointer">Demo controls (mock service only)</summary>
      <Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start" onClick={() => mock.submitFromCommandLine("claude-code",
        [{ name: "porphyrin fragment", atoms: 72 }])}>
        Submit a large job from the command line
      </Button>
      <Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start" onClick={() => void mock.connectTarget("hpc")}>
        Ask for a login to hpc
      </Button>
      <Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start" onClick={() => { mock.setTargetAvailable("local", !docker); setDocker(!docker); }}>
        {docker ? "Stop Docker Desktop" : "Start Docker Desktop"}
      </Button>
      <Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start" onClick={() => { mock.setLink(linkDown ? "open" : "down"); setLinkDown(!linkDown); }}>
        {linkDown ? "Restore the service link" : "Drop the service link"}
      </Button>
      <Button type="button" variant="outline" size="sm" className="mt-1.5 w-full justify-start" onClick={() => { mock.setLink(signedOut ? "open" : "signed-out"); setSignedOut(!signedOut); }}>
        {signedOut ? "Sign this browser in again" : "Sign this browser out"}
      </Button>
    </details>
  );
}
