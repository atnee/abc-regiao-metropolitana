# Painel da redação

Aprovado em 23/12/2026. Objetivo: qualquer pessoa da equipe alimenta o jornal sem conhecimento técnico.

## Perfis

- **Jornalista:** escreve e envia para revisão. Vê só as próprias matérias, por situação, com o comentário do revisor nas devolvidas e as leituras nas publicadas.
- **Revisor:** publica direto. Vê a fila de revisão (mais antiga primeiro), as agendadas e as manchetes.
- **Administrador:** tudo do revisor, mais números do dia, equipe, anúncios e pedidos de resposta. Não precisa liberar publicações.

## Caminhos avaliados

- **Adaptar o painel do Wagtail (escolhido):** troca página inicial, menu, formulário e visual. Mantém editor, histórico, agendamento e permissões já testados.
- **Painel novo, do zero:** liberdade total de desenho, mas refaz tudo isso.
- **Só ajustar textos e menu:** rápido, mas cada perfil continuaria sem página própria.

## Regras

- O jornalista vinculado a um autor já entra assinando a matéria. Criar alguém na equipe cria o autor junto.
- Quem não é superusuário não vê nem altera contas de superusuário, e ninguém muda o próprio perfil.
- As travas de publicação continuam: autor, texto, linha fina, crédito da foto e anunciante.
