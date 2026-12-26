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
assert sum("Ver foto da rua no Google Maps" in b for b in blocos) == 2384
# EI/MEI: endereço completo via espelho que não omite logradouro (22/12/2026)
assert sum("não trouxeram logradouro" in b for b in blocos) == 0
assert sum("Este fornecedor, nesta nota: não verificado" in b for b in blocos) == 49
assert not any("fachada" in b.lower() for b in blocos)
# Proprietários/sócios (20/12/2026; proprietário EI/MEI e endereço 22/12/2026):
# nome e qualificação nas 2.037 com quadro; 347 EI/MEI com proprietário da razão social;
# nunca CPF nem a frase antiga de nome não publicado.
assert sum("Proprietários/sócios" in b for b in blocos) == 2384
assert sum("Nome e qualificação do cadastro" in b for b in blocos) == 2037
assert sum("proprietário/responsável pelo CNPJ" in b for b in blocos) == 347
assert sum("Matriz/filiais" in b for b in blocos) == 2384
assert sum("Funcionários" in b for b in blocos) == 2384
assert not any("nome de sócio não publicado" in b for b in blocos)
assert not any(re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", b) for b in blocos)
# Sobrenome sócio × vereador/gabinete: sinal só sobrenome incomum ou dois
# em sequência, sem afirmar parentesco; resto confere ou não verificado.
assert sum("Sobrenome × vereador/gabinete" in b for b in blocos) == 2384
sinais_sob = [b for b in blocos if "não afirma parentesco" in b]
# 26/12/2026, regra mais rígida aprovada pelo dono em 26/12/2026: só sobrenome raro (até 0,1% dos servidores da Prefeitura
# de CG), composto igual com um não comum ou nome completo de sócio igual; "recorrente" não basta. Com os 688 nomes dos
# gabinetes: 5 pares vereador × fornecedor, 54 notas (antes da regra: 10 pares, 78 notas; antes dos 688 nomes: 30 notas)
assert len(sinais_sob) == 54, len(sinais_sob)
assert sum("Franco Vieira" in b for b in sinais_sob) == 6 and not any("nome completo" in b.lower() for b in sinais_sob)  # texto só com o sobrenome
assert all("sinal de atenção" in b and "Explicação inocente" in b for b in sinais_sob)

guanandy = [b for (v, n), b in zip(notas, blocos)
            if re.sub(r"\D", "", n.get("cnpj") or "") == "08145090000110"]
assert len(guanandy) == 13
assert all("Rua Engenheiro Roberto Mange 2236" in b and "Roseneide Goulart" in b
           and "unidade é matriz" in b for b in guanandy), guanandy[0][:500]
conecta = [(v, n, b) for (v, n), b in zip(notas, blocos)
           if re.sub(r"\D", "", n.get("cnpj") or "") == "59109679000102"]
assert len(conecta) == 8
assert all("Sao Gabriel 40" in b and "google.com/maps/search" in b for _, _, b in conecta)
assert all("Proprietários/sócios" in b and "Sócio-Administrador" in b for _, _, b in conecta)
os.environ["GOOGLE_MAPS_EMBED_API_KEY"] = "chave-de-teste-sem-valor-real"
blocos_foto = [bloco_fornecedor(v, n, ctx) for v, n in notas]
coords = json.loads((ROOT / "dados/fornecedores_coordenadas.json").read_text(encoding="utf-8"))
# Foto incorporada só com coordenada do NÚMERO conferida (IBGE/CNEFE ou
# OSM com house_number). Centroide de rua/CEP mostrava outro número
# (endereço 93, foto no 1313, achado do dono em 22/12/2026): nenhuma
# coordenada publicada pode ter precisão menor que "numero".
assert all(not v.get("lat") or v.get("precisao") == "numero"
           for v in coords.values()), "coordenada sem precisão de número"
esperadas = sum(1 for _, n in notas
                if (coords.get(re.sub(r"\D", "", n.get("cnpj") or "")) or {}).get("precisao") == "numero")
assert esperadas >= 1200, esperadas
assert sum("maps/embed/v1/streetview" in b for b in blocos_foto) == esperadas
# Street View incorporado exige lat,lon; endereço em texto devolve 400.
assert all(re.search(r"streetview\?key=[^&]+&amp;location=-?\d+\.\d+,-?\d+\.\d+", b)
           for b in blocos_foto if "maps/embed/v1/streetview" in b)
assert sum("Ver foto da rua no Google Maps" in b for b in blocos_foto) == 2384
# Sem coordenada do número: foto não verificada com motivo, sem ponto
# aproximado; nota de correção datada em todas as notas com endereço.
assert sum("Foto incorporada <strong>não verificada</strong>" in b
           for b in blocos_foto) == 2384 - esperadas
assert sum("Nota de correção (22/12/2026" in b for b in blocos_foto) == 2384
# O caso do nº 93: Rua Vinte e Cinco de Dezembro, 93 (coworking), ponto
# do CNEFE/IBGE, não o do CEP que caía no nº 1313.
c93 = coords["40425715000100"]
assert c93["precisao"] == "numero" and abs(c93["lat"] - (-20.462357)) < 0.001 \
    and abs(c93["lon"] - (-54.604620)) < 0.001, c93
del os.environ["GOOGLE_MAPS_EMBED_API_KEY"]
print(f"fornecedor na nota: 2433 blocos, 2037 com sócios e botões Maps, {esperadas} com foto "
      "na coordenada do número, 347 sem quadro/logradouro, 49 não verificados, "
      "54 sinais de sobrenome (regra mais rígida de 26/12/2026) OK")
