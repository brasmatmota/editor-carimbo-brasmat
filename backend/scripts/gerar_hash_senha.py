"""
Gera o hash bcrypt de uma senha para colocar em AUTH_PASSWORD_HASH no
backend/.env - a senha em si nunca aparece na tela nem sai desta
maquina (getpass nao ecoa o que voce digita).

Uso: python scripts/gerar_hash_senha.py
"""
import bcrypt
from getpass import getpass


def main() -> None:
    senha = getpass("Senha: ")
    confirmacao = getpass("Confirme a senha: ")

    if senha != confirmacao:
        print("As senhas nao coincidem. Tente novamente.")
        return

    hash_gerado = bcrypt.hashpw(senha.encode(), bcrypt.gensalt()).decode()
    print("\nColoque isso no backend/.env:")
    print(f"AUTH_PASSWORD_HASH={hash_gerado}")


if __name__ == "__main__":
    main()
