(function () {
  var m = document.querySelector('meta[http-equiv="refresh"]'), u = m && /url=(.*)$/i.exec(m.content);
  if (!u) return;
  var t = u[1], s = new URLSearchParams(location.search).get("src");
  location.replace(s && /&src=[^&]*$/.test(t) ? t.replace(/src=[^&]*$/, "src=" + encodeURIComponent(s)) : t);
})();
