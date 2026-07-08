// First Light — link the route map to the stop cards.
// A pin and its matching "stop by stop" card share an integer data-stop
// (the circuit position). Hovering/focusing either highlights both; clicking a
// pin scrolls its card into view. No framework, no dependencies.
(function () {
  "use strict";
  var hotspots = document.querySelectorAll('[data-stop]');
  if (!hotspots.length) return;

  function related(n) {
    return document.querySelectorAll(
      '.map-pin[data-stop="' + n + '"], .map-callout[data-stop="' + n + '"], .stop[data-stop="' + n + '"]'
    );
  }
  function setActive(n, on) {
    related(n).forEach(function (el) { el.classList.toggle('is-active', on); });
  }

  hotspots.forEach(function (el) {
    var n = el.getAttribute('data-stop');
    el.addEventListener('mouseenter', function () { setActive(n, true); });
    el.addEventListener('mouseleave', function () { setActive(n, false); });
    el.addEventListener('focus', function () { setActive(n, true); });
    el.addEventListener('blur', function () { setActive(n, false); });
    // clicking a pin or callout jumps to the matching stop card
    if (!el.classList.contains('stop')) {
      el.addEventListener('click', function () {
        var card = document.querySelector('.stop[data-stop="' + n + '"]');
        if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
  });
})();
