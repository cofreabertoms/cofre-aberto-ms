#!/usr/bin/env python3
"""Troca de titular por suplente no meio do mandato (pedido do dono de 01/01/2027) — regra única para vereador de CG,
deputado federal, senador e deputado estadual. Lê config/suplencias.json.

  - quem sai: página e histórico até o último dia; a partir da posse do suplente, "exerceu até DD/MM/AAAA — motivo";
  - quem entra: "suplente em exercício desde DD/MM/AAAA"; dados só a partir da posse;
  - ranking: cada um pela média dos meses exercidos (meses_exercidos); a casa mantém o número de cadeiras;
  - gabinete: no mês da troca, servidor nos dois gabinetes conta uma vez só (gabinetes_do_mes);
  - emendas do ano indicadas por quem saiu: autoria dele; nota na página de quem entra (nota_emendas_antecessor).
Antes da data nada muda no site (o titular continua em exercício).
"""
import calendar
import json
from datetime import date
from pathlib import Path

ARQ = Path(__file__).resolve().parent.parent / "config" / "suplencias.json"


def carregar(arq=None):
    try:
        return json.loads(Path(arq or ARQ).read_text(encoding="utf-8")).get("trocas") or []
    except Exception:
        return []


def _d(x):
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def br(d):
    return _d(d).strftime("%d/%m/%Y")


def troca_de(nome, grupo=None, trocas=None):
    """(troca, papel) em que o nome aparece: papel 'sai' ou 'entra'; (None, None) se não houver."""
    for t in trocas if trocas is not None else carregar():
        if grupo and t.get("grupo") != grupo:
            continue
        for papel in ("sai", "entra"):
            if (t.get(papel) or {}).get("nome") == nome:
                return t, papel
    return None, None


def periodo(nome, inicio_mandato, fim_mandato, grupo=None, trocas=None):
    """(primeiro dia, último dia) em que o nome exerceu dentro do mandato."""
    t, papel = troca_de(nome, grupo, trocas)
    ini, fim = _d(inicio_mandato), _d(fim_mandato)
    if papel == "sai":
        fim = min(fim, _d(t["ultimoDia"]))
    elif papel == "entra":
        ini = max(ini, _d(t["posse"]))
    return ini, fim


def meses_exercidos(nome, de, ate, grupo=None, trocas=None):
    """Meses (inteiros, do calendário) em que o nome exerceu entre `de` e `ate`; mês da troca conta para quem exerceu
    a maior parte (saída no último dia do mês = mês inteiro de quem sai)."""
    ini, fim = periodo(nome, de, ate, grupo, trocas)
    if fim < ini:
        return 0
    n = 0
    y, m = ini.year, ini.month
    while (y, m) <= (fim.year, fim.month):
        dias_mes = calendar.monthrange(y, m)[1]
        a = max(ini, date(y, m, 1))
        b = min(fim, date(y, m, dias_mes))
        if (b - a).days + 1 > dias_mes / 2:
            n += 1
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return n


def linha_topo(nome, hoje, grupo=None, trocas=None, link_nova=None):
    """Linha curta para o topo da página (ou '' antes da posse do suplente / sem troca)."""
    t, papel = troca_de(nome, grupo, trocas)
    if not t or _d(hoje) < _d(t["posse"]):
        return ""
    conf = "" if t.get("dataConfirmada") else " (data a confirmar no ato oficial)"
    if papel == "sai":
        s = t["sai"]
        link = f' · <a href="{link_nova}">página de {s.get("paginaNova") or "novo cargo"}</a>' if link_nova else ""
        return f"Exerceu até {br(t['ultimoDia'])}{conf} — {s.get('motivo')}{link}."
    rot = "vereadora" if t.get("grupo") == "vereador-cg" else "parlamentar"
    conf_e = "" if t.get("dataConfirmada") else "; data a confirmar no ato oficial"
    return (f"{rot.capitalize()} (suplente em exercício desde {br(t['posse'])}{conf_e}), no lugar de {t['sai']['nome']} "
            f"({t['sai'].get('motivo')}). Dados só a partir da posse.")


def nota_emendas_antecessor(nome, ano, grupo=None, trocas=None):
    """Nota para a página de quem entra: emendas do ano indicadas pelo antecessor continuam com a autoria dele."""
    t, papel = troca_de(nome, grupo, trocas)
    if papel != "entra" or _d(t["posse"]).year != int(ano):
        return ""
    return (f"As emendas de {ano} deste gabinete foram indicadas pelo antecessor, {t['sai']['nome']}, e continuam com a "
            "autoria dele.")


def gabinetes_do_mes(mes, gab_sai, gab_entra, troca):
    """No mês da troca (AAAA-MM da posse), servidor que aparece nos dois gabinetes conta uma vez só: fica no gabinete em
    que estava no fim do mês (o de quem entra). Itens: dicts com 'nome'. Devolve (gab_sai, gab_entra) sem repetição."""
    if str(mes)[:7] != str(troca["posse"])[:7]:
        return gab_sai, gab_entra
    nos_dois = {x.get("nome") for x in gab_entra} & {x.get("nome") for x in gab_sai}
    return [x for x in gab_sai if x.get("nome") not in nos_dois], gab_entra


def em_exercicio(nome, hoje, grupo=None, trocas=None):
    """Quem sai deixa de estar em exercício na posse do suplente; quem entra passa a estar."""
    t, papel = troca_de(nome, grupo, trocas)
    if not t:
        return True
    depois = _d(hoje) >= _d(t["posse"])
    return depois if papel == "entra" else not depois


def com_quem_saiu(vereadores, hoje, grupo, pasta=None, trocas=None):
    """Lista para as páginas: até a posse do suplente guarda uma cópia do registro de quem sai (dados/suplencia/);
    depois, se a fonte já não lista quem saiu, devolve a cópia marcada (exerceuAte), para a página e o histórico
    continuarem. A contagem de cadeiras da casa não usa esta lista (quem saiu tem emExercicio=False)."""
    pasta = Path(pasta or (Path(__file__).resolve().parent.parent / "dados" / "suplencia"))
    out = list(vereadores)
    nomes = {v.get("nome") for v in vereadores}
    for t in trocas if trocas is not None else carregar():
        if t.get("grupo") != grupo:
            continue
        nome = t["sai"]["nome"]
        import unicodedata
        asc = unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode()
        arq = pasta / (grupo + "-" + "".join(ch if ch.isalnum() else "-" for ch in asc) + ".json")
        if nome in nomes and _d(hoje) < _d(t["posse"]):
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(json.dumps(next(v for v in vereadores if v.get("nome") == nome), ensure_ascii=False), encoding="utf-8")
        elif nome not in nomes and _d(hoje) >= _d(t["posse"]) and arq.exists():
            r = json.loads(arq.read_text(encoding="utf-8"))
            r.update({"exerceuAte": t["ultimoDia"], "emExercicio": False})
            out.append(r)
    return out
