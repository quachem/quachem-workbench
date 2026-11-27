// ketcher-standalone's package.json maps its "no render" build to a path without types. The
// build has the same API as the package's main entry, so it takes that entry's types.
declare module "ketcher-standalone/dist/jsNoRender" {
  export { StandaloneStructServiceProvider } from "ketcher-standalone";
}
