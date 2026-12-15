# Inventário da expansão do interior — 14/12/2026 (Bloco 0)

Ordem do dono em 14/12/2026: puxar as prefeituras e câmaras que estão só com dados básicos e deixar todas
completas iguais a Campo Grande, incluindo notas de cada vereador onde houver prestação publicada.
Quem implementa é o Muse, não o Claude Code.

## Contagens em 14/12/2026 (antes do Bloco 1)

- Municípios: 79. Páginas básicas já existem para as 78 cidades do interior
  (`camara-municipal/<cidade>/` e `prefeitura-municipal/<cidade>/`), com camada básica
  (TSE 2024, SICONFI, RGF, limites da Constituição e PNCP em rodízio).
- Câmaras do interior: 28 coletadas (26 Fiorilli SCPI + Dourados e Nova Andradina via SAPL),
  20 acompanhadas sem coleta (config/camaras_ms.json, 48 no total) e 30 só com camada básica.
- Prefeituras do interior: 36 coletadas (Fiorilli SCPI), 10 Betha confirmadas sem coleta
  (Dourados, Angélica, Caarapó, Deodápolis, Fátima do Sul, Laguna Carapã, Maracaju, Mundo Novo,
  Porto Murtinho e Rio Brilhante) e 32 só com camada básica. A pesquisa dessas 32 (14/12/2026, fontes
  oficiais) achou: Quality 11, Betha 7, Fiorilli 6, Ágili 4, Megasoft 1 (Anastácio), Elotech 1 (Naviraí),
  CR2 1 (Tacuru) e Sonora não verificado. Migrações confirmadas: Bandeirantes Betha→Quality,
  Naviraí Pronim→Elotech, Tacuru Megasoft→CR2. Com o token anônimo, as prefeituras Betha de Bodoquena,
  Itaquiraí, Nova Andradina e Novo Horizonte do Sul foram confirmadas pelo nome e pelo IBGE em
  14/12/2026 (em Novo Horizonte, o hash válido é o com hífen; o sem hífen, citado em editais, devolve
  erro) — Betha de prefeitura confirmada sobe para 14.
- ICP geral em 13/12/2026: 81. Bases: camaras-ms 51 (peso 1), prefeituras-ms 68 (peso 2),
  camada-basica 70 (peso 1). Nenhuma regra, peso ou fórmula muda nesta expansão.

## Piloto Betha Dourados publicado em 14/12/2026 (Bloco 2, primeira leva)

- Coletor Betha completo (scripts/coletar_betha.py) ligado na coleta diária só para Dourados
  (prefeitura + câmara); as outras 18 entidades Betha confirmadas entram em levas conferidas.
- Prefeitura: 3.692 empenhos de 2026 (pago R$ 724.118.458,21), folha jan–nov/2026 em totais,
  134 contratos, 47 notas fiscais recebidas com link (sem vínculo com empenho: "não verificado").
  SICONFI até 10/2026 diverge: portal R$ 1.626.322.101,94 × declaração R$ 1.643.455.879,39.
- Câmara: 1.615 empenhos, 21 vereadores com subsídio, CEAP como empenhos de indenização
  (242 empenhos, pago R$ 2.046.877,57; notas/prestação "não verificado" + LAI).
  SICONFI até 10/2026 diverge: portal R$ 39.275.299,41 × declaração R$ 38.822.354,37.
- Contagens após o piloto: prefeituras do interior coletadas 40 (39 Fiorilli + Dourados Betha);
  câmaras com financeiro 30 (29 Fiorilli + Dourados Betha) + Nova Andradina só SAPL.
- Simulação de ICP antes de publicar: geral fica 80, camaras-ms 54→57, prefeituras-ms 68.

## Leva Betha 2 publicada em 14/12/2026

- Rio Brilhante, Nova Andradina, Deodápolis e Bodoquena (prefeitura + câmara) coletadas e ligadas
  na coleta diária: 10 órgãos Betha no total. Contagens: 44 prefeituras e 34 câmaras detalhadas.
- SICONFI até 10/2026 diverge nos 8 órgãos (visível nas páginas). Simulação ICP: geral 80,
  camaras-ms 54→58, prefeituras-ms 68.
- Câmara de Rio Verde de Mato Grosso: portal confirmado mas sem dados coletáveis em 14/12/2026
  (sem execução/diárias/folha/contratos) — segue "não verificado" + LAI.
- Restam Betha sem coleta: prefeituras de Angélica, Caarapó, Fátima do Sul, Laguna Carapã,
  Maracaju, Mundo Novo, Porto Murtinho, Itaquiraí e Novo Horizonte do Sul (9).

## Leva Betha 3 publicada em 14/12/2026 — Betha de prefeitura completa

- As 9 prefeituras Betha restantes coletadas e ligadas: 14/14 prefeituras Betha, 53 prefeituras
  do interior detalhadas, 34 câmaras detalhadas. SICONFI diverge nas 9 (visível).
- Betha restante: só a Câmara de Rio Verde de Mato Grosso, sem dados coletáveis no portal.

## Piloto Quality publicado em 14/12/2026 (Bloco 3)

- Câmaras de Terenos e Antônio João coletadas e ligadas na coleta diária (36 câmaras detalhadas).
  Rotas reais da API Quality descobertas no bundle público; sessão pública obrigatória.
- Miranda confirmada mas pesquisa de despesas devolveu 0 empenhos em 14/12/2026 — conferir de novo
  antes de ligar. Demais Quality (câmaras e 11 prefeituras) depois do piloto conferir.

## Estado ao fim de 14/12/2026 (sessão de expansão)

- **74 prefeituras e 68 câmaras do interior com dados detalhados** (de 78+78; Campo Grande à parte).
  Em 14/12 à noite o Betha respondeu: Caarapó, Maracaju e Taquarussu (câmaras) e Taquarussu e
  Rio Verde de Mato Grosso (prefeituras) coletadas. Batayporã e Rio Verde (câmaras): portal sem
  consulta de execução detalhada; Novo Horizonte do Sul (câmara): entidade principal não
  confirmada nos registros — nada gravado.
  Sistemas coletando todo dia: Fiorilli, Betha (30 portais ligados), Quality, Megasoft
  (Anastácio, Tacuru), Elotech (Naviraí) e Ágili (Anaurilândia, Douradina, Jateí, Vicentina).
  ICP geral simulado 80 em todas as levas; nota oficial só na geração da coleta diária.
- Betha novos ligados em 14/12 (Taquarussu pref+cam, Rio Verde pref, Caarapó/Maracaju/
  Batayporã/Novo Horizonte cam): primeira coleta na rodada diária (API devolveu 403 na sessão).
- Faltam prefeituras (4): Batayporã (hash Betha não localizado), Corumbá (sem entidade prefeitura
  no Fiorilli — decisão de metodologia, segue camada básica + LAI), Juti e Sonora (host fora do ar).
- Bloco 1 (14/12 à noite): Angélica, Aparecida do Taboado, Dois Irmãos do Buriti, Miranda e
  Porto Murtinho publicadas com folha/contratos Quality e despesas "não verificado" (0 empenhos
  na fonte).
- Inocência (14/12 à noite, correção do dono): a câmara está no ar e a transparência é Quality, não Fiorilli; entidade confirmada na API (nome/cidade/UF=MS), folha 12/2026 com 9 vereadores e subsídio, 30 contratos, despesas 0 empenhos na fonte ("não verificado" + LAI).
- Jaraguari e Santa Rita do Pardo (14/12 à noite, verificação do dono): sites oficiais no ar linkando o Fiorilli; entidade confirmada pelo nome nos registros (Jaraguari Empresa=3, Santa Rita Empresa=7) e coletadas com vereadores, subsídio e empenhos. Juti: site no ar, mas o financeiro (177.73.104.96:5656/transparenciacm) não respondeu (timeout em 14/12 à noite). Alcinópolis: site no ar, financeiro NúcleoGov responde 403.
- Faltam câmaras (10): Alcinópolis (NúcleoGov 403), Bataguassu (código da câmara não confirmado),
  Juti (site no ar; financeiro sem resposta), Batayporã e Rio Verde (Betha sem consulta de
  execução detalhada), Novo Horizonte do Sul (entidade principal não confirmada nos registros),
  Itaquiraí/Japorã/Nova Alvorada do Sul/Sete Quedas (sem portal localizado).
- Textos de LAI prontos para os restantes em workspace/proactivity/lai-expansao-interior-restantes-1412.md.
- Escopo estrito MS (ordem do dono em 14/12): nenhum ente de outro estado coletado ou publicado.

## Leva Quality prefeituras publicada em 14/12/2026

- Terenos, Antônio João, Bandeirantes, Corguinho, Figueirão, Nioaque, Rio Negro e Rochedo
  coletadas e ligadas na coleta diária (61 prefeituras do interior detalhadas; 43 câmaras).
  SICONFI até 10/2026 diverge nas 8 (visível). Folha em totais do mês mais recente completo,
  histórico acumulando na coleta diária.
- Pendentes Quality: prefeituras de Camapuã e Ladário (slug padrão 404 em 14/12/2026) e
  Caracol (503) — confirmar endereço/sistema antes de coletar.

## Leva Quality câmaras publicada em 14/12/2026

- Bandeirantes, Camapuã, Caracol, Figueirão, Ladário, Rio Negro e Rochedo coletadas e ligadas
  (43 câmaras detalhadas). SICONFI diverge nas 7 (visível).
- Sem empenhos de 2026 na pesquisa Quality em 14/12/2026: Angélica, Aparecida do Taboado,
  Dois Irmãos do Buriti, Miranda e Porto Murtinho (portal confirmado, despesas vazias).

## O que já foi destravado em 14/12/2026

- **Betha sem navegador:** o token anônimo do portal público é pedido direto ao OAuth público da Betha
  (access_mode=anonymous, mesmo fluxo da página, sem login) e o cabeçalho App-Context é montado como a
  página monta (base64 de {"portal": "<hash>"}). Entidade conferida pelo nome e pelo IBGE em /api/portal.
  Confirmadas assim as câmaras de Dourados, Rio Brilhante, Nova Andradina, Deodápolis, Bodoquena e
  Rio Verde de Mato Grosso. Em Dourados o portal publica CEAP por vereador (242 registros em 2026),
  diárias, execução detalhada de despesas, servidores e remunerações e contratos.
- **Quality sem navegador:** a API JSON (web.qualitysistemas.com.br/api/v1) responde com a sessão pública
  da página, sem login. Entidades confirmadas pelo nome/cidade: Terenos (id 22), Antônio João (id 108)
  e Miranda (id 24). Folha por departamento (inclui VEREADORES) e contratos respondem; os endpoints de
  despesas/diárias testados ainda não são os certos — a nota registrada nas páginas diz que o módulo de
  despesas está com os serviços suspensos na plataforma do fornecedor, o que precisa ser retestado.
- **Fiorilli restantes:** códigos de entidade confirmados pelo nome nos registros em 14/12/2026 para as
  câmaras de Guia Lopes da Laguna (Empresa=13), Ivinhema (Empresa=10) e Coronel Sapucaia (Empresa=10).
  Bataguassu, Juti e a prefeitura de Sonora estão em IP que não respondeu daqui; Jaraguari respondeu erro
  de certificado; Inocência responde a página, mas nenhum código de 1 a 30 devolveu empenhos de janeiro;
  na prefeitura de Corumbá os fundos respondem (saúde, assistência, educação, previdência, fundações),
  mas a entidade principal ainda não foi confirmada. Esses ficam "não verificado" com o motivo até a
  confirmação — nada é coletado com código trocado.

## Ordem proposta (por sistema e tamanho)

1. Bloco 1 — Fiorilli restantes já confirmados (Guia Lopes da Laguna, Ivinhema e Coronel Sapucaia),
   depois Bataguassu, Inocência, Jaraguari, Juti e as prefeituras de Corumbá e Sonora quando o código
   da entidade for confirmado pelo nome nos registros.
2. Bloco 2 — Betha: Câmara de Dourados primeiro (CEAP por vereador), depois as 10 prefeituras e as
   câmaras de Rio Brilhante, Nova Andradina, Deodápolis, Bodoquena e Rio Verde de Mato Grosso.
3. Bloco 3 — Quality: piloto Terenos + Antônio João com trava; se conferir, Aparecida do Taboado,
   Miranda, Dois Irmãos do Buriti e Angélica, e as câmaras com indício Quality (Bandeirantes, Ladário
   e Porto Murtinho) depois de confirmado o portal financeiro.
4. Bloco 4 — demais sistemas: Instar (Maracaju e as câmaras com indício Instar), Megasoft (Anastácio),
   sistema próprio (Naviraí), SAPL/sem dados financeiros abertos e os ainda a identificar. Onde não
   houver dado público estruturado, a página fica completa com o que há, bloco "não verificado" com o
   motivo exato do que foi testado e texto de LAI pronto para o dono protocolar.

## Notas de cada vereador

Só onde a câmara publica prestação de contas/verba separada por vereador (Campo Grande e, pelo portal
Betha, Dourados). Nas câmaras Fiorilli testadas até aqui não há prestação publicada: em Aral Moreira,
0 notas vinculadas e nenhum empenho de verba indenizatória — só diárias. Nesses casos a página mostra
despesas e diárias de cada vereador e o bloco de notas "não verificado" com o motivo e o caminho da LAI.

## Tabela dos 79 municípios

| Município | População (estimativa 2024) | Câmara | Prefeitura |
|---|---|---|---|
| Alcinópolis | 4648 | só camada básica — Fiorilli SCPI (portal em IP :8079/transparenciacm; código a confirmar) | coletada — Fiorilli SCPI |
| Amambai | 41414 | coletada — Fiorilli SCPI 9.0 (gastos) + SAPL/Interlegis (processo legislativo) | coletada — Fiorilli SCPI |
| Anastácio | 24741 | acompanhada, sem coleta — Megasoft | só camada básica — Megasoft |
| Anaurilândia | 7735 | só camada básica — Ágili (ÁGILIBlue/OCM Blue) | só camada básica — Ágili (ÁGILIBlue/OCM Blue) |
| Angélica | 11203 | acompanhada, sem coleta — Quality Sistemas (Sistema identificado (Quality Sistemas), mas o módulo de despesas está com os serviços suspensos temporariamente em toda a plataforma do fornecedor — não é um problema específico desta cidade.) | Betha confirmado, sem coleta |
| Antônio João | 9641 | acompanhada, sem coleta — Quality Sistemas (Sistema identificado (Quality Sistemas), mas o módulo de despesas está com os serviços suspensos temporariamente em toda a plataforma do fornecedor — não é um problema específico desta cidade.) | só camada básica — Quality Sistemas |
| Aparecida do Taboado | 29446 | acompanhada, sem coleta — Quality Sistemas | coletada — Fiorilli SCPI |
| Aquidauana | 48561 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Aral Moreira | 11085 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Bandeirantes | 8276 | só camada básica — Quality Sistemas (indício: e-SIC Quality) | só camada básica — Quality Sistemas (migrou de Betha; fonte oficial 2026) |
| Bataguassu | 24004 | acompanhada, sem coleta — Fiorilli SCPI 9.0 (Portal Fiorilli encontrado, mas o código da câmara no portal ainda não foi confirmado (os códigos testados eram de órgãos da prefeitura). Sem coleta até a confirmação.) | coletada — Fiorilli SCPI |
| Batayporã | 10953 | só camada básica — Betha Cloud (hash não localizado) | só camada básica — Betha Cloud (hash não localizado) |
| Bela Vista | 21965 | acompanhada, sem coleta — A identificar | coletada — Fiorilli SCPI |
| Bodoquena | 8849 | só camada básica — Betha Cloud (confirmado 14/12) + Quality em contratos/e-SIC | só camada básica — Betha Cloud (confirmado 14/12 pelo nome/IBGE) |
| Bonito | 24761 | coletada — Fiorilli SCPI 9.0 + LegisSuper | coletada — Fiorilli SCPI |
| Brasilândia | 11840 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Caarapó | 32406 | só camada básica — sistema a identificar | Betha confirmado, sem coleta |
| Camapuã | 13920 | só camada básica — Quality Sistemas | só camada básica — Quality Sistemas |
| Campo Grande | 954537 | coletada (padrão CG) | coletada (padrão CG) |
| Caracol | 5115 | só camada básica — Quality Sistemas | só camada básica — Quality Sistemas |
| Cassilândia | 21549 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Chapadão do Sul | 33791 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Corguinho | 4893 | só camada básica — a identificar (SAPL só no legislativo) | só camada básica — Quality Sistemas |
| Coronel Sapucaia | 14661 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Corumbá | 99107 | coletada — Fiorilli SCPI 9.0 | só camada básica — Fiorilli SCPI 9.0 |
| Costa Rica | 28163 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Coxim | 33390 | coletada — Fiorilli SCPI 9.0 + Superlegis | coletada — Fiorilli SCPI |
| Deodápolis | 14210 | acompanhada, sem coleta — Betha Cloud (desde 2025; Quality antes) (Portal Betha identificado no site oficial da câmara em 13/12/2026; entidade não verificado e coleta ainda não ligada — nenhum valor financeiro é publicado até a conferência na fonte.) | Betha confirmado, sem coleta |
| Dois Irmãos do Buriti | 11470 | acompanhada, sem coleta — Quality Sistemas (Sistema identificado (Quality Sistemas), mas o módulo de despesas está com os serviços suspensos temporariamente em toda a plataforma do fornecedor — não é um problema específico desta cidade.) | coletada — Fiorilli SCPI |
| Douradina | 5749 | só camada básica — Instar (indício: padrão /portal/ + dados abertos JSON) | só camada básica — Ágili |
| Dourados | 260640 | coletada — Betha (financeiro/CEAP) + SAPL (legislativo), piloto 14/12/2026 | coletada — Betha, piloto 14/12/2026 |
| Eldorado | 11633 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Figueirão | 3709 | só camada básica — Quality Sistemas | só camada básica — Quality Sistemas |
| Fátima do Sul | 21388 | só camada básica — Instar (indício: padrão /portal/) | Betha confirmado, sem coleta |
| Glória de Dourados | 10777 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Guia Lopes da Laguna | 10135 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Iguatemi | 14017 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Inocência | 8712 | acompanhada, sem coleta — Fiorilli SCPI 9.0 (Portal Fiorilli encontrado, mas o código da câmara no portal ainda não foi confirmado (os códigos testados eram de órgãos da prefeitura). Sem coleta até a confirmação.) | coletada — Fiorilli SCPI |
| Itaporã | 25075 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Itaquiraí | 19996 | só camada básica — Betha Cloud (confirmado 14/12 pelo nome/IBGE) | só camada básica — Betha Cloud (confirmado 14/12 pelo nome/IBGE) |
| Ivinhema | 29613 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Japorã | 8409 | só camada básica — Fiorilli SCPI | só camada básica — Fiorilli SCPI |
| Jaraguari | 7425 | acompanhada, sem coleta — Fiorilli SCPI 9.0 (Portal de transparência fora do ar no diagnóstico de 02/12/2026. O robô tenta de novo a cada coleta diária.) | coletada — Fiorilli SCPI |
| Jardim | 24509 | coletada — Fiorilli SCPI 9.0 + LegisSuper | só camada básica — Fiorilli SCPI |
| Jateí | 3620 | só camada básica — Ágili (ÁGILIBlue/OCM Blue) | só camada básica — Ágili (ÁGILIBlue/OCM Blue) |
| Juti | 7009 | acompanhada, sem coleta — Fiorilli SCPI 9.0 (Portal de transparência fora do ar no diagnóstico de 02/12/2026. O robô tenta de novo a cada coleta diária.) | só camada básica — Fiorilli SCPI |
| Ladário | 22290 | só camada básica — Quality Sistemas (indício: e-SIC Quality) | só camada básica — Quality Sistemas |
| Laguna Carapã | 7012 | só camada básica — Instar (indício: padrão /portal/ + dados abertos JSON) | Betha confirmado, sem coleta |
| Maracaju | 47558 | acompanhada, sem coleta — Instar Tecnologia | Betha confirmado, sem coleta |
| Miranda | 26487 | acompanhada, sem coleta — Quality Sistemas | coletada — Fiorilli SCPI |
| Mundo Novo | 19937 | só camada básica — Instar (indício: padrão /portal/ + dados abertos JSON) | Betha confirmado, sem coleta |
| Naviraí | 52707 | acompanhada, sem coleta — Sistema próprio (PHP) | só camada básica — Elotech (migrou de Pronim TB) |
| Nioaque | 13412 | só camada básica — Instar (indício: padrão /portal/ + dados abertos JSON) | só camada básica — Quality Sistemas |
| Nova Alvorada do Sul | 23054 | só camada básica — Fiorilli SCPI 9.0 | só camada básica — Fiorilli SCPI 9.0 |
| Nova Andradina | 50610 | coletada — SAPL + Betha Cloud | só camada básica — Betha Cloud (confirmado 14/12 pelo nome/IBGE) |
| Novo Horizonte do Sul | 4811 | só camada básica — Betha Cloud (confirmado 14/12; hash válido é o com hífen) | só camada básica — Betha Cloud (confirmado 14/12; hash válido é o com hífen) |
| Paranaíba | 42543 | coletada — Webline + Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Paranhos | 13323 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Paraíso das Águas | 5777 | só camada básica — sistema a identificar | coletada — Fiorilli SCPI |
| Pedro Gomes | 6974 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Ponta Porã | 97577 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Porto Murtinho | 12864 | só camada básica — Quality Sistemas (indício: e-SIC Quality) | Betha confirmado, sem coleta |
| Ribas do Rio Pardo | 23996 | coletada — SAPL + Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Rio Brilhante | 39936 | acompanhada, sem coleta — Betha Cloud | Betha confirmado, sem coleta |
| Rio Negro | 4933 | só camada básica — Quality Sistemas | só camada básica — Quality Sistemas |
| Rio Verde de Mato Grosso | 20393 | só camada básica — Betha Cloud (confirmado 14/12; Quality até 2022) | só camada básica — Betha Cloud (hash da prefeitura não localizado) |
| Rochedo | 5407 | só camada básica — Quality Sistemas | só camada básica — Quality Sistemas |
| Santa Rita do Pardo | 7174 | só camada básica — sistema a identificar | coletada — Fiorilli SCPI |
| Selvíria | 8593 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Sete Quedas | 11301 | acompanhada, sem coleta — A identificar | coletada — Fiorilli SCPI |
| Sidrolândia | 49374 | coletada — Fiorilli SCPI 9.0 | só camada básica — Fiorilli SCPI 9.0 |
| Sonora | 14822 | coletada — Fiorilli SCPI 9.0 | só camada básica — não verificado (E-Transparência em 2025; endereço :8079 em 2026) |
| São Gabriel do Oeste | 31694 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Tacuru | 11159 | só camada básica — CR2 (migrou de Megasoft) | só camada básica — CR2 (migrou de Megasoft) |
| Taquarussu | 3730 | só camada básica — próprio/documentos no domínio da câmara | só camada básica — Betha Cloud (hash não localizado) |
| Terenos | 18139 | acompanhada, sem coleta — Quality Sistemas (Sistema identificado (Quality Sistemas), mas o módulo de despesas está com os serviços suspensos temporariamente em toda a plataforma do fornecedor — não é um problema específico desta cidade.) | só camada básica — Quality Sistemas |
| Três Lagoas | 141435 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |
| Vicentina | 6476 | só camada básica — Ágili (ÁGILIBlue) | só camada básica — Ágili (ÁGILIBlue) |
| Água Clara | 17647 | coletada — Fiorilli SCPI 9.0 | coletada — Fiorilli SCPI |

Fontes do inventário: config/camaras_ms.json, config/prefeituras_ms.json, config/betha_portais.json,
dados/camada_basica.json (TSE/SICONFI/IBGE) e pesquisa somente-leitura nos sites oficiais das câmaras
em 14/12/2026. "Indício" não é confirmação: nenhum órgão entra em coleta sem a entidade confirmada pelo
nome nos próprios registros.
