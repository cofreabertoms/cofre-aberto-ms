#!/usr/bin/env python3
"""
Cofre Aberto MS — despesa do Estado de MS declarada ao Tesouro (SICONFI).

Fonte oficial: SICONFI/Tesouro Nacional, ente 50 (Mato Grosso do Sul):
- RREO Anexo 02: despesa por função (área) e subfunção, empenhado e liquidado
  até o bimestre, somando exceto intra-orçamentárias + intra-orçamentárias;
- RREO Anexo 01: despesa por grupo de natureza (pessoal, juros, outras
  correntes, investimentos, inversões, amortização), empenhado/liquidado/pago;
- MSC orçamentária do último mês do bimestre: empenhado por natureza de
  despesa completa (categoria, grupo, modalidade e elemento — 6 dígitos).

É a declaração do próprio Estado ao Tesouro, com período fechado (bimestre).
Não substitui nem reconcilia em silêncio com o Portal da Transparência do
Estado, que é diário: a página do Governo mostra os dois lado a lado, com a
diferença visível. Se o SICONFI não responder, o arquivo anterior é mantido;
sem arquivo anterior, grava "não verificado" com o motivo.

Gera dados/siconfi_estado.json. Roda na coleta diária.
"""
import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora_local as _agora_local_cg  # noqa: E402 — datas em Campo Grande
import json, sys, time
from collections import defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "siconfi_estado.json"
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
H = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)"}
ANO = _hoje_cg().year
ENTE_MS = 50  # só Mato Grosso do Sul

FUNCOES = ["Legislativa", "Judiciária", "Essencial à Justiça", "Administração", "Defesa Nacional",
           "Segurança Pública", "Relações Exteriores", "Assistência Social", "Previdência Social",
           "Saúde", "Trabalho", "Educação", "Cultura", "Direitos da Cidadania", "Urbanismo",
           "Habitação", "Saneamento", "Gestão Ambiental", "Ciência e Tecnologia", "Agricultura",
           "Organização Agrária", "Indústria", "Comércio e Serviços", "Comunicações", "Energia",
           "Transporte", "Desporto e Lazer", "Encargos Especiais"]

GRUPOS_NATUREZA = [  # (cod_conta do RREO-Anexo 01, rótulo nosso)
    ("PessoalEEncargosSociais", "Pessoal e encargos sociais"),
    ("JurosEEncargosDaDivida", "Juros e encargos da dívida"),
    ("OutrasDespesasCorrentes", "Outras despesas correntes"),
    ("Investimentos", "Investimentos"),
    ("InversoesFinanceiras", "Inversões financeiras"),
    ("AmortizacaoDaDivida", "Amortização da dívida"),
]

# Rótulos dos elementos de despesa mais comuns (natureza de 6 dígitos);
# elemento fora da lista aparece pelo código, sem nome inventado.
ELEMENTOS = {
    "319001": "Aposentadorias e reformas", "319003": "Pensões", "319004": "Contratação por tempo determinado",
    "319005": "Outros benefícios previdenciários", "319007": "Contribuição a entidades fechadas de previdência",
    "319008": "Outros benefícios assistenciais", "319009": "Salário-família", "319011": "Vencimentos e vantagens fixas",
    "319012": "Vencimentos e vantagens fixas (militar)", "319013": "Obrigações patronais",
    "319016": "Outras despesas variáveis", "319017": "Outras despesas variáveis (militar)",
    "319034": "Outras despesas de pessoal (terceirização)", "319091": "Sentenças judiciais (pessoal)",
    "319092": "Despesas de exercícios anteriores (pessoal)", "319094": "Indenizações trabalhistas",
    "319113": "Obrigações patronais (intra-orçamentária)", "319191": "Sentenças judiciais (intra-orçamentária)",
    "329021": "Juros sobre a dívida por contrato", "329022": "Outros encargos sobre a dívida",
    "334041": "Contribuições a municípios", "334081": "Distribuição constitucional/legal de receitas",
    "334141": "Transferências a municípios (fundo a fundo)",
    "335041": "Contribuições a instituições privadas", "335043": "Subvenções sociais",
    "335085": "Contrato de gestão", "336041": "Contribuições (intra-orçamentária)",
    "337241": "Contribuições a consórcios públicos", "337341": "Contribuições a consórcios (rateio)",
    "339008": "Outros benefícios assistenciais", "339014": "Diárias", "339030": "Material de consumo",
    "339031": "Premiações", "339032": "Material de distribuição gratuita", "339033": "Passagens e locomoção",
    "339034": "Outras despesas de pessoal (terceirização)", "339035": "Serviços de consultoria",
    "339036": "Outros serviços de terceiros (pessoa física)", "339037": "Locação de mão de obra",
    "339039": "Outros serviços de terceiros (pessoa jurídica)", "339040": "Serviços de tecnologia da informação",
    "339046": "Auxílio-alimentação", "339047": "Obrigações tributárias e contributivas",
    "339048": "Outros auxílios financeiros a pessoas físicas", "339049": "Auxílio-transporte",
    "339091": "Sentenças judiciais", "339092": "Despesas de exercícios anteriores",
    "339093": "Indenizações e restituições", "339139": "Outros serviços de terceiros (intra-orçamentária)",
    "339147": "Obrigações tributárias (intra-orçamentária)", "339193": "Indenizações (intra-orçamentária)",
    "444041": "Contribuições de capital", "444042": "Auxílios de capital",
    "445042": "Auxílios de capital a instituições privadas",
    "449051": "Obras e instalações", "449052": "Equipamentos e material permanente",
    "449061": "Aquisição de imóveis", "449092": "Despesas de exercícios anteriores (capital)",
    "449093": "Indenizações e restituições (capital)",
    "459061": "Aquisição de imóveis (inversão)", "459065": "Constituição/aumento de capital de empresas",
    "459066": "Concessão de empréstimos e financiamentos",
    "469071": "Principal da dívida contratual resgatado", "469077": "Principal corrigido da dívida",
}


def get(caminho, params):
    for t in range(3):
        try:
            r = requests.get(f"{API}/{caminho}", params=params, headers=H, timeout=120)
            if r.status_code == 200:
                return r.json()
        except (requests.RequestException, ValueError):
            pass
        time.sleep(3 * (t + 1))
    return None


def rreo(anexo, periodo):
    j = get("rreo", {"an_exercicio": ANO, "nr_periodo": periodo, "co_tipo_demonstrativo": "RREO",
                     "no_anexo": anexo, "co_esfera": "E", "id_ente": ENTE_MS})
    return (j or {}).get("items") or []


def funcoes(itens):
    """{função: {empenhado, liquidado}} somando exceto intra + intra; subfunções à parte."""
    func, sub = defaultdict(lambda: {"empenhado": 0.0, "liquidado": 0.0}), defaultdict(float)
    atual = None
    for x in itens:
        conta, coluna = x.get("conta") or "", x.get("coluna") or ""
        if conta in FUNCOES:
            atual = conta
            if coluna.startswith("DESPESAS EMPENHADAS ATÉ"):
                func[conta]["empenhado"] += float(x.get("valor") or 0)
            elif coluna.startswith("DESPESAS LIQUIDADAS ATÉ"):
                func[conta]["liquidado"] += float(x.get("valor") or 0)
        elif atual and coluna.startswith("DESPESAS EMPENHADAS ATÉ") and not conta.startswith("DESPESAS") \
                and not conta.startswith("TOTAL"):
            sub[(atual, conta)] += float(x.get("valor") or 0)
    lista = [{"funcao": f, "empenhado": round(v["empenhado"], 2), "liquidado": round(v["liquidado"], 2),
              "subfuncoes": [{"subfuncao": s, "empenhado": round(val, 2)}
                             for (ff, s), val in sorted(sub.items(), key=lambda kv: -kv[1]) if ff == f]}
             for f, v in func.items()]
    return sorted(lista, key=lambda x: -x["empenhado"])


def grupos(itens):
    por_cod = defaultdict(dict)
    for x in itens:
        coluna = x.get("coluna") or ""
        chave = ("empenhado" if coluna.startswith("DESPESAS EMPENHADAS ATÉ")
                 else "liquidado" if coluna.startswith("DESPESAS LIQUIDADAS ATÉ")
                 else "pago" if coluna.startswith("DESPESAS PAGAS ATÉ") else None)
        if chave:
            por_cod[x.get("cod_conta")][chave] = round(float(x.get("valor") or 0), 2)
    # exceto intra + intra = total declarado (Anexo 01 separa os dois blocos)
    out = []
    for cod, rotulo in GRUPOS_NATUREZA:
        v = por_cod.get(cod) or {}
        out.append({"grupo": rotulo, **{k: v.get(k, 0) for k in ("empenhado", "liquidado", "pago")}})
    totais = {k: (por_cod.get("TotalDespesas") or {}).get(k, 0) for k in ("empenhado", "liquidado", "pago")}
    return out, totais


def naturezas(mes):
    """Empenhado por natureza de 6 dígitos na MSC do mês (contas de empenho 6221301–6221304)."""
    itens, offset = [], 0
    while True:
        j = get("msc_orcamentaria", {"id_ente": ENTE_MS, "an_referencia": ANO, "me_referencia": mes,
                                     "co_tipo_matriz": "MSCC", "classe_conta": 6,
                                     "id_tv": "ending_balance", "offset": offset})
        if j is None:
            return None
        itens += j.get("items") or []
        if not j.get("hasMore"):
            break
        offset += len(j.get("items") or [])
    soma = defaultdict(float)
    for i in itens:
        if str(i.get("conta_contabil"))[:7] in ("6221301", "6221302", "6221303", "6221304") \
                and i.get("natureza_conta") == "C" and i.get("natureza_despesa"):
            soma[str(i["natureza_despesa"])[:6]] += float(i.get("valor") or 0)
    return [{"natureza": k, "elemento": ELEMENTOS.get(k, "não verificado (elemento fora da nossa lista de rótulos)"),
             "empenhado": round(v, 2)} for k, v in sorted(soma.items(), key=lambda kv: -kv[1])]


def main():
    anterior = {}
    try:
        anterior = json.load(open(SAIDA, encoding="utf-8"))
    except Exception:
        pass
    periodo, anexo02 = None, []
    for per in range(6, 0, -1):
        anexo02 = rreo("RREO-Anexo 02", per)
        if anexo02:
            periodo = per
            break
    if not periodo:
        if anterior.get("funcoes"):
            print("⚠️ SICONFI sem resposta — arquivo anterior mantido")
            return
        SAIDA.write_text(json.dumps({
            "ano": ANO, "ultimaAtualizacao": _agora_local_cg().isoformat(timespec="seconds"),
            "naoVerificado": "o SICONFI/Tesouro não respondeu na coleta e ainda não há declaração guardada do Estado",
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        print("⚠️ SICONFI sem resposta — gravado não verificado com motivo")
        return
    anexo01 = rreo("RREO-Anexo 01", periodo)
    grp, totais = grupos(anexo01)
    mes = 2 * periodo
    nat = naturezas(mes)
    saida = {
        "ano": ANO, "periodo": periodo, "mesReferencia": f"{mes:02d}/{ANO}",
        "ultimaAtualizacao": _agora_local_cg().isoformat(timespec="seconds"),
        "fonte": "SICONFI/Tesouro Nacional — RREO Anexos 01 e 02 e MSC orçamentária do Estado de MS (ente 50)",
        "fonteUrl": f"{API}/rreo?an_exercicio={ANO}&nr_periodo={periodo}&co_tipo_demonstrativo=RREO"
                    f"&no_anexo=RREO-Anexo%2002&co_esfera=E&id_ente={ENTE_MS}",
        "totais": totais, "funcoes": funcoes(anexo02), "gruposNatureza": grp,
        "gruposEscopo": "exceto intra-orçamentárias (o Anexo 01 separa esse bloco; funções e naturezas somam o total)",
        "naturezas": nat or [],
    }
    if nat is None:
        saida["naturezasNaoVerificado"] = "a MSC orçamentária do mês não respondeu nesta coleta"
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ siconfi_estado.json — RREO {periodo}º bimestre/{ANO} (até {mes:02d}/{ANO}), "
          f"{len(saida['funcoes'])} funções, {len(saida['naturezas'])} naturezas, "
          f"empenhado R$ {totais.get('empenhado', 0):,.2f}")


if __name__ == "__main__":
    main()
