/*
 * "NBALine: Collect": a bookmark you click on PrizePicks' NBA board (components/CollectBookmark.tsx turns
 * this file into the bookmark). It opens a small panel on the page and keeps every stat's cards as they
 * come on screen; "Send to NBALine" then copies them all as one board and opens Best lines, which ranks it.
 * It reads only what is already on your screen, the same text Ctrl+A / Ctrl+C copies, and it never clicks
 * anything or contacts PrizePicks.
 *
 * PrizePicks' board is one long list in the order of the stat tabs, and more of it loads as you scroll, so
 * the panel doesn't go by which tab is open: each card says its stat under its number ("24.5" then
 * "Points", or a short name like "PRA" or "2-PT Att"), and for every stat it keeps the stretch of the page
 * with the most of its cards. Scrolling to the bottom, clicking the tabs, or both: either way it adds up.
 *
 * The text is the page's innerText with each picture's description (alt text) put back in its place, as a
 * copy does: the "Goblin" / "Demon" tags are pictures on the player's photo. It's read after each click and
 * after scrolling, never on a timer, since live cards tick every second. Only block comments in this file:
 * it becomes a bookmark.
 */
(function (NBALINE, MARK) {   /* this NBALine's address; the first line of what's sent, so Best lines knows it's ours */
  if (window.__nbalineCollect) {
    window.__nbalineCollect.show();
    return;
  }

  /* The stat tabs NBALine has models for, as the tabs name them, and the short names some cards use. */
  var TABS = ["Points", "Pts+Rebs+Asts", "Fantasy Score", "Rebounds", "3-PT Made", "FG Made", "Assists",
    "3-PT Attempted", "Rebs+Asts", "FG Attempted", "Pts+Rebs", "Two Pointers Made", "Pts+Asts",
    "Two Pointers Attempted", "Free Throws Made", "Free Throws Attempted", "Defensive Rebounds", "Turnovers",
    "Offensive Rebounds", "Personal Fouls", "Triple-Double", "Dunks", "Blks+Stls", "Blocked Shots",
    "Double-Double", "Steals"];
  var SHORT = { "PRA": "Pts+Rebs+Asts", "3PTM": "3-PT Made", "3PTA": "3-PT Attempted", "2-PT Made": "Two Pointers Made",
    "2-PT Att": "Two Pointers Attempted", "FTM": "Free Throws Made", "FTA": "Free Throws Attempted" };
  var key = function (s) { return s.toLowerCase().replace(/[^a-z0-9]/g, ""); };
  var TAB_BY_KEY = {};
  TABS.forEach(function (t) { TAB_BY_KEY[key(t)] = t; });
  Object.keys(SHORT).forEach(function (s) { TAB_BY_KEY[key(s)] = SHORT[s]; });
  var tabOf = function (label) { return TAB_BY_KEY[key(label)] || null; };

  var GAME = /^(vs\.?|@)\s*[A-Z]{2,4}\b|^[A-Z]{2,4} \d+\s*vs [A-Z]{2,4} \d+/;   /* "vs MIA Fri 4:10pm", or a live score */
  var NUMBER = /^\d{1,3}(\.\d+)?$/;

  var kept = {};          /* card label -> {text, cards}: the stretch of the page with the most of its cards */
  var skipped = {};       /* labels NBALine has no model for (combos, quarters, other sports) -> cards */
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

  /* The page's cards, grouped into stretches of one stat: {label: {text, cards}}. A card is its game line,
     its number (after "Cur. 3" on a live card) and its stat. A stretch's text runs from just above its first
     card (the photo, team and name lines, and a trending count) to just above the next stretch's first card. */
  function readStats(text) {
    var lines = text.split("\n").map(function (l) { return l.trim(); }).filter(Boolean);
    var cards = [];
    for (var i = 0; i < lines.length - 2; i++) {
      if (!GAME.test(lines[i])) continue;
      var j = /^Cur\./.test(lines[i + 1]) ? i + 2 : i + 1;
      if (NUMBER.test(lines[j]) && j + 1 < lines.length) cards.push({ at: i, label: lines[j + 1] });
    }
    var stats = {};
    for (var a = 0; a < cards.length;) {
      var b = a;
      while (b < cards.length && cards[b].label === cards[a].label) b++;
      var from = Math.max(0, cards[a].at - 5), to = b < cards.length ? cards[b].at - 2 : lines.length;
      var s = stats[cards[a].label] || (stats[cards[a].label] = { text: "", cards: 0 });
      s.text += (s.text ? "\n\n" : "") + lines.slice(from, to).join("\n");
      s.cards += b - a;
      a = b;
    }
    return stats;
  }

  function take() {
    var stats = readStats(readPage()), changed = false;
    Object.keys(stats).forEach(function (label) {
      if (!tabOf(label)) {
        skipped[label] = Math.max(skipped[label] || 0, stats[label].cards);
      } else if (!kept[label] || stats[label].cards > kept[label].cards) {
        kept[label] = stats[label];
        changed = true;
      }
    });
    if (changed || Object.keys(skipped).length) draw();
  }

  /* After a click or a scroll, read again once the cards have had time to show. */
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
    var byTab = {};
    Object.keys(kept).forEach(function (label) { byTab[tabOf(label)] = (byTab[tabOf(label)] || 0) + kept[label].cards; });
    var done = TABS.filter(function (t) { return byTab[t]; }).length;
    var cards = Object.keys(byTab).reduce(function (n, t) { return n + byTab[t]; }, 0);
    var other = Object.keys(skipped);
    status.textContent = done + " of " + TABS.length + " stats · " + cards + " cards"
      + (other.length ? " · not kept: " + other.slice(0, 4).join(", ") + (other.length > 4 ? "…" : "") : "");
    list.textContent = "";
    TABS.forEach(function (t) {
      list.appendChild(el("span", {
        font: "12px system-ui, sans-serif", padding: "2px 7px", borderRadius: "999px", whiteSpace: "nowrap",
        background: byTab[t] ? "#1f6f43" : "#2a2d3a", color: byTab[t] ? "#fff" : "#9aa0b4"
      }, byTab[t] ? "✓ " + t + " " + byTab[t] : t));
    });
  }

  function send() {
    var labels = Object.keys(kept);
    if (!labels.length) {
      status.textContent = "Nothing collected yet: scroll the board or click a stat tab first.";
      return;
    }
    var board = MARK + " · " + labels.length + " stats · " + new Date().toLocaleString() + "\n\n"
      + labels.map(function (l) { return kept[l].text; }).join("\n\n");
    copy(board).then(function () {
      status.textContent = "Copied " + labels.length + " stats. Opening NBALine…";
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
    "Scroll down the board until every stat is ticked (or click the stat tabs). Then send."));
  list = el("div", { display: "flex", flexWrap: "wrap", gap: "4px", marginBottom: "8px", maxHeight: "40vh", overflow: "auto" });
  panel.appendChild(list);
  status = el("div", { color: "#c5c9d6", marginBottom: "8px" });
  panel.appendChild(status);
  var actions = el("div", { display: "flex", gap: "8px" });
  actions.appendChild(button("Send to NBALine", true, send));
  actions.appendChild(button("Clear", false, function () { kept = {}; skipped = {}; draw(); }));
  panel.appendChild(actions);
  document.body.appendChild(panel);

  document.addEventListener("click", function (e) { if (!panel.contains(e.target)) soon(); }, true);
  window.addEventListener("scroll", soon, { passive: true, capture: true });
  window.__nbalineCollect = { show: function () { panel.style.display = ""; take(); } };
  draw();
  take();
})
