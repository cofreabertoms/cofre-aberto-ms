#!/usr/bin/env python3
"""Obras do interior: sinal sem afirmar parada, cobertura declarada.

Trava também o classificador (correção de 17/12/2026): contrato que só cita
obra/construção/asfalto no objeto — assessoria, aquisição de material,
elaboração de projeto, locação, gerenciamento, jurídico — não é obra e não
pode voltar para a seção nem para o sinal."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("gerar_obras", ROOT / "scripts" / "gerar_obras.py")
gerar_obras = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gerar_obras)
eh_obra = gerar_obras.eh_obra_interior

# exemplos reais da auditoria de 17/12/2026: não são obra
NAO_OBRA = [
    # Costa Rica R$ 21,50 mi e Mundo Novo R$ 9,75 mi: abriam a tabela do sinal
    "Contratação de empresa especializada na execução dos serviços de assessoria tributária, "
    "consultoria e auditoria fiscal com assessoramento técnico a fim de avaliar, revisar e orientar",
    "A execução dos serviços de assessoria tributária, consultoria e auditoria fiscal com "
    "assessoramento técnico a fim de avaliar, revisar e orientar a sistemática aplicada aos tributos",
    # Dourados R$ 7,59 mi: material, não execução
    "Aquisição de emulsão asfáltica de ruptura lenta - RL 1C, objetivando atender demandas e "
    "necessidades da Secretaria Municipal de Serviços Urbanos.",
    # Nova Andradina R$ 8,50 mi
    "CONTRATAÇÃO EMPRESA GERENCIAMENTO INFORMATIZADO DESPESA COM INSUMOS DE CONSTRUÇÃO CIVIL E AFINS",
    # Ribas do Rio Pardo R$ 4,79 mi
    "Contratação de serviços jurídicos especializados na propositura e acompanhamento de demandas "
    "judiciais e/ou administrativas visando o estudo, levantamento, questionamento de obras",
    # Caarapó R$ 5,79 mi: projeto de drenagem/pavimentação não é a obra
    "ADESÃO A ATA DE REGISTRO DE PREÇO PARA CONTRATAÇÃO DE PESSOA JURÍDICA PARA ELABORAÇÃO DE "
    "PROJETOS BÁSICOS E EXECUTIVOS DE DRENAGEM DE ÁGUAS PLUVIAIS, PAVIMENTAÇÃO, ACESSIBILIDADE",
    # equipamento para a Secretaria de Obras não é obra
    "AQUISIÇÃO DE EQUIPAMENTOS E MAQUINÁRIOS EM ATENDIMENTO AS NECESSIDADES DA SECRETARIA DE "
    "OBRAS, VIAÇÃO E SERVIÇOS URBANOS DO MUNICÍPIO",
    "Contratação de empresa especializada para a execução de serviços de locação de máquinas "
    "pesadas e caminhões com operador, para atender as necessidades da Secretaria de Obras",
    "Locação de imóvel destinado à instalação provisória da Escola Municipal, durante o período "
    "de execução das obras de reforma de seu prédio escolar.",
    "A presente aquisição refere-se à obtenção de 01 (um) trator agrícola, destinado ao "
    "fortalecimento das atividades produtivas, em atendimento à Secretaria de Obras",
    "Delegação, por meio de concessão administrativa, da prestação dos SERVIÇOS de ILUMINAÇÃO "
    "PÚBLICA no MUNICÍPIO – PARCERIA PÚBLICO-PRIVADA (PPP).",
    # implantação de sistema/internet não é obra física
    "Contratação de Empresa Especializada para Desenvolvimento e Implantação de Sistema de "
    "Informações Geográficas, Fornecimento de Imagens, Atualização Cadastral",
    "Contratação de empresa especializada para implantação, manutenção, fornecimento de internet "
    "link dedicado a banda larga com tecnologia de fibra ótica",
    # assessoria de fiscalização da execução das obras não é a obra (Ladário)
    "CONTRATAÇÃO DE EMPRESA ESPECIALIZADA PARA CONSULTORIA E ASSESSORIA, NA PRESTAÇÃO DE SERVIÇOS "
    "TÉCNICOS ESPECIALIZADOS DE ENGENHARIA, VISANDO O APOIO TÉCNICO NA SUPERVISÃO E FISCALIZAÇÃO "
    "DA EXECUÇÃO DAS OBRAS E SERVIÇOS",
]
# execução de obra afirmada no objeto: é obra
OBRA = [
    "Contratação de empresa especializada para a Obra de Construção de Escola em Tempo Integral, "
    "na Vila Célia, Município de Porto Murtinho/MS – FNDE – ESCOLA 9 SALAS",
    "EXECUÇÃO DE OBRA DE INFRAESTRUTURA URBANA - RESTAURAÇÃO FUNCIONAL DO PAVIMENTO, DRENAGEM DE "
    "ÁGUAS PLUVIAIS E SINALIZAÇÃO VIÁRIA DO QUADRILÁTERO ENTRE AS RUAS ITAMARATI E ÁUREA",
    "Contratação de empresa especializada para execução de obras e serviços de "
    "engenharia-pavimentação de estrada vicinal Distrito Nova Itamarati, no Município de Ponta Porã/MS",
    # contratação integrada: projeto + execução continua obra
    "CONTRATAÇÃO DE EMPRESA ESPECIALIZADA EM SERVIÇOS DE ELABORAÇÃO DE PROJETO E EXECUÇÃO DE "
    "CONSTRUÇÃO MODULAR EM PAINÉIS ISOTÉRMICOS",
    # aquisição acessória de obra cuja execução o objeto afirma
    "Execução de obras para revitalização e reforma com aquisição de equipamentos do Teatro "
    "Municipal de Dourados",
    "CONTRATAÇÃO DE EMPRESA ESPECIALIZADA PARA EXECUÇÃO DA OBRA DE CONSTRUÇÃO DE 25 UNIDADES "
    "HABITACIONAIS, INCLUINDO FORNECIMENTO DE MATERIAL E MÃO DE OBRA",
    "Contratação de empresa especializada para implantação do sistema de abastecimento de águas "
    "nos Assentamentos Indaiá III e IV, no município de Aquidauana – MS",
    "CONTRATAÇÃO DE EMPRESA DE ENGENHARIA PARA EXECUÇÃO DE RESTAURAÇÃO DE PAVIMENTO ASFÁLTICO EM "
    "CBUQ, DE PARTE DA RUA SANTO AGOSTINHO",
]

d = json.loads((ROOT / "dados" / "obras.json").read_text(encoding="utf-8"))
i = d.get("interior") or {}
falhas = []
for objeto in NAO_OBRA:
    if eh_obra(objeto):
        falhas.append(f"classificador aceitou não-obra: {objeto[:70]}")
for objeto in OBRA:
    if not eh_obra(objeto):
        falhas.append(f"classificador recusou obra: {objeto[:70]}")
if not i.get("total", {}).get("obras"):
    falhas.append("obras.json sem interior")
if "não verificado" not in (i.get("nota") or ""):
    falhas.append("nota do interior sem não verificado")
for o in i.get("obras") or []:
    if o.get("marcas") and o["marcas"] != ["antiga-sem-empenho"]:
        falhas.append(f"marca inesperada no interior: {o['marcas']}")
        break
    if str(o.get("ibge") or "")[:2] != "50":
        falhas.append("obra do interior fora de MS")
        break
    if not eh_obra(o.get("objeto")):
        falhas.append(f"não-obra publicada no interior: {o.get('cidade')} {(o.get('objeto') or '')[:70]}")
        break
pagina = (ROOT / "obras-atrasadas-ms" / "index.html").read_text(encoding="utf-8")
if "Prefeituras do interior" not in pagina:
    falhas.append("página de obras sem seção do interior")
if falhas:
    print("❌ obras interior:", "; ".join(falhas)); sys.exit(1)
print(f"✅ obras interior: {i['total']['obras']} contratos, {i['comProblema']['obras']} com sinal")
