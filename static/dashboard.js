const number = new Intl.NumberFormat("en", {maximumFractionDigits: 2});
const compact = new Intl.NumberFormat("en", {notation: "compact", maximumFractionDigits: 1});

for (const chart of document.querySelectorAll("[data-chart]")) {
  const canvas = chart.querySelector("canvas");
  const context = canvas.getContext("2d");
  const tooltip = chart.querySelector(".chart-tooltip");
  const controls = [...chart.querySelectorAll(".chart-legend button")];
  const colors = controls.map(control => getComputedStyle(control).getPropertyValue("--series").trim());
  const groups = JSON.parse(chart.querySelector("script").textContent);
  const suffix = chart.dataset.unit.startsWith("%") ? "%" : chart.dataset.unit === "Multiples" ? "×" : "";
  const bars = chart.dataset.chart === "bar";
  let hitTargets = [];

  function draw() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    const pixelRatio = window.devicePixelRatio || 1;
    canvas.width = width * pixelRatio;
    canvas.height = height * pixelRatio;
    context.scale(pixelRatio, pixelRatio);
    hitTargets = [];
    const visible = controls.map((_, index) => index).filter(index => controls[index].ariaPressed === "true");
    const values = groups.flatMap(([, row]) => visible.flatMap(index => row[index] ? [Number(row[index][0])] : []));
    if (!values.length) {
      context.fillStyle = "#526970";
      context.font = "13px system-ui";
      context.fillText("No values available for the visible series.", 10, height / 2);
      return;
    }
    const lower = Math.min(0, ...values);
    const upper = Math.max(0, ...values);
    const spread = upper - lower || 1;
    const min = lower < 0 ? lower - spread * .06 : 0;
    const max = upper > 0 ? upper + spread * .06 : lower === 0 ? 1 : 0;
    const left = 55;
    const top = 12;
    const bottom = height - 30;
    const plotWidth = width - left - 10;
    const step = plotWidth / groups.length;
    const yFor = value => top + (max - value) / (max - min) * (bottom - top);
    const zero = yFor(0);
    const xFor = index => left + step * (index + .5);
    context.font = "11px system-ui";
    for (let tick = 0; tick <= 4; tick++) {
      const value = max - (max - min) * tick / 4;
      const y = yFor(value);
      context.strokeStyle = "#e0e9ea";
      context.beginPath();
      context.moveTo(left, y);
      context.lineTo(width - 10, y);
      context.stroke();
      context.fillStyle = "#526970";
      context.textAlign = "right";
      context.fillText(compact.format(value) + suffix, left - 7, y + 4);
    }
    context.strokeStyle = "#9eb7bb";
    context.beginPath();
    context.moveTo(left, zero);
    context.lineTo(width - 10, zero);
    context.stroke();

    context.textAlign = "center";
    const labelEvery = Math.max(1, Math.ceil(63 / step));
    groups.forEach(([label], index) => {
      if (index % labelEvery === 0) context.fillText(label, xFor(index), height - 9);
    });

    visible.forEach((series, position) => {
      context.strokeStyle = colors[series];
      context.fillStyle = colors[series];
      context.lineWidth = 2.5;
      let previous = null;
      groups.forEach(([label, row], index) => {
        const entry = row[series];
        if (!entry) {
          previous = null;
          return;
        }
        const value = Number(entry[0]);
        let x = xFor(index);
        const y = yFor(value);
        if (bars) {
          const barWidth = Math.min(25, step * .78 / visible.length);
          x += (position - (visible.length - 1) / 2) * barWidth;
          context.fillRect(x - barWidth * .43, Math.min(y, zero), barWidth * .86, Math.max(1, Math.abs(zero - y)));
        } else {
          if (previous) {
            context.beginPath();
            context.moveTo(...previous);
            context.lineTo(x, y);
            context.stroke();
          }
          context.beginPath();
          context.arc(x, y, 3, 0, Math.PI * 2);
          context.fill();
          previous = [x, y];
        }
        hitTargets.push({x, y, label, value, series});
      });
    });
  }

  controls.forEach(control => control.addEventListener("click", () => {
    control.ariaPressed = String(control.ariaPressed !== "true");
    tooltip.hidden = true;
    draw();
  }));
  canvas.addEventListener("pointermove", event => {
    let closest = null;
    let distance = 26;
    for (const point of hitTargets) {
      const candidate = Math.hypot(point.x - event.offsetX, point.y - event.offsetY);
      if (candidate < distance) {
        closest = point;
        distance = candidate;
      }
    }
    tooltip.hidden = !closest;
    if (!closest) return;
    tooltip.textContent = `${closest.label} · ${controls[closest.series].textContent} · ${number.format(closest.value)}${suffix}`;
    tooltip.style.left = Math.max(0, Math.min(closest.x, canvas.clientWidth - tooltip.offsetWidth)) + "px";
    tooltip.style.top = Math.max(0, closest.y - tooltip.offsetHeight - 8) + "px";
  });
  canvas.addEventListener("pointerleave", () => { tooltip.hidden = true; });
  new ResizeObserver(draw).observe(canvas.parentElement);
  draw();
}
