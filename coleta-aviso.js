/* Cofre Aberto MS — data da coleta por base (correção geral dos estouros de tempo, item b, 27/12/2026).
   Quando uma base não foi atualizada na coleta de hoje (fonte lenta, erro, coleta interrompida), avisa:
   "Os dados de <base> são de DD/MM/AAAA" — o dado anterior foi mantido, e base nova e base antiga nunca se misturam sem
   aviso. Lê /dados/coleta_por_base.json (gerado por scripts/coleta_por_base.py).
   Onde aparece (pedido do dono em 30/12/2026):
     capa (/)          nada;
     painel            só um ícone discreto (🕓) no botão da aba da base afetada, com o texto ao passar o mouse ou tocar;
     página da base    1 linha neutra no topo (páginas listadas em config/coleta_bases.json → paginas). */
(function () {
  if (window.__coletaAviso) return; window.__coletaAviso = 1;
  var br = function (iso) { if (!iso) return "uma coleta anterior"; var p = iso.slice(0, 10).split("-"); return p[2] + "/" + p[1] + "/" + p[0]; };
  var cam = location.pathname.replace(/index\.html$/, "");
  if (cam === "/") return;                                   // capa: sem aviso de data da coleta
  var painel = cam === "/cofre-aberto-ms.html";
  // página da base → aba do painel (o ícone vai no botão data-tab dessa aba)
  var ABA = [["/vereador/", "camara"], ["/vereadores-campo-grande", "camara"], ["/notas-camara-cg/", "camara"],
    ["/camara-municipal/campo-grande/", "camara"], ["/orgao/camara-campo-grande/", "camara"], ["/deputado-federal/", "deputados"],
    ["/senador", "senadores"], ["/deputado-estadual/", "deputados-estaduais"], ["/deputados-estaduais", "deputados-estaduais"],
    ["/camara-municipal/", "camaras-ms"], ["/vereadores/", "camaras-ms"], ["/prefeitura-campo-grande", "prefeitura"],
    ["/contratos", "contratos-cg"], ["/governo-ms", "governo-ms"], ["/supersalarios", "supersalarios"], ["/emendas", "emendas"],
    ["/shows", "shows"], ["/cache", "shows"], ["/publicidade", "publicidade"], ["/cartao-corporativo-presidente", "presidencia"],
    ["/presidencia", "presidencia"], ["/obras", "obras"], ["/salario-ministros-stf", "stf"], ["/stf", "stf"]];
  var abaDe = function (paginas) {
    for (var i = 0; i < (paginas || []).length; i++)
      for (var j = 0; j < ABA.length; j++) if (paginas[i].indexOf(ABA[j][0]) === 0) return ABA[j][1];
    return null;
  };
  var texto = function (b) {
    return "Os dados de " + b.base + " são de " + br(b.ultima_ok) + " (na coleta de " + br(b.coleta) + ", " +
      (b.motivo || "a coleta não terminou") + "; o dado anterior foi mantido).";
  };
  var esc = function (t) { var d = document.createElement("div"); d.textContent = t; return d.innerHTML; };
  fetch("/dados/coleta_por_base.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
    if (!d || !d.bases) return;
    var vistos = {}, itens = [], porAba = {};
    Object.keys(d.bases).forEach(function (k) {
      var b = d.bases[k];
      if (!b.aviso || vistos[b.base]) return;
      if (painel) {
        var a = abaDe(b.paginas);
        if (a) { vistos[b.base] = 1; (porAba[a] = porAba[a] || []).push(texto(b)); }
        return;
      }
      var aqui = (b.paginas || []).some(function (p) { return cam.indexOf(p) === 0 || location.pathname.indexOf(p) === 0; });
      if (!aqui) return;
      vistos[b.base] = 1;
      itens.push(texto(b));
    });
    if (painel) {
      Object.keys(porAba).forEach(function (a) {
        var bt = document.querySelector('[data-tab="' + a + '"]');
        if (!bt || bt.querySelector(".coleta-icone")) return;
        var t = porAba[a].join(" ");
        var ic = document.createElement("span");
        ic.className = "coleta-icone";
        ic.textContent = " 🕓";
        ic.title = t;
        ic.setAttribute("role", "img");
        ic.setAttribute("aria-label", "Data da coleta: " + t);
        ic.style.cssText = "font-size:.8em;opacity:.75;cursor:help";
        ic.addEventListener("click", function (ev) {   // celular: tocar mostra o texto (o title não aparece no toque)
          ev.stopPropagation(); ev.preventDefault();
          var ja = document.querySelector(".coleta-dica"); if (ja) { ja.remove(); if (ja.__de === ic) return; }
          var dica = document.createElement("div");
          dica.className = "coleta-dica"; dica.__de = ic; dica.textContent = t; dica.setAttribute("role", "note");
          var r = ic.getBoundingClientRect();
          dica.style.cssText = "position:fixed;z-index:9999;max-width:320px;padding:8px 10px;border-radius:8px;font-size:13px;line-height:1.35;" +
            "background:#1f2937;color:#f3f4f6;box-shadow:0 4px 14px rgba(0,0,0,.35);left:" + Math.max(8, Math.min(r.left, innerWidth - 330)) +
            "px;top:" + (r.bottom + 6) + "px";
          document.body.appendChild(dica);
          setTimeout(function () { document.addEventListener("click", function f() { dica.remove(); document.removeEventListener("click", f); }); }, 0);
        });
        bt.appendChild(ic);
      });
      return;
    }
    if (!itens.length) return;
    var el = document.createElement("p");
    el.className = "coleta-aviso";
    el.setAttribute("role", "note");
    el.style.cssText = "margin:6px auto;max-width:1100px;padding:0 12px;font-size:13px;line-height:1.4;opacity:.8;color:inherit";
    el.innerHTML = "🕓 " + itens.slice(0, 3).map(esc).join(" ") + (itens.length > 3 ? " (+" + (itens.length - 3) + " base(s) com dado de coleta anterior.)" : "");
    var alvo = document.querySelector("main") || document.body;
    alvo.insertBefore(el, alvo.firstChild);
  }).catch(function () {});
})();
