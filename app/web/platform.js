// Which device the interface runs on, set before the page is drawn so the Android layout never
// flashes the desktop one. The Android app's WebView adds "OrbitPlayAndroid" to its user agent;
// ?platform=android shows the same layout in a browser, for previews and tests.
(function () {
  var query = /[?&]platform=android\b/.test(location.search);
  var stored = false;
  try { stored = sessionStorage.getItem('orbit-play-platform') === 'android'; } catch (error) {}
  var android = query || stored || / OrbitPlayAndroid\//.test(navigator.userAgent);
  document.documentElement.dataset.platform = android ? 'android' : 'desktop';
  document.documentElement.dataset.touch = String(android || matchMedia('(pointer: coarse)').matches);
  if (query) try { sessionStorage.setItem('orbit-play-platform', 'android'); } catch (error) {}
})();
