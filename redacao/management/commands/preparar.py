from django.core.management.base import BaseCommand

from redacao.preparo import preparar


class Command(BaseCommand):
    help = "Cria capa, editorias, lugares, perfis e fluxo de revisão."

    def handle(self, *args, **opcoes):
        preparar()
        self.stdout.write(self.style.SUCCESS("Estrutura do O Paraense pronta."))
