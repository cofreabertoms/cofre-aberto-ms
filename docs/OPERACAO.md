# Registro de operação — Cofre Aberto MS

Regra permanente do dono (aprovada em 25/12/2026): erros nossos que **não mudam dado publicado** (timeout, endereço/https
de fonte, teste lento, falha intermitente, log) são corrigidos e publicados sem perguntar, e registrados aqui. Fonte fora
do ar, dado velho ou fonte bloqueada: anotar aqui e tentar de novo 1 vez por dia, sem avisar o dono. O que muda dado
publicado, ICP, dado pessoal, base nova, custo, DNS/Cloudflare ou histórico do Git continua indo para o dono.

Formato: uma linha por evento, mais recente no topo — data (Campo Grande) · o quê · causa · o que foi feito (commit).

## Para o relatório de domingo

Itens que precisam do dono mas não são emergência (dado pessoal/CPF, ICP, base nova, mudança de dado publicado,
reescrita do histórico, custo, DNS/Cloudflare). O relatório semanal leva no máximo 3 decisões e depois move os itens
relatados para "Já relatado".

| Desde | Item | Decisão pedida |
|---|---|---|

### Já relatado

| Relatado em | Item |
|---|---|
| 27/12/2026 | Reescrita do histórico do Git (máscaras de 5 e 6 dígitos): feita em 26/12/2026; aguardando só a resposta do suporte do GitHub à limpeza do cache (relatório semanal de 27/12/2026) |
| 27/12/2026 | Proposta da busca automática de leis novas que mudam as emendas dos vereadores de CG (aprovada em princípio pelo dono em 26/12/2026): levada ao relatório semanal de 27/12/2026 para o "pode implementar" |
| 27/12/2026 | Jobs que estouraram o tempo (análise de 7 dias + correção geral (a)–(d)): **aprovado pelo dono em 27/12/2026** e implementado no mesmo dia (ver "Correções operacionais"); comparação de duração e status antes × depois no relatório depois da coleta de 28/12/2026 às 00h37 |

## Correções operacionais

| Data | O quê | Causa | Feito |
|---|---|---|---|
| 30/12/2026 | ICP de Emendas deixou de mostrar o pagamento do Iguatemi "aguardando a fonte" (prazo 16/01/2027) desde a conferência de 29/12/2026, sem a fonte ter resolvido | o rodízio da conferência manda a emenda já tentada para o fim da fila (~12 dias); fora da amostra, a pendência sumia | emendas com pagamento em aberto (aguardando a fonte ou divergência, até baterem) entram todo dia além das 30 do rodízio; teste em `tests/test_aguardando_fonte_emendas.py`; volta ao ICP na próxima conferência completa |
| 30/12/2026 | Falha escondida: passo diário que nem rodou (Presidência, 27–30/12) contava como "não programado" e a reserva não o refazia | sem linha do `passo_fonte.py` e com o job verde, `coleta_por_base.py` supunha agenda própria | passo diário sem linha vira "sem registro" (aviso + reserva refaz só esse job); "não programado" só com `"agenda"` no registro; teste confere que toda fonte do registro tem chamada ao `passo_fonte.py`; disparo manual aceita `so` (só alguns jobs) e `push_seguro.sh --disparar-coleta --so` |
| 30/12/2026 | Coleta da Presidência da República (CGU) parada desde 27/12/2026 (dados anteriores mantidos) | aspas trocadas na linha do passo em `atualizar.yml` (erro de sintaxe do bash), entrou no commit de 27/12 dos limites de tempo por passo | linha corrigida; `tests/test_workflows_yaml.py` passou a conferir a sintaxe bash de cada passo (aecdab1ed0) |
| 28/12/2026 | Conferência de Publicidade com 20 divergências falsas | valor do SIG lido 100× maior: o ponto decimal era apagado como milhar (erro nosso na correção de 27/12) | `_valor_sig` em scripts/validar_fontes.py; teste local: 129 conferidos, 0 divergência; vale na próxima conferência da coleta |
| 28/12/2026 | Conferência da Publicidade sem a parte da Prefeitura ("fonte inacessível", nota 76 por cobertura de 18%) | a conferência filtrava o SIG pela categoria "88", mas o formulário espera o código da natureza 33903988; a exportação vinha vazia | filtro corrigido; teste local: 89 de 89 empenhos achados; a próxima conferência confere a parte da Prefeitura um a um |
| 28/12/2026 | Testar site reprovou: aba Supersalários do painel com 26 px de rolagem lateral no celular | mensagem técnica longa da fonte (endereço do TCE-MS sem espaço) na linha "Fonte" não quebrava | `.fonte-txt`/`.fonte-msg` com quebra de palavra longa no `cofre-aberto-ms.html`; smoke local sem rolagem |
| 27/12/2026 | Correção geral dos estouros de tempo (aprovada pelo dono em 27/12/2026), 4 commits "Coleta (a)…(d)" | cascata: passo sem teto derrubava o job, o que o job coletou bem se perdia e a reserva refazia a coleta inteira; máscara de CPF varria o repositório todo em cada job | (a) `scripts/passo_fonte.py` + `config/orcamento_passos.json`: 41 passos de fonte com limite próprio (max(5, 2× mediana, 1,25× maior sucesso) de 20–27/12); estourou = desfaz, "fonte lenta", job segue; limite do job = soma + folga. (b) máscara/pacote/upload com `always()`, passo interrompido desfeito, `commit_e_push` baixa todo job que rodou, `dados/coleta_por_base.json` + aviso `coleta-aviso.js` ("os dados de <base> são de DD/MM/AAAA"). (c) `scripts/reserva_so.py`: a reserva refaz só os jobs pendentes de hoje; conferência e registro do ICP só das bases coletadas inteiras na execução. (d) máscara só nos arquivos alterados em cada job + `varredura-cpf.yml` diária e a cada mudança da regra; achou algo = `publicar-site.yml` trava. Testes `test_coleta_resiliente.py` e `test_cpf_incremental.py` no Testar site. Sem custo, sem mudar dado publicado nem ICP |
| 27/12/2026 | Job da verba da Câmara CG cancelado nas coletas de 04h37 e 16h03 UTC | verba levou 29 min (portal lento) e o passo de contratos travou 15 min; limite do job de 45 min | job com 70 min e contratos com teto de 8 min, falha mantém o dado anterior (`9b8cc89da2`) |
| 27/12/2026 | Bens item a item dos vereadores de CG sumiram de `dados/eleicoes.json` | a coleta do TSE regravava o arquivo sem a lista que `coletar_bens_vereadores_cg.py` grava | coletor mantém a lista anterior quando candidatura e total são iguais; 46 candidaturas restauradas (`ec71762658`) |
| 26/12/2026 | Conferência da produção legislativa sem resultado em 4 coletas seguidas (aviso da vistoria) | a /processo do Senado passou de 19 s (23/12) para 65 s e estourava o teto padrão de 60 s por base | teto próprio de 150 s (`0f5b26b46e`); regra e pesos não mudam; a próxima coleta confere de novo |
| 26/12/2026 | Páginas de tema com 393 pessoas acima do teto e base de supersalários com 428 (Testar site reprovou o título) | a coleta de supersalários não passou na integridade (1.383 registros contra 92.919) e a base ficou com os dados de 25/12; a proteção da publicação não refazia as páginas de tema, de órgãos e o boletim, nem reaplicava o SEO (o link do gabinete saiu das páginas de vereador) | proteção refaz todos os derivados (`39be3130da`); páginas refeitas com os dados publicados, nota de correção de 90 dias nas 3 páginas e linha no Registro de correções da Metodologia. Supersalários: coleta de amanhã tenta de novo |
| 26/12/2026 | Reescrita do histórico do Git (aprovada pelo dono em 25/12/2026) | máscaras de CPF com dígitos em 15.027 versões de arquivo do histórico | backup cifrado (BACKUP_CHAVE, até 26/03/2027); workflows agendados desligados das 12:01 às 13:21 UTC; git-filter-repo 2.47 com `--sensitive-data-removal`; árvore final idêntica (`38fe52d5`), 1.848 commits; varredura final: 0 máscara com dígito nos dados; push único 13:14–13:18 UTC (`f6d7399279` → `01fa103575`); `d4d03ca181` fora do main e na lista proibida; clones antigos apagados |
| 26/12/2026 | Backup espelho passa a usar o secret próprio BACKUP_CHAVE | o dono não tem a ARTEFATO_CHAVE fora do GitHub, e trocá-la fecharia o cofre cifrado (cifrado/cpf6-*) e o checkpoint do Pente-fino | `backup-espelho.yml` cifra com BACKUP_CHAVE (o dono cria e guarda a senha) |
| 26/12/2026 | Guarda contra histórico antigo no push | plano da reescrita: uma cópia antiga com "git pull" junta as duas histórias | `scripts/conferir_commits_proibidos.sh` + `config/commits_proibidos.txt`, chamado pelo `push_seguro.sh`; teste `tests/test_commits_proibidos.py` |
| 25/12/2026 | "Testar site" estourou o tempo (abertura de página aos 30 s e job aos 45 min) | runner do GitHub lento; nenhum teste reprovou | teste do monitoramento dos robôs em job próprio, em paralelo; smoke de volta a 45 min (`77ac9f0ef5`); o limite tinha subido para 60 min antes (`1c1762abd4`) |
| 25/12/2026 | Log público do Actions com nome de quem recebeu diária e não é vereador confirmado (6 coletores) | linha de log imprimia o nome | só a contagem no log, teste `tests/test_logs_sem_nome.py` (`5faa0cd083`); logs antigos de 66 execuções apagados |
| 25/12/2026 | Diagnóstico dos municípios tomou o portal da Câmara de Rio Negro/PR como da Câmara de Rio Negro/MS | endereço adivinhado pelo padrão do fornecedor (cidade homônima) | portal adivinhado só vale se a página for de MS (`2b6acde573`); a Câmara de Rio Negro/MS segue no Quality |
| 25/12/2026 | Câmara de Sonora sem coleta desde 27/10 | portal mudou para https na porta 8079 | endereço corrigido (`ed18cf1b33`) |
| 25/12/2026 | Coleta das câmaras cancelada aos 30 min | tempo do job | job com 55 min e orçamento por câmara (`b0195a7985`) |

## Fontes fora do ar, velhas ou bloqueadas (tentar 1x por dia)

| Desde | Fonte | Situação | Última tentativa |
|---|---|---|---|
| 30/12/2026 | DIOGRANDE — download das edições (diogrande.campogrande.ms.gov.br/download_edicao) | a lista de edições responde, mas o download devolve uma página "não encontrada" (HTTP 200, HTML, sem captcha), daqui e do Actions, inclusive para a edição de 30/12/2026; a página pública fica com o dado até a edição de 29/12/2026 e o aviso de fonte fora do ar (decisão do dono de 31/12/2026) · `monitor: diogrande` | 31/12/2026 |
| 30/12/2026 | Folha da Câmara de Corumbá (Fiorilli, swb.corumba.ms.gov.br:8079/transparenciacm, entidade 46) | HTTP 500 na listagem de servidores (as despesas e diárias da câmara seguem pela coleta); o nepotismo cruzado tenta de novo a cada execução e a vistoria 1x por dia | 30/12/2026 |
| 27/12/2026 | Folha da Câmara de CG (Fiorilli, 45.225.6.93:8079) | sem conexão desde a coleta de 27/12/2026 (14h51 de CG), daqui e do Actions; despesas e diárias vêm do portal novo; pessoal dos gabinetes fica com a folha anterior; sem conexão também na coleta de 28/12/2026 (00h37) e às 10h00 de CG sem conexão também nas 2 reservas de 28/12/2026, em 29/12/2026 (coleta e reserva) e na coleta de 30/12/2026; diagnóstico de 30/12/2026: não é bloqueio geográfico (porta 8079 abre de 38 países; a página também não respondia do Brasil pelo check-host), e às 09h55 de CG voltou a responder ao Actions, lenta (27 s até o 1º byte); **voltou**: a reserva de 30/12/2026 (13h04 UTC) coletou a folha 12/2026 (902 registros) e os contratos (372) — queda encerrada | 30/12/2026 09h12 |
| 28/12/2026 | Lista de contas irregulares do TCE-MS (contasirregulares.tce.ms.gov.br) | sem resposta (erro de conexão) desta sessão e do Actions; a consulta de processos do TCE-MS responde | 28/12/2026 (diagnóstico só leitura) |
| 25/12/2026 | Folha de Bonito e de Miranda (Fiorilli) | HTTP 500 do servidor da Fiorilli em todos os meses; despesas funcionam | 25/12/2026 |
| 14/12/2026 | Câmara de Bela Vista (Quality) | portal instável (503); última coleta 14/12/2026 | 26/12/2026 (coleta diária, sem resposta) |
| 25/12/2026 | TJMS (www e www5) | bloqueado fora do Brasil (também a partir do Actions); no Chrome do dono (28/12/2026) os endereços antigos do Anexo V/VII da Res. CNJ 102 dão "página não existe" (portal novo, menu não carrega na automação): pedir por LAI | 28/12/2026 |
| 28/12/2026 | MPMS (www.mpms.mp.br, transparencia, transparenciaweb, feadmptransparencia) | sem conexão desta sessão e do Actions (provável bloqueio fora do Brasil); no Chrome do dono (28/12/2026) "transparenciaweb" não existe mais e o portal novo não terminou de carregar: pedir por LAI | 28/12/2026 |
| 23/12/2026 | Site da Câmara de CG | "Bot Verification" (não contornar); em 28/12/2026 a lista do Diário do Legislativo abriu, mas as páginas das edições voltaram com captcha: acesso parado | em 30/12/2026 a lista de atas e uma ata ordinária de 2026 abriram; a releitura dos 381 projetos (108 atas) parou no 1º acesso, com captcha na ata extraordinária 446/2026 (0 de 108 lidas; nada mudou nos dados) | 30/12/2026 |

- 30/12/2026 — Nepotismo cruzado (pente-fino): o workflow `pente-fino-nepotismo.yml` deixou de disparar no push (cada push gerava um run além do manual, com runs duplicados e um cancelado em 30/12/2026). Agora só no agendamento trimestral (dia 5 de março, junho, setembro e dezembro, 03h41 de Campo Grande) ou à mão; à mão, `so_orgao` refaz só os pares de um órgão. Pedido do dono em 30/12/2026.
- 30/12/2026 — Nomeações cruzadas: a folha do TCE-MS não respondeu na rodada 52824107331 (pares com o TCE e um caso do método 2 caíram); refeita na 52825273485, que leu o TCE normalmente. Falha intermitente da fonte; se repetir, a rodada deve ser refeita antes de valer.
- 31/12/2026 — Nomeações cruzadas: a folha do TCE-MS deu timeout de novo na rodada 52891647206 (pares com o TCE caíram) e foi lida na rodada só do TCE-MS (52892618158). Decisão do dono de 30/12/2026: novas tentativas automáticas só para essa fonte — até 3 tentativas, espera de 30 s e depois 90 s, timeout de 180 s por acesso (antes 60 s). Esgotadas as tentativas, o TCE-MS fica "não verificado" na rodada e ela deve ser refeita só para o TCE (`so_orgao=tce_ms`). Detalhe técnico: `_tce_get` em `scripts/pf_nepotismo.py`; teste em `tests/test_pf_nepotismo.py`.
- 31/12/2026 — Nomeações cruzadas: coleta retroativa dos atos de pessoal do DIOGRANDE e do DOE/MS desde 01/01/2023 (aprovada pelo dono em 30/12/2026), em `pente-fino-atos-historico.yml`. As duas fontes rodam em jobs separados, com 1 acesso a cada 7 s em cada uma. A gravação vai só para a fila privada (`fontes/atos/`). O workflow se redispara enquanto faltar edição e tiver havido progresso; quando as duas fontes terminam, dispara o cruzamento. O download do DIOGRANDE não responde desta sessão de desenvolvimento (só do Actions); a listagem de edições responde. Execução sem edição lida não se redispara: verificar à mão.
- 31/12/2026 — Emendas (CGU): o arquivo de download da CGU foi republicado entre as coletas de 30/12 e 31/12/2026.
  - Pagamentos de favorecidos de MS em 2026: de 1.330 para 1.276. Entraram 54 pagamentos de 12/2026 (R$ 42,08 milhões) e saíram 108 pagamentos de jan–dez/2026 (R$ 3,36 milhões; 73 de emendas de 2025, 34 de 2026 e 1 de 2024).
  - Total de MS no ano: de R$ 738,99 milhões para R$ 777,78 milhões.
  - Valores corrigidos pela CGU: a emenda 202544830021 (04/2026), que vinha em dobro, passou de R$ 10.827,18 para R$ 5.413,59. A emenda 202514050013, que tinha o mesmo problema do dobro, saiu inteira do arquivo; a nota de "problema na fonte" deixa de valer sozinha (`anexar_notas_fonte`).
  - É mudança da fonte, não erro nosso: o site segue o arquivo da CGU e nada é escondido.
  - Limite: a conferência compara site → API, então um pagamento que sai do download e continua na API não é detectado. Fica registrado aqui e é visto de novo na próxima coleta.
- 31/12/2026 — Governo de MS (despesas, diárias, primeiro escalão e agências/estatais): a fonte não respondeu a tempo na coleta das 00h37. O dado de 30/12/2026 foi mantido, com o 🕓 no painel e a linha na página. A reserva refaz o job hoje (1 vez por dia).
- 31/12/2026 — Testar site: dois erros nossos nos testes, corrigidos sem mudar dado publicado.
  - O teste do menu (`tests/menu_destino.js`) exigia o texto exato do botão e quebrava sempre que o painel mostrava o 🕓 numa aba.
  - O teste do ICP (`tests/test_icp_metodologia.py`) reconstruía a cobertura de Emendas sem a regra de "aguardando a fonte" que o gerador aplica.
- 31/12/2026 — Atos retroativos, 1ª execução (`pente-fino-atos-historico.yml`). Erro nosso: a entrega à fila usava "pull --rebase" num checkout esparso e o Git recusou; a leitura das duas fontes se perdeu (DOE/MS tinha lido 1.165 edições, com 32.654 atos de pessoal).
  - Correção: entrega depois de cada bloco de ~55 min, sem rebase (fetch + reset do índice + commit + push), testada num clone esparso.
  - DIOGRANDE: 0 de 480 edições antigas baixadas no Actions (a listagem responde, o download não). A execução seguinte grava um diagnóstico só com código HTTP e tipo da resposta. Captcha ou bloqueio = parar, sem contornar.
- 31/12/2026 — Atos retroativos, 2ª execução:
  - **DIOGRANDE:** o diagnóstico mostra HTTP 200 com uma página HTML "não encontrada" (1.087 bytes, sem captcha) em todas as variantes do endereço, até para a edição de 30/12/2026. O coletor diário público também não pega edição nova desde a de 29/12/2026. É a fonte fora do ar (download quebrado), não bloqueio nosso. Tentar de novo 1 vez por dia.
  - **DOE/MS:** 0 de 449 downloads no Actions, embora a mesma fonte responda fora dele. Provável limitação aos runners depois das 1.165 leituras da 1ª execução. Pausa subiu para 10 s e a nova tentativa é 1 vez por dia (agendamento diário de `pente-fino-atos-historico.yml`). O log passa a contar os motivos das falhas.
  - **Erro nosso:** com os dois jobs entregando ao mesmo tempo, a entrega do DIOGRANDE apagou os 11 meses do DOE/MS na fila. Os meses foram devolvidos, e agora cada job grava só a pasta da própria fonte.
  - Rodada sem nenhum download não conta tentativa, para a edição não virar "não verificado" por falha da fonte.
- 31/12/2026 — Decisões do dono:
  - **Atos retroativos:** no máximo 100 edições por dia por fonte, 1 acesso a cada 10 s, sem redisparo no mesmo dia. A execução para cedo se as 10 primeiras tentativas falharem. Se o DOE/MS recusar com 403/429, a retroativa daquela fonte para (marca `PARADO.json` na fila) e o dono é avisado; não contornar.
  - **DIOGRANDE:** a página pública fica com o dado até a edição de 29/12/2026 e mostra 1 linha de "fonte fora do ar" enquanto valer a regra dos 7 dias. A linha aparece na próxima geração da página pela coleta.
- 31/12/2026 — **Emergência (dado pessoal), corrigida no mesmo dia:** nome e 6 dígitos do CPF de favorecidos pessoa física de emendas estavam publicados desde novembro (42 pagamentos):
  - em `dados/emendas_municipios.json` e na cópia do painel;
  - em 5 páginas de município (Corumbá, Coxim, Dourados, Fátima do Sul e Três Lagoas);
  - nas chaves das conferências do ICP.

  Correção: rótulo "Pessoa física (nome não publicado)", sem dígito, somado por emenda e mês. O histórico do Git e o `dados/icp_verificacoes.jsonl` (só acréscimo) ainda têm os dados antigos; limpar exige reescrita do histórico, que só o dono decide.
- 31/12/2026 — **A decidir pelo dono:** as licitações do Governo (`dados/governo_ms_licitacoes.json`) têm vencedores pessoa física com nome e CPF todo mascarado (`***.***.***-**`, sem dígitos). Não mexido.
