"""Betha (14/12/2026, expansão do interior por ordem do dono): com o token anônimo
pedido direto ao OAuth público do portal (sem navegador e sem login), a entidade das
câmaras de Rio Brilhante, Nova Andradina e Deodápolis foi confirmada pelo nome e pelo
IBGE em /api/portal; entraram também as câmaras de Bodoquena e Rio Verde de Mato Grosso
e as prefeituras de Bodoquena, Itaquiraí, Nova Andradina e Novo Horizonte do Sul.
Na leva seguinte entraram as câmaras de Fátima do Sul, Laguna Carapã e Mundo Novo:
32 portais (16 prefeituras e 16 câmaras), coleta ligada em 16 prefeituras e 14 câmaras
(Rio Verde de Mato Grosso sem dados coletáveis)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


d = json.load(open(ROOT / "config" / "betha_portais.json", encoding="utf-8"))
portais = {(x["tipo"], x["cidade"]): x for x in d["portais"]}
esperado = {("camara", "Rio Brilhante"): ("5007208", "1Ky6jhx6LPIGRklhLS_wGQ=="),
            ("camara", "Nova Andradina"): ("5006200", "g8W2Erf-PDWAlWuD2fif9w=="),
            ("camara", "Deodápolis"): ("5003454", "UhKGlSEgXD68Aun9tfrP6w=="),
            ("camara", "Bodoquena"): ("5002159", "P3NgJr84krRnV6tC4CRf2Q=="),
            ("camara", "Rio Verde de Mato Grosso"): ("5007406", "Tk5SP_-6D2_7Za3CsW9i7w=="),
            ("prefeitura", "Bodoquena"): ("5002159", "9thTqEHpf4m-Nn7nTliYbw=="),
            ("prefeitura", "Itaquiraí"): ("5004601", "RcmjApscCF9ACTYCjyKfrQ=="),
            ("prefeitura", "Nova Andradina"): ("5006200", "xBsjdcJl2sm6vP6blTxkvw=="),
            ("prefeitura", "Novo Horizonte do Sul"): ("5006259", "i6nD94jVj-R0_tWK4pLJiQ==")}
for (tipo, cidade), (ibge, hash_) in esperado.items():
    x = portais.get((tipo, cidade)) or {}
    check(x.get("ibge") == ibge and x.get("hash") == hash_,
          f"{tipo} de {cidade}: hash+IBGE registrados")
    check(bool(x.get("nomeConfirmado")) and x.get("confirmadoEm") == "2026-12-14",
          f"{tipo} de {cidade}: entidade confirmada pelo nome em 14/12/2026")
    check(bool(x.get("fonteHash")), f"{tipo} de {cidade}: fonte do hash citada")
check(len(d["portais"]) == 33, "33 portais Betha registrados (16 prefeituras e 17 câmaras)")
ligados = {(x["tipo"], x["cidade"]) for x in d["portais"] if x.get("coletar")}
esperados = {(tipo, cidade) for cidade in
             ("Dourados", "Rio Brilhante", "Nova Andradina", "Deodápolis", "Bodoquena",
              "Fátima do Sul", "Laguna Carapã", "Mundo Novo", "Taquarussu")
             for tipo in ("camara", "prefeitura")} | {
             ("prefeitura", c) for c in ("Angélica", "Caarapó", "Fátima do Sul", "Laguna Carapã",
             "Maracaju", "Mundo Novo", "Porto Murtinho", "Itaquiraí", "Novo Horizonte do Sul",
             "Rio Verde de Mato Grosso")} | {
             ("camara", c) for c in ("Caarapó", "Maracaju", "Batayporã", "Novo Horizonte do Sul",
             "Porto Murtinho", "Itaquiraí")}
check(ligados == esperados,
      "coleta Betha ligada nas 16 prefeituras + 15 câmaras (19/12/2026: Rio Verde fora do Betha direto — coleta pelo Quality com diárias Betha; Batayporã sem consulta detalhada; câmara de Angélica fora, coleta pelo Quality)")
check(not (d.get("portaisNaoVerificados") or []),
      "nenhum portal Betha pendente de confirmação de entidade")
cam = json.load(open(ROOT / "config" / "camaras_ms.json", encoding="utf-8"))["camaras"]
deo = next((c for c in cam if c["cidade"] == "Deodápolis"), {})
check(bool(deo) and "Betha" in deo.get("sistema", "") and not deo.get("dadosUrl"),
      "Deodápolis acompanhada, sem coleta ligada")
html = (ROOT / "camara-municipal" / "deodapolis" / "index.html").read_text(encoding="utf-8")
check("não verificado" in html, "página de Deodápolis mostra não verificado")
sys.exit(1 if erros else 0)
