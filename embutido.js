/* Cofre Aberto MS — tabela larga não pode comer coluna (16/12/2026): nas páginas já publicadas o CSS
   embutido punha white-space:nowrap na célula numérica inteira, e o detalhe longo (lista de contratos
   do caminho do dinheiro) empurrava Empenhado/Liquidado/Pago para fora da tela. A correção entra aqui
   para valer em toda página que carrega este script, solta ou dentro do painel; o CSS base dos
   geradores (scripts/gerar_paginas_parlamentares.py) traz a mesma regra para as páginas novas. */
(function () {
  var st = document.createElement("style");
  st.textContent = ".tabela-wrap,.tw{overflow-x:auto;max-width:100%}" +
    ".tabela-wrap td,.tw td{overflow-wrap:break-word}" +
    ".tabela-wrap td small,.tw td small{white-space:normal;overflow-wrap:anywhere}" +
    ".tabela-wrap th,.tw th{white-space:normal}";
  (document.head || document.documentElement).appendChild(st);
})();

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
    [/^\/obras-atrasadas/, "obras"], [/^\/publicidade-/, "publicidade"], [/^\/ongs-/, "entidades"],
    [/^\/emendas-parlamentares/, "emendas"], [/^\/contador-da-arrecadacao|^\/impostometro/, "arrecadacao"], [/^\/cartao-corporativo-presidente/, "presidencia"],
    [/^\/salario-ministros-stf/, "stf"], [/^\/confiabilidade\//, "confiabilidade"], [/^\/presenca-votacoes/, "votacoes"], [/metodologia\.html/, "pg-metodologia"]];
  var aba = (ABA.find(function (x) { return x[0].test(p); }) || [])[1];
  // 26/12/2026: vereador, servidor e o hub da Câmara de CG marcam o item "Câmara CG" (/camara-municipal/campo-grande/)
  var CASA = [[/^\/vereador\/|^\/servidor\/|^\/servidores\/|vereadores-campo-grande/, "/camara-municipal/campo-grande/"]];
  var casa = (CASA.find(function (x) { return x[0].test(p); }) || [])[1];
  // Menu idêntico ao do painel (15/12/2026): Home, Apoie (coração, caixa
  // dourada), Panorama, título "Mato Grosso do Sul", grupos coloridos e ícone
  // ao lado de cada item; ativo com ícone dourado e barra lateral da cor do
  // grupo. Os ícones vêm do mapa-site.json; na reserva (rodapé) os itens vão
  // sem ícone próprio e usam o genérico, mas o topo mantém as figuras.
  var ICO = function (desenho) {
    return '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      (desenho || '<circle cx="12" cy="12" r="3"/>') + "</svg>";
  };
  var TOPO_RESERVA = [
    ["Home", "/", '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>'],
    ["Apoie", "/apoie/", '<path fill="#e11d2e" stroke="none" d="M12 21.6 10.3 20C4.2 14.5 0 10.7 0 6.1 0 2.7 2.7 0 6.1 0c1.9 0 3.8.9 5 2.3C12.1.9 14 0 15.9 0 19.3 0 22 2.7 22 6.1c0 4.6-4.2 8.4-10.3 13.9z" transform="translate(1 0)"/>', "apoie"],
    ["Panorama", "/cofre-aberto-ms.html#aba=panorama", '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>']];
  var FORA_DA_LATERAL = { "Início": 1, "Painel": 1, "Imprensa": 1, "Termos de uso": 1, "Privacidade e LGPD": 1, "Apoie": 1 };
  var montar = function (dados) {
    if (document.querySelector(".menu-site")) return;
    if (Array.isArray(dados)) dados = { topo: TOPO_RESERVA, grupos: dados };
    var topo = dados.topo || TOPO_RESERVA;
    var gruposDados = dados.grupos.map(function (g) {
      return { titulo: g.titulo, cor: g.cor,
               itens: g.itens.filter(function (it) { return !FORA_DA_LATERAL[it[0]]; }) };
    }).filter(function (g) { return g.itens.length; });
    // Exatamente UM item ativo por página (bug 15/12/2026: no Contador da
    // arrecadação, "Arrecadação" casava pela aba do painel e "Contador da
    // arrecadação" pela URL — os dois ficavam azuis). Prioridade: URL exata
    // desta página; depois o prefixo mais longo (subpágina temática); depois
    // a aba do painel correspondente. Nunca dois.
    var pNorm = p.replace(/index\.html$/, "");
    var todos = topo.concat([].concat.apply([], gruposDados.map(function (g) { return g.itens; })));
    var exato = -1, porAba = -1, porPrefixo = -1, melhorPrefixo = -1, porCasa = -1;
    var temAba = function (h) { var k = h.indexOf("#aba=" + aba); return k > -1 && /^(&|$)/.test(h.slice(k + 5 + aba.length)); };
    todos.forEach(function (it, i) {
      var h = it[1];
      if (h === pNorm || h === pNorm + "/") exato = i;
      else if (casa && h === casa) porCasa = i;
      else if (aba && temAba(h)) { if (porAba < 0) porAba = i; }
      else if (h.charAt(0) === "/" && h.length > 1 && h.charAt(h.length - 1) === "/" &&
          pNorm.indexOf(h) === 0 && h.length > melhorPrefixo) { melhorPrefixo = h.length; porPrefixo = i; }
    });
    var escolhido = exato >= 0 ? exato : (porCasa >= 0 ? porCasa : (porPrefixo >= 0 ? porPrefixo : porAba));
    var indice = 0;
    var itemHtml = function (it, cor) {
      var atual = indice++ === escolhido;
      if (it[3] === "apoie" && !apoieLigado()) return "";
      var cls = (it[3] === "apoie" ? "ms-apoie" : "") + (atual ? " atual" : "");
      return '<a href="' + esc(it[1]) + '"' + (cor ? ' style="--cor:' + esc(cor) + '"' : "") +
        (cls ? ' class="' + cls.trim() + '"' : "") + (atual ? ' aria-current="page"' : "") + ">" +
        ICO(it[2]) + esc(it[0]) + "</a>";
    };
    var topoHtml = topo.map(function (it) { return itemHtml(it, null); }).join("");
    var grupos = gruposDados.map(function (g, gi) {
      var rotulo = gi === 0 ? '<div class="ms-ms">Mato Grosso do Sul</div>' : "";
      var classeRot = gi < 5 ? "ms-sub" : "ms-grupo-rot";
      return rotulo + '<div class="ms-grupo" style="--cor:' + esc(g.cor || "#8b95aa") + '">' +
        '<div class="' + classeRot + '">' + esc(g.titulo) + "</div>" +
        g.itens.map(function (it) { return itemHtml(it, g.cor); }).join("") + "</div>";
    }).join("");
    var css = ".menu-site{font:14px/1.6 Inter,system-ui,sans-serif;background:#0f1117;border-color:#232839;z-index:50}" +
      ".menu-site a{display:flex;align-items:center;gap:9px;color:#8b95aa;text-decoration:none;font-size:.875rem;font-weight:500;padding:8px 10px;border-radius:8px;transition:all .15s}" +
      ".menu-site a:hover{background:color-mix(in srgb,var(--cor,#8b95aa) 10%,transparent);color:#f0f3fa}" +
      ".menu-site a.atual{background:color-mix(in srgb,var(--cor,#f5c842) 18%,transparent);color:#f0f3fa;font-weight:600;box-shadow:inset 3px 0 0 var(--cor,#f5c842)}" +
      ".menu-site .ico{width:16px;height:16px;flex-shrink:0;color:#6b7387;transition:color .15s}" +
      ".menu-site a:hover .ico{color:#8b95aa}.menu-site a.atual .ico{color:#f5c842}" +
      ".menu-site a.ms-apoie{color:#f5c842;font-size:.83rem;font-weight:600;padding:7px 10px;border:1px solid #f5c84299;margin-bottom:4px;white-space:nowrap}" +
      ".menu-site a.ms-apoie .ico{width:14px;height:13px}" +
      ".menu-site .ms-ms{font-size:.76rem;text-transform:uppercase;letter-spacing:.06em;color:#6b7387;font-weight:700;padding:16px 10px 4px 12px}" +
      ".menu-site .ms-sub{font-size:.76rem;font-weight:700;padding:12px 10px 3px 12px;letter-spacing:.06em;text-transform:uppercase;color:var(--cor)}" +
      ".menu-site .ms-grupo-rot{font-size:.76rem;text-transform:uppercase;letter-spacing:.06em;font-weight:700;padding:16px 10px 4px 12px;color:var(--cor)}" +
      ".menu-site .ms-topo{padding:0 0 8px}.menu-site .ms-topo img{width:100%;max-width:180px;height:auto;display:block}" +
      "@media(min-width:1180px){.menu-site{position:fixed;top:0;left:0;bottom:0;width:232px;overflow-y:auto;border-right:1px solid #232839;padding:24px 14px}" +
      "body{padding-left:232px}.menu-site summary{display:none}.menu-site details>div{display:block}}" +
      "@media(max-width:1179px){.menu-site{position:sticky;top:0;border-bottom:1px solid #232839}.menu-site .ms-topo{display:none}" +
      ".menu-site summary{list-style:none;cursor:pointer;padding:11px 16px;color:#f0f3fa;font-weight:600;display:flex;justify-content:space-between}" +
      ".menu-site summary::-webkit-details-marker{display:none}.menu-site summary::after{content:'▾';color:#8b95aa}.menu-site details[open] summary::after{content:'▴'}" +
      ".menu-site details>div{max-height:70vh;overflow-y:auto;padding:0 8px 12px}}";
    var st = document.createElement("style");
    st.textContent = css;
    document.head.appendChild(st);
    var m = document.createElement("aside");
    m.className = "menu-site";
    m.setAttribute("aria-label", "Seções do site");
    var largo = window.matchMedia("(min-width:1180px)").matches;
    m.innerHTML = '<details' + (largo ? " open" : "") + '><summary>☰ Todas as seções</summary><div>' +
      '<div class="ms-topo"><a href="/" style="padding:0"><img src="/logo.svg?v=2" alt="Cofre Aberto MS" width="400" height="120"></a></div>' +
      topoHtml + grupos + "</div></details>";
    document.body.insertBefore(m, document.body.firstChild);
    window.matchMedia("(min-width:1180px)").addEventListener("change", function (e) { m.querySelector("details").open = e.matches; });
    // 28/12/2026 (pedido do dono): item que aponta para esta página COM âncora (ex.: "Atividade vereadores CG" →
    // /camara-municipal/campo-grande/#vereadores) fica ativo quando o endereço tem essa âncora — inclusive ao clicar
    // no menu, que só troca o "#" sem recarregar. Sem âncora correspondente, volta ao item escolhido pelo caminho.
    var linksMenu = [].slice.call(m.querySelectorAll("a[href]"));
    var padrao = m.querySelector("a.atual");
    var marcar = function (el) {
      linksMenu.forEach(function (a) { a.classList.remove("atual"); a.removeAttribute("aria-current"); });
      if (el) { el.classList.add("atual"); el.setAttribute("aria-current", "page"); }
    };
    var porHash = function () {
      var h = location.hash, alvo = null;
      if (h) linksMenu.forEach(function (a) { var x = a.getAttribute("href"); if (x === pNorm + h || x === pNorm + "/" + h) alvo = a; });
      marcar(alvo || padrao);
    };
    porHash();
    window.addEventListener("hashchange", porHash);
  };
  var reserva = function () { montar(dadosDoMapa()); };
  if (!window.fetch) { reserva(); return; }
  var ctrl = window.AbortController ? new AbortController() : null;
  var prazo = ctrl ? setTimeout(function () { ctrl.abort(); }, 4000) : null;
  fetch("/mapa-site.json", { cache: "no-cache", signal: ctrl ? ctrl.signal : undefined })
    .then(function (r) { if (!r.ok) throw new Error("mapa-site.json " + r.status); return r.json(); })
    .then(function (d) {
      if (prazo) clearTimeout(prazo);
      var itemOk = function (it) { return Array.isArray(it) && typeof it[0] === "string" && typeof it[1] === "string"; };
      var ok = d && Array.isArray(d.topo) && d.topo.length === 3 && d.topo.every(itemOk) &&
        Array.isArray(d.grupos) && d.grupos.length > 0 && d.grupos.every(function (g) {
          return g && typeof g.titulo === "string" && Array.isArray(g.itens) && g.itens.length > 0 && g.itens.every(itemOk);
        });
      if (!ok) throw new Error("mapa-site.json fora do formato");
      montar(d);
    })
    .catch(function () { if (prazo) clearTimeout(prazo); reserva(); });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", menuSite); else menuSite();
/* links externos em nova aba (23/12/2026): também os montados por JavaScript; internos ficam na mesma aba */
(function () {
  if (typeof window === "undefined" || window.__extLinks || typeof document.getElementById !== "function" || typeof MutationObserver === "undefined") return;
  window.__extLinks = 1;
  var DOM = "cofreabertoms.com.br";
  if (!document.getElementById("ext-css")) {
    var st = document.createElement("style"); st.id = "ext-css";
    st.textContent = 'a.ext::after{content:"\\2197";display:inline-block;margin-left:.15em;font-size:.78em;line-height:1;opacity:.7;text-decoration:none}';
    (document.head || document.documentElement).appendChild(st);
  }
  function marcar(raiz) {
    if (!raiz || !raiz.querySelectorAll) return;
    var lista = raiz.tagName === "A" ? [raiz] : raiz.querySelectorAll("a[href]");
    for (var i = 0; i < lista.length; i++) {
      var a = lista[i], h = a.getAttribute("href") || "";
      if (!/^https?:\/\//i.test(h)) continue;
      var host; try { host = new URL(h).hostname; } catch (e) { continue; }
      if (host === location.hostname || host === DOM || host.slice(-DOM.length - 1) === "." + DOM) continue;
      if (a.target !== "_blank") a.target = "_blank";
      var rel = (a.getAttribute("rel") || "").split(/\s+/).filter(Boolean);
      if (rel.indexOf("noopener") < 0) rel.push("noopener");
      if (rel.indexOf("noreferrer") < 0) rel.push("noreferrer");
      a.setAttribute("rel", rel.join(" "));
      if (!a.classList.contains("ext") && a.textContent.trim() && a.textContent.indexOf("\u2197") < 0 && !a.querySelector("img,svg")) a.classList.add("ext");
    }
  }
  function iniciar() {
    marcar(document.body);
    new MutationObserver(function (ms) {
      for (var i = 0; i < ms.length; i++) for (var j = 0; j < ms[i].addedNodes.length; j++) {
        var n = ms[i].addedNodes[j]; if (n.nodeType === 1) marcar(n);
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})();
/* acessibilidade 24/12/2026: atalho para o conteúdo + marco principal */
(function(){if(window.__a11y)return;window.__a11y=1;function ini(){
 var alvo=document.querySelector("main,article")||document.querySelector("h1");
 if(!alvo)return; if(!alvo.id)alvo.id="conteudo"; alvo.setAttribute("tabindex","-1");
 if(alvo.tagName!=="MAIN"&&!document.querySelector("main"))alvo.setAttribute("role","main");
 var a=document.createElement("a");a.href="#"+alvo.id;a.textContent="Pular para o conteúdo";
 a.style.cssText="position:absolute;left:-9999px;top:0;background:#F4C841;color:#111;padding:10px 16px;z-index:9999;font-weight:700";
 a.addEventListener("focus",function(){a.style.left="8px";a.style.top="8px";});
 a.addEventListener("blur",function(){a.style.left="-9999px";});
 document.body.insertBefore(a,document.body.firstChild);}
 if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",ini);else ini();})();
