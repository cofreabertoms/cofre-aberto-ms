// Cofre Aberto MS — confere se os números mostrados no painel são os mesmos dos arquivos de dados.
// Recalcula cada número a partir do JSON (independente do código do painel) e compara com o texto na tela.
// Uso: node tests/tela_x_dados.js http://localhost:8000/
const { chromium } = require("playwright");
const fs = require("fs");
const BASE = process.argv[2] || "http://localhost:8000/";
const J = f => JSON.parse(fs.readFileSync(__dirname + "/../dados/" + f, "utf8"));
const num = t => { // "R$ 21,2 bi" / "R$ 1.234,56" / "2.450" → número (ou intervalo para compactos)
  t = (t || "").replace(/\s+/g, " ").trim();
  const m = t.match(/(-?[\d.]+(?:,\d+)?)\s*(milhões|milhão|mil|mi|bilhões|bilhão|bi)?/i);
  if (!m) return null;
  let v = parseFloat(m[1].replace(/\./g, "").replace(",", "."));
  const u = (m[2] || "").toLowerCase();
  const mult = u.startsWith("bi") ? 1e9 : u.startsWith("mi") && u !== "mil" ? 1e6 : u === "mil" ? 1e3 : 1;
  const casas = (m[1].split(",")[1] || "").length;
  return { v: v * mult, tol: mult > 1 ? 0.5 * Math.pow(10, -casas) * mult + 1 : 0.011 };
};
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const erros = [], oks = [];
  p.on("pageerror", e => erros.push("JS: " + e.message));
  const confere = async (aba, sel, esperado, rotulo) => {
    await p.goto(BASE + "cofre-aberto-ms.html#aba=" + aba);
    // espera o número de verdade: algumas abas mostram "R$ 0,00" por um instante, antes de o arquivo de dados carregar
    // (corrigido em 03/12/2026: o teste lia esse zero provisório na aba Prefeitura CG)
    await p.waitForFunction(([s, zero]) => { const e = document.querySelector(s); return e && (zero ? /\d/ : /[1-9]/).test(e.textContent); },
                            [sel, esperado === 0], { timeout: 20000 }).catch(() => {});
    const t = await p.$eval(sel, e => e.textContent).catch(() => null);
    const n = num(t);
    if (!n) { erros.push(`${rotulo}: tela sem número ("${t}")`); return; }
    if (Math.abs(n.v - esperado) <= n.tol) oks.push(`${rotulo}: "${t.trim()}" ✓`);
    else erros.push(`${rotulo}: tela "${t.trim()}" (${n.v.toLocaleString("pt-BR")}) x dados ${esperado.toLocaleString("pt-BR")}`);
  };
  const soma = a => a.reduce((s, x) => s + (x || 0), 0);
  const fed = J("deputados_federais_ms.json").deputados;
  await confere("deputados", "#dep-total", soma(fed.map(d => d.cotaGastaAno)), "Dep. federais MS: total CEAP");
  const gov = J("governo_ms.json");
  await confere("governo-ms", "#gov-total", soma(gov.orgaos.map(o => o.pago)), "Governo MS: pago (soma dos órgãos)");
  const pf = J("prefeitura.json");
  await confere("prefeitura", "#pref-total", soma(pf.despesas.map(r => r.valor)), "Prefeitura CG: pago (soma das despesas)");
  const sh = J("shows.json");
  await confere("shows", "#sh-total", soma(sh.shows.map(x => x.valor)), "Shows: total (soma dos shows)");
  await confere("shows", "#sh-n", sh.shows.length, "Shows: quantidade");
  const al = J("alugueis.json");
  await confere("alugueis", "#al-total", soma(al.pncp.lista.map(c => c.valor)), "Aluguéis: contratos PNCP");
  await confere("alugueis", "#al-pref", soma(al.prefeitura.lista.map(a => a.valor)), "Aluguéis: Prefeitura CG");
  const em = J("emendas_municipios.json");
  await confere("emendas", "#em-pagamentos", em.pagamentos, "Emendas: pagamentos");
  const ss = J("supersalarios.json");
  await confere("supersalarios", "#ss-liquido", ss.liquidoAcimaTeto, "Supersalários: líquido acima do teto");
  await confere("supersalarios", "#ss-bruto", ss.acimaTeto, "Supersalários: bruto acima do teto");
  await confere("supersalarios", "#ss-pessoas", ss.totalPessoas, "Supersalários: contracheques analisados");
  const ob = J("obras.json");
  await confere("obras", "#ob-n", ob.comProblema.obras, "Obras: com sinal");
  const cm = J("camara_municipal.json");
  await confere("camara", "#tab-camara .hero-number", soma(cm.vereadores.map(v => (v.gabinete || {}).gastoPessoalMensal)), "Câmara CG: pessoal dos gabinetes no mês (soma dos 29)");
  // ── Dep. estaduais: total e composição (04/12/2026: 24 cadeiras + suplente em exercício, pelo status de cada um) ──
  const de = J("deputados_estaduais_ms.json").vereadores;
  const deSup = de.filter(d => /suplente em exerc/i.test(d.status || "")).length;
  await confere("deputados-estaduais", "#depest-qtd", de.length, "Dep. estaduais: total");
  await confere("deputados-estaduais", "#depest-label-qtd", de.length, "Dep. estaduais: total no cabeçalho");
  {
    const t = await p.$eval("#depest-qtd", e => e.textContent + e.parentElement.querySelector("#depest-composicao").textContent).catch(() => "");
    const esp = deSup ? `${de.length} (${de.length - deSup} cadeiras + ${deSup} suplente${deSup > 1 ? "s" : ""} em exercício)` : String(de.length);
    (t.trim() === esp ? oks : erros).push(`Dep. estaduais: composição "${t.trim()}"` + (t.trim() === esp ? " ✓" : ` x dados "${esp}"`));
    const sem = de.filter(d => !d.partido || /^[—-]$/.test(d.partido)).map(d => d.nome);
    (sem.length ? erros : oks).push(`Dep. estaduais: partido preenchido ou "não informado pela fonte"` + (sem.length ? ` — sem partido: ${sem.join(", ")}` : " ✓"));
  }
  // ── Capa (index.html): cada número recalculado dos dados ──
  {
    await p.goto(BASE + "index.html");
    const cardVal = rot => p.$$eval(".stat-item", (els, r) => {
      const c = els.find(e => (e.querySelector(".stat-label") || {}).textContent === r);
      return c ? { val: c.querySelector(".stat-val").textContent, sub: (c.querySelector(".stat-sub") || {}).textContent || "", hidden: c.hidden } : null;
    }, rot);
    const capa = async (rot, esperado, sub) => {
      const c = await cardVal(rot);
      if (!c) { erros.push(`Capa: card "${rot}" não encontrado`); return null; }
      const n = num(c.val);
      if (n && Math.abs(n.v - esperado) <= n.tol) oks.push(`Capa: ${rot} "${c.val}" ✓`);
      else erros.push(`Capa: ${rot} tela "${c.val}" x dados ${esperado}`);
      if (sub !== undefined) (c.sub.trim() === sub ? oks : erros).push(`Capa: ${rot} — "${c.sub.trim()}"` + (c.sub.trim() === sub ? " ✓" : ` x dados "${sub}"`));
      return c;
    };
    const cg = J("camara_municipal.json").vereadores, fed = J("deputados_federais_ms.json").deputados, sen = J("senadores_ms.json").senadores;
    const todos = [...cg, ...de, ...fed, ...sen];
    const sup = todos.filter(x => /suplente em exerc/i.test(x.status || "")).length;
    await capa("Parlamentares com notas fiscais", todos.length,
               sup ? `${todos.length - sup} cadeiras + ${sup} suplente${sup > 1 ? "s" : ""} em exercício` : `${todos.length} cadeiras`);
    const dir = __dirname + "/../dados/camaras/";
    const cams = (fs.existsSync(dir) ? fs.readdirSync(dir).filter(f => f.endsWith(".json")) : []).map(f => JSON.parse(fs.readFileSync(dir + f, "utf8")))
      .filter(c => (c.vereadores || []).length || ((c.despesasInstitucionais || {}).totalGeral));
    const nVer = cams.reduce((s, c) => s + (c.vereadores || []).filter(v => !v.exVereador).length, 0);
    await capa("Vereadores de câmaras do interior", nVer, `em ${cams.length} câmara${cams.length !== 1 ? "s" : ""} com dados publicados`);
    const pdir = __dirname + "/../dados/prefeituras/";
    const nPref = (fs.existsSync(pdir) ? fs.readdirSync(pdir).filter(f => f.endsWith(".json")) : [])
      .filter(f => JSON.parse(fs.readFileSync(pdir + f, "utf8")).cidade).length;
    const cp = await cardVal("Prefeituras do interior acompanhadas");
    if (!cp) erros.push(`Capa: card "Prefeituras do interior acompanhadas" não encontrado`);
    else if (!nPref) (cp.hidden ? oks : erros).push(`Capa: prefeituras sem dados → card escondido` + (cp.hidden ? " ✓" : " (está à vista com 0)"));
    else await capa("Prefeituras do interior acompanhadas", nPref);
  }
  console.log(`✅ ${oks.length} números iguais · ❌ ${erros.length} diferentes`);
  oks.forEach(x => console.log("  ✓", x)); erros.forEach(x => console.log("  ❌", x));
  await b.close();
  process.exit(erros.length ? 1 : 0);
})();
