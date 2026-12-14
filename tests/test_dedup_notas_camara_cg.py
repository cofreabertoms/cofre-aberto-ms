#!/usr/bin/env python3
"""
Cofre Aberto MS — Câmara CG: duplicidade da nossa leitura das notas (sem rede)

Regressão de 14/12/2026: a mesma nota estava registrada duas vezes (linha limpa
com o nº no campo nf + linha da releitura OCR com o nº embutido na descrição).
68 grupos com mesma data/fornecedor/valor; só sai a cópia com o mesmo nº de
documento confirmado dos dois lados (61). Sem confirmação ou com nº diferente,
nada é removido.

Uso: python3 tests/test_dedup_notas_camara_cg.py   (código 1 se algum teste falhar)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validar_camara_cg as v  # noqa: E402
import coletar_verba_camara_cg as c  # noqa: E402

oks, erros = [], []


def checa(nome, cond):
    (oks if cond else erros).append(nome)


def nota(data, forn, valor, nf=None, desc="", desc_ocr=None, origem=None):
    d = {"data": data, "fornecedor": forn, "valor": valor, "nf": nf, "descricao": desc, "ato": "ATO 027"}
    if desc_ocr:
        d["descricaoOCR"] = desc_ocr
    if origem:
        d["origem"] = origem
    return d


# nº do documento: campo nf, descrição e descricaoOCR, com zeros e OCR
checa("nf simples", v.numero_documento(nota("2026-02-04", "X", 700, nf="325")) == "325")
checa("doc embutido NFSOOOO", v.numero_documento(nota("2026-02-04", "X", 700, desc="NFSOOOO00325 - LOCAÇÃO")) == "325")
checa("doc embutido NFCOOO", v.numero_documento(nota("2026-03-17", "X", 350.09, desc="NFCOOO799896 GASOLINA")) == "799896")
checa("doc na descricaoOCR", v.numero_documento(nota("2026-02-02", "X", 4000, desc="SERVIÇOS", desc_ocr="NF:00162/U SERVIÇOS")) == "162")
checa("recibo alfanumérico", v.numero_documento(nota("2026-05-08", "X", 5500, desc="Recibo nº 2CO66CO6 LOCAÇÃO")) == "2CO66CO6")
checa("sem documento", v.numero_documento(nota("2026-01-19", "X", 350.29, nf="—", desc="Telefonia")) is None)

# confirmado: sai a cópia OCR, fica a linha limpa com a origem completada
limpa = nota("2026-02-04", "ANDRE G. DE SOUZA", 700.0, nf="325", desc="Locação de Software")
ocr = nota("2026-02-04", "ANDRE G. DE SOUZA", 700.0, desc="NFSOOOO00325 - LOCAÇÃO DE SOFTWARE",
           origem={"pdf": "abc", "pagina": 2})
ficam, removidas = v.deduplicar_notas([limpa, ocr])
checa("confirmado remove 1", len(ficam) == 1 and len(removidas) == 1 and removidas[0]["documento"] == "325")
checa("fica a linha limpa", ficam[0] is limpa and ficam[0]["origem"]["pdf"] == "abc")

# sem confirmação (nº só de um lado): nada sai
ficam, removidas = v.deduplicar_notas([
    nota("2026-05-21", "CONECTA GESTOR LTDA", 250.0, nf="—", desc="Software – Maio"),
    nota("2026-05-21", "CONECTA GESTOR LTDA", 250.0, nf="s-e3429", desc="Locação de software")])
checa("sem confirmação não remove", len(ficam) == 2 and not removidas)

# nº diferente dos dois lados: nada sai
ficam, removidas = v.deduplicar_notas([
    nota("2026-01-27", "—", 4000.0, nf="29", desc="Locação de veículo"),
    nota("2026-01-27", "—", 4000.0, nf="30", desc="Locação de veículo")])
checa("nº diferente não remove", len(ficam) == 2 and not removidas)

# grupo de 3: só o par com o mesmo recibo deduplica; o mês diferente fica
ficam, removidas = v.deduplicar_notas([
    nota("2026-05-08", "A.P.N LOCACOES LTDA", 5500.0, nf="2CO66CO6", desc="Locação – Março"),
    nota("2026-05-08", "A.P.N LOCACOES LTDA", 5500.0, nf="141866B1", desc="Locação – Abril"),
    nota("2026-05-08", "A.P.N LOCACOES LTDA", 5500.0, desc="Recibo nº 2CO66CO6 LOCAÇÃO - MARÇO")])
checa("grupo de 3 remove só a cópia", len(ficam) == 2 and len(removidas) == 1)

# trava no coletor: chave ignora zeros à esquerda e lê o nº da descrição
checa("chave_dedup zeros", c.chave_dedup("2026-02-04", 700.0, "000325") == c.chave_dedup("2026-02-04", 700.0, "325"))
checa("coletor lê doc da descrição", c.doc_da_descricao("NFSOOOO00325 - LOCAÇÃO") == "325")
checa("coletor doc da nota antiga", c.doc_da_nota({"nf": None, "descricao": "NFCOOO799896 GASOLINA"}) == "799896")

for e in erros:
    print("❌", e)
print(f"✅ {len(oks)} checagens OK · ❌ {len(erros)} erros")
sys.exit(1 if erros else 0)
