"""Conteúdo fictício para demonstrar o sistema. Só roda com DJANGO_DEBUG=1."""
from datetime import timedelta
from io import BytesIO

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
    Anuncio, Autor, AutoriaMateria, Coluna, Editoria, Errata, Foto, LeituraHora, Lugar, Materia,
)
from redacao.preparo import ADMINISTRADOR, EDITOR, REPORTER, preparar

SENHA = "demo-paraense-2026"
USUARIOS = [("reporter", "Repórter", REPORTER), ("editor", "Editor", EDITOR),
            ("admin", "Administrador", ADMINISTRADOR)]

# título, linha fina, editoria, chapéu, lugares, assuntos
MATERIAS = [
    ("Feira fictícia de ciências reúne estudantes em Santarém", "Projetos de energia e água ocuparam o ginásio da escola inventada para esta demonstração", "para", "Educação", ["santarem"], ["educação", "ciência"]),
    ("Travessia de exemplo entre Belém e o Marajó ganha novo horário", "Texto criado para mostrar uma matéria ligada a dois lugares", "para", "Transporte", ["belem", "soure"], ["transporte"]),
    ("Ocorrência fictícia mostra como fica o assunto polícia", "O tema aparece dentro de Pará, sem editoria própria na capa", "para", "Segurança", ["ananindeua"], ["polícia"]),
    ("Câmara imaginária debate horário de biblioteca", "Sessão inventada serve para testar a editoria de Política", "politica", "Legislativo", ["belem"], ["câmara"]),
    ("Prefeitura de exemplo abre consulta sobre praças", "Moradores fictícios poderiam opinar por 30 dias", "politica", "Participação", ["castanhal"], ["cidades"]),
    ("Cooperativa fictícia de açaí testa nova embalagem", "Produto inventado ilustra a editoria de Economia", "economia", "Negócios", ["cameta"], ["açaí"]),
    ("Feira livre de exemplo muda de endereço em Marabá", "Bancas fictícias voltam a funcionar no sábado", "economia", "Comércio", ["maraba"], ["comércio"]),
    ("Expedição imaginária registra aves no Tapajós", "Pesquisadores inventados percorreram trilhas por dez dias", "amazonia", "Natureza", ["itaituba"], ["fauna", "ciência"]),
    ("Viveiro de exemplo distribui mudas em Altamira", "Ação fictícia mostra a editoria Amazônia na capa", "amazonia", "Floresta", ["altamira"], ["reflorestamento"]),
    ("Mostra fictícia de carimbó ocupa praça em Marapanim", "Programação inventada tem oficinas e rodas abertas", "cultura", "Música", ["marapanim"], ["carimbó"]),
    ("Cineclube imaginário exibe curtas em Bragança", "Sessões de exemplo seriam gratuitas", "cultura", "Cinema", ["braganca"], ["cinema"]),
    ("Torneio de exemplo de canoagem tem recorde de inscritos", "Disputa fictícia teria 80 atletas", "esporte", "Canoagem", ["barcarena"], ["canoagem"]),
]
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

        def publicar(pai, titulo, linha, chapeu, i, lugares=(), assuntos=(), **extra):
            m = Materia(
                title=titulo, slug=slugify(titulo)[:80], linha_fina=linha, chapeu=chapeu, live=False,
                owner=reporter, foto=_imagem(titulo, CORES[i % len(CORES)]),
                corpo=[
                    ("texto", "<p>Este texto é fictício e existe apenas para demonstrar o sistema do O Paraense. Nenhum fato, pessoa ou órgão citado é real.</p><p>Na versão final, a equipe escreve aqui pelo painel, com intertítulos, links, listas, fotos e citações.</p><h2>Como a matéria é montada</h2><p>O repórter preenche título, linha fina, autor, foto e lugares. O editor revisa e publica na hora ou agenda.</p>"),
                    ("citacao", {"frase": "Esta é uma citação de exemplo.", "autor": "Personagem fictício"}),
                ], **extra,
            )
            m.autorias = [AutoriaMateria(autor=autores[2] if isinstance(pai, Coluna) else autores[i % 2])]
            pai.add_child(instance=m)
            m.lugares.set(Lugar.objects.filter(slug__in=lugares))
            m.assuntos.add(*assuntos)
            m.save()
            m.save_revision(user=reporter).publish()
            quando = agora - timedelta(hours=2 * i + 1)
            Materia.objects.filter(pk=m.pk).update(first_published_at=quando, last_published_at=quando)
            return Materia.objects.get(pk=m.pk)

        criadas = [
            publicar(Editoria.objects.get(slug=ed), t, l, ch, i, lug, ass)
            for i, (t, l, ed, ch, lug, ass) in enumerate(MATERIAS)
        ]
        coluna = capa.add_child(instance=Coluna(
            title="Coluna da Rita", slug="coluna-da-rita", colunista=autores[2],
            descricao="Opinião fictícia, sempre com selo",
        ))
        publicar(coluna, "Por que toda cidade precisa de sombra", "Artigo de exemplo com o selo Opinião", "", 3)
        publicar(Editoria.objects.get(slug="economia"), "Loja de exemplo mostra como fica um conteúdo pago",
                 "O selo com o nome do anunciante aparece sozinho", "", 5, patrocinado=True,
                 anunciante="Loja de Exemplo")

        corrigida = criadas[1]
        corrigida.erratas.add(Errata(
            estava_errado="A primeira versão dizia que a travessia sairia às 7h.",
            correcao="O horário de exemplo correto é 8h.",
        ))
        corrigida.save_revision(user=reporter).publish()

        capa.manchete = criadas[7]
        capa.save_revision().publish()

        for i, m in enumerate(criadas[:6]):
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
            chapeu="Revisão", live=False, owner=reporter, foto=_imagem(titulo, CORES[2]),
            corpo=[("texto", "<p>Texto fictício enviado pelo repórter.</p>")],
        )
        pendente.autorias = [AutoriaMateria(autor=autores[0])]
        Editoria.objects.get(slug="cultura").add_child(instance=pendente)
        pendente.save_revision(user=reporter)
        pendente.get_workflow().start(pendente, reporter)
