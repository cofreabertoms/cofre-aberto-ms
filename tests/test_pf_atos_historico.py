#!/usr/bin/env python3
"""Coleta retroativa dos atos de pessoal (DIOGRANDE e DOE/MS desde 01/01/2023; aprovada pelo dono em 30/12/2026).
Sem rede: fonte simulada. Confere retomada por mês, pausa mínima, só atos de pessoal, trava de CPF e leitura no pf_atos."""
import json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_atos_historico as H  # noqa: E402
import pf_atos  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


class Resp:
    def __init__(self, conteudo, status=200):
        self.content, self.status_code = conteudo, status


class Falsa(H.Fonte):
    nome, rotulo = "diogrande", "DIOGRANDE"
    baixados = []

    def __init__(self):
        super().__init__(None, 0)

    def get(self, url, **kw):
        Falsa.baixados.append(url)
        return Resp(b"" if "ruim" in url else b"%PDF-falso")

    def edicoes(self, a, m, de, ate):
        return [{"chave": f"{a}{m:02d}{i}", "numero": i, "data": f"{a}-{m:02d}-0{i + 1}", "url": f"http://x/{a}-{m}-{i}" + ("ruim" if (a, m, i) == (2023, 1, 1) else "")}
                for i in range(2)]

    def atos(self, ed, pdf):
        return [{"id": ed["chave"], "tipo": "nomeacao", "nome": "Fulana Ficticia Zuvenko", "data": ed["data"], "titulo": "DECRETO PE",
                 "link": ed["url"] + "#page=2", "orgao": "SESAU"}], 3


ok(H.meses(date(2023, 1, 1), date(2023, 3, 5)) == [(2023, 3), (2023, 2), (2023, 1)], "meses do mais recente ao mais antigo")
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    rest, lidas = H.coletar(Falsa(), date(2023, 1, 1), date(2023, 2, 28), t, 60)
    jan = json.loads((t / "diogrande/2023-01.json").read_text())
    fev = json.loads((t / "diogrande/2023-02.json").read_text())
    ok(lidas == 3 and rest == 1 and fev["completo"] and not jan["completo"] and len(jan["pendentes"]) == 1,
       f"download que falha fica pendente para a próxima rodada ({lidas}, {rest})")
    Falsa.baixados.clear()
    H.coletar(Falsa(), date(2023, 1, 1), date(2023, 2, 28), t, 60)
    ok(len(Falsa.baixados) == 1 and "ruim" in Falsa.baixados[0], f"retomada: só a edição pendente é baixada de novo ({Falsa.baixados})")
    jan = json.loads((t / "diogrande/2023-01.json").read_text())
    ok(not jan["completo"] and jan["tentativas"]["2023011"] == 1, "rodada sem nenhum download (fonte fora do ar) não conta tentativa")
    atos = pf_atos.carregar_atos(dados=t / "vazio", hist_dir=t)
    ok(len(atos) == 3 and all(a["fonte"] == "DIOGRANDE" for a in atos), f"pf_atos lê a coleta retroativa sem repetir ({len(atos)})")
    # tempo esgotado: para sem baixar e conta o que falta
    Falsa.baixados.clear()
    r2, l2 = H.coletar(Falsa(), date(2023, 3, 1), date(2023, 4, 30), t, 0)
    ok(l2 == 0 and r2 > 0 and not Falsa.baixados, "tempo esgotado: nada baixado e restante > 0")
    H.coletar(Falsa(), date(2023, 1, 1), date(2023, 3, 31), t, 60)   # março traz edições boas: a fonte respondeu
    H.coletar(Falsa(), date(2023, 1, 1), date(2023, 4, 30), t, 60)
    jan = json.loads((t / "diogrande/2023-01.json").read_text())
    ok(jan["completo"] and "não verificado" in jan["edicoes"]["2023011"]["situacao"], "3ª falha com a fonte respondendo: edição não verificada e mês fecha")
# 31/12/2026 (dono): no máximo 100 edições por dia; 10 falhas seguidas no começo = fonte fora do ar hoje; 403/429 = BLOQUEIO
class Muitas(Falsa):
    def edicoes(self, a, m, de, ate):
        return [{"chave": f"{a}{m:02d}{i:03d}", "numero": i, "data": f"{a}-{m:02d}-01", "url": f"http://x/{a}-{m}-{i}"} for i in range(80)]


class Recusa(Muitas):
    def get(self, url, **kw):
        Falsa.baixados.append(url)
        return Resp(b"<html>Forbidden</html>", 403)


import io, contextlib  # noqa: E402
with tempfile.TemporaryDirectory() as t:
    Falsa.baixados.clear()
    H.coletar(Muitas(), date(2024, 1, 1), date(2024, 3, 31), Path(t), 60, max_edicoes=100)
    ok(len(Falsa.baixados) == 100, f"limite de 100 edições por dia ({len(Falsa.baixados)})")
with tempfile.TemporaryDirectory() as t:
    Falsa.baixados.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        H.coletar(Recusa(), date(2024, 1, 1), date(2024, 3, 31), Path(t), 60, max_edicoes=100)
    ok(len(Falsa.baixados) == 10 and "BLOQUEIO diogrande" in buf.getvalue(),
       f"403 nas 10 primeiras: para cedo e marca BLOQUEIO ({len(Falsa.baixados)})")
wf2 = (ROOT / ".github/workflows/pente-fino-atos-historico.yml").read_text(encoding="utf-8")
ok("--max-edicoes 100" in wf2 and "PARADO.json" in wf2 and "redisparado" not in wf2, "workflow: 100/dia, parada por 403/429 e sem redisparo no mesmo dia")

ok(not H.sem_dado_pessoal("CPF 123.456.789-01") and H.sem_dado_pessoal("Fulana, assessora"), "trava de CPF")
f = H.Fonte(None, 7)
ok(f.pausa == 7, "pausa por acesso")
# 01/01/2027 (erro nosso): o caminho do PDF do DOE/MS já vem codificado; não pode virar %2520
_u = "https://assets.imprensaoficial.ms.gov.br/public/prd/Diario%20Oficial/2026/12/30/DO12375_30_12_2026.pdf"
ok(H.url_pdf_doems(_u) == _u, "DOE/MS: link já codificado fica igual (sem %2520)")
ok(H.url_pdf_doems(_u.replace("%20", " ")) == _u, "DOE/MS: link com espaço literal é codificado uma vez")
src = (ROOT / "scripts/pf_atos_historico.py").read_text(encoding="utf-8")
ok("max(5.0, a.pausa)" in src and "PESSOAL = (\"nomeacao\", \"exoneracao\")" in src, "pausa mínima de 5 s e só atos de pessoal")
wf = (ROOT / ".github/workflows/pente-fino-atos-historico.yml").read_text(encoding="utf-8")
ok("--pausa 10" in wf and 'add -A "fontes/atos/${{ matrix.fonte }}"' in wf and "fontes/atos" in wf and "tce" not in wf.lower().replace("tce-ms fora", ""), "workflow: 10 s, só a pasta da própria fonte, só fila, sem Diário do TCE")
ok("ATOS_HIST_DIR" in (ROOT / ".github/workflows/pente-fino-nepotismo.yml").read_text(encoding="utf-8"), "cruzamento lê os atos retroativos")

if erros:
    print("❌ atos retroativos:\n- " + "\n- ".join(erros))
    sys.exit(1)
print(f"✅ atos de pessoal retroativos (DIOGRANDE e DOE/MS desde 2023, fonte simulada): {oks} checagens OK")
