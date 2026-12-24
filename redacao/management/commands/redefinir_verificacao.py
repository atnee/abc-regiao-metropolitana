from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django_otp.plugins.otp_static.models import StaticDevice
from django_otp.plugins.otp_totp.models import TOTPDevice


class Command(BaseCommand):
    help = "Para quem perdeu o celular e os códigos: a pessoa cadastra outro no próximo login."

    def add_arguments(self, parser):
        parser.add_argument("usuario")

    def handle(self, *args, usuario, **opcoes):
        Usuario = get_user_model()
        try:
            conta = Usuario.objects.get_by_natural_key(usuario)
        except Usuario.DoesNotExist:
            raise CommandError(f"Não existe o usuário {usuario}.")
        for modelo in (TOTPDevice, StaticDevice):
            modelo.objects.filter(user=conta).delete()
        self.stdout.write(self.style.SUCCESS(f"Verificação de {usuario} zerada."))
