# ABC

O projeto nasceu com o nome O Paraense.

Sistema por trás do portal de notícias ABC: banco de dados, painel da redação, capa, busca e API. Feito em Python com Wagtail 7.4 e Django 5.2. A home é curta, e cada editoria tem a própria página inicial. Logo, fontes e cores vêm do jornal impresso.

**[Ver a prévia navegável](https://atnee.github.io/abc-regiao-metropolitana/)**: capa, editorias, matérias e busca, com notícias fictícias. O painel da redação só funciona rodando o sistema, como abaixo.

## Ver funcionando

É preciso ter Python 3.10 ou mais novo. No Windows, dê dois cliques em `iniciar.bat`. No Mac ou Linux, rode `python3 iniciar.py`. Na primeira vez ele instala tudo e cria conteúdo fictício, o que leva alguns minutos; depois abre em segundos.

O site fica em <http://localhost:8000> e o painel em <http://localhost:8000/painel/>. Os acessos abaixo só existem na demonstração, e a senha de todos é `demo-abc-2026`.

| Usuário | O que faz |
| --- | --- |
| `jornalista` | Escreve, envia fotos e manda para revisão |
| `revisor` | Revisa, agenda, publica e monta a capa |
| `admin` | Tudo do revisor, mais números do dia, equipe, anúncios e pedidos de resposta |

Para recomeçar do zero, apague `db.sqlite3` e a pasta `media`. Faça isso também ao baixar uma versão nova, para a demonstração ser recriada.

## Roteiro de demonstração

1. Entre como `jornalista`. A página inicial mostra as matérias dessa pessoa, com o recado do revisor nas devolvidas. Clique em "Escrever matéria" e escolha a editoria. Tente enviar sem linha fina: o sistema recusa.
2. Complete a matéria e clique em "Enviar para revisão".
3. Em outra janela anônima, entre como `revisor`. A matéria aparece em "Esperando revisão". Leia, devolva com um comentário ou aprove: aprovada, ela vai ao ar na hora.
4. Ainda como `revisor`, em "Manchetes", clique em "Trocar" ao lado de "Página inicial", escolha outra matéria e publique. O mesmo vale para cada editoria.
5. Entre como `admin` para ver os números do dia e, em "Equipe", criar uma pessoa, trocar o perfil dela ou desativá-la.
6. Abra a matéria da Loja de Exemplo para ver o selo de conteúdo pago, que ninguém consegue retirar pelo texto.

## Regras que o sistema garante

Nenhuma matéria vai ao ar sem linha fina, texto e autor. Foto sem crédito não entra no acervo. Conteúdo pago exige o nome do anunciante e leva selo automático; textos em colunas levam o selo Opinião. Devolver uma matéria exige um comentário com o motivo. O jornalista não publica, não marca conteúdo pago e não vê pedidos de resposta. Se o revisor deixar espaços vazios na capa, entram as notícias mais recentes, sem repetir. Quando o endereço de uma matéria muda, o link antigo redireciona.

## Edições regionais

O site principal é o ABC Região Metropolitana. Carajás é uma área dentro dele, em `/carajas/`, com logo próprio e submenu por editoria. Ela se monta sozinha: toda matéria ligada a um dos 12 municípios da região de Carajás aparece lá, sem publicar duas vezes. O revisor só escolhe a manchete. Para abrir outra edição, crie uma página do tipo "edição regional" dentro da home, escolha a região e coloque os logos em `redacao/static/redacao/marca/`, com os nomes `abc-<endereço>.svg` e `abc-<endereço>-negativo.svg`. Mantenha o mesmo quadro e a mesma altura de letra dos logos atuais, para o cabeçalho não pular ao trocar de região.

## Visual

Tudo fica em `redacao/static/redacao/site.css` e em `redacao/templates/redacao/`. O logo saiu em vetor do PDF do jornal, nas versões colorida e negativa. O nome fica em `NOME_DO_JORNAL`, em `config/settings.py`; os arquivos do logo, em `redacao/static/redacao/marca/`. As fontes são as mesmas do impresso: Rubik nos títulos, Aleo no texto e Oswald nas faixas; as três têm licença aberta e acompanham o projeto. O menu traz as seis editorias da capa impressa, e Social fica dentro de Cultura. A cor de cada editoria se escolhe no painel, ao editar a editoria. Na matéria, "Trecho colorido" pinta parte do título, e o bloco "Olho" cria a caixa colorida de destaque.

As fotos da prévia são de O Liberal, usadas com licença e apenas como ilustração. Elas não fazem parte do código e não podem ser reutilizadas. Quem roda o sistema por aqui vê ilustrações próprias do projeto, que ficam em `redacao/dados/ilustracoes/`.

## API

Somente leitura, em `/api/v1/`: `capa/`, `materias/`, `materias/<id>/`, `editorias/`, `edicoes/`, `lugares/`, `autores/`, `mais-lidas/` e `anuncios/`. A lista de matérias aceita `editoria`, `lugar`, `autor`, `assunto`, `busca` e `pagina`. As regiões usam o prefixo `regiao-`, como em `?lugar=regiao-marajo`, e incluem todos os seus municípios. Há também `/rss/`, `/rss/<editoria>/`, `/sitemap.xml`, `/sitemap-noticias.xml` e `/robots.txt`.

A contagem de mais lidas acontece quando a página da matéria é aberta neste site. Se o design futuro for um site separado, que só consome a API, será preciso criar um registro de leitura para ele.

## Desenvolvimento

```
pip install -r requirements-dev.txt
pytest
```

As regras de capa, filtros e leitura ficam em `redacao/consultas.py`; as páginas de cada perfil no painel, em `redacao/painel.py`; o cadastro da equipe, em `redacao/equipe.py`; perfis, editorias e fluxo de revisão, em `redacao/preparo.py`; os cadastros, em `redacao/models/`.

## Atualizar a prévia

Com a demonstração aberta em outra janela, rode `python ferramentas/gerar_previa.py`. As páginas saem na pasta `docs/`, que o GitHub Pages publica.

## Segurança

A conta de superusuário se cria só no servidor, com `createsuperuser`, e nenhum Administrador consegue ver ou alterar essa conta. O perfil Administrador cuida das demais. Cinco senhas erradas bloqueiam o acesso por uma hora, a senha precisa de 12 caracteres e a sessão dura 12 horas.

Fora da demonstração, o painel exige também um código do celular. No primeiro login a pessoa aponta um aplicativo autenticador para a imagem e guarda oito códigos de reserva. Se perder tudo, o responsável técnico roda `python manage.py redefinir_verificacao <usuário>`. Para mostrar essa tela na demonstração, defina `DJANGO_DUAS_ETAPAS=1` antes de rodar `iniciar.py`.

Toda foto enviada perde os dados ocultos do arquivo, como local, data e aparelho, para proteger fontes e fotógrafos. Autores sem publicação e assuntos que só existem em rascunhos não aparecem no site nem na API.

## Organização dos dados

Assuntos repetidos por acento ou maiúscula são unificados ao salvar, e o revisor corrige os nomes no menu Assuntos. Os lugares têm só dois níveis, região e município, sem repetição. Quando muda o endereço de uma matéria, de um autor ou de um lugar, o antigo redireciona. As leituras são contadas por hora durante 30 dias e depois viram um total por dia, sem guardar nada sobre o leitor.

## Cópias de segurança

`python manage.py copiar` guarda o banco e as fotos na pasta definida em `PASTA_COPIAS`, confere se o arquivo abre e mantém as 30 cópias mais recentes do banco. As fotos se acumulam em uma pasta só, e nenhuma é apagada dali. Aponte a pasta para outro disco ou para a nuvem: cópia no mesmo servidor se perde junto com ele. Com PostgreSQL, instale também os programas `pg_dump` e `pg_restore`.

Para voltar a uma cópia, pare o site e rode `python manage.py restaurar <arquivo> --confirmo`. O estado atual é copiado antes. Teste a restauração de tempos em tempos.

## Antes de publicar na internet

Falta contratar a hospedagem. Quando houver uma:

1. Defina as variáveis abaixo. Sem `DJANGO_SECRET_KEY`, o sistema não liga fora da demonstração.
2. Configure o servidor web para entregar `/static/`, depois de rodar `python manage.py collectstatic`, e `/media/`.
3. Rode `python manage.py migrate`, `preparar` e `createsuperuser`.
4. Deixe `python manage.py agendador` sempre ligado. Ele publica as matérias agendadas e, às 3h, faz a cópia e a limpeza do dia.
5. Rode `python manage.py check --deploy`. Ele acusa, entre outras coisas, contas com a senha pública da demonstração.

| Variável | Para que serve |
| --- | --- |
| `DJANGO_SECRET_KEY` | Chave secreta, longa e aleatória |
| `DATABASE_URL` | Endereço do PostgreSQL |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL` | Domínio do site |
| `DJANGO_PROXIES` | Quantos proxies ficam na frente (padrão 1; use 0 se não houver) |
| `PASTA_COPIAS`, `COPIAS_GUARDADAS` | Onde e quantas cópias guardar |
| `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_REMETENTE` | Envio de avisos e troca de senha |

Nunca use `DJANGO_DEBUG=1` nem o comando `demonstracao` em um site público.

A lista de municípios vem do cadastro do IBGE, agrupada pelas 12 regiões de integração do Estado.
