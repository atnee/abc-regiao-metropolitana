from wagtail.admin.forms.auth import LoginForm


class Entrada(LoginForm):
    """O Wagtail deixa o rótulo da senha em inglês."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password"].label = "Senha"
