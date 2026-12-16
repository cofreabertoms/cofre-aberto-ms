/* Cofre Aberto MS — quando uma página (boletim, empresas, órgãos, municípios, metodologia) é aberta DENTRO do painel
   (num quadro), esconde o cabeçalho, o rodapé e o mapa do site dela — o painel já tem o menu — e faz os links que
   levam ao painel ou à capa abrirem na janela inteira. */
(function () {
  if (window.top === window.self) return;
  document.documentElement.classList.add("embutido");
  var st = document.createElement("style");
  st.textContent = ".embutido .page>nav,.embutido body>nav,.embutido footer,.embutido .mapa-site,.embutido .breadcrumb{display:none!important}" +
    ".embutido .page{padding-top:4px}";
  document.head.appendChild(st);
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a[href]");
    if (!a) return;
    var u = new URL(a.href, location.href);
    if (u.origin !== location.origin || /cofre-aberto-ms\.html$/.test(u.pathname) || u.pathname === "/" || u.pathname === "/index.html") a.target = "_top";
  }, true);
})();

/* Cofre Aberto MS — menu de navegação nas páginas soltas (02/12/2026).
   Quem chega pelo Google direto numa página (câmara, município, empresa, órgão, parlamentar, cachê, temas) ganha o mesmo
   menu do painel: barra lateral no computador e barra "Todas as seções" no celular. Desde 15/12/2026 o menu é montado a
   partir de /mapa-site.json (arquivo único gerado de scripts/mapa_site.py), para a aba ser igual em todas as páginas sem
   depender da cópia do mapa embutida no rodapé de cada uma — página gerada antes de uma mudança de menu mostrava a lateral
   antiga. Se o JSON falhar (rede, 404, formato inesperado), usa a cópia do rodapé da própria página, como antes.
   Título, canonical e conteúdo da página não mudam. Dentro do painel (quadro) e na capa/painel o menu não aparece.
   O script é carregado no <head>: espera a página. */
function menuSite() {
  if (window.top !== window.self) return;
  var p = location.pathname;
  if (p === "/" || p === "/index.html" || /cofre-aberto-ms\.html$/.test(p)) return;
  var mapa = document.querySelector("nav.mapa-site");
  if (!mapa || document.querySelector(".menu-site")) return;
  var esc = function (s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); };
  // grupos a partir da cópia embutida no rodapé (reserva, se o JSON falhar)
  var dadosDoMapa = function () {
    return [].map.call(mapa.querySelectorAll(":scope > div"), function (g) {
      var itens = [].map.call(g.querySelectorAll("li > a"), function (a) {
        var oculto = a.parentNode.classList.contains("btn-apoie") && a.parentNode.style.display === "none";
        return oculto ? null : [a.textContent, a.getAttribute("href")];
      }).filter(Boolean);
      return { titulo: g.querySelector("h4").textContent, cor: g.style.getPropertyValue("--cor") || "#8b95aa", itens: itens };
    });
  };
  var apoieLigado = function () {
    if (window.APOIE) return !!window.APOIE.apoie;
    var b = mapa.querySelector(".btn-apoie");
    return !!b && b.style.display !== "none";
  };
  // seção do painel correspondente a esta página (para marcar no menu)
  var ABA = [[/^\/camara-municipal\//, "camaras-ms"], [/^\/municipio\//, "pg-municipios"], [/^\/empresa\//, "pg-empresas"], [/^\/orgao\//, "pg-orgaos"],
    [/^\/vereador\/|vereadores-campo-grande/, "camara"], [/^\/deputado-estadual\/|deputados-estaduais-ms/, "deputados-estaduais"],
    [/^\/deputado-federal\//, "deputados"], [/^\/senador\/|senadores-ms/, "senadores"], [/^\/cache\/|^\/shows-pagos/, "shows"],
    [/^\/boletim\//, "pg-boletim"], [/^\/governo-ms\//, "governo-ms"], [/^\/prefeitura-campo-grande\//, "prefeitura"], [/^\/supersalarios-ms\//, "supersalarios"],
    [/^\/auditoria\//, "auditoria"], [/^\/obras-atrasadas/, "obras"], [/^\/publicidade-/, "publicidade"], [/^\/ongs-/, "entidades"],
    [/^\/emendas-parlamentares/, "emendas"], [/^\/contador-da-arrecadacao|^\/impostometro/, "arrecadacao"], [/^\/cartao-corporativo-presidente/, "presidencia"],
    [/^\/salario-ministros-stf/, "stf"], [/^\/confiabilidade\//, "confiabilidade"], [/^\/presenca-votacoes/, "votacoes"], [/metodologia\.html/, "pg-metodologia"]];
  var aba = (ABA.find(function (x) { return x[0].test(p); }) || [])[1];
  var montar = function (dados) {
    if (document.querySelector(".menu-site")) return;
    var grupos = dados.map(function (g) {
      var itens = g.itens.map(function (it) {
        var nome = it[0], h = it[1];
        if (it[2] === "apoie" && !apoieLigado()) return "";
        var atual = (aba && h.indexOf("#aba=" + aba) > -1) || (h.charAt(0) === "/" && h.length > 1 && p.indexOf(h) === 0);
        return '<a href="' + esc(h) + '"' + (atual ? ' class="atual" aria-current="page"' : "") + ">" + esc(nome) + "</a>";
      }).join("");
      return '<div class="ms-grupo" style="--cor:' + esc(g.cor || "#8b95aa") + '"><div class="ms-rot">' + esc(g.titulo) + "</div>" + itens + "</div>";
    }).join("");
  var css = ".menu-site{font:14px/1.35 Inter,system-ui,sans-serif;background:#0f1117;border-color:#232839;z-index:50}" +
    ".menu-site a{display:block;color:#c9d1e3;text-decoration:none;padding:5px 10px;border-radius:7px}.menu-site a:hover{background:#161a23;color:#fff}" +
    ".menu-site a.atual{background:#161a23;color:#fff;box-shadow:inset 3px 0 0 var(--cor)}" +
    ".menu-site .ms-rot{font-size:.7rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--cor);padding:12px 10px 4px}" +
    ".menu-site .ms-topo{display:flex;align-items:center;gap:10px;padding:14px 12px 6px}.menu-site .ms-topo img{width:130px;height:auto}" +
    ".menu-site .ms-painel{margin:6px 10px 4px;display:block;text-align:center;background:#3f6bf0;color:#fff!important;font-weight:600}" +
    "@media(min-width:1180px){.menu-site{position:fixed;top:0;left:0;bottom:0;width:240px;overflow-y:auto;border-right:1px solid #232839;padding-bottom:24px}" +
    "body{padding-left:240px}.menu-site summary{display:none}.menu-site details>div{display:block}}" +
    "@media(max-width:1179px){.menu-site{position:sticky;top:0;border-bottom:1px solid #232839}.menu-site .ms-topo{display:none}" +
    ".menu-site summary{list-style:none;cursor:pointer;padding:11px 16px;color:#f0f3fa;font-weight:600;display:flex;justify-content:space-between}" +
    ".menu-site summary::-webkit-details-marker{display:none}.menu-site summary::after{content:'▾';color:#8b95aa}.menu-site details[open] summary::after{content:'▴'}" +
    ".menu-site details>div{max-height:70vh;overflow-y:auto;padding:0 8px 12px;display:grid;grid-template-columns:1fr 1fr;gap:0 8px}.menu-site details>div .ms-painel{grid-column:1/-1;align-self:start}}";
  var st = document.createElement("style");
  st.textContent = css;
  document.head.appendChild(st);
  var m = document.createElement("aside");
  m.className = "menu-site";
  m.setAttribute("aria-label", "Seções do site");
  var largo = window.matchMedia("(min-width:1180px)").matches;
  m.innerHTML = '<details' + (largo ? " open" : "") + '><summary>☰ Todas as seções' + (aba ? "" : "") + "</summary><div>" +
    '<div class="ms-topo"><a href="/" style="padding:0"><img src="/logo.svg?v=2" alt="Cofre Aberto MS" width="130" height="39"></a></div>' +
    '<a class="ms-painel" href="/cofre-aberto-ms.html">Abrir o painel →</a>' + grupos + "</div></details>";
  document.body.insertBefore(m, document.body.firstChild);
  window.matchMedia("(min-width:1180px)").addEventListener("change", function (e) { m.querySelector("details").open = e.matches; });
  };
  var reserva = function () { montar(dadosDoMapa()); };
  if (!window.fetch) { reserva(); return; }
  var ctrl = window.AbortController ? new AbortController() : null;
  var prazo = ctrl ? setTimeout(function () { ctrl.abort(); }, 4000) : null;
  fetch("/mapa-site.json", { cache: "no-cache", signal: ctrl ? ctrl.signal : undefined })
    .then(function (r) { if (!r.ok) throw new Error("mapa-site.json " + r.status); return r.json(); })
    .then(function (d) {
      if (prazo) clearTimeout(prazo);
      var ok = d && Array.isArray(d.grupos) && d.grupos.length > 0 && d.grupos.every(function (g) {
        return g && typeof g.titulo === "string" && Array.isArray(g.itens) && g.itens.length > 0 &&
          g.itens.every(function (it) { return Array.isArray(it) && typeof it[0] === "string" && typeof it[1] === "string"; });
      });
      if (!ok) throw new Error("mapa-site.json fora do formato");
      montar(d.grupos);
    })
    .catch(function () { if (prazo) clearTimeout(prazo); reserva(); });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", menuSite); else menuSite();
