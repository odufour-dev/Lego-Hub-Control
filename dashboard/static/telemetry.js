// Mesures du hub : batterie, température, rotation, et courbes des dernières secondes.

import { byId } from "./dom.js";

const WINDOW = 20; // secondes affichées par les courbes
const WIDTH = 600;
const HEIGHT = 160;
const SVG = "http://www.w3.org/2000/svg";

function format(value, digits, unit) {
  if (value == null) return "–";
  const options = { minimumFractionDigits: digits, maximumFractionDigits: digits };
  return `${value.toLocaleString("fr-FR", options)}${unit === "°" ? "" : "\u00a0"}${unit}`;
}

function add(parent, name, attributes = {}, text = "") {
  const node = parent.namespaceURI === SVG || name === "svg"
    ? document.createElementNS(SVG, name) : document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  parent.append(node);
  return node;
}

/** Courbe des dernières secondes ; survoler pour lire une valeur passée. */
class Chart {
  constructor(id, { title, series, unit, digits, range, wrap = Infinity }) {
    Object.assign(this, { unit, digits, range, wrap, samples: [], pointer: null });
    const figure = byId(id);
    const caption = add(figure, "figcaption");
    add(caption, "strong", {}, title);
    this.moment = add(caption, "span", { class: "moment" });
    const legend = add(figure, "ul", { class: "legend" });
    this.outputs = series.map((name, index) => {
      const item = add(legend, "li", { class: `series-${index + 1}` });
      add(item, "span", {}, name);
      return add(item, "b");
    });
    const plot = add(figure, "div", { class: "plot" });
    this.svg = add(plot, "svg", {
      viewBox: `0 0 ${WIDTH} ${HEIGHT}`, preserveAspectRatio: "none", role: "img",
      "aria-label": `${title} : courbe des ${WINDOW} dernières secondes`,
    });
    this.zero = add(this.svg, "line", { class: "grid", x1: 0, x2: WIDTH });
    this.paths = series.map((_, index) => add(this.svg, "path", { class: `series-${index + 1}` }));
    this.cursor = add(this.svg, "line", { class: "cursor", y1: 0, y2: HEIGHT });
    this.top = add(plot, "span", { class: "top" });
    this.bottom = add(plot, "span", { class: "bottom" });
    const times = add(figure, "div", { class: "times" });
    add(times, "span", {}, `il y a ${WINDOW} s`);
    add(times, "span", {}, "maintenant");
    plot.addEventListener("pointermove", (event) => {
      const box = plot.getBoundingClientRect();
      this.pointer = (event.clientX - box.left) / box.width;
      this.draw();
    });
    plot.addEventListener("pointerleave", () => {
      this.pointer = null;
      this.draw();
    });
  }

  clear() {
    this.samples = [];
  }

  push(time, values) {
    this.samples.push({ time, values });
    while (time - this.samples[0].time > WINDOW) this.samples.shift();
    this.draw();
  }

  draw() {
    if (!this.samples.length) return;
    const now = this.samples.at(-1).time;
    const peak = Math.max(...this.samples.flatMap(({ values }) => values.map(Math.abs)));
    const limit = this.range.find((step) => step >= peak) ?? Math.ceil(peak);
    const x = (time) => WIDTH * (1 - (now - time) / WINDOW);
    const y = (value) => HEIGHT / 2 * (1 - value / limit);

    this.paths.forEach((path, index) => {
      let previous;
      path.setAttribute("d", this.samples.map(({ time, values }) => {
        // de +180° à -180° : même position, ne pas tracer de saut
        const jump = previous === undefined || Math.abs(values[index] - previous) > this.wrap;
        previous = values[index];
        return `${jump ? "M" : "L"}${x(time).toFixed(1)} ${y(previous).toFixed(1)}`;
      }).join(""));
    });
    this.zero.setAttribute("y1", y(0));
    this.zero.setAttribute("y2", y(0));
    this.top.textContent = format(limit, 0, this.unit);
    this.bottom.textContent = format(-limit, 0, this.unit);

    let read = this.samples.at(-1);
    this.cursor.style.display = this.pointer === null ? "none" : "";
    if (this.pointer !== null) {
      const target = now - (1 - this.pointer) * WINDOW;
      const distance = ({ time }) => Math.abs(time - target);
      read = this.samples.reduce((best, item) => (distance(item) < distance(best) ? item : best));
      this.cursor.setAttribute("x1", x(read.time));
      this.cursor.setAttribute("x2", x(read.time));
    }
    this.moment.textContent = this.pointer === null ? "" : `il y a ${format(now - read.time, 1, "s")}`;
    this.outputs.forEach((output, index) => {
      output.textContent = format(read.values[index], this.digits, this.unit);
    });
  }
}

const charts = {
  tilt: new Chart("tilt", {
    title: "Inclinaison", series: ["Avant levé (+) / baissé (−)", "Penché à droite (+) / gauche (−)"],
    unit: "°", digits: 0, range: [45, 90, 180], wrap: 180,
  }),
  acceleration: new Chart("acceleration", {
    title: "Accélération", series: ["x", "y", "z"], unit: "g", digits: 2, range: [2, 4, 8],
  }),
};

/** Affiche les mesures, ou masque la section si `telemetry` est nul. */
export function showTelemetry(telemetry) {
  byId("telemetry").hidden = !telemetry;
  if (!telemetry) {
    Object.values(charts).forEach((chart) => chart.clear());
    return;
  }
  byId("battery").textContent = format(telemetry.battery, 0, "%");
  byId("temperature").textContent = format(telemetry.temperature, 1, "°C");
  for (const axis of [0, 1, 2]) {
    byId(`gyro-${axis}`).textContent = format(telemetry.gyroscope?.[axis], 0, "°/s");
  }
  const time = performance.now() / 1000;
  for (const [name, chart] of Object.entries(charts)) {
    if (telemetry[name]) chart.push(time, telemetry[name]);
  }
}
