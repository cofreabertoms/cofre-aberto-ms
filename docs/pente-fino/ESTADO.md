# Pente-fino — estado em 18/12/2026 (passagem do Claude Code para a sessão Muse)

**Nome público desde 22/12/2026: "Sinais de alerta"** (site e posts), endereço `/pente-fino/` mantido; "Pente-fino" é só o nome interno.

O Pente-fino é o motor de detecção de risco nos gastos públicos de MS que vai substituir a aba "Auditoria". Ele **aponta onde olhar, não acusa**: só "sinal de atenção", cada sinal com prova e link da fonte oficial, sem CPF, e nada vai ao ar sem aprovação do dono. A prioridade é prefeituras, câmaras e vereadores das 79 cidades; só entra o que serve para MS.

**Hoje nada do Pente-fino está publicado no site.** As fases 0, 1 e 2 estão prontas ou em andamento; as fases 3 a 6 ainda não começaram.

## 1. Onde fica cada coisa

| O quê | Onde |
|---|---|
| Método público (50 trilhas: código, fontes, cálculo, peso, falsos positivos, situação atual, regras de publicação, créditos) | `config/pente_fino_trilhas.json` |
| Referência (Alice/CGU, LabContas/TCU, Serenata, Querido Diário, Brasil.IO) | `docs/pente-fino/trilhas-referencia.md` |
| Leitor da Receita completa (em fluxo, só MS e ligados; CPF nunca gravado; razão social de MEI sem o CPF) | `scripts/pf_receita.py` |
| Eleitos municipais e doadores de 2024 (TSE; 6 dígitos do CPF só em memória, recuperados de candidaturas de 2016 a 2022) | `scripts/pf_eleitos.py`, `scripts/pf_zip_remoto.py` (lê só o CSV de MS dentro dos zips nacionais do TSE) |
| Sanções: CEIS, CNEP, CEPIM e leniência por arquivo completo; TCU/CNJ por CNPJ só em lote incremental | `scripts/pf_sancoes.py` |
| Checkpoint cifrado das fontes (retomada entre execuções) | `scripts/pf_checkpoint.py`, ramos `pf-checkpoint-*` da fila privada |
| Compras do PNCP das prefeituras e câmaras (modalidade, amparo legal; itens e vencedores) | `scripts/pf_pncp_compras.py` |
| Atas das sessões no PNCP (piloto de 5 cidades; número de licitantes; o PDF é lido e apagado) | `scripts/pf_atas.py` |
| Motor (trilhas, pontuação, dossiê, fila) | `scripts/pf_motor.py` |
| Testes (CPF nunca gravado, trilhas completas, pontuação, regras de publicação) | `tests/test_pente_fino.py`, que roda no "Testar site" |
| Varredura mensal | `.github/workflows/pente-fino.yml` |
| Fila interna (casos e dossiês não aprovados) | repositório **privado** `cofreabertoms/pente-fino-fila`: `varreduras/AAAA-MM/casos.json`, `varreduras/AAAA-MM/dossies/<id>.md`, `decisoes/decisoes.json` |
| Credencial da fila | secret `FILA_TOKEN` do `cofre-aberto-ms`: token fine-grained só para o `pente-fino-fila`, Contents read/write, válido até 18/12/2027. O workflow o usa por HTTPS, no cabeçalho do git, nunca na URL. Teste de escrita feito em 18/12/2026 (execução 50212555400, arquivo `testes/escrita-50212555400.txt`) |
| Trabalho temporário (base SQLite, TSE, PNCP, atas, sanções) | `pente_fino_tmp/` (no `.gitignore`; nunca no Git público) |

## 2. O que está pronto

**Fase 0 — Inventário:** entregue ao dono em 18/12/2026. A Auditoria tem 29 regras e 379 sinais, mas quase nada no interior. O interior tem 12 critérios na Fiscalização do interior (a1–a12). Os Diários têm 3 sinais. Os Limites das câmaras usam o art. 29.

**Fase 1 — Base de dados:**
- **Receita 2026-12:** 1.130.571 estabelecimentos (1.008.204 em MS), 976.509 empresas, 383.973 sócios e 688.372 registros do Simples/MEI. São 4.857 sócios casados com o TSE, sem CPF gravado.
- **TSE:** 1.009 eleitos municipais de 2024 (720 confirmáveis por CPF de candidatura anterior) e 2.935 doações de pessoa física a eleitos.
- **PNCP:** 15.077 compras desde 2025. Itens e vencedores lidos em 590 das 7.665 compras competitivas, as maiores primeiro.
- **Sanções:** CEPIM (1.924 CNPJs), leniência (120) e CEIS/CNEP (`dados/sancoes.json`). A consulta TCU/CNJ dos 6.158 fornecedores estava rodando localmente e ficou incompleta; a varredura mensal refaz.
- **Sem fonte:** não há lista pública de impedidos do TCE-MS. O Painel de Preços não serve para compras municipais, que quase nunca trazem o código CATMAT; por isso a referência de preço é a mediana de MS no PNCP.

**Fase 2 — Trilhas** (contagem em `config/pente_fino_trilhas.json`):
- **Ativas (17):** EMP-01, 02, 03, 05, 06, 07 e 08; PRE-03; POL-01, 03 e 04; CAM-02; COT-01, 03, 04 e 05. A PRE-04 (fracionamento) está marcada como ativa, mas roda na Auditoria e na Fiscalização do interior, não no motor.
- **Parciais (20):** LIC-01 (piloto), LIC-02, LIC-05, LIC-08 e PRE-01 (dependem dos itens do PNCP já lidos); EXE-04 (só roda com o ano fechado, a partir de 10/01/2027); e as que existem só na Auditoria ou na Fiscalização do interior (EMP-04, PRE-02, PRE-05, EXE-01 a EXE-03, POL-02, POL-05, POL-06, CAM-01, CAM-03 a CAM-05).
- **Planejadas (13):** LIC-04, 06, 07, 09 e 10; MUN-01 a MUN-05; CAM-06; EMP-09 (bloqueada: não há fonte pública do número de empregados por CNPJ); COT-02 (falta o limite oficial mensal de cada casa).

**Fila:** varredura 2026-12 com 3.654 casos (49 altos, 793 médios, 2.813 baixos), entregue no `pente-fino-fila`.

**Pontuação:** pontos = peso × força × 6. Cada trilha conta uma vez por caso (o sinal mais forte). O total vai até 100: alto a partir de 60, médio a partir de 30.

## 3. Decisões do dono (não reabrir)

- **17/12/2026, Fase 0:**
  - (1) Receita completa processada uma vez por mês no Actions, em fluxo, só ligados a MS, sem arquivo bruto e sem CPF de sócio.
  - (2) Fontes novas para uso interno: TCU, TCE-MS, CEPIM, leniência e Painel de Preços.
  - (3) Fila em repositório privado, `pente-fino-fila`; os 20 casos de maior pontuação só no chat.
- **Prioridade da Fase 1 e 2:** Receita, depois sócio agente político, doador municipal, licitação, diárias de vereador, emergencial e fim de ano/mandato.
- **18/12/2026 (mensagem datada de 17/12/2026):**
  - (1) **Regras da Rosie (COT-01 a COT-05) aprovadas** para a CEAP de MS, a ALEMS e a verba da Câmara de CG, com crédito à Open Knowledge Brasil (licença MIT) no "Como funciona".
  - (2) **Atas em PDF do PNCP aprovadas** no piloto de 5 cidades: Naviraí, Três Lagoas, São Gabriel do Oeste, Sidrolândia e Inocência; reserva, Ponta Porã.
  - (3) Fila por HTTPS com o `FILA_TOKEN`.
  - (4) **Antes de publicar:** caso de CNPJ baixado ou inapto (EMP-02) só vai ao ar depois de conferir o CNPJ no documento de pagamento, porque pode ser erro do portal. Todo "sócio doou" (POL-03) leva a frase: "Doação a campanha é legal; o sinal é a coincidência entre doação e contrato, que merece verificação."
  - (5) **MEI é tratado como empresa:** nome do MEI + CNPJ, nunca CPF.
- **Foco só em MS** (dono, 18/12/2026): Estado, 79 prefeituras, 79 câmaras, ALEMS e parlamentares de MS.

As regras 4 e 5 já estão no método (`regrasPublicacao`, `fraseObrigatoria`, `antesDePublicar`), no motor e no teste.

## 4. O que falta

1. **Fase 2, restante:**
   - **COT-02:** buscar os limites oficiais da CEAP, da CEAPS, da ALEMS e da verba da Câmara de CG.
   - **LIC-03 e LIC-04:** a ata do Compras.gov.br mostra os concorrentes só como "Licitante 01, 02...". A identidade só aparece em atas de outras plataformas; avaliar quais plataformas usam as 5 cidades.
   - **LIC-07, 09 e 10:** leitura do texto do edital (PDF no PNCP).
   - **MUN-01 a MUN-05 e CAM-06.**
   - **EXE-04:** passa a rodar sozinha em janeiro.
2. **Fases 3 a 6:**
   - Fase 3: grafo empresa–sócio–endereço–político.
   - Fase 4: estatística por pares, Benford, ano eleitoral.
   - Fase 5: pontuação por órgão, cidade e vereador; decisões do dono em `decisoes/decisoes.json`; taxa de acerto por trilha.
   - Fase 6: renomear "Auditoria" para "Pente-fino", com redirecionamentos, páginas e selo. Qualquer página precisa de prévia em print e da aprovação do dono.
3. **Varredura no Actions:** a manual de 18/12/2026 (autorizado pelo dono via WhatsApp em 18/12 07h27; disparada manualmente pela sessão Muse, tentativa 2 = reexecução da mesma run) foi cancelada no teto de 5 h, sem entrega à fila. Ajuste em 18/12/2026, antes de rodar de novo: 5 jobs separados (Receita/cruzamentos 75 min, sanções 25, PNCP 50, trilhas+pontuação 25, entrega 15), fontes em paralelo, entrega sempre (`if: always()`) com relatório do incompleto. CEIS/CNEP/CEPIM/leniência por arquivo completo cruzado localmente; TCU/CNJ só fornecedor novo ≥ R$ 10 mil ou ≥ R$ 250 mil com cache vencido, lote de até 1.200. Checkpoint cifrado por fonte na fila privada (cache do Actions expira entre meses); PNCP incremental por data e itens em lotes de 800. Meta: mensal completa em menos de 2 h de parede. A agendada segue no dia 22 (`41 6 22 * *`) só se os ajustes estiverem publicados e testados antes; senão, pausar o agendamento e avisar o dono.
4. **Câmara de CG:** 19 das 2.397 notas de verba têm CNPJ com dígito inválido, por erro do OCR dos PDFs. Isso é dado publicado; é correção nossa.
5. **TCC da Enap sobre a Alice** (Gottselig, 2022): o servidor recusou a conexão em 18/12/2026; ler quando abrir.
6. **Querido Diário:** confirmar quais cidades de MS ele cobre (a API recusou a conexão segura em 18/12/2026).

## 5. Cuidados para quem continuar

- **CPF:** a razão social de MEI vem da Receita com o CPF completo do dono no fim. `sem_cpf()` tira o número no leitor e no motor, e o passo de entrega recusa qualquer número com formato de CPF. Não afrouxar.
- **Nomes de pessoas** nos dossiês (sócios, doadores) ficam **só na fila privada**. Publicar exige a aprovação do dono, caso a caso, e as regras de publicação acima.
- **Homônimos:** sócio casado só pelo nome e pela faixa etária aparece como ":nome" e com força 0,5, marcado "NÃO confirmado por CPF". Nunca publicar sem conferência manual.
- **Associação ou fundação:** o "sócio" da Receita é dirigente, e o motor reduz o peso do sinal.
- **PNCP:** a cidade vem pelo código do IBGE. O motor converte para o nome curto (`ibge_slug()`).
- **Artefatos:** o repositório público só aceita artefato cifrado, com retenção de 1 dia (teste `test_artefatos_cifrados`). Por isso a base da Receita não é guardada entre execuções; a varredura mensal refaz tudo, em mais ou menos 1 a 2 h de leitura em fluxo.
- **Rede:** o ambiente da sessão precisa liberar `arquivos.receitafederal.gov.br` (compartilhamento WebDAV público da Receita), `certidoes-apf.apps.tcu.gov.br` e `cdn.tse.jus.br` para rodar localmente.
- **Commits:** um commit por item, push só pelo `bash scripts/push_seguro.sh`, testes passando, sem coleta rodando.

## Fase 6 em 18/12/2026
- Dono aprovou os 20 casos mais fortes em 18/12/2026. Casos EMP-02 só publicam após conferir CNPJ no documento de pagamento; placeholder/erro da fonte vira problema na fonte/não verificado.
- Aba preparada localmente: principal, caso e Como funciona com 17 trilhas ativas; menu Pente-fino; redirects de Auditoria e Alertas de contratos. Publicação só após prévia desktop/celular aprovada, meta até 23/12/2026.
- Depois, semanal sem tirar a aba do ar: 29/12 trilhas PNCP/LIC-01; 05/01/2027 EXE-04/COT-02/LIC-03-04; 12/01 grafo; 19/01 estatística com simulação; 26/01 pontuação por órgão/cidade/vereador e taxa de acerto.


## Correção das fontes — 19/12/2026

- Autorizado pelo dono via WhatsApp em 19/12 16h25: fontes oficiais não podem abrir página genérica pedindo CNPJ.
- Casos aprovados guardam fonte nomeada, URL e detalhe/limitação. Receita abre preenchida com o CNPJ (comprovante após verificação da Receita); TSE abre direto na candidatura quando o endereço foi confirmado; Quality/Elotech/Fiorilli abrem na consulta de despesas/empenhos, com filtro manual pelo CNPJ/empenho quando o portal não oferece link direto. Sem direto confirmado, fica “não verificado” com motivo, sem link genérico disfarçado de prova.
- Motor futuro: `pf_eleitos.py` preserva código da unidade eleitoral e da eleição; `pf_motor.py` monta Receita/TSE/portal pela mesma regra.

## Adiantamento aprovado pelo dono — 19/12/2026 (sem tirar a aba do ar, sem caso novo publicado)

- **LIC-01:** além de um só licitante, um só com lance (força 0,5); cobertura das atas no resumo (`atasLidas/SemAta/SemTexto/ComLicitantes/ComCnpj`).
- **LIC-03/LIC-04:** implementadas onde a ata traz CNPJ (sócio/endereço/telefone/e-mail em comum; rodízio do mesmo grupo de 2–5 em 4+ licitações do órgão). Ata anonimizada do Compras.gov.br = identidade não verificada, nenhum sinal. LIC-04: planejada → parcial.
- **EXE-04:** função pura testável, pares do mesmo ente/porte (8+ pares ou não verificado), folha/13º/previdência fora, trimestre final em fim de mandato municipal. Só roda com ano fechado: 2026 entra a partir de 10/01/2027 (hoje as bases só têm 2026; órgãos avaliados de 2025 = 0).
- **COT-02:** motor pronto (mês + acumulado × limite do ato, em `config/pente_fino_limites_cota.json`); **nenhum limite preenchido** — fontes secundárias divergem (CEAP/MS) e o limite da Câmara de CG está judicialmente disputado; sem ato oficial conferido, nenhum sinal nasce. COT-02: planejada → parcial. Falta conferir o ato de cada casa.
- **Fase 3 grafo:** `scripts/pf_grafo.py` → `grafo.json` na fila privada (componentes empresa–sócio–endereço–político, contato só em hash); não cria sinal novo.
- **Fase 4 estatística:** `scripts/pf_estatistica.py` → `estatistica.json` na fila privada (Benford por órgão, pares mediana/MAD, simulação de falso sinal com semente fixa). Rodada real em 19/12/2026: 62 órgãos com Benford (35 em não conformidade — triagem, não prova); simulação: limiar z=3,5 gera ~3,3 falsos sinais/varredura e z=5,0 ainda ~1,6 — limiar estatístico só vira sinal com essa taxa aprovada. Ano eleitoral não verificado (bases com um só ano).
- **Fase 5 pontuação:** `pontuacao_agregada.json` na fila privada (órgão/cidade/vereador-parlamentar, saturação 100×(1−0,5^(soma/60))) + taxa de acerto por trilha das decisões (hoje não verificada: sem decisões registradas lidas pelo motor).
- Trilhas: 17 ativas (aba inalterada), 22 parciais, 11 planejadas. Casos novos só na fila privada, aprovação caso a caso; nenhum caso novo publicado nesta rodada e nenhuma mudança visual.

## Atualização 23/12/2026 — atividade vereadores CG e pausa
- Página `/atividade-vereadores-campo-grande/` no ar com ranking (pesos em `config/ranking_atividade_cg.json`), após ocultação temporária por colunas trocadas corrigidas e teste `test_atividade_colunas.py`.
- CSVs das atas (matérias/moções v2, requerimentos) conferidos item a item; Papy = Epaminondas Neto.
- **Pausa (dono, 23/12/2026 às 14h46): Claude Code assume o repositório; nenhum commit da sessão Muse sem o dono pedir.**

## Relatório privado de nomeações cruzadas — 30/12/2026
- Pedido do dono (30/12/2026): HTML único e autossuficiente, **só na fila privada**, em `relatorios/nomeacoes-cruzadas/AAAA-MM-DD.html`, refeito a cada cruzamento (`pente-fino-nepotismo.yml`).
- Gerador público só com código: `scripts/pf_relatorio_nepotismo.py` (lê `pente_fino_tmp/nepotismo/nepotismo_cruzado.json`; recusa gravar com CPF ou matrícula). Teste com dados fictícios: `tests/test_pf_relatorio_nepotismo.py` (Testar site).
- Área restrita com login (Cloudflare Access): só proposta separada, se o dono pedir; não mexer em Cloudflare/DNS sem ordem dele.
- 30/12/2026 (pedido do dono): autarquias/fundações do Estado separadas do "Governo de MS" no cruzamento (Detran, Agesul, PGE, Agraer, UEMS + as com 50+ comissionados); agentes = topo pelo símbolo (CCA-DP, CCA-SEC, CCA-00 a 07). Registro na seção 3.0.
- 30/12/2026 (pedido do dono): Dourados (Betha) lido 3× — lista diferente entre leituras = pares "base instável — não verificado"; casos com data do agente, frequência do sobrenome no próprio órgão e cargo de gabinete/assessoria; Bonferroni (0,05 ÷ pares, teto 0,01) para nível alto, com linha pública nos princípios.
- 30/12/2026 (dono, correção de método): frequência do sobrenome local ao órgão (municipal = folha da prefeitura; estadual = folha do Governo de MS); raro só se raro nas duas amostras; linha de base refeita igual.
- 30/12/2026 (aprovado pelo dono): métodos 1 (sócios em comum, Receita em fluxo) e 2 (empresa de comissionado/agente paga por órgão) no cruzamento; dígitos só em memória; saídas metodo1_socios_comuns.json e metodo2_empresas.json só na fila; métodos 3 e 4 aguardam.
- 30/12/2026 (aprovado pelo dono): método 3 (comissionado doador de campanha, TSE 2022/2024) no cruzamento; saída metodo3_doacoes.json só na fila; método 4 (filiação) parado.
- 30/12/2026 (pedido do dono): pontuação v2 (`scripts/pf_pontuacao.py`), parentesco × troca. Alto = recíproco + datas ≤365 dias + autoria verificada no PDF dos dois lados + parentesco confirmado em fonte oficial + Bonferroni. Médio = raro nos dois sentidos + 1 fator além do sobrenome. Baixo = o resto. Também: cargo político à parte (Tema 1000), triângulos de 3 órgãos (teto médio) e atos dos Diários (`scripts/pf_atos.py`) com autoria inferida ou verificada.
  - Parentesco confirmado: só pelo arquivo privado `nepotismo/confirmados.json` da fila (`{"confirmados": [{"comissionado", "agente", "fonteOficial"}]}`), preenchido à mão a partir de documento oficial; nunca rede social nem árvore genealógica.
  - Retrato mensal sem CPF em `nepotismo/historico/AAAA-MM.json` da fila, com entradas, saídas e mudanças de órgão.
  - Caso 2 continua parado (só rascunhos).
- Decisões do dono de 30/12/2026:
  - **Parentesco confirmado:** `nepotismo/confirmados.json` criado vazio na fila. Entrada só por revisão manual do dono, com documento oficial (ato, certidão juntada em processo público, decisão de órgão); nada automático.
  - **Atos retroativos:** coleta do DIOGRANDE e do DOE/MS desde 01/01/2023 só na fila (`fontes/atos/`, `pente-fino-atos-historico.yml`). O Diário do TCE-MS não é coletado.
  - **Sem data de nomeação:** Câmara CG, TJMS, Sanesul e Dourados continuam "não verificado", sem LAI.
  - **TCE-MS:** 3 tentativas com espera crescente e timeout de 180 s.
  - **Método 2:** duplicados juntados e "vínculo por cargo" separado.
  - **Prioridade da revisão:** os 6 casos de prioridade 1 do método 2 (identidade) e depois Beto Avelar.
