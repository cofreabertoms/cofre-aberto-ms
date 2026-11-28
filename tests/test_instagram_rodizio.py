#!/usr/bin/env python3
"""
Cofre Aberto MS — Instagram: rodízio de base + ângulo sem repetir em 7 dias (28/11/2026; simulado, sem rede)

Regras: nada repetido em 7 dias (nem base + ângulo, nem o número principal, também os números das legendas dos posts de
antes da regra); número fraco pula o ângulo; base sem ICP liberado fica fora; sem combinação nova, não há post.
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
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
