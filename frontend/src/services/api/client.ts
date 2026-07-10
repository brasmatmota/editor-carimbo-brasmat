/**
 * Cliente HTTP centralizado.
 *
 * Toda chamada ao backend deve passar por aqui - nenhum componente
 * deve usar fetch() diretamente. Isso centraliza tratamento de erro,
 * base URL e (futuramente) autenticacao em um unico lugar.
 */

const API_BASE_URL = "/api/v1";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`);
  if (!response.ok) {
    throw new ApiError(response.status, `Falha ao buscar ${path}`);
  }
  return response.json() as Promise<T>;
}
