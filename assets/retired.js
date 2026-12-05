// Forward to the same place in the Data Asset Management Hub, keeping any #section (retire.py).
(function () {
  var t = document.documentElement.getAttribute('data-target');
  if (t && /^https:\/\/gds-dtx\.github\.io\/data-asset-management-hub\//.test(t)) {
    var h = location.hash && t.indexOf('#') < 0 ? location.hash : '';
    location.replace(t + h);
  }
})();
