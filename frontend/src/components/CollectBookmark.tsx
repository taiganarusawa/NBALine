// Best lines › the "NBALine: Collect" bookmark. Dragged to the bookmarks bar and clicked on PrizePicks' NBA
// board, it collects each stat tab you click and sends them all here as one board (bookmarklet/collect.js).
// Best lines then reads it from the clipboard and ranks it (readCollected).
import { useEffect, useRef, useState } from "react";
import collector from "../bookmarklet/collect.js?raw";

/** The first line of a collected board, so Best lines only ranks what the bookmark copied. */
export const COLLECTED_MARK = "NBALine collected board";

/** The bookmark's address: the collector without its comments, told where this NBALine is. That's this
 *  page's own address, so a bookmark made on the phone (through Tailscale) sends to the phone's address. */
export function bookmarkletUrl(origin: string) {
  const code = collector.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\n\s*/g, "\n").trim();
  return "javascript:" + encodeURIComponent(`(${code})(${JSON.stringify(origin)}, ${JSON.stringify(COLLECTED_MARK)});void 0`);
}

/** The board the bookmark copied, or null if the clipboard holds something else or can't be read (the
 *  browser asks once whether NBALine may read it). */
export async function readCollected(): Promise<string | null> {
  try {
    const text = await navigator.clipboard.readText();
    return text.startsWith(COLLECTED_MARK) ? text : null;
  } catch {
    return null;
  }
}

export default function CollectBookmark() {
  const link = useRef<HTMLAnchorElement>(null);
  const [copied, setCopied] = useState(false);
  const url = bookmarkletUrl(window.location.origin);
  // React blocks javascript: addresses written in JSX, so the link gets its address here
  useEffect(() => { link.current?.setAttribute("href", url); }, [url]);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch { /* clipboard blocked: the drag still works */ }
  }

  return (
    <details className="collect small">
      <summary>Faster: collect the board with one bookmark</summary>
      <ol>
        <li>Drag this to your bookmarks bar:{" "}
          <a ref={link} className="bookmarklet" title="Drag me to the bookmarks bar"
            onClick={(e) => e.preventDefault()}>NBALine: Collect</a></li>
        <li>On PrizePicks' NBA board, click the bookmark. A small panel opens on the page.</li>
        <li>Click through the stat tabs yourself. Each tab you visit is ticked off in the panel (scroll down first
          if more players load as you scroll).</li>
        <li>Click <b>Send to NBALine</b>. It copies every tab as one board and opens this page, which ranks it. The
          browser asks once whether NBALine may read the clipboard.</li>
      </ol>
      <p className="muted">It only reads what's already on your screen, the same text Ctrl+A copies. It never clicks
        anything or contacts PrizePicks. On a phone, make a bookmark of any page, then edit its address and paste
        in the bookmark's code:{" "}
        <button className="ghost small" onClick={copyCode}>{copied ? "Copied" : "Copy the code"}</button></p>
    </details>
  );
}
