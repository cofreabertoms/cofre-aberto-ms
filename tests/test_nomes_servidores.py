#!/usr/bin/env python3
"""16/12/2026 (decisão do dono de 16/12/2026): nenhum arquivo publicado pode ter nome de pessoa ao lado de "servidor"
(servidor, servidora, servidores) fora da lista de agentes políticos.

Como funciona, sem rede e sem segredo:
- Arquivos publicados: os mesmos que scripts/montar_site.py copia para o site (.github/site.txt), em texto (html,
  json, csv, xml, txt, js).
- Nomes que não podem aparecer ao lado de "servidor": pessoas físicas que o site conhece de fontes que não são
  agentes políticos — sócios no cadastro da Receita (dados/cnpj_cache.json), servidores da ALEMS e da Câmara de CG
  (folhas coletadas) e, quando o cofre cifrado está aberto (coleta), o cruzamento folha do Estado × sócios
  (privado/cpf6/socios/servidores_socios.json). Só nomes com 3 palavras ou mais (reduz coincidência).
- Agentes políticos (podem aparecer): vereadores, deputados, senadores, prefeitos, vices e secretários das listas do site;
  magistrados e membros do MP e do TCE.
- Exceção gabinete Câmara CG: dados/camara_municipal.json, a cópia leve do painel, a página do vereador e o
  detalhe do vereador no painel publicam nome, cargo e salário da equipe (autorizado pelo dono via WhatsApp em
  19/12/2026 às 16h58, 18h55 e 20h54), sem CPF/matrícula; servidoresNomes, CSV e maiores salários continuam
  sem nome de servidor comum.
- Exceção estrutura Câmara CG: a página do órgão e dados/camara_municipal.json publicam nome, cargo e salário
  dos 71 funcionários fora dos gabinetes identificáveis pelo cargo (aprovado pelo dono em 19/12/2026), sem
  CPF/matrícula; os 120 em cargos mistos ficam só com total por cargo, pessoa não verificada.
- Exceção funcionários da Prefeitura CG: só a página /prefeitura-campo-grande/funcionarios/ e os dados dela
  (dados/prefeitura_cg_funcionarios.json) publicam nome, cargo, secretaria e salário dos 32.522 registros ativos
  de 10/2026 (aprovado pelo dono em 19/12/2026), sem CPF nem matrícula. Como no gabinete/estrutura da Câmara CG,
  os nomes não entram na lista protegida global: nome comum de funcionário da Prefeitura pode coincidir com pessoa
  em outro papel público já publicado (ato de nomeação no diário, fornecedor com CNPJ) e isso não é publicação
  da folha da Prefeitura. A exceção é só de arquivo: página e dados dela.
- Exceção ALEMS: dados/alems_servidores.json e a cópia do painel publicam nome, cargo, símbolo e vencimento-base
  dos funcionários, maiores primeiro (aprovado pelo dono em 19/12/2026), sem CPF nem matrícula; lotação não
  verificada e planilha CSV sem nome. Fora desses dois arquivos o nome continua protegido.
- Exceção DIOGRANDE: dados/diogrande.json e a página do Diário Oficial publicam nome+cargo de
  nomeação/exoneração do ato oficial (aprovado pelo dono em 17/12/2026), sem CPF/matrícula.
- Exceção sócios nas notas da Câmara CG: só as páginas /vereador/<slug>/nota/<id>/ publicam nome e
  qualificação dos proprietários/sócios do fornecedor (aprovado pelo dono em 20/12/2026), sem CPF;
  fora dessas páginas o nome de sócio continua protegido.
- Única exceção por arquivo: a aba Supersalários e os dados dela (ABA_SUPERSALARIOS) publicam o nome de todos os
  servidores, sem CPF (aprovado pelo dono em 16/12/2026). Fora dela, o nome de servidor dos supersalários que não é
  magistrado nem membro entra na lista de nomes protegidos (não pode aparecer perto de "servidor"). A mesma pessoa
  pode aparecer em outro papel público (candidato, sócio de empresa, fornecedor) — isso não é publicação como servidor.
- Checagens estruturais: folha da ALEMS e diárias do Governo não podem voltar a ter o campo de nome; no gabinete
  da Câmara CG, nome só na equipe dos dois arquivos camara_municipal.json (scripts/anonimizar_servidores.py); supersalários
  não podem ter CPF, nem mascarado.
- Janela: 300 caracteres antes e depois (HTML conta as tags) de cada "servidor".
- Não conta: nome seguido de sufixo de empresa (LTDA, ME, EIRELI, EPP, S/A...) — é razão social — nem nome que também
  é razão social no cadastro da Receita (sócio pessoa jurídica). Razão social é dado público da empresa.
Uso: python3 tests/test_nomes_servidores.py [--detalhe]  (o detalhe mostra arquivo e posição, nunca o nome)
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import montar_site  # noqa: E402

DADOS = ROOT / "dados"
EXT = {".html", ".json", ".csv", ".xml", ".txt", ".js"}
JANELA = 300
PAL = re.compile(r"servidor(?:a|es|as)?", re.I)
INSTITUICAO = re.compile(r"(ASSIST|PREVID|SAUDE|INSTITUTO|CAIXA|SINDICATO|FEDERACAO|ASSOCIACAO|FUNDO|CASSEMS|SERVIMED|UNISAUDE|IPA|IMPCG)[A-Z ]{0,40}$")
# favorecido pessoa física de licitação/contrato como a fonte publica ("NOME (***.123.456-**)"): papel de fornecedor
FORNECEDOR_PF = re.compile(r"[^|;:,\"\n]+\(\*{3}\.(?:\d{3}|\*{3})\.(?:\d{3}|\*{3})-\*{2}\)")  # 25/12/2026: + máscara total
MEI = re.compile(r"\b\d{2}\.\d{3}\.\d{3}(?:/\d{4}-\d{2})?\s+[^|,;\n\"]+")
DIRIGENTE = {"PRESIDENTE", "DIRETOR PRESIDENTE", "DIRETORA PRESIDENTE", "SECRETARIO", "SECRETARIA", "PREFEITO", "PREFEITA",
             "GOVERNADOR", "DEPUTADO", "DEPUTADA", "VEREADOR", "VEREADORA", "SENADOR", "SENADORA"}
ABA_ALEMS = re.compile(r"^dados/(painel/)?alems_servidores\.json$")
ABA_DIOGRANDE = re.compile(r"^(dados/diogrande\.json|diario-oficial-campo-grande/index\.html)$")
# 20/12/2026: nome e qualificação dos sócios só nas páginas de nota da Câmara CG
NOTA_CAMARA_CG = re.compile(r"^vereador/[^/]+/nota/[^/]+/index\.html$")
# 19/12/2026: funcionários da Prefeitura CG — exceção só para esta página e estes dados
ABA_PREFEITURA_CG_FUNCIONARIOS = re.compile(
    r"^(dados/prefeitura_cg_funcionarios\.json|prefeitura-campo-grande/funcionarios/index\.html)$")
ABA_SUPERSALARIOS = re.compile(r"^(dados/supersalarios\.json|dados/painel/supersalarios(_ranking)?\.json|"
                               r"dados/csv/supersalarios_[a-z_]+\.csv|dados/verificacao/(conferencia_supersalarios\.(json|csv)|"
                               r"alertas_\d{4}-\d{2}\.csv|checagem_[\w-]+\.json)|supersalarios-ms/index\.html)$")
# 18/12/2026: sociedade de advogados ("FULANO E ADVOGADOS ASSOCIADOS SS") também é razão social de empresa
SUFIXO = re.compile(r"\b(LTDA|ME|EIRELI|EPP|S A|SA|SS|S S|SOC|SOCIEDADE|SOCIEDADE INDIVIDUAL|MEI|LIMITADA|CIA|COMPANHIA|ADVOGADOS|ASSOCIADOS|ADVOCACIA)\b")


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", t)).strip()


def _j(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def nomes_protegidos():
    n = set()
    for v in _j(DADOS / "cnpj_cache.json").values():
        for q in (v or {}).get("socios") or []:
            n.add(norm(q.get("nome")))
    for s in _j(DADOS / "alems_servidores.json").get("servidores") or []:
        n.add(norm(s.get("nome")))
    for x in (_j(DADOS / "camara_municipal.json").get("servidoresNomes") or {}).get("lista") or []:
        n.add(norm(x[0] if isinstance(x, list) else x))
    cofre = _j(ROOT / "privado" / "cpf6" / "socios" / "servidores_socios.json")
    for x in (cofre.get("achados") or []) + (cofre.get("acumulos") or []):
        n.add(norm(x.get("nome")))
    razoes = set()
    for v in _j(DADOS / "cnpj_cache.json").values():
        for r in ((v or {}).get("razao"), (v or {}).get("fantasia")):
            r = SUFIXO.sub("", norm(r)).strip()
            if r:
                razoes.add(r)
    return {x for x in n if len(x.split()) >= 3 and SUFIXO.sub("", x).strip() not in razoes and not SUFIXO.search(x)}


def agentes_politicos():
    """Agentes políticos (scripts/anonimizar_servidores.py) + magistrados e membros do MP e do TCE nos supersalários
    (regra do dono de 16/12/2026: só eles ficam com o nome)."""
    import anonimizar_servidores as an
    a = an.agentes_politicos()
    for f in (DADOS / "supersalarios.json", DADOS / "painel" / "supersalarios_ranking.json"):
        for x in _j(f).get("ranking") or []:
            if x.get("nome") and an.eh_membro(x):
                a.add(norm(x["nome"]))
    for arq in ("tjms_magistrados.json", "trt24_magistrados.json", "tre_ms_magistrados.json"):
        for m in _j(DADOS / arq).get("magistrados") or []:
            a.add(norm(m.get("nome")))
    return a


def _agentes_antigo():
    a = set()

    def add(*vs):
        for v in vs:
            if v:
                a.add(norm(v))
    for v in _j(DADOS / "camara_municipal.json").get("vereadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for v in _j(DADOS / "deputados_estaduais_ms.json").get("vereadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for v in _j(DADOS / "deputados_federais_ms.json").get("deputados") or []:
        add(v.get("nome"), v.get("nomeCivil"), v.get("nomeCompleto"))
    for v in _j(DADOS / "senadores_ms.json").get("senadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for f in (DADOS / "camaras").glob("*.json"):
        for v in _j(f).get("vereadores") or []:
            add(v.get("nome"), v.get("nomeCompleto"))
    for arq in ("prefeitos_tse_2024_ms.json", "vereadores_tse_2024_ms.json"):
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k.lower().startswith("nome") and isinstance(v, str):
                        add(v)
                    else:
                        walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(_j(ROOT / "config" / arq))
    return a


def achados(texto, proibidos, maxn, csv=False):
    """Posições de "servidor" com nome proibido na janela."""
    out = []
    for m in PAL.finditer(texto):
        ini, fim = max(0, m.start() - JANELA), m.end() + JANELA
        if csv:  # planilha: só a própria linha (a linha vizinha é outro registro)
            ini = max(ini, texto.rfind("\n", 0, m.start()) + 1)
            q = texto.find("\n", m.end())
            fim = min(fim, q if q >= 0 else len(texto))
        else:  # tabela HTML: só a própria linha <tr> (a linha vizinha é outro registro)
            a_tr, f_tr = texto.rfind("<tr", 0, m.start()), texto.find("</tr>", m.end())
            if a_tr >= 0 and f_tr >= 0 and texto.rfind("</tr>", a_tr, m.start()) < 0:
                ini, fim = max(ini, a_tr), min(fim, f_tr)
        # razão social de MEI ("12.345.678 FULANO DE TAL"): é a empresa, dado público do CNPJ
        janela = norm(FORNECEDOR_PF.sub(" ", MEI.sub(" ", texto[ini:fim]))).split()
        hit = False
        for i in range(len(janela)):
            for k in range(3, maxn + 1):
                if i + k <= len(janela) and " ".join(janela[i:i + k]) in proibidos:
                    seguinte = " ".join(janela[i + k:i + k + 4])  # "FULANO E ADVOGADOS": sufixo pode vir 2 palavras depois
                    if SUFIXO.search(seguinte or ""):
                        continue  # razão social de empresa com o nome do titular (dado público da empresa)
                    if " ".join(janela[max(0, i - 2):i]) in DIRIGENTE or (i and janela[i - 1] in DIRIGENTE):
                        continue  # cargo de direção citado (diretor-presidente, presidente): não é servidor comum
                    hit = True
                    break
            if hit:
                break
        antes = norm(texto[max(0, m.start() - 60):m.start()])
        if hit and INSTITUICAO.search(antes):
            hit = False  # "servidor" no nome de uma instituição (caixa de assistência, previdência, SERVIMED...)
        if hit:
            out.append(m.start())
    return out


def checagens_estruturais():
    """Os campos de nome que a regra de 16/12/2026 retirou não podem voltar aos dados publicados."""
    import anonimizar_servidores as an
    out = []
    for f in (DADOS / "camara_municipal.json", DADOS / "painel" / "camara_municipal.json"):
        d = _j(f)
        equipe = [p for v in d.get("vereadores") or [] for p in (v.get("gabinete") or {}).get("equipe") or []]
        if any(any(k in p for k in ("cpf", "matricula", "matrícula")) for p in equipe):
            out.append(f"{f.relative_to(ROOT)}: equipe de gabinete com CPF ou matrícula")
        if d.get("servidoresNomes"):
            out.append(f"{f.relative_to(ROOT)}: lista servidoresNomes publicada")
        if any(x.get("nome") and "VEREADOR" not in str(x.get("cargo") or "").upper() for x in (d.get("maioresSalarios") or {}).get("lista") or []):
            out.append(f"{f.relative_to(ROOT)}: maiores salários com nome de servidor")
        ident = (d.get("estruturaCamara") or {}).get("identificaveis") or []
        if any(any(k in p for k in ("cpf", "matricula", "matrícula")) for p in ident):
            out.append(f"{f.relative_to(ROOT)}: estrutura da Câmara com CPF ou matrícula")
    for f in (DADOS / "alems_servidores.json", DADOS / "painel" / "alems_servidores.json"):
        ss = _j(f).get("servidores") or []
        if any(any(k in x for k in ("matricula", "matrícula", "cpf")) for x in ss):
            out.append(f"{f.relative_to(ROOT)}: folha da ALEMS com matrícula ou CPF")
        if ss and not all(x.get("nome") and x.get("cargo") and x.get("simbolo") for x in ss):
            out.append(f"{f.relative_to(ROOT)}: funcionário da ALEMS sem nome, cargo ou símbolo")
        venc = [x.get("vencimento") for x in ss]
        if venc != sorted(venc, key=lambda v: (v is None, -(v or 0))):
            out.append(f"{f.relative_to(ROOT)}: folha da ALEMS fora da ordem de maiores vencimentos primeiro")
    for f in (DADOS / "governo_ms.json", DADOS / "painel" / "governo_ms.json"):
        if any(x.get("nome") or x.get("cpf") for x in (_j(f).get("diarias") or {}).get("maiores") or []):
            out.append(f"{f.relative_to(ROOT)}: diárias do Governo com nome ou CPF mascarado")
    # funcionários da Prefeitura CG: itens são [nome, cargo, função, lotação, bruto], sem CPF nem matrícula
    pf = _j(DADOS / "prefeitura_cg_funcionarios.json")
    if any(not isinstance(x, list) or len(x) != 5 for x in pf.get("itens") or []):
        out.append("dados/prefeitura_cg_funcionarios.json: item fora do formato [nome, cargo, função, lotação, bruto]")
    bruto_pf = (DADOS / "prefeitura_cg_funcionarios.json").read_text(encoding="utf-8") \
        if (DADOS / "prefeitura_cg_funcionarios.json").exists() else ""
    if re.search(r'\d{3}\.\d{3}\.\d{3}-\d{2}|"(cpf|matricula|matrícula)"', bruto_pf, re.I):
        out.append("dados/prefeitura_cg_funcionarios.json: CPF ou matrícula no arquivo")
    cpf = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\*{3}\.\d{3}\.\d{3}-\*{2}|\"cpf\"", re.I)
    for f in (DADOS / "supersalarios.json", DADOS / "painel" / "supersalarios.json", DADOS / "painel" / "supersalarios_ranking.json"):
        if f.exists() and cpf.search(f.read_text(encoding="utf-8")):
            out.append(f"{f.relative_to(ROOT)}: supersalários com CPF (nem mascarado pode)")
    return out


def nomes_supersalarios_fora_da_aba():
    """Nomes da aba Supersalários que não são de magistrado nem membro (3+ palavras)."""
    import anonimizar_servidores as an
    n = set()
    d = _j(DADOS / "supersalarios.json")
    for x in (d.get("ranking") or []) + [y for o in d.get("orgaosGoverno") or [] for y in o.get("maiores") or []]:
        if x.get("nome") and not an.eh_membro(x) and len(norm(x["nome"]).split()) >= 3:
            n.add(norm(x["nome"]))
    return n - agentes_politicos()


CAMPO_EMPRESA = {"fornecedor", "contratado", "credor", "razaoSocial", "nomeFornecedor", "favorecido"}


def _tem_cnpj(o):
    return any(re.sub(r"\D", "", str(v)).__len__() == 14 for k, v in o.items() if "cnpj" in k.lower() and not isinstance(v, (dict, list)))


def registros_json(o):
    """Texto de cada registro do JSON (os valores simples de um mesmo objeto, sem os aninhados): a janela não
    atravessa para o registro vizinho. 18/12/2026 (decisão do dono de 17/12/2026, item 5): em registro com CNPJ de 14
    dígitos, o nome do fornecedor é a razão social da empresa (inclusive MEI/empresário individual) — fica fora."""
    if isinstance(o, dict):
        cnpj = _tem_cnpj(o)
        simples = [f"{k}: {v}" for k, v in o.items() if not isinstance(v, (dict, list)) and not (cnpj and k in CAMPO_EMPRESA)]
        simples += [str(x) for v in o.values() if isinstance(v, list) for x in v if not isinstance(x, (dict, list))]
        if simples:
            yield " | ".join(simples)
        for v in o.values():
            if isinstance(v, (dict, list)):
                yield from registros_json(v)
    elif isinstance(o, list):
        for v in o:
            if isinstance(v, (dict, list)):
                yield from registros_json(v)


def linhas_com_nome(texto, proibidos, maxn):
    """CSV cujo cabeçalho fala de servidor: qualquer linha com nome protegido é problema."""
    out = []
    for n, linha in enumerate(texto.splitlines()[1:], 1):
        tok = norm(linha).split()
        if any(" ".join(tok[i:i + k]) in proibidos for i in range(len(tok)) for k in range(3, maxn + 1) if i + k <= len(tok)):
            out.append(n)
    return out


def problemas(f, t, proibidos, maxn):
    ext = Path(f).suffix.lower()
    if ext == ".json":
        try:
            dado = json.loads(t)
        except ValueError:
            return achados(t, proibidos, maxn)
        return [i for i, r in enumerate(registros_json(dado)) if PAL.search(r) and achados(r, proibidos, maxn)]
    if ext == ".csv":
        linhas = t.splitlines()
        cab = linhas[0] if linhas else ""
        if "Cofre Aberto MS" in cab and len(linhas) > 1:  # 1ª linha é o aviso de licença; o cabeçalho vem depois
            cab = linhas[1]
        if PAL.search(cab):
            return linhas_com_nome(t, proibidos, maxn)
        # CSV com fornecedor+cnpj: razão social (inclusive empresário individual) não é nome de servidor
        cols = cab.lstrip("\ufeff").split(";")
        if "fornecedor" in cols and "cnpj" in cols:
            fi, ci = cols.index("fornecedor"), cols.index("cnpj")
            linhas2 = []
            for linha in linhas:
                campos = linha.split(";")
                if len(campos) > max(fi, ci) and len(re.sub(r"\D", "", campos[ci])) == 14:
                    campos[fi] = ""
                    linha = ";".join(campos)
                linhas2.append(linha)
            t = "\n".join(linhas2)
        return achados(t, proibidos, maxn, csv=True)
    return achados(t, proibidos, maxn)


def main():
    ag = agentes_politicos()

    trechos_agente = {" ".join(a.split()[i:i + k]) for a in ag for i in range(len(a.split()))
                      for k in range(3, len(a.split()) - i + 1)}
    def contem_agente(n):  # nome que contém agente, ou trecho do nome de um agente: é o próprio agente
        t = n.split()
        return n in trechos_agente or any(" ".join(t[i:i + k]) in ag for i in range(len(t))
                                           for k in range(3, len(t) + 1) if i + k <= len(t))
    proibidos = {n for n in (nomes_protegidos() | nomes_supersalarios_fora_da_aba()) - ag if not contem_agente(n)}
    maxn = max((len(x.split()) for x in proibidos), default=3)
    arquivos = [f for f in montar_site.selecionados() if Path(f).suffix.lower() in EXT]
    def _slug(t):
        t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
        return re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    paginas_gabinete_cg = {"dados/camara_municipal.json", "dados/painel/camara_municipal.json",
                           "orgao/camara-campo-grande/index.html", "servidores/index.html", "sitemap.xml", "sitemap-servidores.xml", "sitemap-gabinetes.xml", "sitemap-vereadores.xml"} | {
        f"vereador/{_slug(v.get('nome'))}/{sufixo}" for v in _j(DADOS / "camara_municipal.json").get("vereadores") or []
        for sufixo in ("index.html", "gabinete/index.html")} | {
        f"servidor/{_slug(e.get('nome'))}/index.html"
        for v in _j(DADOS / "camara_municipal.json").get("vereadores") or []
        for e in (v.get("gabinete") or {}).get("equipe") or [] if e.get("nome")}
    # páginas /vereador/<slug>/gabinete/, /servidor/<slug>/ e /servidores/: nome+cargo+bruto da equipe
    # nomeada dos gabinetes da Câmara CG (aprovado pelo dono em 23/12/2026, SEO); sem CPF nem matrícula
    ruins = {}
    for f in arquivos:
        if str(f) in paginas_gabinete_cg:
            continue  # gabinete Câmara CG: nome+cargo+salário na página e no detalhe do painel (19/12/2026)
        if ABA_ALEMS.match(str(f)):
            continue  # ALEMS: nome+cargo+símbolo+vencimento-base (aprovado pelo dono em 19/12/2026)
        if ABA_DIOGRANDE.match(str(f)):
            continue  # DIOGRANDE: nome+cargo de nomeação/exoneração (aprovado pelo dono em 17/12/2026)
        if NOTA_CAMARA_CG.match(str(f)):
            continue  # sócios do fornecedor: nome+qualificação só na página da nota (20/12/2026)
        if ABA_PREFEITURA_CG_FUNCIONARIOS.match(str(f)):
            continue  # funcionários da Prefeitura CG: nome+cargo+secretaria+salário só aqui (19/12/2026)
        if ABA_SUPERSALARIOS.match(str(f)):
            continue  # aba Supersalários e dados dela: nome de todos os servidores (aprovado pelo dono em 16/12/2026)
        try:
            t = (ROOT / f).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not PAL.search(t):
            continue
        pos = problemas(f, t, proibidos, maxn)
        if pos:
            ruins[f] = pos
    publicado_cruzamento = [f for f in arquivos if f.endswith("servidores_socios.json")]
    erros = 0
    if publicado_cruzamento:
        print(f"❌ cruzamento de servidores publicado: {publicado_cruzamento}")
        erros += 1
    for msg in checagens_estruturais():
        print(f"❌ {msg}")
        erros += 1
    for f, pos in sorted(ruins.items()):
        print(f"❌ {f}: nome de pessoa ao lado de \"servidor\" em {len(pos)} ponto(s)"
              + (f" (posições {pos[:5]})" if "--detalhe" in sys.argv else ""))
        erros += 1
    print(f"{'✅' if not erros else '❌'} nomes ao lado de \"servidor\": {len(arquivos)} arquivos publicados, "
          f"{len(proibidos)} nomes protegidos, {erros} problema(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
