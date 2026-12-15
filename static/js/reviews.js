// Review details: paging, filter, sentiment filter and search, all handled by the server.
(function () {
  "use strict";
  var h = RG.h, $ = function (id) { return document.getElementById(id); };
  var id = $("rev").dataset.id, state = { page: 1 }, timer = null, seq = 0;

  function badge(cls, t) { return h("span", { "class": "badge " + cls, text: t }); }

  function row(it) {
    var cls = it.prediction === "Fake" ? "fake" : it.prediction === "Genuine" ? "genuine" : "skipped";
    var txt = h("div", { "class": "rev-text clamp", text: it.text });
    var cell = h("div", {}, [txt]);
    if (it.text.length > 180) {
      var b = h("button", { "class": "linkbtn", type: "button", text: "Show more" });
      b.addEventListener("click", function () { var c = txt.classList.toggle("clamp"); b.textContent = c ? "Show more" : "Show less"; });
      cell.appendChild(b);
    }
    var conf = "—";
    if (it.confidence !== null && it.confidence !== undefined) {
      var p = Math.round(it.confidence * 1000) / 10;
      conf = h("div", { "class": "conf " + cls }, [h("div", { "class": "meter" }, [h("span", {})]), h("b", { text: p + "%" })]);
      conf.querySelector("span").style.width = p + "%";
    }
    var sent = it.sentiment ? badge(it.sentiment.toLowerCase(), it.sentiment) : "—";
    var tr = h("tr", {}, [
      h("td", { "data-label": "#", text: String(it.row) }),
      h("td", { "data-label": "Review" }, [cell]),
      h("td", { "data-label": "Rating", text: it.rating === null || it.rating === undefined ? "—" : it.rating + " ★" }),
      h("td", { "data-label": "Prediction" }, [badge(cls, it.label_text)]),
      h("td", { "data-label": "Confidence" }, [typeof conf === "string" ? document.createTextNode(conf) : conf]),
      h("td", { "data-label": "Sentiment" }, [typeof sent === "string" ? document.createTextNode(sent) : sent])
    ]);
    return tr;
  }

  function pager(d) {
    var box = $("pages"); box.replaceChildren();
    function btn(label, page, opts) {
      opts = opts || {};
      var b = h("button", { "class": "pg", type: "button", text: label });
      if (opts.disabled) b.disabled = true;
      if (opts.current) b.setAttribute("aria-current", "page");
      if (!opts.disabled) b.addEventListener("click", function () { state.page = page; load(); window.scrollTo({ top: 0 }); });
      box.appendChild(b);
    }
    btn("‹ Prev", d.page - 1, { disabled: d.page <= 1 });
    var from = Math.max(1, d.page - 2), to = Math.min(d.pages, d.page + 2);
    for (var p = from; p <= to; p++) btn(String(p), p, { current: p === d.page });
    btn("Next ›", d.page + 1, { disabled: d.page >= d.pages });
  }

  function load() {
    var my = ++seq;
    var params = new URLSearchParams({ page: state.page, per_page: $("f-per").value, filter: $("f-filter").value,
      sentiment: $("f-sent").value || "all", q: $("f-q").value.trim() });
    RG.getJSON("/api/analysis/" + id + "/reviews?" + params).then(function (res) {
      if (my !== seq) return;                       // a newer request replaced this one
      var err = $("err"); err.replaceChildren();
      if (!res.ok) { err.appendChild(h("div", { "class": "alert error", text: res.data.error || "Could not load reviews." })); return; }
      var d = res.data; state.page = d.page;
      $("count-line").textContent = d.total.toLocaleString() + " review" + (d.total === 1 ? "" : "s") + " match";
      var body = $("rows"); body.replaceChildren();
      d.items.forEach(function (it) { body.appendChild(row(it)); });
      $("empty").hidden = d.total > 0;
      var first = d.total ? (d.page - 1) * d.per_page + 1 : 0;
      $("pager-info").textContent = d.total ? "Showing " + first + "–" + Math.min(d.page * d.per_page, d.total) + " of " + d.total.toLocaleString() : "";
      pager(d);
    });
  }

  ["f-filter", "f-sent", "f-per"].forEach(function (k) { $(k).addEventListener("change", function () { state.page = 1; load(); }); });
  $("f-q").addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(function () { state.page = 1; load(); }, 300); });
  load();
})();
