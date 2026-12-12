/* Register the shell worker and show a plain offline banner. */
(function () {
  if ('serviceWorker' in navigator) {
    window.addEventListener('load', function () {
      navigator.serviceWorker.register('/static/sw.js').catch(function () {
        /* A failed registration must not break the page. */
      });
    });
  }

  function banner() {
    var node = document.getElementById('offline-banner');
    if (!node) {
      node = document.createElement('div');
      node.id = 'offline-banner';
      node.className = 'offline-banner';
      node.setAttribute('role', 'status');
      node.hidden = true;
      document.body.appendChild(node);
    }
    return node;
  }

  function sync() {
    var node = banner();
    if (navigator.onLine) {
      node.hidden = true;
      node.textContent = '';
    } else {
      node.hidden = false;
      node.textContent = 'You are offline. Pages already loaded still work; new actions wait for the connection.';
    }
  }

  window.addEventListener('online', sync);
  window.addEventListener('offline', sync);
  document.addEventListener('DOMContentLoaded', sync);
})();
