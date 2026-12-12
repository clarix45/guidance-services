/* Student Guidance Services — front-end controller.
 *
 * One file for both roles. The server decides what data arrives; this file only
 * renders it. Every list has a loading, empty, and error state so the console
 * never shows a silent blank screen.
 */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };

  function esc(value) {
    return String(value === null || value === undefined ? '' : value).replace(/[&<>"']/g, function (char) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char];
    });
  }

  async function api(path, options) {
    var config = Object.assign({ headers: { 'Content-Type': 'application/json' } }, options || {});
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
    if (node) node.textContent = text;
  }

  function setMessage(id, text, isError) {
    var node = $(id);
    if (!node) return;
    node.textContent = text || '';
    node.className = isError ? 'form-error' : 'form-ok';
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
    var then = new Date(value.replace(' ', 'T'));
    if (isNaN(then.getTime())) return value;
    var seconds = Math.max(0, Math.floor((Date.now() - then.getTime()) / 1000));
    if (seconds < 60) return 'just now';
    if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago';
    if (seconds < 86400) return Math.floor(seconds / 3600) + 'h ago';
    return Math.floor(seconds / 86400) + 'd ago';
  }

  /* --------------------------------------------------------------------- */
  /* Notification bar                                                       */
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
    setInterval(refresh, 5000);
  }

  /* --------------------------------------------------------------------- */
  /* Student view                                                           */
  /* --------------------------------------------------------------------- */

  function initStudent() {
    var form = $('request-form');
    if (!form) return;

    var tableBody = $('student-table').querySelector('tbody');
    var submitButton = $('submit-request');

    function render(rows) {
      if (!rows.length) {
        tableBody.innerHTML = '<tr><td colspan="7" class="empty">No requests yet. Your first request will appear here with a queue number.</td></tr>';
        return;
      }
      tableBody.innerHTML = rows.map(function (row) {
        var schedule = row.scheduled_date
          ? esc(row.scheduled_date) + (row.scheduled_time ? ' · ' + esc(row.scheduled_time) : '')
          : '—';
        return '<tr>' +
          '<td><code>' + esc(row.reference) + '</code></td>' +
          '<td><code>' + esc(row.queue_no) + '</code></td>' +
          '<td>' + esc(row.service_type) + '</td>' +
          '<td>' + priorityPill(row) + '</td>' +
          '<td>' + statusPill(row.status) + '</td>' +
          '<td>' + schedule + '</td>' +
          '<td>' + esc(timeAgo(row.created_at)) + '</td>' +
          '</tr>';
      }).join('');
    }

    async function load() {
      try {
        var data = await api('/api/state');
        var rows = data.requests || [];
        render(rows);
        setText('student-count', rows.length + ' request' + (rows.length === 1 ? '' : 's'));
      } catch (err) {
        tableBody.innerHTML = '<tr><td colspan="7" class="empty">Could not load your requests. ' + esc(err.message) + '</td></tr>';
      }
    }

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
          crisis_flag: $('crisis_flag').checked,
        };
        var result = await api('/api/requests', { method: 'POST', body: JSON.stringify(payload) });
        setMessage('request-ok', result.message + ' Triaged as ' + result.record.priority_label + ' (' + result.record.lane_label + ').');
        form.reset();
        $('days_to_deadline').value = 7;
        await load();
      } catch (err) {
        setMessage('request-error', err.message, true);
      } finally {
        submitButton.disabled = false;
        submitButton.textContent = 'Submit request';
      }
    });

    load();
    setInterval(load, 5000);
  }

  /* --------------------------------------------------------------------- */
  /* Staff view                                                             */
  /* --------------------------------------------------------------------- */

  function initStaff() {
    var tableBody = $('staff-table').querySelector('tbody');
    if (!tableBody) return;

    var currentRows = [];
    var searchActive = false;

    var transitions = {
      'New': [{ label: 'Start review', status: 'In Review', kind: 'primary' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
      'In Review': [{ label: 'Schedule', status: 'Scheduled', kind: 'primary' }, { label: 'Complete', status: 'Completed', kind: 'ghost' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
      'Scheduled': [{ label: 'Complete', status: 'Completed', kind: 'primary' }, { label: 'Cancel', status: 'Cancelled', kind: 'ghost' }],
      'Completed': [{ label: 'Reopen', status: 'New', kind: 'ghost' }],
      'Cancelled': [{ label: 'Reopen', status: 'New', kind: 'ghost' }]
    };

    function tomorrow() {
      var date = new Date();
      date.setDate(date.getDate() + 1);
      return date.toISOString().slice(0, 10);
    }

    function renderTable(rows) {
      if (!rows.length) {
        tableBody.innerHTML = '<tr><td colspan="7" class="empty">No requests yet.</td></tr>';
        return;
      }
      tableBody.innerHTML = rows.map(function (row) {
        var actions = (transitions[row.status] || []).map(function (action) {
          return '<button class="btn ' + action.kind + '" data-ref="' + esc(row.reference) + '" data-status="' + esc(action.status) + '">' + esc(action.label) + '</button>';
        }).join(' ');
        return '<tr>' +
          '<td><code>' + esc(row.reference) + '</code><br><span class="muted">' + esc(row.queue_no) + '</span></td>' +
          '<td>' + esc(row.student_name) + '<br><span class="muted">' + esc(row.student_id) + (row.program ? ' · ' + esc(row.program) : '') + '</span></td>' +
          '<td>' + esc(row.service_type) + '</td>' +
          '<td>' + priorityPill(row) + '<br><span class="muted">' + esc(row.priority_label) + '</span></td>' +
          '<td>' + statusPill(row.status) + '</td>' +
          '<td>' + (row.counselor ? esc(row.counselor) : '—') + '</td>' +
          '<td class="row-actions">' + actions + '</td>' +
          '</tr>';
      }).join('');
    }

    function renderLane(targetId, rows) {
      var list = $(targetId);
      if (!rows.length) {
        list.innerHTML = '<li class="empty">Empty</li>';
        return;
      }
      list.innerHTML = rows.map(function (row) {
        return '<li><code>' + esc(row.queue_no) + '</code> ' + esc(row.service_type) +
          ' <span class="who">— ' + esc(row.student_name) + ' · ' + esc(row.priority_label) + '</span></li>';
      }).join('');
    }

    function renderKpis(state) {
      var queue = state.queue || { priority_lane: [], routine_lane: [], waiting_total: 0 };
      var counts = state.counts || {};
      setText('kpi-waiting', queue.waiting_total || 0);
      setText('kpi-urgent', counts.priority_1 || 0);
      setText('kpi-scheduled', counts['Scheduled'] || 0);
      setText('kpi-completed', counts['Completed'] || 0);
      setText('queue-total', queue.waiting_total + ' waiting');
      renderLane('priority-lane', queue.priority_lane || []);
      renderLane('routine-lane', queue.routine_lane || []);
    }

    async function loadSummary() {
      try {
        var data = await api('/api/summary');
        var max = Math.max.apply(null, [1].concat((data.services || []).map(function (item) { return item.total; })));
        $('service-bars').innerHTML = (data.services || []).length
          ? data.services.map(function (item) {
              var width = Math.round((item.total / max) * 100);
              return '<li><span>' + esc(item.service) + '</span>' +
                '<span class="bar-track"><span class="bar-fill" style="width:' + width + '%"></span></span>' +
                '<span class="bar-count">' + item.total + '</span></li>';
            }).join('')
          : '<li class="empty">No requests yet.</li>';

        var hash = data.hash || {};
        $('hash-stats').innerHTML =
          '<li><span>Records indexed</span><strong>' + esc(hash.size) + '</strong></li>' +
          '<li><span>Buckets</span><strong>' + esc(hash.capacity) + '</strong></li>' +
          '<li><span>Longest chain</span><strong>' + esc(hash.longest_chain) + '</strong></li>' +
          '<li><span>Load factor</span><strong>' + esc(hash.load_factor) + '</strong></li>';
      } catch (err) {
        $('service-bars').innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
      }
    }

    async function loadAudit() {
      try {
        var data = await api('/api/audit');
        $('audit-list').innerHTML = (data.items || []).length
          ? data.items.map(function (item) {
              return '<li><time>' + esc(timeAgo(item.created_at)) + '</time> <strong>' + esc(item.action) + '</strong> ' +
                esc(item.reference || '') + ' <span class="muted">' + esc(item.detail || '') + '</span></li>';
            }).join('')
          : '<li class="empty">No activity yet.</li>';
      } catch (err) {
        $('audit-list').innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
      }
    }

    async function load() {
      try {
        var state = await api('/api/state');
        currentRows = state.requests || [];
        if (!searchActive) renderTable(currentRows);
        renderKpis(state);
      } catch (err) {
        tableBody.innerHTML = '<tr><td colspan="7" class="empty">Could not load requests. ' + esc(err.message) + '</td></tr>';
      }
    }

    $('call-next').addEventListener('click', async function () {
      setMessage('queue-error', '');
      setMessage('queue-ok', '');
      var button = $('call-next');
      button.disabled = true;
      try {
        var result = await api('/api/queue/call-next', { method: 'POST' });
        setMessage('queue-ok', result.message + ' ' + result.record.student_name + ' — ' + result.record.service_type + '.');
        await load();
        await loadAudit();
      } catch (err) {
        setMessage('queue-error', err.message, true);
      } finally {
        button.disabled = false;
      }
    });

    tableBody.addEventListener('click', async function (event) {
      var button = event.target.closest('button[data-ref]');
      if (!button) return;
      var reference = button.getAttribute('data-ref');
      var status = button.getAttribute('data-status');
      var body = { status: status };
      if (status === 'Scheduled') {
        body.scheduled_date = tomorrow();
        body.scheduled_time = '09:00 AM';
      }
      button.disabled = true;
      try {
        var result = await api('/api/requests/' + encodeURIComponent(reference) + '/status', {
          method: 'POST',
          body: JSON.stringify(body)
        });
        setMessage('queue-ok', result.message);
        searchActive = false;
        await load();
        await loadAudit();
        await loadSummary();
      } catch (err) {
        setMessage('queue-error', err.message, true);
        button.disabled = false;
      }
    });

    $('search-btn').addEventListener('click', async function () {
      var query = $('search-input').value.trim();
      if (!query) { searchActive = false; renderTable(currentRows); return; }
      try {
        var data = await api('/api/search?q=' + encodeURIComponent(query));
        searchActive = true;
        renderTable(data.items || []);
        setMessage('queue-error', (data.items || []).length ? '' : 'No match for "' + query + '". Try the reference or student ID.');
        if (!(data.items || []).length) setMessage('queue-error', 'No match for "' + query + '". Try the reference or student ID.', true);
      } catch (err) {
        setMessage('queue-error', err.message, true);
      }
    });

    $('search-input').addEventListener('keydown', function (event) {
      if (event.key === 'Enter') { event.preventDefault(); $('search-btn').click(); }
      if (event.key === 'Escape') {
        $('search-input').value = '';
        searchActive = false;
        renderTable(currentRows);
      }
    });

    $('benchmark-btn').addEventListener('click', async function () {
      var button = $('benchmark-btn');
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
      } catch (err) {
        $('benchmark-results').innerHTML = '<li class="empty">' + esc(err.message) + '</li>';
      } finally {
        button.disabled = false;
        button.textContent = 'Run DSA benchmark';
      }
    });

    load();
    loadSummary();
    loadAudit();
    setInterval(load, 5000);
    setInterval(loadAudit, 15000);
  }

  document.addEventListener('DOMContentLoaded', function () {
    initNotificationBar();
    initStudent();
    initStaff();
  });
})();
