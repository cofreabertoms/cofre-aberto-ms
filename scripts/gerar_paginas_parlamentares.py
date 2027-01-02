#!/usr/bin/env python3
"""
Cofre Aberto MS — uma página por parlamentar (roda ao fim da coleta diária)

Gera HTML estático (indexável pelo Google, com prévia no WhatsApp) em:

  /vereador/<nome>/            29 vereadores de Campo Grande
  /deputado-estadual/<nome>/   deputados estaduais de MS (ALEMS)
  /deputado-federal/<nome>/    deputados federais de MS (desde 26/11/2026 só MS — os endereços antigos de outros
                               estados viram uma página curta, noindex e fora do sitemap, com o link da Câmara)
  /senador/<nome>/             81 senadores (os de MS com notas completas)

mais uma página-índice por grupo, dados/paginas_index.json (usado pelo painel
para linkar cada parlamentar à sua página). O sitemap é montado por gerar_sitemap.py.

Fotos embutidas em base64 no JSON (vereadores, dep. estaduais) são gravadas
como arquivo em fotos/p/ — a prévia do WhatsApp/Facebook precisa de uma URL
de imagem. Os arquivos só são reescritos quando o conteúdo muda.
"""

import suplencia  # noqa: E402  troca de titular por suplente (01/01/2027)
import base64, hashlib, html, json, re, unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"
SITE = "https://cofreabertoms.com.br"
import sys as _sys
_sys.path.insert(0, str(Path(__file__).parent))
from ano_ref import ano_referencia
ANO = ano_referencia()
from datas_cg import hoje as _hoje_cg  # 03/12/2026: dia de Campo Grande, não UTC (notas de correção)
HOJE = _hoje_cg()
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
COR_ATUAL, COR_ANTERIOR = "#3987e5", "#d95926"   # mesmas cores validadas da aba Evolução

FONTE_OFICIAL = {
    "vereador": "Portal da Transparência da Câmara Municipal de Campo Grande",
    "estadual": "Portal da Transparência da Assembleia Legislativa de MS (ALEMS)",
    "federal": "Câmara dos Deputados, arquivo da Cota para o Exercício da Atividade Parlamentar",
    "senador": "Senado Federal, dados abertos da CEAPS",
}

GRUPOS = {
    "vereador": {"pasta": "vereador", "cargo": "Vereador(a) de Campo Grande", "plural": "Vereadores de Campo Grande",
                 "aba": "camara", "cota": "verba indenizatória (Atos 027/028)", "feed": "vereador"},
    "estadual": {"pasta": "deputado-estadual", "cargo": "Deputado(a) estadual de MS", "plural": "Deputados estaduais de MS",
                 "aba": "deputados-estaduais", "cota": "CEAP da ALEMS", "feed": "estadual"},
    "federal": {"pasta": "deputado-federal", "cargo": "Deputado(a) federal", "plural": "Deputados federais",
                "aba": "deputados", "cota": "CEAP da Câmara dos Deputados", "feed": "federal"},
    "senador": {"pasta": "senador", "cargo": "Senador(a)", "plural": "Senadores",
                "aba": "senadores", "aba_br": "senado-brasil", "cota": "CEAPS do Senado", "feed": "senador"},
}


import transicao_mandatos as tm  # noqa: E402  (transição de mandatos 2027, item 2)
_TRANS = {"mandatos": None, "reeleitos": {}, "hist": None}


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def slug(txt):
    t = unicodedata.normalize("NFD", txt or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def e(t):
    return html.escape(str(t if t is not None else ""), quote=True)


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def milhar(n):
    return f"{int(n or 0):,}".replace(",", ".")


def minusc(t):
    # "Vereadores de Campo Grande" -> "vereadores de Campo Grande" (só a 1ª palavra)
    return t[:1].lower() + t[1:]


def compacto(v):
    v = float(v or 0)
    br = lambda x: f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")  # 1.234,5
    if v >= 1e9:
        return f"R$ {br(v / 1e9)} bi"
    if v >= 1e6:
        return f"R$ {br(v / 1e6)} mi"
    if v >= 1e3:
        return f"R$ {br(v / 1e3)} mil"
    return brl(v)


def data_br(iso):
    try:
        return datetime.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return "—"


def norm_nome(t):
    t = unicodedata.normalize("NFKD", str(t or "").upper())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def limpa_nome(t):
    t = re.sub(r"^[^\w/]*", "", (t or "").strip())
    t = re.sub(r"^/\d+\s+", "", t)
    return re.sub(r"^[^\w]+", "", t).strip()


def escreve_se_mudou(path, conteudo):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(conteudo, str) and str(path).endswith(".html"):
        import links_externos  # 23/12/2026: links externos em nova aba já na gravação de cada página
        conteudo = links_externos.ajustar(conteudo)
    dados = conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo
    if path.exists() and path.read_bytes() == dados:
        return False
    path.write_bytes(dados)
    return True


def foto_publica(grupo, s, foto):
    """URL absoluta de imagem para og:image; base64 vira arquivo em fotos/p/."""
    foto = str(foto or "")
    if foto.startswith("data:image"):
        m = re.match(r"data:image/(\w+);base64,(.*)", foto, re.S)
        if not m:
            return None
        ext = "jpg" if m.group(1) in ("jpeg", "jpg") else m.group(1)
        nome = f"{grupo}-{s}.{ext}"
        escreve_se_mudou(ROOT / "fotos" / "p" / nome, base64.b64decode(m.group(2)))
        return f"/fotos/p/{nome}"
    if foto.startswith("http://"):
        foto = "https://" + foto[len("http://"):]
    return foto or None


# ------------------------------------------------------------------
# Monta a lista de parlamentares com tudo o que a página precisa
# ------------------------------------------------------------------
def coleta():
    evol = carregar("evolucao_mensal.json")
    ev = {(g, p["nome"]): p for g, lst in (evol.get("grupos") or {}).items() for p in lst}
    cx = carregar("conexoes_fornecedores.json").get("conexoes", [])
    notas_uf = {}

    def notas_estado(pasta, uf, pid):
        if (pasta, uf) not in notas_uf:
            notas_uf[(pasta, uf)] = carregar(f"{pasta}/{uf}.json").get("parlamentares", {}) if uf else {}
        return notas_uf[(pasta, uf)].get(str(pid), [])

    def conexoes_de(grupo, nome):
        out = []
        for c in cx:
            if any(p["tipo"] == grupo and p["nome"] == nome for p in c["pagadores"]):
                outros = [p for p in c["pagadores"] if not (p["tipo"] == grupo and p["nome"] == nome)]
                meu = next(p for p in c["pagadores"] if p["tipo"] == grupo and p["nome"] == nome)
                out.append({"empresa": c["nome"], "cnpj": c["cnpjs"][0], "meu": meu["total"], "outros": outros})
        out.sort(key=lambda x: (-len(x["outros"]), -x["meu"]))
        return out[:8]

    lista = []
    # suplência (pedido do dono de 01/01/2027): quem saiu continua com página e histórico depois da posse do suplente
    _ver_cg = suplencia.com_quem_saiu(carregar("camara_municipal.json").get("vereadores", []), _hoje_cg(), "vereador-cg")
    for v in _anotar_notas_cg(_ver_cg):
        vi = v.get("verbaIndenizatoria") or {}
        cats = {}
        for n in v.get("despesas") or []:
            k = (n.get("descricao") or n.get("ato") or "Outros").strip()[:60] or "Outros"
            cats[k] = cats.get(k, 0) + (n.get("valor") or 0)
        lista.append(dict(grupo="vereador", nome=v["nome"], partido=v.get("partido"), uf="MS", foto=v.get("foto"), gabinete=v.get("gabinete"),
                          exerceuAte=v.get("exerceuAte"),
                          nomeCompleto=v.get("nomeCompleto"), total=vi.get(f"gastoPago{ANO}") or 0,
                          cota=vi.get(f"cotaAnual{ANO}"), notas=v.get("despesas") or [],
                          totalNotas=v.get("totalNotasFiscais") or len(v.get("despesas") or []),
                          categorias={"Ato 027 — atividade parlamentar (combustível, divulgação, locação de veículo…)": vi.get(f"gastoAto027_{ANO}") or 0,
                                      "Ato 028 — assessoria técnica": vi.get(f"gastoAto028_{ANO}") or 0},
                          extra={"Funcionários no gabinete": v.get("gabinete", {}).get("numFuncionarios"),
                                                  "Gasto com pessoal/mês": brl(v.get("gabinete", {}).get("gastoPessoalMensal")) if v.get("gabinete", {}).get("gastoPessoalMensal") else None},
                          aba="camara", ms=True))
    for v in carregar("deputados_estaduais_ms.json").get("vereadores", []):
        vi = v.get("verbaIndenizatoria") or {}
        lista.append(dict(grupo="estadual", nome=v["nome"], partido=v.get("partido"), uf="MS", foto=v.get("foto"),
                          total=vi.get(f"gastoPago{ANO}") or 0, cota=vi.get(f"cotaAnual{ANO}"),
                          notas=[{**n, "url": n.get("urlPdf")} for n in v.get("despesas") or []],
                          totalNotas=len(v.get("despesas") or []), categorias=vi.get("categorias"),
                          extra={}, aba="deputados-estaduais", ms=True))
    # 26/11/2026 ("Foco em MS"): só os deputados federais de MS (e suplentes de MS que exerceram mandato no ano), com o
    # total e as notas da mesma versão do painel (deputados_federais_ms.json, protegida pela publicação)
    for d in carregar("deputados_federais_ms.json").get("deputados", []):
        ms = True
        notas = d.get("despesas") or []
        lista.append(dict(grupo="federal", nome=d["nome"], partido=d.get("partido"), uf=d.get("uf"), foto=d.get("foto"),
                          total=d.get("cotaGastaAno") or 0, cota=None,
                          notas=[{"data": n.get("data"), "fornecedor": n.get("fornecedor"), "categoria": n.get("categoria"),
                                  "valor": n.get("valor"), "url": n.get("urlNotaFiscal"), "origem": n.get("origem"),
                                  "possivelDuplicidade": n.get("possivelDuplicidade"), "sinalAtencao": n.get("sinalAtencao")} for n in notas],
                          totalNotas=d.get("totalNotasFiscais") or len(notas),
                          categorias={c["categoria"]: c["valor"] for c in d.get("ceapCategorias") or []},
                          extra={}, aba="deputados", ms=ms, id=d["id"],
                          urlOficial=d.get("urlPerfil"), situacaoExercicio=d.get("situacaoExercicio")))
    sen_ms = {x["id"]: x for x in carregar("senadores_ms.json").get("senadores", [])}  # MS: total = soma das notas publicadas
    _nac = carregar("senadores_brasil.json").get("senadores", [])
    _ids_nac = {x["id"] for x in _nac}
    # MS: quem saiu de exercício no ano (troca com o suplente) e não está na lista nacional também tem página, com os
    # gastos do período em que exerceu
    _fora = [{"id": x["id"], "nome": x["nome"], "partido": x.get("partido"), "uf": "MS", "foto": x.get("foto"), "cotaGastaAno": x.get("cotaGastaAno"),
              "ceaps": {c["categoria"]: c["valor"] for c in x.get("ceapsCategorias") or []}, "urlTransparencia": x.get("urlTransparencia"),
              "situacaoExercicio": x.get("situacaoExercicio") or "saiu de exercício no ano", "aguardandoFonte": x.get("aguardandoFonte")}
             for x in sen_ms.values() if x["id"] not in _ids_nac and x.get("emExercicio") is False]
    for s in _nac + _fora:
        ms = s.get("uf") == "MS"
        if ms and s["id"] in sen_ms and sen_ms[s["id"]].get("cotaGastaAno") is not None:
            s = {**s, "cotaGastaAno": sen_ms[s["id"]]["cotaGastaAno"], "aguardandoFonte": sen_ms[s["id"]].get("aguardandoFonte")}
        notas = notas_estado("ceaps_senado", s.get("uf"), s["id"])
        lista.append(dict(grupo="senador", nome=s["nome"], partido=s.get("partido"), uf=s.get("uf"), foto=s.get("foto"),
                          total=s.get("cotaGastaAno") or 0, cota=None,
                          notas=[{"data": n.get("data"), "fornecedor": n.get("fornecedor"), "categoria": n.get("categoria"),
                                  "valor": n.get("valor"), "detalhe": n.get("detalhamento")} for n in notas],
                          totalNotas=len(notas), categorias={k: v for k, v in (s.get("ceaps") or {}).items() if v},
                          extra={}, aba="senadores" if ms else "senado-brasil", ms=ms, id=s["id"],
                          urlOficial=s.get("urlTransparencia"), situacaoExercicio=s.get("situacaoExercicio"),
                          aguardandoFonte=(s.get("aguardandoFonte") or {}).get("texto")))

    # slugs únicos por grupo
    usados = {}
    for p in lista:
        base = slug(p["nome"]) or "parlamentar"
        chave = (p["grupo"], base)
        if chave in usados:
            base = f"{base}-{slug(p.get('uf') or '')}" if p.get("uf") else f"{base}-{p.get('id')}"
        usados[(p["grupo"], base)] = True
        p["slug"] = base
        p["url"] = f"/{GRUPOS[p['grupo']]['pasta']}/{base}/"
        p["evol"] = ev.get((p["grupo"], p["nome"])) if p["ms"] else None
        p["conexoes"] = conexoes_de(p["grupo"], p["nome"]) if p["ms"] else []
    return lista


# ------------------------------------------------------------------
# HTML
# ------------------------------------------------------------------
CSS = """*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
:root{--bg:#070910;--surface:#0f1117;--surface-2:#161a23;--border:#232839;--ink:#f0f3fa;--ink-soft:#8b95aa;--ink-faint:#454d60;--ink-caption:#6b7387;--accent:#4d7dff;--accent-btn:#3f6bf0;--amber:#f5c842}
html,body{min-height:100vh;background:var(--bg);color:var(--ink);font-family:"Inter",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.page{max-width:900px;margin:0 auto;padding:0 24px}
nav{display:flex;align-items:center;justify-content:space-between;padding:20px 0;border-bottom:1px solid var(--border);gap:12px}
.nav-cta{background:var(--accent-btn);color:#fff!important;border-radius:8px;padding:9px 18px;font-weight:600;font-size:.86rem;white-space:nowrap}
.nav-cta.btn-apoie{color:#f5c842!important;align-items:center;gap:4px}
@media(max-width:520px){nav img{width:110px;height:auto}nav .nav-cta{padding:7px 10px;font-size:.78rem}nav .nav-cta:not(.btn-apoie):not(.btn-voltar){font-size:0}nav .nav-cta:not(.btn-apoie):not(.btn-voltar)::after{content:"Painel →";font-size:.78rem}}
.breadcrumb{font-size:.8rem;color:var(--ink-soft);padding:18px 0 0}.breadcrumb a{color:var(--ink-soft)}
article{padding:24px 0 56px}
.perfil{display:flex;gap:20px;align-items:center;margin-bottom:22px}
.perfil img{width:96px;height:96px;border-radius:50%;object-fit:cover;border:2px solid var(--border);background:var(--surface-2);flex-shrink:0}
.perfil .ini{width:96px;height:96px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:var(--surface-2);border:2px solid var(--border);font-family:"Sora",sans-serif;font-weight:800;font-size:1.8rem;color:var(--ink-soft);flex-shrink:0}
h1{font-family:"Sora",sans-serif;font-size:clamp(1.6rem,4vw,2.3rem);font-weight:800;letter-spacing:-.02em;line-height:1.15}
.cargo{color:var(--ink-soft);margin-top:6px;font-size:.95rem}
h2{font-family:"Sora",sans-serif;font-size:1.2rem;font-weight:700;margin:34px 0 12px}
p{font-size:.93rem;color:var(--ink-soft);line-height:1.7;margin-bottom:12px;max-width:740px}p strong{color:var(--ink)}
.resumo-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1px;background:var(--border);border:1px solid var(--border);border-radius:14px;overflow:hidden;margin:8px 0 18px}
.resumo-item{background:var(--surface);padding:16px}
.resumo-val{font-family:"Sora",sans-serif;font-size:1.35rem;font-weight:800}
.resumo-label{font-size:.68rem;color:var(--ink-caption);text-transform:uppercase;letter-spacing:.06em;margin-top:4px;font-weight:600}
.acoes{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 8px}
.btn{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--border);border-radius:9px;padding:9px 14px;font-size:.84rem;color:var(--ink)!important;background:var(--surface);font-weight:600}
.btn:hover{border-color:var(--accent);text-decoration:none}.btn.prim{background:var(--accent-btn);border-color:var(--accent-btn);color:#fff!important}
.btn.zap{border-color:#25D366}
.bars{display:flex;flex-direction:column;gap:8px}
.bar{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;font-size:.82rem;color:var(--ink-soft)}
.bar .t{height:6px;border-radius:3px;background:var(--surface-2);grid-column:1/-1;overflow:hidden}.bar .t i{display:block;height:100%;background:var(--amber);border-radius:3px}
.bar b{color:var(--ink);font-weight:600;white-space:nowrap}
.tabela-wrap{overflow-x:auto;max-width:100%;border:1px solid var(--border);border-radius:12px;background:var(--surface)}
/* tabela larga não pode comer coluna (foto do dono, 16/12/2026): detalhe longo da célula quebra
   linha em vez de empurrar as colunas da direita para fora; valor continua inteiro */
.tabela-wrap td{overflow-wrap:break-word}
.tabela-wrap td small{white-space:normal;overflow-wrap:anywhere}
.tabela-wrap th{white-space:normal}
@media(max-width:640px){
.tabela-wrap.cartoes-m{overflow:visible;border:0;background:none}
.tabela-wrap.cartoes-m table,.tabela-wrap.cartoes-m tbody{display:block;width:100%}
.tabela-wrap.cartoes-m thead{display:none}
.tabela-wrap.cartoes-m tr{display:block;background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:8px 2px;margin:0 0 10px}
.tabela-wrap.cartoes-m td{display:flex;justify-content:space-between;align-items:baseline;gap:12px;border:0!important;padding:4px 12px!important;text-align:right!important;min-width:0!important;white-space:normal!important}
.tabela-wrap.cartoes-m td::before{content:attr(data-label);color:var(--ink-caption);font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;text-align:left;flex-shrink:0;max-width:45%}
.tabela-wrap.cartoes-m td.primeira{display:block;text-align:left!important;font-weight:600;color:var(--ink);padding-bottom:6px!important}
.tabela-wrap.cartoes-m td.primeira::before{display:none}
.tabela-wrap.cartoes-m td.longo{display:block;text-align:left!important}
.tabela-wrap.cartoes-m td.longo::before{display:block;margin-bottom:2px}
}
table{width:100%;border-collapse:collapse;font-size:.83rem}
th{text-align:left;padding:9px 12px;font-size:.66rem;text-transform:uppercase;letter-spacing:.05em;color:var(--ink-caption);background:var(--surface-2);border-bottom:1px solid var(--border);white-space:nowrap}
td{padding:8px 12px;border-bottom:1px solid var(--border);color:var(--ink-soft);vertical-align:top}
tbody tr:last-child td{border-bottom:none}
td.num,th.num{text-align:right;white-space:nowrap}td.num{color:var(--amber);font-weight:700;font-family:"Sora",sans-serif}
td.f{color:var(--ink)}td small{display:block;color:var(--ink-caption);font-size:.72rem;margin-top:2px}
.graf{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px}
.graf svg{width:100%;height:auto;display:block}.g-estreita{display:none}
@media(max-width:560px){.g-larga{display:none}.g-estreita{display:block}}
.leg{display:flex;gap:16px;font-size:.76rem;color:var(--ink-soft);margin-bottom:6px}.leg i{display:inline-block;width:18px;border-top:2px solid;vertical-align:middle;margin-right:6px}
details{margin-top:8px;font-size:.8rem;color:var(--ink-soft)}summary{cursor:pointer}
.citar{font-family:ui-monospace,Menlo,monospace;font-size:.78rem;color:var(--ink);background:var(--surface-2);border:1px solid var(--border);border-radius:8px;padding:10px 12px;line-height:1.6}
.aviso{font-size:.8rem;color:var(--ink-soft);border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--surface-2)}
.lista{columns:2 240px;gap:24px;font-size:.88rem;line-height:1.9}.lista a{color:var(--ink)}
.lista span{color:var(--ink-caption);font-size:.78rem}
.uf{break-inside:avoid;margin-bottom:14px}.uf h3{font-family:"Sora",sans-serif;font-size:.9rem;margin-bottom:4px;color:var(--ink-soft)}
footer{border-top:1px solid var(--border);padding:22px 0;font-size:.78rem;color:var(--ink-caption);display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}
footer a{color:var(--ink-soft)}
@media(max-width:640px){.page{padding:0 16px}.perfil img,.perfil .ini{width:72px;height:72px}td,th{padding:7px 8px}}"""


# Tag do GA4 (mesma da capa), com o modo de consentimento: sem cookies até o visitante aceitar. Toda página gerada usa
# esta constante (04/12/2026: as páginas-aviso de deputados de outros estados estavam sem; tests/test_tag_ga.py reprova página sem)
GA_ID = "G-D3SHQ303HR"
GA_TAG = f"""<!-- Google tag (gtag.js) — Modo de consentimento: sem cookies até o visitante aceitar -->
<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  var _ok; try {{ _ok = localStorage.getItem("cofre-cookies") === "sim"; }} catch (e) {{ _ok = false; }}
  gtag("consent", "default", {{ analytics_storage: _ok ? "granted" : "denied", ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied" }});
  gtag("js", new Date());
  gtag("config", "{GA_ID}", {{ anonymize_ip: true }});
</script>
"""


def cabecalho(titulo, descricao, url, imagem, jsonld, tipo="profile", voltar_para=None):
    """voltar_para: páginas de vereador sem "Abrir o painel" no topo e com o botão "← Voltar" no padrão das páginas
    de cidade e de câmara, logo abaixo do topo (pedido do dono, 23/12/2026)."""
    html = _cabecalho(titulo, descricao, url, imagem, jsonld, tipo)
    if voltar_para:
        html = html.replace(NAV_PAINEL, "", 1).replace("</style>", CSS_VOLTAR + "</style>", 1) + botao_voltar(voltar_para) + "\n"
    return html


NAV_PAINEL = '<a class="nav-cta" href="/cofre-aberto-ms.html">Abrir o painel →</a>'

# mesmo botão de gerar_paginas_municipios.voltar (não dá para importar: aquele módulo importa este)
CSS_VOLTAR = """
.voltar{display:inline-flex;align-items:center;gap:6px;margin:18px 0 0;padding:8px 14px;border:1px solid var(--border);border-radius:9px;background:var(--surface);color:var(--ink)!important;font-weight:600;font-size:.86rem;text-decoration:none!important}
.voltar:hover{border-color:var(--accent)}
.voltar+.breadcrumb{padding-top:12px}
"""


def botao_voltar(padrao):
    """Volta para a página anterior do próprio site (history.back); vindo de fora, leva para `padrao`."""
    return (f'<a class="voltar" href="{padrao}" onclick="if(document.referrer.indexOf(location.origin+\'/\')===0'
            f'&amp;&amp;history.length&gt;1){{history.back();return false}}">← Voltar</a>')


def _cabecalho(titulo, descricao, url, imagem, jsonld, tipo="profile"):
    img = imagem or f"{SITE}/og-cofre-aberto-ms-2026-12-19.jpg"
    if img.startswith("/"):
        img = SITE + img   # og:image precisa de URL absoluta
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
{GA_TAG}<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>{e(titulo)}</title>
<meta name="description" content="{e(descricao)}"/>
<link rel="canonical" href="{SITE}{url}"/>
<meta property="og:type" content="{tipo}"/>
<meta property="og:url" content="{SITE}{url}"/>
<meta property="og:title" content="{e(titulo)}"/>
<meta property="og:description" content="{e(descricao)}"/>
<meta property="og:image" content="{e(img)}"/>
<meta property="og:locale" content="pt_BR"/>
<meta property="og:site_name" content="Cofre Aberto MS"/>
{'<meta property="og:image:width" content="1200"/><meta property="og:image:height" content="630"/>' if "/cartoes/" in img else ""}
<meta name="twitter:card" content="{'summary_large_image' if '/cartoes/' in img else 'summary'}"/>
<meta name="twitter:title" content="{e(titulo)}"/>
<meta name="twitter:description" content="{e(descricao)}"/>
<meta name="twitter:image" content="{e(img)}"/>
<link rel="icon" type="image/svg+xml" href="/favicon.svg?v=2"/>
<link rel="icon" type="image/x-icon" href="/favicon.ico?v=2"/>
<link rel="apple-touch-icon" href="/apple-touch-icon.png?v=2"/>
<link rel="preconnect" href="https://fonts.googleapis.com"/>
<link href="https://fonts.googleapis.com/css2?family=Sora:wght@600;700;800&family=Inter:wght@400;500;600&display=swap" rel="stylesheet"/>
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>
<script defer data-domain="cofreabertoms.com.br" src="https://plausible.io/js/script.js"></script>
<script defer src="/analytics.js?v=3"></script>
<script src="/apoie-config.js?v=4"></script>
<script src="/embutido.js?v=2"></script>
</head>
<body>
<div class="page">
<nav><a href="/"><img src="/logo.svg?v=2" alt="Cofre Aberto MS" width="147" height="44" style="display:block"/></a>
<span style="display:flex;gap:8px"><a class="nav-cta btn-apoie" href="/apoie/" style="display:none;background:transparent;border:1px solid #f5c84299"><svg aria-hidden="true" width="14" height="13" viewBox="0 0 24 22" style="flex-shrink:0;vertical-align:-1px;margin-right:2px"><path fill="#e11d2e" d="M12 21.6 10.3 20C4.2 14.5 0 10.7 0 6.1 0 2.7 2.7 0 6.1 0c1.9 0 3.8.9 5 2.3C12.1.9 14 0 15.9 0 19.3 0 22 2.7 22 6.1c0 4.6-4.2 8.4-10.3 13.9z" transform="translate(1 0)"/></svg> Apoie</a><a class="nav-cta" href="/cofre-aberto-ms.html">Abrir o painel →</a></span></nav>
"""


from mapa_site import MAPA_HTML  # noqa: E402
import bloco_doacao  # noqa: E402  doação de campanha × pagamento (10/12/2026)
import requerimentos_cg  # noqa: E402
import bloco_sinais  # noqa: E402  selo e cartões de sinais por parlamentar (15/12/2026)
import bloco_diogrande  # noqa: E402  atos do DIOGRANDE que citam o vereador (17/12/2026)
import honrarias_cg  # noqa: E402
import emendas_pagas_cg  # noqa: E402  pago das emendas da LOA 2026: empenho que cita o número da emenda (aprovado pelo dono em 26/12/2026)  honrarias dos vereadores de CG, só exibição (26/12/2026)
import bloco_emendas_vereadores  # noqa: E402  emendas impositivas municipais na página do vereador de CG (15/12/2026)
from cartoes import cartao, cartao_vertical  # noqa: E402
import selo_icp as _selo_icp  # noqa: E402  selo da base nos cartões (sem a nota; dono, 27/12/2026)
import layout_padrao as lp  # noqa: E402  layout padrão (aprovado pelo dono em 27/12/2026)
from notas_camara_cg import anotar_paginas as _anotar_notas_cg  # noqa: E402

RODAPE = MAPA_HTML + f"""<footer><span>© {ANO} Cofre Aberto MS — dados públicos de fontes oficiais, coletados automaticamente.</span>
<span><a href="/termos/#licenca">Dados sob CC BY 4.0 (cite a fonte) · código e layout: todos os direitos reservados</a> · <a href="/termos/">Termos de uso</a> · <a href="/privacidade/">Privacidade e LGPD</a></span></footer>
</div>
<script>
// celular: tabelas com 3+ colunas viram cartões (cada linha um bloco, com o nome da coluna ao lado do valor)
document.querySelectorAll(".tabela-wrap table").forEach(function (t) {{
  var th = [].map.call(t.querySelectorAll("thead th"), function (x) {{ return x.textContent.trim(); }});
  if (th.length < 3) return;
  t.parentElement.classList.add("cartoes-m");
  t.querySelectorAll("tbody tr").forEach(function (tr) {{
    [].forEach.call(tr.children, function (td, i) {{
      td.setAttribute("data-label", th[i] || "");
      if (i === 0 && !/^[0-9]{{2}}.[0-9]{{2}}.[0-9]{{4}}$/.test(td.textContent.trim())) td.classList.add("primeira");
      else if (td.textContent.trim().length > 60) td.classList.add("longo");
    }});
  }});
}});
</script>
</body>
</html>
"""


def grafico(evol, ano):
    if not evol:
        return ""
    larga, estreita = _grafico(evol, ano, 640, 220, 11, 1), _grafico(evol, ano, 340, 230, 11, 2)
    if not larga:
        return ""
    svg_l, leg, tabela = larga
    svg_e = estreita[0]
    return (f'<h2>Evolução do gasto em {ano}</h2><div class="graf">{leg}'
            f'<div class="g-larga">{svg_l}</div><div class="g-estreita">{svg_e}</div></div>{tabela}')


def _grafico(evol, ano, W, H, fs, passo_mes):
    m = evol["m"]
    ant = evol.get("mAnterior")
    ult = max([i for i, v in enumerate(m) if v > 0], default=-1)
    if ult < 0:
        return ""
    acA, s = [], 0
    for v in m[:ult + 1]:
        s += v
        acA.append(s)
    acB = None
    if ant:
        acB, s = [], 0
        for v in ant:
            s += v
            acB.append(s)
    pl, pr, pt, pb = (58, 40, 10, 24) if W > 400 else (50, 34, 10, 22)
    topo = max(acA + (acB or [])) or 1
    passo = 10 ** len(str(int(topo / 4))) / 10
    passo = next(p * passo for p in (1, 2, 2.5, 5, 10, 20, 25, 50) if p * passo >= topo / 4)
    topo = passo * -(-topo // passo)
    x = lambda i: pl + (W - pl - pr) * i / 11
    y = lambda v: pt + (H - pt - pb) * (1 - v / topo)
    pts = lambda arr: " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(arr))
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Gasto acumulado por mês em {ano}{f" e {ano - 1}" if acB else ""}">']
    t = 0
    while t <= topo + 1e-6:
        out.append(f'<line x1="{pl}" x2="{W - pr}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#232839"/>'
                   f'<text x="{pl - 8}" y="{y(t) + 4:.1f}" text-anchor="end" font-size="{fs}" fill="#8b95aa">{e(compacto(t).replace("R$ ", "").replace(",0 ", " ") if t else "0")}</text>')
        t += passo
    for i, ms in enumerate(MESES):
        if i % passo_mes == 0:
            out.append(f'<text x="{x(i):.1f}" y="{H - 6}" text-anchor="middle" font-size="{fs}" fill="#8b95aa">{ms}</text>')
    if acB:
        out.append(f'<polyline points="{pts(acB)}" fill="none" stroke="{COR_ANTERIOR}" stroke-width="2" stroke-dasharray="5 4" stroke-linejoin="round"/>'
                   f'<text x="{x(11) + 4:.1f}" y="{y(acB[11]) + 4:.1f}" font-size="{fs}" fill="#8b95aa">{ano - 1}</text>')
    out.append(f'<polyline points="{pts(acA)}" fill="none" stroke="{COR_ATUAL}" stroke-width="2" stroke-linejoin="round"/>'
               f'<circle cx="{x(ult):.1f}" cy="{y(acA[ult]):.1f}" r="4" fill="{COR_ATUAL}" stroke="#0f1117" stroke-width="2"/>'
               f'<text x="{x(ult) + 7:.1f}" y="{y(acA[ult]) + 4:.1f}" font-size="{fs}" font-weight="600" fill="#f0f3fa">{ano}</text></svg>')
    leg = (f'<div class="leg"><span><i style="border-color:{COR_ATUAL}"></i>{ano}</span>'
           f'<span><i style="border-color:{COR_ANTERIOR};border-top-style:dashed"></i>{ano - 1}</span></div>') if acB else ""
    linhas = "".join(f"<tr><td>{ms}</td><td class='num'>{brl(m[i]) if i <= ult else '—'}</td>"
                     + (f"<td class='num'>{brl(ant[i])}</td>" if ant else "") + "</tr>" for i, ms in enumerate(MESES))
    tabela = (f"<details><summary>Ver mês a mês em tabela</summary><div class='tabela-wrap' style='margin-top:8px'><table>"
              f"<thead><tr><th>Mês</th><th class='num'>{ano}</th>{f'<th class=num>{ano - 1}</th>' if ant else ''}</tr></thead>"
              f"<tbody>{linhas}</tbody></table></div></details>")
    return "".join(out), leg, tabela


_EMENDAS = None


def emendas_de(p):
    """Emendas pagas em MS no ano por este deputado federal/senador (dados/emendas_municipios.json)."""
    global _EMENDAS
    if _EMENDAS is None:
        em = carregar("emendas_municipios.json")
        _EMENDAS = {}
        if em.get("ano") == ANO:
            emp = carregar("empresas_index.json") or {}
            for a in em.get("autores", []):
                if a.get("atual"):
                    _EMENDAS[(a.get("grupo"), slug(a["autor"]))] = (a, emp)
    return _EMENDAS.get((p["grupo"], slug(p["nome"])))


def bloco_emendas(p):
    achado = emendas_de(p) if p["grupo"] in ("federal", "senador") and p.get("ms") else None
    if not achado:
        return ""
    a, emp = achado
    mun = a["municipios"][:10]
    mx = mun[0]["valor"] if mun else 1
    barras = "".join(f"<div class='bar'><span>{e(m['municipio'])}</span><b>{brl(m['valor'])}</b><div class='t'><i style='width:{m['valor'] / mx * 100:.1f}%'></i></div></div>" for m in mun)
    def fav(f):
        d = re.sub(r"\D", "", f.get("doc") or "")
        nome = e(f["nome"])
        if len(d) == 14 and d[:8] in emp:
            nome = f"<a href='/empresa/{d[:8]}/'>{nome}</a>"
        return f"<tr><td class='f'>{nome}<small>{e(f.get('municipio') or '')}</small></td><td class='num'>{brl(f['valor'])}</td></tr>"
    tipos = " · ".join(f"{e(t['tipo'])}: <strong>{brl(t['valor'])}</strong>" for t in a.get("tipos", []))
    fora = f" Mais {brl(a['totalBR'] - a['totalMS'])} foram para fora de MS." if a["totalBR"] - a["totalMS"] > 1 else ""
    return (f"<h2 id='emendas'>Para onde foram as emendas</h2>"
            f"<p>Em {ANO}, emendas de <strong>{e(p['nome'])}</strong> pagaram <strong>{brl(a['totalMS'])}</strong> a "
            f"{len(a['municipios'])} município(s) de MS.{fora} {tipos}.</p>"
            f"<div class='bars'>{barras}</div>"
            + (f"<p style='margin-top:12px'>{len(a['municipios']) - 10} outros municípios receberam valores menores.</p>" if len(a["municipios"]) > 10 else "")
            + f"<h2 style='font-size:1rem;margin-top:22px'>Quem recebeu</h2><div class='tabela-wrap'><table><thead><tr><th>Favorecido</th>"
            f"<th class='num'>Valor</th></tr></thead><tbody>{''.join(fav(f) for f in a['favorecidos'][:10])}</tbody></table></div>"
            f"<p style='margin-top:10px;font-size:.8rem'>Fonte: Portal da Transparência do Governo Federal (CGU), pagamentos de emendas por favorecido. "
            f"Conta o mês do pagamento, inclusive de emendas de anos anteriores. <a href='/cofre-aberto-ms.html#aba=emendas'>Ver todas as emendas no painel →</a></p>")


_PATRIMONIO = None


_VOTACOES = None


def bloco_votacoes(p):
    """Participação nas votações nominais do plenário (dados/votacoes.json, coletar_votacoes.py) — deputados federais e senadores de MS."""
    global _VOTACOES
    if p["grupo"] not in ("federal", "senador") or not p.get("ms"):
        return ""
    if _VOTACOES is None:
        d = carregar("votacoes.json") or {}
        _VOTACOES = {(x["grupo"], str(x["id"])): x for x in d.get("parlamentares", [])}
        _VOTACOES["_ano"] = d.get("ano")
    x = _VOTACOES.get((p["grupo"], str(p.get("id"))))
    if not x or not x.get("nominais"):
        return ""
    casa = "Câmara" if p["grupo"] == "federal" else "Senado"
    pares = [y for k, y in _VOTACOES.items() if k != "_ano" and y["grupo"] == p["grupo"] and y.get("participacao") is not None]
    media = sum(y["participacao"] for y in pares) / len(pares) if pares else None
    extra = []
    if x.get("presenteSemVoto"):
        extra.append(f"{x['presenteSemVoto']} vez(es) presente sem registrar voto")
    if x.get("justificadas"):
        extra.append(f"{x['justificadas']} ausência(s) justificada(s) (licença, missão ou atividade parlamentar)")
    cor = {"SIM": "#2dd4a0", "NÃO": "#ff7a7a", "ABSTENÇÃO": "#f5c842", "OBSTRUÇÃO": "#f5c842"}
    def linha(v):
        c = cor.get((v.get("voto") or "").upper())
        nomes = {"AP": "ausente (atividade parlamentar)", "P-NRV": "presente, sem voto", "VOTOU": "votou (secreto)", "LS": "licença saúde",
                 "LP": "licença particular", "MIS": "ausente (missão oficial)", "NCOM": "não compareceu", "REP": "ausente (representação)"}
        voto = f"<b style='color:{c}'>{e(v['voto'])}</b>" if c else f"<small>{e(nomes.get((v.get('voto') or '').upper(), v.get('voto') or '—'))}</small>"
        return (f"<tr><td>{data_br(v.get('data'))}</td><td><b>{e(v.get('proposicao') or '')}</b> {e(v.get('ementa') or '')}"
                f"<br><small>{e(v.get('descricao') or '')}</small></td><td>{voto}</td></tr>")
    todas = x.get("ultimas") or []
    cab = "<div class='tabela-wrap'><table><thead><tr><th>Data</th><th>Assunto e o que foi votado</th><th>Voto</th></tr></thead><tbody>"
    lin = "".join(linha(v) for v in todas[:15])
    resto = (f"<details><summary>Ver todas as {len(todas)} votações</summary>{cab}{''.join(linha(v) for v in todas[15:])}</tbody></table></div></details>"
             if len(todas) > 15 else "")
    return (f"<h2>Votações no plenário em {_VOTACOES.get('_ano')}</h2>"
            f"<p>{e(p['nome'])} votou em <strong>{x['votou']} das {x['nominais']}</strong> votações nominais do plenário {'da Câmara' if casa == 'Câmara' else 'do Senado'} em {_VOTACOES.get('_ano')} "
            f"(<strong>{str(x['participacao']).replace('.', ',')}%</strong>"
            + (f"; a média dos colegas de MS é {media:.1f}%".replace(".", ",") if media is not None and len(pares) > 1 else "") + ")."
            + (" " + "; ".join(extra).capitalize() + "." if extra else "") + "</p>"
            f"{cab}{lin}</tbody></table></div>{resto}"
            f"<p><a href='/presenca-votacoes-parlamentares-ms/'>Compare com os outros parlamentares de MS em cada votação →</a></p>"
            f"<p class='aviso'>Participação nas votações nominais (aquelas em que o voto de cada parlamentar fica registrado). Não é presença em sessão: "
            f"as votações simbólicas não registram quem votou. Fonte: dados abertos da {casa}.</p>")


def bloco_patrimonio(p):
    """Patrimônio declarado ao TSE em cada candidatura desde 2018 (dados/eleicoes.json, coletar_tse.py)."""
    global _PATRIMONIO
    if _PATRIMONIO is None:
        el = carregar("eleicoes.json") or {}
        _PATRIMONIO = {x["chave"]: x for x in el.get("atuais", [])}
    x = _PATRIMONIO.get(f"{p['grupo']}|{p['nome']}")
    serie = (x or {}).get("patrimonio") or []
    if not serie:
        return ""
    mx = max(s_["patrimonio"] for s_ in serie) or 1
    barras = "".join(f"<div class='bar'><span>{s_['ano']} · {e(s_['cargo'])}</span><b>{brl(s_['patrimonio'])}</b>"
                     f"<div class='t'><i style='width:{s_['patrimonio'] / mx * 100:.1f}%'></i></div></div>" for s_ in serie)
    itens = "".join(
        f"<details><summary>Bens declarados em {s_['ano']} ({len(s_.get('bens') or [])} itens)</summary><div class='tabela-wrap'><table>"
        "<thead><tr><th>Tipo de bem</th><th class='num'>Valor declarado</th></tr></thead><tbody>"
        + "".join(f"<tr><td>{e(b.get('tipo') or '—')}</td><td class='num'>{brl(b.get('valor'))}</td></tr>" for b in s_.get("bens") or [])
        + "</tbody></table></div></details>" for s_ in serie if s_.get("bens"))
    var = ""
    if len(serie) > 1:
        d = serie[-1]["patrimonio"] - serie[0]["patrimonio"]
        var = (f" De {serie[0]['ano']} a {serie[-1]['ano']}, o patrimônio declarado {'subiu' if d >= 0 else 'caiu'} "
               f"<strong>{brl(abs(d))}</strong>.")
    return (f"<h2 id='patrimonio'>Patrimônio declarado ao TSE</h2>"
            f"<p>O que {e(p['nome'])} declarou em cada candidatura desde 2018.{var}</p><div class='bars'>{barras}</div>{itens}"
            f"<p style='margin-top:10px;font-size:.8rem'>Fonte: TSE, bens declarados no registro de candidatura — em geral pelo valor de compra, "
            f"em valores nominais. Crescer ou diminuir não indica irregularidade (herança, venda de bens, forma de declarar). "
            f"<a href='/cofre-aberto-ms.html#aba=eleicoes'>Ver todos no painel →</a></p>")


def _mandatos_de(p):
    if _TRANS["mandatos"] is None:
        _TRANS["mandatos"] = (carregar("mandatos.json") or {}).get("pessoas") or {}
    if not p.get("ms") or p["grupo"] not in ("federal", "senador", "estadual"):
        return None
    k = f"{p['grupo']}|{p['nome'] if p['grupo'] == 'estadual' else p.get('id')}"
    return (_TRANS["mandatos"].get(k) or {}).get("mandatos")


def _gastos_por_ano(p):
    """{ano: 12 valores mensais}: ano anterior do histórico (historico_<ano>.json) e o ano atual (evolucao_mensal)."""
    if _TRANS["hist"] is None:
        _TRANS["hist"] = {}
        for f in sorted(DADOS.glob("historico_*.json")):
            h = carregar(f.name) or {}
            if h.get("ano"):
                _TRANS["hist"][h["ano"]] = h
    chave = {"federal": "federaisMS", "senador": "senadoresMS", "estadual": "estaduais"}.get(p["grupo"])
    out = {}
    for ano, h in _TRANS["hist"].items():
        x = (h.get(chave) or {}).get(str(p["nome"] if p["grupo"] == "estadual" else p.get("id")))
        if x and any(x.get("mensal") or []):
            out[ano] = x["mensal"]
    if (p.get("evol") or {}).get("m") and any(p["evol"]["m"]):
        out[ANO] = p["evol"]["m"]
    return out


CORRECOES = ROOT / "config" / "correcoes_paginas.json"


def nota_correcao(p, hoje=None):
    """Nota de correção discreta e datada (config/correcoes_paginas.json), exibida até a data "ate"."""
    hoje = hoje or HOJE
    try:
        cs = json.load(open(CORRECOES, encoding="utf-8")).get("correcoes", [])
    except Exception:
        return ""
    out = []
    for c in cs:
        if c.get("grupo") == p["grupo"] and c.get("nome") == p["nome"] and str(hoje) <= str(c.get("ate")):
            dia = datetime.fromisoformat(c["data"]).strftime("%d/%m/%Y")
            o_que = (f"o total desta página passou de {brl(c['de'])} para {brl(c['para'])}. " if c.get("de") is not None else "")
            out.append(f"<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);"
                       f"padding:4px 10px;margin:8px 0 14px'>Correção em {dia}: {o_que}{e(c.get('texto') or '')}</p>")
    return "".join(out)


def bloco_verba_faltante_cg(p, ev):
    """Câmara CG: meses do ano ainda sem prestação publicada na fonte ficam visíveis como
    'não verificado', com motivo datado e LAI pronta — nunca somem da tabela em silêncio."""
    if p["grupo"] != "vereador" or not ev or not ev.get("m"):
        return ""
    ult = max([i for i, v in enumerate(ev["m"]) if v > 0], default=-1)
    if ult < 0 or ult >= 11:
        return ""
    faltam = MESES[ult + 1:]
    cg = carregar("camara_municipal.json")
    conferido = data_br(str(cg.get("ultimaVerificacao") or "")[:10])
    return (f"<p class='aviso'><b>{', '.join(faltam)}/{ANO}: não verificado.</b> Os PDFs de prestação de contas "
            f"publicados pela Câmara vão só até {MESES[ult]}/{ANO} (conferido em {conferido}); "
            f"outubro a dezembro ainda não foram publicados na fonte.</p>"
            f"<details><summary><b>LAI pronta</b> para pedir a publicação</summary>"
            f"<p>Com fundamento no art. 5º, XXXIII, da Constituição e nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, "
            f"solicito: 1) os PDFs de prestação de contas da verba indenizatória (Atos 027 e 028) de cada vereador "
            f"referentes a outubro, novembro e dezembro de {ANO}, com notas, fornecedores, CNPJs, datas e valores; "
            f"2) o total declarado por vereador, ato e mês; 3) se algum mês ainda não foi prestado ou publicado, "
            f"a informação expressa do motivo e da data prevista de publicação; 4) os arquivos em formato aberto "
            f"ou link direto para download. Prazo legal: 20 dias, prorrogável por 10.</p></details>")


def pagina(p, irmaos):
    g = GRUPOS[p["grupo"]]
    cargo = g["cargo"] if p["grupo"] in ("vereador", "estadual") else f"{g['cargo']} por {p['uf']}"
    total, n = p["total"], p["totalNotas"]
    # regra de SEO (28/11/2026): nome + número + ano no title
    titulo = f"{p['nome']} ({p['partido'] or 'sem partido'}) gastou {compacto(total)} em {ANO} — {cargo} | Cofre Aberto MS"
    desc = (f"{p['nome']} ({cargo}) gastou {brl(total)} de {g['cota']} em {ANO}"
            + (f", em {milhar(n)} notas fiscais" if n else "")
            + ". Veja fornecedores, notas e a evolução mês a mês.")
    foto = foto_publica(p["grupo"], p["slug"], p.get("foto"))
    painel = f"/cofre-aberto-ms.html#aba={p['aba']}&p={quote(p['nome'])}"
    url_abs = SITE + p["url"]
    zap = "https://wa.me/?text=" + quote(f"{p['nome']} ({cargo}) gastou {compacto(total)} da cota em {ANO}. Veja as notas fiscais: {url_abs}")
    feed = f"/dados/feeds/{g['feed']}-{p['slug']}.xml" if p["ms"] and (ROOT / "dados" / "feeds" / f"{g['feed']}-{p['slug']}.xml").exists() else None

    # resumo
    itens = [(brl(total), f"Gasto em {ANO} ({g['cota']})"), (milhar(n), "Notas fiscais")]
    if p.get("cota"):
        itens.append((f"{total / p['cota'] * 100:.1f}%".replace(".", ","), f"da cota anual de {compacto(p['cota'])}"))
    ev = p.get("evol")
    var_txt = ""
    if ev and ev.get("mAnterior"):
        fechado = 11 if ANO < HOJE.year else HOJE.month - 2   # índice do último mês fechado
        M = max(0, min(fechado, max([i for i, v in enumerate(ev["m"]) if v > 0], default=0)))
        a, b = sum(ev["m"][:M + 1]), sum(ev["mAnterior"][:M + 1])
        if b:
            v = (a / b - 1) * 100
            seta = "≈ 0%" if abs(v) < 0.05 else f"{'▲ +' if v > 0 else '▼ '}{v:.1f}%".replace(".", ",")
            itens.append((seta, f"vs jan–{MESES[M]} de {ANO - 1}"))
            var_txt = (f" De janeiro a {MESES[M]}, o gasto foi {compacto(a)}, contra {compacto(b)} no mesmo período de {ANO - 1} ({seta}).")
    for k, val in (p.get("extra") or {}).items():
        if val:
            itens.append((val, k))
    em_p = emendas_de(p) if p["grupo"] in ("federal", "senador") and p.get("ms") else None
    if em_p:
        itens.append((compacto(em_p[0]["totalMS"]), f"em emendas pagas em MS ({len(em_p[0]['municipios'])} municípios)"))
    resumo = "".join(f'<div class="resumo-item"><div class="resumo-val">{e(v)}</div><div class="resumo-label">{e(r)}</div></div>' for v, r in itens)

    # categorias
    cats = p.get("categorias") or {}
    if not cats and p["notas"]:
        for nt in p["notas"]:
            k = (nt.get("categoria") or "Outros")[:70]
            cats[k] = cats.get(k, 0) + float(nt.get("valor") or 0)
    cats_todas = sorted(((k, v) for k, v in cats.items() if v), key=lambda x: -x[1])
    cats = cats_todas[:8]
    mx = cats[0][1] if cats else 1
    soma_cat = sum(v for _, v in cats_todas) or 1
    bloco_cat = ("<h2>Onde o dinheiro foi gasto</h2><div class='bars'>" + "".join(
        f"<div class='bar'><span>{e(k)}</span><b>{brl(v)}"
        + (f" · {str(round(v / soma_cat * 100, 1)).replace('.', ',')}%" if p["grupo"] == "vereador" else "")
        + f"</b><div class='t'><i style='width:{v / mx * 100:.1f}%'></i></div></div>"
        for k, v in cats) + "</div>") if cats else ""
    bloco_conc = ""
    if p["grupo"] == "vereador" and p["notas"] and total:
        por_f = {}
        for nt in p["notas"]:
            f = limpa_nome(nt.get("fornecedor")) or "—"
            por_f[f] = por_f.get(f, 0) + float(nt.get("valor") or 0)
        soma_notas = sum(por_f.values()) or 1
        top = sorted(por_f.items(), key=lambda x: -x[1])[:3]
        if top:
            bloco_conc = ("<h2>Concentração da verba</h2><p>" + "; ".join(
                f"<b>{e(f)}</b>: {brl(v)} ({str(round(v / soma_notas * 100, 1)).replace('.', ',')}% das notas lidas)" for f, v in top)
                + f". Notas lidas somam {brl(soma_notas)} contra {brl(total)} declarados; percentual sobre as notas lidas. Concentração alta é sinal de atenção, não prova de irregularidade: fornecedor único pode ser o único do ramo ou o mais barato.</p>")

    # últimas notas
    notas = sorted((x for x in p["notas"] if x.get("data")), key=lambda x: x["data"], reverse=True)[:15]
    def linha_nota(x):
        forn = e(limpa_nome(x.get("fornecedor")) or "—")
        if x.get("url"):
            forn = f'<a href="{e(x["url"])}" target="_blank" rel="noopener nofollow">{forn}</a>'
        sub = e((x.get("categoria") or x.get("descricao") or "")[:90])
        if x.get("legislatura"):  # ALEMS (transição de mandatos): a legislatura de cada nota
            sub += f" · {e(str(x['legislatura']).split(' ')[0])} legislatura"
        if x.get("paginaNota"):
            sub += f" · <a href='{e(x['paginaNota'])}'>ver nota e página oficial</a>"
        elif isinstance(x.get("origem"), dict) and x["origem"].get("pagina"):
            ato = e(x.get("ato") or "Ato 027/028")
            sub += (f" · <i>PDF p. {e(x['origem']['pagina'])}</i> · "
                    f"<a href='http://45.225.6.93:8079/transparencia/' target='_blank' rel='noopener' "
                    f"title='Portal oficial da Câmara: Outros Documentos → Verba Indenizatória - {ato} → vereador → PDF, página {e(x['origem']['pagina'])}. O portal não oferece link direto ao PDF (abre só dentro da sessão dele).'>"
                    f"anexo oficial ({ato}) ↗</a>")
        if x.get("possivelDuplicidade"):
            pd = x["possivelDuplicidade"]
            sub += f" · <b>{e(pd.get('texto') or 'problema na fonte')}</b> (códigos {e(', '.join(pd.get('codigos') or []))}); somada uma vez"
        if x.get("sinalAtencao"):
            sub += f" · <b>{e(x['sinalAtencao'].get('texto') or '')}</b>"
        return (f"<tr><td style='white-space:nowrap'>{data_br(x['data'])}</td><td class='f'>{forn}<small>{sub}</small></td>"
                f"<td class='num'>{brl(x.get('valor')) if x.get('valor') else '<small>valor ilegível no PDF</small>'}</td></tr>")
    bloco_notas = (f"<h2>Últimas notas fiscais</h2><div class='tabela-wrap'><table><thead><tr><th>Data</th><th>Fornecedor</th>"
                   f"<th class='num'>Valor</th></tr></thead><tbody>{''.join(linha_nota(x) for x in notas)}</tbody></table></div>"
                   f"<p style='margin-top:10px'>{'As ' + str(len(notas)) + ' mais recentes de ' + milhar(n) + ' notas. ' if n > len(notas) else ''}"
                   f"<a href='{painel}'>Ver todas as notas no painel →</a></p>") if notas else ""

    # conexões
    bloco_cx = ""
    if p["conexoes"]:
        lin = "".join(
            f"<tr><td class='f'><a href='/cofre-aberto-ms.html#aba=conexoes&amp;p={quote(c['empresa'])}'>{e(c['empresa'])}</a><small>{e(c['cnpj'])}</small></td>"
            f"<td>{len(c['outros'])} outro(s): {e(', '.join(o['nome'] for o in c['outros'][:3]))}{'…' if len(c['outros']) > 3 else ''}</td>"
            f"<td class='num'>{brl(c['meu'])}</td></tr>" for c in p["conexoes"])
        bloco_cx = (f"<h2>Fornecedores em comum com outros políticos</h2><p class='aviso'>Empresas que também receberam de outros "
                    f"pagadores públicos de MS. Um fornecedor em comum <strong>não indica irregularidade</strong> — postos, "
                    f"companhias aéreas e gráficas atendem muitos gabinetes.</p><div class='tabela-wrap'><table><thead><tr>"
                    f"<th>Empresa</th><th>Também pagaram</th><th class='num'>Pago por {e(p['nome'])}</th></tr></thead>"
                    f"<tbody>{lin}</tbody></table></div>")

    # links para outros do grupo
    outros = [o for o in irmaos if o is not p][:12]
    bloco_irmaos = ("<h2>Outros " + e(minusc(g["plural"]) if p["grupo"] in ("vereador", "estadual") else f"{minusc(g['plural'])} de {p['uf']}")
                    + "</h2><div class='lista'>" + "".join(f"<div><a href='{o['url']}'>{e(o['nome'])}</a> <span>{e(o['partido'] or '')}</span></div>" for o in outros)
                    + f"</div><p style='margin-top:10px'><a href='/{g['pasta']}/'>Ver todos os {e(minusc(g['plural']))} →</a></p>") if outros else ""

    iniciais = "".join(w[0] for w in p["nome"].split()[:2]).upper()
    img_html = f'<img src="{e(foto)}" alt="Foto de {e(p["nome"])}" width="96" height="96" loading="lazy" onerror="this.outerHTML=\'<div class=ini>{e(iniciais)}</div>\'"/>' if foto else f'<div class="ini">{e(iniciais)}</div>'
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Person", "name": p["nome"], "jobTitle": cargo, "image": (SITE + foto) if foto and foto.startswith("/") else foto,
         "affiliation": {"@type": "Organization", "name": p["partido"]} if p.get("partido") else None,
         "url": url_abs},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Início", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": g["plural"], "item": f"{SITE}/{g['pasta']}/"},
            {"@type": "ListItem", "position": 3, "name": p["nome"], "item": url_abs}]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": f"Quanto {p['nome']} gastou de {g['cota']} em {ANO}?",
                                             "acceptedAnswer": {"@type": "Answer", "text": desc.split(". Veja")[0] + "."}}]}]}
    # Câmara CG: divergência notas lidas x total declarado sempre visível na página
    bloco_conf = ""
    if p["grupo"] == "vereador":
        rev = carregar("camara_cg_revisao.json")
        rv = next((x for x in rev.get("vereadores") or [] if x.get("vereador") == p["nome"]), None)
        soma_notas = sum(float(x.get("valor") or 0) for x in p["notas"])
        if rv and total:
            cob = soma_notas / total * 100
            bloco_conf = (f"<p class='aviso'><b>Conferência das notas:</b> o total acima é o declarado no resumo "
                          f"dos PDFs de prestação de contas da Câmara. As {milhar(n)} notas lidas uma a uma somam "
                          f"{brl(soma_notas)} ({cob:.1f}% do declarado; Ato 027: {str(rv.get('cobertura027')).replace('.', ',')}%, "
                          f"Ato 028: {str(rv.get('cobertura028')).replace('.', ',')}%). "
                          + (f"{rv.get('itensRevisar')} item(ns) estão <b>não verificado</b> na dupla extração (texto + OCR) "
                             f"e a diferença fica visível, sem dizer qual número está certo. " if rv.get("itensRevisar") else
                             "A soma das notas confere com o declarado. ")
                          + f"Revisão de {data_br(str(rev.get('geradoEm'))[:10])}.</p>")
    fonte_data = carregar("status.json").get("ultimaAtualizacao", "")[:10]
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/{g['pasta']}/">{e(g['plural'])}</a> / {e(p['nome'])}</p>
<article>
<div class="perfil">{img_html}<div><h1>{e(p['nome'])}</h1>
<div class="cargo">{e(cargo)} · {e(p['partido'] or 'sem partido')}{f" · {e(p['nomeCompleto'])}" if p.get('nomeCompleto') else ''}</div>{f"<div class='cargo'><b>Fora de exercício: {e(p['situacaoExercicio'])}</b></div>" if p.get('situacaoExercicio') else ''}{f"<div class='cargo'>⏳ Aguardando a fonte: {e(p['aguardandoFonte'])}. O total é a soma das notas publicadas.</div>" if p.get('aguardandoFonte') else ''}{tm.aviso(p, _mandatos_de(p), _TRANS["reeleitos"].get((p["grupo"], p["nome"])), HOJE) if p.get("ms") and p["grupo"] in ("federal", "senador", "estadual") else ""}</div></div>
<p><strong>{e(p['nome'])}</strong> gastou <strong>{brl(total)}</strong> de {e(g['cota'])} em {ANO}{f", registrados em <strong>{milhar(n)}</strong> notas fiscais" if n else ""}.{var_txt}</p>
{nota_correcao(p)}{bloco_conf}<div class="resumo-grid">{resumo}</div>
<div class="acoes">
<a class="btn prim" href="{painel}">Ver detalhes no painel</a>
<a class="btn zap" href="{zap}" target="_blank" rel="noopener">💬 Compartilhar no WhatsApp</a>
{f'<a class="btn" href="{feed}">🔔 Seguir notas novas (RSS)</a>' if feed else ''}
{f'<a class="btn" href="{e(p["urlOficial"])}" target="_blank" rel="noopener">Fonte oficial ↗</a>' if p.get('urlOficial') else ''}
</div>
{bloco_equipe(p)}
{quanto_ganha(p['grupo'])}
{grafico(ev, ANO)}{bloco_verba_faltante_cg(p, ev)}
{bloco_cat}{bloco_conc}
{bloco_camara_cg(p)}{bloco_alems(p)}
{bloco_producao(p)}
{bloco_emendas(p)}{bloco_emendas_vereadores.bloco(p["nome"]) if p["grupo"]=="vereador" else ""}{bloco_diogrande.do_vereador(p["nome"]) if p["grupo"]=="vereador" else ""}
{tm.bloco_mandatos(_mandatos_de(p), _TRANS["reeleitos"].get((p["grupo"], p["nome"])), e) if p.get("ms") and p["grupo"] in ("federal", "senador", "estadual") else ""}
{tm.bloco_gastos(p["grupo"], _gastos_por_ano(p), g["cota"], brl, e) if p.get("ms") and p["grupo"] in ("federal", "senador", "estadual") else ""}
{bloco_patrimonio(p)}
{bloco_votacoes(p)}
{bloco_notas}
{bloco_sinais.bloco(p["nome"]) if p.get("ms") else ""}{bloco_cx}
{bloco_irmaos}
<h2>Como citar</h2>
<div class="citar">COFRE ABERTO MS. <i>{e(p['nome'])} ({e(cargo)}): gastos de {e(g['cota'])} em {ANO}</i>. Fonte dos dados: {e(FONTE_OFICIAL[p['grupo']])}. Coletados em {data_br(fonte_data)}. Disponível em: {e(url_abs)}. Acesso em: {data_br(HOJE.isoformat())}.</div>
<p style="margin-top:14px;font-size:.78rem">Dados públicos de {e(g['cota'])}, coletados automaticamente das fontes oficiais — <a href="/metodologia.html">veja a metodologia, as limitações de cada fonte e como baixar os dados</a>. Encontrou um erro? <a href="/metodologia.html#correcoes">Envie uma correção</a>. Última coleta: {data_br(fonte_data)}.</p>
</article>
"""
    if p["grupo"] == "vereador":  # 26/12/2026: página padronizada com seções fixas (aprovado pelo dono em 26/12/2026)
        corpo = corpo_vereador_cg(p, g, cargo, img_html, total, n, var_txt, resumo, painel, zap, feed, ev, bloco_conf, bloco_cat,
                                  bloco_conc, bloco_notas, bloco_cx, bloco_irmaos, fonte_data)
        jsonld["@graph"][1]["itemListElement"][1] = {"@type": "ListItem", "position": 2, "name": "Câmara Municipal de Campo Grande",
                                                     "item": SITE + "/camara-municipal/campo-grande/"}
    imagem = foto
    if p.get("uf") == "MS":  # cartão de compartilhamento com o número principal (só os parlamentares de MS)
        imagem = cartao(f"{p['grupo']}-{p['slug']}", p["nome"], f"{cargo} · {p['partido'] or 'sem partido'}", brl(total).split(",")[0],
                        f"de {g['cota']} em {ANO}", foto if foto and foto.startswith("/fotos/") else None)
    return cabecalho(titulo, desc, p["url"], imagem, jsonld,
                     voltar_para="/camara-municipal/campo-grande/" if g["pasta"] == "vereador" else None) + corpo + RODAPE


_RANKING_CG = None
SECOES_VEREADOR = list(lp.MODELO_POLITICO)  # modelo único de seções (layout aprovado pelo dono em 27/12/2026)
CSS_SECOES = ("<style>.secnav{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 18px}.secnav a{font-size:.8rem;padding:5px 10px;border:1px solid var(--border);"
              "border-radius:999px;color:var(--ink)!important;text-decoration:none!important}.sec{border-top:1px solid var(--border);padding-top:6px;margin-top:22px}"
              ".nv{color:#9aa0a6;font-style:italic}</style>")


def ranking_cg():
    """Custo médio mensal, pontos e posição de cada vereador de CG (o mesmo cálculo da página de atividade)."""
    global _RANKING_CG
    if _RANKING_CG is None:
        import gerar_atividade_vereadores_cg as ga
        d = carregar("atividade_vereadores_cg.json")
        cfg = json.load(open(ga.CONFIG, encoding="utf-8"))
        _, rk = ga.montar(d, cfg)
        rk = {("Papy" if x["nome"].startswith("Papy") else x["nome"]): x for x in rk}
        pos = {n: i + 1 for i, n in enumerate(sorted(rk, key=lambda n: -rk[n]["pontos"]))}
        rpp = {n: i + 1 for i, n in enumerate(sorted(rk, key=lambda n: rk[n]["rpp"]))}
        dpv = {("Papy" if k.startswith("Papy") else k): v for k, v in d["diarias_portal"]["por_vereador"].items()}
        _RANKING_CG = (rk, pos, rpp, dpv)
    return _RANKING_CG


_GRUPO_CG = None


def grupo_cg():
    """Números principais dos 29 vereadores de CG, para a comparação com a média do grupo (layout aprovado pelo dono em 27/12/2026)."""
    global _GRUPO_CG
    if _GRUPO_CG is None:
        rk, _, _, dpv = ranking_cg()
        cm = carregar("camara_municipal.json")
        g = {}
        for v in cm.get("vereadores") or []:
            n = v["nome"]
            r = rk.get(n)
            if not r:
                continue
            d = dpv.get(n) or {}
            g[n] = {"gab": float((v.get("gabinete") or {}).get("gastoPessoalMensal") or 0), "custo": r["custo"],
                    "verba": r["b"]["verba_jan_set_2026"], "servidores": len((v.get("gabinete") or {}).get("equipe") or []),
                    "diarias": sum(float((d.get(a) or {}).get("pago", 0)) for a in ("2025", "2026")), "partido": v.get("partido")}
        _GRUPO_CG = g
    return _GRUPO_CG


def _h2_para_h3(h):
    h = re.sub(r"<h2(\b[^>]*)>", lambda m: "<h3" + re.sub(r"\s+id=['\"][^'\"]*['\"]", "", m.group(1)) + ">", h)  # id fica na seção
    return h.replace("</h2>", "</h3>")


def cartoes_compartilhar_cg(p, cargo, numeros, ref_txt, fonte_data):
    """Cartão 1080×1350 do vereador e um por sinal de atenção (sem CPF, sem nome de servidor, sem matrícula, sem nome de empresa)."""
    foto = foto_publica(p["grupo"], p["slug"], p.get("foto"))
    foto = foto if foto and foto.startswith("/fotos/") else None
    rod = f"Dados de {data_br(fonte_data)} · Fonte: Câmara Municipal de Campo Grande (folha de {ref_txt}, verba, portal) e atas"
    link = f"cofreabertoms.com.br{p['url'].rstrip('/')}"
    sl = _selo_icp.selo_base("camara")
    img = cartao_vertical(f"vereador-{p['slug']}", p["nome"], f"{cargo} · {p['partido'] or 'sem partido'}", numeros, rod, link, foto, selo_icp=sl)
    sin = []
    for k, s_ in enumerate(sorted(bloco_sinais.do_parlamentar(p["nome"]), key=lambda s_: (s_.get("nivel") != "forte", -(s_.get("valor") or 0))), 1):
        nums = [(brl(s_["valor"]) if s_.get("valor") else "—", s_.get("rotulo") or "sinal de atenção",
                 "Regra automática da auditoria do Cofre sobre dados públicos")] + list(numeros[:2])
        sin.append(cartao_vertical(f"sinal-vereador-{p['slug']}-{k}", p["nome"], f"{cargo} · {p['partido'] or 'sem partido'}", nums,
                                   f"Sinal de atenção não é acusação: pode haver explicação legítima. Dados de {data_br(fonte_data)}.",
                                   link + "#sinais", foto,
                                   selo="Sinal de atenção · nível " + ("alto" if s_.get("nivel") == "forte" else "médio"), selo_icp=sl))
    return img, sin


def corpo_vereador_cg(p, g, cargo, img_html, total, n, var_txt, resumo, painel, zap, feed, ev, bloco_conf, bloco_cat, bloco_conc,
                      bloco_notas, bloco_cx, bloco_irmaos, fonte_data):
    """Vereador de CG no modelo único de seções (lp.MODELO_POLITICO; layout aprovado pelo dono em 27/12/2026): frase-resumo gerada dos dados,
    números principais com comparação com a média dos 29, cores fixas, avisos recolhidos no fim e botão Compartilhar. Campo sem dado fica
    "não verificado" com motivo; honraria é só exibição e não conta ponto (decisão do dono de 25/12/2026)."""
    rk, pos, pos_rpp, dpv = ranking_cg()
    G = grupo_cg()
    me = G.get(p["nome"]) or {}
    r = rk.get(p["nome"])
    eq = (p.get("gabinete") or {}).get("equipe") or []
    nd = sum(1 for x in eq if x.get("desligadoEm"))
    ref = carregar("camara_municipal.json").get("referenciaPessoal") or "novembro/2026"
    ref_c = f"{ref[:3]}/{ref[-4:]}"
    dec = lambda x: str(round(x, 1)).replace(".", ",")
    VER = "vereadores"
    col = lambda k: [x[k] for x in G.values()]
    nome_completo = (" · " + e(p["nomeCompleto"])) if p.get("nomeCompleto") else ""
    _t, _papel = suplencia.troca_de(p["nome"], "vereador-cg")
    _sup = suplencia.linha_topo(p["nome"], _hoje_cg(), "vereador-cg", link_nova=((_t or {}).get("sai") or {}).get("linkNova"))
    perfil = (f"<div class=\"perfil\">{img_html}<div><h1>{e(p['nome'])}</h1><div class=\"cargo\">{e(cargo)} · {e(p['partido'] or 'sem partido')}"
              f"{nome_completo}</div>" + (f"<div class=\"cargo\"><b>{_sup}</b></div>" if _sup else "") + "</div></div>")
    # ---- frase-resumo e números principais (sempre gerados dos dados)
    if me:
        pg = lp.posicao(me["gab"], col("gab"))
        fr = lp.frase(f"O gabinete de <strong>{e(p['nome'])}</strong> custou <strong>{brl(me['gab'])}</strong> em {e(ref)}, "
                      f"{lp.ordinal_maior(pg, len(G))} entre os {len(G)} vereadores de Campo Grande.")
        nums = [(brl(me["gab"]), f"folha do gabinete em {ref_c}", lp.comparacao(me["gab"], col("gab"), VER)),
                (brl(me["custo"]), "custo médio mensal para a cidade", lp.comparacao(me["custo"], col("custo"), VER)),
                (brl(me["verba"]), "verba indenizatória jan–set/2026", lp.comparacao(me["verba"], col("verba"), VER)),
                (str(me["servidores"]), f"servidores pagos no gabinete em {ref_c}", lp.comparacao(me["servidores"], col("servidores"), VER))]
        kp = lp.kpis(nums)
    else:
        fr = lp.frase(f"{e(p['nome'])}: números do gabinete {lp.nv('Vereador fora da folha e do ranking da Câmara de 11/2026.')}.")
        nums, kp = [], ""
    img_comp, img_sinais = cartoes_compartilhar_cg(p, cargo, [(v, rr, re.sub('<[^>]+>', '', c_)) for v, rr, c_ in nums], ref_c, fonte_data)
    url_abs = SITE + p["url"]
    comp = lp.botao_compartilhar(img_comp, url_abs, f"{p['nome']} ({cargo}): custo do gabinete e gastos, com a média dos 29 vereadores.",
                                 chave=p["slug"]) if img_comp else ""
    acoes = (f"<div class=\"acoes\">{comp}<a class=\"btn prim\" href=\"{painel}\">Ver detalhes no painel</a>"
             + (f'<a class="btn" href="{feed}">🔔 Seguir notas novas (RSS)</a>' if feed else '')
             + (f'<a class="btn" href="{e(p["urlOficial"])}" target="_blank" rel="noopener">Fonte oficial ↗</a>' if p.get('urlOficial') else '') + "</div>")
    S = {}
    S["resumo"] = (f"<p>{pos[p['nome']]}º de 29 em pontos no ranking de atividade · {pos_rpp[p['nome']]}º de 29 em R$ por ponto "
                        "(menor custo por ponto primeiro).</p>" if r else "<p></p>")
    if r:
        S["custo"] = tabela_simples(["Parte do custo médio mensal", "Valor"], [
            ("Subsídio", brl(r["sub"])), ("Verba indenizatória (média jan–set/2026)", brl(r["ver"])), (f"Folha do gabinete ({ref})", brl(r["gab"])),
            ("Diárias (média jan/2025–nov/2026)", brl(r["dia"])), ("<b>Total</b>", f"<b>{brl(r['custo'])}</b>")]) + quanto_ganha(p["grupo"])
    else:
        S["custo"] = f"<p>Custo médio mensal: {lp.nv('Sem folha do gabinete nem verba na base da Câmara para este nome.')}.</p>" + quanto_ganha(p["grupo"])
    S["equipe"] = bloco_equipe(p) or f"<p>{lp.nv('A folha da Câmara não traz servidores neste gabinete.')}</p>"
    gasto_txt = (f"<p><strong>{e(p['nome'])}</strong> gastou <strong>{brl(total)}</strong> de {e(g['cota'])} em {ANO}"
                 f"{f', registrados em <strong>{milhar(n)}</strong> notas fiscais' if n else ''}.{var_txt}</p>")
    S["gastos"] = (gasto_txt + nota_correcao(p) + f"<div class=\"resumo-grid\">{resumo}</div>" + grafico(ev, ANO) + bloco_verba_faltante_cg(p, ev)
                   + bloco_conf + bloco_cat + bloco_conc + bloco_notas + bloco_cx)
    d = dpv.get(p["nome"]) or {}
    S["diarias"] = (tabela_simples(["Ano", "Diárias", "Pago"], [
        (a, str(int((d.get(a) or {}).get("quantidade", 0))) if float((d.get(a) or {}).get("quantidade", 0)).is_integer() else dec((d.get(a) or {}).get("quantidade", 0)),
         brl((d.get(a) or {}).get("pago", 0))) for a in ("2025", "2026")])
        + (f"<p>Diárias 2025–2026: {lp.comparacao(me['diarias'], col('diarias'), VER)}.</p>" if me else "")
        + f"<p>Destino e motivo de cada viagem: {lp.nv('O portal novo da Câmara ainda não publica destino e motivo por diária.')}.</p>"
        "<p class='aviso'>Portal novo da Câmara de Campo Grande. Destino e motivo de cada viagem ainda não estão publicados aqui.</p>")
    _nota_ant = suplencia.nota_emendas_antecessor(p["nome"], _hoje_cg().year, "vereador-cg")  # suplente: emendas do antecessor
    S["emendas"] = ((f"<p class=\"nota\">{e(_nota_ant)}</p>" if _nota_ant else "")
                    + bloco_emendas(p) + bloco_emendas_vereadores.bloco(p["nome"]) + emendas_pagas_cg.metodo(e))
    if r:
        b = r["b"]
        atv = tabela_simples(["Item", "2025–2026"], [("Leis (participação)", b["leis_particip"]), ("Projetos de lei", b["projetos_particip"]),
                             ("Indicações", milhar(b["indicacoes_2025"] + b["indicacoes_2026"])), ("Moções (congratulação, pesar, demais)", sum(b["mocoes"].values())),
                             ("Pontos no ranking", f"{dec(r['pontos'])} ({pos[p['nome']]}º)"), ("R$ por ponto", f"{brl(r['rpp'])} ({pos_rpp[p['nome']]}º)")])
    else:
        atv = f"<p>{lp.nv('Nome fora do ranking de atividade (atas 2025–2026).')}</p>"
    S["atividade"] = (atv + requerimentos_cg.nota_pagina(p["nome"], e)  # notas dos requerimentos (dono, 31/12/2026)
                      + "<p><a href='/camara-municipal/campo-grande/atividade/'>Método, leis item a item e ranking completo →</a></p>"
                      + bloco_producao(p) + bloco_votacoes(p) + bloco_diogrande.do_vereador(p["nome"])
                      + f"<p>Mesa Diretora, comissões e licenças: {lp.nv('Dependem dos atos da Parte II do DIOGRANDE, ainda sem classificação completa.')}.</p>")
    S["presenca"] = (f"<p>Presença e voto nominal por sessão: {lp.nv('A Câmara não publica presença nem voto nominal por sessão; pedido de acesso à informação pronto.')}.</p>")
    S["patrimonio"] = bloco_patrimonio(p) or f"<p>{lp.nv('Sem declaração de bens deste nome na base do TSE.')}</p>"
    sin = bloco_sinais.bloco(p["nome"]) if p.get("ms") else ""
    if sin:
        partes = sin.split("<div class='cartao-sinal'")  # botão Compartilhar em cada alerta, sempre como "sinal de atenção"
        for k, im in enumerate(img_sinais, 1):
            if k >= len(partes) or not im:
                continue
            q = partes[k]
            a_ = q.find("Explicação inocente possível")
            f_ = q.find("</p>", a_) + 4 if a_ >= 0 else -1
            if f_ > 3:
                bt = lp.botao_compartilhar(im, url_abs + "#sinais", f"Sinal de atenção (não é acusação) na página de {p['nome']}:",
                                           rotulo="Compartilhar este sinal", chave=f"{p['slug']}-s{k}")
                partes[k] = q[:f_] + f"<p style='margin:8px 0 0'>{bt}</p>" + q[f_:]
        sin = "<div class='cartao-sinal'".join(partes)
        sin = sin.replace("#f5c842", lp.COR_SINAL)
        sin = sin.replace(">Sinal forte · ", ">Sinal de atenção · nível alto · ").replace(">Sinal médio · ", ">Sinal de atenção · nível médio · ")  # vermelho = sinal de atenção (forte e médio), nenhuma outra cor
        S["sinais"] = "<p class='st-sinal' style='font-weight:600'>Sinal de atenção não é acusação: são cruzamentos automáticos; pode haver explicação legítima.</p>" + sin
    else:
        S["sinais"] = "<p>Nenhum sinal de atenção nas regras automáticas da auditoria do Cofre para este nome.</p>"
    S["condenacoes"] = (f"<p>{lp.nv('A base de condenações ligadas ao cargo (CNJ, TCE-MS e TSE) ainda não foi coletada.')} Entram só condenações ligadas ao "
                        "cargo, de fonte oficial: improbidade administrativa (cadastro oficial do CNJ), contas julgadas irregulares pelo TCE-MS e "
                        "inelegibilidade registrada no TSE. Não entram contagem de processos, processo em andamento, processo pessoal nem operação policial.</p>")
    S["honrarias"] = honrarias_cg.bloco(p["nome"], e)
    secoes = [(i, t, _h2_para_h3(S.get(i, f"<p>{lp.nv('Seção ainda sem base coletada.')}</p>"))) for i, t in lp.MODELO_POLITICO if i != "fontes"]
    secoes, avisos, curtas = lp.recolher(secoes)
    lai = ("<details><summary><b>LAI pronta</b> — presença, votos, diárias e pago das emendas</summary><p>Com fundamento no art. 5º, XXXIII, "
           "da Constituição e nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, solicito: 1) atas e listas de presença das sessões de 2025 e 2026; "
           "2) registros do painel de votação nominal por matéria; 3) diárias pagas por vereador em 2025 e 2026, com destino, motivo e valor; "
           "4) composição vigente da Mesa Diretora e das comissões; 5) licenças e afastamentos de vereadores em 2025 e 2026; 6) o valor pago de "
           "cada emenda de vereador de 2026, item a item. Formato aberto ou link direto. Prazo legal: 20 dias, prorrogável por 10.</p></details>")
    fontes = (lp.bloco_detalhes(avisos, lai)
              + f"<h3>Como citar</h3><div class=\"citar\">COFRE ABERTO MS. <i>{e(p['nome'])} ({e(cargo)}): gastos de {e(g['cota'])} em {ANO}</i>. "
              f"Fonte dos dados: {e(FONTE_OFICIAL[p['grupo']])}. Coletados em {data_br(fonte_data)}. Disponível em: {url_abs}</div>"
              "<p style=\"margin-top:14px;font-size:.78rem\">Folha e portal de transparência da Câmara Municipal de Campo Grande (verba, folha, despesas, diárias, "
              "duodécimo), atas e DIOGRANDE (atividade), TSE (eleição de 2024 e bens). Média = média simples dos 29 vereadores; posição de cima para baixo "
              "(1º = maior valor). Sem CPF nem matrícula — <a href=\"/metodologia.html\">veja a metodologia</a>.</p>" + bloco_irmaos)
    secoes.append(("fontes", "Fontes, avisos e metodologia", fontes))
    c = CSS_SECOES + lp.CSS + ("<p class=\"breadcrumb\"><a href=\"/\">Início</a> / <a href=\"/camara-municipal/campo-grande/\">Câmara de Campo Grande</a> / "
                               + e(p["nome"]) + "</p><article class='modelo-politico'>")
    c += perfil + fr + kp + "".join(curtas) + lp.legenda() + "<nav class='secnav'>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t, _ in secoes) + "</nav>"
    for i, t, h in secoes:
        c += f"<section class='sec' id='{i}' data-secao='{i}'>" + ("" if i == "resumo" else f"<h2>{e(t)}</h2>") + h + (acoes if i == "resumo" else "") + "</section>"
    return c + "</article>" + lp.JS_COMPARTILHAR


def tabela_simples(cab, linhas):
    num = lambda i: " class='num'" if i else ""
    th = "".join(f"<th{num(i)}>{e(x)}</th>" for i, x in enumerate(cab))
    return ("<div class='tabela-wrap'><table><thead><tr>" + th + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td{num(i)}>{x}</td>" for i, x in enumerate(l)) + "</tr>" for l in linhas)
            + "</tbody></table></div>")


_PRODUCAO = None


def quanto_ganha(grupo):
    """04/12/2026 (SEO, dono): link para a página de salário do cargo, com o número dos dados (páginas de pergunta)."""
    if grupo == "vereador":
        v = (carregar("camara_municipal.json").get("vereadores") or [{}])[0]
        sal, perg, url = v.get("salarioBase"), "Quanto ganha um vereador de Campo Grande?", "/camara-municipal/campo-grande/"
    elif grupo == "estadual":
        v = (carregar("deputados_estaduais_ms.json").get("vereadores") or [{}])[0]
        sal, perg, url = v.get("salarioBase"), "Quanto ganha um deputado estadual de MS?", "/perguntas/quanto-ganha-um-deputado-estadual-de-ms/"
    elif grupo == "federal":
        v = (carregar("deputados_federais_ms.json").get("deputados") or [{}])[0]
        sal, perg, url = v.get("salarioBase"), "Quanto ganha um deputado federal?", "/perguntas/quanto-ganha-um-deputado-federal/"
    else:
        sal = carregar("stf.json").get("subsidio") or carregar("supersalarios.json").get("teto")
        perg, url = "Quanto ganha um senador?", "/perguntas/quanto-ganha-um-senador/"
    if not sal:
        return ""
    return f"<p class='quanto-ganha' style='margin:14px 0'><a href='{url}'>{e(perg)} {brl(float(sal))} por mês em {ANO} →</a></p>"


def bloco_producao(p):
    """Deputados federais e senadores de MS: projetos apresentados e leis (dados/producao_legislativa.json)."""
    global _PRODUCAO
    if _PRODUCAO is None:
        _PRODUCAO = {(x["grupo"], x["nome"]): x for x in carregar("producao_legislativa.json").get("parlamentares") or []}
    x = _PRODUCAO.get((p.get("grupo"), p.get("nome")))
    if not x:
        return ""

    def li(i, norma):
        em = i["ementa"] if len(i["ementa"]) <= 220 else i["ementa"][:220] + "…"
        extra = f" ({e(i['norma'])})" if norma and i.get("norma") else ""
        return f"<li><a href='{i['link']}' target='_blank' rel='noopener'><b>{e(i['sigla'])}</b></a> — {e(em)}{extra}</li>"
    leis = "".join(li(i, True) for i in x["listaLeis"])
    rec = "".join(li(i, False) for i in (x.get("todos") or x["recentes"]) if i.get("principal", True))
    casa = "do Senado Federal" if x["grupo"] == "senador" else "da Câmara dos Deputados"
    return (f"<h2>Projetos e leis (desde fevereiro de 2023)</h2><p>{e(p['nome'])} apresentou <b>{x['projetosPrincipal']} projetos como autor principal</b> "
            f"(projetos de lei, de lei complementar, de emenda à Constituição e de decreto legislativo) e foi coautor de mais {x['projetos'] - x['projetosPrincipal']}. "
            f"<b>{x['leis']}</b> desses projetos já viraram lei ({x['leisPrincipal']} como autor principal). Também apresentou {x['requerimentos']} requerimentos. "
            f"Fonte: dados abertos {casa}. Quantidade de projetos não mede qualidade do mandato.</p>"
            + (f"<h3>Projetos que viraram lei</h3><ul>{leis}</ul>" if leis else "")
            + (f"<details><summary>Todos os {x['projetosPrincipal']} projetos como autor principal</summary><ul>{rec}</ul></details>" if rec else ""))


def bloco_camara_cg(p):
    """Câmara CG: diárias, trabalho legislativo, Mesa/comissões/licenças, presença/votos e pago das emendas.
    O que a fonte não publica fica 'não verificado' com motivo e LAI pronta — nunca zero nem inferência."""
    if p["grupo"] != "vereador":
        return ""
    cm = carregar("camara_municipal.json")
    d = cm.get("diarias") or {}
    if d.get("registros"):
        fav = [f for f in d.get("favorecidos") or [] if norm_nome(f.get("nome")) == norm_nome(p["nome"])]
        diarias = (f"<p>Diárias pagas a {e(p['nome'])} em {d.get('ano')}: <b>{brl(sum(f['valor'] for f in fav))}</b> "
                   f"em {sum(f['quantidade'] for f in fav)} registro(s) do portal.</p>") if fav else \
            f"<p>Nenhuma diária em nome de {e(p['nome'])} nos {d.get('registros')} registros de {d.get('ano')} do portal.</p>"
    else:
        diarias = (f"<p><b>Diárias: não verificado.</b> O portal da Câmara devolveu lista vazia de diárias de "
                   f"{d.get('ano')} (conferido em {e(data_br(str(d.get('verificadoEm') or '')[:10]))}); lista vazia não prova "
                   f"que não houve pagamento. <a href='{e((d.get('fonte') or '').split(' ')[0])}' target='_blank' rel='noopener noreferrer'>Fonte oficial ↗</a></p>")
    lai = ("<details><summary><b>LAI pronta</b> — presença, votos, diárias e pago das emendas</summary><p>Com fundamento no art. 5º, XXXIII, "
           "da Constituição e nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, solicito: 1) atas e listas de presença das sessões de 2025 e 2026; "
           "2) registros do painel de votação nominal por matéria, indicando as votações simbólicas; 3) diárias pagas por vereador em 2025 e 2026, "
           "com destino, motivo e valor; 4) composição vigente da Mesa Diretora e das comissões, com os atos de designação; 5) licenças e afastamentos "
           "de vereadores em 2025 e 2026, com período e suplente convocado; 6) o valor pago de cada emenda de vereador de 2026, item a item; "
           "7) exportação ou API pública do Legis com proposições, autores, tramitação e situação. Formato aberto ou link direto. "
           "Prazo legal: 20 dias, prorrogável por 10.</p></details>")
    return ("<h2>Diárias, presença e votos</h2>" + diarias +
            "<p><b>Presença e votos: não verificado.</b> Não há ata, lista de presença nem painel de votação nominal publicados em formato "
            "coletável; pauta e notícia da sessão não dizem quem estava nem como votou.</p>"
            "<h2>Trabalho legislativo</h2><p><b>Projetos, leis e indicações: não verificado</b> nesta página — a coleta do "
            "<a href='https://legis.camara.ms.gov.br/' target='_blank' rel='noopener'>Legis da Câmara ↗</a> ainda não fecha autor, situação e "
            "tramitação um a um, e indicação não é obra executada nem resposta da Prefeitura.</p>"
            "<p><b>Mesa Diretora, comissões e licenças: não verificado</b> — dependem dos atos da Parte II do DIOGRANDE, ainda sem classificação "
            "completa; sem ato localizado, nada é copiado de notícia ou Wikipédia.</p>"
            "<p><b>Pago das emendas: não verificado</b> — a fonte publica o indicado, não o pago item a item.</p>" + lai)


def bloco_alems(p):
    """Deputados estaduais: diárias, presença/votos, projetos, contratos,
    comissões/Mesa/licenças. Fonte oficial ou 'não verificado' com motivo e
    LAI pronta — nunca zero nem inferência (autorizado pelo dono em 19/12/2026,
    prévia antes de publicar). Bens TSE já têm bloco próprio (patrimônio)."""
    if p["grupo"] != "estadual":
        return ""
    serv = carregar("alems_servidores.json") or {}
    diar = (serv.get("diarias") or {}).get(str(ANO)) or {}
    if diar.get("mesesSemDiarias") == 12 and not diar.get("totalEncontrado"):
        diarias = (f"<p><b>Diárias em {ANO}: não verificado.</b> A consulta oficial de diárias da ALEMS "
                   f"informa “não houve despesa com a concessão de diárias” nos 12 meses de {ANO} "
                   f"(conferido em 19/12/2026); lista vazia da Casa inteira não prova que não houve "
                   f"pagamento a {e(p['nome'])} nem separa deputado de servidor. "
                   f"<a href='https://transparencia2.al.ms.gov.br/consulta-diarias' target='_blank' rel='noopener'>Fonte oficial ↗</a></p>")
    else:
        diarias = (f"<p><b>Diárias em {ANO}: não verificado</b> por deputado — a consulta oficial não "
                   f"separa o favorecido nesta coleta. "
                   f"<a href='https://transparencia2.al.ms.gov.br/consulta-diarias' target='_blank' rel='noopener'>Fonte oficial ↗</a></p>")
    lai = ("<details><summary><b>LAI pronta</b> — presença, votos, projetos, diárias, comissões e licenças</summary><p>"
           "Com fundamento no art. 5º, XXXIII, da Constituição e nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, "
           "solicito, só de 2026: 1) atas e listas de presença das sessões plenárias e das comissões, por deputado; "
           "2) registros do painel de votação nominal por matéria e por deputado, indicando as votações simbólicas; "
           "3) proposições por autor (projeto de lei, complementar, emenda à Constituição, decreto legislativo, "
           "resolução, requerimento e indicação), com tramitação e situação, em formato aberto ou API; "
           "4) diárias, passagens e viagens pagas por deputado, com destino, motivo e valor; "
           "5) composição vigente da Mesa Diretora e das comissões permanentes e temporárias, com os atos de designação; "
           "6) licenças e afastamentos de deputados, com período, motivo e suplente convocado; "
           "7) contratos vigentes da ALEMS com empresa, CNPJ, objeto, valor e vigência, em formato aberto. "
           "Item inexistente: informar expressamente. Formato aberto (CSV/XLSX) ou link direto. "
           "Prazo legal: 20 dias, prorrogável por 10.</p></details>")
    return ("<h2 id='alems-fiscalizacao'>Diárias, presença e votos</h2>" + diarias +
            "<p><b>Presença e votos: não verificado</b> por deputado. A ata da sessão publicada no "
            "<a href='/diario-oficial-alems/'>Diário Oficial da ALEMS</a> registra a existência de número legal e o "
            "resultado das votações, inclusive nominais, mas não publica a lista de presença nem o voto de cada "
            "deputado em formato coletável; pauta e notícia da sessão não dizem quem estava nem como votou.</p>"
            "<h2>Trabalho legislativo</h2><p><b>Projetos, leis e indicações: não verificado</b> nesta página — a "
            "consulta oficial de proposições da ALEMS (SGPL) ainda não fecha autor, situação e tramitação um a um "
            "nesta coleta, e indicação não é obra executada nem resposta do Governo. "
            "<a href='https://sgpl.consulta.al.ms.gov.br/sgpl-publico/' target='_blank' rel='noopener'>Consulta oficial de proposições (SGPL) ↗</a></p>"
            "<p><b>Contratos da Casa:</b> extratos de contrato e termo aditivo publicados no Diário entram na "
            "<a href='/diario-oficial-alems/'>página do Diário Oficial da ALEMS</a>, com link para a página exata do "
            "PDF oficial; contrato sem extrato localizado fica não verificado, sem valor inventado.</p>"
            "<p><b>Mesa Diretora</b> (página oficial da ALEMS, conferida em 19/12/2026; a fonte não traz partido "
            "nem período): Gerson Claro, presidente; Renato Câmara, 1º vice; Zé Teixeira, 2º vice; Mara Caseiro, "
            "3ª vice; Paulo Corrêa, 1º secretário; Pedro Kemp, 2º secretário; Lucas de Lima, 3º secretário. "
            "<a href='https://al.ms.gov.br/MesaDiretora' target='_blank' rel='noopener'>Fonte oficial ↗</a></p>"
            "<p><b>Comissões: não verificado</b> por deputado nesta página — a ALEMS lista 18 comissões permanentes "
            "e as temporárias, mas a composição detalhada e o histórico de trocas ainda não foram coletados página "
            "a página. <a href='https://al.ms.gov.br/Paginas/9/comissoes' target='_blank' rel='noopener'>Comissões na fonte oficial ↗</a></p>"
            "<p><b>Licenças e afastamentos: não verificado</b> como lista consolidada — os atos saem avulsos no "
            "Diário Oficial da ALEMS, sem lista única de titular, motivo, período e suplente convocado.</p>"
            "<p><b>Bens declarados:</b> no bloco “Patrimônio declarado ao TSE” desta página, quando a candidatura "
            "está na base coletada; sem registro casado, fica não verificado.</p>" + lai)


def bloco_equipe(p):
    """Vereadores de CG: servidores lotados no gabinete (folha da Câmara)."""
    eq = (p.get("gabinete") or {}).get("equipe") or []
    if p.get("grupo") != "vereador" or not eq:
        return ""
    cm = carregar("camara_municipal.json")
    ref = cm.get("referenciaPessoal") or ""
    nv = (cm.get("gabinetesFonte") or {}).get("naoVerificado")
    aviso_nv = (f"<p class='aviso'><small><b>Divergência na fonte / composição atual não verificada:</b> {e(nv)} (conferido em "
                f"{e(data_br((cm.get('gabinetesFonte') or {}).get('conferidoEm') or ''))}). Nome, cargo e salário da equipe conforme a folha de "
                f"{e(ref)} como a Câmara publicava então, com o gabinete de cada servidor. A folha republicada não informa mais o gabinete "
                "(conferido em 19/12/2026); a composição atual fica não verificada até a fonte voltar a separar. Nota de 19/12/2026.</small></p>") if nv else ""
    tem_v = any(x.get("bruto") is not None for x in eq)
    def vinc(x):
        return "".join(f"<br><small style='color:{'#777' if o.get('cessao') else '#c98500'};font-weight:600'>"
                       + ("Também na folha (provável cessão)" if o.get("cessao") else "⚠ Outro vínculo público")
                       + f": {e(o.get('orgao') or '')} — {e(o.get('cargo') or '')}</small>" for o in x.get("outroVinculo") or [])
    nota = (" <b>Outro vínculo público</b>: o mesmo nome completo (único em cada folha) aparece também na folha do Governo de MS ou da "
            "Assembleia As folhas não publicam CPF, então pode ser homônimo; acumular cargos é permitido em alguns casos (CF, art. 37, XVI) "
            "e servidor cedido à Câmara é cessão, não acúmulo. É sinal de atenção, não acusação.") if any(x.get("outroVinculo") for x in eq) else ""
    # Nome do servidor do gabinete: autorizado pelo dono via WhatsApp em 19/12 16h58, só nesta página,
    # sem CPF nem matrícula. Sem nome na folha coletada, fica "não verificado" com o motivo.
    tem_nome = any(x.get("nome") for x in eq)
    composicao = (cm.get("gabinetesFonte") or {}).get("composicao")
    if nv and composicao:  # 26/12/2026 (decisão do dono de 25/12/2026): nomes da folha 11/2026 com "local de trabalho"
        aviso_nv = (f"<p class='aviso'><small><b>De onde vem a equipe:</b> {e(composicao)}. A folha republicada pela Câmara não informa mais "
                    f"o gabinete (conferido em {e(data_br((cm.get('gabinetesFonte') or {}).get('conferidoEm') or ''))}); a composição atual fica "
                    "não verificada até a fonte voltar a separar.</small></p>")
    elif nv and tem_nome:
        cm_todos = [x for v in cm.get("vereadores") or [] for x in (v.get("gabinete") or {}).get("equipe") or []]
        aviso_nv = aviso_nv.replace("</small></p>", f" Nome restaurado só onde o casamento cargo/bruto/gabinete é único "
                                    f"({sum(1 for x in cm_todos if x.get('nome'))} de {len(cm_todos)}); o restante fica nome não verificado, "
                                    "sem gabinete inventado.</small></p>")
    cont = (p.get("gabinete") or {}).get("notaLotacao")
    aviso_cont = f"<p class='correcao'><b>{e(cont)}</b></p>" if cont else ""
    desl = lambda x: (f"<br><small style='color:#c98500;font-weight:600'>desligado em {e(x['desligadoEm'])}</small>"
                      if x.get("desligadoEm") else "")
    lin = "".join((f"<tr><td>{e(x.get('nome') or 'não verificado')}{desl(x)}</td>" if tem_nome else "<tr>")
                  + f"<td>{e(x.get('cargo') or '—')}{vinc(x)}</td>"
                  + (f"<td class='num'>{brl(x['bruto'])}</td>" if tem_v else "") + "</tr>" for x in eq)
    n_desl = sum(1 for x in eq if x.get("desligadoEm"))
    datas = sorted({x["desligadoEm"] for x in eq if x.get("desligadoEm")})
    cab = (f"{len(eq)} servidores pagos em {e(ref)}" + (f" ({len(eq) - n_desl} ativos; {n_desl} desligado{'s' if n_desl > 1 else ''} em "
           f"{' e '.join(datas)})" if n_desl else "")) if composicao else f"{len(eq)} servidores"
    return (f"<h2>Equipe do gabinete: {cab}</h2><p>Servidores lotados no gabinete de {e(p['nome'])} na folha de {e(ref)}, segundo o Portal da "
            f"Transparência da Câmara Municipal de Campo Grande (campo \"local de trabalho\"). Se o vereador é da Mesa Diretora, parte da equipe pode atender à Mesa.{nota}</p>{aviso_cont}{aviso_nv}"
            f"<details open><summary>{'Nome, cargo e salário de cada servidor' if tem_nome else 'Cargo e salário de cada servidor — nome não verificado: a folha coletada não traz nome ligado ao gabinete'}</summary><div class='tabela-wrap' style='margin-top:8px'><table><thead><tr>"
            + ("<th>Nome</th>" if tem_nome else "") + "<th>Cargo</th>"
            + ("<th class='num'>Bruto no mês</th>" if tem_v else "") + f"</tr></thead><tbody>{lin}</tbody></table></div></details>")


def indice(grupo, lst):
    g = GRUPOS[grupo]
    url = f"/{g['pasta']}/"
    if grupo in ("federal", "senador"):  # o número do title é o dos parlamentares de MS
        ms = [p for p in lst if p.get("uf") == "MS"]
        titulo = f"{g['plural']} de MS: {compacto(sum(float(p.get('total') or 0) for p in ms))} em gastos em {ANO} | Cofre Aberto MS"
    else:
        titulo = f"{g['plural']}: {compacto(sum(float(p.get('total') or 0) for p in lst))} em gastos em {ANO} | Cofre Aberto MS"
    desc = f"Gastos de {g['cota']} em {ANO} de {len([p for p in lst if not p.get('exerceuAte')])} {minusc(g['plural'])}, com notas fiscais e fornecedores. Dados públicos."
    if grupo in ("federal", "senador"):
        por_uf = {}
        for p in sorted(lst, key=lambda p: p["nome"]):
            por_uf.setdefault(p["uf"] or "—", []).append(p)
        ordem = ["MS"] + sorted(u for u in por_uf if u != "MS")
        corpo_lista = "<div class='lista'>" + "".join(
            f"<div class='uf'><h3>{e(u)}</h3>" + "".join(f"<div><a href='{p['url']}'>{e(p['nome'])}</a>{bloco_sinais.selo(p['nome']) if p.get('ms') else ''} <span>{e(p['partido'] or '')} · {compacto(p['total'])}</span></div>" for p in por_uf[u]) + "</div>"
            for u in ordem if u in por_uf) + "</div>"
    else:
        corpo_lista = "<div class='lista'>" + "".join(
            f"<div><a href='{p['url']}'>{e(p['nome'])}</a>{bloco_sinais.selo(p['nome'])} <span>{e(p['partido'] or '')} · {compacto(p['total'])}"
            + (f" · exerceu até {suplencia.br(p['exerceuAte'])}" if p.get('exerceuAte') else "") + "</span></div>"
            for p in sorted(lst, key=lambda p: -p["total"])) + "</div>"
    jsonld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": titulo, "url": SITE + url}
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / {e(g['plural'])}</p>
<article><h1>{e(g['plural'])}</h1>
<p class="cargo" style="margin-bottom:18px">Gastos de {e(g['cota'])} em {ANO} — clique num nome para ver as notas fiscais, os fornecedores e a evolução mês a mês.</p>
{quanto_ganha(grupo)}{_ranking_legislatura(grupo, lst)}{corpo_lista}</article>
"""
    return cabecalho(titulo, desc, url, None, jsonld, tipo="website") + corpo + RODAPE


def _ranking_legislatura(grupo, lst):
    """Item 3 da transição de mandatos (15/12/2026): ranking dos parlamentares de MS por ano e legislatura."""
    ms = [p for p in lst if p.get("ms")]
    pessoas = []
    for p in ms:
        mand = _mandatos_de(p) or []
        pessoas.append({"nome": p["nome"], "url": p["url"], "partido": p.get("partido"), "mensal": _gastos_por_ano(p),
                        "periodos": [(m.get("inicio"), m.get("fim")) for m in mand if m.get("inicio")] or None})
    anos = sorted({a for x in pessoas for a in x["mensal"]})
    if not anos:
        return ""
    mes = int((carregar("evolucao_mensal.json") or {}).get("mesAtual") or 12)
    return tm.bloco_ranking(grupo, pessoas, anos, mes, GRUPOS[grupo]["cota"], e, brl)


OUTROS_ESTADOS = ROOT / "config" / "deputados_federais_outros_estados.json"


def pagina_outro_estado(d):
    """Endereço antigo de deputado federal de outro estado (até 26/11/2026): página curta, noindex, fora do sitemap."""
    camara = f"https://www.camara.leg.br/deputados/{int(d['id'])}"
    nome = f"{d['nome']} ({d.get('partido') or ''}/{d.get('uf') or ''})".replace("(/", "(").replace("/)", ")")
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
{GA_TAG}<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<meta name="robots" content="noindex, follow"/>
<title>{e(d['nome'])} — fora da cobertura do Cofre Aberto MS</title>
<link rel="canonical" href="{camara}"/>
<style>body{{margin:0;background:#0b0e14;color:#e8e6e1;font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:640px;margin:0 auto;padding:48px 16px}}a{{color:#e0b84c}}h1{{font-size:1.25rem;margin:0 0 12px}}
@media (prefers-color-scheme: light){{body{{background:#faf8f3;color:#1c1d21}}a{{color:#8a6a00}}}}</style>
</head>
<body><main>
<h1>{e(nome)}</h1>
<p>O Cofre Aberto MS acompanha apenas os parlamentares de Mato Grosso do Sul. Veja os gastos deste deputado no site oficial da Câmara: <a href="{camara}">{e(camara)}</a></p>
<p><a href="/deputado-federal/">Deputados federais de MS</a> · <a href="/">Início do Cofre Aberto MS</a></p>
</main></body>
</html>
"""


def pagina_eleito(el, slug_):
    g = GRUPOS[el["grupo"]]
    url = f"/{g['pasta']}/{slug_}/"
    titulo = f"{el['nome']} ({el.get('partido') or 'sem partido'}), {el['cargo'].lower()} eleito(a) em 2026 por MS | Cofre Aberto MS"
    desc = (f"{el['nome']} foi eleito(a) {el['cargo'].lower()} por MS em 2026 e toma posse em 01/02/2027. Partido, patrimônio declarado "
            "e prestação de contas da campanha, segundo o TSE.")
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Person", "name": el["nome"], "jobTitle": f"{el['cargo']} eleito(a) em 2026 (posse em 01/02/2027)", "url": SITE + url},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Início", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": g["plural"], "item": f"{SITE}/{g['pasta']}/"},
            {"@type": "ListItem", "position": 3, "name": el["nome"], "item": SITE + url}]}]}
    return url, cabecalho(titulo, desc, url, None, jsonld) + tm.pagina_eleito(el, g, url, e, brl, compacto) + RODAPE


def main():
    lista = coleta()
    eleitos = (carregar("eleicoes.json") or {}).get("eleitos2026") or []
    _TRANS["reeleitos"], novos = tm.casar(lista, eleitos)
    por_grupo = {}
    for p in lista:
        chave = (p["grupo"], p["uf"] if p["grupo"] in ("federal", "senador") else "MS")
        por_grupo.setdefault(chave, []).append(p)
    mudou = 0
    validos = set()
    for p in lista:
        irmaos = sorted(por_grupo[(p["grupo"], p["uf"] if p["grupo"] in ("federal", "senador") else "MS")], key=lambda o: -o["total"])
        caminho = ROOT / GRUPOS[p["grupo"]]["pasta"] / p["slug"] / "index.html"
        validos.add(caminho.parent)
        mudou += escreve_se_mudou(caminho, pagina(p, irmaos))
    try:
        outros = json.load(open(OUTROS_ESTADOS, encoding="utf-8")).get("paginas", [])
    except Exception:
        outros = []
    for d in outros:
        caminho = ROOT / GRUPOS["federal"]["pasta"] / d["slug"] / "index.html"
        if caminho.parent in validos:
            continue  # o nome passou a ser de um deputado de MS
        validos.add(caminho.parent)
        escreve_se_mudou(caminho, pagina_outro_estado(d))
    # quem toma posse em 01/02/2027 e ainda não tem página na casa: página só com dados do TSE (item 2 da transição)
    novos_por_grupo, idx_novos = {}, {}
    for el in novos:
        sl = slug(el["nome"]) or "eleito"
        caminho = ROOT / GRUPOS[el["grupo"]]["pasta"] / sl / "index.html"
        if caminho.parent in validos:
            sl = f"{sl}-eleito-2026"
            caminho = ROOT / GRUPOS[el["grupo"]]["pasta"] / sl / "index.html"
        validos.add(caminho.parent)
        url, html = pagina_eleito(el, sl)
        mudou += escreve_se_mudou(caminho, html)
        novos_por_grupo.setdefault(el["grupo"], []).append((el, url))
        idx_novos[f"eleito|{el['nome']}"] = url
    for grupo, g in GRUPOS.items():
        html_idx = indice(grupo, [p for p in lista if p["grupo"] == grupo])
        if novos_por_grupo.get(grupo):
            sec = ("<h2>Eleitos em 2026 que tomam posse em 01/02/2027</h2><ul>" + "".join(
                f"<li><a href='{u}'>{e(el['nome'])}</a> ({e(el.get('partido') or 'sem partido')})</li>"
                for el, u in sorted(novos_por_grupo[grupo], key=lambda t: t[0]["nome"])) + "</ul>")
            html_idx = html_idx.replace("</article>", sec + "</article>", 1)
        escreve_se_mudou(ROOT / g["pasta"] / "index.html", html_idx)
        # remove páginas de quem saiu (ex.: suplente que deixou o cargo).
        # NUNCA apagar página de outro gerador na mesma pasta: /vereador/ também
        # guarda os 820 vereadores do interior (gerar_paginas_agentes.py, índice
        # em dados/agentes_index.json) — em 15/12/2026 esta limpeza apagou as 820.
        protegidas = set()
        try:
            agentes = json.loads((DADOS / "agentes_index.json").read_text(encoding="utf-8"))
            for item in agentes.get("vereadores") or []:
                url = item.get("url") or ""
                if url.startswith("/vereador/"):
                    protegidas.add(ROOT / url.strip("/"))
        except Exception:
            pass
        for d in (ROOT / g["pasta"]).iterdir():
            if d.is_dir() and d not in validos and d not in protegidas:
                for f in d.iterdir():
                    f.unlink()
                d.rmdir()
                print(f"  removida página antiga: {d.relative_to(ROOT)}")
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    idx = {f"{p['grupo']}|{p['nome']}": p["url"] for p in lista}
    idx.update(idx_novos)
    escreve_se_mudou(DADOS / "paginas_index.json", json.dumps(idx, ensure_ascii=False, separators=(",", ":")))
    print(f"✅ {len(lista)} páginas de parlamentares ({mudou} alteradas) + {len(GRUPOS)} índices")


if __name__ == "__main__":
    main()
