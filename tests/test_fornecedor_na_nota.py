#!/usr/bin/env python3
"""Bloco específico do fornecedor em todas as páginas de nota da Câmara CG."""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from gerar_paginas_notas_camara_cg import bloco_fornecedor, contexto_fornecedores  # noqa: E402
from notas_camara_cg import anotar_paginas  # noqa: E402

cam = json.loads((ROOT / "dados/camara_municipal.json").read_text(encoding="utf-8"))
vereadores = anotar_paginas(cam["vereadores"])
ctx = contexto_fornecedores(vereadores)
notas = [(v, n) for v in vereadores for n in v.get("despesas") or []]
assert len(notas) == 2433, len(notas)
blocos = [bloco_fornecedor(v, n, ctx) for v, n in notas]
assert all("Este fornecedor, nesta nota" in b for b in blocos)
assert sum("Ver foto da rua no Google Maps" in b for b in blocos) == 2037
assert sum("não traz logradouro" in b for b in blocos) == 347
assert sum("Este fornecedor, nesta nota: não verificado" in b for b in blocos) == 49
assert not any("fachada" in b.lower() for b in blocos)

conecta = [(v, n, b) for (v, n), b in zip(notas, blocos)
           if re.sub(r"\D", "", n.get("cnpj") or "") == "59109679000102"]
assert len(conecta) == 8
assert all("Sao Gabriel 40" in b and "google.com/maps/search" in b for _, _, b in conecta)
assert all("LUIZ CARLOS" not in b for _, _, b in conecta)
os.environ["GOOGLE_MAPS_EMBED_API_KEY"] = "chave-de-teste-sem-valor-real"
blocos_foto = [bloco_fornecedor(v, n, ctx) for v, n in notas]
coords = json.loads((ROOT / "dados/fornecedores_coordenadas.json").read_text(encoding="utf-8"))
esperadas = sum(1 for _, n in notas
                if (coords.get(re.sub(r"\D", "", n.get("cnpj") or "")) or {}).get("lat"))
assert esperadas >= 2000, esperadas
assert sum("maps/embed/v1/streetview" in b for b in blocos_foto) == esperadas
# Street View incorporado exige lat,lon; endereço em texto devolve 400.
assert all(re.search(r"streetview\?key=[^&]+&amp;location=-?\d+\.\d+,-?\d+\.\d+", b)
           for b in blocos_foto if "maps/embed/v1/streetview" in b)
assert sum("Ver foto da rua no Google Maps" in b for b in blocos_foto) == 2037
del os.environ["GOOGLE_MAPS_EMBED_API_KEY"]
print("fornecedor na nota: 2433 blocos, 2037 botões Maps, 347 sem logradouro, 49 não verificados OK")
