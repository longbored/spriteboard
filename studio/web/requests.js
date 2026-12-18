// Every change the studio's pages send (anything but a GET, to the studio itself) carries the
// studio's own header, which a page on another site can't send, and the studio token, if one was
// entered on the Settings page (the gear) for a machine elsewhere on the network. The studio
// refuses a change without them (studio/settings_page.py: refused).
(() => {
  const plain = window.fetch.bind(window);
  window.fetch = (url, opts = {}) => {
    const method = (opts.method || "GET").toUpperCase();
    if (method !== "GET" && new URL(url, location.href).origin === location.origin) {
      const headers = new Headers(opts.headers || {});
      headers.set("X-Studio-Request", "1");
      const token = sessionStorage.getItem("studioToken");
      if (token) headers.set("X-Studio-Token", token);
      opts = { ...opts, headers };
    }
    return plain(url, opts);
  };
})();
