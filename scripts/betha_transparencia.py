"""Cofre Aberto MS — leitor do Portal da Transparência Betha Cloud (transparencia.betha.cloud).

O portal é uma página que só funciona no navegador, mas busca os dados numa API pública
(api.transparencia.betha.cloud/transparencia/api), sem login: o navegador recebe um token anônimo e um cabeçalho
"App-Context" com o portal. Desde 14/12/2026 o token anônimo é pedido direto ao OAuth público da Betha
(access_mode=anonymous, mesmo fluxo da página, sem navegador) e o App-Context é montado como a página monta:
base64 de {"portal": "<hash>"}.

Regras:
- entidade confirmada pelo nome e pelo código IBGE que o próprio portal devolve (/api/portal) antes de qualquer leitura;
- o token nunca vai para o log nem para arquivo;
- modo diagnóstico (--resumo): só contagens e totais por consulta e por ano; nomes só de vereadores (agentes políticos).

Uso (diagnóstico): python3 scripts/betha_transparencia.py --resumo HASH[:IBGE] [HASH[:IBGE] ...]
"""
import base64, json, re, sys, time, urllib.parse
from collections import defaultdict
import requests

API = "https://api.transparencia.betha.cloud/transparencia/api"
PORTAL = "https://transparencia.betha.cloud/#/"
OAUTH = "https://plataforma-oauth.betha.cloud/auth/oauth2/authorize"
# cliente público da própria página do portal (window.authentication no HTML), modo anônimo
CLIENT_ID = "91a97459-f1d8-4b29-b5fa-2e51d1692623"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 CofreAbertoMS"


def _token_anonimo():
    """Token anônimo do portal público (sem login): o OAuth devolve o token no fragmento do redirecionamento."""
    params = {"response_type": "token", "client_id": CLIENT_ID,
              "redirect_uri": "https://transparencia.betha.cloud/auth-callback.html",
              "scope": "transparencia.public", "bth_ignore_origin": "true", "access_mode": "anonymous"}
    r = requests.get(OAUTH + "?" + urllib.parse.urlencode(params),
                     headers={"User-Agent": UA}, timeout=(10, 60), allow_redirects=False)
    frag = urllib.parse.parse_qs(urllib.parse.urlparse(r.headers.get("Location") or "").fragment)
    token = (frag.get("access_token") or [None])[0]
    if not token:
        raise RuntimeError(f"OAuth anônimo da Betha não devolveu token (HTTP {r.status_code})")
    return token


def cabecalhos(hash_portal):
    """Cabeçalhos que a página do portal usa na API (authorization anônimo, App-Context com o hash do portal)."""
    ctx = base64.b64encode(json.dumps({"portal": hash_portal}, separators=(",", ":")).encode()).decode()
    return {"authorization": "Bearer " + _token_anonimo(), "app-context": ctx,
            "accept": "application/json, text/plain, */*", "content-type": "application/json;charset=UTF-8",
            "referer": "https://transparencia.betha.cloud/", "user-agent": UA}


class Betha:
    def __init__(self, hash_portal):
        self.hash = hash_portal
        self.h = cabecalhos(hash_portal)
        self.s = requests.Session()

    def get(self, caminho, **params):
        for t in range(4):
            try:
                r = self.s.get(f"{API}/{caminho}", headers=self.h, params=params, timeout=(10, 90))
                if r.status_code == 401 and t < 3:  # token vencido: pega outro
                    self.h = cabecalhos(self.hash)
                    continue
                r.raise_for_status()
                return r.json() if r.text else None
            except requests.RequestException:
                if t == 3:
                    raise
                time.sleep(3 * (t + 1))

    def post(self, caminho, corpo=None, **params):
        for t in range(4):
            try:
                r = self.s.post(f"{API}/{caminho}", headers=self.h, params=params, data=json.dumps(corpo or {}), timeout=(10, 120))
                if r.status_code == 401 and t < 3:
                    self.h = cabecalhos(self.hash)
                    continue
                r.raise_for_status()
                return r.json() if r.text else None
            except requests.RequestException:
                if t == 3:
                    raise
                time.sleep(3 * (t + 1))

    def portal(self):
        return self.get("portal")

    def menu(self):
        return self.get("menu") or []

    def registros(self, consulta, lote=100, limite=200000):
        """Todos os registros de uma consulta (busca-textual paginada)."""
        return self.registros_filtro(consulta, {}, lote=lote, limite=limite)

    # 14/12/2026 (expansão do interior, piloto Dourados): o corpo do POST da busca-textual é um objeto
    # {campo: [valores]} (o mesmo que a página pública monta a partir dos filtros); faixa de datas é
    # {"campo": [{"minRange": "AAAA-MM-DD", "maxRange": "AAAA-MM-DD"}]} e competência é "AAAA-MM".
    # Conferido na API pública: anoExercicio, nomeEntidade, mascaraElemento, competencia e dataEmpenho filtram.
    def registros_filtro(self, consulta, filtro, lote=500, limite=200000, sort_by="null", sort_dir="null",
                         parar=None):
        """Registros de uma consulta com filtro, paginados. `parar(registro)` encerra a leitura (ex.: notas
        em ordem decrescente de data, parar ao sair do ano). Devolve (registros, totalHits)."""
        out, off, total = [], 0, None
        while True:
            j = self.post(f"busca-textual/{consulta}", filtro, sortBy=sort_by, sortDirection=sort_dir,
                          offset=off, limit=lote, hiperlink="false") or {}
            total = j.get("totalHits", 0) if total is None else total
            hits = j.get("hits") or []
            for h in hits:
                r = h.get("sourceAsMap") or {}
                if parar and parar(r):
                    return out, total
                out.append(r)
            off += len(hits)
            if not hits or off >= total or off >= limite:
                return out, total

    def total_filtro(self, consulta, filtro):
        """Só a contagem de registros com o filtro (1 registro lido)."""
        j = self.post(f"busca-textual/{consulta}", filtro, sortBy="null", sortDirection="null",
                      offset=0, limit=1, hiperlink="false") or {}
        return j.get("totalHits") or 0

    def valores_filtro(self, consulta, campo):
        """Valores distintos de um campo (os mesmos que a página oferece no filtro), sem ler registros."""
        out, after = [], None
        while True:
            if after is None:
                j = self.get(f"busca-textual/{consulta}/filtro/{campo}/MIN", allConfigs="true", limit=1000) or {}
            else:
                j = self.post(f"busca-textual/{consulta}/filtro/{campo}/mais",
                              {"query": None, "ignore": None, "afterKey": [after]}) or {}
            bk = j.get("buckets") or []
            out += [x.get("id") for x in bk if x.get("id") is not None]
            after = j.get("afterKey")
            if not j.get("hasNext") or not bk or not after:
                return out

    def totalizadores(self, consulta, filtro):
        """Somas/contagens que a própria consulta publica para o filtro (sem ler registro a registro)."""
        return self.post(f"busca-textual/{consulta}/totalizadores", filtro) or []


def _ano(x):
    for k in ("dataEmpenho", "dataPagamento", "data", "dataLiquidacao", "competencia", "anoExercicio"):
        v = x.get(k)
        if v:
            m = re.match(r"(\d{4})", str(v))
            if m:
                return m.group(1)
    return "?"


def _valor(x):
    for k in ("valorEmpenho", "valorPagoEmpenho", "valorPagamento", "valor", "valorLiquidadoEmpenho"):
        v = x.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return 0.0


def resumo(hash_portal, ibge_esperado=None, consultas_re=r"diári|execução detalhada|ceap|cota|despesas por credor|contratos|servidores|empenh"):
    b = Betha(hash_portal)
    p = b.portal() or {}
    print(f"\n================ {hash_portal}\n  portal: {p.get('nome')} · município {p.get('municipio')} · IBGE {p.get('codigoIbge')}")
    if ibge_esperado and str(p.get("codigoIbge")) != str(ibge_esperado):
        print(f"  ⛔ entidade NÃO confirmada: o portal é de IBGE {p.get('codigoIbge')}, esperado {ibge_esperado} — nada lido")
        return
    for g in b.menu():
        for c in g.get("consultas") or []:
            marca = "→" if re.search(consultas_re, (c.get("titulo") or "") + " " + (g.get("nome") or ""), re.I) and c.get("tipo") == "CONSULTA_PADRAO" else " "
            print(f"  {marca} [{g.get('nome')}] {c.get('id')} {c.get('titulo')} ({c.get('tipo')})")
            if marca != "→":
                continue
            try:
                regs, total = b.registros(c["id"], lote=500, limite=3000)
            except Exception as e:
                print(f"      ⚠️ leitura: {str(e)[:120]}")
                continue
            por_ano = defaultdict(lambda: [0, 0.0])
            for x in regs:
                a = por_ano[_ano(x)]
                a[0] += 1
                a[1] += _valor(x)
            campos = sorted({k for x in regs[:50] for k in x})
            print(f"      registros: {total} (lidos {len(regs)}, os mais recentes) · por ano: " +
                  ", ".join(f"{a}: {n} / R$ {v:,.2f}" for a, (n, v) in sorted(por_ano.items())))
            print(f"      campos: {', '.join(campos)[:600]}")


# 11/12/2026: só o CARGO exato de prefeito ou vice (nunca "Gabinete do Prefeito" no organograma, que é de servidor)
PREF_RE = re.compile(r"^\s*(VICE.?)?PREFEIT[OA]( MUNICIPAL)?\s*$", re.I)


def prefeito(hash_portal, ibge_esperado=None, limite=60000):
    """Só agentes políticos: os registros de PREFEITO e VICE-PREFEITO da consulta de remunerações (nunca servidor).
    Mostra só os campos de valor, cargo e competência desses registros (CPF e matrícula nunca)."""
    b = Betha(hash_portal)
    p = b.portal() or {}
    print(f"\n================ {hash_portal}\n  portal: {p.get('nome')} · município {p.get('municipio')} · IBGE {p.get('codigoIbge')}")
    if ibge_esperado and str(p.get("codigoIbge")) != str(ibge_esperado):
        print(f"  ⛔ entidade NÃO confirmada (IBGE {p.get('codigoIbge')}, esperado {ibge_esperado}) — nada lido")
        return
    alvo = [(g.get("nome"), c) for g in b.menu() for c in g.get("consultas") or []
            if c.get("tipo") == "CONSULTA_PADRAO" and re.search(r"remunera|subs[ií]dio|agentes? pol", (c.get("titulo") or "") + " " + (g.get("nome") or ""), re.I)]
    for grupo, c in alvo:
        print(f"  → [{grupo}] {c['id']} {c['titulo']}")
        off, total, achados, campos = 0, None, [], set()
        while True:
            j = b.post(f"busca-textual/{c['id']}", {}, sortBy="null", sortDirection="null", offset=off, limit=500, hiperlink="false") or {}
            total = j.get("totalHits", 0) if total is None else total
            hits = [h.get("sourceAsMap") or {} for h in j.get("hits") or []]
            for x in hits:
                campos.update(x)
                if any(isinstance(x.get(k), str) and PREF_RE.search(x[k]) for k in ("cargoAtual", "cargo", "classificacaoCargoAtual")):
                    achados.append(x)
            off += len(hits)
            if not hits or off >= total or off >= limite:
                break
        print(f"      registros: {total} (lidos {off}) · campos: {', '.join(sorted(campos))[:700]}")
        # sem nome (nem do prefeito: o nome vem do TSE), sem CPF, matrícula ou lotação
        seguros = lambda x: {k: v for k, v in x.items() if not re.search(r"nome|cpf|matr|documento|pis|rg\b|endere|organograma", k, re.I)}
        for x in achados[:24]:
            print("      PREF " + json.dumps(seguros(x), ensure_ascii=False)[:700])


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--prefeito":
        for a in args[1:]:
            h, _, ib = a.partition(":")
            try:
                prefeito(h, ib or None)
            except Exception as e:
                print(f"\n================ {h}\n  ⚠️ erro: {str(e)[:200]}")
        sys.exit(0)
    if args and args[0] == "--resumo":
        for a in args[1:]:
            h, _, ib = a.partition(":")
            try:
                resumo(h, ib or None)
            except Exception as e:
                print(f"\n================ {h}\n  ⚠️ erro: {str(e)[:200]}")
