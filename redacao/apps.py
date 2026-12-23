from django.apps import AppConfig
from wagtail.users.apps import WagtailUsersAppConfig


class RedacaoConfig(AppConfig):
    name = "redacao"
    verbose_name = "Redação"


class EquipeConfig(WagtailUsersAppConfig):
    """Cadastro de usuários do Wagtail com a tela da equipe."""

    user_viewset = "redacao.equipe.EquipeViewSet"
