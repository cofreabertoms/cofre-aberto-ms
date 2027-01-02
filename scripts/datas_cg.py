#!/usr/bin/env python3
"""Cofre Aberto MS — data e hora de Campo Grande (America/Campo_Grande) para tudo que o site mostra com data (03/12/2026).

O GitHub Actions e os servidores rodam em UTC: das 20h à meia-noite de Campo Grande, date.today() já é o dia seguinte
(a nota de correção da ALEMS publicada em 03/12/2026 às 23h35 saiu como 04/12/2026, válida até 04/03/2027).
Use sempre hoje() / agora() daqui, e datas_nota() para a data de uma nota de correção e o fim dos 90 dias.
"""
import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Campo_Grande")
DIAS_NOTA = 90  # CLAUDE.md: nota de correção datada, visível por 90 dias


def _simulada():
    """Data simulada para rodar a suíte "como se fosse" outro dia (varredura da virada, pedido do dono de 01/01/2027):
    COFRE_HOJE=AAAA-MM-DD (meio-dia de Campo Grande). Só para testes; a coleta nunca define essa variável."""
    v = os.environ.get("COFRE_HOJE", "").strip()
    if not v:
        return None
    return datetime.fromisoformat(v + ("" if "T" in v else "T12:00:00")).replace(tzinfo=FUSO)


def agora(quando=None):
    """Data e hora em Campo Grande. `quando` (datetime com fuso; sem fuso = UTC) serve para os testes."""
    q = quando or _simulada() or datetime.now(timezone.utc)
    if q.tzinfo is None:
        q = q.replace(tzinfo=timezone.utc)
    return q.astimezone(FUSO)


def agora_local(quando=None):
    """Data e hora de Campo Grande SEM fuso (naive), no mesmo formato que o site sempre gravou ("2026-12-03T00:37:27")."""
    return agora(quando).replace(tzinfo=None)


def real():
    """Relógio de verdade (ignora COFRE_HOJE): para "há quantos dias o dado foi coletado" nos testes de frescor."""
    return datetime.now(timezone.utc).astimezone(FUSO)


def hoje(quando=None):
    """Dia de hoje em Campo Grande (date)."""
    return agora(quando).date()


def datas_nota(quando=None, dias=DIAS_NOTA):
    """(data da nota, último dia em que aparece), em AAAA-MM-DD, no dia de Campo Grande."""
    d = hoje(quando)
    return d.isoformat(), (d + timedelta(days=dias)).isoformat()


if __name__ == "__main__":
    print("agora em Campo Grande:", agora().isoformat(timespec="minutes"), "| nota de hoje:", datas_nota())
