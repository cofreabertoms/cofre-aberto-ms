// Cofre Aberto MS — cada item do menu abre a seção certa (não basta o link existir). Pedido do dono em 18/12/2026,
// depois do bug do "Primeiro escalão prefeituras", que caía no topo de Prefeitos com o item errado destacado.
// Para cada item de mapa-site.json, clica no menu e confere o DESTINO:
//   - aba do painel (#aba=X): a aba X fica ativa e visível;
//   - página que o painel abre dentro de uma aba (prefeitos, vereadores, órgãos...): o quadro mostra aquela página e,
//     se o link tem âncora, a seção está na tela; o item clicado fica destacado;
//   - página solta: a janela vai para ela e, com âncora, a seção está na tela.
// Painel no computador (todos os itens) e no celular (itens com âncora e uma amostra); menu das páginas soltas
// (itens com âncora e amostra) no computador e no celular.
// Uso: node tests/menu_destino.js http://localhost:8000/
const { chromium, devices } = require("playwright");
const fs = require("fs");
const BASE = (process.argv[2] || "http://localhost:8000/").replace(/\/$/, "");
const mapa = JSON.parse(fs.readFileSync(__dirname + "/../mapa-site.json", "utf8"));
const itens = [...(mapa.topo || []), ...(mapa.grupos || []).flatMap(g => g.itens || [])].map(i => ({ nome: i[0], href: i[1] }));
const comAncora = itens.filter(i => i.href.includes("#") && !i.href.includes("#aba="));
const amostra = (lst, n) => lst.filter((_, k) => k % Math.max(1, Math.floor(lst.length / n)) === 0).slice(0, n);
const res = [], ocultos = [];
const ok = (nome, cond, det) => res.push([!!cond, nome, det || ""]);

async function abrirMenuCelular(page, painel) {
  if (painel) {
    const t = page.locator(".nav-toggle").first();
    if (await t.count() && (await t.getAttribute("aria-expanded")) !== "true") { await t.click(); await page.waitForTimeout(300); }
  } else {
    const d = page.locator(".menu-site details").first();
    if (await d.count() && !(await d.evaluate(x => x.open))) { await page.locator(".menu-site summary").click(); await page.waitForTimeout(300); }
  }
}

async function destino(page, item) {
  const u = new URL(item.href, BASE + "/");
  const aba = (u.hash.match(/^#aba=(.+)$/) || [])[1];
  return await page.evaluate(({ path, hash, aba }) => {
    const naTela = (el, win) => { if (!el) return false; const r = el.getBoundingClientRect(); return r.top > -40 && r.top < win.innerHeight; };
    const out = { url: location.pathname + location.hash };
    if (aba) {
      const t = document.getElementById("tab-" + aba);
      out.ok = !!t && t.classList.contains("active") && t.offsetHeight > 0;
      out.det = "aba " + aba + (t ? (t.classList.contains("active") ? " ativa" : " inativa") : " inexistente");
      return out;
    }
    const ifr = [...document.querySelectorAll(".tabpanel.active iframe.aba-pagina")][0];
    if (ifr && location.pathname.endsWith("cofre-aberto-ms.html")) {  // aberto dentro do painel
      let p = "", el = null;
      try { p = ifr.contentWindow.location.pathname; el = hash ? ifr.contentDocument.getElementById(decodeURIComponent(hash.slice(1))) : null; } catch (e) {}
      const r = el ? ifr.getBoundingClientRect().top + el.getBoundingClientRect().top : null;
      out.ok = p === path && (!hash || (el && r > -40 && r < innerHeight));
      out.det = "no painel: " + p + (hash ? " · âncora " + (el ? Math.round(r) + "px" : "ausente") : "");
      return out;
    }
    const el = hash ? document.getElementById(decodeURIComponent(hash.slice(1))) : null;
    const mesma = location.pathname === path || (["/", "/index.html"].includes(location.pathname) && ["/", "/index.html"].includes(path));
    out.ok = mesma && (!hash || naTela(el, window));
    out.det = location.pathname + (hash ? " · âncora " + (el ? Math.round(el.getBoundingClientRect().top) + "px" : "ausente") : "");
    return out;
  }, { path: u.pathname, hash: aba ? "" : u.hash, aba });
}

async function noPainel(b, opt, rotulo, lista) {
  const ctx = await b.newContext(opt);
  for (const it of lista) {
    const page = await ctx.newPage();
    await page.goto(BASE + "/cofre-aberto-ms.html", { waitUntil: "load" });
    await page.waitForTimeout(800);
    if (rotulo === "celular") await abrirMenuCelular(page, true);
    const alvo = page.locator(".sidebar nav button, .sidebar nav a.nav-link, .sidebar > a[href], .sidebar a[href='index.html']").filter({ hasText: new RegExp("^\\s*" + it.nome.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(\\s*🕓)?\\s*$") }).first();
    // 31/12/2026: o ícone 🕓 (data da coleta, coleta-aviso.js, pedido do dono de 30/12/2026) entra no botão da aba quando a
    // base ficou com o dado anterior — o item continua sendo o mesmo (erro nosso: o teste exigia o texto exato)
    if (!(await alvo.count())) { ok(`painel/${rotulo}: '${it.nome}' no menu`, false, "item não encontrado"); await page.close(); continue; }
    if (!(await alvo.isVisible())) { ocultos.push(`painel/${rotulo}: ${it.nome}`); await page.close(); continue; }  // oculto por desenho (ex.: Apoie)
    // 26/12/2026: no painel, "Câmara CG" continua sendo a aba interativa (#aba=camara, usada pela busca e pelos posts);
    // fora do painel o item leva ao hub. Aqui o certo é a aba abrir e ter o link para a página do item (o hub).
    const abaDoBotao = await alvo.evaluate(el => el.tagName === "BUTTON" ? (el.dataset.tab || null) : null);
    try {
      await alvo.scrollIntoViewIfNeeded({ timeout: 5000 });
      await Promise.all([page.waitForLoadState("load").catch(() => {}), alvo.click({ timeout: 8000 })]);
    } catch (e) { ok(`painel/${rotulo}: '${it.nome}' clicável`, false, e.message.split("\n")[0]); await page.close(); continue; }
    await page.waitForTimeout(it.href.includes("#") && !it.href.includes("#aba=") ? 3000 : 1200);
    if (abaDoBotao && it.href.startsWith("/") && !it.href.includes("#") && page.url().includes("cofre-aberto-ms.html")) {
      const r = await page.evaluate(({ tab, href }) => { const t = document.getElementById("tab-" + tab);
        return { ativa: !!t && t.classList.contains("active"), link: !!t && !!t.querySelector(`a[href="${href}"]`),
                 quadro: !!t && !!t.querySelector("iframe.aba-pagina") }; }, { tab: abaDoBotao, href: it.href });
      if (!r.quadro) {  // aba que abre a página num quadro (Apoie, Vereadores MS...) segue a conferência normal abaixo
        ok(`painel/${rotulo}: '${it.nome}' → aba ${abaDoBotao} com link para ${it.href}`, r.ativa && r.link,
           `aba ${r.ativa ? "ativa" : "inativa"} · link ${r.link ? "presente" : "ausente"}`);
        await page.close(); continue;
      }
    }
    const d = await destino(page, it);
    let ativo = true;
    if (page.url().includes("cofre-aberto-ms.html") && !it.href.startsWith("/cofre-aberto-ms.html#aba=") && !d.det.startsWith("/")) {
      ativo = await page.evaluate(n => [...document.querySelectorAll(".sidebar nav .active")].some(x => x.textContent.replace("🕓", "").trim() === n), it.nome);
    }
    ok(`painel/${rotulo}: '${it.nome}' → ${it.href}`, d.ok && ativo, d.det + (ativo ? "" : " · item destacado errado"));
    await page.close();
  }
  await ctx.close();
}

async function naPaginaSolta(b, opt, rotulo, lista) {
  const ctx = await b.newContext(opt);
  for (const it of lista) {
    const page = await ctx.newPage();
    await page.goto(BASE + "/governo-ms/", { waitUntil: "load" });
    await page.waitForTimeout(1200);
    if (rotulo === "celular") await abrirMenuCelular(page, false);
    const alvo = page.locator(`.menu-site a[href="${it.href}"]`).first();
    if (!(await alvo.count())) { ok(`página solta/${rotulo}: '${it.nome}' no menu`, false, "item não encontrado"); await page.close(); continue; }
    if (!(await alvo.isVisible())) { ocultos.push(`página solta/${rotulo}: ${it.nome}`); await page.close(); continue; }
    try {
      await alvo.scrollIntoViewIfNeeded({ timeout: 5000 });
      await Promise.all([page.waitForLoadState("load").catch(() => {}), alvo.click({ timeout: 8000 })]);
    } catch (e) { ok(`página solta/${rotulo}: '${it.nome}' clicável`, false, e.message.split("\n")[0]); await page.close(); continue; }
    await page.waitForTimeout(2000);
    const d = await destino(page, it);
    ok(`página solta/${rotulo}: '${it.nome}' → ${it.href}`, d.ok, d.det);
    await page.close();
  }
  await ctx.close();
}

(async () => {
  const b = await chromium.launch();
  const desk = { viewport: { width: 1366, height: 860 } }, cel = { ...devices["iPhone 13"] };
  await noPainel(b, desk, "computador", itens.filter(i => !/^https?:/.test(i.href)));
  await noPainel(b, cel, "celular", [...comAncora, ...amostra(itens.filter(i => !i.href.includes("#") || i.href.includes("#aba=")), 6)]);
  await naPaginaSolta(b, desk, "computador", [...comAncora, ...amostra(itens, 8)]);
  await naPaginaSolta(b, cel, "celular", [...comAncora, ...amostra(itens, 4)]);
  await b.close();
  const falhas = res.filter(r => !r[0]);
  if (ocultos.length) console.log(`ℹ️ itens ocultos por desenho (não clicáveis): ${[...new Set(ocultos.map(o => o.split(": ")[1]))].join(", ")}`);
  for (const [c, n, d] of res) if (!c) console.log(`❌ ${n} — ${d}`);
  console.log(`${falhas.length ? "❌" : "✅"} menu abre a seção certa: ${res.length - falhas.length}/${res.length} cliques conferidos`);
  process.exit(falhas.length ? 1 : 0);
})();
