#!/usr/bin/env python3
"""Nomeações cruzadas — coleta retroativa dos atos de pessoal do DIOGRANDE e do DOE/MS desde 01/01/2023
(aprovada pelo dono em 30/12/2026; só fila privada; Diário do TCE-MS fora por decisão do dono).

* Lista as edições de cada mês pela API pública de listagem da própria fonte (DIOGRANDE: admin-ajax edicoes_json;
  DOE/MS: /api/diarios/listar-todos) e baixa cada PDF com 1 acesso a cada `--pausa` segundos (padrão 7), sem paralelo.
* Extrai só nomeação/designação e exoneração, com o mesmo motor dos coletores diários (CPF e matrícula descartados
  na entrada, página a página). O PDF não é gravado: metadados, SHA-256 e link oficial com a página.
* Retomável: um arquivo por mês (`<saida>/<fonte>/AAAA-MM.json`) com as edições já lidas; mês completo é pulado.
  Anda do mês mais recente para o mais antigo e para quando o tempo `--minutos` acaba.
* Log só com contagens. Saída final: linha "RESTANTE <fonte> <n edições>" para o workflow decidir se redispara.
"""
import argparse
from collections import Counter
import base64
import hashlib
import json
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import diarios_comum as dc  # noqa: E402
from datas_cg import hoje  # noqa: E402

UA = {"User-Agent": "CofreAbertoMS/1.0 (transparencia publica)"}
PESSOAL = ("nomeacao", "exoneracao")
DG_LISTA = "https://diogrande.campogrande.ms.gov.br/wp-admin/admin-ajax.php"
DOEMS_LISTA = "https://www.diariooficial.ms.gov.br/api/diarios/listar-todos"
ORGAOS_DOEMS = ["Assembleia Legislativa", "Tribunal de Contas", "Ministério Público", "Secretaria de Estado", "Governadoria",
                "Procuradoria-Geral do Estado", "Defensoria Pública", "Polícia Militar", "Polícia Civil", "Corpo de Bombeiros"]


def meses(de, ate):
    """[(ano, mes)] do mais recente para o mais antigo."""
    out, a, m = [], ate.year, ate.month
    while (a, m) >= (de.year, de.month):
        out.append((a, m))
        a, m = (a, m - 1) if m > 1 else (a - 1, 12)
    return out


def _fim_mes(a, m):
    return (date(a + (m == 12), m % 12 + 1, 1) - date.resolution)


class Fonte:
    def __init__(self, s, pausa):
        self.s, self.pausa, self._ultimo = s, pausa, 0.0

    def get(self, url, **kw):
        espera = self.pausa - (time.monotonic() - self._ultimo)
        if espera > 0:
            time.sleep(espera)
        try:
            return self.s.get(url, headers=UA, **kw)
        finally:
            self._ultimo = time.monotonic()


class Diogrande(Fonte):
    nome = "diogrande"
    rotulo = "DIOGRANDE"

    def edicoes(self, a, m, de, ate):
        ini, fim = max(date(a, m, 1), de), min(_fim_mes(a, m), ate)
        r = self.get(DG_LISTA, params={"action": "edicoes_json", "palavra": "", "numero": "",
                                       "de": ini.strftime("%d/%m/%Y"), "ate": fim.strftime("%d/%m/%Y")}, timeout=90)
        r.raise_for_status()
        return [{"chave": str(x["codigodia"]), "numero": x["numero"], "data": x["dia"], "tipo": x.get("desctpd"),
                 "url": self.url(x["codigodia"])} for x in (r.json().get("data") or [])]

    @staticmethod
    def url(codigo):
        b = base64.b64encode(json.dumps({"codigodia": str(codigo)}).encode()).decode()
        return f"https://diogrande.campogrande.ms.gov.br/download_edicao/{b}.pdf"

    def atos(self, ed, pdf):
        import coletar_diogrande as g
        pag = g.paginas_texto(pdf)
        return [a for a in g.extrair_atos(pag, ed["numero"], ed["data"], ed["url"]) if a.get("tipo") in PESSOAL], len(pag)


def url_pdf_doems(caminho):
    """Link do PDF do DOE/MS como a API entrega, com espaço codificado uma vez só (01/01/2027, erro nosso: o caminho já
    vinha com "%20" e era codificado de novo para "%2520", e o servidor respondia 404 em todas as edições)."""
    return urllib.parse.quote(urllib.parse.unquote(caminho), safe=":/")


class Doems(Fonte):
    nome = "doems"
    rotulo = "DOEMS"

    def edicoes(self, a, m, de, ate):
        ini, fim = max(date(a, m, 1), de), min(_fim_mes(a, m), ate)
        out, pag = [], 1
        while True:
            r = self.get(DOEMS_LISTA, params={"pagina": pag, "registrosPorPagina": 100, "dataInicial": ini.isoformat(),
                                              "dataFinal": fim.isoformat()}, timeout=90)
            r.raise_for_status()
            d = r.json()
            for x in d.get("diario") or []:
                if x.get("suspenso"):
                    continue
                dd, mm, aa = x["dataPublicacao"][:10].split("-")
                out.append({"chave": x["nomeArquivo"], "numero": x["numero"], "data": f"{aa}-{mm}-{dd}",
                            "tipo": x.get("descricao"), "url": url_pdf_doems(x["caminhoArquivo"])})
            if pag >= (d.get("totalDePaginas") or 1):
                return out
            pag += 1

    def atos(self, ed, pdf):
        pag, _ = dc.paginas_texto(pdf)
        out = []
        for a in dc.extrair_atos(pag, ed["numero"], ed["data"], ed["url"]):
            if a.get("tipo") not in PESSOAL:
                continue
            texto = dc.norm(a["titulo"] + " " + (a.get("resumo") or ""))
            a["orgao"] = a["secao"] = next((o for o in ORGAOS_DOEMS if dc.norm(o) in texto), None) or "Governo de MS / órgão não separado no extrato"
            out.append(a)
        return out, len(pag)


def sem_dado_pessoal(texto):
    return not (dc.CPF_FORMATADO.search(texto) or dc.CPF_MASCARADO.search(texto) or dc.MATRICULA.search(texto))


def coletar(fonte, de, ate, saida, minutos, max_edicoes=None):
    t0 = time.monotonic()
    pasta = saida / fonte.nome
    pasta.mkdir(parents=True, exist_ok=True)
    lidas = falhas = atos_n = tentadas = 0
    motivos = Counter()   # 31/12/2026: por que o download falhou (código HTTP / tipo de erro) — só contagens
    restante = 0
    acabou_tempo = False
    for a, m in meses(de, ate):
        arq = pasta / f"{a}-{m:02d}.json"
        doc = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {"mes": f"{a}-{m:02d}", "edicoes": {}, "atos": []}
        if doc.get("completo"):
            continue
        if acabou_tempo:
            restante += len(doc.get("pendentes") or []) or 1   # mês ainda não listado conta como pendente
            continue
        try:
            lista = fonte.edicoes(a, m, de, ate)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ {fonte.rotulo} {a}-{m:02d}: listagem falhou ({type(e).__name__}) — mês fica para a próxima rodada")
            restante += 1
            continue
        pend = [ed for ed in lista if ed["chave"] not in doc["edicoes"]]
        for ed in pend:
            # 31/12/2026 (dono): no máximo `max_edicoes` downloads por dia por fonte; e, se as 10 primeiras tentativas do dia
            # falharem todas, a fonte está fora do ar hoje — para sem insistir
            if (time.monotonic() - t0) / 60 > minutos or (max_edicoes is not None and tentadas >= max_edicoes) \
                    or (tentadas >= 10 and lidas == 0):
                acabou_tempo = True
                break
            tentadas += 1
            try:
                r = fonte.get(ed["url"], timeout=300)
                ok = r.status_code == 200 and r.content.startswith(b"%PDF")
                if not ok:
                    motivos[f"HTTP {r.status_code} {'HTML' if b'<html' in r.content[:500].lower() else 'sem PDF'}"] += 1
            except Exception as e:  # noqa: BLE001
                ok = False
                motivos[type(e).__name__] += 1
            if not ok:
                falhas += 1
                doc["edicoes"][ed["chave"]] = {**ed, "situacao": "download falhou"}
                continue
            try:
                novos, npag = fonte.atos(ed, r.content)
            except Exception as e:  # noqa: BLE001
                falhas += 1
                doc["edicoes"][ed["chave"]] = {**ed, "situacao": f"leitura falhou ({type(e).__name__})"}
                continue
            dc.limpar_textos(novos)
            doc["atos"].extend(novos)
            doc["edicoes"][ed["chave"]] = {**ed, "paginas": npag, "bytes": len(r.content),
                                           "sha256": hashlib.sha256(r.content).hexdigest(), "atos": len(novos)}
            lidas += 1
            atos_n += len(novos)
        falta = [ed["chave"] for ed in lista if ed["chave"] not in doc["edicoes"]
                 or str(doc["edicoes"][ed["chave"]].get("situacao", "")).endswith("falhou")]
        # edição com falha é tentada de novo na próxima rodada (sai do registro); na 3ª falha fica "não verificado"
        tent = doc.setdefault("tentativas", {})
        for c in list(falta):
            if c in doc["edicoes"] and str(doc["edicoes"][c].get("situacao", "")).endswith("falhou"):
                # 31/12/2026: só conta tentativa se a fonte entregou alguma edição nesta rodada — com a fonte fora do ar
                # (nenhum download), a edição não pode virar "não verificado" por falha da fonte
                tent[c] = tent.get(c, 0) + (1 if lidas else 0)
                if tent[c] >= 3:
                    doc["edicoes"][c]["situacao"] += " 3 vezes — não verificado"
                    falta.remove(c)
                else:
                    del doc["edicoes"][c]
        doc["pendentes"] = falta
        doc["completo"] = not falta
        doc["fonte"] = fonte.rotulo
        doc["nota"] = ("Coleta retroativa aprovada pelo dono em 30/12/2026, só fila privada. Só nomeação/designação e "
                       "exoneração; CPF e matrícula descartados na entrada; PDF não gravado.")
        texto = json.dumps(doc, ensure_ascii=False, indent=1)
        if not sem_dado_pessoal(texto):
            raise SystemExit(f"❌ {fonte.rotulo} {a}-{m:02d}: CPF ou matrícula na saída — nada gravado")
        arq.write_text(texto, encoding="utf-8")
        restante += len(falta)
        print(f"{fonte.rotulo} {a}-{m:02d}: {len(lista)} edições, {len(lista) - len(falta)} lidas, {len(falta)} pendentes")
    print(f"✅ {fonte.rotulo}: {lidas} edições lidas nesta rodada, {atos_n} atos de pessoal, {falhas} falhas (tentadas de novo depois)")
    if motivos:
        print(f"motivos das falhas de download ({fonte.rotulo}): " + ", ".join(f"{k}: {v}" for k, v in motivos.most_common(6)))
    bloqueio = sum(v for k, v in motivos.items() if k.startswith(("HTTP 403", "HTTP 429")))
    if lidas == 0 and falhas >= 5 and bloqueio * 2 >= falhas:
        print(f"BLOQUEIO {fonte.nome}: {bloqueio} de {falhas} downloads recusados com 403/429 — retroativa parada (não contornar)")
    elif lidas == 0 and tentadas >= 10:
        print(f"⚠️ {fonte.rotulo}: as 10 primeiras tentativas do dia falharam — fonte fora do ar hoje; nova tentativa amanhã")
    print(f"RESTANTE {fonte.nome} {restante}")
    return restante, lidas


def diagnostico(fonte, de, ate):
    """31/12/2026: o DIOGRANDE recusou os downloads das edições antigas no Actions. Testa 1 edição antiga e 1 recente
    em variantes do mesmo endereço público (JSON com e sem espaço, com e sem codificação de URL) e imprime só o
    código HTTP, o tipo e o tamanho da resposta — nada é contornado (captcha ou bloqueio = parar)."""
    import json as _json
    eds = []
    for a, m in (meses(de, ate)[-1], meses(de, ate)[0]):
        try:
            lst = fonte.edicoes(a, m, de, ate)
        except Exception as e:  # noqa: BLE001
            print(f"diagnóstico {a}-{m:02d}: listagem falhou ({type(e).__name__})")
            continue
        if lst:
            eds.append(lst[0])
    for ed in eds:
        cod = ed["chave"]
        variantes = {"padrão": ed["url"]}
        if isinstance(fonte, Diogrande):
            comp = base64.b64encode(_json.dumps({"codigodia": str(cod)}, separators=(",", ":")).encode()).decode()
            variantes["json compacto"] = f"https://diogrande.campogrande.ms.gov.br/download_edicao/{comp}.pdf"
            variantes["json compacto + url"] = f"https://diogrande.campogrande.ms.gov.br/download_edicao/{urllib.parse.quote(comp, safe='')}.pdf"
        for nome, url in variantes.items():
            try:
                r = fonte.get(url, timeout=120)
                tipo = "PDF" if r.content.startswith(b"%PDF") else ("HTML" if b"<html" in r.content[:500].lower() else "outro")
                cap = " (captcha/verificação)" if re.search(rb"captcha|verifica", r.content[:5000], re.I) else ""
                print(f"diagnóstico {fonte.rotulo} edição de {ed['data']} [{nome}]: HTTP {r.status_code}, {tipo}{cap}, {len(r.content)} bytes")
            except Exception as e:  # noqa: BLE001
                print(f"diagnóstico {fonte.rotulo} edição de {ed['data']} [{nome}]: erro {type(e).__name__}")


def main(argv=None):
    import requests
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonte", choices=["diogrande", "doems"], required=True)
    ap.add_argument("--de", default="2023-01-01")
    ap.add_argument("--ate", default=hoje().isoformat())   # data de Campo Grande (datas_cg)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--minutos", type=float, default=300)
    ap.add_argument("--pausa", type=float, default=7)
    ap.add_argument("--diagnostico", action="store_true")
    ap.add_argument("--max-edicoes", type=int, default=None)
    a = ap.parse_args(argv)
    cls = Diogrande if a.fonte == "diogrande" else Doems
    if a.diagnostico:
        diagnostico(cls(requests.Session(), max(5.0, a.pausa)), date.fromisoformat(a.de), date.fromisoformat(a.ate))
        return 0
    restante, _ = coletar(cls(requests.Session(), max(5.0, a.pausa)), date.fromisoformat(a.de), date.fromisoformat(a.ate),
                          Path(a.saida), a.minutos, a.max_edicoes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
