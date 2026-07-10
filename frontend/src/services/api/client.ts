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

/**
 * Envia um FormData (upload de arquivo) via POST.
 * Centralizado aqui para tratar erro de forma consistente com apiGet -
 * componentes de upload nao devem montar o fetch/FormData sozinhos.
 */
export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) {
    const corpo = await response.json().catch(() => null);
    throw new ApiError(response.status, corpo?.detail ?? `Falha ao enviar para ${path}`);
  }
  return response.json() as Promise<T>;
}

/** POST sem corpo (ex: disparar um processamento no backend). */
export async function apiPost<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { method: "POST" });
  if (!response.ok) {
    const corpo = await response.json().catch(() => null);
    throw new ApiError(response.status, corpo?.detail ?? `Falha ao processar ${path}`);
  }
  return response.json() as Promise<T>;
}
