# Local Browser Agent

A Chrome extension that acts like a scoped-down version of Claude's browser
automation, but driven entirely by a locally hosted LLM through
[Ollama](https://ollama.com) — no API keys, no cloud calls, nothing leaves
your machine.

You give it a goal in plain English ("search for X and open the first
result"); it reads the clickable/typeable elements on the current page, asks
your local model what to do next, executes that one action (click, type,
scroll, or navigate), and loops — feeding the result back to the model — until
the model says it's done or it hits a 12-step safety limit.

## How it works

- `background.js` — the orchestration loop. On each step it injects a small
  function into the page to list interactive elements (`extractElementsInPage`),
  sends that plus the goal to Ollama's `/api/chat` endpoint (forcing JSON
  output), parses the single action the model returns, and injects another
  function (`performActionInPage`) to actually click/type/scroll/navigate.
- `panel.html` / `panel.js` — the control window (opens as its own popup
  window, not the toolbar popup, so it survives losing focus while the agent
  is running). Shows a running log of every step.
- No content script runs by default — everything is injected on demand via
  `chrome.scripting.executeScript`, scoped to the tab you launched it from.

## Setup

1. **Install Ollama** and pull a small, fast model — this project's other
   local-LLM tools (Reflow, Lakshiya) used `qwen2.5:3b` and `phi3:mini`;
   either works, larger models will be slower per step but more reliable.

   ```
   ollama pull qwen2.5:3b
   ollama serve
   ```

   Leave `ollama serve` running in the background.

2. **Load the extension** in Chrome:
   - Go to `chrome://extensions`
   - Enable "Developer mode" (top right)
   - Click "Load unpacked" and select this `local-browser-agent` folder

3. **Use it**: open any page, click the extension's toolbar icon — a small
   control window opens. Type a goal, confirm the model name matches what you
   pulled, and hit **Run**.

## Notes and limits

- The model only sees a flattened list of visible interactive elements
  (tag, type, and up to 80 characters of visible text) — not a screenshot,
  not the full DOM. It works well for simple, clearly-labeled UI (search
  boxes, buttons, links) and struggles with visually-driven tasks (canvas
  apps, drag-and-drop, complex custom widgets).
- `host_permissions: ["<all_urls>"]` is required so the agent keeps working
  after it navigates to a new page — without it, Chrome's `activeTab`
  permission would be revoked on navigation and the loop would break.
- No CORS setup is needed for Ollama: since `background.js` runs in the
  extension's own context (not the page's), and `http://localhost:11434/*`
  is declared in `host_permissions`, its `fetch()` calls aren't subject to
  page-style CORS restrictions.
- This is a personal/local tool, not published to the Chrome Web Store —
  treat it accordingly (it can click and type on any page you point it at).
