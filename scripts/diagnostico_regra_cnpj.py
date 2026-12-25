#!/usr/bin/env python3
"""Cofre Aberto MS — prévia da regra única CNPJ × CPF (item 1 de 25/12/2026), só leitura, no runner do Actions.

Desde 25/12/2026 a regra está na coleta (scripts/regra_cnpj.py). Este script roda os coletores como estão, na pasta do
runner (nada vai para o repositório), e compara com o publicado, que ainda foi coletado pela regra antiga: mede o efeito
nas prefeituras e câmaras Fiorilli (CNPJ "000…" de empresa e diárias de vereador "… DE SA"). Imprime só EMPRESA | CNPJ | VALOR de quem ganha CNPJ e a
contagem de quem perde; nunca nome nem número de pessoa física (o log do Actions é público).
"""
import json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


from regra_cnpj import cnpj_valido, cnpj_fmt  # noqa: E402 — a mesma regra da coleta


def _doc(t):
    return re.sub(r"\D", "", str(t or ""))


NOME = ("fornecedor", "contratado", "emitente", "credor", "nome", "favorecido", "razaoSocial")
VALOR = ("valor", "pago", "empenhado", "valorFinal", "valorTotal", "liquidado")


def registros(o, arq, out):
    if isinstance(o, dict):
        doc = next((o[k] for k in ("cnpj", "documento", "cnpjCpf") if k in o), None)
        if doc is not None:
            nome = next((o[k] for k in NOME if o.get(k)), None)
            val = next((o[k] for k in VALOR if isinstance(o.get(k), (int, float))), None)
            out.append((arq, str(nome or "")[:70], _doc(doc), val))
        for v in o.values():
            registros(v, arq, out)
    elif isinstance(o, list):
        for x in o:
            registros(x, arq, out)


def publicado(arq):
    r = subprocess.run(["git", "show", f"HEAD:{arq}"], capture_output=True)
    try:
        return json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        return None


def comparar(arqs):
    ganha, perde = {}, 0
    for arq in arqs:
        novo = json.load(open(arq, encoding="utf-8")) if Path(arq).exists() else None
        velho = publicado(arq)
        n, v = [], []
        registros(novo, arq, n)
        registros(velho, arq, v)
        for a, nome, d, val in n:
            if len(d) == 14 and d.startswith("000") and cnpj_valido(d):  # só a regra nova deixa passar "000…"
                k = (nome, cnpj_fmt(d))
                q, s = ganha.get(k, (0, 0.0))
                ganha[k] = (q + 1, s + (val or 0))
        perde += sum(1 for a, nome, d, val in v if len(d) == 14 and not d.startswith("000") and not cnpj_valido(d))
    return ganha, perde


# Regra antiga das diárias Fiorilli (até 25/12/2026): "S/?A" também pegava "SA" solto — pessoa "… DE SA" virava
# empresa e a diária dela era descartada. Só para medir o efeito da correção; a coleta usa cd._fiorilli_e_pj.
_PJ_ANTIGA = re.compile(r"\b(LTDA|EIRELI|EPP|S/?A|S\.A\.|INSTITUTO|ASSOCIA\w*|COOPERATIVA|AG[EÊ]NCIA|TURISMO|VIAGENS?|"
                        r"COM[EÉ]RCIO|SERVI[CÇ]OS|HOTEL|POSTO|EMPRESA|TRANSPORTES?|MUNIC[IÍ]PIO|PREFEITURA|FUNDO)\b", re.I)


def efeito_de_sa(arqs):
    """Vereadores que a regra antiga descartava das diárias (nome com "SA" solto). Só contagem e valores, sem nome."""
    import coletar_dados as cd
    linhas = []
    for arq in arqs:
        novo = json.load(open(arq, encoding="utf-8")) if Path(arq).exists() else {}
        velho = publicado(arq) or {}
        ant = {cd._fiorilli_chave_nome(v.get("nome") or ""): v for v in velho.get("vereadores") or []}
        for v in novo.get("vereadores") or []:
            nome = v.get("nome") or ""
            if _PJ_ANTIGA.search(nome) and not cd._fiorilli_e_pj(nome):
                a = ant.get(cd._fiorilli_chave_nome(nome)) or {}
                dn, da = v.get("diarias") or [], a.get("diarias") or []
                linhas.append((novo.get("cidade") or arq, len(da), len(dn),
                               round(sum(x.get("valor") or 0 for x in da), 2), round(sum(x.get("valor") or 0 for x in dn), 2)))
    return linhas


def main():
    # 25/12/2026: a regra única já está no código de coleta (scripts/regra_cnpj.py, aprovada pelo dono em 25/12/2026);
    # este diagnóstico roda os coletores como estão e compara com o publicado (coletado ainda pela regra antiga).
    alvos = (os.environ.get("PREVIA_ALVOS") or "fiorilli_pref fiorilli_cam").split()
    arqs, cam = [], []
    if "betha" in alvos or "fiorilli_pref" in alvos:
        import coletar_prefeituras_ms as cp
        cidades = set()
        if "betha" in alvos:
            cidades |= {c["cidade"] for c in json.load(open("config/betha_portais.json", encoding="utf-8"))["portais"]
                        if c["tipo"] == "prefeitura" and c.get("coletar")}
        if "fiorilli_pref" in alvos:
            cidades |= {c["cidade"] for c in json.load(open(cp.CONFIG, encoding="utf-8"))["prefeituras"]}
        print(f"== prefeituras: {len(cidades)}", flush=True)
        cp.main(cidades)
        arqs += [f"dados/prefeituras/{cp.slug(c)}.json" for c in sorted(cidades)]
    if "fiorilli_cam" in alvos:
        import coletar_camaras_ms as cm
        import coletar_dados as cd
        print(f"== câmaras Fiorilli: {len(cd.FIORILLI_CAMARAS)} (uma por vez)", flush=True)
        for cfg in cd.FIORILLI_CAMARAS:
            r = cm.coletar(dict(cfg))
            print(f"   {cfg['cidade']}: {r.get('status')} ({r.get('segundos')} s)", flush=True)
        cam = [f"dados/camaras/{cd._slug(c['cidade'])}.json" for c in cd.FIORILLI_CAMARAS]
        arqs += cam
    if "emendas" in alvos:
        import coletar_emendas_ponta as ce
        print("== emendas de ponta (sem Transferegov)", flush=True)
        ce.main(["--sem-transferegov"])
        arqs.append("dados/emendas_ponta.json")
    ganha, perde = comparar(sorted(set(a for a in arqs if Path(a).exists())))
    print(f"== GANHAM CNPJ (regra nova): {len(ganha)} favorecido(s)", flush=True)
    for (nome, c), (q, s) in sorted(ganha.items(), key=lambda x: -x[1][1]):
        print(f"   GANHA | {nome} | {c} | {q} registro(s) | R$ {s:,.2f}", flush=True)
    print(f"== PERDEM CNPJ (número de 14 dígitos inválido na fonte): {perde} registro(s)", flush=True)
    if cam:
        linhas = efeito_de_sa([a for a in cam if Path(a).exists()])
        print(f"== DIÁRIAS 'de Sa' (vereador que a regra antiga tratava como empresa): {len(linhas)} vereador(es)", flush=True)
        for cidade, qa, qn, va, vn in linhas:
            print(f"   DE_SA | {cidade} | diárias {qa} → {qn} | R$ {va:,.2f} → R$ {vn:,.2f}", flush=True)
    r = subprocess.run([sys.executable, "tests/test_cpf.py"], capture_output=True, text=True)
    print("== teste de CPF nos arquivos gerados:", (r.stdout.strip().splitlines() or ["?"])[-1], flush=True)


if __name__ == "__main__":
    main()
