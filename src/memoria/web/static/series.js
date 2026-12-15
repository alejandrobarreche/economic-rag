// El Markdown original se conserva en el historial y al copiar con citas.
function displayText(source) {
  // Las abstenciones antiguas podían incluir el texto interno del seguimiento.
  return source.replace(/No hay fragmentos de texto suficientemente relevantes sobre «[^\n]*?\(Tema anterior: [^\n]*?\)» en las fuentes incorporadas\./g,
    "No encontré textos que respalden una respuesta sobre ese tema.");
}

function readingText(source, showCitations = false) {
  const text = displayText(source).split(/^## Fuentes\s*$/m)[0]
    .replace(/^No dispongo de evidencia suficiente para responder\n/, "No dispongo de evidencia suficiente para responder.\n\n")
    .replace(/^## (Resumen|Tablas de datos)\s*$/gm, "")
    .replace(/^\*\*(\[E\d+\] )(.+?) — .*\*\*$/gm, showCitations ? "**$1$2**" : "**$2**")
    .replace(/(\d) índice \((\d{4}(?:[-–]\d{4})? = 100)\)/g, "$1 puntos")
    .trim();
  return showCitations ? text : text
    .replace(/^\*\*\[E\d+\]\*\* +/gm, "")
    .replace(/ *\[E\d+(?:,\s*E\d+)*\]/g, "");
}

function enhanceAnswer(container, source, prior, citationPath) {
  const sources = displayText(source).split(/^## Fuentes\s*$/m)[1];
  container.innerHTML = markdown(readingText(source, Boolean(sources && citationPath)));
  const tables = [...container.querySelectorAll("table")];
  const series = extractSeries(tables);
  const panel = comparison(series);
  const heading = tables[0]?.previousElementSibling;
  if (heading?.textContent === "Series disponibles") container.classList.add("inventory");
  const anchor = heading?.matches("p:has(strong:only-child)") ? heading : tables[0];
  if (panel) {
    const details = document.createElement("details");
    details.innerHTML = "<summary>Tablas y descargas</summary>";
    anchor.before(panel, details);
    // Conservar las notas y advertencias de cada serie junto a su tabla.
    let node = anchor;
    const notes = tables.at(-1).nextElementSibling;
    const end = notes?.matches("ul") ? notes.nextElementSibling : notes;
    while (node && node !== end) {
      const next = node.nextElementSibling;
      details.append(node);
      node = next;
    }
  } else if (series.length > 1) {
    const note = document.createElement("p");
    note.className = "meta";
    note.textContent = "Muestro las series por separado. Para compararlas necesito dos años comunes y, si las unidades difieren, un valor inicial positivo en cada serie.";
    anchor.before(note);
  } else if (series.length === 1 && prior.length) {
    const combined = comparison([...series, ...prior.filter(s => s.key !== series[0].key)]);
    if (combined) {
      const details = document.createElement("details");
      details.innerHTML = "<summary>Comparar con la respuesta anterior</summary>";
      details.append(combined);
      anchor.before(details);
    }
  }
  tables.forEach(table => enhanceTable(table, !panel));
  if (sources) {
    const details = document.createElement("details");
    const ids = [...sources.matchAll(/^- \[(E\d+)\]/gm)].map(match => match[1]);
    const count = ids.length;
    details.innerHTML = '<summary>' + (count === 1 ? "1 fuente" : (count || "") + " fuentes") +
      '</summary>' + markdown(sources);
    if (!citationPath) {
      details.innerHTML += '<details><summary>Ver respuesta con citas</summary>' +
        markdown(displayText(source).split(/^## Fuentes\s*$/m)[0]) + '</details>';
    }
    container.append(details);
    if (citationPath) linkCitations(container, new Set(ids), citationPath, details);
  }
  return series;
}

function control(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.onclick = action;
  return button;
}

function downloadCSV(rows) {
  const quote = value => '"' + value.replace(/"/g, '""').replace(/^(?=[=+@]|-(?!\d))/, "'") + '"';
  const csv = rows.map(row => row.map(quote).join(";")).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff", csv], {type:"text/csv;charset=utf-8"}));
  a.download = "datos.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function enhanceTable(table, initial) {
  const [headers, ...rows] = Array.from(table.rows, row => Array.from(row.cells, cell => cell.textContent));
  if (!rows.length || rows.some(row => row.length !== headers.length)) return;
  const panel = document.createElement("section");
  panel.className = "series";
  table.replaceWith(panel);
  const bar = document.createElement("div");
  bar.className = "series-bar";
  const viewport = document.createElement("div");
  viewport.className = "rows";
  viewport.append(table);
  panel.append(bar, viewport);

  const metadata = [];
  const period = headers.indexOf("Periodo"), value = headers.indexOf("Valor");
  let single = period >= 0 && value >= 0;
  if (single) {
    headers.forEach((name, i) => {
      if (i === period || i === value) return;
      const item = rows[0][i];
      if (!rows.every(row => row[i] === item)) { single = false; return; }
      for (const row of table.rows) row.cells[i].hidden = true;
      if (!item || ["—", "No aplica"].includes(item)) return;
      if (name === "Indicador" && panel.previousElementSibling?.textContent === item) return;
      metadata.push(name === "Año base" ? "Base " + item : name === "Fuente" ? item.toUpperCase() : item);
    });
    for (const row of table.rows) row.cells[value].classList.add("numeric");
  }
  if (metadata.length) {
    const caption = document.createElement("div");
    caption.className = "caption";
    caption.textContent = metadata.join(" · ");
    panel.prepend(caption);
  }

  const years = rows.map(row => Number(row[period]));
  const values = rows.map(row => Number(row[value]?.replace(/\./g, "").replace(",", ".")));
  // No unir huecos, series distintas o periodos ambiguos.
  if (single && rows.length > 1 && rows.every((row,i) =>
    /^\d{4}$/.test(row[period]) && (!i || years[i] === years[i-1]+1) &&
    /^-?\d+(?:\.\d{3})*(?:,\d+)?$/.test(row[value]) && Number.isFinite(values[i]))) {
    const chart = lineChart(years, [{values, labels:rows.map(row => row[value])}]);
    panel.append(chart);
    function showChart(active) {
      chart.hidden = !active;
      viewport.hidden = active;
      plot.setAttribute("aria-pressed", active);
      grid.setAttribute("aria-pressed", !active);
    }
    const plot = control("Gráfica", () => showChart(true));
    const grid = control("Tabla", () => showChart(false));
    bar.append(plot, grid);
    showChart(initial);
  }
  const csv = iconButton("download", "Descargar CSV", () => downloadCSV([headers, ...rows]));

  bar.append(csv);
}

function extractSeries(tables) {
  const groups = new Map();
  for (const table of tables) {
    const [headers, ...rows] = Array.from(table.rows, row => Array.from(row.cells, cell => cell.textContent));
    const period = headers.indexOf("Periodo"), value = headers.indexOf("Valor");
    if (period < 0 || value < 0 || !headers.includes("Indicador") || !headers.includes("Unidad")) continue;
    for (const row of rows) {
      if (row.length !== headers.length || !/^\d{4}$/.test(row[period])) continue;
      const key = JSON.stringify(row.filter((_, i) => i !== period && i !== value));
      const field = name => row[headers.indexOf(name)] || "";
      if (!groups.has(key)) groups.set(key, {
        key, name:field("Indicador"), place:field("Territorio"), unit:field("Unidad"),
        basis:field("Nominal/real"), base:field("Año base"), source:field("Fuente"), data:new Map()
      });
      const series = groups.get(key);
      const year = Number(row[period]), label = row[value];
      if (!/^-?\d+(?:\.\d{3})*(?:,\d+)?$/.test(label)) continue;
      const number = Number(label.replace(/\./g, "").replace(",", "."));
      if (!Number.isFinite(number)) continue;
      if (series.data.has(year) && series.data.get(year).number !== number) series.conflict = true;
      series.data.set(year, {number, label});
    }
  }
  return [...groups.values()].filter(s => !s.conflict && s.data.size >= 2);
}

function comparison(series) {
  if (series.length < 2) return null;
  const first = series[0];
  const years = [...first.data.keys()].filter(year => series.every(s => s.data.has(year))).sort((a,b) => a-b);
  if (years.length < 2) return null;
  const percentages = series.every(s => s.unit.startsWith("%"));
  const indexed = !percentages && !series.every(s =>
    s.unit === first.unit && s.basis === first.basis && s.base === first.base);
  if (indexed && series.some(s => s.data.get(years[0]).number <= 0)) return null;
  const lines = series.map(s => {
    const base = s.data.get(years[0]).number;
    const points = years.map(year => s.data.get(year));
    const qualifier = [s.basis, s.base].filter(item => item && !["—","No aplica"].includes(item));
    return {
      name:[s.name, s.place, ...qualifier, s.source.toUpperCase()].filter(Boolean).join(" · "),
      values:points.map(p => indexed ? p.number / base * 100 : p.number),
      labels:points.map(p => p.label + " " + s.unit),
    };
  });
  const panel = document.createElement("section");
  panel.className = "series comparison";
  const caption = document.createElement("div");
  caption.className = "caption";
  const unit = indexed ? `Índice · ${years[0]} = 100 · Valores originales en la leyenda`
    : percentages ? "Porcentajes" : first.unit;
  caption.textContent = unit + " · Años comunes";
  panel.append(caption, lineChart(years, lines));
  return panel;
}

function lineChart(years, lines) {
  const colors = ["#995327","#137579","#7051a6","#b03b64","#4863a2","#537525"];
  const values = lines.flatMap(line => line.values);
  const low = Math.min(...values), high = Math.max(...values);
  const last = years.length - 1;
  const x = i => 12 + 536 * (years[i] - years[0]) / (years[last] - years[0]);
  const y = n => high === low ? 84 : 152 - (n-low) * 136 / (high-low);
  const chart = document.createElement("div");
  chart.className = "chart";
  const format = new Intl.NumberFormat("es-ES", {maximumFractionDigits:2});
  const scale = high === low ? [low] : [high,low];
  const multi = lines.length > 1;
  const paths = lines.map((line,k) => {
    const color = colors[k % colors.length];
    const d = line.values.map((v,i) =>
      (i && years[i] === years[i-1]+1 ? "L" : "M") + x(i) + " " + y(v)).join(" ");
    const isolated = line.values.map((v,i) =>
      years[i-1] !== years[i]-1 && years[i+1] !== years[i]+1 ?
        `<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${color}"/>` : "").join("");
    return `<g>${!multi && high !== low ? `<path d="${d}L548 152H12Z" fill="${color}" opacity=".09"/>` : ""}
      <path d="${d}" stroke="${color}" stroke-width="3" stroke-linejoin="round" fill="none"/>
      ${isolated}<circle class="marker" r="6" fill="${color}" stroke="white" stroke-width="2"/></g>`;
  }).join("");
  chart.innerHTML = `<output></output>
    <div class="plot">
      <div class="scale">${scale.map(n => `<span>${format.format(n)}</span>`).join("")}</div>
      <div class="curve">
        <svg viewBox="0 0 560 168" aria-hidden="true">
          <path d="M12 16H548M12 84H548M12 152H548" stroke="#e9e5e0" stroke-dasharray="4 4"/>
          <line y1="8" y2="157" stroke="#98512a" stroke-dasharray="3 3"/>
          ${paths}
        </svg>
        <input type="range" aria-label="Explorar años" min="0" max="${last}" value="${last}">
        <footer><span>${years[0]}</span><span>${years[last]}</span></footer>
      </div>
    </div>`;
  const slider = chart.querySelector("input");
  const markers = chart.querySelectorAll(".marker"), guide = chart.querySelector("line");
  const legend = lines.map((line,k) => {
    if (!multi) return;
    const item = control("", () => {
      const group = markers[k].parentNode;
      const hide = group.style.display !== "none";
      if (hide && chart.querySelectorAll('[aria-pressed="true"]').length === 1) return;
      group.style.display = hide ? "none" : "";
      item.setAttribute("aria-pressed", !hide);
    });
    item.className = "legend";
    item.style.setProperty("--series", colors[k % colors.length]);
    item.setAttribute("aria-pressed", "true");
    const name = document.createElement("span"), value = document.createElement("strong");
    name.textContent = line.name;
    item.append(name, value);
    chart.append(item);
    return value;
  });
  function inspect(i) {
    slider.value = i;
    const label = years[i] + " · " + lines.map(line => (multi ? line.name + " " : "") + line.labels[i]).join(", ");
    slider.setAttribute("aria-valuetext", label);
    chart.querySelector("output").value = multi ? years[i] : label;
    markers.forEach((marker,k) => {
      marker.setAttribute("cx", x(i));
      marker.setAttribute("cy", y(lines[k].values[i]));
      if (multi) legend[k].textContent = lines[k].labels[i];
    });
    guide.setAttribute("x1", x(i));
    guide.setAttribute("x2", x(i));
  }
  slider.oninput = () => inspect(+slider.value);
  // La posición depende del año, incluso si hay intervalos sin observaciones.
  function point(event) {
    const pos = 12 + 536 * (event.clientX - slider.getBoundingClientRect().left) / slider.clientWidth;
    const nearest = years.reduce((best, _, i) => Math.abs(x(i)-pos) < Math.abs(x(best)-pos) ? i : best, 0);
    inspect(nearest);
  };
  slider.onpointerdown = event => {
    event.preventDefault();
    slider.focus({preventScroll:true});
    slider.setPointerCapture(event.pointerId);
    point(event);
  };
  slider.onpointermove = point;
  inspect(last);
  return chart;
}
