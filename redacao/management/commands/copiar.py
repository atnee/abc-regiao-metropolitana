from django.core.management.base import BaseCommand, CommandError

from redacao.copias import FalhaNaCopia, copiar


class Command(BaseCommand):
    help = "Faz a cópia de segurança do banco e das fotos na PASTA_COPIAS."

    def handle(self, *args, **opcoes):
        try:
            arquivo, fotos = copiar()
        except FalhaNaCopia as erro:
            raise CommandError(str(erro))
        self.stdout.write(self.style.SUCCESS(
            f"Cópia conferida: {arquivo}. Arquivos novos de mídia: {fotos}."
        ))
