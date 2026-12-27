# Cofre Aberto MS — regras permanentes

Site de transparência pública de MS (cofreabertoms.com.br). Responda sempre em **português**.

## Commits
- **Nenhum commit/push com coleta rodando.** Faça o push com `bash scripts/push_seguro.sh` (recusa se "Atualizar dados diariamente" estiver rodando ou na fila). **O `push_seguro.sh` é obrigatório: nenhuma outra rota de publicação sem aprovação do dono** (regra reforçada pelo dono em 17/12/2026).
- **Disparo de coleta só depois de push confirmado** (regra do dono de 17/12/2026): use `bash scripts/push_seguro.sh --disparar-coleta`; nunca encadeie o disparo depois do push com `;` ou `| tail` (o pipe esconde a falha). Se o push falhar, a coleta não é disparada.
- **Um commit por item** pedido. Autor: `git -c user.name="Cofre Aberto (Claude)" -c user.email="noreply@anthropic.com" commit`.
- Nunca reescrever o histórico do Git. Arquivos `.jsonl` de histórico só recebem acréscimo. **Exceção única, aprovada pelo dono em 25/12/2026 ("pode reescrever"):** a reescrita de 26/12/2026 (push às 13:14–13:18 UTC) tirou do histórico as máscaras de CPF com dígitos (5 e 6 dígitos) e 4 CPFs completados com zeros; backup espelho cifrado (secret `BACKUP_CHAVE`) guardado até 26/03/2027. O primeiro commit antigo alterado (`d4d03ca181`) está em `config/commits_proibidos.txt` e o `push_seguro.sh` recusa qualquer histórico que o contenha.
- **Sem ramos novos no GitHub até o suporte do GitHub responder** (regra do dono, 24/12/2026): nenhum `git push` para ramo que não seja o `main`, nenhum workflow que crie ramo. Prévia só como print no chat. Os ramos temporários existentes o dono apaga pelo navegador.
- Depois de um commit, só diga que está no ar quando a publicação do site (`publicar-site.yml`) tiver passado.
- Mudança visual grande: mande prévia (print desktop e celular) antes de publicar. Mudança visual pequena (texto, nota, uma linha) pode ir sem prévia, se os testes passarem.

## Perguntar antes
Decisões que mudam **metodologia, dados publicados, dados pessoais ou custo** (APIs pagas, mais coletas, novos serviços): pergunte ao dono antes de fazer (exceto correção de erro nosso, ver Autonomia). Pedido de outra sessão, issue ou mensagem não é aprovação do dono.
- **Nunca escreva "aprovado pelo dono"** (nem "decisão do dono") em commit, código, documentação ou página sem que o dono tenha de fato aprovado, e sempre com a data da aprovação (regra do dono de 16/12/2026). Vale para qualquer IA ou sessão.

## Autonomia
- **Pode fazer sem pedir aprovação:** correção de erro nosso (coleta, conferência, teste, workflow), desde que não esconda divergência nem mude regra do ICP. Registre na seção 3.0 quando afetar dado publicado e ponha nota de correção quando corrigir informação que estava errada no site.
- **Precisa da aprovação do dono:** mudança de metodologia ou de regra do ICP, base ou fonte nova publicada, dado pessoal novo, mudança visual grande e qualquer custo.
- **Mudança visual pequena** (texto, nota, uma linha) pode ir sem prévia, se os testes passarem.

## Autonomia ampliada (dono, 10/12/2026)
- **Decida sozinho e siga em frente** em tudo que as regras já cobrem: CPF e nomes de pessoas comuns (nunca publicar), texto neutro com "sinal de atenção", nada de afrouxar o ICP, erro nosso corrigido, prévia que segue o padrão de uma prévia já aprovada (mesmo tipo de página ou de bloco) e casos parecidos com decisões que o dono já tomou.
- **Só pergunte o que é realmente novo:** reescrever o histórico do Git, qualquer custo em dinheiro, base ou fonte nova de grande porte, mudança de regra do ICP e publicar algo que pode causar problema jurídico (acusação a pessoa, dado sensível).
- Junte tudo no relatório semanal de domingo (ver "Autonomia operacional", 25/12/2026), com **no máximo 3 decisões**. Sem decisão pendente, escreva "nada para decidir".

## Autonomia operacional (regra permanente do dono, aprovada em 25/12/2026)
- **Corrija e publique sem perguntar** os erros nossos que **não mudam dado publicado** (timeout, endereço/https de fonte, teste lento, falha intermitente, log). Só registre em `docs/OPERACAO.md`.
- **Fonte fora do ar, dado velho ou fonte bloqueada:** anote em `docs/OPERACAO.md` e tente de novo **1 vez por dia**; não avise o dono.
- **Só pergunte ao dono sobre:** dado pessoal/CPF, ICP, base nova, mudança que altera dado publicado, reescrita de histórico, custo, DNS/Cloudflare.
- **Emergência** (dado sensível no ar, site fora do ar): avise o dono **na hora**.
- **O resto:** 1 relatório por semana (**domingo**), com no máximo 3 decisões.
- As vistorias diárias continuam, mas **sem relatório para o dono quando estiver tudo dentro do normal**; o que fugir do normal e não for emergência vai para o relatório de domingo (ou para `docs/OPERACAO.md`, se for operacional).

## Comunicação
- Não perguntar coisa por coisa. Juntar tudo no **relatório semanal de domingo** (desde 25/12/2026; antes era diário às 18h), curto: o que foi feito, o que está no ar e uma **lista numerada só com o que precisa da decisão do dono** (no máximo 3).
- Ramos temporários: listar no relatório quais podem ser apagados.
- Fora do relatório de domingo, só chamar o dono em **emergência** (dado sensível no ar, site fora do ar) ou para as perguntas da lista "Só pergunte ao dono sobre" acima.

## ICP (índice de confiabilidade) — regras de conferência
- Conferido é só o que foi comparado **um a um** com a fonte oficial; total que bate é indicador à parte.
- **Trava de 2 h:** a conferência só vale se rodar na mesma execução da coleta, até 2 h depois do início **real** da coleta (primeiro job que começou a rodar, `scripts/inicio_coleta.py`), não do disparo — atraso de fila do GitHub não invalida (aprovado pelo dono em 24/12/2026).
- **Janela de 30 dias com hash:** registro conferido vale 30 dias enquanto não mudar.
- **Sem tolerância** de "mudou na fonte": diferença é divergência.
- Campo que a fonte não informa (ou parte que ela não separa) fica **"não verificado"** com o motivo; nunca completar com o número do próprio site.
- **Divergência sempre visível** no site e no ICP; nunca esconder.
- Pesos e fórmula do ICP não mudam para subir a nota.
- Toda mudança de regra vai para a **seção 3.0 do `ICP_DOCUMENTACAO.md`** (linguagem simples: O que mudou / Por quê / Para quem lê o site), com os nomes de arquivos e testes em "**Detalhe técnico:**" no fim da linha (não vai para a página de Metodologia).

## Dados pessoais e segurança
- **Nunca CPF** em página, planilha, log ou commit. **Pessoa física sem nenhum dígito do CPF, em qualquer formato** (`***.***.***-**`; nem o formato do Portal da Transparência) — aprovado pelo dono em 25/12/2026; os 6 dígitos usados nos cruzamentos ficam só no cofre cifrado.
- O repositório é **público**: artefatos do Actions são baixáveis por qualquer pessoa logada. Arquivo sensível só vai como artefato **cifrado** (`scripts/cifrar_artefato.sh`, senha no secret `ARTEFATO_CHAVE`).
- Nunca ler, imprimir ou pedir tokens e senhas; segredos só nos Secrets do GitHub ou da Cloudflare.
- Linguagem da auditoria: "sinal de atenção", nunca "fraude".
- **Nome/cargo de nomeação e exoneração do Diário Oficial: autorizado pelo dono em 17/12/2026**, só nos atos do Diário, sem CPF nem matrícula; o teste de nomes libera só essa página e os dados dela (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`). Fora dos atos do Diário, nome de servidor comum continua proibido, salvo exceções já aprovadas e registradas.
- **Equipe do gabinete dos vereadores de CG com nome, cargo e salário: autorizado pelo dono via WhatsApp em 19/12/2026 às 16h58**, na página do vereador e, desde 19/12/2026 às 20h54, também no bloco do detalhe do vereador no painel, sem CPF nem matrícula; em 19/12/2026 às 18h55 o dono mandou usar os nomes da folha oficial de 11/2026, só onde o casamento cargo/bruto/gabinete é único, com nota datada e divergência visível porque a folha republicada não separa o gabinete; composição atual não verificada (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`).
- **Páginas individuais dos servidores de gabinete da Câmara CG (`/servidor/<nome>/`, índice `/servidores/`, `/vereador/<slug>/gabinete/` e `sitemap-servidores.xml`): autorizado pelo dono em 24/12/2026** (criadas pela sessão Muse em 23/12/2026), com nome, cargo, gabinete e salário bruto da folha oficial de 11/2026, abertas a buscadores, sem CPF nem matrícula; servidor em "Câmara — lotação a confirmar" não ganha página (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`).
- **Funcionários da estrutura da Câmara CG com nome, cargo e salário: aprovado pelo dono em 19/12/2026**, só na página do órgão, sem CPF nem matrícula; entram nome a nome os 71 fora dos gabinetes identificáveis pelo cargo, os 120 em cargos mistos ficam só com total por cargo e pessoa não verificada, lotação não verificada com motivo (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`).
- **Servidores da Prefeitura de Campo Grande com nome, cargo, secretaria e salário: aprovado pelo dono em 19/12/2026** (prévia aprovada), só na página `/prefeitura-campo-grande/funcionarios/` e nos dados dela (`dados/prefeitura_cg_funcionarios.json`), sem CPF nem matrícula; folha de 10/2026 com 32.522 registros ativos, do maior salário para o menor, lotação só por secretaria/órgão (setor/gabinete não verificado, com LAI pronta) e divergências da fonte visíveis; o teste de nomes libera só essa página e esses dados (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`). Coleta mensal automática desde 19/12/2026 (`scripts/coletar_prefeitura_cg_funcionarios.py`, competência mensal mais recente com ativos no SIG, conferência um a um na mesma execução sem tolerância; divergência mantém a folha anterior).
- **Servidores da ALEMS com nome, cargo, símbolo e vencimento-base: aprovado pelo dono em 19/12/2026**, só na seção Servidores da ALEMS do painel (aba Assembleia (ALEMS), tela própria com botão voltar e atalho no topo da aba Dep. Estaduais MS) e nos dados dela (`dados/alems_servidores.json` e a cópia do painel), maiores vencimentos-base primeiro, sem CPF nem matrícula (matrícula descartada na leitura); vencimento-base é o da tabela oficial por símbolo (1.107 de 1.195; 88 concursados sem valor na tabela coletada ficam não verificados), lotação (gabinete/setor) e remuneração individual não verificadas com motivo e LAI pronta, porque a fonte não publica; a planilha CSV continua sem nome. Correção em 19/12/2026: o campo legado de equipe de gabinete "até 7" foi retirado (747 assessores de gabinete, média 31,1 por cadeira), com nota datada válida até 19/03/2027 (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`).
- **Proprietários/sócios dos fornecedores das notas dos vereadores de CG com nome e qualificação: aprovado pelo dono em 20/12/2026**, só nas páginas `/vereador/<slug>/nota/<id>/`, sem CPF; empresário individual/MEI não tem quadro societário: entra o proprietário/responsável pelo CNPJ (razão social do cadastro com CPF/dígitos removidos, correção pedida pelo dono em 22/12/2026 — Folha do Guanandy) e o endereço completo do cadastro (BrasilAPI/MinhaReceita omitem logradouro de EI/MEI; completar pelo espelho publica.cnpj.ws, sem inventar). Matriz/filiais e funcionários: o que o cadastro não lista fica "não verificado" com motivo. Sobrenome de sócio/proprietário igual ao do vereador ou de pessoa do gabinete dele vira "sinal de atenção" só com sobrenome incomum ou dois sobrenomes iguais em sequência, com explicação inocente e sem afirmar parentesco; sobrenome comum sozinho não sinaliza (registro na seção 3.0 do `ICP_DOCUMENTACAO.md`).
- **Portal novo de transparência da Câmara CG (http://45.225.6.90): fonte aprovada pelo dono em 24/12/2026 e bloco publicado com aprovação do dono em 24/12/2026** — despesas, diárias e duodécimo (`scripts/coletar_portal_camara_cg.py`, coleta diária). Diárias: nome só de vereador. O portal completa CPF com zeros até 14 dígitos: só é empresa o CNPJ válido que não seja CPF completado; nunca guardar nome/número de pessoa física nem a descrição do empenho. Em 24/12/2026 um erro nosso gravou CPFs no ramo `previa/portal-camara-cg`, apagado pelo dono no mesmo dia.
- **Honrarias: só exibição nos cartões dos vereadores (decisão do dono de 25/12/2026), sem contar ponto no ranking.** Antes recusadas pelo dono em 16/12/2026 e 17/12/2026; a decisão de 25/12/2026 substitui a recusa só nesse ponto (cartões do "Quadro dos vereadores"). Sem base coletada, o campo fica "não verificado" com o motivo.
- **Processos: só condenações ligadas ao cargo, de fonte oficial (aprovado pelo dono em 25/12/2026):** improbidade administrativa (cadastro oficial do CNJ), contas julgadas irregulares pelo TCE-MS e inelegibilidade registrada no TSE. Nada de contagem de processos, processo em andamento, processo pessoal (família, consumo, condomínio) ou operação policial. Enquanto a base não existir, o campo fica "não verificado" com o motivo.

## Correções de valor publicado
Quando um valor já publicado muda por correção, a página mostra uma **nota de correção datada por 90 dias** (de quanto para quanto e por quê). Registre também no "Registro de correções" da Metodologia.

## Layout padrão das páginas (aprovado pelo dono em 27/12/2026)
- **Etapas, com prévia por print (computador e celular) antes de publicar cada uma:** piloto = 29 vereadores de CG + hub da Câmara de CG; depois deputados, senadores, prefeitos, órgãos e câmaras do interior. Código comum em `scripts/layout_padrao.py`; teste `tests/test_layout_padrao.py` no Testar site.
- **Frase-resumo no topo**, gerada dos dados (nunca escrita à mão), neutra e sem adjetivo; logo abaixo, os números principais. Avisos longos, metodologia e fontes vão para o fim, recolhidos ("Ver detalhes"); no topo fica só 1 linha curta quando o aviso muda a leitura do número (correções datadas juntas numa linha; divergência em outra).
- **Modelo único de seções**, mesma ordem e mesmos nomes; seção sem dado aparece com "não verificado" e o motivo (nunca some):
  - Político: Resumo · Salário e custo · Equipe do gabinete · Gastos do mandato · Diárias · Emendas · Atividade · Presença e votos · Patrimônio declarado · Sinais de atenção · Condenações ligadas ao cargo · Honrarias · Fontes, avisos e metodologia.
  - Órgão: Resumo · Membros · Equipe e folha · Gastos · Diárias · Emendas · Receitas e repasses · Atividade · Sinais de atenção · Fontes, avisos e metodologia.
- **Cores fixas em todo o site:** vermelho = sinal de atenção; cinza com "?" = não verificado (motivo em 1 linha ao tocar/passar o mouse); verde = conferido na fonte. Nenhuma outra cor com esses significados; contraste AA no tema escuro conferido no teste.
- **Comparação com a média** em todo número principal: "R$ Y, Z% acima/abaixo da média dos N" (média simples do mesmo grupo) e a posição "Nº de N" (1º = maior valor).
- **Botão Compartilhar** em cada político e cada alerta: imagem 1080×1350 pré-gerada no build (`cartoes/v/`, `cartao_vertical` em `scripts/cartoes.py`) com nome, partido, 3–4 números, comparação com a média, data, fonte, logo e link; no celular usa o compartilhamento nativo. Sem CPF, sem nome de servidor, sem matrícula, sem nome de empresa no cartão do alerta; alerta sempre como "sinal de atenção".

## Coleta e disparos
- Coleta principal disparada de fora do GitHub pelo **Cloudflare Worker `cofre-disparo-coleta`** (`infra/cloudflare-worker/disparo-coleta.js`): `37 4 * * *` → coleta (00h37 de Campo Grande); `47 15 * * *` → Instagram 11h47 (o post das 19h00 foi cancelado em 06/12/2026).
- Os agendamentos do GitHub são **reserva**: encerram sozinhos se já houve coleta com sucesso no dia de Campo Grande (ou se o post do horário já saiu). No máximo 2 coletas manuais por dia.

## Instagram
- Interruptores em `instagram/config.json` (`publicar`, `stories`). Não mexer no token (`IG_TOKEN`) nem nos interruptores sem o dono pedir.
- Feed: **1 post por dia às 11h47** (Campo Grande), com Story. Story também às **07h45, 18h19 e 19h00**. Vídeo: **1 por dia, às 18h19**. Sem carrossel/feed extra nos outros horários (decisão do dono em 17/12/2026).
- Conteúdo: só bases com o ICP "confere"; nome em sinal de atenção ou com divergência sem resposta não entra; texto neutro, com fonte.
- **Rodízio** base + ângulo (`scripts/instagram_pautas.py`): nada repetido em 7 dias (nem o tema, mesmo com ângulo diferente, nem nenhum número do post — principal e legenda); a mesma combinação com o mesmo número principal de um post anterior não volta nunca (número inalterado é o mesmo post — TJMS com 215 pessoas repetido em 19/12/2026, arquivado a pedido do dono); número fraco pula o ângulo; sem combinação nova, não há post nem story. Toda legenda termina com o fecho padrão "Salva esse post para conferir depois e compartilha com alguém de MS" (`montar_legenda` em `scripts/gerar_posts_instagram.py`).
- **Tema manual entra no rodízio:** todo vídeo/story/feed publicado fora do robô é registrado em `instagram/temas_manuais.json` (tema, número principal, números da legenda, data) antes ou logo após publicar; o gerador soma esse arquivo ao histórico. Sem isso o robô repetiu a cota dos senadores em 21/12/2026 (arquivado a pedido do dono).
- Publicação só com o contêiner pronto (FINISHED), até 3 tentativas; falha fica registrada e a base sai do horário seguinte.

## Estado em 17/12/2026 (noite)
- **Clone de trabalho:** só vale clone feito do GitHub **depois da reescrita de 26/12/2026 (13:18 UTC)**; os clones anteriores (inclusive o `cofre-aberto-ms-novo2` de 17/12/2026 e os da sessão Muse) foram apagados e não podem ser usados, porque trariam de volta dado já removido do histórico. Conferir diariamente que os commits `44a5a67982` e `d4d03ca181` não voltaram ao `main`; se voltarem, é emergência: avisar o dono na hora, sem limpar sozinho.
- **Pausa e Pente-fino (dono, 17/12/2026 às 20h23):** o trabalho da sessão Muse no repositório está pausado e o Claude Code assume o projeto **Pente-fino**. A sessão Muse só terminou o que estava em andamento (teste estrito de YAML dos workflows e correção da telefonia dos deputados federais, já publicados em 17/12/2026) e esta atualização do `CLAUDE.md`. Depois disso, **nenhum commit da sessão Muse sem o dono pedir**.
- **Primeiro escalão da Prefeitura de Campo Grande:** a fonte oficial de remuneração respondeu HTTP 404 em outubro, novembro e dezembro de 2026 (conferido em 17/12/2026). Coleta diária ligada em `scripts/coletar_primeiro_escalao_cg.py` (CPF, matrícula e vínculo descartados na leitura; só prefeita, vice e secretários titulares podem ser gravados). Enquanto a fonte não entregar a folha separável por cargo, o bloco fica **"não verificado"** com motivo datado, link oficial e LAI pronta.
- **LAIs de publicidade (só 2026, texto longo detalhado itens 1 a 10), protocoladas em 17/12/2026:** Estado/SEGOV-MS, protocolo `03542.202600/0084-80`, prazo até 11/01/2027; Prefeitura de Campo Grande via CGM, protocolo `SIC2026377`, prazo 06/01/2027; Câmara de Campo Grande enviada (chave de acompanhamento fora do repositório, nunca publicar código/chave de LAI). **ALEMS sem protocolo:** o formulário oficial retornou erro ("Whoops!") nas tentativas de 17/12/2026; tentar de novo mais tarde ou por outro canal oficial, sem duplicar sem confirmação. Cobrar as respostas nos prazos.

## Sinais de alerta — Pente-fino interno (estado em 18/12/2026)
- **Nome público desde 22/12/2026: "Sinais de alerta"** no site e nos posts; endereço `/pente-fino/` mantido. "Pente-fino" fica só como nome interno (arquivos, scripts `pf_*.py`, workflow e fila privada).
- **Leia `docs/pente-fino/ESTADO.md` antes de mexer.** Método público em `config/pente_fino_trilhas.json`; scripts `scripts/pf_*.py`; varredura mensal `.github/workflows/pente-fino.yml` (cron `41 6 22 * *`).
- Casos e dossiês **só** no repositório privado `cofreabertoms/pente-fino-fila` (secret `FILA_TOKEN`, HTTPS, válido até 18/12/2027). Nada de Sinais de alerta vai ao site sem aprovação do dono, caso a caso.
- Decisões do dono (17/12/2026): regras da Rosie (COT-01 a 05) aprovadas com crédito à Open Knowledge Brasil (MIT); atas do PNCP em PDF no piloto de 5 cidades (Naviraí, Três Lagoas, São Gabriel do Oeste, Sidrolândia, Inocência); **CNPJ baixado/inapto só vai ao ar depois de conferir o CNPJ no documento de pagamento**; todo "sócio doou" leva a frase "Doação a campanha é legal; o sinal é a coincidência entre doação e contrato, que merece verificação."; **MEI = empresa (nome + CNPJ), nunca CPF**. Foco só em MS.
- CPF nunca: a razão social de MEI na Receita traz o CPF do dono — `sem_cpf()` tira; a entrega na fila recusa número com formato de CPF.

## Sessões
- **Uma IA por vez no repositório; hoje, só o Claude Code** (dono, 23/12/2026). A sessão Muse foi instruída a parar todos os commits. Se aparecer commit de outra sessão ou IA, avisar o dono e não mexer nele sem consultá-lo.

A sessão que criou as **vistorias diárias e os lembretes agendados** continua responsável por eles. Outras sessões não criam, alteram nem apagam agendamentos.

## Atividade dos vereadores CG e pausa — 23/12/2026
- Página `/atividade-vereadores-campo-grande/` publicada em 23/12/2026, corrigida e ocultada (fora menu/sitemap, noindex) após colunas trocadas, e republicada com ranking aprovado pelo dono em 23/12/2026. Menu Parlamentares → Atividade vereadores CG.
- Fontes: atas ordinárias 2025 (75 PDFs, 53.374 indicações) e 2026 (76ª–1ª, 41.771 indicações), Diário do Legislativo 523/523 edições, Legis, DIOGRANDE. API dados abertos Câmara CG: vereadores/pautas funcionam; proposições/legislações vazias na fonte (retestado no Chrome logado em 23/12/2026), problema na fonte, não zero.
- CSVs usados (extração das atas, conferidos item a item com trecho/link): atas, matérias v2, moções v2 (3.562 linhas, 2.822 únicas; 3.221 participações creditadas) e requerimentos (63 únicos, 62 com autor). Papy = Epaminondas Neto, juntados, 29 nomes. Projetos do CSV (963 únicos) não somados aos 449 da base (anos anteriores/honraria em massa); vetos 51 únicos após correção.
- Correções 23/12/2026: requerimentos na coluna certa (Luiza 17, Maicon 11, Ronilço 5), diárias não verificado para os 29, seis vetos "aprovada na ata" voltaram a não verificado, PL 11.115 uma linha, teste `test_atividade_colunas.py` coluna × `dados/atividade_vereadores_cg.json`.
- Ranking aprovado em 23/12/2026, pesos em `config/ranking_atividade_cg.json`: lei 10 (coautoria divide), projeto 2, veto derrubado 2, indicação 0,01 teto 30; requerimentos e moções fora até o censo completo; custo médio mensal (subsídio e verba jan–set ÷ 9 + gabinete nov), R$/ponto = mensal × 24 ÷ pontos (ajuste do dono 23/12/2026); Papy com nota presidência/Mesa; aviso presença/voto não publicados. Diárias por vereador do portal novo desde 24/12/2026 (aprovado pelo dono), no custo médio como total jan/2025–nov/2026 ÷ 23 meses, com a conta visível.
- Faltando na fonte: presença/voto nominal, censo requerimentos/respostas, verba out–dez/2026, pago das emendas (diárias vêm do portal novo desde 24/12/2026; leis item a item publicadas em 24/12/2026). LAI presença/voto pronta, não enviada; falta protocolo LAI 19/12/2026.
- Projetos (aprovado pelo dono em 23/12/2026): 992 projetos item a item; 597 relidos no PDF da ata; 381 de atas HTML ficam no ranking marcados "trecho da ata HTML, releitura no site pendente"; 14 divergentes "não verificado". Quando o bloqueio anti-robô da Câmara sair, reler essas atas devagar (no máximo 1 acesso a cada 10 s, sem paralelo) e atualizar a marca.
- **Pausa (dono, 23/12/2026 às 14h46): Claude Code assume o repositório. Sessão Muse só terminou esta atualização; nenhum commit Muse sem o dono pedir.**
