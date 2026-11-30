// Tab 1 · Best lines: paste a PrizePicks board, get the best picks for the entry you plan to play.
// On top, the lineup to play, in three options (BestLineup). Standard lines are ranked by the model's chance of hitting;
// More-only lines (Goblins and Demons) get their own list, because they pay differently. Lines whose
// game has started are followed live.
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { api, messageOf, post } from "../api";
import { LessTestedBadge, LineTypeBadge, RoleBadge, StatusBadge } from "../components/Badges";
import BestLineups, { LosingBadge } from "../components/BestLineup";
import CollectBookmark, { readCollected } from "../components/CollectBookmark";
import { Injuries, ReasonList, RecentGames, TypicalRange } from "../components/LineDetails";
import { LiveBox, useLiveLines } from "../components/Live";
import Seg from "../components/Seg";
import ShowInSteps from "../components/ShowInSteps";
import { useApp } from "../context/AppContext";
import { slipKey, useSlip } from "../context/SlipContext";
import { money, pct, plural } from "../format";
import { useKept } from "../kept";
import { chanceTitle, TIPS, tipProps } from "../labels";
import { forgetBoardText, loadBoardText, saveBoardText } from "../storage";
import type { BoardResult, Entry, LineResult, LiveState, Side } from "../types";

const SHOW_FIRST = 10;

/** Lines you already played in an open entry for the board's day: slipKey -> [{ side, entry }]. */
type Entered = Map<string, { side: Side; entry: Entry }[]>;

export default function BestLines() {
  const { gameDate, setGameDate, toast } = useApp();
  const [text, setText] = useKept("board.text", () => loadBoardText()?.text || "");   // a refresh keeps the pasted board
  const [wellTestedOnly, setWellTestedOnly] = useKept("board.wellTestedOnly", true);
  const [ranked, setRanked] = useKept<{ board: BoardResult; at: number } | null>("board.result", null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const [params, setParams] = useSearchParams();

  // Opened by the "NBALine: Collect" bookmark's Send button (?collected=1): rank the board it copied
  useEffect(() => {
    if (!params.has("collected")) return;
    setParams({}, { replace: true });   // a refresh shouldn't read the clipboard again
    readCollected().then((board) => {
      if (board) {
        setText(board);
        setNote("");
        rank(board);
      } else {
        setNote("The collected board is on your clipboard: click in the box, press Ctrl+V, then Find the best lines.");
        box.current?.focus();
      }
    });
  }, []);   // eslint-disable-line react-hooks/exhaustive-deps -- once, when the page opens

  async function rank(boardText = text) {
    if (!boardText.trim()) return toast("Paste some PrizePicks lines first.");
    saveBoardText(boardText);
    setBusy(true);
    try {
      const board = await post<BoardResult>("/api/board", { date: gameDate, text: boardText.trim() });
      if (board.date && board.date !== gameDate) setGameDate(board.date);   // the board's weekday set the date
      setRanked({ board, at: Date.now() });
      setError("");
    } catch (e) {
      setRanked(null);
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  function clear() {
    setText("");
    setRanked(null);
    setError("");
    forgetBoardText();
    box.current?.focus();
  }

  return (
    <section>
      <div className="card">
        <div className="row between wrap">
          <h2>Paste the PrizePicks board</h2>
          <label className="inline">Game date <input type="date" value={gameDate} onChange={(e) => setGameDate(e.target.value)} /></label>
        </div>
        <p className="muted small">On the PrizePicks website press <b>Ctrl+A</b> then <b>Ctrl+C</b> and paste the whole page here,
          or type lines one per line (like <b>Stephen Curry 28.5 Points</b>). Every line goes through the models and the best ones come out on top.</p>
        <CollectBookmark />
        {note && <div className="note">{note}</div>}
        <textarea ref={box} rows={9} spellCheck={false} value={text} onChange={(e) => setText(e.target.value)}
          placeholder={"Paste the whole PrizePicks page (Ctrl+A, Ctrl+C), or type:\nStephen Curry 28.5 Points\nJayson Tatum 8.5 Rebounds\nTyrese Maxey 6.5 Assists"} />
        <div className="row gap wrap controls">
          <label className="inline check">
            <input type="checkbox" checked={wellTestedOnly} onChange={(e) => setWellTestedOnly(e.target.checked)} /> Only well-tested stats
          </label>
          <button className="primary" disabled={busy} onClick={() => rank()}>{busy ? "Running every line…" : "Find the best lines"}</button>
          <button className="ghost" title="Empty the box and clear the results" onClick={clear}>Clear</button>
          <span className="muted small">{busy ? "about 10-30 seconds for a full board" : ""}</span>
        </div>
      </div>
      {error && <div className="error">{error}</div>}
      {ranked && <Board key={`${ranked.at}-${wellTestedOnly}`} board={ranked.board} wellTestedOnly={wellTestedOnly} />}
    </section>
  );
}

function Board({ board, wellTestedOnly }: { board: BoardResult; wellTestedOnly: boolean }) {
  const keep = (x: LineResult) => !wellTestedOnly || x.reliable;
  const allRanked = board.ranked.filter(keep);
  const allMoreOnly = (board.more_only || []).filter(keep);
  const started = (board.live || []).filter(keep);
  const hidden = board.ranked.length - allRanked.length;
  const entered = useEnteredLines(board.date);
  const games = gamesOf([...allRanked, ...allMoreOnly]);
  const [gameId, setGameId] = useKept("board.game", "");
  const [team, setTeam] = useKept("board.team", "");
  // a game or team that isn't on this board (a new day's board) shows everything
  const game = games.find((g) => g.id === gameId);
  const teamOn = games.some((g) => g.teams.includes(team)) && (!game || game.teams.includes(team)) ? team : "";
  const shows = (x: LineResult) => (!game || x.game_id === game.id) && (!teamOn || x.team === teamOn);
  const ranked = allRanked.filter(shows);
  const moreOnly = allMoreOnly.filter(shows);
  const beats = ranked.filter((x) => (x.edge ?? 0) > 0).length;

  return (
    <>
      {board.date_note && <div className="note">{board.date_note}</div>}
      {board.lineups?.length
        ? <BestLineups lineups={board.lineups} windows={board.windows || []} records={board.stat_records} /> : null}
      {games.length > 1 && (
        <GameFilter games={games} game={game} team={teamOn} onGame={(id) => { setGameId(id); setTeam(""); }} onTeam={setTeam} />
      )}
      <div className="card">
        <div className="row between wrap">
          <h2>Top picks <span className="muted small">best chance first</span></h2>
          <span className="muted small">
            {game || teamOn ? `${ranked.length} of ${allRanked.length} lines` : `Read ${board.parsed} lines`} · {beats} beat
            the {pct(board.break_even)} break-even{hidden ? ` · ${hidden} less-tested hidden` : ""}
          </span>
        </div>
        {ranked.length
          ? <ShowInSteps key={`${game?.id}-${teamOn}`} items={ranked} step={SHOW_FIRST}
              render={(x, i) => <BoardRow x={x} rank={i + 1} entered={entered} records={board.stat_records} />} />
          : <div className="empty">{game || teamOn ? "No standard lines for this game or team." : "No lines could be ranked."}</div>}
        <p className="muted small">Model % is its chance the pick hits. Only picks above the {pct(board.break_even)} break-even
          (a 6-pick Flex) help you long-term, and two picks on the same player tend to win or lose together.</p>
      </div>
      {moreOnly.length > 0 && <MoreOnlyLines key={`${game?.id}-${teamOn}`} lines={moreOnly} entered={entered} />}
      {started.length > 0 && <GamesInProgress lines={started} />}
      {board.unread?.length > 0 && (
        <div className="card"><b>Couldn't use ({board.unread.length})</b>{" "}
          <span className="muted small">(unknown or ambiguous player, a stat or part of the game that isn't modeled, or another day's game)</span>
          <ul className="small">{board.unread.map((u, i) => <li key={i}>{u}</li>)}</ul></div>
      )}
      {board.other.length > 0 && (
        <details className="card"><summary>Not ranked ({board.other.length})</summary>
          <ul className="small">
            {board.other.map((x, i) => <li key={i}>{x.player} · {x.stat || ""} {x.line ?? ""}: {x.reason || x.error || "not ranked"}</li>)}
          </ul>
        </details>
      )}
    </>
  );
}

/** A game on the board, for the filters: "DEN @ DET", when it starts, and its two teams (away first). */
interface Game { id: string; label: string; tip: string; teams: string[] }

/** The board's games, the first to start first. */
function gamesOf(lines: LineResult[]): Game[] {
  const games = new Map<string, Game & { utc: string }>();
  for (const x of lines) {
    if (!x.game_id || !x.team || !x.opp || games.has(x.game_id)) continue;
    const [away, home] = x.home ? [x.opp, x.team] : [x.team, x.opp];
    games.set(x.game_id, { id: x.game_id, label: `${away} @ ${home}`, tip: x.tip_local || "", teams: [away, home], utc: x.tipoff_utc || "" });
  }
  return [...games.values()].sort((a, b) => a.utc.localeCompare(b.utc) || a.label.localeCompare(b.label));
}

/** "Show lines from": one game, or one team, for the lists below. Both lists start time first, so the
 *  next games to start are at the top. Picking a game narrows the teams to its two. */
function GameFilter({ games, game, team, onGame, onTeam }: {
  games: Game[]; game?: Game; team: string; onGame: (id: string) => void; onTeam: (team: string) => void;
}) {
  const teams = (game ? [game] : games).flatMap((g) => g.teams.map((t) => ({ team: t, tip: g.tip })));
  return (
    <div className="card row gap wrap filters">
      <b>Show lines from</b>
      <label className="inline">Game{" "}
        <select value={game?.id ?? ""} onChange={(e) => onGame(e.target.value)}>
          <option value="">All games</option>
          {games.map((g) => <option key={g.id} value={g.id}>{g.tip} · {g.label}</option>)}
        </select>
      </label>
      <label className="inline">Team{" "}
        <select value={team} onChange={(e) => onTeam(e.target.value)}>
          <option value="">{game ? "Both teams" : "All teams"}</option>
          {teams.map((t) => <option key={t.team} value={t.team}>{t.team} · {t.tip}</option>)}
        </select>
      </label>
      {(game || team) && <button className="ghost small" onClick={() => onGame("")}>Show all</button>}
      <span className="muted small">For the lists below; the lineup has its own start-time buttons.</span>
    </div>
  );
}

type MoreOnlyKind = "all" | "goblin" | "demon";

/** A More-only line's kind, counting a guess ("likely Goblin") as that kind. null when there's no guess. */
const kindOf = (x: LineResult) => (x.line_type === "more_only" ? x.line_hint : x.line_type) ?? null;

/** Goblins and Demons get their own list, with buttons to show just one kind. A line with no guess at
 *  its kind (badge "More only") shows only under All. */
function MoreOnlyLines({ lines, entered }: { lines: LineResult[]; entered: Entered }) {
  const [kind, setKind] = useKept<MoreOnlyKind>("board.moreOnlyKind", "all");
  const shown = kind === "all" ? lines : lines.filter((x) => kindOf(x) === kind);
  const guesses = "Includes the \"likely\" ones: a guess when his standard line wasn't on the pasted board";

  return (
    <div className="card">
      <div className="row between wrap"><h2>More-only lines (Goblins &amp; Demons)</h2>
        <span className="muted small">ranked by the model's chance of More</span></div>
      <p className="muted small">PrizePicks only offers More on these. <b>Goblins</b> are easier lines that pay less, <b>Demons</b> are
        harder lines that pay more, and PrizePicks shows the exact payout when you build the entry, so there's no fixed
        break-even. Type that payout on your slip. These picks are tracked separately on the Results tab.</p>
      <div className="row wrap gap">
        <Seg small label="Which More-only lines" value={kind} onChange={setKind} options={[
          { value: "all", label: "All" },
          { value: "demon", label: "Demons", title: guesses },
          { value: "goblin", label: "Goblins", title: guesses },
        ]} />
        <span className="muted small">{shown.length === lines.length ? plural(lines.length, "line") : `${shown.length} of ${lines.length} lines`}</span>
      </div>
      {shown.length
        ? <ShowInSteps key={kind} items={shown} step={SHOW_FIRST} render={(x, i) => <BoardRow x={x} rank={i + 1} entered={entered} />} />
        : <div className="empty">No {kind === "demon" ? "Demons" : "Goblins"} on this board.</div>}
    </div>
  );
}

/** Your open entries' lines for the board's day, read again whenever the tab is opened or a board
 *  is ranked (an entry may have been saved or deleted since). Only a label: the board works without it. */
function useEnteredLines(date: string): Entered {
  const [entered, setEntered] = useState<Entered>(new Map());
  useEffect(() => {
    let current = true;
    api<{ entries: Entry[] }>("/api/entries").then(({ entries }) => {
      const found: Entered = new Map();
      for (const entry of entries) {
        if (entry.status !== "open") continue;
        for (const p of entry.picks) {
          if (p.game_date !== date) continue;
          const key = slipKey(p.player, p.stat, p.line);
          found.set(key, [...(found.get(key) || []), { side: p.side, entry }]);
        }
      }
      if (current) setEntered(found);
    }).catch(() => {});
    return () => { current = false; };
  }, [date]);
  return entered;
}

/** One ranked line: who, the line, the model's pick and chance, and the + Add button. Clicking the row
 *  opens the same details a Check lines card shows (built the first time it's opened: a full board has
 *  hundreds of rows). `records`: each stat's record on lines like the lineup's, for the losing-record badge. */
function BoardRow({ x, rank, entered, records }: {
  x: LineResult; rank: number; entered: Entered; records?: BoardResult["stat_records"];
}) {
  const record = records?.stats[x.stat];
  const { pickFor, togglePick } = useSlip();
  const [open, setOpen] = useState(false);
  const pick = pickFor(x);
  const side = x.side!;
  const moreOnly = x.sides && x.sides !== "both";
  const edge = x.edge ?? 0;

  return (
    <details className="bline" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className={`brow${pick ? " added" : ""}`}>
        <div className="rank">{rank}</div>
        <div className="bwho"><b>{x.player}</b><span className="chev" aria-hidden="true" />
          <span className="muted small">{x.team} {x.home ? "vs" : "@"} {x.opp}</span>{" "}
          {x.tip_local && <span className="chip" title="When his game starts">{x.tip_local}</span>}
          <div className="small">{x.stat} <b>{x.line}</b> ·{" "}
            {x.yes_no ? `chance it happens ${pct(x.p_over)}`
              : <span className="hint" {...tipProps(TIPS.median)}>average {x.proj}, median {x.q50}</span>}{" "}
            <LineTypeBadge lineType={x.line_type} hint={x.line_hint} />{" "}
            {!x.reliable && <><LessTestedBadge lowMinutes={x.low_minutes} />{" "}</>}
            {x.self_status && <><StatusBadge status={x.self_status} />{" "}</>}
            {record?.verdict === "losing" && <><LosingBadge stat={x.stat} r={record} atLeast={records!.at_least} />{" "}</>}
            <RoleBadge r={x} />{" "}
            {!x.injury_report && <span className="badge w" {...tipProps(TIPS.injuriesGuessed)}>injuries guessed</span>}
          </div>
        </div>
        <div className={`bpick ${side}`}>{side === "more" ? "MORE" : "LESS"}</div>
        <div className="bprob" title={chanceTitle(x, "Model's chance of this side")}>
          <b>{pct(x.p_best)}</b>
          {moreOnly
            ? <div className="small muted">last 10: {x.history?.over10 ?? "?"} of {x.history?.n10 ?? "?"} over</div>
            : <div className={`small ${edge >= 0 ? "pos" : "neg"}`}>{edge >= 0 ? "+" : ""}{(edge * 100).toFixed(1)} vs break-even</div>}
        </div>
        <div className="badd">
          <button className={`ghost small${pick ? " on" : ""}`}
            title={pick ? "On your entry slip. Click to take it off." : "Put this pick on your entry slip"}
            onClick={(e) => {
              e.preventDefault();   // the button sits in the row that opens the details: adding shouldn't open them
              togglePick(x, side);
            }}>
            {pick ? `✓ Added ${pick.side.toUpperCase()}` : "+ Add"}
          </button>
          <InEntryTag uses={entered.get(slipKey(x.player, x.stat, x.line))} side={side} />
        </div>
      </summary>
      {open && (
        <div className="bdetail">
          {x.modeled && !x.yes_no && <div className="small muted">Typical range <TypicalRange r={x} /></div>}
          <Injuries r={x} />
          <RecentGames r={x} />
          {!!x.reasons?.length && <><div className="label">Why the model thinks this</div><ReasonList r={x} /></>}
        </div>
      )}
    </details>
  );
}

/** "In 1 entry · MORE" under a line's + Add button, amber when the model now favours the other side.
 *  Hovering lists the entries. */
function InEntryTag({ uses, side }: { uses?: { side: Side; entry: Entry }[]; side: Side }) {
  if (!uses?.length) return null;
  const sides = [...new Set(uses.map((u) => u.side.toUpperCase()))];
  const against = uses.some((u) => u.side !== side);
  const list = uses.map(({ side: s, entry: e }) =>
    `${e.picks.length}-pick ${e.kind === "power" ? "Power" : "Flex"}, ${money(e.stake)}: ${s.toUpperCase()}`);
  const tip = `Already in your open ${uses.length === 1 ? "entry" : "entries"}: ${list.join(" · ")}.`
    + (against ? ` The model now favours ${side.toUpperCase()}.` : "");
  return (
    <span className={`in-entry${against ? " against" : ""}`} {...tipProps(tip)}>
      In {plural(uses.length, "entry", "entries")} · {sides.join("/")}
    </span>
  );
}

// ------------------------------------------------------------- lines whose game has started
// Followed live: his stat so far, the clock, his pace, and the model's chance from here, every 15
// seconds while this tab is open.
function GamesInProgress({ lines }: { lines: LineResult[] }) {
  const now = useLiveLines(lines.map((r, i) => ({ id: String(i), r })));
  return (
    <div className="card">
      <div className="row between wrap"><h2>Games in progress</h2>
        <span className="muted small">{plural(lines.length, "line")} · live box scores every 15 seconds</span></div>
      <p className="muted small">These games have started. Each line is followed live, with the model's chance from here:
        its pre-game projection updated with his stats so far, his minutes and the time left.</p>
      <ShowInSteps items={lines} step={SHOW_FIRST} render={(x, i) => <StartedRow x={x} live={now[String(i)]} />} />
    </div>
  );
}

function StartedRow({ x, live }: { x: LineResult; live?: LiveState }) {
  return (
    <div className="started-line">
      <div><b>{x.player}</b> <span className="muted small">{x.team} {x.home ? "vs" : "@"} {x.opp}</span>{" "}
        <span className="small">· {x.stat} <b>{x.line}</b> <LineTypeBadge lineType={x.line_type} hint={x.line_hint} /></span></div>
      <LiveBox r={x} x={live} />
    </div>
  );
}
