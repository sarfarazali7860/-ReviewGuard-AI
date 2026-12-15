// Dashboard: loads the real summary from the server and draws KPI cards + Chart.js charts.
(function () {
  "use strict";
  var h = RG.h, $ = function (id) { return document.getElementById(id); };
  var root = $("dash"), id = root.dataset.id, charts = [], summary = null, wordClass = "fake";

  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

  function drawCharts() {
    charts.forEach(function (c) { c.destroy(); }); charts = [];
    if (!summary || typeof Chart === "undefined") return;
    var s = summary, text = css("--text"), muted = css("--muted"), grid = css("--border"), surface = css("--surface");
    Chart.defaults.color = muted; Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.animation = RG.reduceMotion ? false : { duration: 800 };
    var legend = { labels: { color: text, usePointStyle: true, boxWidth: 8 } };
    var axes = { x: { grid: { display: false }, ticks: { color: muted } }, y: { beginAtZero: true, grid: { color: grid }, ticks: { color: muted, precision: 0 } } };

    function make(canvas, cfg) { charts.push(new Chart($(canvas), cfg)); }

    make("ch-fake", { type: "doughnut", data: { labels: ["Potentially Fake", "Likely Genuine"],
      datasets: [{ data: [s.potentially_fake, s.likely_genuine], backgroundColor: [css("--fake"), css("--genuine")], borderColor: surface, borderWidth: 3 }] },
      options: { maintainAspectRatio: false, cutout: "66%", plugins: { legend: Object.assign({ position: "bottom" }, legend) } } });

    var rd = s.rating_distribution || {}, rl = ["1", "2", "3", "4", "5"];
    make("ch-rating", { type: "bar", data: { labels: rl.map(function (r) { return r + " ★"; }),
      datasets: [{ label: "Reviews", data: rl.map(function (r) { return rd[r] || 0; }), backgroundColor: css("--accent"), borderRadius: 8 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: axes } });

    var se = s.sentiment || {};
    if (se.available) {
      make("ch-sent", { type: "doughnut", data: { labels: ["Positive", "Negative", "Neutral"],
        datasets: [{ data: [se.positive, se.negative, se.neutral], backgroundColor: [css("--genuine"), css("--fake"), css("--neutral")], borderColor: surface, borderWidth: 3 }] },
        options: { maintainAspectRatio: false, cutout: "58%", plugins: { legend: Object.assign({ position: "bottom" }, legend) } } });
    }

    var ld = s.length_distribution;
    if (ld) {
      make("ch-len", { type: "bar", data: { labels: ld.buckets, datasets: [
        { label: "Potentially Fake", data: ld.fake, backgroundColor: css("--fake"), borderRadius: 4 },
        { label: "Likely Genuine", data: ld.genuine, backgroundColor: css("--genuine"), borderRadius: 4 }] },
        options: { maintainAspectRatio: false, plugins: { legend: Object.assign({ position: "bottom" }, legend) },
          scales: { x: { stacked: true, grid: { display: false }, ticks: { color: muted } }, y: { stacked: true, beginAtZero: true, grid: { color: grid }, ticks: { color: muted, precision: 0 } } } } });
    }
    var tw = s.top_words && s.top_words[wordClass] || [];
    $("words-empty").hidden = tw.length > 0;
    $("ch-words").parentNode.hidden = tw.length === 0;
    if (tw.length) {
      make("ch-words", { type: "bar", data: { labels: tw.map(function (r) { return r[0]; }), datasets: [
        { label: "Reviews containing the word", data: tw.map(function (r) { return r[1]; }), backgroundColor: wordClass === "fake" ? css("--fake") : css("--genuine"), borderRadius: 6 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } },
          scales: { x: { beginAtZero: true, grid: { color: grid }, ticks: { color: muted, precision: 0 } }, y: { grid: { display: false }, ticks: { color: muted } } } } });
    }

    var cd = s.category_distribution || {}, names = Object.keys(cd);
    if (names.length) {
      make("ch-cat", { type: "bar", data: { labels: names, datasets: [{ label: "Reviews", data: names.map(function (n) { return cd[n]; }), backgroundColor: css("--brand-2"), borderRadius: 8 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false } },
          scales: { x: { beginAtZero: true, grid: { color: grid }, ticks: { color: muted, precision: 0 } }, y: { grid: { display: false }, ticks: { color: muted } } } } });
    }
  }

  function render(s) {
    summary = s;
    var f = s.file || {};
    $("source-line").textContent = (s.source && s.source.name ? s.source.name + " · " : "") + (s.analysed || 0).toLocaleString() + " reviews analysed";
    var notes = $("notes"); notes.replaceChildren();
    (s.messages || []).forEach(function (m) { notes.appendChild(h("div", { "class": "alert info", text: m })); });

    RG.countUp($("k-total"), s.total_reviews_extracted);
    $("k-file").textContent = (s.skipped ? s.skipped + " not analysable" : "All analysed");
    RG.countUp($("k-fake"), s.potentially_fake); $("k-fake-pct").textContent = RG.pct(s.fake_percentage);
    RG.countUp($("k-gen"), s.likely_genuine); $("k-gen-pct").textContent = RG.pct(s.genuine_percentage);
    requestAnimationFrame(function () {
      $("m-fake").style.width = (s.fake_percentage || 0) + "%"; $("m-gen").style.width = (s.genuine_percentage || 0) + "%";
    });
    if (s.average_rating === null || s.average_rating === undefined) {
      $("k-rating").textContent = "—"; $("k-rating-sub").textContent = "No rating column in this file";
    } else {
      RG.countUp($("k-rating"), s.average_rating, { decimals: 2 });
      $("k-rating-sub").textContent = "out of 5 · " + s.rated_reviews.toLocaleString() + " rated reviews";
    }
    RG.countUp($("k-rows"), f.rows); RG.countUp($("k-cols"), f.columns);
    $("k-cat").textContent = s.category || "Not provided";

    var se = s.sentiment || {};
    $("k-sent").textContent = se.available
      ? se.positive + " positive · " + se.negative + " negative · " + se.neutral + " neutral" : "Sentiment tool unavailable";
    if (!se.available) $("sent-note").textContent = "Sentiment analysis is not available on this server.";
    else $("sent-note").textContent = "Sentiment is read from the review wording (VADER); it is separate from the fake-review model.";
    if (!f.rating_column) $("rating-note").textContent = "This file has no rating column, so ratings are not shown.";
    else $("rating-note").textContent = "Only ratings from 1 to 5 are counted.";
    if (!Object.keys(s.category_distribution || {}).length) $("cat-note").textContent = "This file has no category column.";
    else $("cat-note").textContent = "";

    $("loading").hidden = true; $("content").hidden = false;
    drawCharts();
  }

  RG.getJSON("/api/analysis/" + id).then(function (res) {
    if (!res.ok) {
      $("loading").hidden = true;
      $("notes").appendChild(h("div", { "class": "alert error", text: res.data.error || "Could not load this analysis." }));
      return;
    }
    render(res.data.summary);
  });
  document.addEventListener("themechange", drawCharts);
  [["wt-fake", "fake"], ["wt-gen", "genuine"]].forEach(function (p) {
    $(p[0]).addEventListener("click", function () {
      wordClass = p[1];
      $("wt-fake").setAttribute("aria-selected", p[1] === "fake" ? "true" : "false");
      $("wt-gen").setAttribute("aria-selected", p[1] === "genuine" ? "true" : "false");
      drawCharts();
    });
  });
})();
