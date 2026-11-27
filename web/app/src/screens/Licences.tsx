// The third-party software the workbench ships (spec section 8), from the manifest that the build
// writes (web/scripts/write-licence-manifest.ts) and the service serves at /third-party-licences.json.
// It names every npm package with its licence, and sets apart the one component compiled into a
// package, the InChI library inside the 2D sketcher, with its version, the source it came from and
// the full text of its licence. It also lists the vendored material that npm does not install (the
// typefaces and the copied shadcn source, web/vendored.json) with each licence text. Everything is
// shown as text; a link is made only for an https address.
import { useQuery } from "@tanstack/react-query";
import { Hint, Panel } from "@/components/app/layout";
import { Marking } from "../ui/Badges";

interface Manifest {
  packages: { name: string; version: string; licence: string; note?: string }[];
  components: { component: string; version: string; package: string; licence: string; licenceSource: string; source: string;
    upstream: string; licenceText: string; review: string }[];
  vendored?: { name: string; version: string; licence: string; source: string; licenceSource: string; note: string; licenceText: string }[];
}

async function loadManifest(): Promise<Manifest> {
  const response = await fetch("third-party-licences.json", { cache: "no-store" });
  if (!response.ok) throw new Error(`the list of third-party software could not be read (HTTP ${response.status})`);
  return (await response.json()) as Manifest;
}

function Link({ href, children }: { href: string; children: string }) {
  return /^https:\/\//.test(href) ? <a href={href} target="_blank" rel="noreferrer noopener">{children}</a> : <span>{children}</span>;
}

export function Licences() {
  const manifest = useQuery({ queryKey: ["third-party-licences"], queryFn: loadManifest, staleTime: Infinity });
  return (
    <Panel aria-labelledby="licences-title">
      <h2 id="licences-title">Third-party software</h2>
      {manifest.error && <Marking as="p" tone="error" role="alert">{(manifest.error as Error).message}</Marking>}
      {manifest.data && (
        <>
          <Hint>The workbench is open source (Apache-2.0) and ships {manifest.data.packages.length} third-party
            packages in this window, each under a permissive licence.</Hint>
          {manifest.data.components.map((c) => (
            <Marking key={`${c.package}-${c.component}`} tone="warning" role="note" data-testid="bundled-component">
              <strong>The 2D sketcher contains the {c.component} library, version {c.version}.</strong>
              <p>It is part of Indigo ({c.package}), which runs the sketcher, and loads only when you open the sketcher. It is
                under the {c.licence}. The sketcher is the only part of the workbench that contains it.</p>
              <p>Source: <Link href={c.source}>{c.source}</Link>. Licence text: <Link href={c.licenceSource}>{c.licenceSource}</Link>.
                Releases from the InChI Trust: <Link href={c.upstream.split(" ")[0]!}>{c.upstream.split(" ")[0]!}</Link>.</p>
              <details className="mt-2">
                <summary className="cursor-pointer">The full licence text of {c.component} {c.version}</summary>
                <pre className="mono max-h-96 overflow-auto text-xs whitespace-pre-wrap">{c.licenceText}</pre>
              </details>
            </Marking>
          ))}
          <details className="mt-2">
            <summary className="cursor-pointer">All {manifest.data.packages.length} packages and their licences</summary>
            <ul className="mono max-h-96 overflow-auto pl-5 text-xs">
              {manifest.data.packages.map((p) => <li key={`${p.name}@${p.version}`} className="mono">{p.name} {p.version}: {p.licence}</li>)}
            </ul>
          </details>
          {(manifest.data.vendored ?? []).length > 0 && (
            <>
              <h3 className="mt-4 mb-1 font-semibold">Typefaces and copied source</h3>
              <ul className="flex flex-col gap-2" data-testid="vendored">
                {manifest.data.vendored!.map((v) => (
                  <li key={v.name}>
                    <strong>{v.name} {v.version}</strong>, {v.licence}. {v.note} Source: <Link href={v.source}>{v.source}</Link>.
                    <details>
                      <summary className="cursor-pointer">The licence text of {v.name}</summary>
                      <pre className="mono max-h-96 overflow-auto text-xs whitespace-pre-wrap">{v.licenceText}</pre>
                    </details>
                  </li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </Panel>
  );
}
