#!/usr/bin/env python3
"""Cofre Aberto MS — prévia da regra única CNPJ × CPF (item 1 de 25/12/2026), só leitura, no runner do Actions.

A regra nova continua FORA da coleta até o dono ver a lista: este script carrega uma cópia dela, aplica só em memória
nos coletores Betha e de emendas (troca de função em tempo de execução), roda os coletores na pasta do runner (nada vai
para o repositório) e compara com o que está publicado. Imprime só EMPRESA | CNPJ | VALOR de quem ganha CNPJ e a
contagem de quem perde; nunca nome nem número de pessoa física (o log do Actions é público).
"""
import json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


def so_digitos(t):
    return re.sub(r"\D", "", str(t or ""))


def cnpj_valido(d):
    if len(d) != 14 or not d.isdigit() or len(set(d)) == 1:
        return False

    def dv(base, pesos):
        r = sum(int(x) * w for x, w in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    return d[12] == dv(d[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) and d[13] == dv(d[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def cpf_valido(d):
    if len(d) != 11 or not d.isdigit() or len(set(d)) == 1:
        return False
    for n in (9, 10):
        r = sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10 % 11 % 10
        if r != int(d[n]):
            return False
    return True


# Caso ambíguo: o número vale como CNPJ e também como "000" + CPF válido (o do Banco do Brasil, 00.000.000/0001-91, é
# assim: 000.000.001-91 é CPF válido). Aí só é empresa se o cadastro da Receita já consultado pelo site
# (dados/cnpj_cache.json, pela raiz de 8 dígitos) tiver a razão social e o nome do registro começar pela mesma palavra,
# ou se o nome tiver termo inequívoco de empresa. "SA" e "ME" soltos não contam (há pessoas "… DE SA"); na dúvida, CPF.
EMPRESA_FORTE = re.compile(r"(\bS\.A\.?(?=\s|$)|\bS/A\b|\b(BANCO|LTDA|EIRELI|COOPERATIVA|ASSOCIA\w*|INSTITUTO|FUNDA[CÇ][AÃ]O|"
                           r"COMPANHIA|SINDICATO|COM[EÉ]RCIO|IND[UÚ]STRIA|SERVI[CÇ]OS|CONSTRU[CT]\w*|DISTRIBUIDORA|"
                           r"ENGENHARIA|CONSULTORIA|TECNOLOGIA|HOSPITALAR|FARMAC[EÊ]UTICA|EMPREENDIMENTOS|PARTICIPA[CÇ][OÕ]ES)\b)", re.I)
_CADASTRO = None


def _razao_receita(d):
    global _CADASTRO
    if _CADASTRO is None:
        import json
        from pathlib import Path
        try:
            cad = json.loads((Path(__file__).resolve().parent.parent / "dados" / "cnpj_cache.json").read_text(encoding="utf-8"))
            _CADASTRO = {k[:8]: v.get("razao") for k, v in cad.items()
                         if k.startswith("000") and isinstance(v, dict) and v.get("razao")}
        except (OSError, ValueError):
            _CADASTRO = {}
    return _CADASTRO.get(d[:8])


def _primeira_palavra(t):
    import unicodedata
    w = re.sub(r"[^A-Z0-9 ]", " ", unicodedata.normalize("NFKD", str(t or "").upper()).encode("ascii", "ignore").decode()).split()
    return w[0] if w else ""


def e_empresa(doc, nome=None):
    """True só para CNPJ válido que não seja CPF completado com zeros à esquerda (ver docstring do módulo).
    nome: o favorecido do mesmo registro, usado só no caso ambíguo (vale como CNPJ e como "000"+CPF)."""
    d = so_digitos(doc)
    if not cnpj_valido(d):
        return False
    if not (d.startswith("000") and cpf_valido(d[3:])):
        return True
    razao = _razao_receita(d)
    nome = str(nome or "").strip()
    if razao and nome and "*" not in nome and _primeira_palavra(razao) == _primeira_palavra(nome):
        return True
    return bool(nome) and "*" not in nome and bool(EMPRESA_FORTE.search(nome))


def cnpj_fmt(d):
    d = so_digitos(d)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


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


def main():
    import coletar_betha as cb, coletar_emendas_ponta as ce, coletar_prefeituras_ms as cp
    orig_doc = cb.documento

    def documento(doc, nome=None):
        d = _doc(doc)
        if len(d) == 14 and e_empresa(d, nome):
            return cnpj_fmt(d)
        if len(d) == 14:
            return "***.***.***-**" if d.startswith("000") else None
        return orig_doc(doc)
    cb.documento = documento
    orig_reg = ce.registro

    def registro(ctx, **kw):
        r = orig_reg(ctx, **kw)
        d = _doc(kw.get("documento"))
        if len(d) == 14 and e_empresa(d, kw.get("fornecedor")) and not r.get("cnpj"):
            r["cnpj"], r["fornecedor"] = d, kw.get("fornecedor") or r.get("fornecedor")
        elif len(d) == 14 and not e_empresa(d, kw.get("fornecedor")) and r.get("cnpj"):
            r["cnpj"] = None
        return r
    ce.registro = registro
    alvos = (os.environ.get("PREVIA_ALVOS") or "betha emendas").split()
    arqs = []
    if "betha" in alvos:
        cidades = [c["cidade"] for c in json.load(open("config/betha_portais.json", encoding="utf-8"))["portais"]
                   if c["tipo"] == "prefeitura" and c.get("coletar")]
        print(f"== prefeituras Betha: {len(cidades)}", flush=True)
        cp.main(set(cidades))
        arqs += [f"dados/prefeituras/{cp.slug(c)}.json" for c in cidades]
    if "emendas" in alvos:
        print("== emendas de ponta (sem Transferegov)", flush=True)
        ce.main(["--sem-transferegov"])
        arqs.append("dados/emendas_ponta.json")
    ganha, perde = comparar(sorted(set(a for a in arqs if Path(a).exists())))
    print(f"== GANHAM CNPJ (regra nova): {len(ganha)} favorecido(s)", flush=True)
    for (nome, c), (q, s) in sorted(ganha.items(), key=lambda x: -x[1][1]):
        print(f"   GANHA | {nome} | {c} | {q} registro(s) | R$ {s:,.2f}", flush=True)
    print(f"== PERDEM CNPJ (número de 14 dígitos inválido na fonte): {perde} registro(s)", flush=True)
    r = subprocess.run([sys.executable, "tests/test_cpf.py"], capture_output=True, text=True)
    print("== teste de CPF nos arquivos gerados:", (r.stdout.strip().splitlines() or ["?"])[-1], flush=True)


if __name__ == "__main__":
    main()
