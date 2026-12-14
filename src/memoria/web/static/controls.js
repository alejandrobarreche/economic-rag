const icons = {
  copy: '<rect x="8" y="8" width="13" height="13" rx="3"/><path d="M15 5V4a2 2 0 0 0-2-2H5a3 3 0 0 0-3 3v8a2 2 0 0 0 2 2h1"/>',
  cite: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 10h1v2l-1 2m5-4h1v2l-1 2"/>',
  edit: '<path d="m3 21 5-1L21 7l-4-4L4 16zM14 6l4 4"/>',
  retry: '<path d="M4 10a8 8 0 1 1 1 7M4 4v6h6"/>',
  check: '<path d="m5 12 4 4L20 5"/>',
  error: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 4h.01"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  arrow: '<path d="M6 18 18 6M6 6h12v12"/>'
};

function setIcon(button, icon, label) {
  button.title = label;
  button.setAttribute("aria-label", label);
  button.innerHTML = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[icon]}</svg>`;
}

function iconButton(icon, label, action) {
  const button = control("", action);
  button.className = "tool";
  setIcon(button, icon, label);
  return button;
}

function copyButton(text, label = "Copiar") {
  const icon = label === "Copiar" ? "copy" : "cite";
  const button = iconButton(icon, label, async () => {
    try {
      await navigator.clipboard.writeText(text);
      setIcon(button, "check", "Copiado");
    } catch {
      setIcon(button, "error", "No se pudo copiar");
    }
    setTimeout(() => setIcon(button, icon, label), 1800);
  });
  return button;
}

function followUps(series, msg) {
  if (msg.suggestions?.length) return msg.suggestions;
  if (msg.status === "insufficient" || msg.content.includes("**Series disponibles**")) return [];
  // Proponer solo intervalos completos de la propia serie.
  const questions = new Set();
  for (const {name, place, data} of series) {
    const end = Math.max(...data.keys());
    if (!place || !name || data.size <= 6) continue;
    if (![0,1,2,3,4,5].every(n => data.has(end - n))) continue;
    questions.add(`¿Cómo evolucionó el indicador «${name}» en ${place} entre ${end-5} y ${end}?`);
  }
  return [...questions];
}

function suggestions(series, msg, previous) {
  const group = document.createElement("div");
  group.className = "suggestions";
  for (const question of followUps(series, msg, previous).filter(q => q !== previous?.content).slice(0,2)) {
    const button = iconButton("arrow", question, () => reuse(question));
    button.prepend(document.createTextNode(question));
    group.append(button);
  }
  return group;
}
