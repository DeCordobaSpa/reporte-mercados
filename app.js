const NOMBRES = {usdclp: "Dólar", cobre: "Cobre", oro: "Oro", brent: "Brent"};
const fmtDia = f => { const d = new Date(f + "T12:00:00"); return d.toLocaleDateString("es-CL", {weekday: "short"}).replace(".", "") + " " + d.toLocaleDateString("es-CL", {day: "2-digit", month: "2-digit"}); };
const fmtFecha = f => new Date(f + "T12:00:00").toLocaleDateString("es-CL", {weekday: "short", day: "2-digit", month: "short"});
const fmtNum = (v, d) => v == null ? "–" : v.toLocaleString("es-CL", {minimumFractionDigits: d, maximumFractionDigits: d});
let datos = null, filtro = "Todas", filtroN = "Todas";

async function cargar() {
  document.getElementById("actualizado").textContent = "Cargando…";
  try {
    const r = await fetch("data/data.json?t=" + Date.now(), {cache: "no-store"});
    datos = await r.json();
    pintar();
  } catch (e) {
    document.getElementById("actualizado").textContent = "Sin conexión y sin datos guardados.";
  }
}

function velas(serie, dec) {
  const s = serie.filter(x => !x.sin_dato);
  if (!s.length) return "";
  const W = 320, H = 110, pad = 6, lo = Math.min(...s.map(x => x.minimo)), hi = Math.max(...s.map(x => x.maximo));
  const y = v => pad + (hi - v) / ((hi - lo) || 1) * (H - 2 * pad), paso = W / s.length;
  return `<svg class="velas" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Velas de 5 días">` +
    s.map((x, i) => {
      const cx = paso * i + paso / 2, sube = x.cierre >= x.apertura, col = sube ? "var(--up)" : "var(--dn)";
      const top = y(Math.max(x.apertura, x.cierre)), alto = Math.max(1.5, Math.abs(y(x.apertura) - y(x.cierre)));
      return `<line x1="${cx}" x2="${cx}" y1="${y(x.maximo)}" y2="${y(x.minimo)}" stroke="${col}" stroke-width="1.5"/>` +
        `<rect x="${cx - paso * .22}" y="${top}" width="${paso * .44}" height="${alto}" fill="${col}" rx="2"><title>${x.fecha}: A ${fmtNum(x.apertura, dec)} · Máx ${fmtNum(x.maximo, dec)} · Mín ${fmtNum(x.minimo, dec)} · C ${fmtNum(x.cierre, dec)}</title></rect>`;
    }).join("") + "</svg>";
}

function pintar() {
  const gen = new Date(datos.generado);
  document.getElementById("actualizado").textContent =
    "Actualizado " + gen.toLocaleString("es-CL", {dateStyle: "medium", timeStyle: "short"}) + " (hora de Chile)";

  const res = document.getElementById("resumen"), cont = document.getElementById("instrumentos");
  res.innerHTML = cont.innerHTML = "";
  for (const ins of datos.instrumentos) {
    const s = ins.serie.filter(x => !x.sin_dato), ult = s[s.length - 1], pri = s[0];
    if (ult) {
      const var5 = pri ? (ult.cierre / pri.apertura - 1) * 100 : null;
      res.insertAdjacentHTML("beforeend", `<div class="kpi"><div class="n">${ins.nombre}</div>
        <div class="v">${fmtNum(ult.cierre, ins.decimales)}</div>
        <div class="${ult.variacion_pct >= 0 ? "up" : "dn"} small">${ult.variacion_pct >= 0 ? "▲" : "▼"} ${fmtNum(ult.variacion_pct, 2)}% día
        · <span class="${var5 >= 0 ? "up" : "dn"}">${fmtNum(var5, 2)}% 5 días</span></div></div>`);
    }
    const filas = ins.serie.map(x => x.sin_dato
      ? `<tr><td>${fmtDia(x.fecha)}</td><td colspan="5" class="muted">Sin dato</td></tr>`
      : `<tr class="${x.dudoso ? "dudoso" : ""}" title="${x.dudoso ? "Dato de la fuente posiblemente erróneo" : ""}">
          <td class="nw">${fmtDia(x.fecha)}${x.dudoso ? " ⚠" : ""}</td><td>${fmtNum(x.apertura, ins.decimales)}</td>
          <td>${fmtNum(x.maximo, ins.decimales)}</td><td>${fmtNum(x.minimo, ins.decimales)}</td>
          <td><b>${fmtNum(x.cierre, ins.decimales)}</b></td>
          <td class="${(x.variacion_pct ?? 0) >= 0 ? "up" : "dn"}">${x.variacion_pct == null ? "–" : fmtNum(x.variacion_pct, 2) + "%"}</td></tr>`).join("");
    let extra = "";
    if (ins.id === "usdclp" && datos.dolar_observado?.length) {
      const o = datos.dolar_observado[0];
      extra = `<p class="small muted">Dólar observado Banco Central (${fmtFecha(o.fecha)}): <b>${fmtNum(o.valor, 2)}</b></p>`;
    }
    cont.insertAdjacentHTML("beforeend", `<article class="card"><h2>${ins.nombre}</h2>
      <div class="sub">${ins.unidad} · fuente ${ins.fuente}</div>${velas(ins.serie, ins.decimales)}
      <table><thead><tr><th>Día</th><th>Apertura</th><th>Máx</th><th>Mín</th><th>Cierre</th><th>Var.</th></tr></thead>
      <tbody>${filas}</tbody></table>${extra}</article>`);
  }
  pintarEventos();
  pintarNoticias();
  const av = [...(datos.errores || [])];
  if (datos.instrumentos.some(i => i.serie.some(x => x.dudoso))) av.push("⚠ marca días donde la fuente entrega valores incoherentes.");
  document.getElementById("avisos").textContent = av.join(" ");
}

function pintarEventos() {
  const cats = ["Todas", ...new Set(datos.eventos.map(e => e.categoria))];
  document.getElementById("filtros").innerHTML = cats.map(c =>
    `<button class="chip ${c === filtro ? "on" : ""}" data-c="${c}">${c}</button>`).join("");
  document.querySelectorAll("#filtros .chip").forEach(b => b.onclick = () => { filtro = b.dataset.c; pintarEventos(); });
  const hoy = new Date().toLocaleDateString("en-CA", {timeZone: "America/Santiago"});
  const lista = datos.eventos.filter(e => filtro === "Todas" || e.categoria === filtro);
  document.getElementById("eventos").innerHTML = lista.length ? lista.map(e => {
    const dias = Math.round((new Date(e.fecha) - new Date(hoy)) / 864e5);
    const cuando = dias === 0 ? "hoy" : dias === 1 ? "mañana" : `en ${dias} días`;
    return `<li class="${dias === 0 ? "hoy" : ""}"><div class="f">${fmtFecha(e.fecha)}<small>${cuando}</small></div>
      <div><div><b>${e.titulo}</b></div><div class="small muted">${e.detalle || ""}</div>
      <div>${(e.afecta || []).map(a => `<span class="tag">${NOMBRES[a] || a}</span>`).join("")}<span class="tag">${e.categoria}</span></div></div></li>`;
  }).join("") : `<li class="muted">Sin eventos en esta categoría.</li>`;
}

function pintarNoticias() {
  const ns = datos.noticias || [];
  const temas = ["Todas", ...new Set(ns.map(n => n.nombre))];
  document.getElementById("filtrosN").innerHTML = temas.map(c =>
    `<button class="chip ${c === filtroN ? "on" : ""}" data-c="${c}">${c}</button>`).join("");
  document.querySelectorAll("#filtrosN .chip").forEach(b => b.onclick = () => { filtroN = b.dataset.c; pintarNoticias(); });
  const esc = t => t.replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const lista = ns.filter(n => filtroN === "Todas" || n.nombre === filtroN)
    .sort((a, b) => b.fecha.localeCompare(a.fecha)).slice(0, filtroN === "Todas" ? 12 : 99);
  document.getElementById("noticias").innerHTML = lista.length ? lista.map(n => {
    const h = Math.max(0, Math.round((Date.now() - new Date(n.fecha)) / 36e5));
    return `<li><a href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.titulo)}</a>
      <div class="small muted">${esc(n.fuente)} · hace ${h < 1 ? "menos de 1 h" : h + " h"} <span class="tag">${n.nombre}</span></div></li>`;
  }).join("") : `<li class="muted">Sin noticias recientes.</li>`;
}

document.getElementById("recargar").onclick = cargar;
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
cargar();
