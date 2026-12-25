"""Todas as notas da cota em MS (15/12/2026, pedido do dono):
quatro Casas reunidas, categoria comum com regra, CPF só mascarado,
divergência declarado × lido dos vereadores de CG visível."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from gerar_todas_notas import categoria_comum, documento  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


check(categoria_comum("DIVULGAÇÃO DA ATIVIDADE PARLAMENTAR.") == "Divulgação", "divulgação federal")
check(categoria_comum("COMBUSTÍVEIS E LUBRIFICANTES.") == "Veículos e combustível", "combustível federal")
check(categoria_comum("PASSAGEM AÉREA - SIGEPA") == "Viagens", "passagem é viagem")
check(categoria_comum("Consultorias, Assessorias, Pesquisas") == "Consultorias e assessorias", "consultoria ALEMS")
check(categoria_comum("Serviços", "Sociedade Individual de Advocacia") == "Advocacia", "advocacia antes de consultoria")
check(categoria_comum("FORNECIMENTO DE ALIMENTAÇÃO DO PARLAMENTAR") == "Alimentação", "alimentação federal")
check(categoria_comum("TELEFONIA") == "Escritório e apoio", "telefonia é escritório e apoio")
check(categoria_comum("Coisa sem palavra-chave") == "Outros", "sem palavra-chave fica em Outros")
check(documento("11.485.532/0001-82") == "11.485.532/0001-82", "CNPJ como publicado")
check(documento("123.456.789-09") == "***.***.***-**", "CPF sem nenhum dígito (25/12/2026)")
check(documento("") == "" and documento("—") == "", "sem documento fica vazio (não verificado)")

d = json.load(open(ROOT / "dados" / "todas_notas_cota_ms.json", encoding="utf-8"))
check([c["chave"] for c in d["casas"]] == ["alems", "federais", "senadores", "vereadores-cg"],
      "quatro Casas, só MS")
check(sum(c["notas"] for c in d["casas"]) == d["totalNotas"] == len(d["notas"]), "notas por Casa fecham o total")
check(abs(sum(c["total"] for c in d["casas"]) - d["totalGeral"]) < 0.01, "total por Casa fecha o geral")
check(abs(sum(n[8] for n in d["notas"]) - d["totalGeral"]) < 0.05, "soma das notas fecha o geral")
check(abs(sum(d["totalPorCategoriaComum"].values()) - d["totalGeral"]) < 0.05,
      "categorias comuns somam o geral, sem dupla contagem")
cg = next(c for c in d["casas"] if c["chave"] == "vereadores-cg")
check(cg["periodo"] == "jan–set/2026" and cg["declarado"] > cg["total"]
      and abs(cg["declarado"] - cg["total"] - cg["diferencaDeclaradoLido"]) < 0.01,
      "CG jan–set com declarado × lido e diferença explícita")
check(all(len(re.sub(r"\D", "", n[6])) != 11 for n in d["notas"]), "nenhum CPF inteiro nas notas")
txt = json.dumps(d, ensure_ascii=False)
check(not re.search(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)", txt), "sem CPF formatado na base")
html = (ROOT / "todas-as-notas-da-cota-ms" / "index.html").read_text(encoding="utf-8")
for trecho in ("Todas as notas da cota em MS", "divergência visível", "não verificado",
               "Categoria comum — regra publicada", "bn-q", "todas_notas_cota_ms.json"):
    check(trecho in html, f"página mostra: {trecho}")
painel = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
lateral = painel[painel.index('<aside class="sidebar">'):painel.index("</nav>", painel.index('<aside class="sidebar">'))]
check('class="nav-link"' in lateral and 'href="/todas-as-notas-da-cota-ms/"' in lateral
      and "Todas as notas MS</a>" in lateral,
      "aba lateral mostra: Todas as notas MS")
for href, rotulo in (
        ("/governo-ms/", "Governo MS completo"),
        ("/contador-da-arrecadacao-ms/", "Contador da arrecadação"),
        ("/fiscalizacao-do-interior-ms/", "Fiscalização do interior"),
        ("/pente-fino/", "Sinais de alerta"),
        ("/planos-de-compras-ms/", "Planos de compras"),
        ("/gastos-por-tema-ms/", "Gastos por tema"),
        ("/advocacia-e-consultoria-ms/", "Advocacia e consultoria"),
        ("/ranking-das-cidades-ms/", "Ranking das cidades"),
        ("/receita-dos-municipios-ms/", "Receita dos municípios"),
        ("/termometro-da-transparencia/", "Termômetro"),
        ("/cartao-corporativo-presidente/", "Cartão do presidente"),
        # "Salário do STF" saiu do menu em 16/12/2026 (item duplicado: fica o STF, commit 63e82fe4f7)
        ("/perguntas/", "Perguntas")):
    check(f'href="{href}"' in lateral and f"{rotulo}</a>" in lateral
          and (ROOT / href.strip("/") / "index.html").exists(),
          f"aba lateral mostra: {rotulo}")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ todas as notas da cota ok")
