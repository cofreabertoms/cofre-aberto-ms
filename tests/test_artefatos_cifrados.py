#!/usr/bin/env python3
"""16/12/2026 (decisão do dono de 16/12/2026): nenhum workflow sobe artefato em texto aberto.

O repositório é público e artefato do Actions é baixável por qualquer pessoa logada no GitHub. Os dados entre jobs
levam nome de servidor e documento de pessoa física antes da anonimização, então todo upload-artifact tem de ser
um arquivo cifrado (.gpg, feito por scripts/cifrar_artefato.sh ou scripts/artefato_dados.py com ARTEFATO_CHAVE) e com
retenção de 1 dia. O teste reprova o workflow que:
  - sobe qualquer caminho que não termine em .gpg;
  - não declara retention-days: 1 (exceção: o backup espelho do histórico, 90 dias, opção A do dono em 25/12/2026);
  - baixa um artefato de dados sem decifrar logo depois (passo com scripts/artefato_dados.py abrir ou
    scripts/decifrar_artefato.sh), salvo o cofre (cofre-cpf6-*), que já é guardado cifrado em cifrado/.
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
erros = []


def caminhos(w):
    p = (w or {}).get("path")
    return [x.strip() for x in str(p or "").splitlines() if x.strip()]


for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
    d = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
    for jn, job in (d.get("jobs") or {}).items():
        steps = job.get("steps") or []
        for i, st in enumerate(steps):
            uses = str(st.get("uses") or "")
            w = st.get("with") or {}
            onde = f"{wf.name} › {jn} › {st.get('name') or uses}"
            if "upload-artifact" in uses:
                ps = caminhos(w)
                if not ps or any(not p.endswith(".gpg") for p in ps):
                    erros.append(f"{onde}: sobe artefato em texto aberto ({', '.join(ps) or 'sem caminho'})")
                # Exceção única: o backup espelho do histórico (cifrado) fica 90 dias — opção A escolhida pelo dono em
                # 25/12/2026 para a reescrita do histórico (o dono baixa e guarda uma cópia).
                ret_ok = "1" if not (wf.name == "backup-espelho.yml" and w.get("name") == "backup-espelho-cifrado") else "90"
                if str(w.get("retention-days")) != ret_ok:
                    erros.append(f"{onde}: retenção {w.get('retention-days')!r} (precisa ser {ret_ok} dia(s))")
            if "download-artifact" in uses:
                alvo = str(w.get("name") or w.get("pattern") or "")
                if alvo.startswith("cofre-cpf6"):
                    continue
                prox = " ".join(str(s.get("run") or "") for s in steps[i + 1:i + 3])
                if "artefato_dados.py abrir" not in prox and "decifrar_artefato.sh" not in prox:
                    erros.append(f"{onde}: baixa '{alvo}' sem decifrar no passo seguinte")

for e in erros:
    print(f"❌ {e}")
print(f"{'✅' if not erros else '❌'} artefatos cifrados: {len(erros)} problema(s)")
sys.exit(1 if erros else 0)
