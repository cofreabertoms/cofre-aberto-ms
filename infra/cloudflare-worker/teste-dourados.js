// Cofre Aberto MS — Worker de TESTE (sem custo, plano gratuito): a prefeitura de Dourados responde a partir da Cloudflare?
//
// O portal da Prefeitura de Dourados não aceita conexão dos servidores do GitHub (EUA): a conexão expira. Este Worker
// tenta abrir só os endereços fixos abaixo (não é um proxy aberto: não aceita endereço vindo de fora) e devolve, em JSON,
// o status, o tempo, o tamanho, o começo da página e o ponto da Cloudflare (colo) de onde saiu a consulta.
//
// Como usar: criar um Worker novo (ex.: "teste-dourados") no painel da Cloudflare, colar este arquivo e publicar.
// Abrir https://teste-dourados.<sua-conta>.workers.dev/ no navegador (sai de um ponto no Brasil, como GRU) e mandar o
// resultado. O teste também é chamado do GitHub (sai de um ponto nos EUA), para comparar. Não usa segredo nenhum.

const ALVOS = [
  "https://www.dourados.ms.gov.br/",
  "http://www.dourados.ms.gov.br/",
  "https://dourados.ms.gov.br/",
  "https://www.dourados.ms.gov.br/index.php/transparencia/",
  "https://www.dourados.ms.gov.br/index.php/portal-da-transparencia/",
];

async function testar(url) {
  const t0 = Date.now();
  try {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 25000);
    const r = await fetch(url, { signal: ctl.signal, redirect: "follow",
      headers: { "User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)" } });
    clearTimeout(timer);
    const txt = await r.text();
    const links = [...txt.matchAll(/href=["']([^"']*(transpar|despes|folha|diari|contrat|licita|empenh)[^"']*)["']/gi)]
      .map(m => m[1]).filter((v, i, a) => a.indexOf(v) === i).slice(0, 40);
    return { url, status: r.status, urlFinal: r.url, ms: Date.now() - t0, bytes: txt.length,
             titulo: (txt.match(/<title[^>]*>([^<]*)<\/title>/i) || [])[1] || null, links };
  } catch (e) {
    return { url, erro: String(e && e.name || e), ms: Date.now() - t0 };
  }
}

export default {
  async fetch(request) {
    const resultados = [];
    for (const u of ALVOS) resultados.push(await testar(u));
    return new Response(JSON.stringify({ colo: request.cf && request.cf.colo, pais: request.cf && request.cf.country,
                                         quando: new Date().toISOString(), resultados }, null, 1),
                        { headers: { "content-type": "application/json; charset=utf-8" } });
  },
};
