/* Ajustes de la conversación: «Solo fuentes» y el panel.
   state.options guarda solo lo que se aparta de settings.yaml (state.defaults). */
const EFFORT = { disabled: "No", low: "Bajo", medium: "Medio", high: "Alto" };
const LANGUAGE = { es: "Español", en: "Inglés" };
const decimal = (v) => Number(v).toLocaleString("es-ES");

const SETTINGS = [
  { group: "Búsqueda" },
  { key: "max_sources", label: "Máximo de textos", type: "range", min: 1, max: 20, step: 1,
    hint: "Por cada parte de la pregunta; las series de datos no cuentan. Al comparar episodios se añaden algunos más.",
    summary: (v) => `máximo ${v} ${v === 1 ? "texto" : "textos"}` },
  { key: "max_per_document", label: "Textos de un mismo documento", type: "range", min: 1, max: 10, step: 1,
    hint: "Más bajo, fuentes más variadas.",
    summary: (v) => `máximo ${v} por documento` },
  { group: "Redacción", llm: true },
  { key: "temperature", label: "Temperatura", type: "range", min: 0, max: 1, step: 0.1, llm: true,
    hint: "En 0 apenas varía entre intentos; más alta, redacción más libre.",
    summary: (v) => `temperatura ${decimal(v)}` },
  { key: "reasoning_effort", label: "Razonamiento", type: "choice", values: EFFORT, llm: true, api: true,
    hint: "Piensa antes de escribir. Puede tardar varios minutos.",
    summary: (v) => `razonamiento ${EFFORT[v].toLowerCase()}` },
  { key: "answer_language", label: "Idioma de la respuesta", type: "choice", values: LANGUAGE, llm: true,
    summary: (v) => `en ${LANGUAGE[v].toLowerCase()}` },
  { group: "Comprobación y ahorro", llm: true },
  { key: "semantic_check", label: "Comprobar cada afirmación", type: "switch", llm: true,
    hint: "El modelo contrasta su texto con las fuentes. Gasta una llamada más.",
    summary: (v) => v ? "con comprobación" : "sin comprobación" },
  { key: "reuse_answers", label: "Reutilizar respuestas guardadas", type: "switch", llm: true,
    hint: "Repetir una pregunta idéntica no gasta llamadas al modelo.",
    summary: (v) => v ? "respuestas guardadas" : "respuesta nueva" },
];

function optionValue(key) { return state.options[key] ?? state.defaults[key]; }

/* Lo que se aparta de los valores por defecto, para el pie de cada respuesta. */
function optionSummary(options, usesLlm) {
  return SETTINGS.filter((s) => s.key && options?.[s.key] != null && options[s.key] !== state.defaults[s.key] && (usesLlm || !s.llm))
    .map((s) => s.summary(options[s.key]));
}

async function saveOptions() {
  if (!state.chat) return;
  const chat = state.chat;
  chat.options = { ...state.options };
  await api(`/api/chats/${chat.chat_id}`, { method: "PATCH", body: JSON.stringify({ options: chat.options }) });
}

function setOption(key, value) {
  if (value === state.defaults[key]) delete state.options[key];
  else state.options[key] = value;
  renderOptionState();
  saveOptions();
}

function settingRow(s) {
  const row = document.createElement("div");
  row.className = "setting " + s.type;
  const id = "opt-" + s.key;
  const value = optionValue(s.key);
  const hint = s.hint ? `<p id="${id}-hint">${s.hint}</p>` : "";
  const described = s.hint ? `aria-describedby="${id}-hint"` : "";
  if (s.type === "range") {
    row.innerHTML = `<label for="${id}">${s.label}</label><output for="${id}"></output>
      <input type="range" id="${id}" min="${s.min}" max="${s.max}" step="${s.step}" ${described}>${hint}`;
    const input = row.querySelector("input"), out = row.querySelector("output");
    input.value = value ?? s.max;
    const paint = () => {
      out.textContent = decimal(input.value);
      input.style.setProperty("--fill", (input.value - s.min) / (s.max - s.min) * 100 + "%");
    };
    input.oninput = paint;
    input.onchange = () => setOption(s.key, Number(input.value));
    paint();
  } else if (s.type === "switch") {
    row.innerHTML = `<label for="${id}">${s.label}</label><input type="checkbox" role="switch" id="${id}" ${described}>${hint}`;
    const input = row.querySelector("input");
    input.checked = value;
    input.onchange = () => setOption(s.key, input.checked);
  } else {
    row.innerHTML = `<span id="${id}">${s.label}</span><div class="segments" role="radiogroup" aria-labelledby="${id}">` +
      Object.entries(s.values).map(([v, text]) =>
        `<label><input type="radio" name="${id}" value="${v}" ${v === value ? "checked" : ""}><span>${text}</span></label>`).join("") +
      `</div>${hint}`;
    row.onchange = (e) => setOption(s.key, e.target.value);
  }
  const provider = modelById(state.modelId)?.provider;
  const reason = s.llm && state.options.evidence_only ? "Sin efecto con «Solo fuentes»."
    : s.api && provider !== "openai_compatible" ? "Este modelo no permite ajustarlo." : "";
  if (reason) {
    row.classList.add("off");
    row.querySelectorAll("input").forEach((i) => { i.disabled = true; });
    const p = row.querySelector("p");
    if (p && s.api && !state.options.evidence_only) p.textContent = reason;
  }
  return row;
}

function renderSettings() {
  const rows = $("settings-rows");
  rows.replaceChildren();
  let section;
  for (const s of SETTINGS) {
    if (s.group) {
      section = document.createElement("section");
      rows.append(section);
      const h = document.createElement("h3");
      h.textContent = s.group + (s.llm && state.options.evidence_only ? " · solo con modelo" : "");
      section.append(h);
    } else section.append(settingRow(s));
  }
}

/* Botones de la caja de texto, sin rehacer el panel abierto. */
function renderOptionState() {
  const only = !!state.options.evidence_only;
  const changed = Object.keys(state.options).some((k) => k !== "evidence_only");
  $("only-sources").setAttribute("aria-pressed", only);
  $("only-sources").title = only ? "Responde solo con fuentes. Pulsa para volver a usar el modelo"
    : "Responder solo con datos y citas, sin modelo";
  $("settings-btn").classList.toggle("changed", changed);
  $("settings-btn").title = changed ? "Ajustes (modificados)" : "Ajustes";
  $("settings-reset").hidden = !changed;
  $("model-btn").disabled = state.busy || only;
  $("model-btn").title = only ? "Con «Solo fuentes» no se usa ningún modelo" : "Elegir modelo";
}

function renderOptions() { renderOptionState(); renderSettings(); }

function loadOptions(chat) {
  state.options = Object.fromEntries(Object.entries(chat?.options || {}).filter(([, v]) => v !== null));
  if (!state.options.evidence_only) delete state.options.evidence_only;
  for (const key of Object.keys(state.options)) {
    if (state.options[key] === state.defaults[key]) delete state.options[key];
  }
  // Las conversaciones antiguas guardaban «Solo fuentes» como si fuera un modelo.
  if (modelById(state.modelId)?.provider === "none") {
    state.modelId = state.defaultModel;
    state.options.evidence_only = true;
  }
}

/* Desplegables sobre la caja de texto: uno abierto a la vez. */
const POPOVERS = [["model-btn", "model-menu"], ["settings-btn", "settings"]];
function closePopovers(except) {
  for (const [button, panel] of POPOVERS) {
    if (panel === except) continue;
    $(panel).classList.remove("open");
    $(button).setAttribute("aria-expanded", "false");
  }
}
function initOptions() {
  for (const [button, panel] of POPOVERS) {
    $(button).addEventListener("click", () => {
      const open = !$(panel).classList.contains("open");
      closePopovers();
      if (!open) return;
      if (panel === "settings") renderSettings();
      $(panel).style.maxHeight = Math.max(200, $(button).getBoundingClientRect().top - 20) + "px";
      $(panel).classList.add("open");
      $(button).setAttribute("aria-expanded", "true");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && $(panel).classList.contains("open")) { closePopovers(); $(button).focus(); }
    });
  }
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".pick")) closePopovers();
  });
  $("only-sources").onclick = () => {
    setOption("evidence_only", !state.options.evidence_only);
    closePopovers();
  };
  $("settings-reset").onclick = () => {
    state.options = state.options.evidence_only ? { evidence_only: true } : {};
    renderOptions();
    saveOptions();
    $("settings-btn").focus();
  };
}

const KIND = {
  quantitative: ["Datos", '<path d="M4 4v16h16M8 15l4-5 3 3 5-7"/>'],
  qualitative: ["Textos", '<path d="M12 6c-2-1.5-5-2-9-2v14c4 0 7 .5 9 2 2-1.5 5-2 9-2V4c-4 0-7 .5-9 2zm0 0v14"/>'],
  mixed: ["Datos y textos", '<path d="M4 5h16M4 10h7M4 15h5M4 20h5M12 20l3-5 2 2 4-6"/>'],
};
let rotation = 0, exampleKind = "", exampleQuestions = [];

async function rotateExamples() {
  const ticket = ++rotation;
  const seed = Math.floor(Math.random() * 1e6);
  $("examples").setAttribute("aria-busy", "true");
  const questions = await api(`/api/suggestions?n=12&seed=${seed}`).catch(() => null);
  if (ticket !== rotation) return;
  $("examples").removeAttribute("aria-busy");
  exampleQuestions = questions;
  renderExamples();
}

function selectExampleType(event) {
  const selected = event.target.closest("button[data-kind]");
  if (!selected) return;
  exampleKind = selected.dataset.kind;
  for (const button of $("example-types").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button === selected));
  }
  renderExamples();
}

function renderExamples() {
  if ($("examples").hasAttribute("aria-busy")) return;
  const questions = (exampleQuestions || []).filter(q => !exampleKind || q.type === exampleKind).slice(0, 4);
  if (!questions.length) {
    $("examples").textContent = exampleQuestions
      ? "No hay preguntas sugeridas de este tipo." : "No se pudieron cargar las sugerencias.";
    return;
  }
  $("examples").replaceChildren(...questions.map((q) => {
    const [kind, path] = KIND[q.type] || KIND.mixed;
    const b = document.createElement("button");
    b.type = "button";
    b.title = q.reason;
    b.innerHTML = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${path}</svg>
      <span><small>${kind}</small>${esc(q.question)}</span>`;
    b.onclick = () => reuse(q.question);
    return b;
  }));
}
