/* Boot screen controller.
 *
 * Shows the brand mark + progress while the page settles, then fades out.
 * It is bounded: a safety timeout hides the overlay even if the page never
 * fires `load`, so a slow network can never trap the user behind the loader.
 */
(function () {
  'use strict';

  var screen = document.getElementById('boot-screen');
  if (!screen) return;

  document.body.classList.add('booting');

  var bar = screen.querySelector('.boot-bar span');
  var status = document.getElementById('boot-status');
  var logo = screen.querySelector('.boot-logo');
  var image = logo && logo.querySelector('img');

  if (image) {
    if (image.complete && image.naturalWidth > 0) {
      logo.classList.add('has-image');
    } else {
      image.addEventListener('load', function () { logo.classList.add('has-image'); });
      image.addEventListener('error', function () { image.remove(); });
    }
  }

  var steps = [
    'Checking your session…',
    'Loading guidance records…',
    'Preparing the priority queue…',
    'Almost ready…'
  ];

  var returning = false;
  try { returning = sessionStorage.getItem('gs_booted') === '1'; } catch (err) { returning = false; }

  var minimum = returning ? 250 : 1100;
  var maximum = returning ? 1400 : 4200;
  var startedAt = Date.now();
  var progress = returning ? 55 : 4;
  var finished = false;

  function paint() {
    if (bar) bar.style.width = progress + '%';
    if (status) {
      var index = Math.min(steps.length - 1, Math.floor(progress / 26));
      status.textContent = steps[index];
    }
  }

  var ticker = setInterval(function () {
    if (progress >= 94) return;
    progress = Math.min(94, progress + 3 + Math.random() * 7);
    paint();
  }, 130);

  paint();

  function finish() {
    if (finished) return;
    finished = true;
    clearInterval(ticker);
    progress = 100;
    paint();
    if (status) status.textContent = 'Ready.';
    setTimeout(function () {
      screen.classList.add('is-hidden');
      document.body.classList.remove('booting');
      setTimeout(function () {
        if (screen.parentNode) screen.parentNode.removeChild(screen);
      }, 520);
    }, 150);
    try { sessionStorage.setItem('gs_booted', '1'); } catch (err) { /* private mode */ }
  }

  function scheduleFinish() {
    var elapsed = Date.now() - startedAt;
    setTimeout(finish, Math.max(0, minimum - elapsed));
  }

  if (document.readyState === 'complete') {
    scheduleFinish();
  } else {
    window.addEventListener('load', scheduleFinish);
  }
  setTimeout(finish, maximum);
})();
