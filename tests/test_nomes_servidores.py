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
- Agentes políticos (podem aparecer): vereadores, deputados, senadores, prefeitos e vices das listas do site.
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
# Publicações antigas com nome de servidor que dependem de decisão do dono (registradas em 16/12/2026). Cada linha é
# um recurso já no ar antes desta regra; tirar uma linha daqui faz o teste cobrir aquele arquivo de novo.
EXCECOES_PENDENTES = {
    "dados/alems_servidores.json": "folha de servidores da ALEMS (nome, cargo, vencimento)",
    "dados/painel/alems_servidores.json": "folha de servidores da ALEMS (nome, cargo, vencimento)",
    "dados/camara_municipal.json": "equipe dos gabinetes e maiores salários da Câmara de CG",
    "dados/painel/camara_municipal.json": "equipe dos gabinetes e maiores salários da Câmara de CG",
    "dados/csv/vereadores_cg_gabinetes.csv": "equipe dos gabinetes da Câmara de CG",
    "vereador/": "equipe do gabinete na página de cada vereador de CG",
    "dados/governo_ms.json": "diárias do Governo de MS (nome e CPF mascarado, como no Portal da Transparência)",
    "dados/painel/governo_ms.json": "diárias do Governo de MS (nome e CPF mascarado, como no Portal da Transparência)",
    "dados/csv/governo_ms_diarias.csv": "diárias do Governo de MS (nome e CPF mascarado, como no Portal da Transparência)",
    "dados/prefeituras/": "descrição do empenho copiada do portal da prefeitura (ex.: diária à servidora X)",
    "dados/camaras/": "descrição do empenho copiada do portal da câmara (ex.: diária ao servidor X)",
    "dados/csv/prefeituras_interior_empenhos.csv": "descrição do empenho copiada do portal da prefeitura",
    "dados/emendas_ponta.json": "descrição do empenho copiada do portal (emenda até a ponta)",
    "dados/verificacao/conferencia_supersalarios.csv": "conferência dos supersalários (nome e órgão de quem recebe acima do teto)",
}
SUFIXO = re.compile(r"\b(LTDA|ME|EIRELI|EPP|S A|SA|SS|S S|SOCIEDADE|SOCIEDADE INDIVIDUAL|MEI|LIMITADA|CIA|COMPANHIA)\b")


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
        janela = norm(texto[ini:fim]).split()
        hit = False
        for i in range(len(janela)):
            for k in range(3, maxn + 1):
                if i + k <= len(janela) and " ".join(janela[i:i + k]) in proibidos:
                    seguinte = " ".join(janela[i + k:i + k + 2])
                    if SUFIXO.match(seguinte or ""):
                        continue  # razão social de empresa com o nome do titular (dado público da empresa)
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


def registros_json(o):
    """Texto de cada registro do JSON (os valores simples de um mesmo objeto, sem os aninhados): a janela não
    atravessa para o registro vizinho."""
    if isinstance(o, dict):
        simples = [f"{k}: {v}" for k, v in o.items() if not isinstance(v, (dict, list))]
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
        return achados(t, proibidos, maxn, csv=True)
    return achados(t, proibidos, maxn)


def main():
    proibidos = nomes_protegidos() - agentes_politicos()
    maxn = max((len(x.split()) for x in proibidos), default=3)
    arquivos = [f for f in montar_site.selecionados() if Path(f).suffix.lower() in EXT]
    ruins = {}
    for f in arquivos:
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
    pend = {f: pos for f, pos in ruins.items() if any(f == k or (k.endswith("/") and f.startswith(k)) for k in EXCECOES_PENDENTES)}
    for f in pend:
        ruins.pop(f)
    if pend:
        print(f"ℹ️ {len(pend)} arquivo(s) em exceção pendente de decisão do dono (ver EXCECOES_PENDENTES): "
              + ", ".join(sorted({next(v for k, v in EXCECOES_PENDENTES.items() if f == k or (k.endswith('/') and f.startswith(k))) for f in pend})))
    for f, pos in sorted(ruins.items()):
        print(f"❌ {f}: nome de pessoa ao lado de \"servidor\" em {len(pos)} ponto(s)"
              + (f" (posições {pos[:5]})" if "--detalhe" in sys.argv else ""))
        erros += 1
    print(f"{'✅' if not erros else '❌'} nomes ao lado de \"servidor\": {len(arquivos)} arquivos publicados, "
          f"{len(proibidos)} nomes protegidos, {erros} problema(s)")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
