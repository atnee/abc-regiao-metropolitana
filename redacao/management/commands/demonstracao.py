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
    Anuncio, Autor, AutoriaMateria, ChamadaCapa, Coluna, Editoria, Errata, Foto, LeituraHora, Lugar, Materia,
)
from redacao.preparo import ADMINISTRADOR, EDITOR, REPORTER, preparar

SENHA = "demo-paraense-2026"
USUARIOS = [("reporter", "Repórter", REPORTER), ("editor", "Editor", EDITOR),
            ("admin", "Administrador", ADMINISTRADOR)]

# título, trecho colorido, linha fina, editoria, chapéu, lugares, assuntos, foto do modelo
MATERIAS = [
    ("Brigada de exemplo controla fogo em mata no interior", "", "Equipe fictícia trabalhou por dois dias em área de vegetação seca; texto criado para esta demonstração", "cidade", "Meio ambiente", ["itaituba"], ["queimadas"], "brigada"),
    ("Movimento cresce em terminal na véspera do feriado", "", "Passageiros imaginários enfrentaram filas curtas durante a manhã", "cidade", "Transporte", ["belem"], ["transporte"], "terminal"),
    ("Posto fictício amplia horário de atendimento", "", "Moradores de exemplo poderão resolver documentos até as 20h", "cidade", "Serviço", ["ananindeua"], ["serviços"], "atendimento"),
    ("Travessia de exemplo para o Marajó ganha novo horário", "", "Matéria ligada a dois lugares ao mesmo tempo", "cidade", "Transporte", ["belem", "soure"], ["transporte"], ""),
    ("Ocorrência fictícia mostra como fica o assunto polícia", "", "O tema entra em Cidade, sem dominar a capa", "cidade", "Segurança", ["maraba"], ["polícia"], ""),
    ("Câmara imaginária aprova biblioteca aberta aos domingos", "", "Proposta inventada passou com folga e serve para mostrar a editoria de Política", "politica", "Legislativo", ["belem"], ["câmara"], ""),
    ("Prefeitura de exemplo abre consulta sobre praças", "", "Moradores fictícios poderiam opinar por 30 dias", "politica", "Participação", ["castanhal"], ["cidades"], ""),
    ("Conselho fictício escolhe nova diretoria", "", "Mandato imaginário dura dois anos", "politica", "Eleição", ["santarem"], ["eleição"], ""),
    ("Frete mais caro chega ao preço das compras", "", "Transportadoras de exemplo calculam o impacto do combustível na entrega", "economia", "Combustíveis", ["barcarena"], ["preços"], "frete"),
    ("Bebidas ficam mais caras no fim do ano", "", "Levantamento fictício compara cinco mercados da cidade", "economia", "Consumo", ["belem"], ["preços"], "bebidas"),
    ("Indústria imaginária de alimentos abre novas vagas", "", "Seleção de exemplo não aceita inscrições reais", "economia", "Emprego", ["castanhal"], ["emprego"], "frango"),
    ("Cooperativa fictícia de açaí testa nova embalagem", "", "Produto inventado seria vendido em três cidades", "economia", "Negócios", ["cameta"], ["açaí"], ""),
    ("Países imaginários retomam acordo de comércio", "", "Encontro inventado ilustra a editoria Internacional", "internacional", "Diplomacia", [], ["comércio"], ""),
    ("Cidade fictícia proíbe carros no centro por um mês", "", "Teste de exemplo mede ruído e qualidade do ar", "internacional", "Mobilidade", [], ["mobilidade"], ""),
    ("Observatório de exemplo registra chuva de meteoros", "", "Imagens inventadas seriam divulgadas na sexta-feira", "internacional", "Ciência", [], ["ciência"], ""),
    ("Torcida de exemplo faz a festa na volta ao estádio", "faz a festa", "Partida fictícia reuniu famílias desde o começo da tarde", "esporte", "Futebol", ["belem"], ["futebol"], "torcida"),
    ("Torneio imaginário de canoagem tem recorde de inscritos", "recorde de inscritos", "Disputa inventada teria 80 atletas", "esporte", "Canoagem", ["barcarena"], ["canoagem"], ""),
    ("Corrida fictícia muda de percurso", "muda de percurso", "Largada de exemplo passa para as 6h", "esporte", "Atletismo", ["ananindeua"], ["corrida"], ""),
    ("Balé de exemplo lota o teatro na noite de estreia", "lota o teatro", "Temporada fictícia teria seis apresentações", "cultura", "Dança", ["belem"], ["dança"], "bale"),
    ("Mostra imaginária de carimbó ocupa praça em Marapanim", "ocupa praça", "Programação inventada tem oficinas e rodas abertas", "cultura", "Música", ["marapanim"], ["carimbó"], ""),
    ("Cineclube fictício exibe curtas em Bragança", "exibe curtas", "Sessões de exemplo seriam gratuitas", "cultura", "Cinema", ["braganca"], ["cinema"], ""),
    ("Leitores recebem brindes de promoção fictícia", "", "Entrega de exemplo mostra a página Social", "social", "Promoção", ["belem"], ["leitores"], "brindes"),
    ("Associação imaginária comemora vinte anos", "", "Festa inventada reuniria antigos moradores", "social", "Aniversário", ["breves"], ["comunidade"], ""),
]
# Ponto que o corte da foto deve preservar: centro e tamanho.
FOCOS = {"brigada": (930, 400, 420, 700), "bale": (240, 200, 300, 300)}
FOTOS_DO_MODELO = Path(settings.BASE_DIR) / "fotos_demo"
CORES = ["#1f5f5b", "#8a3b2a", "#2c4a7c", "#6b5a1e", "#5a2f5e", "#2f6b3a"]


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


def _foto(titulo, nome, cor):
    """Foto do modelo impresso, se a pasta existir neste computador; senão, ilustração."""
    caminho = FOTOS_DO_MODELO / f"{nome}.jpg"
    if not caminho.exists():
        return _imagem(titulo, cor)
    with caminho.open("rb") as arquivo:
        return Foto.objects.create(
            title=titulo, file=ImageFile(arquivo, name=caminho.name),
            credito="Reprodução do modelo impresso", description=f"Foto ilustrativa: {titulo}",
            **dict(zip(("focal_point_x", "focal_point_y", "focal_point_width", "focal_point_height"),
                       FOCOS.get(nome, ()))),
            legenda="Imagem do modelo impresso, usada só na demonstração.",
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
        for login, nome, grupo in USUARIOS:
            u, novo = get_user_model().objects.get_or_create(
                username=login, defaults={"first_name": nome, "email": f"{login}@exemplo.invalid"}
            )
            if novo:
                u.set_password(SENHA)
                u.save()
            u.groups.add(Group.objects.get(name=grupo))
        reporter = get_user_model().objects.get(username="reporter")
        autores = [
            Autor.objects.create(nome=n, slug=slugify(n), cargo=c, biografia="Pessoa fictícia da demonstração.")
            for n, c in (("Ana Exemplo", "Repórter"), ("João Modelo", "Repórter"), ("Rita Amostra", "Colunista"))
        ]
        agora = timezone.now()

        def publicar(pai, titulo, linha, chapeu, i, lugares=(), assuntos=(), foto="", **extra):
            m = Materia(
                title=titulo, slug=slugify(titulo)[:80], linha_fina=linha, chapeu=chapeu, live=False,
                owner=reporter, foto=_foto(titulo, foto, CORES[i % len(CORES)]) if foto else None,
                corpo=[
                    ("texto", "<p>Este texto é fictício e existe apenas para demonstrar o sistema do O Paraense. Nenhum fato, pessoa ou órgão citado é real.</p><p>Na versão final, a equipe escreve aqui pelo painel, com intertítulos, links, listas, fotos e citações.</p>"),
                    ("olho", "Uma frase forte, na cor da editoria, puxa o leitor para dentro do texto."),
                    ("texto", "<p>O olho, o intertítulo, a foto e a citação são peças que o repórter encaixa entre os parágrafos, na ordem que quiser.</p>"),
                    ("subtitulo", "Como a matéria é montada"),
                    ("texto", "<p>O repórter preenche título, linha fina, autor, foto e lugares. O editor revisa e publica na hora ou agenda.</p>"),
                    ("citacao", {"frase": "Esta é uma citação de exemplo.", "autor": "Personagem fictício"}),
                ], **extra,
            )
            m.autorias = [AutoriaMateria(autor=autores[2] if isinstance(pai, Coluna) else autores[i % 2])]
            pai.add_child(instance=m)
            m.lugares.set(Lugar.objects.filter(slug__in=lugares))
            m.assuntos.add(*assuntos)
            m.save()
            m.save_revision(user=reporter).publish()
            quando = agora - timedelta(minutes=50 * i + 12)
            Materia.objects.filter(pk=m.pk).update(first_published_at=quando, last_published_at=quando)
            return Materia.objects.get(pk=m.pk)

        criadas = [
            publicar(Editoria.objects.get(slug=ed), t, l, ch, i, lug, ass, foto, trecho_colorido=cor)
            for i, (t, cor, l, ed, ch, lug, ass, foto) in enumerate(MATERIAS)
        ]
        coluna = capa.add_child(instance=Coluna(
            title="Coluna da Rita", slug="coluna-da-rita", colunista=autores[2],
            descricao="Opinião fictícia, sempre com selo",
        ))
        publicar(coluna, "Por que toda cidade precisa de sombra", "Artigo de exemplo com o selo Opinião", "", 3)
        publicar(Editoria.objects.get(slug="economia"), "Loja de exemplo mostra como fica um conteúdo pago",
                 "O selo com o nome do anunciante aparece sozinho", "", 30, patrocinado=True,
                 anunciante="Loja de Exemplo")

        corrigida = criadas[3]
        corrigida.erratas.add(Errata(
            estava_errado="A primeira versão dizia que a travessia sairia às 7h.",
            correcao="O horário de exemplo correto é 8h.",
        ))
        corrigida.save_revision(user=reporter).publish()

        capa.manchete = criadas[0]
        capa.chamadas = [ChamadaCapa(materia=criadas[n]) for n in (5, 1, 8)]
        capa.save_revision().publish()

        for i, m in enumerate(criadas[i] for i in (9, 15, 0, 18, 2)):
            LeituraHora.objects.create(
                materia=m, hora=agora.replace(minute=0, second=0, microsecond=0), total=60 - 9 * i
            )
        Anuncio.objects.create(
            anunciante="Loja de Exemplo", espaco=Anuncio.Espaco.LATERAL, link="https://example.com",
            imagem=_imagem("Anúncio de exemplo", "#444444", (800, 600)), fim=agora + timedelta(days=365),
        )

        # Uma matéria esperando o editor, para demonstrar a aprovação.
        titulo = "Matéria de exemplo aguardando revisão do editor"
        pendente = Materia(
            title=titulo, slug=slugify(titulo), linha_fina="Entre como editor para aprovar ou devolver",
            chapeu="Revisão", live=False, owner=reporter, 
            corpo=[("texto", "<p>Texto fictício enviado pelo repórter.</p>")],
        )
        pendente.autorias = [AutoriaMateria(autor=autores[0])]
        Editoria.objects.get(slug="cultura").add_child(instance=pendente)
        pendente.save_revision(user=reporter)
        pendente.get_workflow().start(pendente, reporter)
