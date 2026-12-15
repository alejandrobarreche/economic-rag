const evaluation = {
  dialog: document.getElementById("evaluation-dialog"),
  banks: [],
  runs: new Map(),
  questions: [],
  selected: null,
  request: 0,
};

function evaluationBankName(bank) {
  return bank ? `Banco ${bank}` : "Banco principal";
}

function evaluationStatus(status) {
  return ({
    complete: "Completa", partial: "Parcial", insufficient: "Sin evidencia suficiente",
    evidence_only: "Solo evidencias", error: "Error de ejecución", no_index: "Sin índice",
  })[status] || status || "Sin resultado guardado";
}

function evaluationDate(timestamp) {
  return new Date(timestamp).toLocaleString("es-ES", {dateStyle: "short", timeStyle: "short"});
}

function evaluationOption(value, label) {
  const opt = document.createElement("option");
  opt.value = value;
  opt.textContent = label;
  return opt;
}

function evaluationRunDetail(run) {
  if (!run) return Promise.resolve(null);
  if (!evaluation.runs.has(run.run_id)) {
    evaluation.runs.set(run.run_id, api(`/api/evaluation/runs/${encodeURIComponent(run.run_id)}`).catch(error => {
      evaluation.runs.delete(run.run_id);
      throw error;
    }));
  }
  return evaluation.runs.get(run.run_id);
}

function showEvaluationAnswer(item) {
  const panel = $("evaluation-answer");
  panel.replaceChildren();
  panel.scrollTop = 0;
  if (!item) return;
  const {bank, question, result, run} = item;
  const title = document.createElement("h3");
  title.textContent = result?.question || question.question;
  const meta = document.createElement("p");
  meta.className = "evaluation-meta";
  meta.textContent = [
    evaluationBankName(bank), question.id, run && evaluationDate(run.timestamp),
    run && (run.evidence_only ? "Solo evidencias" : run.llm_model),
  ].filter(Boolean).join(" · ");
  const status = document.createElement("p");
  status.className = "evaluation-status";
  const expected = evaluationStatus(result?.expected_status || question.expected_status);
  status.textContent = `${evaluationStatus(result?.status)} · Esperada: ${expected}`;
  panel.append(meta, title, status);
  if (!result?.answer) {
    const message = document.createElement("p");
    message.textContent = result?.error || "No hay una respuesta guardada para esta pregunta en la ejecución seleccionada.";
    panel.append(message);
    return;
  }
  const answer = document.createElement("div");
  answer.className = "md";
  const citationPath = result.trace_id &&
    `/api/evaluation/runs/${encodeURIComponent(run.run_id)}/questions/${encodeURIComponent(question.id)}/citations`;
  enhanceAnswer(answer, result.answer, [], citationPath);
  panel.append(answer, copyButton(displayText(result.answer), "Copiar con citas"));
}

function evaluationMatches(text) {
  return text.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");
}

function renderEvaluationQuestions() {
  const term = evaluationMatches($("evaluation-search").value.trim());
  const visible = evaluation.questions.filter(({question, result}) =>
    evaluationMatches(`${question.id} ${result?.question || question.question}`).includes(term));
  const count = visible.length;
  $("evaluation-count").textContent = count === 1 ? "1 pregunta" : `${count} preguntas`;
  if (!visible.includes(evaluation.selected)) evaluation.selected = visible[0] || null;
  $("evaluation-list").replaceChildren(...visible.map(item => {
    const {bank, question, result} = item;
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(item === evaluation.selected));
    const subtitle = document.createElement("small");
    subtitle.textContent = `${evaluationBankName(bank)} · ${question.id}`;
    button.append(subtitle, document.createTextNode(result?.question || question.question));
    button.onclick = () => {
      evaluation.selected = item;
      $("evaluation-list").querySelector('[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
      button.setAttribute("aria-pressed", "true");
      showEvaluationAnswer(item);
    };
    return button;
  }));
  showEvaluationAnswer(evaluation.selected);
}

async function loadEvaluationQuestions() {
  const ticket = ++evaluation.request;
  evaluation.questions = [];
  evaluation.selected = null;
  $("evaluation-count").textContent = "Cargando preguntas…";
  $("evaluation-list").replaceChildren();
  showEvaluationAnswer(null);
  const bankIndex = $("evaluation-bank").value;
  const banks = bankIndex === "" ? evaluation.banks : [evaluation.banks[Number(bankIndex)]];
  const selectedRun = $("evaluation-run").value;
  try {
    const runs = await Promise.all(banks.map(bank => evaluationRunDetail(
      bankIndex === "" ? bank.runs[0] : bank.runs.find(run => run.run_id === selectedRun),
    ).then(run => ({bank, run}))));
    if (ticket !== evaluation.request || !evaluation.dialog.open) return;
    evaluation.questions = runs.flatMap(({bank, run}) => {
      const results = new Map((run?.results || []).map(result => [result.id, result]));
      const questions = new Map(bank.questions.map(question => [question.id, question]));
      for (const result of results.values()) {
        if (!questions.has(result.id)) questions.set(result.id, result);
      }
      return [...questions.values()].map(question => ({
        bank: bank.bank, question, run, result: results.get(question.id),
      }));
    });
    renderEvaluationQuestions();
  } catch {
    if (ticket === evaluation.request) $("evaluation-count").textContent = "No se pudo cargar la ejecución guardada.";
  }
}

function selectEvaluationBank() {
  const index = $("evaluation-bank").value;
  const runs = index === "" ? [] : evaluation.banks[Number(index)].runs;
  $("evaluation-run-filter").hidden = !runs.length;
  $("evaluation-run").replaceChildren(...runs.map(run => evaluationOption(run.run_id,
    `${evaluationDate(run.timestamp)} · ${run.n_questions} preguntas · ${run.evidence_only ? "Solo evidencias" : run.llm_model || run.run_id}`)));
  loadEvaluationQuestions();
}

async function openEvaluation() {
  evaluation.runs.clear();
  $("evaluation-search").value = "";
  const bank = $("evaluation-bank");
  bank.replaceChildren(evaluationOption("", "Todos los bancos"));
  bank.disabled = true;
  $("evaluation-run-filter").hidden = true;
  $("evaluation-count").textContent = "Cargando archivo…";
  $("evaluation-list").replaceChildren();
  showEvaluationAnswer(null);
  evaluation.questions = [];
  evaluation.selected = null;
  evaluation.dialog.showModal();
  const ticket = ++evaluation.request;
  try {
    const banks = await api("/api/evaluation");
    if (ticket !== evaluation.request || !evaluation.dialog.open) return;
    evaluation.banks = banks;
    banks.forEach(({bank: name}, index) => bank.append(evaluationOption(String(index), evaluationBankName(name))));
    bank.disabled = false;
    selectEvaluationBank();
  } catch {
    if (ticket === evaluation.request) $("evaluation-count").textContent = "No se pudo abrir el archivo de evaluación.";
  }
}

document.getElementById("open-evaluation").onclick = openEvaluation;
document.getElementById("evaluation-bank").onchange = selectEvaluationBank;
document.getElementById("evaluation-run").onchange = loadEvaluationQuestions;
evaluation.dialog.addEventListener("close", hideCitationPreview);
document.getElementById("evaluation-search").oninput = () => {
  if (evaluation.questions.length) renderEvaluationQuestions();
};
