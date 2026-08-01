"""
Envio do lote de desenhos carimbados por e-mail (SMTP) - alternativa a
imprimir/baixar ZIP para quem recebe os desenhos fora da oficina.

So monta e envia a mensagem. O que anexar (o ZIP do grupo) e decidido
pelo endpoint, reaproveitando `agrupamento.montar_zip` - este modulo nao
sabe nada sobre desenhos/banco de dados.
"""
import smtplib
from email.message import EmailMessage

from app.core.config import Settings


class EmailNaoConfiguradoError(Exception):
    """Faltam credenciais SMTP em backend/.env."""


def enviar_email_com_anexo(
    settings: Settings,
    destinatario: str,
    assunto: str,
    corpo: str,
    anexo_nome: str,
    anexo_bytes: bytes,
    anexo_mime: str = "application/zip",
) -> None:
    if not settings.smtp_host or not settings.smtp_user or not settings.smtp_password:
        raise EmailNaoConfiguradoError(
            "SMTP nao configurado - preencha SMTP_HOST/SMTP_USER/SMTP_PASSWORD em backend/.env."
        )

    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = settings.smtp_from_email or settings.smtp_user
    mensagem["To"] = destinatario
    mensagem.set_content(corpo)

    tipo, subtipo = anexo_mime.split("/", 1)
    mensagem.add_attachment(anexo_bytes, maintype=tipo, subtype=subtipo, filename=anexo_nome)

    # HostGator (e a maioria das hospedagens cPanel) usa SSL direto na 465;
    # STARTTLS fica como alternativa para quem configurar a 587.
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port) as servidor:
            servidor.login(settings.smtp_user, settings.smtp_password)
            servidor.send_message(mensagem)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as servidor:
            servidor.starttls()
            servidor.login(settings.smtp_user, settings.smtp_password)
            servidor.send_message(mensagem)
