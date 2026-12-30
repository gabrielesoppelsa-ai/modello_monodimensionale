(() => {
  "use strict";

  const form = document.getElementById("form-calcolo");
  const pointsInput = document.getElementById("punti");
  const levelInput = document.getElementById("livello");
  const manningInput = document.getElementById("manning");
  const frictionSlopeInput = document.getElementById("friction_slope");
  const button = document.getElementById("calcola");
  const errorBox = document.getElementById("errore");
  const results = document.getElementById("risultati");
  const canvas = document.getElementById("sezione");

  function formatNumber(value) {
    return Number(value).toFixed(6);
  }

  function formatCoefficient(value) {
    return Number(value).toFixed(9);
  }

  function formatAxis(value) {
    return String(Number(value.toFixed(2)));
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
      lines.push(
        "",
        "Moto uniforme:",
        `  Cadente di attrito S_f: ${formatNumber(data.friction_slope)} m/m`,
        `  Coefficienti n inseriti: ${data.manning_values.map(formatCoefficient).join(", ")}`,
        `  n equivalente Einstein–Banks: ${data.equivalent_manning_n === null ? "non calcolabile (sezione asciutta)" : formatCoefficient(data.equivalent_manning_n)}`,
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
          manning_text: manningInput.value,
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

  form.addEventListener("submit", calcola);
  calcola();
})();
