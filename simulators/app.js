(() => {
  "use strict";

  const EPS0 = 8.8541878128e-12;
  const KCOULOMB = 1 / (4 * Math.PI * EPS0);
  const GRAVITY = 9.80665;
  const LIQUID_DENSITY = 1000;
  const GAS_DENSITY = 1.2;
  const GAS_VISCOSITY = 18.1e-6;
  const SURFACE_TENSION = 0.038;
  const TRANSITION = 0.0004;
  const COLORS = {
    green: "#007e72",
    greenDeep: "#00665c",
    greenPale: "#dcece4",
    orange: "#d67551",
    blue: "#4681ae",
    field: "#77a590",
    ink: "#233d37",
    muted: "#81908a",
    neutral: "#acb9b2",
    grid: "#e9ede7",
  };

  const $ = (id) => document.getElementById(id);
  const fa = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 });
  const timeFormat = new Intl.NumberFormat("fa-IR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const number = (value, digits = 2) => {
    if (!Number.isFinite(value)) return "—";
    return new Intl.NumberFormat("fa-IR", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(value);
  };
  const clamp = (value, lo, hi) => Math.min(hi, Math.max(lo, value));

  function decodeField(encoded, count) {
    const raw = atob(encoded);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
    const view = new DataView(bytes.buffer);
    const data = new Float32Array(count);
    for (let i = 0; i < count; i += 1) data[i] = view.getFloat32(i * 4, true);
    return data;
  }

  const source = window.CIJ_FIELD_DATA;
  if (!source) throw new Error("Field data are missing from field-data.js");
  const electricField = {
    nx: source.nx,
    ny: source.ny,
    x0: source.x0,
    dx: source.dx,
    y0: source.y0,
    dy: source.dy,
    ex: decodeField(source.exB64, source.nx * source.ny),
    ey: decodeField(source.eyB64, source.nx * source.ny),
  };

  const canvas = $("trajectory-canvas");
  const ctx = canvas.getContext("2d");
  const chart = $("landing-canvas");
  const chartContext = chart.getContext("2d");
  const generalPanel = $("general-controls");
  const projectPanel = $("project-controls");
  const controls = [...document.querySelectorAll(".mode-controls input, .mode-controls select")];
  const generalDefaults = {
    charge: 0.45,
    speed: 18,
    voltage: 1800,
    gap: 4,
    plateLength: 6,
    target: 15,
    frequency: 100,
    nozzle: 40,
    count: 12,
    code: "paired",
    drag: true,
    pairs: true,
    gravity: true,
  };
  const projectDefaults = {
    charge: 0.45,
    speed: 18,
    voltage: 1800,
    count: 25,
    code: "paired",
    images: true,
    pairs: true,
  };

  let activeMode = document.documentElement.dataset.startMode === "project" ? "project" : "general";
  let result = null;
  let animationToken = 0;
  let playing = false;
  let playStartedAt = 0;
  let playbackStartProgress = 0;
  let scrubValue = 0;
  let playbackSpeed = 1.4;
  let computeTimeout = 0;
  let resizeTimeout = 0;
  let computeGeneration = 0;

  function value(id) {
    return Number($(id).value);
  }

  function codeFor(id) {
    return $(id).value;
  }

  function rangeColor(input) {
    const ratio = ((Number(input.value) - Number(input.min)) / (Number(input.max) - Number(input.min))) * 100;
    input.style.background = `linear-gradient(to left, ${COLORS.green} 0 ${ratio}%, #e5ebe5 ${ratio}% 100%)`;
  }

  function refreshOutputs() {
    document.querySelectorAll(".control-row input[type=range]").forEach((input) => {
      const output = $(`${input.id}-out`);
      const digits = input.step.includes(".") ? input.step.split(".")[1].length : 0;
      output.textContent = `${number(Number(input.value), digits)}${input.dataset.suffix}`;
      rangeColor(input);
    });
    const speed = value("playback-speed");
    $("playback-speed-out").textContent = `${number(speed, 1)}×`;
    rangeColor($("playback-speed"));
    playbackSpeed = speed;
  }

  function radiusFor(nozzle, velocity, frequency) {
    return Math.cbrt((3 * nozzle * nozzle * velocity) / (16 * frequency));
  }

  function massFor(radius) {
    return ((4 * Math.PI) / 3) * LIQUID_DENSITY * radius ** 3;
  }

  function buildInput() {
    if (activeMode === "project") {
      return {
        mode: "project",
        charge: value("p-charge") * 1e-12,
        speed: value("p-speed"),
        voltage: value("p-voltage"),
        count: Math.round(value("p-count")),
        pattern: codeFor("p-code"),
        pairForce: $("p-pairs").checked,
        images: $("p-images").checked,
        gap: 0.004,
        start: 0.002,
        plateLength: 0.006,
        transition: TRANSITION,
        target: 0.015,
        frequency: 100_000,
        nozzle: 40e-6,
        gravity: true,
        drag: true,
      };
    }
    const gap = value("g-gap") * 1e-3;
    return {
      mode: "general",
      charge: value("g-charge") * 1e-12,
      speed: value("g-speed"),
      voltage: value("g-voltage"),
      count: Math.round(value("g-count")),
      pattern: codeFor("g-code"),
      pairForce: $("g-pairs").checked,
      images: false,
      gap,
      start: 0.002,
      plateLength: value("g-plate-length") * 1e-3,
      transition: 0,
      target: value("g-target") * 1e-3,
      frequency: value("g-frequency") * 1e3,
      nozzle: value("g-nozzle") * 1e-6,
      gravity: $("g-gravity").checked,
      drag: $("g-drag").checked,
    };
  }

  function chargeFactor(pattern, index) {
    if (pattern === "all") return 1;
    if (pattern === "alternating") return index % 2 === 0 ? 1 : 0;
    return index % 4 < 2 ? 1 : 0;
  }

  function fieldAt(x, y) {
    const gx = (x - electricField.x0) / electricField.dx;
    const gy = (y - electricField.y0) / electricField.dy;
    if (gx < 0 || gy < 0 || gx >= electricField.nx - 1 || gy >= electricField.ny - 1) {
      return [0, 0];
    }
    const ix = Math.floor(gx);
    const iy = Math.floor(gy);
    const tx = gx - ix;
    const ty = gy - iy;
    const base = ix * electricField.ny + iy;
    const interpolate = (grid) => {
      const lo = grid[base] * (1 - ty) + grid[base + 1] * ty;
      const hi = grid[base + electricField.ny] * (1 - ty) + grid[base + electricField.ny + 1] * ty;
      return lo * (1 - tx) + hi * tx;
    };
    return [interpolate(electricField.ex), interpolate(electricField.ey)];
  }

  function selfImageForce(y, charge, gap) {
    let vertical = 0;
    for (let k = 1; k <= 12; k += 1) {
      const offset = (2 * k - 1) * gap;
      const plus = 2 * y + offset;
      const minus = 2 * y - offset;
      vertical -= KCOULOMB * charge * charge * (plus / Math.abs(plus) ** 3 + minus / Math.abs(minus) ** 3);
    }
    return vertical;
  }

  function pairForces(positions, charges, gap, images) {
    const n = positions.length;
    const forces = Array.from({ length: n }, () => [0, 0]);
    for (let i = 0; i < n; i += 1) {
      if (charges[i] === 0) continue;
      for (let j = 0; j < n; j += 1) {
        const product = KCOULOMB * charges[i] * charges[j];
        if (product === 0) continue;
        const dx = positions[i][0] - positions[j][0];
        const dy = positions[i][1] - positions[j][1];
        const r2 = dx * dx + dy * dy;
        if (i !== j && r2 > 0) {
          const inverse = 1 / (r2 * Math.sqrt(r2));
          forces[i][0] += product * dx * inverse;
          forces[i][1] += product * dy * inverse;
        }
        if (!images) continue;
        for (let k = 1; k <= 12; k += 1) {
          const offset = (2 * k - 1) * gap;
          for (const sign of [-1, 1]) {
            const evenY = dy + sign * 2 * k * gap;
            const oddY = positions[i][1] + positions[j][1] + sign * offset;
            const evenR2 = dx * dx + evenY * evenY;
            const oddR2 = dx * dx + oddY * oddY;
            const evenInverse = 1 / (evenR2 * Math.sqrt(evenR2));
            const oddInverse = 1 / (oddR2 * Math.sqrt(oddR2));
            forces[i][0] += product * dx * (evenInverse - oddInverse);
            forces[i][1] += product * (evenY * evenInverse - oddY * oddInverse);
          }
        }
      }
    }
    return forces;
  }

  function appliedField(settings, x, y) {
    if (settings.mode === "project") {
      const [ex, ey] = fieldAt(x, y);
      return [ex * settings.voltage, ey * settings.voltage];
    }
    const end = settings.start + settings.plateLength;
    if (x >= settings.start && x <= end) return [0, settings.voltage / settings.gap];
    return [0, 0];
  }

  function accelerationFor(state, indices, charges, settings, radius, masses) {
    const valid = indices.filter((i) => !state[i].arrived && state[i].launched);
    const positions = valid.map((i) => [state[i].x, state[i].y]);
    const validCharges = valid.map((i) => charges[i]);
    const forces = settings.pairForce
      ? pairForces(positions, validCharges, settings.gap, settings.mode === "project" && settings.images)
      : valid.map(() => [0, 0]);
    const output = new Map();
    for (let slot = 0; slot < valid.length; slot += 1) {
      const i = valid[slot];
      const dot = state[i];
      const [ex, ey] = appliedField(settings, dot.x, dot.y);
      const slipX = dot.vx;
      const slipY = dot.vy;
      let beta = 0;
      if (settings.drag) {
        const relativeSpeed = Math.hypot(slipX, slipY);
        const re = (2 * radius * GAS_DENSITY * relativeSpeed) / GAS_VISCOSITY;
        beta = (9 * GAS_VISCOSITY / (2 * LIQUID_DENSITY * radius * radius)) * (1 + 0.15 * re ** 0.687);
      }
      const ownImage =
        settings.mode === "project" && settings.images && !settings.pairForce
          ? selfImageForce(dot.y, charges[i], settings.gap)
          : 0;
      output.set(i, [
        (charges[i] * ex + forces[slot][0]) / masses[i] - beta * slipX,
        (charges[i] * ey + forces[slot][1] + ownImage) / masses[i] - beta * slipY - (settings.gravity ? GRAVITY : 0),
      ]);
    }
    return output;
  }

  function makePattern(settings) {
    const bits = Array.from({ length: settings.count }, (_, index) => chargeFactor(settings.pattern, index));
    return bits;
  }

  function finite(valueToTest) {
    return Number.isFinite(valueToTest);
  }

  async function simulate(settings, generation) {
    const radius = radiusFor(settings.nozzle, settings.speed, settings.frequency);
    const oneMass = massFor(radius);
    const spacing = settings.speed / settings.frequency;
    const dt = 1 / (4 * settings.frequency);
    const charges = makePattern(settings).map((bit) => settings.charge * bit);
    const masses = charges.map(() => oneMass);
    const dots = Array.from({ length: settings.count }, (_, index) => ({
      x: 0,
      y: 0,
      vx: settings.speed,
      vy: 0,
      birth: index * 4,
      launched: false,
      arrived: false,
      arrivalTime: null,
      landingY: null,
      history: [],
    }));
    const states = [{ time: 0, dots: dots.map((dot) => ({ x: dot.x, y: dot.y, launched: false, charge: 0 })) }];
    const modelTimes = new Array(settings.count).fill(null);
    const maxSteps = Math.ceil((settings.count * spacing / settings.speed + 0.003) / dt) + 4;
    let completed = 0;
    let lastTime = 0;
    let minCenterSpacing = Infinity;

    for (let step = 0; step < maxSteps && completed < settings.count; step += 1) {
      if (step > 0 && step % 32 === 0) {
        await new Promise((resolve) => window.setTimeout(resolve, 0));
        if (generation !== computeGeneration) return null;
      }
      const time = step * dt;
      lastTime = time;
      for (let i = 0; i < dots.length; i += 1) {
        if (step === dots[i].birth) dots[i].launched = true;
      }
      const active = dots.map((dot, i) => (!dot.arrived && dot.launched ? i : -1)).filter((i) => i >= 0);
      if (active.length > 1) {
        for (let k = 1; k < active.length; k += 1) {
          minCenterSpacing = Math.min(minCenterSpacing, dots[active[k]].x - dots[active[k - 1]].x);
        }
      }
      if (active.some((i) => Math.abs(dots[i].y) + radius >= settings.gap / 2)) {
        throw new Error("یکی از قطره‌ها به دیوارهٔ فرضی رسیده است؛ ولتاژ یا بار را کاهش دهید.");
      }
      const a0 = accelerationFor(dots, active, charges, settings, radius, masses);
      const midpoint = dots.map((dot) => ({ ...dot }));
      for (const i of active) {
        const acc = a0.get(i);
        midpoint[i] = {
          ...dots[i],
          x: dots[i].x + 0.5 * dt * dots[i].vx,
          y: dots[i].y + 0.5 * dt * dots[i].vy,
          vx: dots[i].vx + 0.5 * dt * acc[0],
          vy: dots[i].vy + 0.5 * dt * acc[1],
        };
      }
      const amid = accelerationFor(midpoint, active, charges, settings, radius, masses);
      for (const i of active) {
        const dot = dots[i];
        const mid = midpoint[i];
        const acc = amid.get(i);
        const previousX = dot.x;
        const previousY = dot.y;
        const nextX = previousX + dt * mid.vx;
        const nextY = previousY + dt * mid.vy;
        const nextVx = dot.vx + dt * acc[0];
        const nextVy = dot.vy + dt * acc[1];
        if (![nextX, nextY, nextVx, nextVy].every(finite)) throw new Error("حل حرکت از محدودهٔ عددی خارج شد.");
        dot.x = nextX;
        dot.y = nextY;
        dot.vx = nextVx;
        dot.vy = nextVy;
        if (dot.x >= settings.target) {
          const fraction = clamp((settings.target - previousX) / (dt * mid.vx), 0, 1);
          dot.landingY = previousY + fraction * (nextY - previousY);
          dot.arrivalTime = time + fraction * dt;
          dot.x = settings.target;
          dot.arrived = true;
          modelTimes[i] = dot.arrivalTime - dot.birth * dt;
          completed += 1;
        }
      }
      if (step % 2 === 1 || completed === settings.count) {
        states.push({
          time: time + dt,
          dots: dots.map((dot, i) => ({
            x: dot.x,
            y: dot.y,
            launched: dot.launched,
            arrived: dot.arrived,
            charge: charges[i],
          })),
        });
      }
    }
    if (completed !== settings.count) {
      throw new Error("برخی قطره‌ها به صفحهٔ هدف نرسیدند. سرعت آغازین را افزایش دهید.");
    }
    const errors = [];
    const landed = dots.map((dot, index) => ({
      index,
      charge: charges[index],
      y: dot.landingY,
      flightTime: modelTimes[index],
      error: dot.landingY - isolatedFlight(settings, radius, charges[index]),
    }));
    for (const dot of landed) if (dot.charge !== 0) errors.push(dot.error);
    const activeDots = landed.filter((dot) => dot.charge !== 0);
    const meanY = activeDots.reduce((sum, dot) => sum + dot.y, 0) / activeDots.length;
    const rms = Math.sqrt(errors.reduce((sum, error) => sum + error * error, 0) / errors.length);
    const meanFlight = activeDots.reduce((sum, dot) => sum + dot.flightTime, 0) / activeDots.length;
    const minSpacing = Number.isFinite(minCenterSpacing) ? minCenterSpacing : spacing;
    return {
      settings,
      radius,
      spacing,
      dt,
      duration: Math.max(lastTime, landed.at(-1).flightTime + (settings.count - 1) / settings.frequency),
      states,
      landed,
      meanY,
      rms,
      meanFlight,
      minSpacing,
      lastTime,
    };
  }

  function isolatedFlight(settings, radius, charge) {
    const mass = massFor(radius);
    const dt = 1 / (4 * settings.frequency);
    let x = 0;
    let y = 0;
    let vx = settings.speed;
    let vy = 0;
    let step = 0;
    const max = Math.ceil((settings.target / settings.speed + 0.003) / dt);
    while (x < settings.target && step < max) {
      const pair = (x0, y0, vx0, vy0) => {
        const [ex, ey] = appliedField(settings, x0, y0);
        const re = (2 * radius * GAS_DENSITY * Math.hypot(vx0, vy0)) / GAS_VISCOSITY;
        const beta = settings.drag
          ? (9 * GAS_VISCOSITY / (2 * LIQUID_DENSITY * radius * radius)) * (1 + 0.15 * re ** 0.687)
          : 0;
        const image = settings.mode === "project" && settings.images ? selfImageForce(y0, charge, settings.gap) : 0;
        return [charge * ex / mass - beta * vx0, charge * ey / mass + image / mass - beta * vy0 - (settings.gravity ? GRAVITY : 0)];
      };
      const first = pair(x, y, vx, vy);
      const midx = x + 0.5 * dt * vx;
      const midy = y + 0.5 * dt * vy;
      const midvx = vx + 0.5 * dt * first[0];
      const midvy = vy + 0.5 * dt * first[1];
      const midacc = pair(midx, midy, midvx, midvy);
      const previousX = x;
      const previousY = y;
      x += dt * midvx;
      y += dt * midvy;
      vx += dt * midacc[0];
      vy += dt * midacc[1];
      if (x >= settings.target) {
        const fraction = clamp((settings.target - previousX) / (x - previousX), 0, 1);
        y = previousY + fraction * (y - previousY);
      }
      step += 1;
    }
    if (!Number.isFinite(y)) throw new Error("مسیر تک‌قطره حل نشد.");
    return y;
  }

  function currentState(time) {
    if (!result) return null;
    const list = result.states;
    if (time <= list[0].time) return list[0];
    if (time >= list.at(-1).time) return list.at(-1);
    let lo = 0;
    let hi = list.length - 1;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (list[mid].time <= time) lo = mid;
      else hi = mid;
    }
    const a = list[lo];
    const b = list[hi];
    const weight = (time - a.time) / (b.time - a.time);
    return {
      time,
      dots: a.dots.map((dot, i) => {
        const next = b.dots[i];
        return {
          x: dot.x * (1 - weight) + next.x * weight,
          y: dot.y * (1 - weight) + next.y * weight,
          launched: dot.launched || next.launched,
          arrived: dot.arrived && next.arrived,
          charge: dot.charge,
        };
      }),
    };
  }

  function setCanvasSize(element, context) {
    const rect = element.getBoundingClientRect();
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.round(rect.width * ratio));
    const height = Math.max(1, Math.round(rect.height * ratio));
    if (element.width !== width || element.height !== height) {
      element.width = width;
      element.height = height;
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { width: rect.width, height: rect.height };
  }

  function pathFor(sign, startX, settings, point) {
    const points = [];
    const length = settings.target + 0.003;
    const steps = 115;
    let x = startX;
    let y = 0;
    for (let n = 0; n < steps; n += 1) {
      if (x < -0.003 || x > length || y < -settings.gap * 0.499 || y > settings.gap * 0.499) break;
      points.push([point(x, y).x, point(x, y).y]);
      if (settings.mode === "general") {
        if (x >= settings.start && x <= settings.start + settings.plateLength) {
          y += sign * settings.gap / steps * 2.1;
          if (Math.abs(y) >= settings.gap / 2) break;
        } else {
          x += length / steps;
        }
        continue;
      }
      const initial = fieldAt(x, y);
      let ex = initial[0];
      let ey = initial[1];
      if (sign < 0) {
        ex = -ex;
        ey = -ey;
      }
      const norm = Math.hypot(ex, ey);
      if (norm < 1e-7) {
        x += sign * electricField.dx * 0.65;
        continue;
      }
      const stepSize = Math.min(settings.gap / 28, 0.00019);
      const mid = fieldAt(x + (ex / norm) * stepSize * 0.5, y + (ey / norm) * stepSize * 0.5);
      let mx = mid[0] * sign;
      let my = mid[1] * sign;
      const midNorm = Math.hypot(mx, my);
      if (midNorm < 1e-7) break;
      x += (mx / midNorm) * stepSize;
      y += (my / midNorm) * stepSize;
    }
    if (points.length > 1) drawPolyline(points, COLORS.field, 0.72, 1.05, true);
  }

  function drawPolyline(points, color, alpha, width, dashed = false) {
    if (points.length < 2) return;
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    if (dashed) ctx.setLineDash([3, 4]);
    ctx.beginPath();
    ctx.moveTo(points[0][0], points[0][1]);
    for (let i = 1; i < points.length; i += 1) ctx.lineTo(points[i][0], points[i][1]);
    ctx.stroke();
    ctx.restore();
  }

  function drawScene(time) {
    const { width, height } = setCanvasSize(canvas, ctx);
    const settings = result.settings;
    const margin = { left: 27, right: 22, top: 19, bottom: 24 };
    const plotLeft = margin.left;
    const plotRight = width - margin.right;
    const plotTop = margin.top;
    const plotBottom = height - margin.bottom;
    const xSpan = settings.target + Math.max(settings.target * 0.055, 0.001);
    const yExtent = settings.gap * 0.67;
    const px = (x) => plotLeft + (x / xSpan) * (plotRight - plotLeft);
    const py = (y) => plotTop + ((yExtent - y) / (2 * yExtent)) * (plotBottom - plotTop);
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#fbfcfa";
    ctx.fillRect(0, 0, width, height);

    const xTicks = 5;
    ctx.font = '8px "Vazirmatn", Tahoma, sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let i = 0; i <= xTicks; i += 1) {
      const x = (settings.target * i) / xTicks;
      const sx = px(x);
      ctx.strokeStyle = COLORS.grid;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(sx, plotTop);
      ctx.lineTo(sx, plotBottom);
      ctx.stroke();
      ctx.fillStyle = "#839088";
      ctx.fillText(number(x * 1000, 0), sx, plotBottom + 5);
    }
    const yTicks = [-1, -0.5, 0, 0.5, 1];
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const fraction of yTicks) {
      const valueY = fraction * settings.gap * 0.5;
      const sy = py(valueY);
      ctx.beginPath();
      ctx.moveTo(plotLeft, sy);
      ctx.lineTo(plotRight, sy);
      ctx.strokeStyle = fraction === 0 ? "#dce3dd" : COLORS.grid;
      ctx.lineWidth = fraction === 0 ? 1.2 : 0.8;
      ctx.stroke();
      ctx.fillStyle = "#85918a";
      ctx.fillText(number(valueY * 1000, 0), plotLeft - 6, sy);
    }

    const start = settings.start;
    const end = settings.start + settings.plateLength;
    const plateTop = py(settings.gap / 2);
    const plateBottom = py(-settings.gap / 2);
    const upperGrad = ctx.createLinearGradient(0, plateTop, 0, plateTop + 13);
    upperGrad.addColorStop(0, "#c3d5c9");
    upperGrad.addColorStop(1, "#e7eee8");
    const lowerGrad = ctx.createLinearGradient(0, plateBottom - 13, 0, plateBottom);
    lowerGrad.addColorStop(0, "#e7eee8");
    lowerGrad.addColorStop(1, "#c3d5c9");
    ctx.fillStyle = upperGrad;
    ctx.fillRect(px(Math.max(0.0017, start - settings.plateLength * 0.34)), plateTop, px(end) - px(Math.max(0.0017, start - settings.plateLength * 0.34)), 9);
    ctx.fillStyle = lowerGrad;
    ctx.fillRect(px(Math.max(0.0017, start - settings.plateLength * 0.34)), plateBottom - 9, px(end) - px(Math.max(0.0017, start - settings.plateLength * 0.34)), 9);
    ctx.fillStyle = "#668b79";
    ctx.fillRect(px(start), plateTop, px(end) - px(start), 8);
    ctx.fillRect(px(start), plateBottom - 8, px(end) - px(start), 8);
    ctx.fillStyle = "#eff6f0";
    ctx.fillRect(px(start) + 2, plateTop + 1, Math.max(0, px(end) - px(start) - 4), 2);
    ctx.fillRect(px(start) + 2, plateBottom - 3, Math.max(0, px(end) - px(start) - 4), 2);
    ctx.fillStyle = COLORS.muted;
    ctx.font = '8px "Vazirmatn", Tahoma, sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("−", (px(start) + px(end)) / 2, plateTop - 4);
    ctx.textBaseline = "top";
    ctx.fillText("+", (px(start) + px(end)) / 2, plateBottom + 3);
    ctx.strokeStyle = "#98a69d";
    ctx.setLineDash([2, 3]);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(px(0), plotTop);
    ctx.lineTo(px(0), plotBottom);
    ctx.moveTo(px(settings.target), plotTop);
    ctx.lineTo(px(settings.target), plotBottom);
    ctx.stroke();
    ctx.setLineDash([]);

    function point(x, y) {
      return { x: px(x), y: py(y) };
    }
    if (settings.mode === "project") {
      const lowX = Math.max(settings.start + 0.0003, 0.0025);
      const highX = Math.min(end - 0.0002, settings.target - 0.0002);
      const count = 7;
      for (let i = 0; i < count; i += 1) {
        const seed = lowX + ((highX - lowX) * (i + 0.45)) / count;
        pathFor(1, seed, settings, point);
        pathFor(-1, seed, settings, point);
      }
    } else {
      const count = 9;
      for (let i = 0; i < count; i += 1) {
        const seed = start + (settings.plateLength * (i + 0.5)) / count;
        pathFor(1, seed, settings, point);
        pathFor(-1, seed, settings, point);
      }
    }

    const state = currentState(time);
    if (state) {
      for (let i = 0; i < state.dots.length; i += 1) {
        const dot = state.dots[i];
        if (!dot.launched) continue;
        const complete = result.landed[i];
        const path = complete
          ? [...completePath(i, time), [px(dot.x), py(dot.y)]]
          : dotsPath(i, time);
        if (path.length > 1) drawPolyline(path, dot.charge ? COLORS.green : COLORS.neutral, dot.charge ? 0.53 : 0.32, dot.charge ? 1.45 : 1.0);
      }
      for (let i = 0; i < state.dots.length; i += 1) {
        const dot = state.dots[i];
        if (!dot.launched) continue;
        const x = px(dot.x);
        const y = py(dot.y);
        const active = dot.charge !== 0;
        const radiusPx = Math.max(3.1, Math.min(4.2, 3.2 + result.radius * 12000));
        ctx.beginPath();
        ctx.arc(x + 0.7, y + 1.1, radiusPx + 1.8, 0, 2 * Math.PI);
        ctx.fillStyle = active ? "rgb(0 90 78 / 8%)" : "rgb(80 92 84 / 7%)";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(x, y, radiusPx, 0, 2 * Math.PI);
        ctx.fillStyle = active ? COLORS.green : COLORS.neutral;
        ctx.fill();
        ctx.beginPath();
        ctx.arc(x - 1, y - 1.2, radiusPx * 0.28, 0, 2 * Math.PI);
        ctx.fillStyle = "rgba(255,255,255,.75)";
        ctx.fill();
      }
    }

    function completePath(index, currentTime) {
      const history = result.histories[index];
      if (!history) return [];
      const cutoff = stateTimeForIndex(index, currentTime);
      return history
        .filter((sample) => sample.time <= cutoff)
        .map((sample) => [px(sample.x), py(sample.y)]);
    }

    function stateTimeForIndex(index, currentTime) {
      return Math.max(0, currentTime);
    }

    function dotsPath(index, currentTime) {
      const history = result.histories[index];
      if (!history) return [];
      return history
        .filter((sample) => sample.time <= currentTime)
        .slice(-160)
        .map((sample) => [px(sample.x), py(sample.y)]);
    }

    if (settings.mode === "project") {
      ctx.fillStyle = "#63776c";
      ctx.font = '8px "Vazirmatn", Tahoma, sans-serif';
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText("صفحات انحراف", (px(start) + px(end)) / 2, plotTop - 3);
    }
  }

  function paintPlot() {
    if (!result) return;
    const { width, height } = setCanvasSize(chart, chartContext);
    chartContext.clearRect(0, 0, width, height);
    const margin = { left: 34, right: 15, top: 9, bottom: 21 };
    const x0 = margin.left;
    const x1 = width - margin.right;
    const y0 = margin.top;
    const y1 = height - margin.bottom;
    const points = result.landed;
    const loY = Math.min(...points.map((p) => p.y)) * 1e6;
    const hiY = Math.max(...points.map((p) => p.y)) * 1e6;
    const spread = Math.max(hiY - loY, 8);
    const low = loY - spread * 0.27;
    const high = hiY + spread * 0.27;
    const positionX = (index) => x0 + ((index + 0.5) / points.length) * (x1 - x0);
    const positionY = (valueY) => y1 - ((valueY - low) / (high - low)) * (y1 - y0);
    chartContext.font = '8px "Vazirmatn", Tahoma, sans-serif';
    chartContext.textAlign = "right";
    chartContext.textBaseline = "middle";
    for (let i = 0; i < 3; i += 1) {
      const y = low + ((high - low) * i) / 2;
      const sy = positionY(y);
      chartContext.beginPath();
      chartContext.moveTo(x0, sy);
      chartContext.lineTo(x1, sy);
      chartContext.strokeStyle = COLORS.grid;
      chartContext.stroke();
      chartContext.fillStyle = "#829088";
      chartContext.fillText(number(y, 0), x0 - 7, sy);
    }
    chartContext.strokeStyle = "#e5ebe5";
    chartContext.beginPath();
    chartContext.moveTo(x0, y1);
    chartContext.lineTo(x1, y1);
    chartContext.stroke();
    chartContext.textAlign = "center";
    chartContext.textBaseline = "top";
    const labelIndices = new Set([0, Math.floor((points.length - 1) / 2), points.length - 1]);
    for (const index of labelIndices) {
      chartContext.fillStyle = "#819089";
      chartContext.fillText(fa.format(index + 1), positionX(index), y1 + 4);
    }
    chartContext.beginPath();
    points.forEach((drop, index) => {
      const x = positionX(index);
      const y = positionY(drop.y * 1e6);
      if (index === 0) chartContext.moveTo(x, y);
      else chartContext.lineTo(x, y);
    });
    chartContext.strokeStyle = "#9fc5b3";
    chartContext.lineWidth = 1.4;
    chartContext.stroke();
    for (const [index, drop] of points.entries()) {
      const x = positionX(index);
      const y = positionY(drop.y * 1e6);
      chartContext.beginPath();
      chartContext.arc(x, y, drop.charge === 0 ? 2.4 : 3.2, 0, 2 * Math.PI);
      chartContext.fillStyle = drop.charge === 0 ? COLORS.neutral : COLORS.green;
      chartContext.fill();
    }
  }

  function renderReadouts() {
    const settings = result.settings;
    $("metric-impact").textContent = number(result.meanY * 1e6, 1);
    $("metric-error").textContent = number(result.rms * 1e6, 2);
    $("metric-flight").textContent = number(result.meanFlight * 1e3, 3);
    const activeCount = result.landed.filter((dot) => dot.charge !== 0).length;
    $("metric-count").textContent = `${fa.format(activeCount)} قطرهٔ باردار از ${fa.format(settings.count)} قطره`;
    $("metric-impact-note").textContent =
      settings.mode === "project" ? "میانگین نقطهٔ چاپ، مدل پروژه" : "میانگین نقطهٔ چاپ در صفحهٔ هدف";
    const selected = currentState(scrubValue * result.lastTime);
    $("time-readout").textContent = `${timeFormat.format((selected?.time ?? 0) * 1000)} ms`;
    $("time-scrubber").value = String(Math.round(scrubValue * 1000));
    const currentLabel = playing ? "در حال پخش" : scrubValue === 1 ? "پایان مسیر" : "متوقف";
    $("simulation-state-label").textContent = currentLabel;
    $("simulation-state").classList.toggle("is-paused", !playing);
    $("play-button").classList.toggle("playing", playing);
    $("play-button").setAttribute("aria-label", playing ? "مکث شبیه‌سازی" : "پخش شبیه‌سازی");
  }

  function updateMode() {
    generalPanel.hidden = activeMode !== "general";
    projectPanel.hidden = activeMode !== "project";
    $("general-tab").classList.toggle("is-active", activeMode === "general");
    $("project-tab").classList.toggle("is-active", activeMode === "project");
    $("general-tab").setAttribute("aria-selected", String(activeMode === "general"));
    $("project-tab").setAttribute("aria-selected", String(activeMode === "project"));
    if (activeMode === "project") {
      $("scene-title").textContent = "میدان عددی و تصویر رسانا";
      $("panel-description").textContent = "پرهٔ میدان پروژه، درگ شیلر–ناومان و برهم‌کنش سه‌بعدی قطره‌ها.";
      $("model-note").innerHTML = '<span class="note-icon" aria-hidden="true">i</span><p>میدان از حل تفاضل محدود پروژه بارگیری شده است؛ تصاویر رسانا و درگ، حرکت قطره‌ها را تغییر می‌دهند.</p>';
    } else {
      $("scene-title").textContent = "میدان یکنواخت میان صفحات";
      $("panel-description").textContent = "مدل تعاملی برای تغییر هندسهٔ صفحات، شارژ، سرعت و فاصلهٔ پرواز.";
      $("model-note").innerHTML = '<span class="note-icon" aria-hidden="true">i</span><p>بار قطره از تقسیم حجمی پرتابه میان قطره‌های یک دورهٔ تحریک محاسبه می‌شود.</p>';
    }
    setPlaying(false);
    scrubValue = 0;
    scheduleCompute();
  }

  function setPlaying(next) {
    playing = next;
    if (next) {
      playStartedAt = performance.now();
      playbackStartProgress = scrubValue;
    }
    if (result) renderReadouts();
  }

  function frame(now) {
    animationToken = 0;
    if (!result) return;
    if (playing) {
      const elapsed = (now - playStartedAt) / 1000;
      const displayDuration = 8.5 / playbackSpeed;
      scrubValue = Math.min(1, playbackStartProgress + elapsed / displayDuration);
      if (scrubValue >= 1) playing = false;
      $("time-scrubber").value = String(Math.round(scrubValue * 1000));
      renderReadouts();
    }
    const time = scrubValue * result.lastTime;
    drawScene(time);
    if (playing) animationToken = requestAnimationFrame(frame);
  }

  function queuePaint() {
    if (!animationToken) animationToken = requestAnimationFrame(frame);
  }

  function captureHistories(output) {
    const history = Array.from({ length: output.landed.length }, () => []);
    for (const state of output.states) {
      for (let i = 0; i < state.dots.length; i += 1) {
        const dot = state.dots[i];
        if (dot.launched) history[i].push({ time: state.time, x: dot.x, y: dot.y });
      }
    }
    output.histories = history;
    return output;
  }

  async function compute() {
    clearTimeout(computeTimeout);
    const generation = ++computeGeneration;
    setPlaying(false);
    $("run-button").disabled = true;
    $("simulation-state-label").textContent = "در حال محاسبه";
    window.setTimeout(async () => {
      try {
        const settings = buildInput();
        const next = await simulate(settings, generation);
        if (!next || generation !== computeGeneration) return;
        result = captureHistories(next);
        scrubValue = 0;
        renderReadouts();
        paintPlot();
        $("run-button").disabled = false;
        queuePaint();
      } catch (error) {
        if (generation !== computeGeneration) return;
        $("run-button").disabled = false;
        $("simulation-state-label").textContent = "نیاز به تنظیم";
        $("model-note").innerHTML = `<span class="note-icon" aria-hidden="true">!</span><p>${error.message}</p>`;
        console.error(error);
      }
    }, 20);
  }

  function scheduleCompute() {
    clearTimeout(computeTimeout);
    computeGeneration += 1;
    computeTimeout = window.setTimeout(compute, 120);
  }

  function resetPanel() {
    const defaults = activeMode === "general" ? generalDefaults : projectDefaults;
    const prefix = activeMode === "general" ? "g-" : "p-";
    const map = activeMode === "general"
      ? { charge: "charge", speed: "speed", voltage: "voltage", gap: "gap", plateLength: "plate-length", target: "target", frequency: "frequency", nozzle: "nozzle", count: "count", code: "code", drag: "drag", pairs: "pairs", gravity: "gravity" }
      : { charge: "charge", speed: "speed", voltage: "voltage", count: "count", code: "code", images: "images", pairs: "pairs" };
    for (const [key, name] of Object.entries(map)) {
      const input = $(`${prefix}${name}`);
      if (input.type === "checkbox") input.checked = defaults[key];
      else input.value = String(defaults[key]);
    }
    refreshOutputs();
    scheduleCompute();
  }

  function init() {
    refreshOutputs();
    const tabs = [...document.querySelectorAll(".mode-tab")];
    for (const tab of tabs) {
      tab.addEventListener("click", () => {
        if (tab.dataset.mode === activeMode) return;
        activeMode = tab.dataset.mode;
        updateMode();
      });
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : tabs.indexOf(tab) === 0 ? 1 : 0;
        activeMode = tabs[next].dataset.mode;
        tabs[next].focus();
        updateMode();
      });
    }
    controls.forEach((control) => {
      control.addEventListener("input", () => {
        refreshOutputs();
        scheduleCompute();
      });
      control.addEventListener("change", () => {
        refreshOutputs();
        scheduleCompute();
      });
    });
    $("playback-speed").addEventListener("input", refreshOutputs);
    $("time-scrubber").addEventListener("input", () => {
      setPlaying(false);
      scrubValue = Number($("time-scrubber").value) / 1000;
      queuePaint();
    });
    $("play-button").addEventListener("click", () => {
      if (playing) {
        setPlaying(false);
        queuePaint();
      } else {
        if (scrubValue >= 1) scrubValue = 0;
        setPlaying(true);
        queuePaint();
      }
    });
    $("restart-button").addEventListener("click", () => {
      setPlaying(false);
      scrubValue = 0;
      renderReadouts();
      queuePaint();
    });
    $("run-button").addEventListener("click", compute);
    $("reset-params").addEventListener("click", resetPanel);
    const observer = new ResizeObserver(() => {
      clearTimeout(resizeTimeout);
      resizeTimeout = window.setTimeout(() => {
        paintPlot();
        queuePaint();
      }, 30);
    });
    observer.observe(canvas.parentElement);
    observer.observe(chart.parentElement);
    updateMode();
  }

  init();
})();
