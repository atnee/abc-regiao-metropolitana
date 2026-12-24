"""Editorias, colunas e matérias."""
from django import forms
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.html import format_html, strip_tags
from django.utils.text import slugify
from modelcluster.contrib.taggit import ClusterTaggableManager
from modelcluster.fields import ParentalKey, ParentalManyToManyField
from taggit.models import Tag, TaggedItemBase
from wagtail import blocks
from wagtail.admin.forms import WagtailAdminPageForm
from wagtail.admin.panels import (
    CommentPanel, FieldPanel, InlinePanel, MultiFieldPanel, ObjectList, PageChooserPanel,
    PublishingPanel, TabbedInterface, TitleFieldPanel,
)
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageChooserBlock
from wagtail.models import Orderable, Page, PageManager
from wagtail.query import PageQuerySet
from wagtail.search import index

PERMISSAO_CONTEUDO_PAGO = "redacao.marcar_conteudo_pago"


class MateriaQuerySet(PageQuerySet):
    def no_ar(self):
        return self.live().public().order_by("-first_published_at", "-pk")

    def noticias(self):
        """Só jornalismo: exclui conteúdo pago e opinião."""
        colunas = Page.objects.type(Coluna)
        qs = self.no_ar().filter(patrocinado=False)
        for caminho in colunas.values_list("path", flat=True):
            qs = qs.exclude(path__startswith=caminho)
        return qs


def no_menu(pagina):
    return pagina.get_ancestors(inclusive=True).filter(depth=3).values_list("pk", flat=True).first()


class Listagem(Page):
    """Base das páginas que contêm matérias."""

    class Meta:
        abstract = True

    subpage_types = ["redacao.Materia"]
    parent_page_types = ["redacao.Capa"]

    def materias(self):
        """Inclui as matérias das subeditorias: Cultura traz também as de Social."""
        return Materia.objects.descendant_of(self).no_ar()

    @cached_property
    def menu_pk(self):
        """Editoria do menu a que esta página pertence."""
        return no_menu(self)

    def get_context(self, request, *args, **kwargs):
        from ..consultas import mais_lidas, montar_secao, paginar

        contexto = super().get_context(request, *args, **kwargs)
        topo = montar_secao(self)
        usadas = [m.pk for m in [topo["manchete"], *topo["chamadas"]] if m]
        contexto["topo"] = topo
        contexto["pagina"] = paginar(
            self.materias().exclude(pk__in=usadas), request.GET.get("pagina")
        )
        contexto["mais_lidas"] = mais_lidas(secao=self)
        return contexto


class Editoria(Listagem):
    class Cor(models.TextChoices):
        """Cores do projeto gráfico impresso. Os tons ficam em site.css."""

        VERMELHO = "vermelho", "Vermelho"
        AZUL = "azul", "Azul"
        ROXO = "roxo", "Roxo"
        VERDE = "verde", "Verde"
        LARANJA = "laranja", "Laranja"

    parent_page_types = ["redacao.Capa", "redacao.Editoria"]
    subpage_types = ["redacao.Materia", "redacao.Editoria"]

    descricao = models.CharField("descrição", max_length=200, blank=True)
    cor = models.CharField(max_length=10, choices=Cor.choices, default=Cor.VERMELHO)
    manchete = models.ForeignKey(
        "redacao.Materia", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
        help_text="Abre a página desta editoria. Vazia: entra a notícia mais recente.",
    )
    content_panels = Page.content_panels + [
        PageChooserPanel("manchete"), FieldPanel("descricao"), FieldPanel("cor"),
    ]
    template = "redacao/editoria.html"

    class Meta:
        verbose_name = "editoria"

    @classmethod
    def can_create_at(cls, parent):
        # Um nível só de subeditoria: Cultura > Social, e não além.
        return super().can_create_at(parent) and parent.depth <= 3

    @cached_property
    def superior(self):
        pai = self.get_parent().specific
        return pai if isinstance(pai, Editoria) else None

    @property
    def abas(self):
        """Submenu com a editoria principal e suas subeditorias, se houver."""
        raiz = self.superior or self
        filhas = list(Editoria.objects.child_of(raiz).live().public())
        if not filhas:
            return []
        return [
            {"nome": f"Tudo de {p.title}" if p == raiz else p.title, "url": p.url, "atual": p == self}
            for p in [raiz, *filhas]
        ]


class Coluna(Listagem):
    """Espaço de um colunista. Tudo o que sai aqui leva o selo Opinião."""

    cor = "preto"

    colunista = models.ForeignKey(
        "redacao.Autor", null=True, on_delete=models.PROTECT, related_name="colunas"
    )
    descricao = models.CharField("descrição", max_length=200, blank=True)
    content_panels = Page.content_panels + [FieldPanel("colunista"), FieldPanel("descricao")]
    template = "redacao/editoria.html"

    class Meta:
        verbose_name = "coluna de opinião"
        verbose_name_plural = "colunas de opinião"


class CorpoBlock(blocks.StreamBlock):
    texto = blocks.RichTextBlock(
        label="Texto", icon="pilcrow",
        features=["h2", "h3", "bold", "italic", "link", "ol", "ul"],
    )
    foto = blocks.StructBlock(
        [
            ("imagem", ImageChooserBlock(label="Foto")),
            ("legenda", blocks.CharBlock(required=False, help_text="Vazia: usa a do acervo.")),
        ],
        label="Foto", icon="image", template="redacao/blocos/foto.html",
    )
    citacao = blocks.StructBlock(
        [("frase", blocks.TextBlock()), ("autor", blocks.CharBlock(label="Quem disse"))],
        label="Citação", icon="openquote", template="redacao/blocos/citacao.html",
    )
    subtitulo = blocks.CharBlock(
        label="Intertítulo", icon="title", template="redacao/blocos/subtitulo.html"
    )
    olho = blocks.TextBlock(
        label="Olho", icon="pick", max_length=180, template="redacao/blocos/olho.html",
        help_text="Frase curta em destaque, na cor da editoria.",
    )


class AssuntoMateria(TaggedItemBase):
    content_object = ParentalKey(
        "redacao.Materia", on_delete=models.CASCADE, related_name="assuntos_ligados"
    )


def assuntos_sem_repeticao(nomes):
    """"Policia", "polícia" e "POLÍCIA" são o mesmo assunto: vale o que já está cadastrado."""
    por_endereco = {slugify(n): n.strip() for n in reversed(nomes) if slugify(n)}
    existentes = dict(Tag.objects.filter(slug__in=por_endereco).values_list("slug", "name"))
    return sorted(existentes.get(e, n) for e, n in por_endereco.items())


class MateriaForm(WagtailAdminPageForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "slug" in self.fields:
            # Vazio, o Wagtail gera o endereço pelo título ao salvar.
            self.fields["slug"].required = False
        # Matéria nova já abre com um parágrafo pronto para digitar.
        if not self.is_bound and not self.instance.pk and "corpo" in self.fields:
            bloco = self.instance.corpo.stream_block
            self.initial["corpo"] = bloco.to_python([{"type": "texto", "value": ""}])
        # E vem assinada por quem está escrevendo.
        autor = getattr(self.for_user, "autor", None)
        if autor and not self.instance.pk and "autorias" in self.formsets:
            self.formsets["autorias"].initial_extra = [{"autor": autor.pk}]

    def clean(self):
        dados = super().clean()
        if not self.is_deferred_validation:
            pago = dados.get("patrocinado", self.instance.patrocinado)
            anunciante = dados.get("anunciante", self.instance.anunciante)
            if pago and not (anunciante or "").strip():
                campo = "anunciante" if "anunciante" in self.fields else None
                self.add_error(campo, "Informe o anunciante do conteúdo pago.")
        if dados.get("assuntos"):
            dados["assuntos"] = assuntos_sem_repeticao(dados["assuntos"])
        return dados


class Materia(Page):
    chapeu = models.CharField(
        "chapéu", max_length=40, blank=True, help_text="Palavra curta acima do título."
    )
    trecho_colorido = models.CharField(
        max_length=120, blank=True,
        help_text="Parte do título que sai na cor da editoria. Copie igual ao título.",
    )
    linha_fina = models.CharField(
        max_length=250, help_text="Frase que completa o título."
    )
    foto = models.ForeignKey(
        "redacao.Foto", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
        verbose_name="foto principal",
    )
    corpo = StreamField(CorpoBlock(), verbose_name="texto da matéria")
    lugares = ParentalManyToManyField("redacao.Lugar", blank=True, related_name="materias")
    assuntos = ClusterTaggableManager(
        "assuntos", through=AssuntoMateria, blank=True,
        help_text="Separe por vírgula. Exemplo: polícia, saúde.",
    )
    patrocinado = models.BooleanField("conteúdo pago", default=False)
    anunciante = models.CharField(max_length=120, blank=True)

    objects = PageManager.from_queryset(MateriaQuerySet)()
    base_form_class = MateriaForm
    parent_page_types = ["redacao.Editoria", "redacao.Coluna"]
    subpage_types = []
    template = "redacao/materia.html"

    edit_handler = TabbedInterface(
        [
            ObjectList([
                FieldPanel("chapeu"),
                TitleFieldPanel(
                    "title", placeholder="Título da matéria*",
                    help_text="Como o leitor vai ver na capa e na página.",
                ),
                FieldPanel("linha_fina"),
                FieldPanel("corpo"),
            ], heading="Texto"),
            ObjectList([FieldPanel("foto")], heading="Foto"),
            ObjectList([
                InlinePanel("autorias", label="Autor", heading="Quem assina", min_num=1),
                FieldPanel("lugares", widget=forms.SelectMultiple(attrs={"size": 8})),
                FieldPanel("assuntos"),
                FieldPanel("trecho_colorido"),
                MultiFieldPanel(
                    [
                        FieldPanel("patrocinado", permission=PERMISSAO_CONTEUDO_PAGO),
                        FieldPanel("anunciante", permission=PERMISSAO_CONTEUDO_PAGO),
                    ],
                    heading="Conteúdo pago",
                ),
                InlinePanel("erratas", label="Errata", heading="Erratas"),
                MultiFieldPanel(
                    [
                        FieldPanel("slug"),
                        FieldPanel("seo_title"),
                        FieldPanel("search_description"),
                    ],
                    heading="Endereço e Google", classname="collapsed",
                ),
                PublishingPanel(),
                CommentPanel(),
            ], heading="Detalhes"),
        ],
        base_form_class=MateriaForm,
    )
    search_fields = Page.search_fields + [
        index.SearchField("chapeu"),
        index.SearchField("linha_fina", boost=2),
        index.SearchField("corpo"),
    ]

    class Meta:
        verbose_name = "matéria"
        verbose_name_plural = "matérias"
        permissions = [("marcar_conteudo_pago", "Pode marcar conteúdo pago")]

    @cached_property
    def secao(self):
        return self.get_parent().specific

    @cached_property
    def menu_pk(self):
        return no_menu(self)

    @property
    def titulo_marcado(self):
        trecho = self.trecho_colorido.strip()
        if not trecho or trecho not in self.title:
            return self.title
        antes, depois = self.title.split(trecho, 1)
        return format_html("{}<em>{}</em>{}", antes, trecho, depois)

    @property
    def opiniao(self):
        return isinstance(self.secao, Coluna)

    @property
    def selo(self):
        """Calculado, nunca digitado: por isso não há como publicar sem ele."""
        if self.patrocinado:
            return f"Conteúdo pago por {self.anunciante}"
        return "Opinião" if self.opiniao else ""

    @property
    def autores(self):
        return [a.autor for a in self.autorias.all()]

    @property
    def atualizada(self):
        """Só mostra 'atualizado em' se mudou mais de um minuto após a estreia."""
        if not (self.first_published_at and self.last_published_at):
            return False
        return (self.last_published_at - self.first_published_at).total_seconds() > 60

    def pendencias(self):
        faltas = []
        if not self.linha_fina.strip():
            faltas.append("Falta a linha fina.")
        if not any(b.block_type != "texto" or strip_tags(b.value.source).strip() for b in self.corpo):
            faltas.append("Falta o texto da matéria.")
        if not self.autorias.all():
            faltas.append("Falta ao menos um autor.")
        if self.patrocinado and not self.anunciante.strip():
            faltas.append("Conteúdo pago precisa do nome do anunciante.")
        fotos = [self.foto] if self.foto else []
        no_texto = [b.value["imagem"] for b in self.corpo if b.block_type == "foto"]
        if None in no_texto:
            faltas.append("Uma foto do texto foi apagada do acervo. Troque ou retire o bloco.")
        fotos += no_texto
        faltas += [
            f'A foto "{f.title}" está sem crédito.' for f in fotos if f and not f.tem_credito
        ]
        return faltas

    def publish(self, revision, *args, **kwargs):
        """Barreira final: vale para painel, agendamento, aprovação e código."""
        faltas = revision.as_object().pendencias()
        if faltas:
            raise ValidationError(faltas)
        return super().publish(revision, *args, **kwargs)

    def serve(self, request, *args, **kwargs):
        from ..consultas import registrar_leitura

        resposta = super().serve(request, *args, **kwargs)
        if request.method == "GET":
            registrar_leitura(self, request.headers.get("User-Agent", ""))
        return resposta

    def get_context(self, request, *args, **kwargs):
        from ..consultas import mais_lidas

        contexto = super().get_context(request, *args, **kwargs)
        contexto["relacionadas"] = (
            Materia.objects.sibling_of(self, inclusive=False).no_ar()[:3] if self.pk else []
        )
        contexto["mais_lidas"] = mais_lidas()
        return contexto


class AutoriaMateria(Orderable):
    materia = ParentalKey(Materia, on_delete=models.CASCADE, related_name="autorias")
    autor = models.ForeignKey(
        "redacao.Autor", on_delete=models.PROTECT, related_name="autorias"
    )
    panels = [FieldPanel("autor")]


class Errata(Orderable):
    materia = ParentalKey(Materia, on_delete=models.CASCADE, related_name="erratas")
    estava_errado = models.TextField("o que estava errado")
    correcao = models.TextField("correção")
    data = models.DateTimeField(default=timezone.now)
    panels = [FieldPanel("estava_errado"), FieldPanel("correcao"), FieldPanel("data")]
