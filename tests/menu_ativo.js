/* Item ativo do menu lateral: exatamente um por página (bug 15/12/2026 —
   no Contador da arrecadação, "Arrecadação" e "Contador da arrecadação"
   ficavam azuis ao mesmo tempo). Roda o embutido.js de verdade, com stubs
   mínimos de DOM, para páginas de cada tipo e lista os itens ativos. */
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const ROOT = path.join(__dirname, "..");
const js = fs.readFileSync(path.join(ROOT, "embutido.js"), "utf8");
const mapa = JSON.parse(fs.readFileSync(path.join(ROOT, "mapa-site.json"), "utf8"));

const amostras = [
  ["/contador-da-arrecadacao-ms/", "Contador da arrecadação"],
  ["/governo-ms/", "Governo MS completo"],
  ["/fiscalizacao-do-interior-ms/", "Fiscalização do interior"],
  ["/todas-as-notas-da-cota-ms/", "Todas as notas MS"],
  ["/agencias-e-estatais/", "Agências e estatais"],
  ["/cartao-corporativo-presidente/", "Cartão do presidente"],
  ["/salario-ministros-stf/", "STF"],
  ["/camara-municipal/dourados/", "Câmaras MS"],
  ["/vereador/exemplo/", "Câmara CG"],
  ["/empresa/123/", "Empresas"],
  ["/supersalarios-ms/", "Supersalários"],
  ["/pente-fino/", "Sinais de alerta"],
  ["/pente-fino/caso/exemplo/", "Sinais de alerta"],
  ["/pente-fino/como-funciona/", "Sinais de alerta"],
  ["/deputado-estadual/exemplo/", "Dep. Estaduais MS"],
  ["/apoie/", "Apoie"],
  ["/", null], // capa: menu lateral não aparece
];

let ultimoHtml = "";
async function htmlEm(pagina) { await ativosEm(pagina); return ultimoHtml; }
async function ativosEm(pagina) {
  let aside = null;
  const mapaStub = { querySelectorAll: () => [], querySelector: () => null };
  const document = {
    readyState: "complete",
    documentElement: { classList: { add() {} } },
    head: { appendChild() {} },
    body: { firstChild: null, insertBefore(el) { aside = el; } },
    querySelector(sel) {
      if (sel === "nav.mapa-site") return mapaStub;
      if (sel === ".menu-site") return aside;
      return null;
    },
    createElement() {
      return { style: {}, className: "", innerHTML: "", textContent: "",
               setAttribute() {}, querySelector: () => ({}) };
    },
    addEventListener() {},
  };
  const window = { APOIE: { apoie: true }, matchMedia: () => ({ matches: true, addEventListener() {} }),
                   fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve(mapa) }) };
  window.top = window; window.self = window;
  const ctx = vm.createContext({
    window, document, location: { pathname: pagina, href: "https://cofreabertoms.com.br" + pagina },
    fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve(mapa) }),
    AbortController, setTimeout, clearTimeout, URL, console,
  });
  vm.runInContext(js, ctx);
  await new Promise((r) => setTimeout(r, 20));
  if (!aside) return [];
  ultimoHtml = aside.innerHTML;
  return [...aside.innerHTML.matchAll(/<a href="[^"]*"[^>]*class="[^"]*\batual\b[^"]*"[^>]*>(?:<svg[\s\S]*?<\/svg>)?([^<]*)<\/a>/g)].map((m) => m[1]);
}

(async () => {
  let erros = 0;
  for (const [pagina, esperado] of amostras) {
    const ativos = await ativosEm(pagina);
    const ok = esperado === null ? ativos.length === 0
                                 : ativos.length === 1 && ativos[0] === esperado;
    console.log((ok ? "  ✅ " : "  ❌ ") + pagina + " → ativos: " + JSON.stringify(ativos) +
                (esperado ? " (esperado: " + esperado + ")" : " (sem menu)"));
    if (!ok) erros++;
  }
  // estrutura idêntica à do painel: Home, Apoie, Panorama, título e ícones
  const html = await htmlEm("/contador-da-arrecadacao-ms/");
  const estrutura = [
    [">Home</a>", "Home no topo"], [">Apoie</a>", "Apoie no topo"],
    [">Panorama</a>", "Panorama no topo"],
    ["Mato Grosso do Sul", "título Mato Grosso do Sul"],
    ["ms-apoie", "caixa dourada do Apoie"],
  ];
  for (const [trecho, rotulo] of estrutura) {
    const ok = html.includes(trecho);
    console.log((ok ? "  ✅ " : "  ❌ ") + rotulo);
    if (!ok) erros++;
  }
  const links = [...html.matchAll(/<a href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g)]
    .filter((m) => !m[2].includes("<img"));
  const semIcone = links.filter((m) => !m[2].includes('class="ico"'));
  console.log((semIcone.length === 0 ? "  ✅ " : "  ❌ ") +
    links.length + " itens do menu, todos com ícone" +
    (semIcone.length ? " (sem ícone: " + semIcone.map((m) => m[1]).join(", ") + ")" : ""));
  if (semIcone.length) erros++;
  if (html.includes("Abrir o painel")) { console.log("  ❌ botão antigo 'Abrir o painel' ainda no menu"); erros++; }
  process.exit(erros ? 1 : 0);
})();
