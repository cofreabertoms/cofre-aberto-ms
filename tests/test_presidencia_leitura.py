#!/usr/bin/env python3
"""
Cofre Aberto MS — testes da leitura remota (ArquivoRemoto) e do cache da remuneração da Presidência, sem rede.

Erro nosso corrigido em 15/12/2026: falha transitória no meio de uma faixa do ZIP do SIAPE/CGU descartava os
bytes já lidos, repetia a faixa inteira, jogava o erro fora e virava "falha de coleta" da base Presidência
(nota 37) com a fonte íntegra. Agora retoma pela sub-faixa que faltou, registra o erro e usa cache mês+ETag.

Uso: python3 tests/test_presidencia_leitura.py   (código 1 se algum teste falhar)
"""
import io, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import requests  # noqa: E402
import coletar_tse as tse  # noqa: E402
import coletar_presidencia as cp  # noqa: E402

oks, erros = [], []


def check(c, m):
    (oks if c else erros).append(m)


class Resp:
    def __init__(self, status=206, headers=None, pedacos=(), falhar=False):
        self.status_code, self.headers, self._pedacos, self._falhar = status, headers or {}, pedacos, falhar

    def iter_content(self, n):
        for p in self._pedacos:
            yield p
        if self._falhar:
            raise requests.exceptions.ChunkedEncodingError("conexão caiu no meio")

    def close(self):
        pass


def head_fake(size=10, etag='"abc"'):
    return lambda url, headers=None, timeout=None: Resp(200, {"content-length": str(size), "etag": etag})


# 1) falha no meio da faixa: retoma da sub-faixa que faltou, sem repetir o que já veio
pedidos = []
def get_cai(url, headers=None, timeout=None, stream=False):
    pedidos.append(headers["Range"])
    if len(pedidos) == 1:
        return Resp(206, {"content-range": "bytes 0-9/10"}, [b"0123"], falhar=True)
    return Resp(206, {"content-range": "bytes 4-9/10"}, [b"456789"])

arq = tse.ArquivoRemoto("https://exemplo/arquivo.zip", get=get_cai, head=head_fake(), espera=lambda s: None)
check(arq.read() == b"0123456789", "retomada: lê o arquivo inteiro apesar da queda no meio")
check(pedidos == ["bytes=0-9", "bytes=4-9"], f"retomada: segunda tentativa pede só a sub-faixa que faltou ({pedidos})")
check(arq.erros and "ChunkedEncodingError" in arq.erros[0], "retomada: erro registrado, não descartado")
check(arq.etag == '"abc"', "cabeçalho: ETag guardado")

# 2) resposta curta sem erro (206 com menos bytes): também retoma do ponto que parou
pedidos.clear()
def get_curto(url, headers=None, timeout=None, stream=False):
    pedidos.append(headers["Range"])
    return Resp(206, {}, [b"012"] if len(pedidos) == 1 else [b"3456789"])

arq = tse.ArquivoRemoto("https://exemplo/arquivo.zip", get=get_curto, head=head_fake(), espera=lambda s: None)
check(arq.read() == b"0123456789" and pedidos == ["bytes=0-9", "bytes=3-9"], "resposta curta: retoma da sub-faixa seguinte")

# 3) falha persistente: esgota as tentativas e a mensagem traz o último erro
tentativas = []
def get_500(url, headers=None, timeout=None, stream=False):
    tentativas.append(headers["Range"])
    return Resp(500, {})

arq = tse.ArquivoRemoto("https://exemplo/arquivo.zip", get=get_500, head=head_fake(), espera=lambda s: None)
try:
    arq.read()
    check(False, "falha persistente: deveria levantar IOError")
except IOError as e:
    check(len(tentativas) == 6 and "HTTP 500" in str(e), f"falha persistente: 6 tentativas e último erro na mensagem ({e})")

# 4) cache mês+ETag da remuneração: ETag igual não relê; diferente relê e atualiza o cache
mes_atual = f"{cp.HOJE.year}{cp.HOJE.month:02d}"
dados_cache = {"mes": f"{cp.HOJE.month:02d}/{cp.HOJE.year}", "ministros": [{"nome": "Ministra Exemplo"}]}
cache = {"remuneracao": {"mes": mes_atual, "etag": '"abc"', "dados": dados_cache}}
cab0, zip0 = cp.cabecalho_remoto, cp.zip_remoto
cp.cabecalho_remoto = lambda caminho: ("https://exemplo/siape.zip", '"abc"', 200)
cp.zip_remoto = lambda *a, **k: (_ for _ in ()).throw(AssertionError("não devia reler com ETag igual"))
check(cp.remuneracao(cache) == dados_cache, "cache: ETag igual devolve o guardado sem reler o arquivo")

def zip_siape():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Cadastro.csv", "Id_SERVIDOR_PORTAL;DESCRICAO_CARGO;NOME;ORG_EXERCICIO;DATA_INGRESSO_CARGOFUNCAO\n"
                                   "1;MINISTRO DE ESTADO;MINISTRA EXEMPLO;MINISTÉRIO EXEMPLO;2023-01-01\n".encode("latin1"))
        z.writestr("Remuneracao.csv",
                   ("Id_SERVIDOR_PORTAL;REMUNERAÇÃO BÁSICA BRUTA (R$);ABATE-TETO (R$);OUTRAS REMUNERAÇÕES EVENTUAIS (R$);"
                    "FÉRIAS (R$);GRATIFICAÇÃO NATALINA (R$);REMUNERAÇÃO APÓS DEDUÇÕES OBRIGATÓRIAS (R$);"
                    "TOTAL DE VERBAS INDENIZATÓRIAS (R$)(*)\n1;46.366,19;0,00;0,00;0,00;0,00;35.000,00;0,00\n").encode("latin1"))
    buf.seek(0)
    return zipfile.ZipFile(buf)

cp.cabecalho_remoto = lambda caminho: ("https://exemplo/siape.zip", '"def"', 200)
cp.zip_remoto = lambda *a, **k: zip_siape()
r = cp.remuneracao(cache)
check(r["ministros"][0]["nome"] == "Ministra Exemplo" and r["ministros"][0]["bruto"] == 46366.19,
      "cache: ETag diferente relê o arquivo inteiro")
check(cache["remuneracao"]["etag"] == '"def"' and cache["remuneracao"]["mes"] == mes_atual,
      "cache: mês+ETag novos guardados depois da releitura")
cp.cabecalho_remoto, cp.zip_remoto = cab0, zip0

print(f"✅ {len(oks)} checagens OK · ❌ {len(erros)} erros")
for e in erros:
    print("❌", e)
sys.exit(1 if erros else 0)
