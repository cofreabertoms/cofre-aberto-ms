#!/usr/bin/env python3
"""Busca semanal de leis novas que alterem a LOA ou as emendas dos vereadores de Campo Grande no DIOGRANDE
(aprovada pelo dono em 27/12/2026, como proposto no relatório semanal de 27/12/2026).

* 1 vez por semana (dentro da coleta diária; nos outros dias sai sem acessar a fonte), lê as edições do DIOGRANDE que a
  coleta dos diários já listou em dados/diogrande.json e ainda não foram lidas por esta busca — 1 download por edição,
  7 s entre downloads, sem paralelo.
* Procura cabeçalhos "LEI Nº x.xxx, DE ..." cujo texto cite a LOA, uma das leis da LOA/emendas já usadas
  (scripts/coletar_emendas_pagas_cg.py, LEIS) ou emenda parlamentar/impositiva, e que ainda não esteja em LEIS.
* Achou: grava um AVISO INTERNO em config/leis_emendas_cg.json (config/ não vai para o site) e escreve ::warning no log.
  Nada muda no site: a lei só entra depois de conferida célula a célula e aprovada (com nota de correção).
* Sem dado pessoal: o texto do diário passa por diarios_comum.descartar_cpf na entrada; guarda só número da lei, data,
  edição, página, link oficial, trecho da ementa e o motivo.
"""
import io, json, re, sys, time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import diarios_comum as dc  # noqa: E402
from datas_cg import agora_local, hoje  # noqa: E402  dia e hora de Campo Grande

ROOT = Path(__file__).resolve().parent.parent
DIOGRANDE = ROOT / "dados" / "diogrande.json"
SAIDA = ROOT / "config" / "leis_emendas_cg.json"
PAUSA = 7
INTERVALO_DIAS = 7

# cabeçalho do ato: "LEI" em maiúsculas (a citação no meio do texto é "Lei n. ...", que não conta)
CABECALHO_LEI = re.compile(r"\bLEI\s+(?:COMPLEMENTAR\s+)?(?i:n)[º°o.]*\s*(\d\.\d{3})\s*,?\s*(?i:de)\s+\d{1,2}\s+(?i:de)\s+[A-ZÇÃÉÊÍÓÔÚa-zçãéêíóôú]+\s+(?i:de)\s+(\d{4})")
EMENDA = re.compile(r"emendas?\s+(?:parlamentar(?:es)?|individua(?:l|is)|impositivas?)|lei\s+or[çc]ament[áa]ria\s+anual|\bLOA\b", re.I)


def leis_conhecidas():
    sys.path.insert(0, str(ROOT / "scripts"))
    from coletar_emendas_pagas_cg import LEIS
    return set(LEIS)


def trechos_de_lei(paginas):
    """[(numero, ano, pagina, trecho)] — trecho = do cabeçalho até o próximo cabeçalho (no máximo 3.000 caracteres)."""
    out = []
    for i, txt in enumerate(paginas, 1):
        ms = list(CABECALHO_LEI.finditer(txt or ""))
        for k, m in enumerate(ms):
            fim = ms[k + 1].start() if k + 1 < len(ms) else len(txt)
            seguinte = paginas[i] if i < len(paginas) and k + 1 == len(ms) else ""
            prox = CABECALHO_LEI.search(seguinte)
            seguinte = seguinte[:prox.start()] if prox else seguinte  # o trecho não entra na lei seguinte
            out.append((m.group(1), m.group(2), i, (txt[m.start():fim] + " " + seguinte[:1500])[:3000]))
    return out


def avaliar(trecho, conhecidas):
    """Motivo (texto) se a lei cita a LOA, uma lei conhecida da LOA/emendas ou emenda parlamentar; senão None."""
    citadas = sorted({n for n in re.findall(r"\b(\d\.\d{3})\b", trecho) if n in conhecidas})
    m = EMENDA.search(trecho)
    if citadas:
        return "cita a(s) Lei(s) n. " + ", ".join(citadas) + " (LOA/emendas já usadas no site)"
    if m:
        return f"cita \"{m.group(0)}\""
    return None


def prioridade(ementa_txt):
    """'altera emendas' quando a própria ementa fala do anexo das emendas; senão 'cita a LOA' (ex.: crédito adicional)."""
    return "altera emendas" if re.search(r"emendas?\s+parlamentar", ementa_txt, re.I) else "cita a LOA (conferir se mexe em emenda)"


def ementa(trecho, limite=300):
    t = re.sub(r"\s+", " ", trecho).strip()
    t = t.split(" Faço saber")[0]  # só o cabeçalho e a ementa da lei
    return t[:limite] + ("…" if len(t) > limite else "")


def buscar(estado, edicoes, baixar, paginas_texto, conhecidas, pausa=PAUSA, cabecalho=None):
    lidas = set(estado.get("edicoesLidas") or [])
    avisos = {a["lei"]: a for a in estado.get("avisos") or []}
    novas = [e for e in sorted(edicoes, key=lambda e: e["codigo"]) if e["codigo"] not in lidas]
    for n, e in enumerate(novas):
        if n:
            time.sleep(pausa)
        pdf = baixar(e["codigo"])
        if pdf is None:
            print(f"  DIOGRANDE código {e['codigo']}: download vazio — tenta de novo na próxima busca")
            continue
        paginas = paginas_texto(pdf)
        if not e.get("numero") and cabecalho:  # leitura de edições antigas (--codigos): número e data do próprio PDF
            cab = cabecalho(paginas)
            if not cab:
                lidas.add(e["codigo"])
                continue
            e = {**e, "numero": cab[0], "data": cab[1]}
        for numero, ano, pag, trecho in trechos_de_lei(paginas):
            if numero in conhecidas or numero in avisos:
                continue
            motivo = avaliar(dc.descartar_cpf(trecho)[0], conhecidas)
            if motivo:
                avisos[numero] = {"lei": numero, "ano": ano, "edicao": e.get("numero"), "data": e.get("data"), "pagina": pag,
                                  "link": f"{e.get('url')}#page={pag}", "motivo": motivo, "ementa": ementa(dc.descartar_cpf(trecho)[0]),
                                  "prioridade": prioridade(ementa(dc.descartar_cpf(trecho)[0])),
                                  "situacao": "nova — não aplicada (aguarda conferência célula a célula e aprovação)",
                                  "encontradaEm": hoje().isoformat()}
                print(f"::warning title=Lei nova das emendas de CG::Lei n. {numero}/{ano} (DIOGRANDE n. {e.get('numero')}, p. {pag}): {motivo} — aviso interno, nada muda no site")
        lidas.add(e["codigo"])
    return {**estado, "edicoesLidas": sorted(lidas)[-1000:], "avisos": sorted(avisos.values(), key=lambda a: a["lei"])}


def main(argv):
    forcar = "--forcar" in argv or "--codigos" in argv
    estado = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
    ultima = estado.get("ultimaBusca")
    if not forcar and ultima and date.fromisoformat(ultima) > hoje() - timedelta(days=INTERVALO_DIAS):
        print(f"ℹ️ busca de leis novas das emendas de CG: última em {ultima}; a próxima é semanal — nada a fazer hoje")
        return 0
    import coletar_diogrande as dg
    import requests
    s = requests.Session()
    if "--codigos" in argv:  # leitura única de edições antigas: --codigos 10440-10700 (1 download a cada 7 s)
        a, b = argv[argv.index("--codigos") + 1].split("-")
        edicoes = [{"codigo": c, "url": dg.url_edicao(c)} for c in range(int(a), int(b) + 1)]
    else:
        edicoes = (json.loads(DIOGRANDE.read_text(encoding="utf-8")) if DIOGRANDE.exists() else {}).get("edicoes") or []
    novo = buscar(estado, edicoes, lambda c: dg.baixar(c, s), dg.paginas_texto, leis_conhecidas(), cabecalho=dg.cabecalho_edicao)
    novo.update({"_sobre": "AVISO INTERNO (não vai para o site): leis novas no DIOGRANDE que citam a LOA ou as emendas dos vereadores de "
                           "Campo Grande e ainda não foram aplicadas. Busca semanal aprovada pelo dono em 27/12/2026; a lei só entra no site "
                           "depois de conferida célula a célula e aprovada, com nota de correção. Gerado por scripts/coletar_leis_emendas_cg.py.",
                 "ultimaBusca": hoje().isoformat(), "geradoEm": agora_local().strftime("%Y-%m-%dT%H:%M:%S")})
    SAIDA.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    pend = [a for a in novo["avisos"] if a["situacao"].startswith("nova")]
    print(f"✅ busca de leis novas das emendas de CG: {len(novo['edicoesLidas'])} edições lidas no total; {len(pend)} lei(s) pendente(s) de conferência")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
