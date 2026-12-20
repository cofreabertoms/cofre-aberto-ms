#!/usr/bin/env python3
"""
Cofre Aberto MS — folha mensal dos funcionários da Prefeitura de Campo Grande.

Fonte oficial: SIG-Transparência, consulta de remuneração dos servidores
(https://sig-transparencia.campogrande.ms.gov.br/servidores/consulta),
download JSON da própria consulta (o CSV não traz lotação nem função).

Exceção aprovada pelo dono em 19/12/2026 (prévia aprovada): nome, cargo,
função (quando a fonte informa), secretaria/órgão e remuneração básica bruta,
do maior salário para o menor, só em /prefeitura-campo-grande/funcionarios/ e
em dados/prefeitura_cg_funcionarios.json. CPF, matrícula, vínculo, admissão e
demais campos da fonte são descartados na leitura: nunca gravados, impressos
nem publicados. Lotação é só a secretaria/órgão — gabinete, setor e unidade
ficam "não verificado", com LAI pronta.

Competência: a mensal mais recente com registros ativos (01–12; o décimo
terceiro, competência 13, não entra nesta folha mensal). Competências mais
novas que retornam 0 registros ficam registradas como divergência visível,
não escondidas. Conferência um a um (ICP, sem afrouxar): segunda leitura do
mesmo download oficial, na mesma execução, comparada registro a registro
(nome, cargo, função, lotação e bruto, com duplicidades); se divergir, o
arquivo anterior é mantido e a coleta falha — divergência não é tolerada nem
completada com o número do próprio site. Pesos, fórmula e tetos do ICP não
mudam; esta folha não vira base nova do índice.

Uso: python3 scripts/coletar_prefeitura_cg_funcionarios.py
"""
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "prefeitura_cg_funcionarios.json"
PORTAL = "https://sig-transparencia.campogrande.ms.gov.br/servidores/consulta"
TETO = 46366.19  # subsídio de ministro do STF, o mesmo teto de referência dos Supersalários
UA = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)"}
MESES_BUSCA = 6  # mês corrente e 5 anteriores: folha mensal fecha depois do mês
LAI_PRONTA = (
    "Solicito, com fundamento no art. 5º, XXXIII, da Constituição Federal e nos arts. 7º, 8º, 10 e 11 "
    "da Lei nº 12.527/2011, em CSV ou XLSX, um registro por vínculo: (1) a folha de pagamento mais "
    "recente dos servidores ativos da Prefeitura de Campo Grande, com nome, cargo, função, secretaria "
    "e unidade/setor de lotação (incluindo gabinete, escola, unidade de saúde ou repartição), tipo de "
    "admissão, competência, remuneração básica bruta, demais verbas itemizadas, descontos e valor "
    "líquido; (2) a explicação dos registros com remuneração bruta zerada ou negativa na competência "
    "publicada; (3) a identificação de quem responde pelas secretarias municipais que não aparecem "
    "com titular no cargo de secretário municipal na folha publicada; (4) a data prevista de "
    "publicação das competências seguintes na consulta de remuneração dos servidores. Não solicito "
    "CPF nem matrícula. Canal: https://sic.campogrande.ms.gov.br/"
)


def _limpo(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _valor(v):
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    t = _limpo(v).replace("R$", "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def sanitizar(linhas):
    """Só os campos aprovados atravessam a leitura; o resto da fonte é descartado aqui."""
    itens = []
    for x in linhas or []:
        if _limpo(x.get("situacao")).upper() != "ATIVO":
            continue
        nome = _limpo(x.get("nomefun")).title()
        lotacao = _limpo(x.get("nome_secretaria")).title()
        bruto = _valor(x.get("vencimentos_bruto"))
        if not nome or not lotacao or bruto is None:
            continue
        # a fonte prefixa "(C) " no cargo e "(F) " na função; a prévia aprovada mostra sem o prefixo
        cargo = re.sub(r"^\([CF]\) ", "", _limpo(x.get("tipo_nome_cargo")))
        funcao = re.sub(r"^\([CF]\) ", "", _limpo(x.get("tipo_nome_funcao")))
        itens.append([nome, cargo, funcao, lotacao, bruto])
    itens.sort(key=lambda x: (-x[4], x[0]))
    return itens


def conferir(itens, relidos):
    """Conferência um a um: multiconjuntos iguais, duplicidades incluídas. Sem tolerância."""
    a, b = Counter(map(tuple, itens)), Counter(map(tuple, relidos))
    return {"registros": len(itens), "divergencias": sum((a - b).values()) + sum((b - a).values()),
            "metodo": "segunda leitura do download JSON oficial da mesma competência, na mesma "
                      "execução, comparada um a um (nome, cargo, função, lotação e bruto, com "
                      "duplicidades); CPF, matrícula e vínculo descartados na leitura"}


def competencias(hoje, n=MESES_BUSCA):
    ano, mes, out = hoje.year, hoje.month, []
    for _ in range(n):
        out.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return out


def _baixar(sessao, token, ano, mes, situacao="Ativo"):
    dados = {"_token": token, "page": "1", "download": "json", "situacao": situacao,
             "matricula": "", "cpf": "", "nome": "", "nome_secretaria": "",
             "tipo_nome_cargo": "", "tipo_nome_funcao": "",
             "competencia": f"{mes:02d}", "ano": str(ano)}
    r = sessao.post(PORTAL, data=dados, timeout=180)
    r.raise_for_status()
    linhas = r.json()
    if not isinstance(linhas, list):
        raise RuntimeError("download JSON da consulta não devolveu uma lista")
    return linhas


def _token(sessao):
    r = sessao.get(PORTAL, timeout=60)
    r.raise_for_status()
    m = re.search(r'name="_token" value="([^"]+)"', r.text)
    if not m:
        raise RuntimeError("token do formulário da consulta não encontrado")
    return m.group(1)


def _secretarias_sem_titular(itens):
    """Secretarias municipais sem secretário AGP-1 (cargo ou função) na folha."""
    com_titular, secretarias = set(), []
    for _nome, cargo, funcao, lotacao, _bruto in itens:
        if "SECRETARIO MUNICIPAL-AGP-1" in cargo or "SECRETARIO MUNICIPAL-AGP-1" in funcao:
            com_titular.add(lotacao)
        if lotacao.startswith("Secretaria Municipal") or lotacao.startswith("Secretaria Munic "):
            if lotacao not in secretarias:
                secretarias.append(lotacao)
    return [s for s in secretarias if s not in com_titular]


def montar(itens, competencia, sem_registros, inativos, pensionistas, conferencia, hoje):
    comp_txt = f"{competencia[5:]}/{competencia[:4]}"
    por_sec = {}
    for x in itens:
        s = por_sec.setdefault(x[3], [x[3], 0, 0.0])
        s[1] += 1
        s[2] = round(s[2] + x[4], 2)
    acima = [x for x in itens if x[4] > TETO]
    sem_titular = _secretarias_sem_titular(itens)
    nao_verificado = [
        "Lotação é só a secretaria/órgão: a fonte não informa gabinete, setor nem unidade de "
        "trabalho (escola, posto de saúde, repartição).",
    ]
    if sem_titular:
        nao_verificado.append(
            "Sem titular AGP-1 na folha de " + comp_txt + ": " + "; ".join(sem_titular) +
            ". Quem responde por essas pastas fica não verificado nesta folha.")
    if sem_registros:
        nao_verificado.append(
            "Competências mais novas sem registros na consulta oficial: " +
            ", ".join(f"{c[5:]}/{c[:4]}" for c in sem_registros) +
            f" (conferido em {hoje.strftime('%d/%m/%Y')}); a folha mais recente publicada é a de {comp_txt}.")
    soma = round(sum(x[4] for x in itens), 2)
    return {
        "fonte": PORTAL,
        "competencia": competencia,
        "situacao": "Ativo",
        "coletadoEm": hoje.isoformat(),
        "semCpfSemMatricula": True,
        "descricao": "Funcionários ativos da Prefeitura de Campo Grande, nome a nome: nome, cargo, "
                     "função (quando a fonte informa), lotação (secretaria/órgão) e remuneração básica "
                     "bruta. Sem CPF nem matrícula. Itens ordenados do maior salário para o menor: "
                     "[nome, cargo, função, lotação, bruto].",
        "total": len(itens),
        "somaBruto": soma,
        "mediaBruto": round(soma / len(itens), 2) if itens else 0,
        "medianaBruto": round(statistics.median(x[4] for x in itens), 2) if itens else 0,
        "porSecretaria": sorted(por_sec.values(), key=lambda s: -s[1]),
        "divergencias": {
            "brutoZero": sum(1 for x in itens if x[4] == 0),
            "brutoNegativo": sum(1 for x in itens if x[4] < 0),
            "semCargo": sum(1 for x in itens if not x[1]),
            "comFuncao": sum(1 for x in itens if x[2]),
            "acimaTeto46366_19": len(acima),
            "acimaTetoPorSecretaria": [[s, n] for s, n in
                                       Counter(x[3] for x in acima).most_common(3)],
            "nomesRepetidosGrupos": sum(1 for n in Counter(x[0] for x in itens).values() if n > 1),
            "secretariasSemTitularAGP1": sem_titular,
            "inativosForaDoBloco": inativos,
            "pensionistasForaDoBloco": pensionistas,
            "competenciasSemRegistros": sem_registros,
        },
        "conferencia": conferencia,
        "naoVerificado": nao_verificado,
        "laiPronta": LAI_PRONTA,
        "itens": itens,
    }


def coletar(sessao=None, hoje=None):
    sessao = sessao or requests.Session()
    sessao.headers.update(UA)
    hoje = hoje or _hoje_cg()
    token = _token(sessao)
    sem_registros = []
    for ano, mes in competencias(hoje):
        itens = sanitizar(_baixar(sessao, token, ano, mes))
        if not itens:
            sem_registros.append(f"{ano}-{mes:02d}")
            continue
        # conferência um a um na mesma execução, antes de gravar qualquer coisa
        relidos = sanitizar(_baixar(sessao, token, ano, mes))
        conferencia = conferir(itens, relidos)
        if conferencia["divergencias"]:
            raise RuntimeError(
                f"conferência um a um divergiu em {mes:02d}/{ano}: "
                f"{conferencia['divergencias']} registro(s) diferentes entre as duas leituras")
        inativos = len(_baixar(sessao, token, ano, mes, "Inativo"))
        pensionistas = len(_baixar(sessao, token, ano, mes, "Pensionista"))
        return montar(itens, f"{ano}-{mes:02d}", sem_registros, inativos, pensionistas,
                      conferencia, hoje)
    raise RuntimeError("nenhuma competência mensal com registros ativos na consulta oficial")


def main():
    try:
        dados = coletar()
    except Exception as e:
        print(f"❌ folha da Prefeitura CG: {e} — arquivo anterior mantido")
        sys.exit(1)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n",
                     encoding="utf-8")
    print(f"✅ folha da Prefeitura CG {dados['competencia']}: {dados['total']} registros ativos, "
          f"conferência um a um com {dados['conferencia']['divergencias']} divergências "
          f"({SAIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
