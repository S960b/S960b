(function () {
  // Compose: reload the page with the snippet reflected into the preview.
  var cf = document.getElementById('composeForm');
  var ni = document.getElementById('noteInput');
  var cur = new URLSearchParams(location.search).get('note');
  if (ni && cur != null) ni.value = cur;
  if (cf && ni) {
    cf.addEventListener('submit', function (e) {
      e.preventDefault();
      location.assign('/?note=' + encodeURIComponent(ni.value));
    });
  }

  // Share: prefill with the current preview URL, then POST it to the admin.
  var ru = document.getElementById('reportUrl');
  if (ru && !ru.value) ru.value = location.href;
  var f = document.getElementById('reportForm');
  if (!f) return;
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var url = document.getElementById('reportUrl').value;
    fetch('/report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url })
    }).then(function (r) { return r.text(); })
      .then(function (t) { document.getElementById('reportStatus').textContent = 'admin: ' + t; })
      .catch(function () { document.getElementById('reportStatus').textContent = 'request failed'; });
  });
})();
