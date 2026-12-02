// Puts the researcher's theme, accent and colour-vision classes on <html> before the stylesheet applies, so the
// first paint has them. It is a classic script loaded from a file at the top of <head>, because the
// page policy (script-src 'self') forbids inline scripts. The choice is the cookie that Settings
// writes (src/app/appearance.ts, whose test runs this file and compares the classes).
(function () {
  var NAME = "qcw_appearance=";
  var THEMES = ["light", "dark", "system"];
  var ACCENTS = ["teal", "blue", "violet", "graphite"];
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  function read() {
    var parts = document.cookie.split(/;\s*/);
    var raw = "";
    for (var i = 0; i < parts.length; i++) if (parts[i].indexOf(NAME) === 0) raw = parts[i].slice(NAME.length);
    var bits = raw.split(".");
    return {
      theme: THEMES.indexOf(bits[0]) >= 0 ? bits[0] : "system",
      accent: ACCENTS.indexOf(bits[1]) >= 0 ? bits[1] : "teal",
      cvd: bits[2] === "cvd",
    };
  }
  function apply() {
    var a = read();
    var root = document.documentElement;
    var dark = a.theme === "dark" || (a.theme === "system" && !!media && media.matches);
    root.classList.remove("light", "dark", "cvd", "accent-teal", "accent-blue", "accent-violet", "accent-graphite");
    root.classList.add(dark ? "dark" : "light", "accent-" + a.accent);
    if (a.cvd) root.classList.add("cvd");
  }
  apply();
  // Following the system: a change of the system setting applies at once.
  if (media) media.addEventListener("change", apply);
})();
