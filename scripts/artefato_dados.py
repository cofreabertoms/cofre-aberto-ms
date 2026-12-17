#!/usr/bin/env python3
"""Cofre Aberto MS — artefatos entre jobs sempre cifrados (decisão do dono de 16/12/2026).

O repositório é público: artefato do Actions é baixável por qualquer pessoa logada no GitHub. Os dados que um job
passa para o outro levam nome de servidor (folhas, diárias, supersalários) e documento de pessoa física antes da
anonimização. Por isso todo artefato de dados sobe cifrado com a chave do cofre (secret ARTEFATO_CHAVE), por
scripts/cifrar_artefato.sh, com retenção de 1 dia.

  python3 scripts/artefato_dados.py empacotar NOME 'dados/x.json' 'dados/camaras/**' '!dados/y.json' ...
      junta os arquivos (mesma sintaxe de caminhos do upload-artifact: glob, ** e exclusão com !) e cifra em
      artefato_cifrado_NOME/NOME.tar.gpg (pasta própria por artefato; o cifrar_artefato.sh apaga a pasta se falhar)
  python3 scripts/artefato_dados.py abrir PASTA [DESTINO]
      decifra todo .tar.gpg da PASTA (download-artifact) no DESTINO (padrão: raiz do repositório, caminhos preservados)
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def empacotar(nome, padroes):
    os.chdir(ROOT)
    incl, excl = set(), set()
    for p in padroes:
        for linha in p.split("\n"):
            linha = linha.strip()
            if not linha:
                continue
            alvo = excl if linha.startswith("!") else incl
            pad = linha.lstrip("!")
            for f in glob.glob(pad, recursive=True):
                if os.path.isfile(f):
                    alvo.add(os.path.normpath(f))
    arquivos = sorted(incl - excl)
    if not arquivos:
        print(f"ℹ️ {nome}: nenhum arquivo — nada a enviar")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        for f in arquivos:
            d = Path(tmp) / f
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, d)
        saida = f"artefato_cifrado_{nome}/{nome}.tar.gpg"
        r = subprocess.run(["bash", "scripts/cifrar_artefato.sh", tmp, saida])
        if r.returncode:
            return r.returncode
    print(f"🔒 {nome}: {len(arquivos)} arquivo(s) cifrado(s) em {saida}")
    return 0


def abrir(pasta, destino=None):
    destino = destino or str(ROOT)
    achou = sorted(Path(pasta).rglob("*.tar.gpg")) if Path(pasta).exists() else []
    if not achou:
        print(f"ℹ️ nenhum artefato cifrado em {pasta}")
        return 0
    erro = 0
    for f in achou:
        r = subprocess.run(["bash", str(ROOT / "scripts" / "decifrar_artefato.sh"), str(f), destino])
        erro |= r.returncode
    shutil.rmtree(pasta, ignore_errors=True)
    return erro


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "empacotar":
        sys.exit(empacotar(a[1], a[2:]))
    if len(a) >= 2 and a[0] == "abrir":
        sys.exit(abrir(a[1], a[2] if len(a) > 2 else None))
    print(__doc__)
    sys.exit(1)
