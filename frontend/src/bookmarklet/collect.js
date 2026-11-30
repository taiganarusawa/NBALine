/*
 * "NBALine: Collect": a bookmark you click on PrizePicks' NBA board (components/CollectBookmark.tsx turns
 * this file into the bookmark). It opens a small panel on the page; as you click through the stat tabs yourself,
 * it keeps each tab's cards, then "Send to NBALine" copies them all as one board and opens Best lines,
 * which ranks it. It reads only what is already on your screen, the same text Ctrl+A / Ctrl+C copies, and
 * it never clicks anything or contacts PrizePicks.
 *
 * The text is the page's innerText with each picture's description (alt text) put back in its place, as a
 * copy does: the "Goblin" / "Demon" tags are pictures on the player's photo. It's read after each click
 * (a tab change) and after scrolling (more cards loading), never on a timer, since live cards tick every
 * second. Only block comments in this file: it becomes one line of a bookmark.
 */
(function (NBALINE, MARK) {   /* this NBALine's address; the first line of what's sent, so Best lines knows it's ours */
  if (window.__nbalineCollect) {
    window.__nbalineCollect.show();
    return;
  }

  /* The stat tabs NBALine has models for, as PrizePicks names them (the combos and quarters it doesn't). */
  var TABS = ["Points", "Pts+Rebs+Asts", "Fantasy Score", "Rebounds", "3-PT Made", "FG Made", "Assists",
    "3-PT Attempted", "Rebs+Asts", "FG Attempted", "Pts+Rebs", "Two Pointers Made", "Pts+Asts",
    "Two Pointers Attempted", "Free Throws Made", "Free Throws Attempted", "Defensive Rebounds", "Turnovers",
    "Offensive Rebounds", "Personal Fouls", "Triple-Double", "Dunks", "Blks+Stls", "Blocked Shots",
    "Double-Double", "Steals"];
  var key =function (s) { return s.toLowerCase().replace(/[^a-z0-9]/g, ""); };
  var TAB_BY_KEY = {};
  TABS.forEach(function (t) { TAB_BY_KEY[key(t)] = t; });

  var kept = {};          /* tab (or "Popular" for a mix of stats) -> {text, cards}: the fullest read of it */
  var panel, list, status, timers = [];

  /* ---------------------------------------------------------------- reading the page */
  function readPage() {
    var added = [];
    document.querySelectorAll("img[alt]").forEach(function (img) {
      if (!img.alt.trim() || panel.contains(img)) return;
      var s = document.createElement("span");
      s.textContent = img.alt;
      img.after(s);
      added.push(s);
    });
    var shown = panel.style.display;
    panel.style.display = "none";   /* not part of the board */
    try {
      return document.body.innerText;
    } finally {
      added.forEach(function (s) { s.remove(); });
      panel.style.display = shown;
    }
  }

  /* Which stat the cards on screen are for: the line under each card's number ("24.5" then "Points"). */
  function readCards(text) {
    var lines = text.split("\n").map(function (l) { return l.trim(); }).filter(Boolean);
    var counts = {}, cards = 0;
    for (var i = 0; i < lines.length - 1; i++) {
      if (/^(vs\.?|@)\s*[A-Z]{2,4}\b/.test(lines[i])) cards++;
      if (/^\d{1,3}(\.\d+)?$/.test(lines[i])) {
        var k = key(lines[i + 1]);
        counts[k] = (counts[k] || 0) + 1;
      }
    }
    var top = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; })[0];
    var total = Object.keys(counts).reduce(function (n, k) { return n + counts[k]; }, 0);
    if (!top || !cards) return null;
    if (counts[top] / total < 0.6) return { tab: "Popular", cards: cards };   /* a mix: the Popular tab */
    return TAB_BY_KEY[top] ? { tab: TAB_BY_KEY[top], cards: cards } : null;   /* combos, quarters: skipped */
  }

  function take() {
    var text = readPage(), found = readCards(text);
    if (found && (!kept[found.tab] || found.cards >= kept[found.tab].cards)) {
      kept[found.tab] = { text: text, cards: found.cards };
      draw();
    }
  }

  /* After a click (a tab, most likely) or a scroll, read again once the cards have had time to show. */
  function soon() {
    timers.forEach(clearTimeout);
    timers = [700, 1800, 3500].map(function (ms) { return setTimeout(take, ms); });
  }

  /* ---------------------------------------------------------------- the panel */
  function el(tag, css, text) {
    var e = document.createElement(tag);
    Object.assign(e.style, css || {});
    if (text) e.textContent = text;
    return e;
  }

  function button(label, primary, onClick) {
    var b = el("button", {
      font: "600 13px system-ui, sans-serif", padding: "7px 12px", borderRadius: "8px", cursor: "pointer",
      border: primary ? "none" : "1px solid #555", background: primary ? "#7c83ff" : "transparent", color: "#fff"
    }, label);
    b.addEventListener("click", function (e) { e.stopPropagation(); onClick(); });
    return b;
  }

  function draw() {
    var done = TABS.filter(function (t) { return kept[t]; }).length;
    var cards = Object.keys(kept).reduce(function (n, t) { return n + kept[t].cards; }, 0);
    status.textContent = done + " of " + TABS.length + " stat tabs · " + cards + " cards"
      + (kept.Popular ? " (and Popular)" : "");
    list.textContent = "";
    TABS.forEach(function (t) {
      list.appendChild(el("span", {
        font: "12px system-ui, sans-serif", padding: "2px 7px", borderRadius: "999px", whiteSpace: "nowrap",
        background: kept[t] ? "#1f6f43" : "#2a2d3a", color: kept[t] ? "#fff" : "#9aa0b4"
      }, (kept[t] ? "✓ " : "") + t));
    });
  }

  function send() {
    var tabs = Object.keys(kept);
    if (!tabs.length) {
      status.textContent = "Nothing collected yet: click a stat tab first.";
      return;
    }
    var board = MARK + " · " + tabs.length + " tabs · " + new Date().toLocaleString() + "\n\n"
      + tabs.map(function (t) { return kept[t].text; }).join("\n\n");
    copy(board).then(function () {
      status.textContent = "Copied " + tabs.length + " tabs. Opening NBALine…";
      window.open(NBALINE + "/bestlines?collected=1", "nbaline");
    }, function () {
      status.textContent = "Couldn't copy: your browser blocked it. Use Ctrl+A, Ctrl+C instead.";
    });
  }

  function copy(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text);
    return new Promise(function (ok, fail) {   /* older browsers */
      var t = el("textarea", { position: "fixed", opacity: "0" });
      t.value = text;
      document.body.appendChild(t);
      t.select();
      var done = document.execCommand("copy");
      t.remove();
      done ? ok() : fail();
    });
  }

  panel = el("div", {
    position: "fixed", right: "16px", bottom: "16px", zIndex: "2147483647", width: "340px", maxWidth: "calc(100vw - 32px)",
    background: "#12141c", color: "#fff", border: "1px solid #7c83ff", borderRadius: "12px", padding: "12px",
    boxShadow: "0 8px 30px rgba(0,0,0,.5)", font: "13px system-ui, sans-serif", lineHeight: "1.4"
  });
  var head = el("div", { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" });
  head.appendChild(el("b", { fontSize: "14px" }, "NBALine · Collect"));
  head.appendChild(button("×", false, function () { panel.style.display = "none"; }));
  panel.appendChild(head);
  panel.appendChild(el("div", { color: "#c5c9d6", marginBottom: "8px" },
    "Click each stat tab (scroll down if more players load as you scroll). Ticked tabs are kept. Then send."));
  list = el("div", { display: "flex", flexWrap: "wrap", gap: "4px", marginBottom: "8px", maxHeight: "40vh", overflow: "auto" });
  panel.appendChild(list);
  status = el("div", { color: "#c5c9d6", marginBottom: "8px" });
  panel.appendChild(status);
  var actions = el("div", { display: "flex", gap: "8px" });
  actions.appendChild(button("Send to NBALine", true, send));
  actions.appendChild(button("Clear", false, function () { kept = {}; draw(); }));
  panel.appendChild(actions);
  document.body.appendChild(panel);

  document.addEventListener("click", function (e) { if (!panel.contains(e.target)) soon(); }, true);
  window.addEventListener("scroll", soon, { passive: true, capture: true });
  window.__nbalineCollect = { show: function () { panel.style.display = ""; take(); } };
  draw();
  take();
})
