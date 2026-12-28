#!/usr/bin/env python3
"""Busca de atos de nomeação nos diários com tolerância a erro de grafia (pedido do dono em 28/12/2026).

Motivo: um diário oficial publicou um prenome com uma letra a mais (republicado corrigido depois) e a busca por nome
exato não achava o ato. A comparação aqui é APROXIMADA e sempre combinada com cargo e data:
  * nome: mesmos tokens na mesma ordem (sem partículas de/da/do/dos/das/e); cada token pode diferir em até 1 letra
    (até 2 se tiver 7 letras ou mais), com o primeiro e o último sobrenome obrigatórios; semelhança total >= 0,85;
  * cargo: as palavras do cargo (ex.: "Assistente Parlamentar VI") aparecem até 400 caracteres do nome;
  * data: o ato fica dentro da janela pedida (data de efeito ± dias).
Um achado é só CANDIDATO até alguém conferir no PDF oficial (link e página vão junto). Nada afirma identidade.

Uso (só leitura, 1 download a cada 7 s, sem paralelo; o resultado fica só na tela — nomes nunca vão a log público):
  python3 scripts/busca_nomeacao.py --nome "Fulano de Tal" --cargo "Assistente Parlamentar VI" --codigos 10490-10520
"""
import difflib, re, sys, time, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

PARTICULAS = {"DE", "DA", "DO", "DOS", "DAS", "E"}
PAUSA = 7


def norm(t):
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]+", " ", t).split()


def _dist(a, b):
    """Distância de edição (Levenshtein) entre duas palavras curtas."""
    if a == b:
        return 0
    ant = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(ant[j] + 1, cur[j - 1] + 1, ant[j - 1] + (ca != cb)))
        ant = cur
    return ant[-1]


def tokens_nome(nome):
    return [t for t in norm(nome) if t not in PARTICULAS]


def casa_nome(alvo, candidato):
    """True se o candidato é o mesmo nome do alvo com até 1–2 letras trocadas por palavra (mesma ordem e quantidade)."""
    a, c = tokens_nome(alvo), tokens_nome(candidato)
    if not a or len(a) != len(c):
        return False
    for x, y in zip(a, c):
        if _dist(x, y) > (2 if max(len(x), len(y)) >= 7 else 1):
            return False
    return difflib.SequenceMatcher(None, " ".join(a), " ".join(c)).ratio() >= 0.85


def achar_no_texto(alvo, texto, cargo=None, janela=400):
    """Trechos do texto (já sem CPF) em que aparece um nome aproximado ao alvo e, se pedido, o cargo perto dele."""
    palavras = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"[A-Za-zÀ-ÿ]+", texto)]
    uteis = [(norm(w)[0] if norm(w) else "", s, e) for w, s, e in palavras]
    uteis = [u for u in uteis if u[0] and u[0] not in PARTICULAS]
    n = len(tokens_nome(alvo))
    cargo_t = tokens_nome(cargo) if cargo else []
    achados, ult = [], -10**9
    for i in range(len(uteis) - n + 1):
        trecho = uteis[i:i + n]
        if not casa_nome(alvo, " ".join(t[0] for t in trecho)):
            continue
        ini, fim = trecho[0][1], trecho[-1][2]
        if ini - ult < 50:
            continue
        perto = " ".join(norm(texto[max(0, ini - janela):fim + janela]))
        if cargo_t and not all(re.search(rf"\b{re.escape(t)}\b", perto) for t in cargo_t):
            continue
        ult = ini
        achados.append({"grafia": texto[ini:fim], "exata": tokens_nome(alvo) == [t[0] for t in trecho],
                        "trecho": re.sub(r"\s+", " ", texto[max(0, ini - 160):fim + 200])})
    return achados


def buscar_edicoes(alvo, cargo, codigos, pausa=PAUSA):
    import requests
    import coletar_diogrande as dg
    s = requests.Session()
    out = []
    for k, cod in enumerate(codigos):
        if k:
            time.sleep(pausa)
        pdf = dg.baixar(cod, s)
        if not pdf:
            continue
        pags = dg.paginas_texto(pdf)
        numero, data = dg.cabecalho_edicao(pags) or (None, None)
        for p, txt in enumerate(pags, 1):
            for a in achar_no_texto(alvo, txt, cargo):
                out.append({**a, "codigo": cod, "edicao": numero, "data": data, "pagina": p,
                            "link": dg.url_edicao(cod) + f"#page={p}"})
    return out


def main(argv):
    if "--nome" not in argv or "--codigos" not in argv:
        print(__doc__)
        return 1
    nome = argv[argv.index("--nome") + 1]
    cargo = argv[argv.index("--cargo") + 1] if "--cargo" in argv else None
    a, b = argv[argv.index("--codigos") + 1].split("-")
    r = buscar_edicoes(nome, cargo, range(int(a), int(b) + 1))
    for x in r:
        print(f"edição {x['edicao']} ({x['data']}), p. {x['pagina']}: \"{x['grafia']}\" {'(grafia exata)' if x['exata'] else '(grafia aproximada)'} — {x['link']}")
    print(f"{len(r)} candidato(s); conferir no PDF oficial antes de usar")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
