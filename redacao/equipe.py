"""Cadastro da equipe: um perfil por pessoa, sem as opções técnicas do Wagtail."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils.functional import cached_property
from wagtail.admin.ui.tables import Column
from wagtail.users.forms import UserCreationForm, UserEditForm
from wagtail.users.views.users import CreateView, IndexView, UserViewSet

from .models import Autor
from .painel import perfil, visiveis_para
from .preparo import ADMINISTRADOR, JORNALISTA, REVISOR

PERFIS = [
    (JORNALISTA, "Jornalista: escreve e envia para revisão"),
    (REVISOR, "Revisor: corrige, devolve e publica"),
    (ADMINISTRADOR, "Administrador: tudo do revisor, mais equipe e anúncios"),
]


class ComPerfil:
    def _preparar(self):
        self.fields.pop("is_superuser", None)
        self.fields.pop("groups", None)
        pessoa = self.instance
        # Ninguém muda o próprio perfil, e superusuário não depende de perfil.
        if self.proprio or pessoa.is_superuser:
            return
        self.fields["perfil"] = forms.ChoiceField(
            label="Perfil", choices=PERFIS, widget=forms.RadioSelect,
            initial=perfil(pessoa) if pessoa.pk else JORNALISTA,
        )

    def save(self, commit=True):
        pessoa = super().save(commit=commit)
        if commit:
            self._aplicar(pessoa)
        return pessoa

    def _aplicar(self, pessoa):
        escolhido = self.cleaned_data.get("perfil")
        if escolhido:
            pessoa.groups.remove(*Group.objects.filter(name__in=[p for p, _ in PERFIS]))
            pessoa.groups.add(Group.objects.get(name=escolhido))
        # Quem escreve precisa assinar: o autor nasce junto com a conta.
        if self.nova and not Autor.objects.filter(usuario=pessoa).exists():
            Autor.objects.create(
                nome=pessoa.get_full_name() or pessoa.username, usuario=pessoa,
                cargo=escolhido or "", email="",
            )


class NovaPessoaForm(ComPerfil, UserCreationForm):
    nova, proprio = True, False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._preparar()


class PessoaForm(ComPerfil, UserEditForm):
    nova = False

    def __init__(self, *args, **kwargs):
        self.proprio = kwargs.get("editing_self", False)
        super().__init__(*args, **kwargs)
        self._preparar()


class ListaEquipe(IndexView):
    @cached_property
    def columns(self):
        # No lugar de "Nível de acesso", que só fala de superusuário.
        coluna = Column("perfil", label="Perfil", accessor=perfil, width="15%")
        return [coluna if c.name == "is_superuser" else c for c in super().columns]

    def get_base_queryset(self):
        permitidas = visiveis_para(self.request.user).values("pk")
        return super().get_base_queryset().filter(pk__in=permitidas)


class NovaPessoa(CreateView):
    def get_page_subtitle(self):
        return "Pessoa da equipe"


class EquipeViewSet(UserViewSet):
    index_view_class = ListaEquipe
    add_view_class = NovaPessoa
    menu_label = "Equipe"
    model = get_user_model()

    def get_form_class(self, for_update=False):
        return PessoaForm if for_update else NovaPessoaForm
