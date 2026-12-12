/* Reflection Library — fifty guided prompts.
 *
 * Self-contained: it never touches the request/queue logic in app.js. Students
 * browse, write, and optionally share. Staff see only shared notes.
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

  function moodLabel(mood) {
    return { lighter: 'Lighter', same: 'About the same', heavier: 'Heavier' }[mood] || '';
  }

  function renderChips(target, categories, active, onPick) {
    if (!target) return;
    var totalCount = categories.reduce(function (sum, item) { return sum + Number(item.count || 0); }, 0);
    var chips = [{ key: 'all', label: 'All', count: totalCount }].concat(categories);
    target.innerHTML = chips.map(function (item) {
      var cls = 'chip' + (item.key === active ? ' active' : '');
      return '<button type="button" class="' + cls + '" data-category="' + esc(item.key) + '">' +
        esc(item.label) + ' <span>' + esc(item.count) + '</span></button>';
    }).join('');
    target.querySelectorAll('.chip').forEach(function (chip) {
      chip.addEventListener('click', function () { onPick(chip.getAttribute('data-category')); });
    });
  }

  /* --------------------------------------------------------------------- */
  /* Student                                                               */
  /* --------------------------------------------------------------------- */

  function initStudentLibrary() {
    var list = $('prompt-list');
    if (!list) return;

    var chipHost = $('reflect-categories');
    var searchInput = $('prompt-search');
    var countLabel = $('reflect-count');
    var titleNode = $('compose-title');
    var questionNode = $('compose-question');
    var deeperNode = $('compose-deeper');
    var bodyNode = $('reflection-body');
    var shareNode = $('reflection-share');
    var moodNode = $('reflection-mood');
    var saveButton = $('reflection-save');
    var errorNode = $('reflection-error');
    var okNode = $('reflection-ok');
    var savedList = $('reflection-list');

    var state = { category: 'all', query: '', prompts: [], selected: null };

    function setMessage(node, text, isError) {
      if (!node) return;
      node.textContent = text || '';
      node.className = isError ? 'form-error' : 'form-ok';
    }

    function renderPrompts() {
      var items = state.prompts;
      countLabel.textContent = items.length + ' of 50 prompts';
      if (!items.length) {
        list.innerHTML = '<p class="empty">No prompt matches “' + esc(state.query) + '”. Try a word like “sleep”, “grades”, or “family”.</p>';
        return;
      }
      list.innerHTML = items.map(function (prompt) {
        var selected = state.selected && state.selected.id === prompt.id ? ' selected' : '';
        return '<button type="button" class="prompt-card' + selected + '" data-prompt="' + esc(prompt.id) + '">' +
          '<span class="prompt-meta">' + esc(prompt.id) + ' · ' + esc(prompt.service) + '</span>' +
          '<strong>' + esc(prompt.title) + '</strong>' +
          '<span class="prompt-question">' + esc(prompt.question) + '</span>' +
          '<span class="prompt-tags">' + prompt.tags.map(function (tag) {
            return '<em>' + esc(tag) + '</em>';
          }).join('') + '</span>' +
          '</button>';
      }).join('');
    }

    function selectPrompt(id) {
      var prompt = state.prompts.filter(function (item) { return item.id === id; })[0];
      if (!prompt) return;
      state.selected = prompt;
      titleNode.textContent = prompt.title;
      questionNode.textContent = prompt.question;
      deeperNode.textContent = prompt.deeper ? 'Deeper: ' + prompt.deeper : '';
      bodyNode.value = '';
      bodyNode.focus();
      saveButton.disabled = false;
      setMessage(errorNode, '');
      setMessage(okNode, '');
      renderPrompts();
    }

    async function loadCategories() {
      try {
        var data = await api('/api/prompts');
        renderChips(chipHost, data.categories || [], state.category, function (key) {
          state.category = key;
          loadPrompts();
        });
      } catch (err) {
        chipHost.innerHTML = '<span class="empty">Categories unavailable.</span>';
      }
    }

    async function loadPrompts() {
      var url = '/api/prompts?category=' + encodeURIComponent(state.category) +
        '&q=' + encodeURIComponent(state.query);
      try {
        var data = await api(url);
        state.prompts = data.items || [];
        renderPrompts();
      } catch (err) {
        list.innerHTML = '<p class="empty">Could not load prompts. ' + esc(err.message) + '</p>';
      }
    }

    function renderSaved(items) {
      if (!items.length) {
        savedList.innerHTML = '<li class="empty">Nothing saved yet. Pick a prompt above and write a few sentences.</li>';
        return;
      }
      savedList.innerHTML = items.map(function (item) {
        return '<li class="reflection-item' + (item.shared ? ' shared' : '') + '">' +
          '<div class="reflection-head">' +
            '<strong>' + esc(item.prompt_title) + '</strong>' +
            '<span class="muted">' + esc(item.prompt_id) + ' · ' + esc(timeAgo(item.created_at)) +
            (item.shared ? ' · <span class="pill routine">shared</span>' : ' · private') + '</span>' +
          '</div>' +
          '<p>' + esc(item.body) + '</p>' +
          (item.mood ? '<span class="reflection-mood">After writing: ' + esc(moodLabel(item.mood)) + '</span>' : '') +
          '</li>';
      }).join('');
    }

    async function loadSaved() {
      try {
        var data = await api('/api/reflections');
        renderSaved(data.items || []);
      } catch (err) {
        savedList.innerHTML = '<li class="empty">Could not load saved reflections. ' + esc(err.message) + '</li>';
      }
    }

    list.addEventListener('click', function (event) {
      var card = event.target.closest('.prompt-card');
      if (card) selectPrompt(card.getAttribute('data-prompt'));
    });

    searchInput.addEventListener('input', function () {
      state.query = searchInput.value.trim();
      loadPrompts();
    });

    saveButton.addEventListener('click', async function () {
      if (!state.selected) return;
      var body = bodyNode.value.trim();
      if (body.length < 20) {
        setMessage(errorNode, 'Write at least 20 characters — one honest sentence is enough.', true);
        bodyNode.focus();
        return;
      }
      saveButton.disabled = true;
      saveButton.textContent = 'Saving…';
      setMessage(errorNode, '');
      setMessage(okNode, '');
      try {
        var result = await api('/api/reflections', {
          method: 'POST',
          body: JSON.stringify({
            prompt_id: state.selected.id,
            body: body,
            mood: moodNode.value,
            share: shareNode.checked,
          }),
        });
        setMessage(okNode, result.message);
        bodyNode.value = '';
        moodNode.value = '';
        shareNode.checked = false;
        await loadSaved();
      } catch (err) {
        setMessage(errorNode, err.message, true);
      } finally {
        saveButton.disabled = false;
        saveButton.textContent = 'Save reflection';
      }
    });

    loadCategories();
    loadPrompts();
    loadSaved();
  }

  /* --------------------------------------------------------------------- */
  /* Staff                                                                 */
  /* --------------------------------------------------------------------- */

  function initStaffReflections() {
    var list = $('staff-reflection-list');
    if (!list) return;

    var chipHost = $('staff-reflect-categories');
    var countLabel = $('staff-reflect-count');
    var state = { category: 'all' };

    async function load() {
      try {
        var data = await api('/api/reflections?category=' + encodeURIComponent(state.category));
        var items = data.items || [];
        countLabel.textContent = items.length + ' shared note' + (items.length === 1 ? '' : 's');
        if (!items.length) {
          list.innerHTML = '<li class="empty">No shared reflections yet. Students choose what to share.</li>';
          return;
        }
        list.innerHTML = items.map(function (item) {
          return '<li class="reflection-item shared">' +
            '<div class="reflection-head">' +
              '<strong>' + esc(item.prompt_title) + '</strong>' +
              '<span class="muted">' + esc(item.student_name || 'Student') +
              (item.student_number ? ' · ' + esc(item.student_number) : '') +
              ' · ' + esc(timeAgo(item.created_at)) + '</span>' +
            '</div>' +
            '<p>' + esc(item.body) + '</p>' +
            (item.mood ? '<span class="reflection-mood">After writing: ' + esc(moodLabel(item.mood)) + '</span>' : '') +
            '</li>';
        }).join('');
      } catch (err) {
        list.innerHTML = '<li class="empty">Could not load shared reflections. ' + esc(err.message) + '</li>';
      }
    }

    async function loadCategories() {
      try {
        var data = await api('/api/prompts');
        renderChips(chipHost, data.categories || [], state.category, function (key) {
          state.category = key;
          load();
        });
      } catch (err) {
        chipHost.innerHTML = '<span class="empty">Categories unavailable.</span>';
      }
    }

    loadCategories();
    load();
    setInterval(load, 15000);
  }

  document.addEventListener('DOMContentLoaded', function () {
    initStudentLibrary();
    initStaffReflections();
  });
})();
