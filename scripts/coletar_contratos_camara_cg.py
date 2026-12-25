#!/usr/bin/env python3
"""Cofre Aberto MS — contratos da Câmara Municipal de Campo Grande (16/12/2026).

Fonte oficial: Fiorilli SCPI do portal da Câmara, listagem JSON de contratos
(mesma família já usada para pessoal/despesas), sem login:
  GET /VersaoJson/LicitacoesEContratos/?ConectarExercicio={ano}&Listagem=Contratos
      &Ano={ano}&Empresa=1&MostraDadosConsolidado=False&ContratosApenasPublicados=False

Regras: sem nome de fiscal/servidor (RESPON/RESPON2 descartados na coleta) e sem
CPF (CPFLEG descartado). Vigente = vencimento atual >= hoje (America/Campo_Grande)
e sem encerramento/anulação. Aditivo implausível na fonte (ex.: 1008/22, aditado
de R$ 1,875 bilhão sobre inicial de R$ 150 mil) é marcado "problema na fonte" e
fica fora das somas. Os termos de aditivo um a um não são publicados no JSON
(só o total ADITADO): ficam "não verificado" com o motivo. Falha do portal
mantém o dado anterior com a data, nunca zera.
Saída: dados/camara_cg_contratos.json. Sem base nova no ICP nesta etapa.
"""
import sys as _sys
import pathlib as _pl
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora_local as _agora_local_cg  # noqa: E402
import json
import re
import time
import unicodedata
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"
ARQUIVO = DADOS / "camara_cg_contratos.json"
BASE_URL = "http://45.225.6.93:8079/transparencia"
EMPRESA_CAMARA = "1"
ANO_INICIAL = 2021


def log(m):
    print(m, flush=True)


def _sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").upper())
                   if unicodedata.category(c) != "Mn")


def valor(v):
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    t = str(v or "").replace("R$", "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def data10(v):
    t = str(v or "").strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return m.group(0)
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", t)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return None


def cnpj_fmt(v, nome=None):
    # 25/12/2026 (aprovado pelo dono em 25/12/2026): regra única de scripts/regra_cnpj.py (só CNPJ de empresa).
    from regra_cnpj import e_empresa, cnpj_fmt as _fmt
    d = re.sub(r"\D", "", str(v or ""))
    return _fmt(d) if len(d) == 14 and e_empresa(d, nome) else None


def baixar_ano(sessao, ano):
    url = (f"{BASE_URL}/VersaoJson/LicitacoesEContratos/?ConectarExercicio={ano}"
           f"&Listagem=Contratos&Ano={ano}&Empresa={EMPRESA_CAMARA}"
           "&MostraDadosConsolidado=False&ContratosApenasPublicados=False")
    ultimo = None
    for tentativa in range(3):
        try:
            r = sessao.get(url, timeout=90)
            if r.status_code != 200:
                ultimo = f"HTTP {r.status_code}"
                continue
            dados = r.json()
            if isinstance(dados, list):
                return dados
            ultimo = "resposta não é lista"
        except Exception as e:  # portal instável: retry, sem derrubar a coleta
            ultimo = type(e).__name__
        time.sleep(2 * (tentativa + 1))
    log(f" ⚠️ contratos {ano}: {ultimo}")
    return None


def converter(reg, exercicio, hoje, sancionadas):
    codigo = str(reg.get("CODIGO") or "").strip()
    inicial = valor(reg.get("VALCON"))
    aditado = valor(reg.get("ADITADO")) or 0.0
    problema = bool(inicial and inicial > 0 and aditado > 1000 * inicial)  # 1008/22: 12.500x; aluguel acumulado chega a ~629x
    venc_atual = data10(reg.get("VENCIMENTO_ATUAL"))
    encerrado = data10(reg.get("DTENCERRAMENTO"))
    anulado = data10(reg.get("DTANULA"))
    # Vigente é o universo da listagem do exercício corrente (58 em 16/12/2026):
    # contrato só em listagem antiga, mesmo com vencimento futuro, fica visível
    # fora das somas (não verificado se continua), nunca somado como vigente.
    vigente = bool(exercicio == hoje.year and venc_atual and venc_atual >= hoje.isoformat()
                   and not encerrado and not anulado and not problema)
    fora_listagem = bool(exercicio < hoje.year and venc_atual and venc_atual >= hoje.isoformat()
                         and not encerrado and not anulado)
    forma = str(reg.get("MODALI") or reg.get("LICIT") or "").strip()
    cnpj = cnpj_fmt(reg.get("INSMF"))
    alertas = []
    if problema:
        alertas.append("problema na fonte: total de aditivos implausível na própria fonte; fora das somas")
    if fora_listagem:
        alertas.append("sinal de atenção: vencimento futuro, mas fora da listagem do exercício "
                       "corrente do portal; não somado aos vigentes (não verificado se continua)")
    if inicial and inicial > 0 and aditado >= 0.25 * inicial and not problema:
        alertas.append("sinal de atenção: aditivos somam 25% ou mais do valor inicial "
                       "(o portal não separa acréscimo de prorrogação de serviço contínuo, "
                       "que renova o valor do período)")
    forma_norm = _sem_acento(forma)
    if "DISPENSA" in forma_norm or "INEXIG" in forma_norm:
        alertas.append("sinal de atenção: contratação por dispensa ou inexigibilidade")
    digitos = re.sub(r"\D", "", cnpj or "")
    if digitos and digitos in sancionadas:
        alertas.append(f"sinal de atenção: fornecedor consta em {sancionadas[digitos]} (CEIS/CNEP da CGU)")
    return {
        "codigo": codigo,
        "ano": reg.get("ANO"),
        "exercicioConsulta": exercicio,
        "fornecedor": str(reg.get("FORNECEDOR") or "").strip() or None,
        "cnpj": cnpj,
        "objeto": str(reg.get("OBJETO_COMPLETO") or "").strip() or None,
        "forma": forma or None,
        "fundamentoLegal": str(reg.get("FUNDLEGAL") or "").strip() or None,
        "processo": str(reg.get("PROCLIC") or "").strip() or None,
        "numeroModalidade": str(reg.get("NUMLICMOD") or "").strip() or None,
        "assinatura": data10(reg.get("DTASSI")),
        "vigenciaInicial": data10(reg.get("VIGENI")),
        "vigenciaFinalOriginal": data10(reg.get("VIGENF")),
        "vencimentoAtual": venc_atual,
        "encerramento": encerrado,
        "anulacao": anulado,
        "valorInicial": inicial,
        "aditado": aditado,
        "valorTotal": round((inicial or 0) + aditado, 2) if not problema else None,
        "empenhado": valor(reg.get("EMPENHADO")),
        "liquidado": valor(reg.get("LIQUIDADO")),
        "vigente": vigente,
        "problemaNaFonte": problema,
        "foraListagemExercicioAtual": fora_listagem,
        "alertas": alertas,
        "termosAditivos": "não verificado: o portal publica só o total de aditivos, "
                          "sem número, data e valor de cada termo",
    }


def sancionadas():
    try:
        d = json.load(open(DADOS / "sancoes.json", encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for e in d.get("empresas") or []:
        digitos = re.sub(r"\D", "", str(e.get("cnpj") or ""))
        if len(digitos) == 14:
            out.setdefault(digitos, e.get("cadastro") or "CEIS/CNEP")
    return out


def resumir(contratos, hoje):
    vig = [c for c in contratos if c["vigente"]]
    disp = [c for c in vig if any("dispensa ou inexigibilidade" in a for a in c["alertas"])]
    return {
        "vigentes": len(vig),
        "valorInicialVigentes": round(sum(c["valorInicial"] or 0 for c in vig), 2),
        "aditadoVigentes": round(sum(c["aditado"] or 0 for c in vig), 2),
        "valorTotalVigentes": round(sum(c["valorTotal"] or 0 for c in vig), 2),
        "comAditivoVigentes": sum(1 for c in vig if (c["aditado"] or 0) > 0),
        "dispensaInexigibilidadeVigentes": len(disp),
        "dispensaInexigibilidadeValor": round(sum(c["valorTotal"] or 0 for c in disp), 2),
        "problemaNaFonte": sum(1 for c in contratos if c["problemaNaFonte"]),
        "foraListagemExercicioAtual": sum(1 for c in contratos if c.get("foraListagemExercicioAtual")),
        "referencia": hoje.isoformat(),
    }


def coletar():
    hoje = _hoje_cg()
    sessao = requests.Session()
    sessao.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS/1.0; transparencia publica)"})
    sanc = sancionadas()
    por_codigo = {}
    anos_ok = []
    for ano in range(ANO_INICIAL, hoje.year + 1):
        regs = baixar_ano(sessao, ano)
        if regs is None:
            continue
        anos_ok.append(ano)
        for reg in regs:
            ent = str(reg.get("ENTIDADE") or "").upper()
            if ent and "CAMARA MUNICIPAL DE CAMPO GRANDE" not in _sem_acento(ent):
                continue
            c = converter(reg, ano, hoje, sanc)
            if not c["codigo"]:
                continue
            atual = por_codigo.get(c["codigo"])
            if atual is None or ano >= atual["exercicioConsulta"]:
                # problema na fonte visto em exercício anterior não some porque um
                # exercício posterior traz outro valor (1008/22: aditado implausível
                # em 2022-2024, zero depois) — fica marcado e fora das somas
                if atual and atual.get("problemaNaFonte") and not c["problemaNaFonte"]:
                    c["problemaNaFonte"] = True
                    c["vigente"] = False
                    c["valorTotal"] = None
                    c["aditadoProblemaNaFonte"] = atual.get("aditadoProblemaNaFonte") or atual.get("aditado")
                    if not any("problema na fonte" in a for a in c["alertas"]):
                        c["alertas"].insert(0, "problema na fonte: total de aditivos implausível "
                                               "em exercício anterior da própria fonte; fora das somas")
                por_codigo[c["codigo"]] = c
            elif c["problemaNaFonte"] and not atual.get("problemaNaFonte"):
                atual["problemaNaFonte"] = True
                atual["vigente"] = False
                atual["valorTotal"] = None
                atual["aditadoProblemaNaFonte"] = c.get("aditado")
                atual["alertas"].insert(0, "problema na fonte: total de aditivos implausível "
                                           "em exercício anterior da própria fonte; fora das somas")
        log(f" contratos {ano}: {len(regs)} linhas")
    if hoje.year not in anos_ok or not por_codigo:
        log(" ⚠️ Contratos da Câmara CG indisponíveis — mantendo dado anterior com a data")
        return None
    contratos = sorted(por_codigo.values(),
                       key=lambda c: (not c["vigente"], -(c["valorTotal"] or 0), c["codigo"]))
    dados = {
        "ultimaAtualizacao": _agora_local_cg().isoformat(timespec="seconds"),
        "fonte": "Portal da Transparência da Câmara Municipal de Campo Grande (Fiorilli SCPI, "
                 "listagem JSON de contratos, empresa 1)",
        "anosConsultados": anos_ok,
        "resumo": resumir(contratos, hoje),
        "contratos": contratos,
    }
    ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    r = dados["resumo"]
    log(f"✅ Contratos Câmara CG: {len(contratos)} contratos, {r['vigentes']} vigentes, "
        f"R$ {r['valorTotalVigentes']:,.2f} (inicial + aditivos)")
    return dados


if __name__ == "__main__":
    coletar()
