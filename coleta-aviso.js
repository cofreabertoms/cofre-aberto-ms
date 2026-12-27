/* Cofre Aberto MS — data da coleta por base (correção geral dos estouros de tempo, item b, 27/12/2026).
   Quando uma base não foi atualizada na coleta de hoje (fonte lenta, erro, coleta interrompida), a página mostra 1 linha:
   "Os dados de <base> são de DD/MM/AAAA" — o dado anterior foi mantido, e base nova e base antiga nunca se misturam sem
   aviso. Lê /dados/coleta_por_base.json (gerado por scripts/coleta_por_base.py). A capa e o painel listam todas. */
(function () {
  if (window.__coletaAviso) return; window.__coletaAviso = 1;
  var br = function (iso) { if (!iso) return "uma coleta anterior"; var p = iso.slice(0, 10).split("-"); return p[2] + "/" + p[1] + "/" + p[0]; };
  var cam = location.pathname.replace(/index\.html$/, "");
  var geral = cam === "/" || cam === "/cofre-aberto-ms.html";
  var esc = function (t) { var d = document.createElement("div"); d.textContent = t; return d.innerHTML; };
  fetch("/dados/coleta_por_base.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    if (!d || !d.bases) return;
    var vistos = {}, itens = [];
    Object.keys(d.bases).forEach(function (k) {
      var b = d.bases[k];
      if (!b.aviso) return;
      var aqui = geral || (b.paginas || []).some(function (p) { return cam.indexOf(p) === 0 || location.pathname.indexOf(p) === 0; });
      if (!aqui || vistos[b.base]) return;
      vistos[b.base] = 1;
      itens.push("Os dados de " + esc(b.base) + " são de " + br(b.ultima_ok) + " (na coleta de " + br(b.coleta) + ", " + esc(b.motivo || "a coleta não terminou") + "; o dado anterior foi mantido).");
    });
    if (!itens.length) return;
    var el = document.createElement("div");
    el.className = "coleta-aviso";
    el.setAttribute("role", "note");
    el.style.cssText = "margin:8px auto;max-width:1100px;padding:8px 12px;border:1px dashed currentColor;border-radius:8px;font-size:14px;line-height:1.4;background:transparent;color:inherit";
    var mostrar = geral ? itens.slice(0, 6) : itens.slice(0, 3);
    el.innerHTML = "<strong>Data da coleta:</strong> " + mostrar.join(" ") + (itens.length > mostrar.length ? " (+" + (itens.length - mostrar.length) + " base(s) com dado de coleta anterior.)" : "");
    var alvo = document.querySelector("main") || document.body;
    alvo.insertBefore(el, alvo.firstChild);
  }).catch(function () {});
})();
