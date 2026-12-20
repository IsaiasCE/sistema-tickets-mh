"""Configura Gmail SMTP sin pasar credenciales por el chat o la consola visible.

Ejecutar desde backend: python -m app.scripts.configurar_gmail
"""
import argparse
import smtplib
import ssl
from email.message import EmailMessage
from getpass import getpass
from pathlib import Path

from dotenv import set_key
from email_validator import EmailNotValidError, validate_email


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def main() -> None:
    parser = argparse.ArgumentParser(description="Configurar Gmail para el sistema de tickets")
    parser.add_argument("--sin-envio", action="store_true", help="Verificar autenticación sin enviar un correo de prueba")
    args = parser.parse_args()
    if not ENV_FILE.is_file():
        print("Falta backend/.env. Copiá .env.example y configurá primero PostgreSQL.")
        return

    correo = input("Cuenta Gmail remitente: ").strip().lower()
    try:
        correo = validate_email(correo, check_deliverability=False).email
    except EmailNotValidError:
        print("Correo remitente inválido.")
        return
    clave = getpass("Contraseña de aplicación de Google (no la contraseña normal): ").replace(" ", "")
    if not clave:
        print("No se recibió una contraseña de aplicación.")
        return

    prueba = EmailMessage()
    prueba["From"] = correo
    prueba["To"] = correo
    prueba["Subject"] = "Prueba de correo - Sistema de Tickets"
    prueba.set_content("Gmail aceptó el envío de prueba del Sistema de Tickets.\n")

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(correo, clave)
            if not args.sin_envio:
                smtp.send_message(prueba)
    except (OSError, smtplib.SMTPException):
        print("Gmail rechazó la conexión, autenticación o envío. No se cambió la configuración.")
        return

    for nombre, valor in (
        ("SMTP_HOST", "smtp.gmail.com"),
        ("SMTP_PORT", "587"),
        ("SMTP_SSL", "false"),
        ("SMTP_USER", correo),
        ("SMTP_PASSWORD", clave),
        ("EMAIL_FROM", correo),
        ("EMAIL_MODE", "smtp"),
    ):
        set_key(str(ENV_FILE), nombre, valor, quote_mode="always")

    if args.sin_envio:
        print("Gmail aceptó la autenticación y se guardó la configuración en backend/.env; no se envió correo.")
    else:
        print("Gmail aceptó el correo de prueba y se guardó la configuración en backend/.env.")
    print("Reiniciá la API para activar el envío real.")
    if not args.sin_envio:
        print("Revisá también la bandeja de entrada y spam.")
    print("Para enlaces fuera de esta computadora, FRONTEND_BASE_URL debe ser una URL HTTPS accesible.")


if __name__ == "__main__":
    main()
