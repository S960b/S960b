document.addEventListener('DOMContentLoaded', function () {
  var f = document.getElementById('f');
  if (!f) return;
  f.addEventListener('submit', function (ev) {
    ev.preventDefault();
    var err = document.getElementById('err');
    err.hidden = true;
    var fd = new URLSearchParams(new FormData(f));
    fetch(new URL('/login', location.origin), {method: 'POST', body: fd, credentials: 'same-origin'})
      .then(function (r) {
        if (r.ok) { location.replace(location.origin + '/'); return; }
        err.textContent = 'Неверный логин или пароль';
        err.hidden = false;
      })
      .catch(function () {
        err.textContent = 'Ошибка сети';
        err.hidden = false;
      });
  });
});