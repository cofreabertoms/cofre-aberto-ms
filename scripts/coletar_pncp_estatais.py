#!/usr/bin/env python3
"""Cofre Aberto MS — contratos das estatais de MS que não dependem do orçamento (MSGÁS e Sanesul) no PNCP.

Elas não aparecem nas despesas do Portal da Transparência de MS. O PNCP (Portal Nacional de Contratações Públicas)
recebe os contratos de toda empresa estatal (Lei 14.133/2021). CNPJ de cada uma conferido pelo nome no cadastro de
credores do Portal de MS e no cadastro da Receita já guardado (cnpj_cache). Fornecedor pessoa física sai só como
"pessoa física". Usa a mesma leitura de coletar_pncp_entes.py (janelas de um ano desde 2025).

Gera dados/pncp_estatais.json. Roda no workflow pncp-entes.yml (o PNCP só responde de dentro do GitHub).
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_pncp_entes as pe  # noqa: E402
from datas_cg import agora_local, hoje  # noqa: E402

SAIDA = pe.ROOT / "dados" / "pncp_estatais.json"
ESTATAIS = [
    {"sigla": "MSGÁS", "slug": "msgas", "cnpj": "02741679000103", "nome": "Companhia de Gás do Estado de Mato Grosso do Sul"},
    {"sigla": "SANESUL", "slug": "sanesul", "cnpj": "03982931000120", "nome": "Empresa de Saneamento de Mato Grosso do Sul S.A."},
]


def main():
    ate = hoje().strftime("%Y%m%d")
    ant = json.load(open(SAIDA, encoding="utf-8")).get("estatais", {}) if SAIDA.exists() else {}
    out = {}
    for e in ESTATAIS:
        cts, total, err = pe.contratos(e["cnpj"], ate, limite=200)
        if err and not cts and ant.get(e["slug"]):
            out[e["slug"]] = {**ant[e["slug"]], "erro": err, "naoAtualizado": True}
            print(f"  ⚠️ {e['sigla']}: {err} — mantido o anterior")
            continue
        cts = sorted(cts, key=lambda c: c.get("assinatura") or "", reverse=True)
        # 0 contrato pode ser "não publica no PNCP" ou "o PNCP não respondeu": o cadastro do órgão e as licitações desempatam
        cad = pe.get(f"https://pncp.gov.br/api/pncp/v1/orgaos/{e['cnpj']}", {}, tent=3)
        lic, _err_lic = pe.contratacoes(e["cnpj"], ate) if not cts else ([], None)
        out[e["slug"]] = {**e, "desde": pe.DESDE, "totalContratos": total, "lidos": len(cts), "contratos": cts[:60],
                          "cadastradaNoPncp": bool(cad and (cad.get("cnpj") or cad.get("razaoSocial"))), "licitacoes": len(lic),
                          "erro": err, "consultadoEm": agora_local().isoformat(timespec="seconds")}
        print(f"  {e['sigla']}: {total} contratos no PNCP desde {pe.DESDE} ({len(cts)} lidos) · cadastro no PNCP: {'sim' if cad else 'não'} · {len(lic)} licitações" + (f" ⚠️ {err}" if err else ""))
    SAIDA.write_text(json.dumps({"fonte": "PNCP — Portal Nacional de Contratações Públicas (API de consulta)", "fonteUrl": "https://pncp.gov.br",
                                 "ultimaAtualizacao": agora_local().isoformat(timespec="seconds"), "estatais": out},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ pncp_estatais.json — {len(out)} estatais")


if __name__ == "__main__":
    main()
