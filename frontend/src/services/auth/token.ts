/**
 * Armazenamento do token de login (localStorage) - unico ponto de
 * contato, para nenhum outro modulo acessar localStorage diretamente.
 */
const CHAVE_TOKEN = "editor_carimbo_token";

export function obterToken(): string | null {
  return localStorage.getItem(CHAVE_TOKEN);
}

export function salvarToken(token: string): void {
  localStorage.setItem(CHAVE_TOKEN, token);
}

export function limparToken(): void {
  localStorage.removeItem(CHAVE_TOKEN);
}
