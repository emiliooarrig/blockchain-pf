// Barra lateral «Sellar tu cuaderno» de la vista Nodo: 9 pasos con su estado (hecho / en curso / pendiente).
// Sin dependencias. Los textos que vienen del servidor (título del sello) se insertan con textContent; nunca con innerHTML.
(() => {
  "use strict";

  const { $, api } = window.Sellalo;
  const CLAVE = "sellalo.seguimiento";
  const TOTAL = 9;
  const SECCION_DE = ["identidad", "red", "sellar", "sellar", "sellar", "firmas", "minado", "cadena", "prioridad"];
  const IDS = ["desbloquear", "conectar", "documento", "autores", "proponer", "firmas", "minar", "replicar", "certificado"];
  const NOMBRE_ESTADO = { hecho: "hecho", curso: "en curso", pendiente: "pendiente" };
  const ICONO = { hecho: "✓", curso: "●", pendiente: "○" };

  // seguimiento: {id, doc_hash, titulo, descargado, base}; base = certificados emitidos al empezar a seguirlo.
  let seg = null;
  let est = null;                 // último /estado
  let prio = null;                // última respuesta de /prioridad para el sello en seguimiento
  let consultando = false, ultimaConsulta = 0, prellenado = false;
  let ultimoHtml = "";

  function guardar() {
    try { if (seg) sessionStorage.setItem(CLAVE, JSON.stringify(seg)); else sessionStorage.removeItem(CLAVE); } catch { /* sólo memoria */ }
  }
  function cargar() {
    try {
      const v = JSON.parse(sessionStorage.getItem(CLAVE) || "null");
      if (v && typeof v.doc_hash === "string" && /^[0-9a-f]{64}$/.test(v.doc_hash)) seg = v;
    } catch { seg = null; }
  }

  // ---------------------------------------------------------------- formulario en vivo (sin tocarlo)
  function formulario() {
    const archivo = !!($("#in-sello-archivo").files && $("#in-sello-archivo").files.length);
    const titulo = $("#in-sello-titulo").value.trim() !== "";
    const inv = $("#in-sello-inv").value.trim() !== "";
    const n = document.querySelectorAll("#autores-lista input:checked").length;
    const u = Number($("#in-sello-umbral").value);
    return { campos: [archivo, titulo, inv].filter(Boolean).length, n, u, umbralOk: Number.isInteger(u) && u >= 1 && n >= 1 && u <= n };
  }

  // ---------------------------------------------------------------- cálculo de cada paso
  function calcular() {
    const e = est, f = formulario();
    const nodo = e && e.nodo ? e.nodo : {};
    const pares = e && e.pares ? e.pares.length : 0;
    const enFirma = seg && e ? (e.sellos_en_firma || []).find((s) => s.doc_hash === seg.doc_hash) : null;
    const enPend = seg && e ? (nodo.pendientes || []).some((t) => t.doc_hash === seg.doc_hash) : false;
    const sello = prio && prio.sellos && prio.sellos.length
      ? (prio.sellos.find((s) => s.laboratorio === nodo.id) || prio.sellos[0]) : null;
    const minado = !!sello;
    const k = e && e.consistencia ? e.consistencia : null;
    const replicado = minado && ((k && k.nodos >= 2 && k.con_mi_punta === k.nodos) || sello.confirmaciones >= 1);
    const certs = e && e.sesion ? Number(e.sesion.certificados_emitidos || 0) : 0;
    const certHecho = !!seg && (seg.descargado || (minado && seg.base != null && certs > seg.base));
    const P = (estado, detalle, ayuda) => ({ estado, detalle: detalle || "", ayuda });
    const sin = "Primero propón el sello (pasos 3 a 5).";

    const p = [];
    p.push(nodo.desbloqueado ? P("hecho", "", "Nodo desbloqueado.") : P("pendiente", "", "Escribe la contraseña de tu laboratorio."));
    p.push(pares >= 1 ? P("hecho", `${pares} ${pares === 1 ? "par" : "pares"}`, "Ya hay laboratorios conectados.")
      : P("pendiente", "", "Agrega la IP y el puerto de otro laboratorio."));
    p.push(seg ? P("hecho", "", "Documento, título e investigador listos.")
      : f.campos === 3 ? P("hecho", "", "Documento, título e investigador listos.")
      : f.campos > 0 ? P("curso", `${f.campos} de 3 datos`, "Completa el archivo, el título y el investigador.")
      : P("pendiente", "", "Elige el archivo y escribe título e investigador."));
    p.push(seg ? P("hecho", "", "Autores y umbral enviados.")
      : f.umbralOk && f.campos === 3 ? P("hecho", `${f.u} de ${f.n}`, "Firmas necesarias frente a autores marcados.")
      : f.umbralOk ? P("curso", `${f.u} de ${f.n}`, "Revisa los autores y cuántas firmas necesitas; se confirma al completar el paso 3.")
      : P("pendiente", `${f.u || 0} de ${f.n}`, "El umbral debe estar entre 1 y el número de autores marcados."));
    p.push(seg ? P("hecho", "", "Sello propuesto en esta sesión.")
      : P("pendiente", "", "Pulsa «Firmar y proponer sello»."));
    p.push(!seg ? P("pendiente", "", sin)
      : enFirma ? P("curso", `${(enFirma.firmas || []).length} de ${enFirma.umbral}`, "Faltan firmas de tus co-autores.")
      : P("hecho", enPend ? "en pendientes" : "", "Ya tiene las firmas necesarias."));
    p.push(!seg ? P("pendiente", "", sin)
      : minado ? P("hecho", `bloque #${sello.numero}`, "El sello ya está en un bloque.")
      : enFirma ? P("pendiente", "", "Primero deben firmar tus co-autores.")
      : P("curso", "esperando bloque", "Inicia el minado en la sección 5."));
    p.push(!seg ? P("pendiente", "", sin)
      : replicado ? P("hecho", k && k.nodos >= 2 && k.con_mi_punta === k.nodos ? `${k.con_mi_punta} de ${k.nodos} nodos` : `${sello.confirmaciones} confirmaciones`, "Los demás laboratorios ya lo tienen.")
      : minado ? P("curso", k ? `${k.con_mi_punta} de ${k.nodos} nodos` : "", "Espera a que los demás nodos se sincronicen.")
      : P("pendiente", "", "Antes hay que minar el bloque."));
    p.push(!seg ? P("pendiente", "", sin)
      : certHecho ? P("hecho", "", "Certificado descargado.")
      : minado ? P("curso", "", "Consulta el documento en la sección 8 y descarga el certificado.")
      : P("pendiente", "", "Antes hay que minar el bloque."));
    return p;
  }

  // ---------------------------------------------------------------- render
  function render() {
    const p = calcular();
    const hechos = p.filter((x) => x.estado === "hecho").length;
    const actual = p.findIndex((x) => x.estado !== "hecho");
    const firma = JSON.stringify([p, actual, seg && seg.titulo]);
    if (firma === ultimoHtml) return;
    ultimoHtml = firma;
    p.forEach((x, i) => {
      const li = document.getElementById(`paso-${IDS[i]}`);
      if (!li) return;
      li.className = `paso paso-${x.estado}${i === actual ? " paso-actual" : ""}`;
      li.dataset.estado = x.estado;
      if (i === actual) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      li.querySelector(".paso-icono").textContent = ICONO[x.estado];
      li.querySelector(".paso-estado-txt").textContent = `(${NOMBRE_ESTADO[x.estado]})`;
      li.querySelector(".paso-detalle").textContent = x.detalle;
      li.querySelector(".paso-ayuda").textContent = x.ayuda;
    });
    const faltan = TOTAL - hechos;
    $("#pasos-resumen").textContent = faltan === 0 ? "¡Entrada sellada y certificada!" : `Te ${faltan === 1 ? "falta 1 paso" : `faltan ${faltan} pasos`}`;
    const pr = $("#pasos-progreso");
    pr.setAttribute("aria-valuenow", String(hechos));
    pr.setAttribute("aria-valuetext", `${hechos} de ${TOTAL} pasos`);
    $("#pasos-relleno").style.width = `${Math.round((hechos / TOTAL) * 100)}%`;
    $("#pasos-flotante-n").textContent = `${hechos}/${TOTAL}`;
    const sg = $("#pasos-sigue");
    sg.hidden = !seg;
    if (seg) $("#pasos-sigue-titulo").textContent = `«${seg.titulo || "sin título"}»`;
    document.querySelectorAll("section.card.seccion-actual").forEach((s) => s.classList.remove("seccion-actual"));
    if (actual >= 0) { const s = document.getElementById(`seccion-${SECCION_DE[actual]}`); if (s) s.classList.add("seccion-actual"); }
  }

  // ---------------------------------------------------------------- consulta del sello en seguimiento
  async function consultar() {
    if (!seg || consultando || document.hidden) return;
    if (prio && prio.sellos && prio.sellos.length && prio.sellos.every((s) => s.confirmaciones >= s.requeridas)) return;   // ya confirmado
    if (Date.now() - ultimaConsulta < 2900) return;
    consultando = true; ultimaConsulta = Date.now();
    try {
      const fd = new FormData();
      fd.append("doc_hash", seg.doc_hash);
      fd.append("seguimiento", "1");   // consulta automática de la barra: no cuenta como consulta del usuario
      const r = await api("/prioridad", { metodo: "POST", form: fd });
      if (r.ok && seg) { prio = r.data; prellenar(); }
    } finally { consultando = false; render(); }
  }

  // Deja el hash en la consulta de la sección 8 (una vez) para que descargar el certificado sea un clic.
  function prellenar() {
    if (prellenado || !seg || !prio || !prio.sellos || !prio.sellos.length) return;
    const campo = $("#in-prio-hash");
    if (!campo || campo.value.trim() !== "") return;
    prellenado = true;
    campo.value = seg.doc_hash;
    campo.dispatchEvent(new Event("input", { bubbles: true }));
  }

  // ---------------------------------------------------------------- API para sellalo.js
  function seguir(s) {
    if (!s || !/^[0-9a-f]{64}$/.test(s.doc_hash || "")) return;
    seg = { id: s.id || "", doc_hash: s.doc_hash, titulo: String(s.titulo || ""), descargado: false,
            base: est && est.sesion ? Number(est.sesion.certificados_emitidos || 0) : null };
    prio = null; prellenado = false; ultimaConsulta = 0; ultimoHtml = "";
    guardar(); render(); consultar();
  }
  function certificadoDescargado(hash) {
    if (seg && seg.doc_hash === hash) { seg.descargado = true; guardar(); render(); }
  }
  function actualizar(e) {
    est = e;
    if (seg && seg.base == null && e.sesion) { seg.base = Number(e.sesion.certificados_emitidos || 0); guardar(); }
    render();
    consultar();
  }
  window.Pasos = { seguir, certificadoDescargado, actualizar };

  // ---------------------------------------------------------------- eventos del formulario y de la barra
  const form = $("#form-sello");
  form.addEventListener("input", render);
  form.addEventListener("change", render);
  $("#pasos-otra").addEventListener("click", () => {
    seg = null; prio = null; prellenado = false; guardar();
    $("#in-sello-archivo").value = ""; $("#in-sello-titulo").value = ""; $("#in-sello-inv").value = "";
    const box = $("#sello-resultado"); if (box) box.hidden = true;
    ultimoHtml = ""; render();
    $("#in-sello-archivo").focus();
  });

  // ---------------------------------------------------------------- panel móvil / mediano
  const barra = $("#pasos-barra"), btn = $("#pasos-flotante"), fondo = $("#pasos-fondo");
  const ancho = window.matchMedia("(min-width: 1200px)");
  function abierta() { return barra.classList.contains("abierto"); }
  function abrir() {
    barra.classList.add("abierto"); fondo.hidden = false;
    barra.setAttribute("role", "dialog"); barra.setAttribute("aria-modal", "true");
    btn.setAttribute("aria-expanded", "true");
    $("#pasos-cerrar").focus();
  }
  function cerrar(devolverFoco) {
    barra.classList.remove("abierto"); fondo.hidden = true;
    barra.removeAttribute("role"); barra.removeAttribute("aria-modal");
    btn.setAttribute("aria-expanded", "false");
    if (devolverFoco) btn.focus();
  }
  btn.addEventListener("click", () => (abierta() ? cerrar(true) : abrir()));
  $("#pasos-cerrar").addEventListener("click", () => cerrar(true));
  fondo.addEventListener("click", () => cerrar(true));
  barra.addEventListener("click", (ev) => { if (ev.target.closest && ev.target.closest(".paso-ir") && abierta()) cerrar(false); });
  const alCambiarAncho = () => { if (ancho.matches && abierta()) cerrar(false); };
  if (ancho.addEventListener) ancho.addEventListener("change", alCambiarAncho);
  document.addEventListener("keydown", (ev) => {
    if (!abierta()) return;
    if (ev.key === "Escape") { ev.preventDefault(); cerrar(true); return; }
    if (ev.key !== "Tab") return;
    const foco = [...barra.querySelectorAll("a[href], button:not([disabled])")].filter((x) => !x.hidden && x.offsetParent !== null);
    if (!foco.length) return;
    const primero = foco[0], ultimo = foco[foco.length - 1];
    if (!barra.contains(document.activeElement)) { ev.preventDefault(); primero.focus(); }
    else if (ev.shiftKey && document.activeElement === primero) { ev.preventDefault(); ultimo.focus(); }
    else if (!ev.shiftKey && document.activeElement === ultimo) { ev.preventDefault(); primero.focus(); }
  });

  cargar();
  render();
  setInterval(consultar, 3000);
})();
