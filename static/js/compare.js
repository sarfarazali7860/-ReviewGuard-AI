// Compare two of this browser's recent analyses (numbers come from the server, nothing is invented).
(function () {
  "use strict";
  var h = RG.h, $ = function (id) { return document.getElementById(id); };
  var chart = null, cache = {}, list = [];

  function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
  function load(id) {
    if (cache[id]) return Promise.resolve(cache[id]);
    return RG.getJSON("/api/analysis/" + id).then(function (r) { if (!r.ok) throw new Error(r.data.error || "Could not load"); cache[id] = r.data.summary; return r.data.summary; });
  }
  function fill(sel, skip) {
    sel.replaceChildren();
    list.forEach(function (a, i) {
      sel.appendChild(h("option", { value: a.id, text: (i + 1) + ". " + a.name + " (" + a.analysed + " reviews)" }));
    });
  }
  function val(v, f) { return v === null || v === undefined ? "—" : f ? f(v) : String(v); }

  function render() {
    var a = $("pick-a").value, b = $("pick-b").value;
    $("cmp-err").replaceChildren();
    Promise.all([load(a), load(b)]).then(function (s) {
      var x = s[0], y = s[1], ia = $("pick-a").selectedIndex + 1, ib = $("pick-b").selectedIndex + 1;
      $("th-a").textContent = "A (#" + ia + ")"; $("th-b").textContent = "B (#" + ib + ")";
      var rows = [
        ["Reviews extracted", x.total_reviews_extracted, y.total_reviews_extracted],
        ["Analysed", x.analysed, y.analysed],
        ["Potentially fake", x.potentially_fake, y.potentially_fake],
        ["Fake %", val(x.fake_percentage, RG.pct), val(y.fake_percentage, RG.pct)],
        ["Likely genuine", x.likely_genuine, y.likely_genuine],
        ["Genuine %", val(x.genuine_percentage, RG.pct), val(y.genuine_percentage, RG.pct)],
        ["Average rating", val(x.average_rating), val(y.average_rating)],
        ["Positive / negative / neutral", x.sentiment.available ? [x.sentiment.positive, x.sentiment.negative, x.sentiment.neutral].join(" / ") : "—",
          y.sentiment.available ? [y.sentiment.positive, y.sentiment.negative, y.sentiment.neutral].join(" / ") : "—"]
      ];
      var body = $("cmp-rows"); body.replaceChildren();
      rows.forEach(function (r) { body.appendChild(h("tr", {}, [h("td", { text: r[0] }), h("td", { text: String(r[1]) }), h("td", { text: String(r[2]) })])); });
      draw(x, y, ia, ib);
    }).catch(function (e) { $("cmp-err").appendChild(h("div", { "class": "alert error", text: e.message })); });
  }

  var last = null;
  function draw(x, y, ia, ib) {
    last = [x, y, ia, ib];
    if (chart) chart.destroy();
    if (typeof Chart === "undefined") return;
    Chart.defaults.color = css("--muted"); Chart.defaults.animation = RG.reduceMotion ? false : { duration: 700 };
    chart = new Chart($("ch-cmp"), { type: "bar", data: { labels: ["A (#" + ia + ")", "B (#" + ib + ")"], datasets: [
      { label: "Potentially fake %", data: [x.fake_percentage || 0, y.fake_percentage || 0], backgroundColor: css("--fake"), borderRadius: 6 },
      { label: "Likely genuine %", data: [x.genuine_percentage || 0, y.genuine_percentage || 0], backgroundColor: css("--genuine"), borderRadius: 6 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: "bottom", labels: { color: css("--text"), usePointStyle: true } } },
        scales: { y: { beginAtZero: true, max: 100, grid: { color: css("--border") }, ticks: { color: css("--muted") } }, x: { grid: { display: false }, ticks: { color: css("--muted") } } } } });
  }
  document.addEventListener("themechange", function () { if (last) draw.apply(null, last); });

  RG.getJSON("/api/analyses").then(function (r) {
    list = (r.data && r.data.analyses) || [];
    if (list.length < 2) { $("cmp-empty").hidden = false; return; }
    fill($("pick-a")); fill($("pick-b"));
    $("pick-b").selectedIndex = 1;
    $("cmp").hidden = false;
    $("pick-a").addEventListener("change", render); $("pick-b").addEventListener("change", render);
    render();
  });
})();
