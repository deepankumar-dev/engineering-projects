(function () {
  "use strict";

  const params = new URLSearchParams(location.search);
  const tabId = parseInt(params.get("tabId"), 10);

  const tabLine = document.getElementById("tab-line");
  const goalInput = document.getElementById("goal");
  const modelInput = document.getElementById("model");
  const runBtn = document.getElementById("run-btn");
  const log = document.getElementById("log");

  chrome.tabs.get(tabId, (tab) => {
    if (chrome.runtime.lastError || !tab) {
      tabLine.textContent = "Could not read the target tab. Close this window and click the extension icon again.";
      runBtn.disabled = true;
      return;
    }
    tabLine.textContent = "Target: " + (tab.title || "") + " — " + tab.url;
  });

  function addEntry(cls, step, title, detail) {
    const el = document.createElement("div");
    el.className = "entry" + (cls ? " " + cls : "");
    el.innerHTML =
      '<div class="step">Step ' + step + "</div>" +
      '<div class="action"></div>' +
      '<div class="detail"></div>';
    el.querySelector(".action").textContent = title;
    el.querySelector(".detail").textContent = detail || "";
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
  }

  function describeAction(action) {
    if (!action) return "";
    if (action.action === "click") return "Click " + action.id;
    if (action.action === "type") return 'Type "' + action.text + '" into ' + action.id;
    if (action.action === "scroll") return "Scroll " + (action.amount || 600) + "px";
    if (action.action === "navigate") return "Navigate to " + action.url;
    if (action.action === "finish") return "Finished: " + (action.message || "");
    return JSON.stringify(action);
  }

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === "step") {
      if (msg.error) {
        addEntry("error", msg.step, "Error", msg.error);
        runBtn.disabled = false;
        return;
      }
      const detail = msg.result && !msg.result.ok ? msg.result.error : "";
      addEntry(msg.done ? "done" : "", msg.step, describeAction(msg.action), detail);
      if (msg.done) runBtn.disabled = false;
    } else if (msg.type === "error") {
      addEntry("error", "-", "Error", msg.error);
      runBtn.disabled = false;
    }
  });

  runBtn.addEventListener("click", () => {
    const goal = goalInput.value.trim();
    const model = modelInput.value.trim() || "qwen2.5:3b";
    if (!goal) {
      goalInput.focus();
      return;
    }
    log.innerHTML = "";
    runBtn.disabled = true;
    chrome.runtime.sendMessage({ type: "run", tabId: tabId, goal: goal, model: model });
  });
})();
