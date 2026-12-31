#!/usr/bin/env python3
"""Primeiro escalão da Prefeitura de Campo Grande.

Fonte oficial funcional (achada pelo dono em 17/12/2026):
https://sig-transparencia.campogrande.ms.gov.br/servidores/consulta
A rota data-export indicada pelo portal antigo responde 404; esta consulta
separa por cargo e traz a ficha de remuneração de cada agente político.

Privacidade: a lista e a URL da ficha trazem matrícula/CPF. Esses campos são
usados só em memória para abrir a ficha e nunca são gravados, impressos ou
publicados. Só prefeita, vice e cargos AGP-1 (secretários municipais,
diretores-presidentes e procuradora-geral) saem da coleta.
"""
import html
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402
import primeiro_escalao as pe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "prefeitura_primeiro_escalao.json"
PORTAL = "https://sig-transparencia.campogrande.ms.gov.br/servidores/consulta"
LAI_TEXTO = (
    "Solicito, com fundamento no art. 5º, XXXIII, da Constituição Federal e "
    "nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, a folha de pagamento "
    "mais recente da Prefeitura de Campo Grande restrita à prefeita, à "
    "vice-prefeita e aos secretários municipais titulares, em CSV ou XLSX, "
    "com nome, cargo, órgão/lotação, competência, proventos brutos, "
    "descontos, valor líquido e outros pagamentos, um registro por pessoa. "
    "Não solicito CPF nem matrícula."
)
MAX_PAGINAS = 20   # 31/12/2026: teto de páginas por cargo (15 por página); passou disso = competência não verificada
CARGOS = ("PREFEITO", "AGP-1")
CAMPOS_VALOR = {
    "Remuneração Básica Bruto": "basica",
    "Exercício FC": "funcaoConfianca",
    "Abono de Permanência": "abonoPermanencia",
    "Gratificação Natalina": "gratificacaoNatalina",
    "Férias": "ferias",
    "Verbas recisórias": "verbasRescisorias",
    "Deduções Obrigatórias": "descontos",
    "Redução Decreto Contigenciamento": "reducaoContingenciamento",
    "Remuneração após deduções obrigatórias:": "liquido",
}


def _texto(pagina):
    sem = re.sub(r"<script.*?</script>|<style.*?</style>", " ", pagina or "", flags=re.S | re.I)
    linhas = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip()
              for x in re.split(r"</(?:td|th|tr|p|div|li|h\d)>|<br[^>]*>", sem, flags=re.I)]
    return [x for x in linhas if x]


def _valor(texto):
    m = re.search(r"-?[\d.]+,\d{2}", texto or "")
    return float(m.group().replace(".", "").replace(",", ".")) if m else None


def parse_ficha(pagina):
    """Valores do demonstrativo; nenhum identificador é devolvido."""
    linhas = _texto(pagina)
    valores = {}
    for i, linha in enumerate(linhas):
        if linha in CAMPOS_VALOR or linha.startswith("Remuneração após deduções obrigatórias"):
            linha = "Remuneração após deduções obrigatórias:" if linha.startswith("Remuneração após") else linha
            janela = " ".join(linhas[i:i + 4])
            valores[CAMPOS_VALOR[linha]] = _valor(janela)
    if valores.get("basica") is None or valores.get("liquido") is None:
        return None
    outros = sum(valores.get(k) or 0 for k in
                 ("funcaoConfianca", "abonoPermanencia", "gratificacaoNatalina",
                  "ferias", "verbasRescisorias"))
    valores["proventos"] = round(valores["basica"] + outros, 2)
    return valores


def _linhas_lista(pagina):
    saida = []
    for row in re.findall(r"<tr.*?</tr>", pagina or "", re.S | re.I):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        link = re.search(r'href="([^"]*/servidores/detalhe/[^"]*)"', row)
        if len(cells) >= 9 and cells[0] == "ATIVO" and link:
            # cells[1]=matrícula e cells[4]=CPF mascarado: descartados aqui.
            saida.append({"nome": cells[3].title(), "orgao": cells[5].title(),
                          "cargo": cells[6], "_ficha": html.unescape(link.group(1))})
    return saida


def _eh_agente(cargo):
    c = pe.norm(cargo)
    return ("PREFEITO MUNICIPAL" in c or "VICE PREFEITO" in c or
            "AGP-1" in (cargo or "").upper() and any(x in c for x in
                                        ("SECRETARIO MUNICIPAL", "DIRETOR PRESIDENTE",
                                         "PROCURADOR GERAL")))


def _consulta(sessao, cargo, ano, mes, pagina=1):
    inicial = sessao.get(PORTAL, timeout=60)
    token = re.search(r'name="_token" value="([^"]+)"', inicial.text)
    if not token:
        raise RuntimeError("token do formulário não encontrado")
    dados = {"_token": token.group(1), "page": str(pagina), "download": "",
             "situacao": "Ativo", "matricula": "", "cpf": "", "nome": "",
             "nome_secretaria": "", "tipo_nome_cargo": cargo,
             "tipo_nome_funcao": "", "competencia": f"{mes:02d}", "ano": str(ano)}
    r = sessao.post(PORTAL, data=dados, timeout=90)
    r.raise_for_status()
    return r.text


def coletar(sessao=None):
    sessao = sessao or requests.Session()
    hoje = _hoje_cg()
    tentativas = []
    ano, mes = hoje.year, hoje.month
    meses = []
    for _ in range(4):  # mês corrente e 3 anteriores (folha fecha depois)
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    for ano, mes in meses:
        try:
            achados = {}
            truncado = False
            for cargo in CARGOS:
                for pagina in range(1, MAX_PAGINAS + 1):
                    linhas = _linhas_lista(_consulta(sessao, cargo, ano, mes, pagina))
                    novos = [x for x in linhas if _eh_agente(x["cargo"])]
                    for x in novos:
                        achados[(x["nome"], x["cargo"])] = x
                    if len(linhas) < 15:
                        break
                else:   # 31/12/2026: lista do cargo maior que o teto — não lida até o fim
                    truncado = True
            if truncado:
                tentativas.append({"competencia": f"{ano}-{mes:02d}", "registros": len(achados),
                                   "motivo": f"lista de algum cargo passa de {MAX_PAGINAS} páginas — não verificado"})
                continue
            tentativas.append({"competencia": f"{ano}-{mes:02d}", "registros": len(achados)})
            if len(achados) < 3:
                continue
            itens = []
            for x in achados.values():
                ficha = sessao.get(x.pop("_ficha"), timeout=90)  # URL com identificador: só em memória
                ficha.raise_for_status()
                valores = parse_ficha(ficha.text)
                if not valores:
                    continue
                item = pe.item(x["nome"], x["cargo"].replace("(C) ", ""), valores["proventos"],
                               valores["descontos"], valores["liquido"], orgao=x["orgao"])
                item["remuneracaoBasica"] = valores["basica"]
                itens.append(item)
            if len(itens) >= 3:
                itens = pe.ordenar(itens)
                orgaos = " ".join(pe.norm(x.get("orgao")) for x in itens)
                faltam = [nome for nome, chave in (("Saúde", "SAUDE"),
                                                   ("Assistência Social", "ASSISTENCIA SOCIAL"))
                          if chave not in orgaos]
                return {"status": "coletado", "competencia": f"{ano}-{mes:02d}",
                        "atualizadoEm": hoje.isoformat(), "fonte": PORTAL,
                        "itens": itens, "tentativas": tentativas,
                        "naoVerificado": ([f"{' e '.join(faltam)}: não verificado — nenhuma "
                                            "titularidade dessas pastas apareceu entre os cargos "
                                            f"AGP-1 de {mes:02d}/{ano} na fonte oficial"]
                                           if faltam else [])}
        except Exception as exc:
            tentativas.append({"competencia": f"{ano}-{mes:02d}", "erro": type(exc).__name__})
    return {"status": "não verificado", "atualizadoEm": hoje.isoformat(), "fonte": PORTAL,
            "motivo": ("a consulta oficial de remuneração dos servidores não entregou a folha "
                       "do primeiro escalão nesta coleta; nenhum valor é completado por outra fonte"),
            "tentativas": tentativas, "itens": [],
            "laiPronta": {"canal": "https://sic.campogrande.ms.gov.br/", "texto": LAI_TEXTO}}


def filtrar(registros):
    """Compatibilidade: só agentes políticos; identificadores nunca atravessam."""
    saida = []
    for r in registros or []:
        cargo = str(r.get("CARGO") or r.get("cargo") or "").strip()
        funcao = str(r.get("FUNCAO") or r.get("funcao") or "").strip()
        cargo_publico = cargo if pe.eh_primeiro_escalao(cargo) else funcao
        if not pe.eh_primeiro_escalao(cargo_publico):
            continue
        nome = str(r.get("NOME") or r.get("nome") or "").strip()
        if nome:
            saida.append(pe.item(nome, cargo_publico, r.get("PROVENTOS"), r.get("DESCONTOS"),
                                 r.get("LIQUIDO"), orgao=r.get("LOTACAO") or r.get("ORGAO")))
    return pe.ordenar(saida)


def main():
    dados = coletar()
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"primeiro escalão CG: {dados['status']} ({len(dados.get('itens') or [])} agentes políticos)")


if __name__ == "__main__":
    main()
