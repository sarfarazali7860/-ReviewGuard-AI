// Runs in <head> before the page is drawn, so there is no flash of the wrong theme.
// Saved choice (localStorage) wins; otherwise follow the computer's light/dark setting.
(function () {
  var theme = null;
  try { theme = localStorage.getItem("rg-theme"); } catch (e) { /* storage blocked: fine */ }
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.setAttribute("data-theme", theme);
})();
