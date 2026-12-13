/* 前端：任务进度轮询 + 图表。图表颜色读取 CSS 变量，跟随明暗主题。 */
(function () {
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const CAT_VAR = { block_all: "--c1", block_training: "--c2", paid: "--c3", allow_all: "--c4", no_rules: "--c5" };
  const catColor = (cat) => css(CAT_VAR[cat] || "--c0");

  function baseOptions() {
    const text = css("--text-2"), grid = css("--border");
    if (window.Chart) {
      Chart.defaults.color = text;
      Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
      Chart.defaults.borderColor = grid;
    }
    return { responsive: true, maintainAspectRatio: false, animation: false };
  }

  function pollJob(msgs) {
    const box = document.getElementById("job");
    if (!box) return;
    const api = box.dataset.api;
    const list = document.getElementById("job-steps");
    async function tick() {
      let d;
      try {
        const r = await fetch(api, { headers: { Accept: "application/json" } });
        d = await r.json();
      } catch (e) { setTimeout(tick, 2000); return; }
      list.innerHTML = "";
      for (const s of d.steps || []) {
        const li = document.createElement("li");
        li.className = s.state;
        li.textContent = s.label;
        if (s.detail) {
          const sp = document.createElement("span");
          sp.className = "detail"; sp.textContent = s.detail;
          li.appendChild(sp);
        }
        list.appendChild(li);
      }
      if (d.status === "done") { window.location.href = d.redirect; return; }
      if (d.status === "failed") {
        const err = document.getElementById("job-error");
        err.hidden = false; err.textContent = msgs.failed + ": " + d.error;
        document.getElementById("job-back").hidden = false;
        document.getElementById("job-msg").hidden = true;
        return;
      }
      setTimeout(tick, 1000);
    }
    tick();
  }

  function shareChart(id, data) {
    const el = document.getElementById(id);
    if (!el || !window.Chart) return;
    const opts = baseOptions();
    const surface = css("--surface");
    new Chart(el, {
      type: "bar",
      data: {
        labels: data.labels,
        datasets: data.series.map((s) => ({
          label: s.label, data: s.data, backgroundColor: catColor(s.cat),
          borderColor: surface, borderWidth: { top: 2, bottom: 0, left: 0, right: 0 },
          borderRadius: 4, borderSkipped: false, maxBarThickness: 64,
        })),
      },
      options: Object.assign(opts, {
        scales: {
          x: { stacked: true, grid: { display: false } },
          y: { stacked: true, max: 100, ticks: { callback: (v) => v + "%" } },
        },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 12, boxHeight: 12 } },
          tooltip: { mode: "index", callbacks: { label: (c) => ` ${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` } },
        },
      }),
    });
  }

  function lineChart(id, data) {
    const el = document.getElementById(id);
    if (!el || !window.Chart) return;
    const colors = [css("--c1"), css("--c2"), css("--c3")];
    new Chart(el, {
      type: "line",
      data: {
        labels: data.labels,
        datasets: data.series.map((s, i) => ({
          label: s.label, data: s.data, borderColor: colors[i], backgroundColor: colors[i],
          borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, tension: 0,
        })),
      },
      options: Object.assign(baseOptions(), {
        interaction: { mode: "index", intersect: false },
        scales: { y: { beginAtZero: true, ticks: { callback: (v) => v + "%" } }, x: { grid: { display: false } } },
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 12, boxHeight: 12 } },
          tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` } },
        },
      }),
    });
  }

  function timelineChart(id, data) {
    const el = document.getElementById(id);
    if (!el || !window.Chart) return;
    const surface = css("--surface");
    new Chart(el, {
      type: "line",
      data: {
        labels: data.labels,
        datasets: [{
          data: data.points, showLine: true, borderColor: css("--border"), borderWidth: 2,
          pointRadius: 9, pointHoverRadius: 11, pointBorderColor: surface, pointBorderWidth: 2,
          pointBackgroundColor: data.points.map((p) => catColor(p.cat)),
        }],
      },
      options: Object.assign(baseOptions(), {
        scales: {
          x: { type: "category", labels: data.labels, grid: { display: false } },
          y: { type: "category", labels: data.categories, offset: true },
        },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${c.raw.y}` } } },
      }),
    });
  }

  window.AISig = { pollJob, shareChart, lineChart, timelineChart };
})();
