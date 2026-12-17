# Cofre Aberto MS — regras permanentes

Site de transparência pública de MS (cofreabertoms.com.br). Responda sempre em **português**.

## Commits
- **Nenhum commit/push com coleta rodando.** Faça o push com `bash scripts/push_seguro.sh` (recusa se "Atualizar dados diariamente" estiver rodando ou na fila).
- **Disparo de coleta só depois de push confirmado** (regra do dono de 17/12/2026): use `bash scripts/push_seguro.sh --disparar-coleta`; nunca encadeie o disparo depois do push com `;` ou `| tail` (o pipe esconde a falha). Se o push falhar, a coleta não é disparada.
- **Um commit por item** pedido. Autor: `git -c user.name="Cofre Aberto (Claude)" -c user.email="noreply@anthropic.com" commit`.
- Nunca reescrever o histórico do Git. Arquivos `.jsonl` de histórico só recebem acréscimo.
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
- Junte tudo no relatório das 18h, com **no máximo 3 decisões**. Sem decisão pendente, escreva "nada para decidir".

## Comunicação
- Não perguntar coisa por coisa. Juntar tudo num **relatório por dia**, curto: o que foi feito, o que está no ar e uma **lista numerada só com o que precisa da decisão do dono**.
- Ramos temporários: listar no relatório quais podem ser apagados.
- O relatório do dia sai às **18h (horário de Campo Grande)**, mesmo que nada precise de decisão. Fora desse horário, só chamar o dono se algo estiver **quebrado no ar** (site fora, coleta parada, dado errado publicado).

## ICP (índice de confiabilidade) — regras de conferência
- Conferido é só o que foi comparado **um a um** com a fonte oficial; total que bate é indicador à parte.
- **Trava de 2 h:** a conferência só vale se rodar na mesma execução da coleta, até 2 h depois do início.
- **Janela de 30 dias com hash:** registro conferido vale 30 dias enquanto não mudar.
- **Sem tolerância** de "mudou na fonte": diferença é divergência.
- Campo que a fonte não informa (ou parte que ela não separa) fica **"não verificado"** com o motivo; nunca completar com o número do próprio site.
- **Divergência sempre visível** no site e no ICP; nunca esconder.
- Pesos e fórmula do ICP não mudam para subir a nota.
- Toda mudança de regra vai para a **seção 3.0 do `ICP_DOCUMENTACAO.md`** (linguagem simples: O que mudou / Por quê / Para quem lê o site), com os nomes de arquivos e testes em "**Detalhe técnico:**" no fim da linha (não vai para a página de Metodologia).

## Dados pessoais e segurança
- **Nunca CPF** em página, planilha, log ou commit (no máximo o formato mascarado do Portal da Transparência).
- O repositório é **público**: artefatos do Actions são baixáveis por qualquer pessoa logada. Arquivo sensível só vai como artefato **cifrado** (`scripts/cifrar_artefato.sh`, senha no secret `ARTEFATO_CHAVE`).
- Nunca ler, imprimir ou pedir tokens e senhas; segredos só nos Secrets do GitHub ou da Cloudflare.
- Linguagem da auditoria: "sinal de atenção", nunca "fraude".

## Correções de valor publicado
Quando um valor já publicado muda por correção, a página mostra uma **nota de correção datada por 90 dias** (de quanto para quanto e por quê). Registre também no "Registro de correções" da Metodologia.

## Coleta e disparos
- Coleta principal disparada de fora do GitHub pelo **Cloudflare Worker `cofre-disparo-coleta`** (`infra/cloudflare-worker/disparo-coleta.js`): `37 4 * * *` → coleta (00h37 de Campo Grande); `47 15 * * *` → Instagram 11h47 (o post das 19h00 foi cancelado em 06/12/2026).
- Os agendamentos do GitHub são **reserva**: encerram sozinhos se já houve coleta com sucesso no dia de Campo Grande (ou se o post do horário já saiu). No máximo 2 coletas manuais por dia.

## Instagram
- Interruptores em `instagram/config.json` (`publicar`, `stories`). Não mexer no token (`IG_TOKEN`) nem nos interruptores sem o dono pedir.
- Feed: **1 post por dia às 11h47** (Campo Grande), com Story. Story também às **07h45, 18h19 e 19h00**. Vídeo: **1 por dia, às 18h19**. Sem carrossel/feed extra nos outros horários (decisão do dono em 17/12/2026).
- Conteúdo: só bases com o ICP "confere"; nome em sinal de atenção ou com divergência sem resposta não entra; texto neutro, com fonte.
- **Rodízio** base + ângulo (`scripts/instagram_pautas.py`): nada repetido em 7 dias (nem a combinação, nem o número principal, também os números das legendas); número fraco pula o ângulo; sem combinação nova, não há post nem story.
- Publicação só com o contêiner pronto (FINISHED), até 3 tentativas; falha fica registrada e a base sai do horário seguinte.

## Sessões
A sessão que criou as **vistorias diárias e os lembretes agendados** continua responsável por eles. Outras sessões não criam, alteram nem apagam agendamentos.
