"""Conteúdo fictício para demonstrar o sistema. Só roda com DJANGO_DEBUG=1."""
from datetime import timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.images import ImageFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageDraw

from redacao.models import (
    Anuncio, Autor, AutoriaMateria, ChamadaCapa, Coluna, Edicao, Editoria, Errata, Foto, LeituraHora, Lugar,
    Materia, PedidoResposta,
)
from redacao.preparo import ADMINISTRADOR, JORNALISTA, REVISOR, preparar

SENHA = "demo-abc-2026"
USUARIOS = [("jornalista", "Ana", "Exemplo", JORNALISTA), ("revisor", "João", "Modelo", REVISOR),
            ("admin", "Carla", "Fictícia", ADMINISTRADOR)]

# título, trecho colorido, linha fina, editoria, chapéu, lugares, assuntos, ilustração
MATERIAS = [
    ("Brigada de exemplo controla fogo em mata no interior", "", "Equipe fictícia trabalhou por dois dias em área de vegetação seca; texto criado para esta demonstração", "cidade", "Meio ambiente", ["itaituba"], ["queimadas"], "brigada"),
    ("Movimento cresce em terminal na véspera do feriado", "", "Passageiros imaginários enfrentaram filas curtas durante a manhã", "cidade", "Transporte", ["belem"], ["transporte"], "terminal"),
    ("Posto fictício amplia horário de atendimento", "", "Moradores de exemplo poderão resolver documentos até as 20h", "cidade", "Serviço", ["ananindeua"], ["serviços"], "atendimento"),
    ("Travessia de exemplo para o Marajó ganha novo horário", "", "Matéria ligada a dois lugares ao mesmo tempo", "cidade", "Transporte", ["belem", "soure"], ["transporte"], ""),
    ("Ocorrência fictícia mostra como fica o assunto polícia", "", "O tema entra em Cidade, sem dominar a capa", "cidade", "Segurança", ["maraba"], ["polícia"], ""),
    ("Câmara imaginária aprova biblioteca aberta aos domingos", "", "Proposta inventada passou com folga e serve para mostrar a editoria de Política", "politica", "Legislativo", ["belem"], ["câmara"], "biblioteca"),
    ("Conselho fictício escolhe nova diretoria", "", "Mandato imaginário dura dois anos", "politica", "Eleição", ["santarem"], ["eleição"], ""),
    ("Prefeitura de exemplo abre consulta sobre praças", "", "Moradores fictícios poderiam opinar por 30 dias", "politica", "Participação", ["castanhal"], ["cidades"], "praca"),
    ("Frete mais caro chega ao preço das compras", "", "Transportadoras de exemplo calculam o impacto do combustível na entrega", "economia", "Combustíveis", ["barcarena"], ["preços"], "frete"),
    ("Bebidas ficam mais caras no fim do ano", "", "Levantamento fictício compara cinco mercados da cidade", "economia", "Consumo", ["belem"], ["preços"], "bebidas"),
    ("Indústria imaginária de alimentos abre novas vagas", "", "Seleção de exemplo não aceita inscrições reais", "economia", "Emprego", ["castanhal"], ["emprego"], "frango"),
    ("Cooperativa fictícia de açaí testa nova embalagem", "", "Produto inventado seria vendido em três cidades", "economia", "Negócios", ["cameta"], ["açaí"], ""),
    ("Países imaginários retomam acordo de comércio", "", "Encontro inventado ilustra a editoria Internacional", "internacional", "Diplomacia", [], ["comércio"], "globo"),
    ("Observatório de exemplo registra chuva de meteoros", "", "Imagens inventadas seriam divulgadas na sexta-feira", "internacional", "Ciência", [], ["ciência"], "meteoros"),
    ("Cidade fictícia proíbe carros no centro por um mês", "", "Teste de exemplo mede ruído e qualidade do ar", "internacional", "Mobilidade", [], ["mobilidade"], ""),
    ("Torcida de exemplo faz a festa na volta ao estádio", "faz a festa", "Partida fictícia reuniu famílias desde o começo da tarde", "esporte", "Futebol", ["belem"], ["futebol"], "torcida"),
    ("Torneio imaginário de canoagem tem recorde de inscritos", "recorde de inscritos", "Disputa inventada teria 80 atletas", "esporte", "Canoagem", ["barcarena"], ["canoagem"], "canoa"),
    ("Corrida fictícia muda de percurso", "muda de percurso", "Largada de exemplo passa para as 6h", "esporte", "Atletismo", ["ananindeua"], ["corrida"], ""),
    ("Balé de exemplo lota o teatro na noite de estreia", "lota o teatro", "Temporada fictícia teria seis apresentações", "cultura", "Dança", ["belem"], ["dança"], "bale"),
    ("Mostra imaginária de carimbó ocupa praça em Marapanim", "ocupa praça", "Programação inventada tem oficinas e rodas abertas", "cultura", "Música", ["marapanim"], ["carimbó"], "tambor"),
    ("Cineclube fictício exibe curtas em Bragança", "exibe curtas", "Sessões de exemplo seriam gratuitas", "cultura", "Cinema", ["braganca"], ["cinema"], "cinema"),
    ("Leitores recebem brindes de promoção fictícia", "", "Entrega de exemplo mostra a página Social", "social", "Promoção", ["belem"], ["leitores"], "brindes"),
    ("Associação imaginária comemora vinte anos", "", "Festa inventada reuniria antigos moradores", "social", "Aniversário", ["breves"], ["comunidade"], "bolo"),
    ("Feira livre de exemplo muda de endereço", "", "Bancas fictícias voltam a funcionar no sábado", "cidade", "Comércio", ["maraba"], ["comércio"], ""),
    ("Obra imaginária muda o trânsito em três avenidas", "", "Desvio de exemplo vale por quinze dias", "cidade", "Trânsito", ["belem"], ["trânsito"], ""),
    ("Audiência fictícia discute transporte escolar", "", "Reunião de exemplo é aberta a pais e professores", "politica", "Educação", ["breves"], ["educação"], ""),
    ("Projeto imaginário cria cadastro de artesãos", "", "Texto inventado segue para votação", "politica", "Legislativo", ["belem"], ["cultura"], ""),
    ("Comissão de exemplo ouve moradores sobre iluminação", "", "Relatório fictício sai em fevereiro", "politica", "Participação", ["ananindeua"], ["cidades"], ""),
    ("Feira fictícia de negócios abre inscrições", "", "Evento de exemplo não recebe inscrições reais", "economia", "Eventos", ["santarem"], ["negócios"], ""),
    ("Ilha imaginária testa barcos elétricos", "", "Projeto inventado atende duas comunidades", "internacional", "Energia", [], ["energia"], ""),
    ("Museu de exemplo devolve peças a país vizinho", "", "Acervo fictício tem quarenta objetos", "internacional", "Cultura", [], ["museus"], ""),
    ("Universidade fictícia abre curso gratuito de idiomas", "", "Aulas de exemplo seriam pela internet", "internacional", "Educação", [], ["educação"], ""),
    ("Equipe imaginária de vôlei vence de virada", "de virada", "Jogo fictício teve cinco sets", "esporte", "Vôlei", ["castanhal"], ["vôlei"], ""),
    ("Escolinha de exemplo abre vagas para meninas", "abre vagas", "Treinos fictícios seriam às terças", "esporte", "Base", ["maraba"], ["futebol"], ""),
    ("Festival fictício anuncia atrações do verão", "atrações do verão", "Lista de exemplo tem doze nomes inventados", "cultura", "Festival", ["salinopolis"], ["música"], ""),
    ("Livro imaginário reúne lendas dos rios", "lendas dos rios", "Obra de exemplo tem vinte histórias", "cultura", "Literatura", ["belem"], ["livros"], ""),
    ("Campanha de exemplo arrecada brinquedos", "", "Pontos fictícios de coleta funcionam até sexta", "social", "Solidariedade", ["ananindeua"], ["comunidade"], ""),
    ("Coral imaginário canta em praça no domingo", "", "Apresentação inventada começa às 18h", "social", "Encontro", ["braganca"], ["música"], ""),
    ("Trem de exemplo ganha nova parada em Parauapebas", "", "Estação fictícia atenderia três bairros", "cidade", "Ferrovia", ["parauapebas"], ["transporte"], "trem"),
    ("Ponte imaginária em Marabá recebe nova iluminação", "", "Obra de exemplo termina antes do verão", "cidade", "Infraestrutura", ["maraba"], ["obras"], "ponte"),
    ("Câmara fictícia de Canaã dos Carajás aprova feira noturna", "", "Texto inventado prevê uma edição por mês", "politica", "Legislativo", ["canaa-dos-carajas"], ["câmara"], ""),
    ("Produtores de exemplo preparam a safra da castanha", "", "Cooperativa fictícia reúne quarenta famílias", "economia", "Extrativismo", ["sao-joao-do-araguaia", "maraba"], ["castanha"], "castanheira"),
    ("Quadrilha imaginária de Curionópolis ensaia para o festival", "ensaia para o festival", "Grupo de exemplo tem sessenta brincantes", "cultura", "Dança", ["curionopolis"], ["dança"], ""),
    ("Time fictício de Parauapebas treina em novo campo", "treina em novo campo", "Gramado de exemplo foi entregue na semana passada", "esporte", "Futebol", ["parauapebas"], ["futebol"], ""),
]
# Se esta pasta existir, a demonstração usa as fotos dela no lugar das ilustrações.
FOTOS = Path(settings.BASE_DIR) / "fotos_demo"
# Ponto que o corte deve preservar: centro x, centro y, largura, altura.
FOCOS = {"brigada": (930, 400, 420, 700), "bale": (240, 200, 300, 300)}
ILUSTRACOES = Path(__file__).resolve().parents[2] / "dados" / "ilustracoes"


def _imagem(titulo, cor, tamanho=(1600, 900)):
    """Desenha um fundo simples com faixas, para não usar foto de ninguém."""
    img = Image.new("RGB", tamanho, cor)
    d = ImageDraw.Draw(img, "RGBA")
    largura, altura = tamanho
    for i in range(6):
        y = altura * (0.45 + i * 0.1)
        d.polygon([(0, y), (largura, y - altura * 0.16 + i * 22), (largura, altura), (0, altura)],
                  fill=(255, 255, 255, 18))
    d.ellipse((largura * 0.68, altura * 0.12, largura * 0.82, altura * 0.12 + largura * 0.14),
              fill=(255, 255, 255, 70))
    arquivo = BytesIO()
    img.save(arquivo, "JPEG", quality=85)
    arquivo.seek(0)
    return Foto.objects.create(
        title=titulo, file=ImageFile(arquivo, name=f"{slugify(titulo)[:40]}.jpg"),
        credito="Ilustração de demonstração", description=f"Ilustração abstrata: {titulo}",
    )


def _foto(titulo, nome):
    caminho = FOTOS / f"{nome}.jpg"
    if not caminho.exists():
        return _ilustracao(titulo, nome)
    campos = ("focal_point_x", "focal_point_y", "focal_point_width", "focal_point_height")
    with caminho.open("rb") as arquivo:
        return Foto.objects.create(
            title=titulo, file=ImageFile(arquivo, name=caminho.name), credito="O Liberal",
            legenda="Imagem ilustrativa, sem relação com a notícia fictícia.",
            description="Foto ilustrativa", **dict(zip(campos, FOCOS.get(nome, ()))),
        )


def _ilustracao(titulo, nome):
    with (ILUSTRACOES / f"{nome}.jpg").open("rb") as arquivo:
        return Foto.objects.create(
            title=titulo, file=ImageFile(arquivo, name=f"{nome}.jpg"),
            credito=f"Ilustração/{settings.NOME_DO_JORNAL}", description=f"Ilustração: {titulo}",
        )


class Command(BaseCommand):
    help = "Cria usuários, matérias e anúncios fictícios."

    def handle(self, *args, **opcoes):
        if not settings.DEBUG:
            raise CommandError("A demonstração usa senhas conhecidas e só roda com DJANGO_DEBUG=1.")
        if Materia.objects.exists():
            self.stdout.write("Já existem matérias; nada foi alterado.")
            return
        with transaction.atomic():
            self._criar()
        self.stdout.write(self.style.SUCCESS("Demonstração criada."))

    def _criar(self):
        capa = preparar()
        for login, nome, sobrenome, grupo in USUARIOS:
            u, novo = get_user_model().objects.get_or_create(
                username=login, defaults={
                    "first_name": nome, "last_name": sobrenome, "email": f"{login}@exemplo.invalid",
                }
            )
            if novo:
                u.set_password(SENHA)
                u.save()
            u.groups.add(Group.objects.get(name=grupo))
        contas = {u.username: u for u in get_user_model().objects.all()}
        reporter, revisor = contas["jornalista"], contas["revisor"]
        autores = [
            Autor.objects.create(nome=n, slug=slugify(n), cargo=c, biografia="Pessoa fictícia da demonstração.",
                                 usuario=u)
            for n, c, u in (("Ana Exemplo", "Repórter", reporter), ("João Modelo", "Repórter", revisor),
                            ("Rita Amostra", "Colunista", None))
        ]
        agora = timezone.now()

        def publicar(pai, titulo, linha, chapeu, i, lugares=(), assuntos=(), foto="", **extra):
            m = Materia(
                title=titulo, slug=slugify(titulo)[:80], linha_fina=linha, chapeu=chapeu, live=False,
                owner=revisor if i % 2 else reporter, foto=_foto(titulo, foto) if foto else None,
                corpo=[
                    ("texto", "<p>Este texto é fictício e existe apenas para demonstrar o sistema do ABC. Nenhum fato, pessoa ou órgão citado é real.</p><p>Na versão final, a equipe escreve aqui pelo painel, com intertítulos, links, listas, fotos e citações.</p>"),
                    ("olho", "Uma frase forte, na cor da editoria, puxa o leitor para dentro do texto."),
                    ("texto", "<p>O olho, o intertítulo, a foto e a citação são peças que o repórter encaixa entre os parágrafos, na ordem que quiser.</p>"),
                    ("subtitulo", "Como a matéria é montada"),
                    ("texto", "<p>O repórter preenche título, linha fina, autor, foto e lugares. O revisor corrige e publica na hora ou agenda.</p>"),
                    ("citacao", {"frase": "Esta é uma citação de exemplo.", "autor": "Personagem fictício"}),
                ], **extra,
            )
            m.autorias = [AutoriaMateria(autor=autores[2] if isinstance(pai, Coluna) else autores[i % 2])]
            pai.add_child(instance=m)
            m.lugares.set(Lugar.objects.filter(slug__in=lugares))
            m.assuntos.add(*assuntos)
            m.save()
            m.save_revision(user=reporter).publish()
            quando = agora - timedelta(minutes=18 * i + 12)
            Materia.objects.filter(pk=m.pk).update(first_published_at=quando, last_published_at=quando)
            return Materia.objects.get(pk=m.pk)

        # Intercala as editorias, para as últimas notícias terem assuntos variados.
        vez = {}
        ordem = []
        for linha in MATERIAS:
            vez[linha[3]] = vez.get(linha[3], 0) + 1
            ordem.append((vez[linha[3]], linha))
        ordem.sort(key=lambda par: par[0])
        criadas = [
            publicar(Editoria.objects.get(slug=ed), t, l, ch, i, lug, ass, foto, trecho_colorido=cor)
            for i, (t, cor, l, ed, ch, lug, ass, foto) in enumerate(linha for _, linha in ordem)
        ]
        coluna = capa.add_child(instance=Coluna(
            title="Coluna da Rita", slug="coluna-da-rita", colunista=autores[2],
            descricao="Opinião fictícia, sempre com selo",
        ))
        publicar(coluna, "Por que toda cidade precisa de sombra", "Artigo de exemplo com o selo Opinião", "", 3)
        publicar(Editoria.objects.get(slug="economia"), "Loja de exemplo mostra como fica um conteúdo pago",
                 "O selo com o nome do anunciante aparece sozinho", "", 30, patrocinado=True,
                 anunciante="Loja de Exemplo")

        por_foto = {linha[7]: m for (_, linha), m in zip(ordem, criadas) if linha[7]}
        corrigida = next(m for m in criadas if "Marajó" in m.title)
        corrigida.erratas.add(Errata(
            estava_errado="A primeira versão dizia que a travessia sairia às 7h.",
            correcao="O horário de exemplo correto é 8h.",
        ))
        corrigida.save_revision(user=reporter).publish()

        carajas = Edicao.objects.get(slug="carajas")
        carajas.manchete = por_foto["trem"]
        carajas.save_revision().publish()
        capa.manchete = por_foto["brigada"]
        capa.chamadas = [ChamadaCapa(materia=por_foto[n]) for n in ("torcida", "biblioteca", "frete")]
        capa.save_revision().publish()

        for i, m in enumerate(sorted(criadas, key=lambda m: m.title[::-1])):
            LeituraHora.objects.create(
                materia=m, hora=agora.replace(minute=0, second=0, microsecond=0), total=300 - 5 * i
            )
        Anuncio.objects.create(
            anunciante="Loja de Exemplo", espaco=Anuncio.Espaco.LATERAL, link="https://example.com",
            imagem=_imagem("Anúncio de exemplo", "#444444", (800, 600)), fim=agora + timedelta(days=365),
        )

        # Uma matéria em cada situação, para as páginas do painel não abrirem vazias.
        def comecar(titulo, linha, secao):
            m = Materia(
                title=titulo, slug=slugify(titulo), linha_fina=linha, live=False, owner=reporter,
                corpo=[("texto", "<p>Texto fictício escrito para a demonstração.</p>")],
            )
            m.autorias = [AutoriaMateria(autor=autores[0])]
            Editoria.objects.get(slug=secao).add_child(instance=m)
            m.save_revision(user=reporter)
            return m

        comecar("Rascunho de exemplo sobre a feira do bairro", "Ainda falta ouvir os feirantes", "cidade")
        pendente = comecar(
            "Matéria de exemplo aguardando revisão", "Entre como revisor para aprovar ou devolver", "cultura"
        )
        pendente.get_workflow().start(pendente, reporter)
        devolvida = comecar("Matéria de exemplo devolvida pelo revisor", "Veja o comentário e corrija", "economia")
        estado = devolvida.get_workflow().start(devolvida, reporter)
        estado.current_task_state.reject(
            user=revisor, comment="Falta a fonte do preço no segundo parágrafo."
        )
        agendada = comecar("Matéria de exemplo agendada para amanhã", "Sai sozinha no horário marcado", "esporte")
        agendada.go_live_at = (timezone.localtime() + timedelta(days=1)).replace(
            hour=6, minute=0, second=0, microsecond=0
        )
        agendada.save_revision(user=revisor).publish(user=revisor)
        PedidoResposta.objects.create(
            solicitante="Associação de exemplo", contato="contato@exemplo.invalid",
            materia=criadas[0], pedido="Pedido fictício: solicita espaço para apresentar sua versão.",
            recebido_em=agora - timedelta(days=1),
        )
