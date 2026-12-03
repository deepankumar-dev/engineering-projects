const MAX_STEPS = 12;
const OLLAMA_URL = "http://localhost:11434/api/chat";

const SYSTEM_PROMPT = [
  "You control a web browser tab to accomplish a user's goal.",
  "Each turn you receive the goal plus the current page's URL, title, and a list of interactive",
  "elements (each with an id, tag, type, and visible text).",
  "Reply with ONLY one JSON object, no prose and no markdown fences, choosing exactly one next action:",
  '{"action":"click","id":"<element id>"}',
  '{"action":"type","id":"<element id>","text":"<text to enter>"}',
  '{"action":"scroll","amount":600}',
  '{"action":"navigate","url":"<absolute url>"}',
  '{"action":"finish","message":"<short summary of the outcome>"}',
  "Only reference ids that appear in the provided element list.",
  "Use finish as soon as the goal is accomplished, looks impossible, or you would repeat a failed action."
].join(" ");

chrome.action.onClicked.addListener((tab) => {
  chrome.windows.create({
    url: chrome.runtime.getURL("panel.html") + "?tabId=" + tab.id,
    type: "popup",
    width: 420,
    height: 680
  });
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "run") {
    runAgent(msg.tabId, msg.goal, msg.model).catch((err) => {
      chrome.runtime.sendMessage({ type: "error", error: String(err && err.message ? err.message : err) }).catch(() => {});
    });
    sendResponse({ ok: true });
  }
  return true;
});

// --- Functions injected into the page via chrome.scripting.executeScript ---
// These run in the PAGE's context, not the extension's — no closures over
// anything outside this file's scope.

function extractElementsInPage() {
  var selector = 'a[href], button, input, textarea, select, [role="button"], [onclick], [tabindex]';
  var nodes = document.querySelectorAll(selector);
  var results = [];
  for (var i = 0; i < nodes.length && results.length < 120; i++) {
    var el = nodes[i];
    var rect = el.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) continue;
    var style = window.getComputedStyle(el);
    if (style.visibility === "hidden" || style.display === "none") continue;
    var id = "agent-" + (results.length + 1);
    el.setAttribute("data-agent-id", id);
    var text = (el.innerText || el.value || el.getAttribute("aria-label") || el.getAttribute("placeholder") || "")
      .trim().replace(/\s+/g, " ").slice(0, 80);
    results.push({ id: id, tag: el.tagName.toLowerCase(), type: el.type || null, text: text });
  }
  return { url: location.href, title: document.title, elements: results };
}

function performActionInPage(action) {
  function findEl(id) { return document.querySelector('[data-agent-id="' + id + '"]'); }
  try {
    if (action.action === "click") {
      var el = findEl(action.id);
      if (!el) return { ok: false, error: "Element not found: " + action.id };
      el.scrollIntoView({ block: "center" });
      el.click();
      return { ok: true };
    }
    if (action.action === "type") {
      var el2 = findEl(action.id);
      if (!el2) return { ok: false, error: "Element not found: " + action.id };
      el2.focus();
      var proto = el2 instanceof HTMLTextAreaElement ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
      var setter = Object.getOwnPropertyDescriptor(proto, "value");
      if (setter && setter.set) setter.set.call(el2, action.text);
      else el2.value = action.text;
      el2.dispatchEvent(new Event("input", { bubbles: true }));
      el2.dispatchEvent(new Event("change", { bubbles: true }));
      return { ok: true };
    }
    if (action.action === "scroll") {
      window.scrollBy(0, action.amount || 600);
      return { ok: true };
    }
    if (action.action === "navigate") {
      location.href = action.url;
      return { ok: true };
    }
    return { ok: false, error: "Unknown action: " + action.action };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

// --- Extension-side helpers ---

async function extractElements(tabId) {
  const [{ result }] = await chrome.scripting.executeScript({ target: { tabId }, func: extractElementsInPage });
  return result;
}

async function performAction(tabId, action) {
  const [{ result }] = await chrome.scripting.executeScript({ target: { tabId }, func: performActionInPage, args: [action] });
  return result;
}

function sendStep(payload) {
  chrome.runtime.sendMessage(Object.assign({ type: "step" }, payload)).catch(() => {});
}

async function callOllama(model, messages) {
  let res;
  try {
    res = await fetch(OLLAMA_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: model, messages: messages, format: "json", stream: false, options: { temperature: 0.1 } })
    });
  } catch (e) {
    throw new Error("Could not reach Ollama at localhost:11434 — is `ollama serve` running?");
  }
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error("Ollama request failed (" + res.status + "): " + body.slice(0, 200));
  }
  const data = await res.json();
  return data.message && data.message.content;
}

function parseAction(raw) {
  if (!raw) throw new Error("Empty response from model.");
  let jsonText = raw.trim();
  const match = jsonText.match(/\{[\s\S]*\}/);
  if (match) jsonText = match[0];
  return JSON.parse(jsonText);
}

async function runAgent(tabId, goal, model) {
  const messages = [{ role: "system", content: SYSTEM_PROMPT }];

  for (let step = 1; step <= MAX_STEPS; step++) {
    let page;
    try {
      page = await extractElements(tabId);
    } catch (e) {
      sendStep({ step: step, error: "Could not read the page: " + String(e) });
      return;
    }

    messages.push({
      role: "user",
      content: JSON.stringify({ goal: goal, url: page.url, title: page.title, elements: page.elements })
    });

    let raw;
    try {
      raw = await callOllama(model, messages);
    } catch (e) {
      sendStep({ step: step, error: String(e.message || e) });
      return;
    }

    let action;
    try {
      action = parseAction(raw);
    } catch (e) {
      sendStep({ step: step, error: "Model reply wasn't valid JSON: " + raw });
      return;
    }

    messages.push({ role: "assistant", content: JSON.stringify(action) });

    if (action.action === "finish") {
      sendStep({ step: step, action: action, done: true });
      return;
    }

    const result = await performAction(tabId, action);
    sendStep({ step: step, action: action, result: result });

    if (action.action === "navigate") {
      await new Promise((r) => setTimeout(r, 1200));
    }
    messages.push({ role: "user", content: "Result: " + JSON.stringify(result) });
  }

  sendStep({ step: MAX_STEPS, done: true, action: { action: "finish", message: "Stopped after reaching the step limit." } });
}
