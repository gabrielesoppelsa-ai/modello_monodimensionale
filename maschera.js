(() => {
  "use strict";

  const form = document.getElementById("form-calcolo");
  const pointsInput = document.getElementById("punti");
  const levelInput = document.getElementById("livello");
  const roughnessInput = document.getElementById("roughness");
  const roughnessSystemInput = document.getElementById("roughness_system");
  const roughnessLabel = document.getElementById("roughness-label");
  const roughnessHelp = document.getElementById("roughness-help");
  let previousRoughnessSystem = roughnessSystemInput.value;
  const frictionSlopeInput = document.getElementById("friction_slope");
  const button = document.getElementById("calcola");
  const errorBox = document.getElementById("errore");
  const results = document.getElementById("risultati");
  const canvas = document.getElementById("sezione");
  const profileForm = document.getElementById("form-profilo");
  const profileButton = document.getElementById("calcola-profilo");
  const docxButton = document.getElementById("scarica-docx");
  const pdfButton = document.getElementById("scarica-pdf");
  const reportStatus = document.getElementById("stato-relazione");
  const profileErrorBox = document.getElementById("errore-profilo");
  const profileResults = document.getElementById("risultati-profilo");
  const profileCanvas = document.getElementById("canvas-profilo");
  const profileModeInput = document.getElementById("profile_mode");
  const calculationModeInput = document.getElementById("calculation_mode");
  const referencePanel = document.getElementById("reference-panel");
  const referenceTitle = document.getElementById("titolo-input");
  const uniformResults = document.querySelectorAll(".uniform-result");
  const uniformOnlyFields = document.querySelectorAll(".uniform-only");
  const profilePanel = document.getElementById("profile-panel");
  const variableSections = document.getElementById("variable-sections");
  const sectionsInput = document.getElementById("sections_text");
  const sectionCountInput = document.getElementById("section_count");
  const sectionsEditor = document.getElementById("sections-editor");
  const prismaticFields = document.querySelectorAll(".prismatic-field");
  const REPORT_URLS = {
    docx: "/api/relazione-docx",
    pdf: "/api/relazione-pdf"
  };
  let lastProfilePayload = null;
  let sectionModels = [];
  const profileFields = {
    discharge: document.getElementById("profile_discharge"),
    downstreamLevel: document.getElementById("profile_downstream_level"),
    length: document.getElementById("profile_length"),
    reaches: document.getElementById("profile_reaches"),
    bedSlope: document.getElementById("profile_bed_slope"),
    alpha: document.getElementById("profile_alpha")
  };

  function formatNumber(value) {
    return Number(value).toFixed(6);
  }

  function formatCoefficient(value) {
    return Number(value).toFixed(9);
  }

  function formatAxis(value) {
    return String(Number(value.toFixed(2)));
  }

  function formatEquivalent(value) {
    return value === null ? "non calcolabile (sezione asciutta)" : formatCoefficient(value);
  }

  function updateRoughnessLabel() {
    const strickler = roughnessSystemInput.value === "strickler";
    const name = strickler ? "Gauckler–Strickler K_s" : "Manning n";
    const symbol = strickler ? "K_s" : "n";
    const unit = strickler ? "m^(1/3)/s" : "s/m^(1/3)";
    roughnessLabel.textContent = `Coefficienti di ${name} (uno per porzione)`;
    roughnessHelp.textContent = `Un valore ${symbol} in ${unit} per ogni segmento, nell'ordine sponda sinistra, fondo, sponda destra. Cambiando sistema, i valori vengono convertiti automaticamente con K_s = 1/n. Separali con virgole o vai a capo; serve un coefficiente per ogni segmento (punti meno uno).`;
  }

  function updateEditorState() {
    const enabled = profileModeInput.value === "variable";
    sectionCountInput.disabled = !enabled;
    sectionsEditor.querySelectorAll("input, button").forEach(control => {
      control.disabled = !enabled;
    });
  }

  function updateProfileMode() {
    const variable = profileModeInput.value === "variable";
    prismaticFields.forEach(field => {
      field.hidden = variable;
      const control = field.querySelector("input, textarea, select");
      if (control) {
        control.disabled = variable;
      }
    });
    variableSections.hidden = !variable;
    sectionsInput.disabled = !variable;
    updateEditorState();
  }

  function updateCalculationMode() {
    const mode = calculationModeInput.value;
    const uniform = mode === "uniform";
    const variable = mode === "variable";
    referencePanel.hidden = variable;
    uniformResults.forEach(result => {
      result.hidden = !uniform;
    });
    uniformOnlyFields.forEach(field => {
      field.hidden = !uniform;
    });
    profilePanel.hidden = uniform;
    profileModeInput.value = variable ? "variable" : "prismatic";
    referenceTitle.textContent = uniform
      ? "Sezione trasversale e moto uniforme"
      : "Sezione di riferimento per il canale prismatico";
    updateProfileMode();
  }

  function convertCoefficientList(text, separator = "\n") {
    const parts = text.trim().split(/[\s,;]+/).filter(part => part);
    const values = parts.map(part => Number(part));
    if (parts.length === 0 || !values.every(value => Number.isFinite(value) && value > 0)) {
      return text;
    }
    return values
      .map(value => String(Number((1 / value).toFixed(12))))
      .join(separator);
  }

  function convertSectionsText(text) {
    return text.split("\n").map(line => {
      if (!line.trim()) {
        return line;
      }
      const parts = line.split("|");
      if (parts.length !== 3) {
        return line;
      }
      const coefficients = convertCoefficientList(parts[2].trim(), ", ");
      return `${parts[0].trim()} | ${parts[1].trim()} | ${coefficients}`;
    }).join("\n");
  }

  function defaultSectionModels() {
    return [
      {
        chainage: "1000",
        points: [["-5.0", "3.5"], ["0.0", "0.5"], ["5.0", "0.5"], ["8.5", "3.5"]],
        roughness: "30,35,30"
      },
      {
        chainage: "500",
        points: [["-5.5", "3.25"], ["0.0", "0.25"], ["5.5", "0.25"], ["9.5", "3.25"]],
        roughness: "28.57142857142857,40,28.57142857142857"
      },
      {
        chainage: "0",
        points: [["-5.5", "3.0"], ["0.0", "0.0"], ["5.5", "0.0"], ["9.5", "3.0"]],
        roughness: "28.57142857142857,40,28.57142857142857"
      }
    ];
  }

  function parseSectionsText(text) {
    const lines = String(text || "").split("\n").filter(line => line.trim());
    if (lines.length === 0) {
      return defaultSectionModels();
    }
    const models = [];
    for (const line of lines) {
      const parts = line.split("|");
      if (parts.length !== 3) {
        return defaultSectionModels();
      }
      const points = [];
      for (const pointText of parts[1].split(";")) {
        const coordinates = pointText.trim().replace(/[()]/g, "").split(",");
        if (coordinates.length !== 2) {
          return defaultSectionModels();
        }
        points.push(coordinates.map(value => value.trim()));
      }
      models.push({
        chainage: parts[0].trim(),
        points,
        roughness: parts[2].trim()
      });
    }
    return models;
  }

  function copySection(section, chainage) {
    return {
      chainage: String(chainage),
      points: section.points.map(point => point.slice()),
      roughness: section.roughness
    };
  }

  function resizeSectionsToCount(showError) {
    const count = Number(sectionCountInput.value);
    if (!Number.isInteger(count) || count < 2 || count > 101) {
      if (showError) {
        profileErrorBox.textContent = "Il numero di sezioni deve essere un numero intero da 2 a 101.";
        profileErrorBox.hidden = false;
      }
      return false;
    }
    if (showError) {
      profileErrorBox.hidden = true;
      profileErrorBox.textContent = "";
    }
    let changed = false;
    if (sectionModels.length > count) {
      sectionModels = sectionModels.slice(0, count);
      changed = true;
    }
    while (sectionModels.length < count) {
      const template = sectionModels[sectionModels.length - 1] || defaultSectionModels()[0];
      const chainages = sectionModels
        .map(section => Number(section.chainage))
        .filter(value => Number.isFinite(value));
      const nextChainage = chainages.length > 0 ? Math.min(...chainages) - 500 : 0;
      sectionModels.push(copySection(template, nextChainage));
      changed = true;
    }
    if (changed) {
      renderSections();
    }
    return true;
  }

  function makeElement(tag, className, text) {
    const element = document.createElement(tag);
    if (className) {
      element.className = className;
    }
    if (text !== undefined) {
      element.textContent = text;
    }
    return element;
  }

  function makeInput(className, value, type, id) {
    const input = makeElement("input", className);
    input.type = type;
    input.id = id;
    input.value = String(value);
    if (type === "number") {
      input.step = "any";
    }
    return input;
  }

  function appendField(parent, text, input) {
    const label = makeElement("label", "", text);
    label.htmlFor = input.id;
    parent.appendChild(label);
    parent.appendChild(input);
  }

  function syncSectionsText() {
    sectionsInput.value = sectionModels.map(section => {
      const points = section.points
        .map(point => `${String(point[0]).trim()}, ${String(point[1]).trim()}`)
        .join("; ");
      return `${String(section.chainage).trim()} | ${points} | ${String(section.roughness).trim()}`;
    }).join("\n");
  }

  function renderSections() {
    sectionsEditor.textContent = "";
    sectionModels.forEach((section, sectionIndex) => {
      const card = makeElement("fieldset", "section-card");
      card.setAttribute("data-section-index", String(sectionIndex));
      card.appendChild(makeElement("legend", "", `Sezione ${sectionIndex + 1}`));
      const chainageInput = makeInput(
        "section-chainage",
        section.chainage,
        "number",
        `section-${sectionIndex}-chainage`
      );
      appendField(card, "Progressiva (m)", chainageInput);
      const heading = makeElement("div", "section-point-heading");
      heading.appendChild(makeElement("span", "", "Ascissa x (m)"));
      heading.appendChild(makeElement("span", "", "Quota z (m s.l.m.)"));
      heading.appendChild(makeElement("span"));
      card.appendChild(heading);
      section.points.forEach((point, pointIndex) => {
        const row = makeElement("div", "section-point-row");
        row.setAttribute("data-point-index", String(pointIndex));
        const xInput = makeInput(
          "point-x",
          point[0],
          "number",
          `section-${sectionIndex}-point-${pointIndex}-x`
        );
        xInput.setAttribute("aria-label", `Sezione ${sectionIndex + 1}, punto ${pointIndex + 1}, ascissa x in metri`);
        xInput.placeholder = "x (m)";
        const zInput = makeInput(
          "point-z",
          point[1],
          "number",
          `section-${sectionIndex}-point-${pointIndex}-z`
        );
        zInput.setAttribute("aria-label", `Sezione ${sectionIndex + 1}, punto ${pointIndex + 1}, quota z assoluta in m s.l.m.`);
        zInput.placeholder = "z (m s.l.m.)";
        const removeButton = makeElement("button", "remove-point", "Elimina punto");
        removeButton.type = "button";
        row.appendChild(xInput);
        row.appendChild(zInput);
        row.appendChild(removeButton);
        card.appendChild(row);
      });
      const addButton = makeElement("button", "add-point", "Aggiungi punto");
      addButton.type = "button";
      card.appendChild(addButton);
      const roughnessInput = makeInput(
        "section-roughness",
        section.roughness,
        "text",
        `section-${sectionIndex}-roughness`
      );
      roughnessInput.spellcheck = false;
      appendField(card, "Coefficienti di scabrezza (uno per segmento)", roughnessInput);
      sectionsEditor.appendChild(card);
    });
    syncSectionsText();
    updateEditorState();
  }

  function handleSectionInput(event) {
    const card = event.target.closest(".section-card");
    if (!card) {
      return;
    }
    const section = sectionModels[Number(card.getAttribute("data-section-index"))];
    if (!section) {
      return;
    }
    if (event.target.classList.contains("section-chainage")) {
      section.chainage = event.target.value;
    } else if (event.target.classList.contains("section-roughness")) {
      section.roughness = event.target.value;
    } else if (event.target.classList.contains("point-x") || event.target.classList.contains("point-z")) {
      const row = event.target.closest(".section-point-row");
      const point = section.points[Number(row.getAttribute("data-point-index"))];
      if (!point) {
        return;
      }
      point[event.target.classList.contains("point-x") ? 0 : 1] = event.target.value;
    } else {
      return;
    }
    syncSectionsText();
  }

  function handleSectionClick(event) {
    const button = event.target.closest("button");
    if (!button) {
      return;
    }
    const card = button.closest(".section-card");
    if (!card) {
      return;
    }
    const section = sectionModels[Number(card.getAttribute("data-section-index"))];
    if (!section) {
      return;
    }
    if (button.classList.contains("add-point")) {
      if (section.points.length >= 10) {
        return;
      }
      const lastPoint = section.points[section.points.length - 1];
      const lastX = Number(lastPoint[0]);
      section.points.push([
        Number.isFinite(lastX) ? String(lastX + 1) : "",
        lastPoint[1]
      ]);
    } else if (button.classList.contains("remove-point")) {
      if (section.points.length <= 3) {
        return;
      }
      const row = button.closest(".section-point-row");
      section.points.splice(Number(row.getAttribute("data-point-index")), 1);
    } else {
      return;
    }
    renderSections();
  }

  function renderResults(data) {
    const lines = [
      `Stato: ${data.is_dry ? "sezione asciutta" : "sezione bagnata"}`,
      `Quota pelo libero H: ${formatNumber(data.level)} m`,
      `Area bagnata A: ${formatNumber(data.area)} m²`,
      `Perimetro bagnato P: ${formatNumber(data.wet_perimeter)} m`,
      `Raggio idraulico R: ${formatNumber(data.hydraulic_radius)} m`,
      `Larghezza allo specchio T: ${formatNumber(data.top_width)} m`,
      `Profondità massima: ${formatNumber(data.max_depth)} m`,
      "",
      "Perimetri delle porzioni:"
    ];
    data.portion_perimeters.forEach((value, index) => {
      lines.push(`  Porzione ${index + 1}: ${formatNumber(value)} m`);
    });
    lines.push("", "Specchi d'acqua:");
    if (data.surface_spans.length === 0) {
      lines.push("  Nessuno: la sezione è asciutta.");
    } else {
      data.surface_spans.forEach((span, index) => {
        lines.push(`  Specchio ${index + 1}: x = ${formatNumber(span[0])} → ${formatNumber(span[1])} m`);
      });
    }
    if (data.discharge !== undefined) {
      const inputName = data.roughness_system === "strickler" ? "Gauckler–Strickler K_s" : "Manning n";
      lines.push(
        "",
        "Moto uniforme:",
        `  Cadente di attrito S_f: ${formatNumber(data.friction_slope)} m/m`,
        `  Coefficienti ${inputName} inseriti: ${data.roughness_values.map(formatCoefficient).join(", ")}`,
        `  K_s equivalente Einstein–Banks [m^(1/3)/s]: ${formatEquivalent(data.equivalent_strickler_k)}`,
        `  n equivalente Einstein–Banks [s/m^(1/3)]: ${formatEquivalent(data.equivalent_manning_n)}`,
        `  Convoglianza K: ${formatNumber(data.conveyance)} m³/s`,
        `  Portata Q: ${formatNumber(data.discharge)} m³/s`,
        `  Velocità media V: ${formatNumber(data.velocity)} m/s`
      );
    }
    results.textContent = lines.join("\n");
  }

  function drawSection(data) {
    const context = canvas.getContext("2d");
    const width = canvas.width;
    const height = canvas.height;
    const points = data.points;
    const spans = data.surface_spans;
    const xs = points.map(point => point[0]);
    const zs = points.map(point => point[1]).concat([data.level]);
    spans.forEach(span => xs.push(span[0], span[1]));
    let minX = Math.min(...xs);
    let maxX = Math.max(...xs);
    let minZ = Math.min(...zs);
    let maxZ = Math.max(...zs);
    if (maxX - minX < 1e-9) {
      minX -= 0.5;
      maxX += 0.5;
    }
    if (maxZ - minZ < 1e-9) {
      minZ -= 0.5;
      maxZ += 0.5;
    }
    const margin = 58;
    const scale = Math.min(
      (width - 2 * margin) / (maxX - minX),
      (height - 2 * margin) / (maxZ - minZ)
    );
    const drawnWidth = (maxX - minX) * scale;
    const drawnHeight = (maxZ - minZ) * scale;
    const offsetX = (width - drawnWidth) / 2;
    const offsetY = (height - drawnHeight) / 2;
    const xPixel = x => offsetX + (x - minX) * scale;
    const yPixel = z => height - offsetY - (z - minZ) * scale;

    context.clearRect(0, 0, width, height);
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, width, height);
    context.font = "12px Arial";
    context.lineWidth = 1;

    for (let index = 0; index <= 5; index += 1) {
      const x = minX + (maxX - minX) * index / 5;
      const z = minZ + (maxZ - minZ) * index / 5;
      context.strokeStyle = "#e5eaf0";
      context.beginPath();
      context.moveTo(xPixel(x), yPixel(minZ));
      context.lineTo(xPixel(x), yPixel(maxZ));
      context.stroke();
      context.beginPath();
      context.moveTo(xPixel(minX), yPixel(z));
      context.lineTo(xPixel(maxX), yPixel(z));
      context.stroke();
      context.fillStyle = "#526175";
      context.textAlign = "center";
      context.fillText(formatAxis(x), xPixel(x), height - 20);
      context.textAlign = "right";
      context.fillText(formatAxis(z), xPixel(minX) - 8, yPixel(z) + 4);
    }

    context.fillStyle = "#526175";
    context.textAlign = "right";
    context.fillText("x (m)", width - 12, height - 20);
    context.textAlign = "left";
    context.fillText("z (m)", 12, 20);

    context.beginPath();
    points.forEach((point, index) => {
      if (index === 0) {
        context.moveTo(xPixel(point[0]), yPixel(point[1]));
      } else {
        context.lineTo(xPixel(point[0]), yPixel(point[1]));
      }
    });
    context.strokeStyle = "#172033";
    context.lineWidth = 3;
    context.lineJoin = "round";
    context.lineCap = "round";
    context.stroke();

    context.strokeStyle = "#0284c7";
    context.lineWidth = 6;
    context.lineCap = "round";
    spans.forEach(span => {
      context.beginPath();
      context.moveTo(xPixel(span[0]), yPixel(data.level));
      context.lineTo(xPixel(span[1]), yPixel(data.level));
      context.stroke();
    });

    points.forEach((point, index) => {
      const x = xPixel(point[0]);
      const y = yPixel(point[1]);
      context.beginPath();
      context.arc(x, y, 5, 0, Math.PI * 2);
      context.fillStyle = "#c2410c";
      context.fill();
      context.fillStyle = "#172033";
      context.textAlign = "left";
      context.fillText(String.fromCharCode(65 + index), x + 8, y - 8);
    });

    context.font = "bold 14px Arial";
    context.fillStyle = "#0284c7";
    context.textAlign = "left";
    const message = spans.length === 0
      ? "Sezione asciutta"
      : `H = ${formatNumber(data.level)} m`;
    context.fillText(message, margin, 28);
  }

  async function calcola(event) {
    if (event) {
      event.preventDefault();
    }
    if (calculationModeInput.value !== "uniform") {
      return;
    }
    errorBox.hidden = true;
    errorBox.textContent = "";
    button.disabled = true;
    try {
      const response = await fetch("/api/calcola", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          points_text: pointsInput.value,
          level: levelInput.value,
          roughness_text: roughnessInput.value,
          roughness_system: roughnessSystemInput.value,
          friction_slope: frictionSlopeInput.value
        })
      });
      let data;
      try {
        data = await response.json();
      } catch (error) {
        throw new Error("Il server ha restituito una risposta non valida.");
      }
      if (!response.ok) {
        throw new Error(data.errore || "Errore durante il calcolo.");
      }
      renderResults(data);
      drawSection(data);
    } catch (error) {
      results.textContent = "";
      const context = canvas.getContext("2d");
      context.clearRect(0, 0, canvas.width, canvas.height);
      errorBox.textContent = error instanceof Error ? error.message : String(error);
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  }

  function renderProfile(data) {
    const inputName = data.roughness_system === "strickler" ? "Gauckler–Strickler K_s" : "Manning n";
    const modeName = data.profile_mode === "variable" ? "Sezioni variabili" : "Canale prismatico";
    const lines = [
      "Profilo in direzione del moto: da monte a valle (da sinistra a destra)",
      `  Modalità: ${modeName}`,
      `  Portata Q: ${formatNumber(data.discharge)} m³/s`
    ];
    if (data.bed_slope !== undefined) {
      lines.push(`  Pendenza del fondo i₀: ${formatCoefficient(data.bed_slope)} m/m`);
    }
    lines.push(`  Coefficiente di energia α: ${formatNumber(data.alpha)}`);
    if (data.roughness_values !== undefined) {
      lines.push(`  Coefficienti ${inputName} inseriti: ${data.roughness_values.map(formatCoefficient).join(", ")}`);
    }
    if (data.input_sections !== undefined) {
      lines.push("", "Dati delle sezioni inserite, da monte a valle:");
      data.input_sections.slice().reverse().forEach(section => {
        const points = section.points
          .map(point => `(${formatNumber(point[0])}, ${formatNumber(point[1])})`)
          .join("; ");
        lines.push(`  Progressiva ${formatNumber(section.chainage)} m:`);
        lines.push(`    Punti (x,z): ${points}`);
        lines.push(`    ${inputName}: ${section.roughness_values.map(formatCoefficient).join(", ")}`);
      });
    }
    lines.push(
      `  Errore massimo sull'energia: ${Number(data.max_energy_residual).toExponential(3)} m`,
      "",
      "Progressiva  Fondo  Pelo libero  Profondità  Velocità  Froude  S_f  K_s_eq"
    );
    data.profile.slice().reverse().forEach(state => {
      lines.push(
        `${formatNumber(state.chainage).padStart(10)}  ` +
        `${formatNumber(state.bed_level).padStart(8)}  ` +
        `${formatNumber(state.water_level).padStart(10)}  ` +
        `${formatNumber(state.depth).padStart(10)}  ` +
        `${formatNumber(state.velocity).padStart(8)}  ` +
        `${formatNumber(state.froude).padStart(6)}  ` +
        `${formatCoefficient(state.friction_slope)}  ` +
        formatCoefficient(state.equivalent_strickler_k)
      );
    });
    profileResults.textContent = lines.join("\n");
  }

  function drawProfile(data) {
    const context = profileCanvas.getContext("2d");
    const width = profileCanvas.width;
    const height = profileCanvas.height;
    const states = data.profile;
    const minX = states[0].chainage;
    const maxX = states[states.length - 1].chainage;
    const elevations = states.map(state => [state.bed_level, state.water_level]).flat();
    let minZ = Math.min(...elevations);
    let maxZ = Math.max(...elevations);
    if (maxX - minX < 1e-9) {
      maxX = minX + 1.0;
    }
    if (maxZ - minZ < 1e-9) {
      minZ -= 0.5;
      maxZ += 0.5;
    }
    const margin = {left: 72, right: 26, top: 34, bottom: 58};
    const xPixel = x => margin.left + (maxX - x) * (width - margin.left - margin.right) / (maxX - minX);
    const yPixel = z => height - margin.bottom - (z - minZ) * (height - margin.top - margin.bottom) / (maxZ - minZ);

    context.clearRect(0, 0, width, height);
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, width, height);
    context.font = "12px Arial";
    context.lineWidth = 1;
    for (let index = 0; index <= 5; index += 1) {
      const x = minX + (maxX - minX) * index / 5;
      const z = minZ + (maxZ - minZ) * index / 5;
      context.strokeStyle = "#e5eaf0";
      context.beginPath();
      context.moveTo(xPixel(x), yPixel(minZ));
      context.lineTo(xPixel(x), yPixel(maxZ));
      context.stroke();
      context.beginPath();
      context.moveTo(xPixel(minX), yPixel(z));
      context.lineTo(xPixel(maxX), yPixel(z));
      context.stroke();
      context.fillStyle = "#526175";
      context.textAlign = "center";
      context.fillText(formatAxis(x), xPixel(x), height - 30);
      context.textAlign = "right";
      context.fillText(formatAxis(z), margin.left - 8, yPixel(z) + 4);
    }

    context.beginPath();
    states.forEach((state, index) => {
      if (index === 0) {
        context.moveTo(xPixel(state.chainage), yPixel(state.water_level));
      } else {
        context.lineTo(xPixel(state.chainage), yPixel(state.water_level));
      }
    });
    states.slice().reverse().forEach(state => {
      context.lineTo(xPixel(state.chainage), yPixel(state.bed_level));
    });
    context.closePath();
    context.fillStyle = "rgba(2, 132, 199, 0.14)";
    context.fill();

    function drawLine(field, color, lineWidth) {
      context.beginPath();
      states.forEach((state, index) => {
        if (index === 0) {
          context.moveTo(xPixel(state.chainage), yPixel(state[field]));
        } else {
          context.lineTo(xPixel(state.chainage), yPixel(state[field]));
        }
      });
      context.strokeStyle = color;
      context.lineWidth = lineWidth;
      context.lineJoin = "round";
      context.lineCap = "round";
      context.stroke();
    }

    drawLine("bed_level", "#172033", 3);
    drawLine("water_level", "#0284c7", 4);
    context.fillStyle = "#526175";
    context.font = "12px Arial";
    context.textAlign = "center";
    context.fillText("Progressiva x (m)", width / 2, height - 8);
    context.textAlign = "left";
    context.fillText("Quota z (m)", 8, 18);
    context.textAlign = "left";
    context.fillText("MONTE", margin.left, 22);
    context.textAlign = "right";
    context.fillText("VALLE", width - margin.right, 22);

    const arrowY = 24;
    const arrowLeft = width * 0.38;
    const arrowRight = width * 0.62;
    context.strokeStyle = "#526175";
    context.lineWidth = 1.5;
    context.beginPath();
    context.moveTo(arrowLeft, arrowY);
    context.lineTo(arrowRight, arrowY);
    context.stroke();
    context.beginPath();
    context.moveTo(arrowRight, arrowY);
    context.lineTo(arrowRight - 10, arrowY - 5);
    context.lineTo(arrowRight - 10, arrowY + 5);
    context.closePath();
    context.fillStyle = "#526175";
    context.fill();
    context.textAlign = "center";
    context.fillText("senso del moto: da monte a valle", width / 2, 12);
  }

  function profilePayload() {
    return {
      points_text: pointsInput.value,
      roughness_text: roughnessInput.value,
      roughness_system: roughnessSystemInput.value,
      profile_mode: profileModeInput.value,
      sections_text: sectionsInput.value,
      discharge: profileFields.discharge.value,
      downstream_level: profileFields.downstreamLevel.value,
      length: profileFields.length.value,
      reach_count: profileFields.reaches.value,
      bed_slope: profileFields.bedSlope.value,
      alpha: profileFields.alpha.value
    };
  }

  function setReportButtonsDisabled(disabled) {
    docxButton.disabled = disabled;
    pdfButton.disabled = disabled;
  }

  async function calcolaProfilo(event) {
    if (event) {
      event.preventDefault();
    }
    if (calculationModeInput.value === "uniform") {
      return;
    }
    lastProfilePayload = null;
    setReportButtonsDisabled(true);
    if (calculationModeInput.value === "variable" && !resizeSectionsToCount(true)) {
      reportStatus.textContent = "Correggi il numero di sezioni e riprova.";
      return;
    }
    const payload = profilePayload();
    reportStatus.className = "nota";
    reportStatus.textContent = "Calcolo del profilo in corso.";
    profileErrorBox.hidden = true;
    profileErrorBox.textContent = "";
    profileButton.disabled = true;
    try {
      const response = await fetch("/api/profilo", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      let data;
      try {
        data = await response.json();
      } catch (error) {
        throw new Error("Il server ha restituito una risposta non valida.");
      }
      if (!response.ok) {
        throw new Error(data.errore || "Errore durante il calcolo del profilo.");
      }
      renderProfile(data);
      drawProfile(data);
      lastProfilePayload = payload;
      setReportButtonsDisabled(false);
      reportStatus.textContent = "DOCX e PDF pronti per il profilo appena calcolato.";
    } catch (error) {
      reportStatus.textContent = "Nessuna relazione disponibile: ricalcola il profilo.";
      profileResults.textContent = "";
      const context = profileCanvas.getContext("2d");
      context.clearRect(0, 0, profileCanvas.width, profileCanvas.height);
      profileErrorBox.textContent = error instanceof Error ? error.message : String(error);
      profileErrorBox.hidden = false;
    } finally {
      profileButton.disabled = false;
    }
  }

  async function scaricaRelazione(formato) {
    if (!lastProfilePayload) {
      return;
    }
    const payload = lastProfilePayload;
    const label = formato.toUpperCase();
    setReportButtonsDisabled(true);
    reportStatus.className = "nota";
    reportStatus.textContent = `Generazione del ${label} in corso.`;
    try {
      const response = await fetch(REPORT_URLS[formato], {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      if (!response.ok) {
        let data = null;
        try {
          data = await response.json();
        } catch (error) {
          data = null;
        }
        throw new Error(data && data.errore ? data.errore : `Errore durante la generazione del ${label}.`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `relazione-profilo.${formato}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      reportStatus.textContent = `${label} generato: controlla la cartella Download del browser.`;
    } catch (error) {
      reportStatus.className = "errore";
      reportStatus.textContent = error instanceof Error ? error.message : String(error);
    } finally {
      setReportButtonsDisabled(lastProfilePayload === null);
    }
  }

  function scaricaDocx() {
    return scaricaRelazione("docx");
  }

  function scaricaPdf() {
    return scaricaRelazione("pdf");
  }

  roughnessSystemInput.addEventListener("change", () => {
    const nextSystem = roughnessSystemInput.value;
    if (nextSystem !== previousRoughnessSystem) {
      roughnessInput.value = convertCoefficientList(roughnessInput.value);
      sectionModels.forEach(section => {
        section.roughness = convertCoefficientList(section.roughness, ", ");
      });
      renderSections();
    }
    previousRoughnessSystem = nextSystem;
    updateRoughnessLabel();
    if (calculationModeInput.value === "uniform") {
      calcola();
    } else {
      calcolaProfilo();
    }
  });

  calculationModeInput.addEventListener("change", () => {
    updateCalculationMode();
    lastProfilePayload = null;
    setReportButtonsDisabled(true);
    profileErrorBox.hidden = true;
    errorBox.hidden = true;
    if (calculationModeInput.value === "uniform") {
      calcola();
    } else {
      calcolaProfilo();
    }
  });

  profileModeInput.addEventListener("change", () => {
    updateProfileMode();
    if (calculationModeInput.value !== "uniform") {
      calcolaProfilo();
    }
  });

  sectionCountInput.addEventListener("change", () => {
    resizeSectionsToCount(true);
  });
  sectionsEditor.addEventListener("input", handleSectionInput);
  sectionsEditor.addEventListener("click", handleSectionClick);

  sectionModels = parseSectionsText(sectionsInput.value);
  sectionCountInput.value = String(sectionModels.length);
  renderSections();
  updateRoughnessLabel();
  updateCalculationMode();
  form.addEventListener("submit", calcola);
  profileForm.addEventListener("submit", calcolaProfilo);
  docxButton.addEventListener("click", scaricaDocx);
  pdfButton.addEventListener("click", scaricaPdf);
  if (calculationModeInput.value === "uniform") {
    calcola();
  } else {
    calcolaProfilo();
  }
})();
