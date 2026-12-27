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
| 27/12/2026 | **Jobs que estouraram o tempo (pedido do dono de 27/12/2026: análise de 7 dias + correção geral).** De 20 a 27/12/2026, 25 coletas: 9 jobs estouraram o tempo ou falharam. Os casos: verba da Câmara CG 2× (27/12 04h37 e 16h03 UTC: verba 29 min contra 7–12 min normais e contratos travados 15 min contra 0,5 min); Governo MS 1× (27/12 11h58: 50 min contra 6–15 min); PNCP Shows/Aluguéis 1× (22/12: 40 min contra 13–21 min); câmaras MS 2× (22/12 e 25/12, ainda com o limite antigo de 30 min, já corrigido); prefeituras MS 1× (25/12, falha na cifragem); supersalários 1× e ALEMS 1× (27/12, este com 20 min só no checkout — falha do GitHub, checkout normal é 0,2–1,8 min). **Causa: não é um runner lento** (cada job roda num runner diferente; no mesmo minuto, os outros jobs e o checkout estão normais) **nem sobreposição de coletas como origem** (a das 04h37 rodou sozinha). **É de cada fonte**: o servidor da Câmara CG ficou lento em dois horários (os dois passos dele juntos), o do Governo num horário só, o PNCP num dia. **O que é comum é o efeito cascata:** (1) um passo sem orçamento próprio (contratos tinha só 90 s por requisição, sem teto total) estoura o job inteiro; (2) com o job cancelado, o que ele coletou bem (a verba de 29 min, o portal novo) não entra no main; (3) a coleta toda fica "cancelada" e a reserva do GitHub, que só olha "coleta com sucesso", refaz as 2 h de coleta em todas as fontes — hoje foram 3 coletas completas, e a das 16h03 se sobrepôs ao PNCP e aos deputados federais. Sinal à parte: a máscara de CPF passou de ~1 min para 2–3,5 min por job desde 26/12 (12 jobs; o repositório cresceu). **Proposta de correção geral, em vez de só subir limites:** (a) todo passo que fala com fonte externa ganha orçamento próprio (`timeout Nm`, 2× a mediana de 7 dias) e, ao estourar, mantém o dado anterior e grava "fonte lenta" no status, sem derrubar o job; o limite do job vira só rede de segurança; (b) o resultado de cada job é gravado separado (o que deu certo entra no main mesmo se um passo vizinho estourou); (c) a reserva passa a olhar "a coleta de hoje gravou no main" e refaz só os jobs que falharam (rerun-failed-jobs), não a coleta inteira; (d) a máscara de CPF varre só os arquivos alterados no job. Já feito hoje: verba Câmara CG 70 min + contratos 8 min (`9b8cc89da2`). Sem custo, não muda dado publicado nem ICP; se o dono concordar, implemento (a)–(d) em commits separados com teste. | aprovar a correção geral (a)–(d)? |
| 25/12/2026 | Reescrita do histórico do Git (máscaras de 5 e 6 dígitos) | **feita em 26/12/2026** (push 13:14–13:18 UTC); falta só a resposta do suporte do GitHub à limpeza do cache |

### Já relatado

| Relatado em | Item |
|---|---|

## Correções operacionais

| Data | O quê | Causa | Feito |
|---|---|---|---|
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
| 25/12/2026 | Folha de Bonito e de Miranda (Fiorilli) | HTTP 500 do servidor da Fiorilli em todos os meses; despesas funcionam | 25/12/2026 |
| 14/12/2026 | Câmara de Bela Vista (Quality) | portal instável (503); última coleta 14/12/2026 | 26/12/2026 (coleta diária, sem resposta) |
| 25/12/2026 | TJMS (www e www5) | bloqueado fora do Brasil (também a partir do Actions) | 25/12/2026 |
| 23/12/2026 | Site da Câmara de CG | "Bot Verification" (não contornar) | 25/12/2026 (lembrete de checagem em 26/12) |
