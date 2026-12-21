#!/usr/bin/env python3
"""
Cofre Aberto MS — Instagram: rodízio de base + ângulo sem repetir em 7 dias (28/11/2026; simulado, sem rede)

Regras: nada repetido em 7 dias (nem o tema, mesmo com ângulo diferente, nem nenhum número do post — principal e
legenda, também os dos posts de antes da regra); a mesma base + ângulo com o mesmo número principal de um post
anterior não volta nunca (número inalterado é o mesmo post: TJMS com 215 pessoas repetido em 19/12/2026); número
fraco pula o ângulo; base sem ICP liberado fica fora; sem combinação nova, não há post. A legenda termina com o
fecho padrão "Salva esse post para conferir depois e compartilha com alguém de MS".
Uso: python3 tests/test_instagram_rodizio.py   (código 1 se algum teste falhar)
"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import instagram_pautas as P  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
check(P.mesmo_numero(P.numeros("R$ 1.500.000")[0], P.numeros("R$ 1,5 milhão")[0]), "R$ 1.500.000 e R$ 1,5 milhão são o mesmo número")
check(not P.mesmo_numero(P.numeros("R$ 21,6 milhões")[0], P.numeros("R$ 25,8 milhões")[0]), "números diferentes não se confundem")
check(P.fraco("obras", "cidade com mais obras atrasadas", "2 obras") and not P.fraco("obras", "cidade com mais obras atrasadas", "6 obras"), "mínimo de 5 obras na cidade")
check(P.fraco("shows", "maior cachê", "R$ 80.000") and not P.fraco("shows", "maior cachê", "R$ 1.500.000"), "valores: mínimo de R$ 100 mil")
check(P.fraco("obras", "prazo vencido e pouco executado", "70% feita") and not P.fraco("obras", "prazo vencido e pouco executado", "46% feita"), "obra pouco executada: até 50%")

mk = lambda t, a, num, leg="": (t, a, lambda: {"tema": t, "numero": num, "legenda": leg})
pautas = [mk("shows", "total", "R$ 78,5 milhões"), mk("shows", "maior cachê", "R$ 1.500.000"), mk("obras", "total", "R$ 247 milhões"),
          mk("obras", "cidade", "2 obras"), mk("emendas", "municipio", "R$ 300 milhões")]
lib = lambda t: (t != "emendas", "ICP de emendas: divergencia" if t == "emendas" else "ok")
agora = datetime(2026, 11, 29, 15, 47)
hist = [{"tema": "shows", "data": "2026-11-25T19:19:43", "numeros": [[78200000.0, "R$"], [1500000.0, "R$"]]},
        {"tema": "shows", "data": "2026-11-28T15:48:27", "numeros": [[78500000.0, "R$"], [1500000.0, "R$"]]}]
t, a, p = P.escolher(pautas, hist, agora, lib)
check((t, a) == ("obras", "total"), f"post antigo de Shows (sem ângulo) bloqueia Shows/total e o R$ 1,5 milhão da legenda bloqueia Shows/maior cachê → {t}/{a}")
hist2 = hist + [{"tema": "obras", "angulo": "total", "numero": "R$ 247 milhões", "data": "2026-11-29T15:48:00"}]
t, a, motivo = P.escolher(pautas, hist2, datetime(2026, 11, 29, 23, 0), lib)
check(t is None and "nenhuma combinação" in motivo, "sem combinação nova (obras/cidade fraco, emendas sem ICP): o horário fica sem post")
t, a, p = P.escolher(pautas, hist2, datetime(2026, 12, 6, 23, 0), lib)
check((t, a) == ("shows", "maior cachê"), f"depois de 7 dias as combinações voltam, a nunca usada primeiro → {t}/{a}")

# 19/12/2026: supersalários saiu em 12/12 às 19h01 (pessoas acima do teto) e o robô repetiu o tema em 19/12 às
# 11h47 com outro ângulo (TJMS, 215 pessoas) — tema repetido em menos de 7 dias não entra, mesmo com ângulo novo
ss = [mk("supersalarios", "órgão com mais líquidos acima do teto", "215 pessoas",
         "No TJMS, 215 pessoas receberam líquido acima do teto de R$ 46.366.")]
hist_ss = [{"tema": "supersalarios", "angulo": "pessoas acima do teto", "numero": "2.506 pessoas",
            "numeros": [[2506.0, "pessoas"], [46366.0, "R$"]], "data": "2026-12-12T19:01:52"}]
t, a, motivo = P.escolher(ss, hist_ss, datetime(2026, 12, 19, 11, 47), lambda t: (True, "ok"))
check(t is None and "tema já publicado" in motivo, f"tema repetido em 7 dias com ângulo diferente fica fora → {motivo}")
# número só da legenda (o teto de R$ 46.366) repetido em 7 dias também bloqueia, mesmo em outro tema
ob = [mk("obras", "total", "R$ 247 milhões", "O teto é de R$ 46.366.")]
t, a, motivo = P.escolher(ob, hist_ss, datetime(2026, 12, 19, 11, 47), lambda t: (True, "ok"))
check(t is None and "já usado nos últimos 7 dias" in motivo, f"número da legenda repetido em 7 dias fica fora → {motivo}")
# a mesma combinação com o mesmo número principal de 03/12 não volta nem depois de 7 dias (número inalterado)
hist_tjms = [{"tema": "supersalarios", "angulo": "órgão com mais líquidos acima do teto", "numero": "215 pessoas",
              "numeros": [[215.0, "pessoas"], [46366.0, "R$"]], "data": "2026-12-03T15:49:01"}]
t, a, motivo = P.escolher(ss, hist_tjms, datetime(2026, 12, 19, 11, 47), lambda t: (True, "ok"))
check(t is None and "número inalterado" in motivo, f"TJMS com 215 pessoas não repete 16 dias depois → {motivo}")
# com o número principal mudado e fora dos 7 dias, a combinação pode voltar
ss_novo = [mk("supersalarios", "órgão com mais líquidos acima do teto", "230 pessoas",
              "No TJMS, 230 pessoas receberam líquido acima do teto de R$ 46.366.")]
t, a, p = P.escolher(ss_novo, hist_tjms, datetime(2026, 12, 19, 11, 47), lambda t: (True, "ok"))
check((t, a) == ("supersalarios", "órgão com mais líquidos acima do teto"),
      f"número principal novo depois de 7 dias pode voltar → {t}/{a}")

# 21/12/2026: vídeo manual de 19/12 trouxe a cota dos senadores (Soraya R$ 552.919) e o robô repetiu em 21/12
# porque tema manual não entrava no histórico — com o registro manual, tema e número ficam bloqueados em 7 dias
sen = [mk("senadores", "quem mais gastou", "R$ 552.919", "Soraya Thronicke: R$ 552.919.")]
hist_manual = [{"tema": "senadores", "angulo": "manual: cota por categoria", "numero": "R$ 552.919",
                "numeros": [[552918.54, "R$"], [1437843.45, "R$"]], "data": "2026-12-19T18:19:00"}]
t, a, motivo = P.escolher(sen, hist_manual, datetime(2026, 12, 21, 11, 47), lambda t: (True, "ok"))
check(t is None and "tema já publicado" in motivo, f"tema manual de senadores bloqueia o robô em 7 dias → {motivo}")
import json as _json
manuais = _json.load(open(ROOT / "instagram" / "temas_manuais.json", encoding="utf-8"))["publicados"]
check(any(x["tema"] == "senadores" and x["data"].startswith("2026-12-19") for x in manuais),
      "temas_manuais.json registra o vídeo manual dos senadores de 19/12")
check("temas_manuais.json" in (ROOT / "scripts" / "gerar_posts_instagram.py").read_text(encoding="utf-8"),
      "gerador soma temas_manuais.json ao histórico do rodízio")

# fecho padrão na última linha da legenda
import gerar_posts_instagram as G  # noqa: E402
leg = G.montar_legenda({"legenda": "Texto do post.", "fonte": "Fonte oficial"})
check(leg.endswith("Salva esse post para conferir depois e compartilha com alguém de MS"),
      "legenda termina com o fecho padrão")
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
