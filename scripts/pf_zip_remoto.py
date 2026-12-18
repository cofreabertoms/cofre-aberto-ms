#!/usr/bin/env python3
"""Lê um arquivo de dentro de um .zip remoto grande sem baixar o zip inteiro (requisições HTTP com Range).
Usado pelo Pente-fino para tirar só o CSV de MS dos arquivos nacionais do TSE."""
import io, urllib.request, zipfile


class ArquivoHttp(io.RawIOBase):
    def __init__(self, url, cab=None):
        self.url, self.cab, self.p = url, cab or {}, 0
        r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD", headers=self.cab), timeout=120)
        self.tam = int(r.headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.p

    def seek(self, off, whence=0):
        self.p = off if whence == 0 else self.p + off if whence == 1 else self.tam + off
        return self.p

    def readinto(self, b):
        if self.p >= self.tam:
            return 0
        fim = min(self.tam, self.p + max(len(b), 1 << 16)) - 1
        h = dict(self.cab, Range=f"bytes={self.p}-{fim}")
        for t in range(5):
            try:
                dados = urllib.request.urlopen(urllib.request.Request(self.url, headers=h), timeout=300).read()
                break
            except OSError:
                if t == 4:
                    raise
        n = min(len(b), len(dados))
        b[:n] = dados[:n]
        self.p += n
        return n


def abrir_membro(url, sufixo):
    """Abre (em fluxo) o membro do zip remoto cujo nome termina em `sufixo`."""
    z = zipfile.ZipFile(io.BufferedReader(ArquivoHttp(url), buffer_size=1 << 20))
    nome = next(n for n in z.namelist() if n.endswith(sufixo))
    return z.open(nome)
