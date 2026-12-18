# Pente-fino — trilhas de referência (Alice/CGU, LabContas/TCU e projetos abertos)

Levantamento de 18/12/2026, pedido pelo dono em 18/12/2026. **Foco: só o que serve para fiscalizar Mato Grosso do Sul**: o Estado, as 79 prefeituras, as 79 câmaras, a ALEMS e os parlamentares de MS, com prioridade para prefeituras, câmaras e vereadores.
Nada foi copiado da Alice nem do LabContas. Eles não são código aberto, e a lista completa das trilhas da Alice é interna da CGU. O que está aqui vem de publicações oficiais e é reescrito com as nossas palavras.

## 1. O que as publicações oficiais dizem

| Ferramenta | O que é público | Fonte |
|---|---|---|
| **Alice (CGU)** | Usa **37 trilhas de auditoria automatizadas** e analisa cerca de 500 compras por dia. As trilhas são de três tipos: **REGEX** (leitura do texto de edital e termo de referência atrás de cláusula restritiva ou direcionamento), **SQL** (cruzamento com cerca de 40 bases: CEIS, CNEP, Receita e outras) e **sobrepreço** (faixa de preço de referência pelo histórico de compras, considerando volume, local, unidade e descrição). O **indício de conluio** está em desenvolvimento. | Borges, Belga, Gazzola e Morais, "ALICE: Análise automatizada de contratações públicas…", *Cadernos Técnicos da CGU*, 2026 |
| **Alice (CGU)** | Manual prático (dez/2025): "mais de 30 trilhas". Dá um exemplo de cada fase: no planejamento, edital que exige certidão de quitação e métrica de homem-hora em TI; na seleção do fornecedor, vencedor com CNPJ não ativo e capital social baixo; na gestão do contrato, aditivo acima de 25% (50% em reforma) e quadro de funcionários insuficiente. | CGU/SFC, *Manual prático — Solução Alice*, versão 1.0, dez/2025 |
| **Alice (CGU)** | Os autores dizem que "o sigilo das informações sobre as trilhas" impediu listar as trilhas. Na amostra estudada, 76,4% dos alertas foram considerados úteis. | Dantas e Martins, "Estudo sobre a eficácia e a eficiência do uso da ferramenta Alice…", *Cadernos CGU* |
| **Alice (CGU)** | Relatório técnico sobre a história e os resultados da Alice. | *Revista da CGU*, relatório técnico "Alice: desafios, resultados e perspectivas…" |
| **LabContas (TCU)** | É um acervo de cerca de 200 bases de dados (80 TB), não um conjunto público de trilhas. O TCU cita a Plataforma de Alertas, Riscos e Tipologias (PARTS) e as fiscalizações contínuas (21 trilhas implantadas, segundo um relatório de acompanhamento), mas sem publicar as regras. | Barros e Leite, "Inovação no TCU — o impacto do e-Controle", *Revista do TCU*, 2024 |
| **TCU (Acórdãos citados pela CGU)** | Capital social incompatível com o vulto do contrato: Acórdão 2093/2021-Plenário. Quadro de funcionários insuficiente: Acórdão 2668/2022-2ª Câmara e Acórdão 993/2022-Plenário. | Manual da Alice, p. 9 |

Não consegui ler o TCC da Enap "ALICE no país das auditorias" (Gottselig, 2022): o servidor recusou a conexão em todas as tentativas. Fica pendente.

## 2. Cada trilha de referência e se dá para reproduzir em MS com dados públicos

| Referência | Trilha | Dá para reproduzir só com dado público? | Onde entra no Pente-fino |
|---|---|---|---|
| Alice (SQL) | Vencedor com CNPJ não ativo | **Sim**: Receita mensal | EMP-02 (ativa) |
| Alice (SQL) | Capital social incompatível com o contrato (TCU 2093/2021-P) | **Sim**: Receita | EMP-06 (ativa) |
| Alice (SQL) | Empresa impedida (CEIS/CNEP) | **Sim**: CGU, TCU e CNJ | EMP-01 (ativa) |
| Alice (gestão) | Aditivos acima de 25%/50% | **Parcial**: o PNCP traz os termos aditivos e os portais trazem o texto do empenho | PRE-02 (parcial) |
| Alice (gestão) | Quadro de funcionários insuficiente (TCU 2668/2022-2ªC e 993/2022-P) | **Não**: o número de empregados por CNPJ (RAIS/eSocial) não é público | EMP-09, nova, bloqueada por falta de fonte pública |
| Alice (sobrepreço) | Preço acima da faixa histórica (volume, local, unidade) | **Sim**, com o PNCP: compras municipais quase nunca trazem o código CATMAT, por isso usamos a mediana do mesmo item e unidade em MS | PRE-01 (parcial; refinar por volume e porte da cidade) |
| Alice (REGEX) | Edital exige certidão de quitação ou negativa de quitação (fora da Lei 14.133) | **Sim**: edital em PDF no PNCP | LIC-09, nova |
| Alice (REGEX) | Métrica de homem-hora ou "por disponibilidade" em contrato de TI | **Sim**: edital ou termo de referência no PNCP. Prioridade nas câmaras (sistemas, TI) | LIC-10, nova |
| Alice (REGEX) | Cláusula restritiva ou especificação dirigida | **Sim**: edital em PDF | LIC-07 (planejada) |
| Alice (em desenvolvimento) | Indício de conluio | **Parcial**: os concorrentes só aparecem na ata da sessão (PDF) | LIC-03 e LIC-04 |
| TCU (PARTS / contínuas) | Regras não publicadas | **Não dá para saber** | — |

## 3. Projetos abertos: o que dá para reaproveitar em MS

| Projeto | Licença | O que serve para MS | Decisão proposta |
|---|---|---|---|
| **Serenata de Amor / Rosie** (Open Knowledge Brasil / Data Science Brigade) | **MIT** (código), arquivo LICENSE do repositório | São 6 classificadores da cota parlamentar: refeição acima do padrão (`meal_price_outlier`), acima do limite mensal da subcota (`over_monthly_subquota_limit`), deslocamento impossível no mesmo dia (`suspicious_traveled_speed_day`), CNPJ/CPF inválido (`invalid_cnpj_cpf`), CNPJ de campanha eleitoral (`election_expenses`) e empresa irregular na data (`irregular_companies_classifier`). Aplicáveis à **CEAP dos deputados federais e senadores de MS**, à **verba da ALEMS** e à **verba indenizatória da Câmara de CG** (o interior não publica verba de gabinete) | **Reimplementar as regras** (não é preciso copiar código; a MIT também permitiria, com o aviso de copyright) como trilhas COT-01 a COT-05, com crédito no "Como funciona" |
| **Querido Diário** (Open Knowledge Brasil) | **MIT** (código); conteúdo da plataforma **CC BY 4.0** | O repositório tem uma pasta de coletores de MS, mas não consegui confirmar quais cidades: a API não respondeu e o GitHub limitou a consulta em 18/12/2026. O Cofre já coleta direto o DIOGRANDE, o diário da ASSOMASUL (municípios) e o DOEMS | **Não integrar agora.** Conferir a cobertura de MS quando a API responder e usar só para cidade que a ASSOMASUL não cubra (crédito: Querido Diário/OKBR, CC BY 4.0) |
| **Brasil.IO — socios-brasil** (Álvaro Justen) | Código **LGPL-3.0**; dados tratados **CC BY-SA** | Base de empresas e sócios já tratada | **Não usar.** (1) O próprio repositório avisa que o espelho pode estar desatualizado; o Pente-fino já lê a Receita oficial todo mês, em fluxo, só MS. (2) A cláusula "compartilha igual" (BY-SA) obrigaria os dados derivados a sair em BY-SA, e o Cofre publica em CC BY 4.0. |

## 4. Trilhas novas para a nossa lista (`config/pente_fino_trilhas.json`)

Todas com foco em MS:
- **EMP-09** — quadro de funcionários incompatível com o contrato: *bloqueada*, sem fonte pública com o número de empregados por CNPJ.
- **LIC-09** — edital exige certidão de quitação ou negativa de quitação: leitura dos editais municipais no PNCP.
- **LIC-10** — contrato de TI por homem-hora ou "disponibilidade": editais de prefeituras e câmaras no PNCP.
- **COT-01** — refeição acima do padrão (cota e verba: deputados federais e senadores de MS, ALEMS, Câmara de CG).
- **COT-02** — acima do limite mensal da subcota/verba.
- **COT-03** — deslocamento impossível: notas em cidades distantes no mesmo dia, pelo endereço do fornecedor na Receita.
- **COT-04** — nota emitida por CNPJ de campanha eleitoral (natureza jurídica "candidato a cargo político eletivo").
- **COT-05** — CNPJ/CPF inválido ou empresa irregular na data da nota.

Créditos a citar no "Como funciona": CGU (Alice: manual de 2025 e artigos dos Cadernos CGU), TCU (Acórdãos 2093/2021-P, 2668/2022-2ªC e 993/2022-P) e Operação Serenata de Amor / Rosie (Open Knowledge Brasil, licença MIT).
