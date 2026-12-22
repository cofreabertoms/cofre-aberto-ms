#!/usr/bin/env python3
"""Checkpoint cifrado do Pente-fino no repositório privado da fila.

Cada componente (receita, sancoes, pncp) fica num ramo próprio
``pf-checkpoint-<componente>`` de ``cofreabertoms/pente-fino-fila``, só com
``checkpoint.tar.gpg`` (AES-256, ARTEFATO_CHAVE) e ``meta.json`` sem dado
pessoal. O ramo é substituído a cada gravação: checkpoint é estado de
retomada, não histórico. Assim a execução mensal não depende do cache do
Actions, que expira sem uso, e nenhum dado em texto aberto fica no
repositório público.

Uso:
  pf_checkpoint.py baixar COMPONENTE [--mes AAAA-MM]
  pf_checkpoint.py guardar COMPONENTE CAMINHO [CAMINHO...] [--mes AAAA-MM]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/cofreabertoms/pente-fino-fila.git"
COMPONENTES = {"receita", "sancoes", "pncp"}


def _git_env():
    token = os.environ.get("FILA_TOKEN", "")
    if not token:
        raise RuntimeError("secret FILA_TOKEN ausente")
    import base64
    auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return ["git", "-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {auth}"]


def _rodar(cmd, **kw):
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def baixar(componente, mes=""):
    if componente not in COMPONENTES:
        raise ValueError(componente)
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "repo"
        r = _rodar(_git_env() + ["clone", "-q", "--depth", "1", "--branch",
                                 f"pf-checkpoint-{componente}", REPO, str(destino)])
        if r.returncode:
            print(f"ℹ️ checkpoint {componente}: nenhum guardado ainda")
            return 0
        meta_p, blob = destino / "meta.json", destino / "checkpoint.tar.gpg"
        if not meta_p.exists() or not blob.exists():
            print(f"⚠️ checkpoint {componente}: ramo sem meta/blob — ignorado")
            return 0
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("componente") != componente or (mes and meta.get("mes") != mes):
            print(f"ℹ️ checkpoint {componente}: mês {meta.get('mes')} ≠ {mes} — leitura nova")
            return 0
        if not os.environ.get("ARTEFATO_CHAVE"):
            raise RuntimeError("secret ARTEFATO_CHAVE ausente")
        r = _rodar(["bash", str(ROOT / "scripts" / "decifrar_artefato.sh"), str(blob), str(ROOT)])
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise RuntimeError(f"checkpoint {componente}: não decifrou")
        print(f"♻️ checkpoint {componente} restaurado (gravado em {meta.get('gravadoEm')})")
    return 0


def caminhos_checkpoint(componente, caminhos):
    """Com a base SQLite pronta, os CSV intermediários da Receita ficam fora.

    Juntos eles passavam do limite de arquivo do GitHub e o push do checkpoint
    completo falhava em silêncio; a retomada só precisa da base, do resumo e do TSE.
    Sem a base (execução interrompida), os intermediários entram para retomar.
    """
    existentes = [Path(c) for c in caminhos if (ROOT / c).exists()]
    if componente == "receita" and any(c.name == "receita_ms.sqlite" for c in existentes):
        existentes = [c for c in existentes if str(c) != "pente_fino_tmp/receita"]
    return existentes


def guardar(componente, caminhos, mes=""):
    if componente not in COMPONENTES:
        raise ValueError(componente)
    if not os.environ.get("ARTEFATO_CHAVE"):
        raise RuntimeError("secret ARTEFATO_CHAVE ausente")
    sys.path.insert(0, str(ROOT / "scripts"))
    import datas_cg

    existentes = caminhos_checkpoint(componente, caminhos)
    if not existentes:
        print(f"ℹ️ checkpoint {componente}: nada para guardar")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        palco = tmp / "palco"
        for rel in existentes:
            alvo = palco / rel
            alvo.parent.mkdir(parents=True, exist_ok=True)
            if (ROOT / rel).is_dir():
                shutil.copytree(ROOT / rel, alvo, dirs_exist_ok=True)
            else:
                shutil.copy2(ROOT / rel, alvo)
        repo = tmp / "repo"
        repo.mkdir()
        r = _rodar(["bash", str(ROOT / "scripts" / "cifrar_artefato.sh"), str(palco),
                    str(repo / "checkpoint.tar.gpg")], env=os.environ.copy())
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise RuntimeError(f"checkpoint {componente}: não cifrou")
        (repo / "meta.json").write_text(json.dumps(
            {"componente": componente, "mes": mes or None,
             "gravadoEm": datas_cg.agora().isoformat(timespec="seconds"),
             "caminhos": [str(c) for c in existentes]}, ensure_ascii=False, indent=1), encoding="utf-8")
        g = _git_env()
        for cmd in (["init", "-q", "-b", f"pf-checkpoint-{componente}"],
                    ["add", "checkpoint.tar.gpg", "meta.json"],
                    ["-c", "user.name=Cofre Aberto (Claude)", "-c", "user.email=noreply@anthropic.com",
                     "commit", "-q", "-m", f"Pente-fino: checkpoint {componente}"]):
            r = _rodar(g + cmd, cwd=repo)
            if r.returncode:
                raise RuntimeError(f"checkpoint {componente}: git {cmd[0]} falhou")
        tamanho = (repo / "checkpoint.tar.gpg").stat().st_size
        r = _rodar(g + ["push", "-q", "--force", REPO,
                        f"HEAD:refs/heads/pf-checkpoint-{componente}"], cwd=repo)
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise RuntimeError(f"checkpoint {componente}: push para a fila privada falhou ({tamanho} bytes)")
        print(f"🔒 checkpoint {componente} guardado na fila privada ({tamanho} bytes)")
    return 0


def main(a):
    mes = a[a.index("--mes") + 1] if "--mes" in a else ""
    if "--mes" in a:
        i = a.index("--mes")
        a = a[:i] + a[i + 2:]
    if len(a) >= 2 and a[0] == "baixar":
        return baixar(a[1], mes)
    if len(a) >= 3 and a[0] == "guardar":
        return guardar(a[1], a[2:], mes)
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
