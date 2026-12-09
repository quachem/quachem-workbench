// The build's stand-in for style-mod, which CodeMirror uses to add its themes to the page at run time
// as a <style> element. The interface page's policy (style-src 'self') refuses styles a script adds,
// so the script editor's styles are a stylesheet of their own (submit/script-editor.css) and this
// stand-in adds nothing: it gives CodeMirror the class names it asks for and mounts no rules. With it
// the bundle carries no code that creates <style> elements (scripts/check-bundle.mjs). vite.config.ts
// points the package name here, as it does for react-remove-scroll (no-remove-scroll.tsx).
let count = 0;

export class StyleModule {
  constructor(_spec: unknown, _options?: unknown) {}

  getRules(): string {
    return "";
  }

  /** A class name of its own for each theme; nothing styles these names. */
  static newName(): string {
    return `cm-theme-${(count++).toString(36)}`;
  }

  static mount(_root: unknown, _modules: unknown, _options?: unknown): void {}
}
