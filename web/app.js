(function () {
  const conversation = document.getElementById("conversation");
  const form = document.getElementById("ask-form");
  const input = document.getElementById("question");
  const send = document.getElementById("send");
  const sendLabel = document.getElementById("send-label");
  const examples = document.getElementById("examples");
  const schemeList = document.getElementById("scheme-list");
  const schemeCount = document.getElementById("scheme-count");
  const schemeToggle = document.getElementById("scheme-toggle");
  const schemePanel = document.getElementById("supported-schemes-list");
  const schemeChevron = document.getElementById("scheme-chevron");
  const intro = document.getElementById("intro");
  const emptyState = document.getElementById("empty-state");
  const configError = document.getElementById("config-error");
  const retryConfig = document.getElementById("retry-config");
  const composerError = document.getElementById("composer-error");
  const charCount = document.getElementById("char-count");

  const inputIdle =
    "w-full flex-1 rounded-md border px-gutter-lg py-gutter-md font-body text-body-lg text-light-on-surface placeholder:text-light-on-surface-variant focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-light-surface-container-low disabled:opacity-60 border-light-outline-variant bg-light-surface-container-lowest focus:border-light-primary focus:ring-light-primary/30";
  const inputInvalid =
    "w-full flex-1 rounded-md border px-gutter-lg py-gutter-md font-body text-body-lg text-light-on-surface placeholder:text-light-on-surface-variant focus:outline-none focus:ring-2 disabled:cursor-not-allowed disabled:bg-light-surface-container-low disabled:opacity-60 border-light-error bg-light-error-container/30 focus:border-light-error focus:ring-light-error/30";

  let config = null;
  let pending = false;
  let maxChars = 300;

  function cloneTemplate(id) {
    return document.getElementById(id).content.cloneNode(true);
  }

  function hideEmptyState() {
    if (emptyState) {
      emptyState.classList.add("hidden");
      emptyState.hidden = true;
    }
  }

  function updateCounter() {
    charCount.textContent = String(input.value.length) + " / " + maxChars;
  }

  function setComposerError(message) {
    if (message) {
      composerError.textContent = message;
      composerError.classList.remove("hidden");
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", "composer-error pii-hint");
      input.className = inputInvalid;
    } else {
      composerError.textContent = "";
      composerError.classList.add("hidden");
      input.removeAttribute("aria-invalid");
      input.setAttribute("aria-describedby", "pii-hint");
      input.className = inputIdle;
    }
  }

  function setComposerEnabled(enabled) {
    input.disabled = !enabled || pending;
    send.disabled = !enabled || pending;
  }

  function setBusy(busy) {
    pending = busy;
    setComposerEnabled(Boolean(config));
    examples.querySelectorAll("button").forEach((button) => {
      button.disabled = busy;
    });
  }

  function appendNode(node) {
    hideEmptyState();
    conversation.appendChild(node);
    conversation.lastElementChild.scrollIntoView({ block: "nearest" });
  }

  function addUser(text) {
    const node = cloneTemplate("tpl-user");
    node.querySelector(".user-text").textContent = text;
    appendNode(node);
  }

  function addLoading() {
    appendNode(cloneTemplate("tpl-loading"));
    return conversation.lastElementChild;
  }

  function fillCitation(root, payload) {
    const link = root.querySelector(".source-link");
    const name = root.querySelector(".source-name");
    const footer = root.querySelector(".answer-footer");
    if (!link || !payload.source_url) return;
    link.href = payload.source_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    name.textContent = "Source: " + payload.source_name;
    footer.textContent = payload.footer || "";
  }

  function addAnswer(payload) {
    if (payload.type === "pii_blocked") {
      addWarning(payload.answer, payload);
      return;
    }
    const node = cloneTemplate("tpl-answer");
    node.querySelector(".answer-text").textContent = payload.answer;
    fillCitation(node, payload);
    appendNode(node);
  }

  function addWarning(text, payload) {
    const node = cloneTemplate("tpl-warning");
    node.querySelector(".alert-text").textContent = text;
    if (payload && payload.source_url) {
      const meta = node.querySelector(".alert-meta");
      meta.classList.remove("hidden");
      fillCitation(node, payload);
    }
    appendNode(node);
  }

  function addError(text) {
    const node = cloneTemplate("tpl-error");
    node.querySelector(".alert-text").textContent = text;
    appendNode(node);
  }

  function showConfig(data) {
    config = data;
    maxChars = data.max_question_chars || 300;
    document.getElementById("title").textContent = data.title;
    document.getElementById("disclaimer").textContent = data.disclaimer;
    document.getElementById("welcome").textContent = data.welcome;
    document.getElementById("pii-hint").textContent = data.pii_hint;
    input.placeholder = data.input_placeholder;
    input.maxLength = maxChars;
    sendLabel.textContent = data.send;
    examples.replaceChildren();
    (data.examples || []).forEach((question) => {
      const node = cloneTemplate("tpl-example");
      const button = node.querySelector("button");
      button.querySelector(".chip-label").textContent = question;
      button.addEventListener("click", () => submitQuestion(question));
      examples.appendChild(node);
    });
    schemeList.replaceChildren();
    (data.schemes || []).forEach((scheme) => {
      const node = cloneTemplate("tpl-scheme");
      node.querySelector(".scheme-name").textContent = scheme.name;
      schemeList.appendChild(node);
    });
    schemeCount.textContent = String((data.schemes || []).length);
    intro.classList.remove("hidden");
    intro.hidden = false;
    configError.classList.add("hidden");
    configError.hidden = true;
    configError.setAttribute("aria-hidden", "true");
    setComposerEnabled(true);
    updateCounter();
  }

  function showConfigFailure() {
    config = null;
    intro.classList.add("hidden");
    intro.hidden = true;
    configError.classList.remove("hidden");
    configError.hidden = false;
    configError.setAttribute("aria-hidden", "false");
    setComposerEnabled(false);
  }

  async function loadConfig() {
    try {
      const response = await fetch("/api/v1/config");
      if (!response.ok) throw new Error("config");
      showConfig(await response.json());
    } catch (_err) {
      showConfigFailure();
    }
  }

  function localError(status) {
    if (status === 422 || status === 413) {
      return "Please enter a valid question of up to " + maxChars + " characters.";
    }
    if (status === 429) return "Too many requests right now. Please retry shortly.";
    if (status === 503) return "The FAQ service is temporarily unavailable. Please try again in a few moments.";
    return "Something went wrong. Please try again.";
  }

  async function submitQuestion(raw) {
    if (pending || !config) return;
    setComposerError("");
    const question = String(raw || "").trim();
    if (!question) {
      setComposerError("Please enter a valid question of up to " + maxChars + " characters.");
      return;
    }
    if (question.length > maxChars) {
      setComposerError("Question exceeds the " + maxChars + "-character limit. Please shorten your question and try again.");
      return;
    }
    if (window.hasPii(question)) {
      input.value = "";
      updateCounter();
      if (config.pii_blocked) addAnswer(config.pii_blocked);
      else addWarning("Please do not share personal details such as identity numbers, account details, or contact information.");
      input.focus();
      return;
    }

    addUser(question);
    setBusy(true);
    const loading = addLoading();
    try {
      const response = await fetch("/api/v1/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: question }),
      });
      loading.remove();
      if (!response.ok) {
        if (response.status === 422 || response.status === 413) {
          setComposerError(localError(response.status));
          input.value = question;
        } else if (response.status === 429) {
          addWarning(localError(response.status));
          input.value = question;
        } else {
          addError(localError(response.status));
          input.value = question;
        }
        updateCounter();
        return;
      }
      addAnswer(await response.json());
      input.value = "";
      updateCounter();
    } catch (_err) {
      loading.remove();
      addError("Network error: could not reach the assistant. Your question is still in the input below so you can send it again.");
      input.value = question;
      updateCounter();
    } finally {
      setBusy(false);
      if (!input.disabled) input.focus();
    }
  }

  schemeToggle.addEventListener("click", () => {
    const open = schemeToggle.getAttribute("aria-expanded") === "true";
    schemeToggle.setAttribute("aria-expanded", open ? "false" : "true");
    schemePanel.classList.toggle("hidden", open);
    schemePanel.hidden = open;
    schemeChevron.classList.toggle("rotate-180", !open);
  });

  input.addEventListener("input", () => {
    setComposerError("");
    updateCounter();
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    submitQuestion(input.value);
  });
  retryConfig.addEventListener("click", loadConfig);
  updateCounter();
  loadConfig();
})();
