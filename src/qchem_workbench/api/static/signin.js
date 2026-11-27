(function () {
  function meta(name) {
    var tag = document.querySelector('meta[name="' + name + '"]');
    return tag ? tag.getAttribute("content") : "";
  }
  var next = meta("qcw-next");
  if (next.charAt(0) !== "/" || next.charAt(1) === "/") {
    next = "/";
  }
  sessionStorage.setItem("qcwSessionKey", meta("qcw-session-key"));
  location.replace(next);
})();
