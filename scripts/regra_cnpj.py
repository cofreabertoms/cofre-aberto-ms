#!/usr/bin/env python3
"""Cofre Aberto MS — regra única para separar CNPJ (empresa, pode publicar) de CPF (pessoa física, nunca publicar).

25/12/2026 (erro nosso corrigido, aprovado pelo dono em 25/12/2026): três coletores (Prefeitura de CG e câmaras Fiorilli
em scripts/coletar_dados.py, scripts/coletar_betha.py e scripts/coletar_emendas_ponta.py) descartavam TODO número de 14
dígitos começado por "000", achando que era CPF completado com zeros. Isso apagava CNPJs verdadeiros, como o do Banco do
Brasil (00.000.000/0001-91). A regra passa a ser a do portal novo da Câmara de CG (scripts/coletar_portal_camara_cg.py,
24/12/2026): só é empresa o número que é CNPJ válido (dígitos verificadores certos) e cujos últimos 11 dígitos, quando
ele começa por "000", não formam um CPF válido. Na dúvida, pessoa física — CPF nunca vai para arquivo público.
"""
import re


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
# assim: 000.000.001-91 é CPF válido). Aí só é empresa se o cadastro da Receita confirmar:
#   1. o número inteiro está no cadastro já consultado pelo site (dados/cnpj_cache.json) — existe como CNPJ; ou
#   2. a raiz de 8 dígitos está no cadastro (ou em RAIZES_RECEITA) e o nome do registro começa pela mesma palavra da
#      razão social (filiais do Banco do Brasil: "BANCO DO BRASIL SA - AGENCIA …").
# 25/12/2026 (erro nosso corrigido antes de ir ao ar): a versão anterior aceitava também nome com termo de empresa
# ("BANCO", "S/A"…) sem o cadastro, e o diagnóstico das Fiorilli achou dois números com nome "BANCO DO BRASIL" que não
# existem como CNPJ na Receita (lidos como "000"+CPF, são CPFs válidos). Nome sozinho não basta; na dúvida, CPF.
# Raízes conferidas uma a uma na Receita em 25/12/2026 (BrasilAPI e o espelho minhareceita.org), além das do cadastro:
RAIZES_RECEITA = {"00000000": "BANCO DO BRASIL SA", "00000208": "BRB BANCO DE BRASILIA SA", "00000802": "HC PNEUS S/A"}
_CADASTRO = None


def _cadastro():
    """(números inteiros "000…" do cadastro, {raiz: razão social})."""
    global _CADASTRO
    if _CADASTRO is None:
        import json
        from pathlib import Path
        inteiros, raizes = set(), dict(RAIZES_RECEITA)
        try:
            cad = json.loads((Path(__file__).resolve().parent.parent / "dados" / "cnpj_cache.json").read_text(encoding="utf-8"))
            for k, v in cad.items():
                if k.startswith("000") and isinstance(v, dict) and v.get("razao"):
                    inteiros.add(k)
                    raizes.setdefault(k[:8], v["razao"])
        except (OSError, ValueError):
            pass
        _CADASTRO = (inteiros, raizes)
    return _CADASTRO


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
    inteiros, raizes = _cadastro()
    if d in inteiros:
        return True
    razao = raizes.get(d[:8])
    nome = str(nome or "").strip()
    return bool(razao and nome and "*" not in nome and _primeira_palavra(razao) == _primeira_palavra(nome))


def cnpj_fmt(d):
    d = so_digitos(d)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


# 25/12/2026 (aprovado pelo dono em 25/12/2026): pessoa física sem NENHUM dígito do CPF, em qualquer formato — nem o do
# Portal da Transparência (***.123.456-**), porque outras fontes publicam outros pedaços e, somados, remontam o CPF.
MASCARA_PF = "***.***.***-**"


def e_pessoa_fisica(doc):
    """Documento com cara de CPF: 11 dígitos, 14 com "000" que não é empresa, ou máscara da fonte com * ou X."""
    t = str(doc or "")
    d = so_digitos(t)
    return len(d) == 11 or (len(d) == 14 and d.startswith("000")) or (bool(re.search(r"[*xX]{2,}", t)) and len(d) < 14)


def documento_publico(doc, nome=None):
    """O que pode ir para arquivo público no campo de documento de um favorecido — regra única de todos os coletores:
    CNPJ de empresa (formatado) | MASCARA_PF para pessoa física (nenhum dígito) | None (vazio ou número inválido)."""
    d = so_digitos(doc)
    if len(d) == 14 and e_empresa(d, nome):
        return cnpj_fmt(d)
    if e_pessoa_fisica(doc):
        return MASCARA_PF
    return None
