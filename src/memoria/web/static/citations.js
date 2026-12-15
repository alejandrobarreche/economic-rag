const citationDialog = document.getElementById("citation-dialog");
const citationPreview = document.getElementById("citation-preview");
let previewAnchor, previewTimeout, citationRequest = 0;

function hideCitationPreview() {
  clearTimeout(previewTimeout);
  previewAnchor?.removeAttribute("aria-describedby");
  previewAnchor = null;
  citationPreview.hidden = true;
}

function keepCitationPreview() {
  clearTimeout(previewTimeout);
}

function dismissCitationPreview() {
  keepCitationPreview();
  previewTimeout = setTimeout(hideCitationPreview, 140);
}

citationPreview.onpointerenter = keepCitationPreview;
citationPreview.onpointerleave = dismissCitationPreview;
citationPreview.setAttribute("role", "tooltip");
window.addEventListener("scroll", hideCitationPreview, true);
window.addEventListener("resize", hideCitationPreview);
document.addEventListener("keydown", event => {
  if (event.key === "Escape") hideCitationPreview();
});

function citationElement(tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  return element;
}

function citationLink(citation) {
  try {
    const url = new URL(citation.url);
    if (!["http:", "https:"].includes(url.protocol)) return null;
    if (!url.hash && citation.page_start && /\.pdf$/i.test(url.pathname)) {
      url.hash = "page=" + citation.page_start;
    }
    const link = citationElement("a", "Abrir fuente original");
    link.href = url.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  } catch {
    return null;
  }
}

function withoutCitationMarkers(text) {
  return text.replace(/\s*\[(?:E?\d+)(?:,\s*E?\d+)*\]/g, "");
}

function plainClaim(text) {
  const parsed = document.createElement("template");
  parsed.innerHTML = markdown(withoutCitationMarkers(text));
  return parsed.content.textContent.trim().replace(/\s+/g, " ");
}

function citationFeedback(claims, reportPath, anchor) {
  const form = document.createElement("form");
  form.className = "citation-feedback";
  const fieldset = document.createElement("fieldset");
  const status = citationElement("p", "");
  status.setAttribute("role", "status");
  const submit = citationElement("button", "Esta cita no respalda la afirmación");
  submit.type = "submit";
  const options = claims.map(claim => ({...claim, label: plainClaim(claim.text)}));
  const normalized = withoutCitationMarkers(anchor).replace(/\s+/g, " ").trim();
  const matches = options.filter(({label}) => {
    const body = label.replace(/[.!?]$/, "").trim();
    return body && (normalized === body || normalized.endsWith(" " + body));
  });
  const selected = options.length === 1 ? options[0] : matches.length === 1 ? matches[0] : null;

  fieldset.append(citationElement("legend", selected ? "Afirmación citada" : "¿Qué afirmación quieres marcar?"));
  if (selected) {
    fieldset.append(citationElement("p", selected.label));
  } else {
    for (const {claim_id, label} of options) {
      const choice = document.createElement("input");
      choice.type = "radio";
      choice.required = true;
      choice.name = "claim";
      choice.value = claim_id;
      const row = citationElement("label", label);
      row.prepend(choice);
      fieldset.append(row);
    }
  }
  form.append(fieldset, submit, status);
  form.onsubmit = async event => {
    event.preventDefault();
    const claim_id = selected?.claim_id || new FormData(form).get("claim");
    fieldset.disabled = submit.disabled = true;
    status.textContent = "Guardando aviso…";
    try {
      await api(reportPath, {method: "POST", body: JSON.stringify({claim_id})});
      status.textContent = "Aviso guardado en Revisar citas.";
    } catch (error) {
      fieldset.disabled = submit.disabled = false;
      status.textContent = error.message || "No se pudo guardar el aviso.";
    }
  };
  return form;
}

function renderCitation(content, detail, reportPath, anchor) {
  const {citation, author, period, text, table} = detail;
  const pages = citation.page_end && citation.page_end !== citation.page_start
    ? `pp. ${citation.page_start}–${citation.page_end}` : `p. ${citation.page_start}`;
  const metadata = [
    author, citation.publisher !== author && citation.publisher,
    citation.published && `Publicación: ${citation.published}`,
    period && `Periodo de la evidencia: ${period[0] === period[1] ? period[0] : period.join("–")}`,
    citation.language && `Idioma: ${citation.language}`,
    citation.page_start && pages, citation.section_path.join(" › "),
  ].filter(Boolean);
  content.replaceChildren(citationElement("h3", citation.title));
  if (metadata.length) content.append(citationElement("p", metadata.join(" · ")));
  const link = citationLink(citation);
  if (link) content.append(link);
  if (detail.claims.length) content.append(citationFeedback(detail.claims, reportPath, anchor));
  if (text) {
    const excerpt = citationElement("blockquote", text);
    content.append(excerpt);
    if (detail.context_before || detail.context_after) {
      const context = document.createElement("details");
      context.append(citationElement("summary", "Ver pasajes contiguos"));
      for (const [label, passage] of [
        ["Pasaje anterior", detail.context_before], ["Pasaje siguiente", detail.context_after],
      ]) {
        if (passage) context.append(citationElement("h4", label), citationElement("p", passage));
      }
      content.append(context);
    }
  }
  if (table) {
    const viewport = document.createElement("div");
    viewport.className = "citation-table";
    const grid = document.createElement("table");
    grid.append(citationElement("caption", "Datos de la evidencia"));
    const head = grid.createTHead().insertRow();
    for (const column of table.columns) head.append(citationElement("th", column));
    const body = grid.createTBody();
    for (const values of table.rows) {
      const row = body.insertRow();
      for (const value of values) row.append(citationElement("td", value));
    }
    viewport.append(grid);
    content.append(viewport);
    for (const note of table.notes) content.append(citationElement("p", note));
  }
}

async function openCitationReports() {
  const dialog = document.getElementById("reports-dialog");
  const content = document.getElementById("reports-content");
  content.textContent = "Cargando avisos…";
  dialog.showModal();
  try {
    const reports = await api("/api/citation-reports");
    if (!reports.length) {
      content.textContent = "Todavía no hay citas marcadas.";
      return;
    }
    content.replaceChildren(...reports.map(report => {
      const card = document.createElement("article");
      const link = citationElement("a", "Abrir conversación");
      link.href = `#${encodeURIComponent(report.chat_id)}`;
      link.onclick = () => dialog.close();
      const date = new Date(report.marked_at).toLocaleString("es-ES");
      card.append(
        citationElement("p", date),
        citationElement("h3", report.question),
        citationElement("blockquote", plainClaim(report.text)),
        citationElement("p", `[${report.evidence_id.slice(1)}] ${report.citation.title} · ${report.citation.publisher}`),
        link,
      );
      return card;
    }));
  } catch {
    content.textContent = "No se pudieron cargar los avisos.";
  }
}

function linkCitations(container, ids, path, references) {
  const cache = new Map();
  function load(id) {
    if (!cache.has(id)) {
      cache.set(id, api(`${path}/${id}`).catch(error => {
        cache.delete(id);
        throw error;
      }));
    }
    return cache.get(id);
  }

  function buttonFor(id, anchor) {
    const number = id.slice(1);
    const button = citationElement("button", `[${number}]`);
    button.type = "button";
    button.className = "citation-button";
    button.setAttribute("aria-label", `Consultar fuente ${number}`);
    button.setAttribute("aria-haspopup", "dialog");

    async function preview() {
      if (citationDialog.open) return;
      hideCitationPreview();
      previewAnchor = button;
      const {citation, text, table} = await load(id).catch(() => ({}));
      if (!citation || previewAnchor !== button || !button.isConnected) return;
      (button.closest("dialog") || document.body).append(citationPreview);
      citationPreview.replaceChildren(citationElement("strong", citation.title),
        citationElement("span", text || (table && `${table.rows.length} observaciones`) || ""));
      citationPreview.hidden = false;
      const rect = button.getBoundingClientRect();
      const {offsetWidth, offsetHeight} = citationPreview;
      citationPreview.style.left = `${Math.max(8, Math.min(rect.left, innerWidth - offsetWidth - 8))}px`;
      citationPreview.style.top = `${rect.bottom + offsetHeight + 12 < innerHeight
        ? rect.bottom + 5 : Math.max(8, rect.top - offsetHeight - 5)}px`;
      button.setAttribute("aria-describedby", citationPreview.id);
    }

    button.onpointerenter = event => { if (event.pointerType === "mouse") preview(); };
    button.onpointerleave = dismissCitationPreview;
    button.onfocus = () => { if (button.matches(":focus-visible")) preview(); };
    button.onblur = dismissCitationPreview;
    button.onclick = async () => {
      hideCitationPreview();
      const request = ++citationRequest;
      document.getElementById("citation-title").textContent = `Fuente [${number}]`;
      const content = document.getElementById("citation-content");
      content.textContent = "Cargando evidencia…";
      citationDialog.showModal();
      content.scrollTop = 0;
      try {
        const detail = await load(id);
        if (citationDialog.open && request === citationRequest) {
          renderCitation(content, detail, `${path}/${id}/reports`, anchor);
        }
      } catch {
        if (!citationDialog.open || request !== citationRequest) return;
        const fallback = citationElement("button", "Ver referencia guardada");
        fallback.type = "button";
        fallback.onclick = () => {
          citationDialog.close();
          references.open = true;
          references.querySelector("summary").focus();
        };
        content.replaceChildren(citationElement("p", "El detalle de esta cita no está disponible."), fallback);
      }
    };
    return button;
  }

  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.parentElement.closest("a, button, code") && /\[E\d+/.test(node.data)) nodes.push(node);
  }
  for (const node of nodes) {
    const fragment = document.createDocumentFragment();
    const block = node.parentElement.closest("p, li, blockquote");
    const range = document.createRange();
    if (block && !references.contains(block)) range.selectNodeContents(block);
    let start = 0;
    for (const match of node.data.matchAll(/\[(E\d+(?:,\s*E\d+)*)\]/g)) {
      const group = match[1].split(/,\s*/);
      if (!group.every(id => ids.has(id))) continue;
      let anchor = "";
      if (block && !references.contains(block)) {
        range.setEnd(node, match.index);
        anchor = range.toString();
      }
      fragment.append(node.data.slice(start, match.index), ...group.map(id => buttonFor(id, anchor)));
      start = match.index + match[0].length;
    }
    if (start) {
      fragment.append(node.data.slice(start));
      node.replaceWith(fragment);
    }
  }
}
