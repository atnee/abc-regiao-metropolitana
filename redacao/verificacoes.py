"""Avisos de "manage.py check --deploy": confira antes de abrir o site ao público."""
from django.conf import settings
from django.core.checks import Error, Tags, Warning, register


@register(Tags.security, deploy=True)
def contas_da_demonstracao(app_configs, **kwargs):
    from django.contrib.auth import get_user_model
    from django.db import DatabaseError

    from .management.commands.demonstracao import SENHA, USUARIOS

    try:
        contas = get_user_model().objects.filter(
            username__in=[u[0] for u in USUARIOS], is_active=True
        )
        abertas = [c.username for c in contas if c.check_password(SENHA)]
    except DatabaseError:
        return []  # banco ainda não criado
    if abertas:
        return [Error(
            f"Contas com a senha pública da demonstração: {', '.join(abertas)}.",
            hint="Troque a senha ou apague as contas.", id="redacao.E001",
        )]
    return []


@register(Tags.security, deploy=True)
def segunda_etapa(app_configs, **kwargs):
    if settings.DUAS_ETAPAS:
        return []
    return [Warning("A verificação em duas etapas está desligada.",
                    hint="Remova DJANGO_DUAS_ETAPAS=0.", id="redacao.W001")]
