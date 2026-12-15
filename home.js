// Home page: tabs, CSV upload, pasted reviews, sample reviews and the single-review check.
(function () {
  "use strict";
  var h = RG.h;
  var tabCsv = document.getElementById("tab-csv"), tabPaste = document.getElementById("tab-paste"), tabOne = document.getElementById("tab-one");
  var formCsv = document.getElementById("form-csv"), formPaste = document.getElementById("form-paste"), formOne = document.getElementById("form-one");
  var input = document.getElementById("csv-file"), chip = document.getElementById("file-chip");
  var drop = document.getElementById("dropzone"), msg = document.getElementById("msg");
  var MAX = 5 * 1024 * 1024;

  function show(kind, text, list) {
    msg.replaceChildren();
    if (!text) return;
    var box = h("div", { "class": "alert " + kind, text: text });
    if (list && list.length) box.appendChild(h("ul", {}, list.map(function (t) { return h("li", { text: t }); })));
    msg.appendChild(box);
  }

  var TABS = [[tabCsv, formCsv], [tabPaste, formPaste], [tabOne, formOne]];
  function selectTab(which) {
    TABS.forEach(function (pair, i) {
      pair[0].setAttribute("aria-selected", i === which ? "true" : "false");
      pair[1].hidden = i !== which;
    });
    show("", "");
  }
  tabCsv.addEventListener("click", function () { selectTab(0); });
  tabPaste.addEventListener("click", function () { selectTab(1); });
  tabOne.addEventListener("click", function () { selectTab(2); });

  function setFile(f) {
    if (!f) { chip.hidden = true; return; }
    chip.textContent = f.name + " (" + Math.max(1, Math.round(f.size / 1024)) + " KB)";
    chip.hidden = false; show("", "");
  }
  input.addEventListener("change", function () { setFile(input.files[0]); });
  ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("drag"); }); });
  ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("drag"); }); });
  drop.addEventListener("drop", function (e) {
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; setFile(input.files[0]); }
  });

  function busy(btn, on) {
    btn.disabled = on;
    btn.replaceChildren();
    if (on) { btn.appendChild(h("span", { "class": "spinner" })); btn.appendChild(document.createTextNode(" Analysing…")); }
    else btn.textContent = "Analyze Reviews";
  }

  function post(url, opts, btn) {
    busy(btn, true); show("info", "Analysing reviews with the model…");
    return fetch(url, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, data: d }; });
    }).catch(function () { return { ok: false, data: { error: "Could not reach the server. Is it running?" } }; })
      .then(function (res) { busy(btn, false); return res; });
  }

  formCsv.addEventListener("submit", function (e) {
    e.preventDefault();
    var f = input.files[0];
    if (!f) return show("error", "Please choose a CSV file first.");
    if (!/\.csv$/i.test(f.name)) return show("error", "Only .csv files are supported.");
    if (f.size > MAX) return show("error", "File is larger than 5 MB.");
    var fd = new FormData(); fd.append("file", f);
    post("/api/analyze-csv", { method: "POST", body: fd }, document.getElementById("btn-csv")).then(function (res) {
      if (!res.ok) return show("error", res.data.error || "Analysis failed.");
      window.location.href = res.data.redirect_url;
    });
  });

  var pasteBox = document.getElementById("paste-text"), pasteCount = document.getElementById("paste-count");
  function countLines() { return pasteBox.value.split(/\r?\n/).filter(function (l) { return l.trim() !== ""; }).length; }
  pasteBox.addEventListener("input", function () { var n = countLines(); pasteCount.textContent = n + (n === 1 ? " review" : " reviews"); });

  formPaste.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!countLines()) return show("error", "Paste at least one review (one review per line).");
    post("/api/analyze-paste", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: pasteBox.value }) },
      document.getElementById("btn-paste")).then(function (res) {
      if (!res.ok) return show("error", res.data.error || "Analysis failed.");
      window.location.href = res.data.redirect_url;
    });
  });

  // ---- sample reviews (written for testing; they are NOT real customer reviews)
  var SAMPLE = [
    "I bought this blender three months ago and it still works well. Crushes ice easily but it is quite loud in the morning.",
    "The battery lasts about two days with normal use. The screen scratches easily, so get a case.",
    "This product is great. I love this product. It is a great product and I would recommend this product to everyone.",
    "Arrived late and the box was damaged, but support replaced it quickly. Happy with how they handled it.",
    "Perfect quality and amazing value. Highly recommended. Five stars. Best product ever. Buy it now.",
    "The pages feel thin and the ending of the story was rushed, although the first half kept me reading.",
    "Great item. Works great. Great price and great quality. I am very happy with this great purchase.",
    "Too small for my wrist, had to return it. The strap itself is comfortable and the colour matches the photos.",
    "I was not sure about the cheap price, but the sound is clear and the cable is long enough for my desk.",
    "Wonderful product, I really love it. It is exactly what I needed and it works as described. Very good.",
    "Installation took me an hour because the instructions are vague. Once it was running it has been stable for weeks.",
    "Nice and good. Good quality good price good seller. I will buy again and again."
  ];
  document.getElementById("btn-sample").addEventListener("click", function () {
    pasteBox.value = SAMPLE.join("\n");
    pasteBox.dispatchEvent(new Event("input"));
    document.getElementById("sample-note").hidden = false;
  });

  // ---- single review check
  var oneBox = document.getElementById("one-text"), oneOut = document.getElementById("one-result");
  formOne.addEventListener("submit", function (e) {
    e.preventDefault();
    if (!oneBox.value.trim()) return show("error", "Type or paste one review to check.");
    var btn = document.getElementById("btn-one");
    busy(btn, true); btn.lastChild.textContent = " Checking…"; show("", "");
    fetch("/api/check-review", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: oneBox.value }) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, data: d }; }); })
      .catch(function () { return { ok: false, data: { error: "Could not reach the server. Is it running?" } }; })
      .then(function (res) {
        busy(btn, false); btn.textContent = "Check review";
        oneOut.replaceChildren(); oneOut.hidden = true;
        if (!res.ok) return show("error", res.data.error || "Check failed.");
        var d = res.data, cls = d.prediction === "Fake" ? "fake" : d.prediction === "Genuine" ? "genuine" : "skipped";
        var kids = [h("span", { "class": "badge " + cls, text: d.label_text })];
        if (d.confidence !== null && d.confidence !== undefined) {
          var p = Math.round(d.confidence * 1000) / 10, pf = Math.round(d.probability_fake * 1000) / 10;
          var bar = h("div", { "class": "meter" }, [h("span", {})]);
          bar.firstChild.style.width = pf + "%";
          bar.firstChild.style.background = "var(--fake)";
          kids.push(h("p", { "class": "small", text: "Probability this review is fake: " + pf + "%  (model confidence in its answer: " + p + "%)" }));
          kids.push(bar);
          if (d.sentiment) kids.push(h("p", { "class": "small", text: "Sentiment of the wording: " + d.sentiment }));
        } else {
          kids.push(h("p", { "class": "small", text: "This text has no usable words, so the model cannot judge it." }));
        }
        kids.push(h("p", { "class": "muted small", text: "This is the model's estimate, not proof. It was trained on computer-generated vs original reviews." }));
        kids.forEach(function (k) { oneOut.appendChild(k); });
        oneOut.hidden = false;
      });
  });
})();
