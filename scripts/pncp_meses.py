#!/usr/bin/env python3
"""
Cofre Aberto MS — rodízio dos meses lidos no PNCP (coletores de Aluguéis e de Shows), aprovado pelo dono em 03/12/2026.

O PNCP está lento (≈ 20 s por página) e reler o ano inteiro todo dia não cabe no tempo do passo: os meses do fim da
fila (os mais novos, quando a leitura começava em janeiro) ficavam sem leitura completa.

  ordem        mês atual e mês anterior primeiro (os mais novos antes), todo dia; depois os meses fechados, primeiro os
               nunca lidos por inteiro e os de leitura completa mais antiga (empate: o mais novo antes). Lê na ordem até o
               tempo acabar.
  situação     cada mês termina a coleta como
                 "lido"      leitura completa nesta coleta
                 "em_dia"    mês fechado não relido por inteiro nesta coleta, mas com leitura completa há até
                             DIAS_RODIZIO (7) dias: fica com os dados da última leitura completa, sem falha
                 "atrasado"  mês atual ou anterior sem leitura completa nesta coleta, ou mês fechado sem leitura completa
                             há mais de 7 dias: é FALHA da base (a regra de falha não muda: dado antigo mantido = falha)
  estado       {"AAAA-MM": {"lidoEm": "AAAA-MM-DD", "tentativa": "AAAA-MM-DD", "motivo": "..."}} — gravado pelo coletor
               no seu cache e publicado por mês no JSON da base (data da leitura de cada mês).
"""
from datetime import date, timedelta

DIAS_RODIZIO = 7


def meses_do_ano(hoje):
    """[(primeiro dia, último dia)] de janeiro até hoje (o mês atual termina hoje)."""
    out, ini = [], date(hoje.year, 1, 1)
    while ini <= hoje:
        fim = min(hoje, date(ini.year + (ini.month == 12), ini.month % 12 + 1, 1) - timedelta(days=1))
        out.append((ini, fim))
        ini = fim + timedelta(days=1)
    return out


def chave(ini):
    return ini.strftime("%Y-%m")


def obrigatorios(hoje):
    """Mês atual e mês anterior (dentro do ano): relidos todo dia."""
    ant = (date(hoje.year, hoje.month, 1) - timedelta(days=1))
    return {chave(hoje)} | ({chave(ant)} if ant.year == hoje.year else set())


def ordem(meses, estado, hoje):
    """Meses na ordem de leitura: obrigatórios (mais novo antes), depois fechados por leitura completa mais antiga."""
    obr = obrigatorios(hoje)
    a = sorted((m for m in meses if chave(m[0]) in obr), key=lambda m: m[0], reverse=True)
    f = [m for m in meses if chave(m[0]) not in obr]
    f.sort(key=lambda m: m[0], reverse=True)  # empate: o mais novo antes (sort estável)
    f.sort(key=lambda m: (estado.get(chave(m[0])) or {}).get("lidoEm") or "")
    return a + f


def situacao(mes, completo, estado_mes, hoje):
    """'lido' | 'em_dia' | 'atrasado' (ver o cabeçalho)."""
    if completo:
        return "lido"
    if mes in obrigatorios(hoje):
        return "atrasado"
    lido = (estado_mes or {}).get("lidoEm")
    try:
        dias = (hoje - date.fromisoformat(lido)).days
    except (TypeError, ValueError):
        return "atrasado"
    return "em_dia" if dias <= DIAS_RODIZIO else "atrasado"


def atualizar(estado, completos, motivos, meses, hoje):
    """Atualiza o estado com o resultado da coleta e devolve {mês: situação}."""
    sit = {}
    for ini, _ in meses:
        m = chave(ini)
        e = dict(estado.get(m) or {})
        e["tentativa"] = hoje.isoformat()
        if m in completos:
            e["lidoEm"] = hoje.isoformat()
            e.pop("motivo", None)
        elif motivos.get(m):
            e["motivo"] = motivos[m]
        estado[m] = e
        sit[m] = situacao(m, m in completos, e, hoje)
    return sit


def resumo_publico(estado, sit):
    """Lista para o JSON da base (a página mostra a data da leitura de cada mês)."""
    return [{"mes": m, "lidoEm": (estado.get(m) or {}).get("lidoEm"), "situacao": s,
             **({"motivo": estado[m]["motivo"]} if s != "lido" and (estado.get(m) or {}).get("motivo") else {})}
            for m, s in sorted(sit.items())]
