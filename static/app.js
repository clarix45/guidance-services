/* Student Guidance Services — console controller.
 *
 * Rendering only: the server decides what a role may see, this file paints it.
 * Views: overview, new request, requests, queue, insights, activity.
 * Every list has loading, empty, and error states.
 */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };
  var $$ = function (selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  };

  var ROLE = document.body.getAttribute('data-role') || 'student';
  var STAFF = ROLE === 'counselor' || ROLE === 'admin';
  var ADMIN = ROLE === 'admin';

  var state = {
    requests: [],
    queue: { priority_lane: [], routine_lane: [], waiting_total: 0 },
    counts: {},
    dashboard: null,
    filter: { status: 'all', priority: 'all', query: '' },
    view: 'dashboard',
    loaded: false
  };

  var TRANSITIONS = {
    'New': [{ label: 'Start review', status: 'In Review', kind: 'primary' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
    'In Review': [{ label: 'Schedule', status: 'Scheduled', kind: 'primary' }, { label: 'Complete', status: 'Completed', kind: 'ghost' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
    'Scheduled': [{ label: 'Complete', status: 'Completed', kind: 'primary' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
    'Completed': [{ label: 'Reopen', status: 'New', kind: 'ghost' }],
    'Cancelled': [{ label: 'Reopen', status: 'New', kind: 'ghost' }]
  };

  var STATUS_STEPS = ['New', 'In Review', 'Scheduled', 'Completed'];

  /* --------------------------------------------------------------------- */
  /* Utilities                                                              */
  /* --------------------------------------------------------------------- */

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }

  async function api(path, options) {
    var config = Object.assign({ headers: { 'Content-Type': 'application/json' } }, options || {});
    var meta = document.querySelector('meta[name="csrf-token"]');
    if (meta) config.headers['X-CSRF-Token'] = meta.getAttribute('content');
    var response = await fetch(path, config);
    var data = null;
    try { data = await response.json(); } catch (err) { data = null; }
    if (!response.ok) {
      throw new Error((data && (data.error || data.message)) || 'Request failed (' + response.status + ')');
    }
    return data;
  }

  function setText(id, text) {
    var node = $(id);
    if (!node) return;
    node.textContent = text;
    node.classList.remove('skeleton-text');
  }

  function setMessage(id, text, isError) {
    var node = $(id);
    if (!node) return;
    node.textContent = text || '';
    node.className = isError ? 'form-error' : 'form-ok';
  }

  function toast(message, kind) {
    var stack = $('toast-stack');
    if (!stack) return;
    var node = document.createElement('div');
    node.className = 'toast toast-' + (kind || 'ok');
    node.textContent = message;
    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'toast-close';
    close.setAttribute('aria-label', 'Dismiss');
    close.textContent = '×';
    close.addEventListener('click', function () { node.remove(); });
    node.appendChild(close);
    stack.appendChild(node);
    window.setTimeout(function () { node.remove(); }, 4500);
  }

  function priorityPill(record) {
    var level = Number(record.priority_level) || 3;
    var cls = level === 1 ? 'urgent' : level === 2 ? 'elevated' : 'routine';
    return '<span class="pill ' + cls + '">' + esc(record.priority_label || ('P' + level)) + '</span>';
  }

  function statusPill(status) {
    var key = String(status || '').toLowerCase().replace(/[^a-z]/g, '');
    return '<span class="pill status-' + key + '">' + esc(status) + '</span>';
  }

  function timeAgo(value) {
    if (!value) return '';
    var then = new Date(String(value).replace(' ', 'T'));
    if (isNaN(then.getTime())) return value;
    var seconds = Math.max(0, Math.floor((Date.now() - then.getTime()) / 1000));
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago';
    if (seconds < 86400) return Math.floor(seconds / 3600) + 'h ago';
    return Math.floor(seconds / 86400) + 'd ago';
  }

  function prettyDate(value) {
    if (!value) return '—';
    var date = new Date(String(value).replace(' ', 'T'));
    if (isNaN(date.getTime())) return value;
    return date.toLocaleDateString([], { month: 'short', day: 'numeric', year: 'numeric' });
  }

  function tomorrow() {
    var date = new Date();
    date.setDate(date.getDate() + 1);
    return date.toISOString().slice(0, 10);
  }

  /* --------------------------------------------------------------------- */
  /* Theme                                                                  */
  /* --------------------------------------------------------------------- */

  function initTheme() {
    var toggle = $('theme-toggle');
    if (!toggle) return;
    function paint() {
      var dark = document.documentElement.getAttribute('data-theme') === 'dark';
      toggle.textContent = dark ? '☀' : '◐';
      toggle.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
    }
    toggle.addEventListener('click', function () {
      var next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      try { localStorage.setItem('gs_theme', next); } catch (err) { /* ignore */ }
      paint();
      if (state.dashboard) renderDashboard(state.dashboard);
    });
    paint();
  }

  /* --------------------------------------------------------------------- */
  /* Shell: sidebar, router, command palette                                */
  /* --------------------------------------------------------------------- */

  function initShell() {
    var sidebar = $('sidebar');
    var scrim = $('sidebar-scrim');
    var menu = $('menu-btn');

    function closeSidebar() {
      sidebar.classList.remove('is-open');
      scrim.hidden = true;
      menu.setAttribute('aria-expanded', 'false');
    }

    menu.addEventListener('click', function () {
      var open = !sidebar.classList.contains('is-open');
      sidebar.classList.toggle('is-open', open);
      scrim.hidden = !open;
      menu.setAttribute('aria-expanded', String(open));
    });
    scrim.addEventListener('click', closeSidebar);

    $$('[data-view]').forEach(function (button) {
      button.addEventListener('click', function () {
        showView(button.getAttribute('data-view'));
        closeSidebar();
      });
    });

    window.addEventListener('hashchange', function () {
      var name = (window.location.hash || '').replace('#', '');
      if (name && $('view-' + name)) showView(name);
    });

    var initial = (window.location.hash || '').replace('#', '');
    if (initial && $('view-' + initial)) showView(initial, { silent: true });

    var open = $('palette-open');
    if (open) open.addEventListener('click', function () { openPalette(); });
    document.addEventListener('keydown', function (event) {
      var key = (event.key || '').toLowerCase();
      if ((event.ctrlKey || event.metaKey) && key === 'k') {
        event.preventDefault();
        openPalette();
      }
      if (event.key === 'Escape') closePalette();
    });
  }

  function showView(name, options) {
    var target = $('view-' + name);
    if (!target) return;
    state.view = name;
    $$('.view').forEach(function (view) { view.hidden = view !== target; });
    $$('.nav-item[data-view]').forEach(function (item) {
      var active = item.getAttribute('data-view') === name;
      item.classList.toggle('is-active', active);
      if (active) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
    });
    setText('crumb', target.getAttribute('data-title') || name);
    if (!options || !options.silent) {
      try { history.replaceState(null, '', '#' + name); } catch (err) { /* ignore */ }
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (name === 'requests') renderTable();
    if (name === 'queue') renderQueue();
    if (name === 'activity') loadAudit();
    if (name === 'insights') loadSummary();
    if (name === 'dashboard') refreshDashboard();
    if (name === 'casework') renderCasework();
    if (name === 'records') loadMyRecords();
    if (name === 'settings') loadSettings();
    if (name === 'approvals') loadApprovals();
    if (name === 'calendar') loadCalendar();
    if (name === 'outbox') loadOutbox();
    if (name === 'certificates') loadCertificates();
    if (name === 'users') loadUsers();
    if (name === 'integrations') loadIntegrations();
  }

  /* --------------------------------------------------------------------- */
  /* Notifications                                                          */
  /* --------------------------------------------------------------------- */

  function initNotificationBar() {
    var bar = $('notif-bar');
    if (!bar) return;

    var bell = $('notif-bell');
    var badge = $('notif-badge');
    var panel = $('notif-panel');
    var list = $('notif-list');
    var ticker = $('notif-ticker-text');
    var openButton = $('notif-open');
    var closeButton = $('notif-close');
    var userId = bar.getAttribute('data-user-id') || 'anon';
    var seenKey = 'gs_notif_seen_' + userId;
    var lastSeen = Number(localStorage.getItem(seenKey) || 0);
    var latestItems = [];

    function markSeen(items) {
      var max = items.reduce(function (maxId, item) { return Math.max(maxId, Number(item.id) || 0); }, 0);
      if (max > lastSeen) {
        lastSeen = max;
        localStorage.setItem(seenKey, String(max));
      }
      badge.hidden = true;
    }

    function renderPanel(items) {
      list.innerHTML = '';
      if (!items.length) {
        var empty = document.createElement('li');
        empty.className = 'empty';
        empty.textContent = 'No notifications yet.';
        list.appendChild(empty);
        return;
      }
      items.forEach(function (item) {
        var row = document.createElement('li');
        var title = document.createElement('strong');
        title.textContent = item.title || 'Update';
        var message = document.createElement('span');
        message.textContent = item.message || '';
        var time = document.createElement('time');
        time.textContent = timeAgo(item.created_at);
        row.appendChild(title);
        row.appendChild(message);
        row.appendChild(time);
        list.appendChild(row);
      });
    }

    async function refresh() {
      try {
        var data = await api('/api/notifications?limit=20');
        latestItems = data.items || [];
        renderPanel(latestItems);

        var unread = latestItems.filter(function (item) { return Number(item.id) > lastSeen; }).length;
        badge.hidden = unread === 0;
        badge.textContent = unread > 9 ? '9+' : String(unread);

        if (latestItems.length) {
          ticker.textContent = ' ' + latestItems[0].title + ' — ' + latestItems[0].message;
        } else {
          ticker.textContent = 'No updates yet. Submit a request to get started.';
        }
        if (!panel.hidden) markSeen(latestItems);
      } catch (err) {
        ticker.textContent = 'Notifications unavailable — retrying…';
      }
    }

    function togglePanel(show) {
      panel.hidden = show === undefined ? !panel.hidden : !show;
      bell.setAttribute('aria-expanded', String(!panel.hidden));
      if (!panel.hidden) markSeen(latestItems);
    }

    bell.addEventListener('click', function () { togglePanel(); });
    openButton.addEventListener('click', function () { togglePanel(true); });
    closeButton.addEventListener('click', function () { togglePanel(false); });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') togglePanel(false);
    });

    refresh();
    setInterval(function () {
      if (!document.hidden) refresh();
    }, 5000);
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) refresh();
    });
  }

  /* --------------------------------------------------------------------- */
  /* Overview                                                               */
  /* --------------------------------------------------------------------- */

  function greetingFor(hour) {
    if (hour < 12) return 'Good morning';
    if (hour < 18) return 'Good afternoon';
    return 'Good evening';
  }

  function initGreeting() {
    var node = $('greeting');
    if (!node) return;
    var name = node.textContent.replace('Welcome back, ', '');
    node.textContent = greetingFor(new Date().getHours()) + ', ' + name;

    var today = new Date();
    setText('today-label', today.toLocaleDateString([], {
      weekday: 'long', month: 'long', day: 'numeric'
    }));
    setText('foot-year', String(today.getFullYear()));

    var badge = $('office-badge');
    if (badge) {
      var day = today.getDay();
      var open = day >= 1 && day <= 5 && today.getHours() >= 8 && today.getHours() < 17;
      badge.classList.toggle('is-closed', !open);
      badge.innerHTML = '<span class="dot"></span>' + (open ? 'Office open now' : 'Office closed');
    }
  }

  function studentKpis(dashboard) {
    var counts = dashboard.counts || {};
    var completed = counts['Completed'] || 0;
    var cancelled = counts['Cancelled'] || 0;
    var open = (dashboard.total || 0) - completed - cancelled;
    setText('kpi-waiting', open);
    setText('kpi-urgent', completed);
    setText('kpi-scheduled', counts['Scheduled'] || 0);
    setText('kpi-completed', counts['New'] || 0);
    if ($('kpi-1-foot')) setText('kpi-1-foot', 'Still being processed');
    if ($('kpi-2-foot')) setText('kpi-2-foot', 'Closed successfully');
    if ($('kpi-4-foot')) setText('kpi-4-foot', 'Waiting on you');
  }

  function staffKpis() {
    var counts = state.counts || {};
    setText('kpi-waiting', state.queue.waiting_total || 0);
    setText('kpi-urgent', counts.priority_1 || 0);
    setText('kpi-scheduled', counts['Scheduled'] || 0);
    setText('kpi-completed', counts['Completed'] || 0);
    var navQueue = $('nav-queue-count');
    if (navQueue) {
      navQueue.hidden = !state.queue.waiting_total;
      navQueue.textContent = String(state.queue.waiting_total || 0);
    }
  }

  function renderTrend(trend) {
    var box = $('trend-chart');
    if (!box) return;
    var data = trend || [];
    if (!data.length) {
      box.innerHTML = '<p class="empty">No requests in the last 14 days.</p>';
      return;
    }
    var width = 560;
    var height = 150;
    var pad = { top: 12, right: 8, bottom: 24, left: 26 };
    var max = Math.max.apply(null, [1].concat(data.map(function (item) { return item.total; })));
    var innerW = width - pad.left - pad.right;
    var innerH = height - pad.top - pad.bottom;
    var step = innerW / data.length;

    var grid = '';
    for (var line = 0; line <= 2; line += 1) {
      var y = pad.top + (innerH / 2) * line;
      grid += '<line x1="' + pad.left + '" y1="' + y + '" x2="' + (width - pad.right) + '" y2="' + y +
        '" stroke="currentColor" stroke-opacity="0.12" />';
    }

    var bars = data.map(function (item, index) {
      var barH = Math.max(2, Math.round((item.total / max) * innerH));
      var x = pad.left + index * step + step * 0.18;
      var y = pad.top + innerH - barH;
      var label = index % 3 === 0 ? item.date.slice(5) : '';
      return '<g class="trend-bar">' +
        '<rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + (step * 0.64).toFixed(1) +
        '" height="' + barH + '" rx="3"><title>' + item.date + ': ' + item.total + ' request(s)</title></rect>' +
        (label ? '<text x="' + (x + step * 0.32).toFixed(1) + '" y="' + (height - 6) + '" text-anchor="middle" class="chart-label">' + label + '</text>' : '') +
        '</g>';
    }).join('');

    box.innerHTML = '<svg viewBox="0 0 ' + width + ' ' + height + '" preserveAspectRatio="none" role="img">' +
      grid + bars + '</svg>';
  }

  function renderDonut(priorities) {
    var box = $('priority-donut');
    if (!box) return;
    var p1 = Number(priorities.P1 || 0);
    var p2 = Number(priorities.P2 || 0);
    var p3 = Number(priorities.P3 || 0);
    var total = p1 + p2 + p3;
    if (!total) {
      box.innerHTML = '<div class="empty">No data</div>';
    } else {
      var radius = 52;
      var circumference = 2 * Math.PI * radius;
      var offset = 0;
      var colors = ['var(--danger)', 'var(--amber)', 'var(--blue)'];
      var parts = [p1, p2, p3].map(function (value, index) {
        var share = value / total;
        var dash = share * circumference;
        var circle = '<circle cx="70" cy="70" r="' + radius + '" fill="none" stroke="' + colors[index] +
          '" stroke-width="16" stroke-dasharray="' + dash.toFixed(1) + ' ' + (circumference - dash).toFixed(1) +
          '" stroke-dashoffset="' + (-offset).toFixed(1) + '" transform="rotate(-90 70 70)"></circle>';
        offset += dash;
        return circle;
      }).join('');
      box.innerHTML = '<svg viewBox="0 0 140 140" role="img">' + parts +
        '<text x="70" y="66" text-anchor="middle" class="donut-total">' + total + '</text>' +
        '<text x="70" y="84" text-anchor="middle" class="donut-sub">requests</text></svg>';
    }
    var legend = $('priority-legend');
    if (legend) {
      legend.innerHTML =
        '<li><span class="swatch urgent"></span> P1 urgent <strong>' + p1 + '</strong></li>' +
        '<li><span class="swatch elevated"></span> P2 elevated <strong>' + p2 + '</strong></li>' +
        '<li><span class="swatch routine"></span> P3 routine <strong>' + p3 + '</strong></li>';
    }
  }

  function renderBars(target, services, limit) {
    var node = $(target);
    if (!node) return;
    if (!services.length) {
      node.innerHTML = '<li class="empty">No requests yet.</li>';
      return;
    }
    var rows = services.slice(0, limit || services.length);
    var max = Math.max.apply(null, [1].concat(rows.map(function (item) { return item.total; })));
    node.innerHTML = rows.map(function (item) {
      var width = Math.round((item.total / max) * 100);
      return '<li><span>' + esc(item.service) + '</span>' +
        '<span class="bar-track"><span class="bar-fill" style="width:' + width + '%"></span></span>' +
        '<span class="bar-count">' + item.total + '</span></li>';
    }).join('');
  }

  function renderLatest(items) {
    var feed = $('latest-feed');
    if (!feed) return;
    if (!items.length) {
      feed.innerHTML = '<li class="empty">Nothing here yet. ' + (STAFF ? 'Requests will appear as students submit them.' : 'Create your first request.') + '</li>';
      return;
    }
    feed.innerHTML = items.map(function (item) {
      return '<li class="feed-item" data-ref="' + esc(item.reference) + '" tabindex="0" role="button">' +
        '<div><strong>' + esc(item.service_type) + '</strong>' +
        '<span class="muted">' + esc(item.reference) + (STAFF ? ' · ' + esc(item.student_name) : '') + '</span></div>' +
        '<div class="feed-meta">' + priorityPill(item) + statusPill(item.status) +
        '<span class="muted">' + esc(timeAgo(item.created_at)) + '</span></div></li>';
    }).join('');
  }

  async function loadNotices() {
    var strip = $('dashboard-notices');
    if (!strip) return;
    try {
      var data = await api('/api/public/notices');
      var items = data.items || [];
      if (!items.length) return;
      strip.hidden = false;
      strip.innerHTML = items.map(function (item) {
        return '<div class="notice-item"><strong>' + esc(item.title) + '</strong><span>' + esc(item.message) + '</span></div>';
      }).join('');
    } catch (err) { /* notices are optional, the console still works */ }
  }

  function initFeed() {
    var feed = $('latest-feed');
    if (!feed) return;
    feed.addEventListener('click', function (event) {
      var item = event.target.closest('[data-ref]');
      if (item) openDrawer(item.getAttribute('data-ref'));
    });
    feed.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      var item = event.target.closest('[data-ref]');
      if (item) { event.preventDefault(); openDrawer(item.getAttribute('data-ref')); }
    });
  }

  function renderDashboard(data) {
    state.dashboard = data;
    renderTrend(data.trend);
    renderDonut(data.priorities || {});
    renderBars('service-bars', data.services || [], 5);
    renderBars('service-bars-2', data.services || []);
    renderLatest(data.latest || []);
    if (!STAFF) studentKpis(data);
    var serve = $('serve-stats');
    if (serve) {
      serve.innerHTML =
        '<li><span>Average time to serve</span><strong>' + (data.average_serve_hours || 0) + ' h</strong></li>' +
        '<li><span>Completed requests</span><strong>' + (data.completed || 0) + '</strong></li>' +
        '<li><span>Total in scope</span><strong>' + (data.total || 0) + '</strong></li>';
    }
  }

  async function refreshDashboard() {
    try {
      renderDashboard(await api('/api/dashboard'));
    } catch (err) {
      var trend = $('trend-chart');
      if (trend) trend.innerHTML = '<p class="empty">Could not load charts. ' + esc(err.message) + '</p>';
    }
  }

  /* --------------------------------------------------------------------- */
  /* Requests table                                                         */
  /* --------------------------------------------------------------------- */

  function filteredRows() {
    var filter = state.filter;
    var query = filter.query.trim().toLowerCase();
    return state.requests.filter(function (row) {
      if (filter.status !== 'all' && row.status !== filter.status) return false;
      if (filter.priority !== 'all' && String(row.priority_level) !== String(filter.priority)) return false;
      if (!query) return true;
      return [row.reference, row.queue_no, row.student_name, row.student_id, row.service_type, row.status]
        .join(' ').toLowerCase().indexOf(query) !== -1;
    });
  }

  function renderChips() {
    var chips = $$('#status-chips .chip');
    chips.forEach(function (chip) {
      var status = chip.getAttribute('data-status');
      var count = status === 'all'
        ? state.requests.length
        : state.requests.filter(function (row) { return row.status === status; }).length;
      var slot = chip.querySelector('span');
      if (slot) slot.textContent = String(count);
      chip.classList.toggle('is-active', status === state.filter.status);
    });
  }

  function renderTable() {
    var table = $('requests-table');
    if (!table) return;
    var body = table.querySelector('tbody');
    var rows = filteredRows();

    renderChips();
    setText('requests-summary',
      rows.length + ' of ' + state.requests.length + ' request' + (state.requests.length === 1 ? '' : 's') +
      (state.filter.query ? ' matching “' + state.filter.query + '”' : ''));

    if (!state.loaded) {
      body.innerHTML = '<tr><td colspan="9" class="empty">Loading requests…</td></tr>';
      return;
    }
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="9" class="empty">No requests match. ' +
        (state.requests.length ? 'Clear the filters to see all ' + state.requests.length + '.' : 'Submit a request to get started.') +
        '</td></tr>';
      return;
    }

    body.innerHTML = rows.map(function (row) {
      var actions = '';
      if (STAFF) {
        actions = '<button class="btn ghost btn-sm" data-open="' + esc(row.reference) + '">Open</button> ' +
          (TRANSITIONS[row.status] || []).map(function (action) {
            return '<button class="btn ' + action.kind + ' btn-sm" data-ref="' + esc(row.reference) +
              '" data-status="' + esc(action.status) + '">' + esc(action.label) + '</button>';
          }).join(' ');
      }
      var schedule = row.scheduled_date
        ? esc(row.scheduled_date) + (row.scheduled_time ? ' · ' + esc(row.scheduled_time) : '')
        : '—';
      return '<tr data-open="' + esc(row.reference) + '" tabindex="0">' +
        '<td data-label="Reference"><code>' + esc(row.reference) + '</code></td>' +
        '<td data-label="Queue"><code>' + esc(row.queue_no) + '</code></td>' +
        (STAFF ? '<td data-label="Student">' + esc(row.student_name) + '<br><span class="muted">' + esc(row.student_id) +
          (row.program ? ' · ' + esc(row.program) : '') + '</span></td>' : '') +
        '<td data-label="Service">' + esc(row.service_type) + '</td>' +
        '<td data-label="Priority">' + priorityPill(row) + '</td>' +
        '<td data-label="Status">' + statusPill(row.status) + '</td>' +
        '<td data-label="Schedule">' + schedule + '</td>' +
        '<td data-label="Filed">' + esc(timeAgo(row.created_at)) + '</td>' +
        (STAFF ? '<td class="row-actions">' + actions + '</td>' : '') +
        '</tr>';
    }).join('');
  }

  function initTable() {
    var table = $('requests-table');
    if (!table) return;
    var body = table.querySelector('tbody');

    body.addEventListener('click', function (event) {
      var action = event.target.closest('button[data-ref]');
      if (action) {
        event.stopPropagation();
        changeStatus(action.getAttribute('data-ref'), action.getAttribute('data-status'), action);
        return;
      }
      var opener = event.target.closest('[data-open]');
      if (opener) openDrawer(opener.getAttribute('data-open'));
    });

    body.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      var opener = event.target.closest('tr[data-open]');
      if (!opener) return;
      event.preventDefault();
      openDrawer(opener.getAttribute('data-open'));
    });

    $$('#status-chips .chip').forEach(function (chip) {
      chip.addEventListener('click', function () {
        state.filter.status = chip.getAttribute('data-status');
        renderTable();
      });
    });

    var search = $('search-input');
    if (search) {
      search.addEventListener('input', function () {
        state.filter.query = search.value;
        renderTable();
      });
      search.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
          search.value = '';
          state.filter.query = '';
          renderTable();
        }
      });
    }

    var priority = $('priority-filter');
    if (priority) {
      priority.addEventListener('change', function () {
        state.filter.priority = priority.value;
        renderTable();
      });
    }

    var refresh = $('refresh-requests');
    if (refresh) {
      refresh.addEventListener('click', async function () {
        refresh.disabled = true;
        try {
          await loadState();
          toast('Requests refreshed.');
        } finally {
          refresh.disabled = false;
        }
      });
    }
  }

  /* --------------------------------------------------------------------- */
  /* Drawer and timeline                                                    */
  /* --------------------------------------------------------------------- */

  function stepper(status) {
    if (status === 'Cancelled') {
      return '<ol class="stepper cancelled"><li class="done">Filed</li><li class="done">Cancelled</li></ol>';
    }
    var index = STATUS_STEPS.indexOf(status);
    return '<ol class="stepper">' + STATUS_STEPS.map(function (step, position) {
      var cls = position < index ? 'done' : position === index ? 'current' : '';
      return '<li class="' + cls + '">' + esc(step) + '</li>';
    }).join('') + '</ol>';
  }

  function triageTrail(record) {
    var path = record.triage_path || [];
    if (!path.length) return '<p class="muted">No triage trace stored.</p>';
    return '<ol class="trail">' + path.map(function (step) {
      return '<li><span class="trail-dot"></span>' + esc(step) + '</li>';
    }).join('') + '</ol>';
  }

  async function openDrawer(reference) {
    var drawer = $('drawer');
    var scrim = $('drawer-scrim');
    var body = $('drawer-body');
    setText('drawer-ref', reference);
    setText('drawer-title', 'Loading…');
    body.innerHTML = '<div class="skeleton-block"></div>';
    drawer.hidden = false;
    scrim.hidden = false;
    document.body.classList.add('drawer-open');

    try {
      var data = await api('/api/requests/' + encodeURIComponent(reference) + '/timeline');
      var record = data.record;
      setText('drawer-title', record.service_type);
      var actions = STAFF ? (TRANSITIONS[record.status] || []).map(function (action) {
        return '<button class="btn ' + action.kind + ' btn-sm" data-drawer-status="' + esc(action.status) + '">' +
          esc(action.label) + '</button>';
      }).join(' ') : '';
      var schedule = record.scheduled_date
        ? record.scheduled_date + (record.scheduled_time ? ' · ' + record.scheduled_time : '')
        : 'Not scheduled';

      body.innerHTML =
        '<div class="drawer-meta">' + priorityPill(record) + statusPill(record.status) +
        '<span class="muted">Queue ' + esc(record.queue_no) + '</span></div>' +
        stepper(record.status) +
        '<dl class="detail-list">' +
        '<div><dt>Student</dt><dd>' + esc(record.student_name) + '</dd></div>' +
        '<div><dt>Student ID</dt><dd>' + esc(record.student_id) + '</dd></div>' +
        '<div><dt>Program</dt><dd>' + esc(record.program || '—') + (record.year_level ? ' · ' + esc(record.year_level) : '') + '</dd></div>' +
        '<div><dt>Schedule</dt><dd>' + esc(schedule) + '</dd></div>' +
        '<div><dt>Counselor</dt><dd>' + esc(record.counselor || 'Unassigned') + '</dd></div>' +
        '<div><dt>Filed</dt><dd>' + esc(prettyDate(record.created_at)) + '</dd></div>' +
        '<div class="wide"><dt>Concern</dt><dd>' + esc(record.concern || '—') + '</dd></div>' +
        '</dl>' +
        '<h3>Triage path</h3>' + triageTrail(record) +
        (STAFF ? '<div id="case-work" class="case-section"><span class="case-empty">Loading the case file…</span></div>' : '') +
        '<h3>Timeline</h3>' +
        '<ol class="timeline">' + (data.events.length ? data.events.map(function (event) {
          return '<li><span class="timeline-dot ' + esc(event.kind) + '"></span>' +
            '<div><strong>' + esc(event.action) + '</strong>' +
            '<span class="muted">' + esc(event.detail || '') + '</span>' +
            '<time>' + esc(prettyDate(event.created_at)) + ' · ' + esc(event.actor || 'system') + '</time></div></li>';
        }).join('') : '<li class="empty">No events recorded yet.</li>') + '</ol>' +
        (STAFF ? '<div class="drawer-actions">' + actions +
          '<button class="btn ghost btn-sm" data-drawer-print="1">Print</button></div>' : '');

      body.querySelectorAll('[data-drawer-status]').forEach(function (button) {
        button.addEventListener('click', function () {
          changeStatus(record.reference, button.getAttribute('data-drawer-status'), button);
        });
      });
      var print = body.querySelector('[data-drawer-print]');
      if (print) print.addEventListener('click', function () { window.print(); });
      if (STAFF) loadCaseSections(reference, body);
    } catch (err) {
      body.innerHTML = '<p class="form-error">' + esc(err.message) + '</p>';
    }
  }

  function closeDrawer() {
    $('drawer').hidden = true;
    $('drawer-scrim').hidden = true;
    document.body.classList.remove('drawer-open');
  }

  function initDrawer() {
    $('drawer-close').addEventListener('click', closeDrawer);
    $('drawer-scrim').addEventListener('click', closeDrawer);
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !$('drawer').hidden) closeDrawer();
    });
  }


  /* --------------------------------------------------------------------- */
  /* Casework                                                               */
  /* --------------------------------------------------------------------- */

  function caseList(items, render, empty) {
    if (!items || !items.length) return '<li class="case-empty">' + esc(empty) + '</li>';
    return items.map(render).join('');
  }

  function blockersHtml(blockers) {
    if (!blockers || !blockers.length) {
      return '<ul class="blocker-list"><li class="clear">Every safety and payment gate is clear. This case can be closed.</li></ul>';
    }
    return '<ul class="blocker-list">' + blockers.map(function (item) {
      return '<li>' + esc(item.message) + '</li>';
    }).join('') + '</ul>';
  }

  async function loadCaseSections(reference, body) {
    var host = body.querySelector('#case-work');
    if (!host) return;
    try {
      var data = await api('/api/cases/' + encodeURIComponent(reference));
      var notes = data.notes || [];
      var payments = data.payments || [];
      var certificates = data.certificates || [];
      var risk = data.risk;
      var referral = data.referral;

      host.innerHTML =
        '<h3>Before this case can close</h3>' + blockersHtml(data.blockers) +
        '<h3>Confidential notes</h3>' +
        '<ul class="case-list">' + caseList(notes, function (note) {
          return '<li><strong>' + esc(note.visibility) + '</strong> · ' + esc(note.body) +
            '<span class="meta">' + esc(note.author) + ' · ' + esc(prettyDate(note.created_at)) + '</span></li>';
        }, 'No notes yet. Write the first one below.') + '</ul>' +
        '<form class="note-form" id="case-note-form">' +
        '<textarea name="body" placeholder="Session note — what was discussed, agreed, or referred" required></textarea>' +
        '<div class="row"><select name="visibility" aria-label="Note visibility">' +
        '<option value="team">Team</option><option value="private">Private (me only)</option>' +
        (ADMIN ? '<option value="supervisor">Supervisor only</option>' : '') +
        '</select><button class="btn primary btn-sm" type="submit">Save note</button></div></form>' +
        '<h3>Safety plan</h3>' +
        (risk
          ? '<ul class="case-list"><li><strong>Risk: ' + esc(risk.risk_level) + '</strong>' +
            '<span class="meta">Follow-up ' + esc(risk.follow_up_date || '—') +
            ' · Supervisor ' + esc(risk.supervisor || '—') + '</span>' +
            (risk.actions ? '<span class="meta">' + esc(risk.actions) + '</span>' : '') + '</li></ul>'
          : '<p class="case-empty">No risk assessment yet. A P1 case cannot be completed without one.</p>') +
        '<h3>Referral</h3>' +
        (referral
          ? '<ul class="case-list"><li><strong>' + esc(referral.office) + '</strong>' +
            '<span class="meta">' + (referral.closed_at ? 'Closed · attended ' + (referral.attended ? 'yes' : 'no') + ' · ' + esc(referral.outcome) : 'Open — the loop is not closed yet') + '</span></li></ul>'
          : '<p class="case-empty">No referral recorded.</p>') +
        '<h3>Money and documents</h3>' +
        '<dl class="detail-list"><div><dt>Fee</dt><dd>₱' + Number(data.fee || 0).toFixed(2) + '</dd></div>' +
        '<div><dt>Paid / waived</dt><dd>₱' + Number(data.paid || 0).toFixed(2) + '</dd></div></dl>' +
        '<ul class="case-list">' + caseList(payments, function (item) {
          return '<li><strong>' + esc(item.kind) + '</strong> ₱' + Number(item.amount || 0).toFixed(2) +
            ' · ' + esc(item.method) + (item.or_no ? ' · OR ' + esc(item.or_no) : '') +
            '<span class="meta">' + esc(prettyDate(item.created_at)) + '</span></li>';
        }, 'No payment or waiver recorded.') +
        caseList(certificates, function (item) {
          return '<li><strong>' + esc(item.serial) + '</strong> · ' + esc(item.status) +
            '<span class="meta">Issued ' + esc(prettyDate(item.issued_at)) + '</span></li>';
        }, 'No certificate issued yet.') + '</ul>';

      var form = host.querySelector('#case-note-form');
      if (form) {
        form.addEventListener('submit', async function (event) {
          event.preventDefault();
          var payload = {
            body: form.elements.body.value.trim(),
            visibility: form.elements.visibility.value
          };
          if (!payload.body) return;
          try {
            await api('/api/cases/' + encodeURIComponent(reference) + '/notes', {
              method: 'POST', body: JSON.stringify(payload)
            });
            openDrawer(reference);
          } catch (err) {
            toast(err.message, 'error');
          }
        });
      }
    } catch (err) {
      host.innerHTML = '<p class="form-error">' + esc(err.message) + '</p>';
    }
  }

  function renderCasework() {
    var body = $('casework-body');
    if (!body) return;
    var query = (($('casework-search') && $('casework-search').value) || '').trim().toLowerCase();
    var rows = state.requests.filter(function (row) {
      if (!query) return true;
      return [row.reference, row.queue_no, row.student_name, row.student_id, row.service_type, row.status]
        .join(' ').toLowerCase().indexOf(query) !== -1;
    });
    if (!state.loaded) {
      body.innerHTML = '<tr><td colspan="7" class="empty">Loading cases…</td></tr>';
      return;
    }
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="7" class="empty">No case matches that search.</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      return '<tr data-open="' + esc(row.reference) + '" tabindex="0">' +
        '<td data-label="Reference"><code>' + esc(row.reference) + '</code></td>' +
        '<td data-label="Student">' + esc(row.student_name) + '<br><span class="muted">' + esc(row.student_id) + '</span></td>' +
        '<td data-label="Service">' + esc(row.service_type) + '</td>' +
        '<td data-label="Priority">' + priorityPill(row) + '</td>' +
        '<td data-label="Status">' + statusPill(row.status) + '</td>' +
        '<td data-label="Counselor">' + esc(row.counselor || 'Unassigned') + '</td>' +
        '<td data-label="Filed">' + esc(timeAgo(row.created_at)) + '</td></tr>';
    }).join('');
  }

  function initCasework() {
    var body = $('casework-body');
    if (body) {
      body.addEventListener('click', function (event) {
        var opener = event.target.closest('[data-open]');
        if (opener) openDrawer(opener.getAttribute('data-open'));
      });
      body.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        var opener = event.target.closest('tr[data-open]');
        if (!opener) return;
        event.preventDefault();
        openDrawer(opener.getAttribute('data-open'));
      });
    }
    var search = $('casework-search');
    if (search) search.addEventListener('input', renderCasework);
  }

  /* --------------------------------------------------------------------- */
  /* My records (student)                                                   */
  /* --------------------------------------------------------------------- */

  async function loadMyRecords() {
    var body = $('records-body');
    if (!body) return;
    try {
      var results = await Promise.all([api('/api/privacy/me'), api('/api/certificates')]);
      var privacy = results[0];
      var certificates = results[1].items || [];

      setText('records-cert-count', certificates.length + ' issued');
      body.innerHTML = certificates.length
        ? certificates.map(function (item) {
            return '<tr><td data-label="Serial"><code>' + esc(item.serial) + '</code></td>' +
              '<td data-label="Service">' + esc(item.service_type) + '</td>' +
              '<td data-label="Issued">' + esc(prettyDate(item.issued_at)) + '</td>' +
              '<td data-label="Status"><span class="pill">' + esc(item.status) + '</span></td></tr>';
          }).join('')
        : '<tr><td colspan="4" class="empty">No certificate has been issued yet.</td></tr>';

      setText('privacy-count', (privacy.reads || []).length + ' reads');
      var reads = $('privacy-reads');
      if (reads) {
        reads.innerHTML = caseList(privacy.reads, function (item) {
          return '<li><strong>' + esc(item.actor) + '</strong> opened ' + esc(item.target_type) +
            '<span class="meta">' + esc(item.purpose || 'case review') + ' · ' + esc(prettyDate(item.created_at)) + '</span></li>';
        }, 'No one has opened your record yet.');
      }
      setText('privacy-footer', 'Privacy notice ' + (privacy.notice_version || '—') +
        ' · Data protection officer ' + (privacy.dpo || '—'));

      setText('consent-count', (privacy.consents || []).length + ' on file');
      var list = $('consent-list');
      if (list) {
        list.innerHTML = caseList(privacy.consents, function (item) {
          return '<li><strong>' + esc(item.recipient) + '</strong> · ' + esc(item.scope) +
            '<span class="meta">Expires ' + esc(item.expires_on) + ' · ' + esc(item.status) + '</span>' +
            (item.status === 'active'
              ? '<button class="btn ghost btn-sm" type="button" data-revoke="' + esc(item.id) + '">Revoke</button>'
              : '') + '</li>';
        }, 'No consent on file.');
        list.querySelectorAll('[data-revoke]').forEach(function (button) {
          button.addEventListener('click', async function () {
            try {
              await api('/api/consents/' + button.getAttribute('data-revoke') + '/revoke', { method: 'POST' });
              toast('Consent revoked. Sharing stops immediately.');
              loadMyRecords();
            } catch (err) { toast(err.message, 'error'); }
          });
        });
      }
    } catch (err) {
      if (body) body.innerHTML = '<tr><td colspan="4" class="empty">' + esc(err.message) + '</td></tr>';
    }
  }

  function initRecords() {
    var form = $('consent-form');
    if (!form) return;
    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      var payload = {
        recipient: form.elements.recipient.value.trim(),
        purpose: form.elements.purpose.value.trim(),
        scope: form.elements.scope.value,
        expires_on: form.elements.expires_on.value
      };
      try {
        await api('/api/consents', { method: 'POST', body: JSON.stringify(payload) });
        setMessage('consent-ok', 'Consent recorded.');
        setMessage('consent-error', '', false);
        form.reset();
        loadMyRecords();
      } catch (err) {
        setMessage('consent-ok', '', false);
        setMessage('consent-error', err.message, true);
      }
    });
  }


  /* --------------------------------------------------------------------- */
  /* Settings: password, 2FA, profile, emergency contacts                   */
  /* --------------------------------------------------------------------- */

  function settingsMessage(id, text, isError) {
    var node = $(id);
    if (!node) return;
    node.textContent = text || '';
    node.className = isError ? 'form-error' : 'form-ok';
  }

  async function loadSettings() {
    try {
      var status = await api('/api/auth/status');
      var emailPill = $('email-status');
      if (emailPill) {
        emailPill.textContent = status.email_verified ? 'email verified' : 'email unverified';
        emailPill.className = 'pill ' + (status.email_verified ? 'ok' : 'elevated');
      }
      var resend = $('resend-verify');
      if (resend) resend.hidden = !!status.email_verified;

      var totpPill = $('totp-status');
      if (totpPill) {
        totpPill.textContent = status.totp_enabled ? 'enabled' : (STAFF ? 'off' : 'staff only');
        totpPill.className = 'pill ' + (status.totp_enabled ? 'ok' : '');
      }
      var start = $('totp-start');
      var disable = $('totp-disable');
      var passwordHint = $('totp-password');
      if (start) start.hidden = !!status.totp_enabled;
      if (passwordHint) passwordHint.hidden = !!status.totp_enabled;
      if (disable) disable.hidden = !status.totp_enabled;

      if (!STAFF) {
        var profile = await api('/api/profile');
        setText('profile-minor', profile.is_minor ? 'minor — guardian consent needed for counselling' : 'adult');
        var form = $('profile-form');
        if (form) {
          form.elements.birthdate.value = profile.profile.birthdate || '';
          form.elements.phone.value = profile.profile.phone || '';
        }
        var list = $('contact-list');
        if (list) {
          var contacts = profile.emergency_contacts || [];
          list.innerHTML = contacts.length
            ? contacts.map(function (item) {
                return '<li><strong>' + esc(item.name) + '</strong> · ' + esc(item.relationship || 'contact') +
                  '<span class="meta">' + esc(item.phone) +
                  (item.pickup ? ' · may pick up' : '') +
                  (item.verified ? ' · verified' : ' · not yet verified') + '</span></li>';
              }).join('')
            : '<li class="case-empty">No emergency contact yet. Add one below.</li>';
        }
      }
    } catch (err) {
      settingsMessage('password-error', err.message, true);
    }
  }

  function initSettings() {
    var passwordForm = $('password-form');
    if (passwordForm) {
      passwordForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        settingsMessage('password-ok', '');
        settingsMessage('password-error', '');
        try {
          var result = await api('/auth/change-password', {
            method: 'POST',
            body: JSON.stringify({
              current_password: passwordForm.elements.current_password.value,
              new_password: passwordForm.elements.new_password.value
            })
          });
          settingsMessage('password-ok', result.message || 'Password updated.');
          passwordForm.reset();
        } catch (err) {
          settingsMessage('password-error', err.message, true);
        }
      });
    }

    var resend = $('resend-verify');
    if (resend) {
      resend.addEventListener('click', async function () {
        try {
          var result = await api('/auth/resend-verification', { method: 'POST' });
          settingsMessage('password-ok', result.verify_url
            ? 'Verification link ready: ' + result.verify_url
            : result.message);
          loadSettings();
        } catch (err) {
          settingsMessage('password-error', err.message, true);
        }
      });
    }

    var start = $('totp-start');
    if (start) {
      start.addEventListener('click', async function () {
        try {
          var password = $('totp-password');
          var setup = await api('/api/2fa/setup', {
            method: 'POST',
            body: JSON.stringify({ current_password: password ? password.value : '' })
          });
          $('totp-setup').hidden = false;
          $('totp-secret').textContent = setup.secret;
          $('totp-help').textContent = 'Add the secret to an authenticator, then confirm a code.';
          start.hidden = true;
        } catch (err) {
          settingsMessage('totp-error', err.message, true);
        }
      });
    }

    var enable = $('totp-enable-form');
    if (enable) {
      enable.addEventListener('submit', async function (event) {
        event.preventDefault();
        try {
          await api('/api/2fa/enable', {
            method: 'POST',
            body: JSON.stringify({ code: enable.elements.code.value.trim() })
          });
          $('totp-setup').hidden = true;
          enable.reset();
          settingsMessage('totp-error', '');
          loadSettings();
        } catch (err) {
          settingsMessage('totp-error', err.message, true);
        }
      });
    }

    var disable = $('totp-disable-form');
    if (disable) {
      disable.addEventListener('submit', async function (event) {
        event.preventDefault();
        try {
          await api('/api/2fa/disable', {
            method: 'POST',
            body: JSON.stringify({ code: disable.elements.code.value.trim() })
          });
          disable.reset();
          loadSettings();
        } catch (err) {
          settingsMessage('totp-error', err.message, true);
        }
      });
    }

    var profileForm = $('profile-form');
    if (profileForm) {
      profileForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        settingsMessage('profile-ok', '');
        settingsMessage('profile-error', '');
        try {
          await api('/api/profile', {
            method: 'POST',
            body: JSON.stringify({
              birthdate: profileForm.elements.birthdate.value,
              phone: profileForm.elements.phone.value
            })
          });
          settingsMessage('profile-ok', 'Profile saved.');
          loadSettings();
        } catch (err) {
          settingsMessage('profile-error', err.message, true);
        }
      });
    }

    var contactForm = $('contact-form');
    if (contactForm) {
      contactForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        settingsMessage('profile-ok', '');
        settingsMessage('profile-error', '');
        try {
          await api('/api/profile/emergency', {
            method: 'POST',
            body: JSON.stringify({
              name: contactForm.elements.name.value.trim(),
              relationship: contactForm.elements.relationship.value.trim(),
              phone: contactForm.elements.phone.value.trim(),
              pickup: contactForm.elements.pickup.checked
            })
          });
          contactForm.reset();
          settingsMessage('profile-ok', 'Emergency contact saved.');
          loadSettings();
        } catch (err) {
          settingsMessage('profile-error', err.message, true);
        }
      });
    }
  }


  /* --------------------------------------------------------------------- */
  /* Approvals                                                              */
  /* --------------------------------------------------------------------- */

  function renderApprovals(data) {
    var body = $('approvals-table') && $('approvals-table').querySelector('tbody');
    if (!body) return;
    var items = data.items || [];
    setText('approvals-count', items.length + ' total · ' + (data.pending || 0) + ' pending');
    setText('approvals-summary', (data.pending || 0) + ' waiting for a decision');
    var badge = $('nav-approvals-count');
    if (badge) {
      badge.hidden = !data.pending;
      badge.textContent = String(data.pending || 0);
    }
    body.innerHTML = items.length ? items.map(function (item) {
      var actions = ADMIN && item.status === 'pending'
        ? '<div class="row-actions"><button class="btn primary btn-sm" data-approve="' + item.id + '">Approve</button>' +
          '<input class="reject-note" data-note="' + item.id + '" placeholder="Reason to reject" aria-label="Reason to reject">' +
          '<button class="btn ghost btn-sm" data-reject="' + item.id + '">Reject</button></div>'
        : '<span class="muted small">' + esc(item.decided_by || '—') + '</span>';
      return '<tr><td data-label="Kind">' + esc(item.kind.replace(/-/g, ' ')) + '</td>' +
        '<td data-label="Reference"><code>' + esc(item.reference) + '</code></td>' +
        '<td data-label="Requested by">' + esc(item.requested_by) + '</td>' +
        '<td data-label="Reason">' + esc(item.reason) + '</td>' +
        '<td data-label="Status"><span class="pill ' + (item.status === 'approved' ? 'ok' : item.status === 'rejected' ? 'urgent' : '') + '">' +
        esc(item.status) + '</span></td>' +
        '<td data-label="Actions">' + actions + '</td></tr>';
    }).join('') : '<tr><td colspan="6" class="empty">No approval yet. Request one above.</td></tr>';
  }

  async function loadApprovals() {
    try {
      renderApprovals(await api('/api/approvals'));
    } catch (err) {
      setMessage('approval-error', err.message, true);
    }
  }

  function initApprovals() {
    var form = $('approval-form');
    if (form) {
      form.addEventListener('submit', async function (event) {
        event.preventDefault();
        setMessage('approval-ok', '');
        setMessage('approval-error', '');
        try {
          await api('/api/approvals', {
            method: 'POST',
            body: JSON.stringify({
              kind: form.elements.kind.value,
              reference: form.elements.reference.value.trim(),
              reason: form.elements.reason.value.trim()
            })
          });
          setMessage('approval-ok', 'Approval requested. An administrator will decide.');
          form.reset();
          loadApprovals();
        } catch (err) {
          setMessage('approval-error', err.message, true);
        }
      });
    }

    var body = $('approvals-table') && $('approvals-table').querySelector('tbody');
    if (body) {
      body.addEventListener('click', async function (event) {
        var approve = event.target.closest('[data-approve]');
        var reject = event.target.closest('[data-reject]');
        if (!approve && !reject) return;
        var id = (approve || reject).getAttribute(approve ? 'data-approve' : 'data-reject');
        var payload = { decision: approve ? 'approve' : 'reject' };
        if (reject) {
          var note = body.querySelector('[data-note="' + id + '"]');
          payload.note = note ? note.value.trim() : '';
        }
        try {
          await api('/api/approvals/' + id + '/decide', {
            method: 'POST', body: JSON.stringify(payload)
          });
          loadApprovals();
        } catch (err) {
          setMessage('approval-error', err.message, true);
        }
      });
    }
    var refresh = $('refresh-approvals');
    if (refresh) refresh.addEventListener('click', loadApprovals);
  }

  /* --------------------------------------------------------------------- */
  /* Calendar                                                               */
  /* --------------------------------------------------------------------- */

  async function loadCalendar() {
    var list = $('calendar-list');
    if (!list) return;
    var from = $('calendar-from');
    var to = $('calendar-to');
    var params = new URLSearchParams();
    if (from && from.value) params.set('from', from.value);
    if (to && to.value) params.set('to', to.value);
    list.innerHTML = '<div class="skeleton-block"></div>';
    try {
      var data = await api('/api/calendar?' + params.toString());
      setText('calendar-summary', data.count + ' event' + (data.count === 1 ? '' : 's') +
        ' from ' + data.from + ' to ' + data.to);
      if (!data.items.length) {
        list.innerHTML = '<p class="case-empty">Nothing scheduled in that range.</p>';
        return;
      }
      var groups = {};
      data.items.forEach(function (item) {
        (groups[item.date] = groups[item.date] || []).push(item);
      });
      list.innerHTML = Object.keys(groups).sort().map(function (day) {
        return '<section class="case-section"><h3>' + esc(day) + '</h3><ul class="case-list">' +
          groups[day].map(function (item) {
            return '<li><strong>' + esc(item.time || 'All day') + ' · ' + esc(item.title) + '</strong>' +
              '<span class="meta">' + esc(item.kind) + ' · ' + esc(item.reference) +
              (item.who ? ' · ' + esc(item.who) : '') +
              (item.counselor ? ' · ' + esc(item.counselor) : '') +
              ' · ' + esc(item.status) + '</span></li>';
          }).join('') + '</ul></section>';
      }).join('');
    } catch (err) {
      list.innerHTML = '<p class="form-error">' + esc(err.message) + '</p>';
    }
  }

  function initCalendar() {
    var from = $('calendar-from');
    var to = $('calendar-to');
    var today = new Date();
    function iso(date) { return date.toISOString().slice(0, 10); }
    if (from && !from.value) from.value = iso(today);
    if (to && !to.value) {
      var later = new Date(today.getTime() + 14 * 86400000);
      to.value = iso(later);
    }
    var button = $('calendar-load');
    if (button) button.addEventListener('click', loadCalendar);
    if (from) from.addEventListener('change', loadCalendar);
    if (to) to.addEventListener('change', loadCalendar);
  }

  /* --------------------------------------------------------------------- */
  /* Outbox                                                                 */
  /* --------------------------------------------------------------------- */

  async function loadOutbox() {
    var table = $('outbox-table');
    if (!table) return;
    var body = table.querySelector('tbody');
    try {
      var data = await api('/api/outbox');
      setText('outbox-summary', data.count + ' message' + (data.count === 1 ? '' : 's') + ' in the log');
      body.innerHTML = data.items.length ? data.items.map(function (item) {
        return '<tr><td data-label="Channel">' + esc(item.channel) + '</td>' +
          '<td data-label="Recipient">' + esc(item.recipient) + '</td>' +
          '<td data-label="Subject">' + esc(item.subject) + '</td>' +
          '<td data-label="Status"><span class="pill ' + (item.status === 'sent' ? 'ok' : item.status === 'failed' ? 'urgent' : '') + '">' +
          esc(item.status) + '</span></td>' +
          '<td data-label="Attempts">' + esc(item.attempts) + '</td>' +
          '<td data-label="Actions"><button class="btn ghost btn-sm" data-retry="' + item.id + '">Retry</button></td></tr>';
      }).join('') : '<tr><td colspan="6" class="empty">Nothing has been queued yet.</td></tr>';
    } catch (err) {
      body.innerHTML = '<tr><td colspan="6" class="empty">' + esc(err.message) + '</td></tr>';
    }
  }

  function initOutbox() {
    var flush = $('outbox-flush');
    if (flush) {
      flush.addEventListener('click', async function () {
        setMessage('outbox-ok', '');
        setMessage('outbox-error', '');
        try {
          var result = await api('/api/outbox/flush', { method: 'POST' });
          setMessage('outbox-ok', 'Sent ' + result.sent + ' · queued ' + result.queued + ' · failed ' + result.failed);
          loadOutbox();
        } catch (err) {
          setMessage('outbox-error', err.message, true);
        }
      });
    }
    var body = $('outbox-table') && $('outbox-table').querySelector('tbody');
    if (body) {
      body.addEventListener('click', async function (event) {
        var retry = event.target.closest('[data-retry]');
        if (!retry) return;
        try {
          await api('/api/outbox/' + retry.getAttribute('data-retry') + '/retry', { method: 'POST' });
          loadOutbox();
        } catch (err) {
          setMessage('outbox-error', err.message, true);
        }
      });
    }
  }


  /* --------------------------------------------------------------------- */
  /* Certificates                                                           */
  /* --------------------------------------------------------------------- */

  function renderBulk(result) {
    var list = $('bulk-results');
    if (!list) return;
    var rows = [];
    (result.issued || []).forEach(function (item) {
      rows.push('<li><strong>' + esc(item.serial) + '</strong> · ' + esc(item.reference) +
        '<span class="meta">issued</span></li>');
    });
    (result.ready || []).forEach(function (item) {
      rows.push('<li><strong>Ready</strong> · ' + esc(item.reference) +
        '<span class="meta">' + esc(item.student_name) + '</span></li>');
    });
    (result.skipped || []).forEach(function (item) {
      rows.push('<li><strong>Skipped</strong> · ' + esc(item.reference) +
        '<span class="meta">' + esc(item.reason) + '</span></li>');
    });
    list.innerHTML = rows.length ? rows.join('') : '<li class="case-empty">Nothing to report.</li>';
  }

  async function loadCertificates() {
    var list = $('issued-list');
    if (!list) return;
    try {
      var data = await api('/api/certificates');
      var items = (data.items || []).slice(0, 30);
      setText('issued-count', data.count + ' issued');
      list.innerHTML = items.length ? items.map(function (item) {
        return '<li><strong>' + esc(item.serial) + '</strong> · ' + esc(item.service_type) +
          '<span class="meta">' + esc(item.student_name) + ' · ' + esc(item.status) +
          ' · ' + esc(prettyDate(item.issued_at)) + '</span></li>';
      }).join('') : '<li class="case-empty">No certificate issued yet.</li>';
    } catch (err) {
      list.innerHTML = '<li class="case-empty">' + esc(err.message) + '</li>';
    }
  }

  function initCertificates() {
    var form = $('bulk-form');
    if (!form) return;
    function references() {
      return form.elements.references.value.split(/\r?\n/).map(function (line) {
        return line.trim();
      }).filter(Boolean);
    }
    async function run(issue) {
      setMessage('bulk-ok', '');
      setMessage('bulk-error', '');
      var refs = references();
      if (!refs.length) {
        setMessage('bulk-error', 'Paste at least one reference.', true);
        return;
      }
      try {
        var result = await api('/api/certificates/bulk', {
          method: 'POST',
          body: JSON.stringify({ references: refs, issue: issue })
        });
        renderBulk(result);
        setMessage('bulk-ok', result.dry_run
          ? 'Preview: ' + result.counts.ready + ' ready, ' + result.counts.skipped + ' skipped.'
          : 'Issued ' + result.counts.issued + ', skipped ' + result.counts.skipped + '.');
        if (!result.dry_run) loadCertificates();
      } catch (err) {
        setMessage('bulk-error', err.message, true);
      }
    }
    var preview = $('bulk-preview');
    if (preview) preview.addEventListener('click', function () { run(false); });
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      run(true);
    });
  }

  /* --------------------------------------------------------------------- */
  /* Users (admin)                                                          */
  /* --------------------------------------------------------------------- */

  var USERS = [];

  function renderUsers() {
    var body = $('users-table') && $('users-table').querySelector('tbody');
    if (!body) return;
    var query = (($('users-search') && $('users-search').value) || '').trim().toLowerCase();
    var rows = USERS.filter(function (item) {
      if (!query) return true;
      return [item.full_name, item.email, item.student_id, item.role, item.campus]
        .join(' ').toLowerCase().indexOf(query) !== -1;
    });
    setText('users-summary', rows.length + ' of ' + USERS.length + ' account' + (USERS.length === 1 ? '' : 's'));
    body.innerHTML = rows.length ? rows.map(function (item) {
      var roleOptions = ['student', 'counselor', 'admin', 'guardian'].map(function (role) {
        return '<option value="' + role + '"' + (item.role === role ? ' selected' : '') + '>' + role + '</option>';
      }).join('');
      var lifeOptions = ['active', 'graduating', 'graduated', 'transferred', 'withdrawn'].map(function (state) {
        return '<option value="' + state + '"' + (item.lifecycle === state ? ' selected' : '') + '>' + state + '</option>';
      }).join('');
      return '<tr><td data-label="Name">' + esc(item.full_name) + '<br><span class="muted">' + esc(item.student_id || '') + '</span></td>' +
        '<td data-label="Email">' + esc(item.email) + '</td>' +
        '<td data-label="Role"><select data-role-for="' + item.id + '" aria-label="Role">' + roleOptions + '</select></td>' +
        '<td data-label="Lifecycle"><select data-life-for="' + item.id + '" aria-label="Lifecycle">' + lifeOptions + '</select></td>' +
        '<td data-label="Campus"><div class="row-actions"><input data-campus-for="' + item.id + '" value="' + esc(item.campus || '') + '" placeholder="Campus" aria-label="Campus">' +
        '<button class="btn ghost btn-sm" data-save-campus="' + item.id + '">Save</button></div></td>' +
        '<td data-label="Actions"><div class="row-actions">' +
        '<button class="btn ghost btn-sm" data-reset-link="' + item.id + '">Reset link</button>' +
        '<button class="btn ghost btn-sm" data-deactivate="' + item.id + '">Deactivate</button></div></td></tr>';
    }).join('') : '<tr><td colspan="6" class="empty">No account matches that search.</td></tr>';
  }

  async function loadUsers() {
    try {
      var data = await api('/api/admin/users');
      USERS = data.items || [];
      renderUsers();
    } catch (err) {
      setMessage('users-error', err.message, true);
    }
  }

  function initUsers() {
    var form = $('user-form');
    if (form) {
      form.addEventListener('submit', async function (event) {
        event.preventDefault();
        setMessage('users-ok', '');
        setMessage('users-error', '');
        try {
          await api('/api/admin/users', {
            method: 'POST',
            body: JSON.stringify({
              full_name: form.elements.full_name.value.trim(),
              email: form.elements.email.value.trim(),
              password: form.elements.password.value,
              role: form.elements.role.value,
              student_id: form.elements.student_id.value.trim(),
              program: form.elements.program.value.trim(),
              campus: form.elements.campus.value.trim()
            })
          });
          setMessage('users-ok', 'Account created.');
          form.reset();
          loadUsers();
        } catch (err) {
          setMessage('users-error', err.message, true);
        }
      });
    }

    var search = $('users-search');
    if (search) search.addEventListener('input', renderUsers);

    var body = $('users-table') && $('users-table').querySelector('tbody');
    if (!body) return;

    body.addEventListener('change', async function (event) {
      var roleSelect = event.target.closest('[data-role-for]');
      var lifeSelect = event.target.closest('[data-life-for]');
      try {
        if (roleSelect) {
          await api('/api/admin/users/' + roleSelect.getAttribute('data-role-for') + '/role', {
            method: 'POST', body: JSON.stringify({ role: roleSelect.value })
          });
          setMessage('users-ok', 'Role updated.');
          loadUsers();
        }
        if (lifeSelect) {
          await api('/api/admin/users/' + lifeSelect.getAttribute('data-life-for') + '/lifecycle', {
            method: 'POST', body: JSON.stringify({ lifecycle: lifeSelect.value })
          });
          setMessage('users-ok', 'Lifecycle updated.');
          loadUsers();
        }
      } catch (err) {
        setMessage('users-error', err.message, true);
      }
    });

    body.addEventListener('click', async function (event) {
      var save = event.target.closest('[data-save-campus]');
      var reset = event.target.closest('[data-reset-link]');
      var deactivate = event.target.closest('[data-deactivate]');
      try {
        if (save) {
          var id = save.getAttribute('data-save-campus');
          var input = body.querySelector('[data-campus-for="' + id + '"]');
          await api('/api/admin/users/' + id + '/campus', {
            method: 'POST', body: JSON.stringify({ campus: input.value.trim() })
          });
          setMessage('users-ok', 'Campus updated.');
          loadUsers();
        }
        if (reset) {
          var result = await api('/api/admin/users/' + reset.getAttribute('data-reset-link') + '/reset-link', {
            method: 'POST'
          });
          setMessage('users-ok', 'Reset link (30 min): ' + result.reset_url);
        }
        if (deactivate) {
          if (!window.confirm('Deactivate this account? The person cannot sign in afterwards.')) return;
          await api('/api/admin/users/' + deactivate.getAttribute('data-deactivate') + '/deactivate', {
            method: 'POST'
          });
          setMessage('users-ok', 'Account deactivated.');
          loadUsers();
        }
      } catch (err) {
        setMessage('users-error', err.message, true);
      }
    });
  }


  /* --------------------------------------------------------------------- */
  /* Integrations (admin)                                                   */
  /* --------------------------------------------------------------------- */

  async function loadIntegrations() {
    try {
      var results = await Promise.all([
        api('/api/admin/api-keys'),
        api('/api/admin/webhooks'),
        api('/api/admin/webhook-deliveries')
      ]);
      var keys = results[0].items || [];
      var hooks = results[1].items || [];
      var deliveries = results[2].items || [];

      setText('keys-count', keys.length + ' key' + (keys.length === 1 ? '' : 's'));
      var keyList = $('key-list');
      if (keyList) {
        keyList.innerHTML = keys.length ? keys.map(function (item) {
          return '<li><strong>' + esc(item.name) + '</strong> · ' + esc(item.prefix) + '…' +
            '<span class="meta">' + esc(item.scopes) + ' · ' + (item.revoked_at ? 'revoked' : 'active') +
            (item.last_used_at ? ' · used ' + esc(item.last_used_at) : '') + '</span>' +
            (item.revoked_at ? '' : '<button class="btn ghost btn-sm" data-revoke-key="' + item.id + '">Revoke</button>') +
            '</li>';
        }).join('') : '<li class="case-empty">No API key yet.</li>';
      }

      setText('hooks-count', hooks.length + ' endpoint' + (hooks.length === 1 ? '' : 's'));
      var hookList = $('hook-list');
      if (hookList) {
        hookList.innerHTML = hooks.length ? hooks.map(function (item) {
          return '<li><strong>' + esc(item.url) + '</strong>' +
            '<span class="meta">' + esc(item.events) + ' · ' + (item.active ? 'active' : 'inactive') + '</span>' +
            '<button class="btn ghost btn-sm" data-test-hook="' + item.id + '">Send test</button></li>';
        }).join('') : '<li class="case-empty">No endpoint registered.</li>';
      }

      setText('deliveries-count', deliveries.length + ' recent');
      var deliveryList = $('delivery-list');
      if (deliveryList) {
        deliveryList.innerHTML = deliveries.length ? deliveries.slice(0, 40).map(function (item) {
          return '<li><strong>' + esc(item.event) + '</strong> · ' + esc(item.reference || '—') +
            '<span class="meta">' + esc(item.status) + ' · attempts ' + esc(item.attempts) +
            (item.last_error ? ' · ' + esc(item.last_error) : '') + '</span></li>';
        }).join('') : '<li class="case-empty">No delivery yet.</li>';
      }
    } catch (err) {
      setMessage('key-error', err.message, true);
    }
  }

  function initIntegrations() {
    var keyForm = $('key-form');
    if (keyForm) {
      keyForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        setMessage('key-ok', '');
        setMessage('key-error', '');
        var scopes = [];
        if (keyForm.elements.read_requests.checked) scopes.push('read:requests');
        if (keyForm.elements.write_status.checked) scopes.push('write:status');
        if (keyForm.elements.read_documents.checked) scopes.push('read:documents');
        try {
          var created = await api('/api/admin/api-keys', {
            method: 'POST',
            body: JSON.stringify({ name: keyForm.elements.name.value.trim(), scopes: scopes })
          });
          setMessage('key-ok', 'Copy this key now: ' + created.key);
          keyForm.reset();
          loadIntegrations();
        } catch (err) {
          setMessage('key-error', err.message, true);
        }
      });
    }

    var hookForm = $('hook-form');
    if (hookForm) {
      hookForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        setMessage('hook-ok', '');
        setMessage('hook-error', '');
        try {
          var created = await api('/api/admin/webhooks', {
            method: 'POST',
            body: JSON.stringify({
              url: hookForm.elements.url.value.trim(),
              events: hookForm.elements.events.value.split(',').map(function (part) { return part.trim(); }).filter(Boolean)
            })
          });
          setMessage('hook-ok', 'Signing secret (copy now): ' + created.secret);
          hookForm.reset();
          loadIntegrations();
        } catch (err) {
          setMessage('hook-error', err.message, true);
        }
      });
    }

    var keyList = $('key-list');
    if (keyList) {
      keyList.addEventListener('click', async function (event) {
        var revoke = event.target.closest('[data-revoke-key]');
        if (!revoke) return;
        try {
          await api('/api/admin/api-keys/' + revoke.getAttribute('data-revoke-key') + '/revoke', { method: 'POST' });
          loadIntegrations();
        } catch (err) {
          setMessage('key-error', err.message, true);
        }
      });
    }

    var hookList = $('hook-list');
    if (hookList) {
      hookList.addEventListener('click', async function (event) {
        var test = event.target.closest('[data-test-hook]');
        if (!test) return;
        try {
          await api('/api/admin/webhooks/' + test.getAttribute('data-test-hook') + '/test', { method: 'POST' });
          setMessage('hook-ok', 'Test delivery queued. Press Run webhook delivery.');
          loadIntegrations();
        } catch (err) {
          setMessage('hook-error', err.message, true);
        }
      });
    }

    var flush = $('webhook-flush');
    if (flush) {
      flush.addEventListener('click', async function () {
        try {
          var result = await api('/api/admin/webhook-deliveries/flush', { method: 'POST' });
          setMessage('hook-ok', 'Sent ' + result.sent + ' · queued ' + result.queued + ' · failed ' + result.failed);
          loadIntegrations();
        } catch (err) {
          setMessage('hook-error', err.message, true);
        }
      });
    }
  }


  /* --------------------------------------------------------------------- */
  /* Language                                                              */
  /* --------------------------------------------------------------------- */

  var NAV_KEYS = {
    dashboard: 'overview', new: 'new_request', casework: 'casework',
    queue: 'queue', insights: 'insights', activity: 'activity',
    approvals: 'approvals', calendar: 'calendar', certificates: 'certificates',
    users: 'users', integrations: 'integrations', outbox: 'outbox',
    settings: 'settings', records: 'records'
  };

  function setNavLabel(button, text) {
    var icon = button.querySelector('.nav-icon');
    Array.prototype.slice.call(button.childNodes).forEach(function (node) {
      if (node.nodeType === 3 && node.textContent.trim()) {
        node.textContent = ' ' + text + ' ';
      }
    });
    if (!icon) return;
  }

  async function applyLanguage() {
    try {
      var data = await api('/api/i18n');
      var strings = data.strings || {};
      if (!Object.keys(strings).length) return;
      Object.keys(NAV_KEYS).forEach(function (view) {
        var button = document.querySelector('.nav-item[data-view="' + view + '"]');
        if (button && strings[NAV_KEYS[view]]) setNavLabel(button, strings[NAV_KEYS[view]]);
      });
      var requestsButton = document.querySelector('.nav-item[data-view="requests"]');
      if (requestsButton) {
        setNavLabel(requestsButton, STAFF ? strings.requests : strings.my_requests);
      }
      Object.keys(NAV_KEYS).forEach(function (view) {
        var heading = document.querySelector('#view-' + view + ' .view-head h1');
        if (heading && heading.id !== 'greeting' && strings[NAV_KEYS[view]]) {
          heading.textContent = strings[NAV_KEYS[view]];
        }
      });
      var links = {
        '/monitor': strings.monitor,
        '/kiosk': strings.kiosk,
        '/status': strings.status,
        '/verify': strings.verify
      };
      Object.keys(links).forEach(function (href) {
        var link = document.querySelector('a.nav-item[href="' + href + '"]');
        if (link && links[href]) setNavLabel(link, links[href]);
      });
      var callNext = $('call-next');
      if (callNext && strings.call_next) callNext.textContent = strings.call_next;
      var refresh = $('refresh-requests');
      if (refresh && strings.refresh) refresh.textContent = strings.refresh;
      var exportLink = document.querySelector('#view-requests a[href^="/api/export"]');
      if (exportLink && strings.export_csv) exportLink.textContent = strings.export_csv;
      var search = $('search-input');
      if (search && strings.search) search.setAttribute('placeholder', strings.search);
    } catch (err) {
      /* labels stay in English when the dictionary cannot load */
    }
  }

  function initLanguage() {
    var toggle = $('lang-toggle');
    if (!toggle) return;
    toggle.addEventListener('click', async function () {
      var next = toggle.textContent.trim() === 'FIL' ? 'fil' : 'en';
      try {
        await api('/api/profile/language', {
          method: 'POST', body: JSON.stringify({ language: next })
        });
        window.location.reload();
      } catch (err) {
        toast(err.message, 'error');
      }
    });
  }

  async function loadOfficeSettings() {
    if (!ADMIN) return;
    var form = $('office-form');
    if (!form) return;
    try {
      var data = await api('/api/admin/settings');
      form.elements.brand_name.value = data.brand_name || '';
      form.elements.office_hours.value = data.office_hours || '';
      form.elements.support_email.value = data.support_email || '';
      form.elements.sla_hours.value = data.sla_hours || '';
      var fees = data.fees || {};
      form.elements.fee_good_moral.value = fees['Good Moral Certificate'] || '';
      form.elements.fee_enrollment.value = fees['Certificate of Enrollment'] || '';
      form.elements.fee_grades.value = fees['Certificate of Grades'] || '';
    } catch (err) {
      setMessage('office-error', err.message, true);
    }
  }

  function initOfficeSettings() {
    var form = $('office-form');
    if (!form) return;
    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      setMessage('office-ok', '');
      setMessage('office-error', '');
      try {
        await api('/api/admin/settings', {
          method: 'PUT',
          body: JSON.stringify({
            brand_name: form.elements.brand_name.value.trim(),
            office_hours: form.elements.office_hours.value.trim(),
            support_email: form.elements.support_email.value.trim(),
            sla_hours: form.elements.sla_hours.value,
            fees: {
              'Good Moral Certificate': form.elements.fee_good_moral.value,
              'Certificate of Enrollment': form.elements.fee_enrollment.value,
              'Certificate of Grades': form.elements.fee_grades.value
            }
          })
        });
        setMessage('office-ok', 'Office settings saved. Reload to see the new brand name.');
        loadOfficeSettings();
      } catch (err) {
        setMessage('office-error', err.message, true);
      }
    });
  }

  /* --------------------------------------------------------------------- */
  /* Queue                                                                  */
  /* --------------------------------------------------------------------- */

  function renderLane(targetId, rows, countId) {
    var list = $(targetId);
    if (!list) return;
    setText(countId, rows.length + ' waiting');
    if (!rows.length) {
      list.innerHTML = '<li class="empty">Empty — no one is waiting here.</li>';
      return;
    }
    list.innerHTML = rows.map(function (row, index) {
      return '<li><span class="lane-pos">' + (index + 1) + '</span>' +
        '<code>' + esc(row.queue_no) + '</code>' +
        '<span class="lane-service">' + esc(row.service_type) + '</span>' +
        '<span class="who">' + esc(row.student_name) + '</span>' +
        priorityPill(row) + '</li>';
    }).join('');
  }

  function renderQueue() {
    var queue = state.queue || { priority_lane: [], routine_lane: [], waiting_total: 0 };
    setText('queue-total', queue.waiting_total + ' waiting · ' +
      (queue.priority_lane.length) + ' priority · ' + queue.routine_lane.length + ' routine');
    renderLane('priority-lane', queue.priority_lane || [], 'priority-lane-count');
    renderLane('routine-lane', queue.routine_lane || [], 'routine-lane-count');

    var estimates = $('queue-estimates');
    if (estimates) {
      var avg = (state.dashboard && state.dashboard.average_serve_hours) || 0;
      var minutes = Math.max(10, Math.round((avg || 0.5) * 60));
      var lane = (queue.priority_lane || []).concat(queue.routine_lane || []);
      estimates.innerHTML = lane.length
        ? lane.slice(0, 6).map(function (row, index) {
            return '<li><span>' + esc(row.queue_no) + ' — ' + esc(row.service_type) + '</span><strong>' +
              (index === 0 ? 'next' : '~' + (index * minutes) + ' min') + '</strong></li>';
          }).join('')
        : '<li class="empty">No one is waiting.</li>';
    }
  }

  async function callNext(button) {
    var label = button.textContent;
    button.disabled = true;
    button.textContent = 'Calling…';
    setMessage('queue-error', '');
    setMessage('queue-ok', '');
    try {
      var result = await api('/api/queue/call-next', { method: 'POST' });
      toast(result.message + ' ' + result.record.student_name + ' — ' + result.record.service_type + '.');
      setMessage('queue-ok', result.message + ' ' + result.record.student_name + ' — ' + result.record.service_type + '.');
      await loadState();
      await loadAudit();
      await refreshDashboard();
    } catch (err) {
      toast(err.message, 'error');
      setMessage('queue-error', err.message, true);
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  }

  function initQueue() {
    var call = $('call-next');
    if (call) call.addEventListener('click', function () { callNext(call); });
    var dash = $('dash-call-next');
    if (dash) dash.addEventListener('click', function () { callNext(dash); });
  }

  /* --------------------------------------------------------------------- */
  /* Status changes                                                         */
  /* --------------------------------------------------------------------- */

  async function changeStatus(reference, status, button) {
    var payload = { status: status };
    if (status === 'Scheduled') {
      payload.scheduled_date = tomorrow();
      payload.scheduled_time = '09:00 AM';
      payload.counselor = (state.requests.filter(function (row) { return row.reference === reference; })[0] || {}).counselor || 'Guidance Staff';
    }
    if (button) button.disabled = true;
    try {
      var result = await api('/api/requests/' + encodeURIComponent(reference) + '/status', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      toast(result.message);
      setMessage('queue-ok', result.message);
      if (!$('drawer').hidden) closeDrawer();
      await loadState();
      await loadAudit();
      await refreshDashboard();
    } catch (err) {
      toast(err.message, 'error');
      setMessage('queue-error', err.message, true);
      if (button) button.disabled = false;
    }
  }

  /* --------------------------------------------------------------------- */
  /* Insights, activity, benchmark                                          */
  /* --------------------------------------------------------------------- */

  async function loadSummary() {
    try {
      var data = await api('/api/summary');
      var hash = data.hash || {};
      var stats = $('hash-stats');
      if (stats) {
        stats.innerHTML =
          '<li><span>Records indexed</span><strong>' + esc(hash.size) + '</strong></li>' +
          '<li><span>Buckets</span><strong>' + esc(hash.capacity) + '</strong></li>' +
          '<li><span>Longest chain</span><strong>' + esc(hash.longest_chain) + '</strong></li>' +
          '<li><span>Load factor</span><strong>' + esc(hash.load_factor) + '</strong></li>';
      }
      if ($('service-bars-2')) renderBars('service-bars-2', data.services || []);
    } catch (err) {
      var node = $('service-bars-2');
      if (node) node.innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
    }
  }

  async function loadAudit() {
    var list = $('audit-list');
    if (!list) return;
    try {
      var data = await api('/api/audit');
      list.innerHTML = (data.items || []).length
        ? data.items.map(function (item) {
            return '<li><time>' + esc(timeAgo(item.created_at)) + '</time><strong>' + esc(item.action) + '</strong>' +
              (item.reference ? ' <code>' + esc(item.reference) + '</code>' : '') +
              '<span class="muted">' + esc(item.detail || '') + ' · ' + esc(item.actor || '') + '</span></li>';
          }).join('')
        : '<li class="empty">No activity yet.</li>';
    } catch (err) {
      list.innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
    }
  }

  function initBenchmark() {
    var button = $('benchmark-btn');
    if (!button) return;
    button.addEventListener('click', async function () {
      button.disabled = true;
      button.textContent = 'Running…';
      try {
        var result = await api('/api/benchmark');
        $('benchmark-results').innerHTML =
          '<li><span>Records</span><strong>' + esc(result.records) + '</strong></li>' +
          '<li><span>Hash lookup</span><strong>' + esc(result.hash_us) + ' µs</strong></li>' +
          '<li><span>Binary search</span><strong>' + esc(result.binary_us) + ' µs</strong></li>' +
          '<li><span>Linear scan</span><strong>' + esc(result.linear_us) + ' µs</strong></li>' +
          '<li><span>Speedup</span><strong>' + esc(result.speedup) + '×</strong></li>';
        renderBenchmarkChart(result);
        toast('Benchmark finished on ' + result.records + ' records.');
      } catch (err) {
        $('benchmark-results').innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
      } finally {
        button.disabled = false;
        button.textContent = 'Run DSA benchmark';
      }
    });
  }

  function renderBenchmarkChart(result) {
    var box = $('benchmark-chart');
    if (!box) return;
    var values = [
      { label: 'Hash', value: result.hash_us },
      { label: 'Binary', value: result.binary_us },
      { label: 'Linear', value: result.linear_us }
    ];
    var max = Math.max.apply(null, values.map(function (item) { return Number(item.value) || 0; })) || 1;
    box.hidden = false;
    box.innerHTML = '<ul class="mini-bars">' + values.map(function (item) {
      var width = Math.max(3, Math.round((item.value / max) * 100));
      return '<li><span>' + item.label + '</span><span class="bar-track"><span class="bar-fill" style="width:' + width + '%"></span></span><strong>' + item.value + ' µs</strong></li>';
    }).join('') + '</ul>';
  }

  /* --------------------------------------------------------------------- */
  /* Student request form                                                   */
  /* --------------------------------------------------------------------- */

  function initStudentForm() {
    var form = $('request-form');
    if (!form) return;
    var submitButton = $('submit-request');

    form.addEventListener('submit', async function (event) {
      event.preventDefault();
      setMessage('request-error', '');
      setMessage('request-ok', '');
      submitButton.disabled = true;
      submitButton.textContent = 'Submitting…';
      try {
        var payload = {
          service_type: $('service_type').value,
          concern: $('concern').value.trim(),
          days_to_deadline: Number($('days_to_deadline').value || 30),
          graduating: $('graduating').checked,
          crisis_flag: $('crisis_flag').checked
        };
        var result = await api('/api/requests', { method: 'POST', body: JSON.stringify(payload) });
        setMessage('request-ok', result.message + ' Triaged as ' + result.record.priority_label + ' (' + result.record.lane_label + ').');
        toast('Queue number ' + result.record.queue_no + ' — ' + result.record.priority_label + '.');
        form.reset();
        $('days_to_deadline').value = 7;
        await loadState();
        await refreshDashboard();
      } catch (err) {
        setMessage('request-error', err.message, true);
        toast(err.message, 'error');
      } finally {
        submitButton.disabled = false;
        submitButton.textContent = 'Submit request';
      }
    });
  }

  /* --------------------------------------------------------------------- */
  /* Command palette                                                        */
  /* --------------------------------------------------------------------- */

  function paletteItems() {
    var pages = [
      { label: 'Overview', kind: 'Page', action: function () { showView('dashboard'); } },
      { label: 'Requests', kind: 'Page', action: function () { showView('requests'); } }
    ];
    if (!STAFF) pages.push({ label: 'New request', kind: 'Page', action: function () { showView('new'); } });
    if (STAFF) {
      pages.push({ label: 'Queue', kind: 'Page', action: function () { showView('queue'); } });
      pages.push({ label: 'Insights', kind: 'Page', action: function () { showView('insights'); } });
      pages.push({ label: 'Activity', kind: 'Page', action: function () { showView('activity'); } });
    }
    return pages.concat(state.requests.map(function (row) {
      return {
        label: row.reference + ' · ' + row.service_type,
        hint: row.student_name + ' · ' + row.status,
        kind: 'Request',
        action: function () { openDrawer(row.reference); }
      };
    }));
  }

  function openPalette() {
    var scrim = $('palette-scrim');
    var input = $('palette-input');
    if (!scrim || !input) return;
    scrim.hidden = false;
    input.value = '';
    input.focus();
    paintPalette('');
  }

  function closePalette() {
    var scrim = $('palette-scrim');
    if (scrim) scrim.hidden = true;
  }

  function paintPalette(query) {
    var results = $('palette-results');
    var input = $('palette-input');
    var needle = query.trim().toLowerCase();
    var matches = paletteItems().filter(function (item) {
      return !needle || (item.label + ' ' + (item.hint || '')).toLowerCase().indexOf(needle) !== -1;
    }).slice(0, 8);

    results.innerHTML = matches.length
      ? matches.map(function (item, index) {
          return '<li data-index="' + index + '" class="' + (index === 0 ? 'is-first' : '') + '">' +
            '<span>' + esc(item.label) + '</span><small>' + esc(item.kind) + (item.hint ? ' · ' + esc(item.hint) : '') + '</small></li>';
        }).join('')
      : '<li class="empty">No match. Try a reference like GR-2026-0001.</li>';

    results._matches = matches;
    results._active = 0;
  }

  function initPalette() {
    var scrim = $('palette-scrim');
    var input = $('palette-input');
    var results = $('palette-results');
    if (!scrim || !input) return;

    input.addEventListener('input', function () { paintPalette(input.value); });
    input.addEventListener('keydown', function (event) {
      var matches = results._matches || [];
      if (event.key === 'Enter') {
        event.preventDefault();
        var choice = matches[results._active || 0];
        if (choice) { closePalette(); choice.action(); }
      }
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        results._active = Math.min(matches.length - 1, (results._active || 0) + 1);
        $$('li', results).forEach(function (li, index) { li.classList.toggle('is-first', index === results._active); });
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        results._active = Math.max(0, (results._active || 0) - 1);
        $$('li', results).forEach(function (li, index) { li.classList.toggle('is-first', index === results._active); });
      }
    });
    results.addEventListener('click', function (event) {
      var li = event.target.closest('li[data-index]');
      if (!li) return;
      var choice = (results._matches || [])[Number(li.getAttribute('data-index'))];
      if (choice) { closePalette(); choice.action(); }
    });
    scrim.addEventListener('click', function (event) {
      if (event.target === scrim) closePalette();
    });
  }

  /* --------------------------------------------------------------------- */
  /* Data loading                                                           */
  /* --------------------------------------------------------------------- */

  async function loadState() {
    try {
      var data = await api('/api/state');
      state.requests = data.requests || [];
      state.counts = data.counts || {};
      state.queue = data.queue || { priority_lane: [], routine_lane: [], waiting_total: 0 };
      state.loaded = true;
      if (STAFF) staffKpis();
      renderTable();
      renderQueue();
      if (!STAFF && state.dashboard) studentKpis(state.dashboard);
    } catch (err) {
      var body = $('requests-table') && $('requests-table').querySelector('tbody');
      if (body) body.innerHTML = '<tr><td colspan="9" class="empty">Could not load requests. ' + esc(err.message) + '</td></tr>';
      setMessage('requests-error', err.message, true);
    }
  }

  function initKpiClicks() {
    $$('#kpi-grid .kpi-card').forEach(function (card) {
      card.addEventListener('click', function () {
        var filter = card.getAttribute('data-filter');
        if (filter === 'waiting') {
          state.filter.status = 'New';
          state.filter.priority = 'all';
        } else if (filter === 'priority_1') {
          state.filter.status = 'all';
          state.filter.priority = '1';
        } else {
          state.filter.status = filter;
          state.filter.priority = 'all';
        }
        showView('requests');
        renderTable();
      });
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    initTheme();
    initShell();
    initNotificationBar();
    initGreeting();
    initStudentForm();
    initTable();
    initQueue();
    initBenchmark();
    initDrawer();
    initPalette();
    initCasework();
    initRecords();
    initSettings();
    initApprovals();
    initCalendar();
    initOutbox();
    initCertificates();
    initUsers();
    initIntegrations();
    initLanguage();
    initOfficeSettings();
    applyLanguage();
    loadOfficeSettings();
    initKpiClicks();
    initFeed();
    loadNotices();
    loadState();
    refreshDashboard();
    if (STAFF) loadAudit();
    setInterval(function () {
      if (!document.hidden) { loadState(); refreshDashboard(); }
    }, 5000);
    if (STAFF) {
      setInterval(function () {
        if (!document.hidden) loadAudit();
      }, 15000);
    }
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) { loadState(); refreshDashboard(); }
    });
  });
})();
