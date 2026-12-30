#!/usr/bin/env python3
"""Workflows do GitHub Actions: YAML válido e sem chave repetida no mesmo mapa.

Erro nosso de 17/12/2026: três chaves `run:` no mesmo passo do atualizar.yml
(DIOGRANDE/ASSOMASUL/DOEMS) fizeram o GitHub rejeitar o workflow na largada
(0 jobs) e a coleta das 00h37 não iniciaria. O yaml comum aceita chave
duplicada em silêncio (fica a última), por isso a leitura aqui é estrita.
"""
import glob
import os
import sys

try:
    import yaml
except ImportError:
    print("❌ pyyaml não instalado (pip install pyyaml)")
    sys.exit(1)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class LeitorEstrito(yaml.SafeLoader):
    pass


def _sem_duplicada(loader, node, deep=False):
    chaves = [k.value for k, _ in node.value]
    duplicadas = sorted({k for k in chaves if chaves.count(k) > 1})
    if duplicadas:
        raise ValueError(
            f"chave repetida {duplicadas} na linha {node.start_mark.line + 1}")
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


LeitorEstrito.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _sem_duplicada)


def main():
    arquivos = sorted(glob.glob(os.path.join(RAIZ, ".github", "workflows", "*.yml"))
                      + glob.glob(os.path.join(RAIZ, ".github", "workflows", "*.yaml")))
    if not arquivos:
        print("❌ nenhum workflow encontrado")
        return 1
    erros = []
    for caminho in arquivos:
        nome = os.path.relpath(caminho, RAIZ)
        try:
            with open(caminho, encoding="utf-8") as f:
                yaml.load(f, Loader=LeitorEstrito)
        except Exception as e:
            erros.append(f"{nome}: {e}")
    # 30/12/2026: cada "run:" tem de ser bash válido (aspas trocadas na Presidência derrubaram o passo de 27 a 30/12)
    import subprocess
    for caminho in arquivos:
        try:
            wf = yaml.safe_load(open(caminho, encoding="utf-8")) or {}
        except Exception:
            continue
        for jn, job in (wf.get("jobs") or {}).items():
            for st in (job or {}).get("steps") or []:
                cmd = (st or {}).get("run")
                if not cmd or (st.get("shell") or "bash").split()[0] not in ("bash", "sh"):
                    continue
                r = subprocess.run(["bash", "-n"], input=cmd, text=True, capture_output=True)
                if r.returncode:
                    erros.append(f"{os.path.basename(caminho)} → {jn} → {st.get('name') or cmd[:60]}: bash inválido ({r.stderr.strip()[:120]})")
    if erros:
        print("❌ workflow inválido (o GitHub rejeita na largada, 0 jobs):")
        for e in erros:
            print("  -", e)
        return 1
    print(f"✅ {len(arquivos)} workflows: YAML válido, nenhuma chave repetida")
    return 0


if __name__ == "__main__":
    sys.exit(main())
