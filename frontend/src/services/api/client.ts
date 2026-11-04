/**
 * Cliente HTTP centralizado.
 *
 * Toda chamada ao backend deve passar por aqui - nenhum componente
 * deve usar fetch() diretamente. Isso centraliza tratamento de erro,
 * base URL e autenticacao em um unico lugar.
 */
import { limparToken, obterToken } from "@/services/auth/token";

const API_BASE_URL = "/api/v1";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

function _headersAutenticados(extras?: Record<string, string>): Record<string, string> {
  const token = obterToken();
  return {
    ...extras,
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

/** Se o token expirou/e invalido, o backend responde 401 - desloga e
 * manda pra tela de login (fora do React Router, por isso window.location:
 * este cliente nao tem acesso ao contexto de navegacao do React).
 *
 * So faz isso quando HAVIA um token sendo enviado: a propria chamada de
 * login tambem responde 401 quando o usuario/senha estao errados, e
 * nesse caso nao ha token nenhum ainda - deixar o ApiError seguir normal
 * pra tela de login mostrar "usuario ou senha invalidos" em vez de
 * recarregar a pagina e apagar a mensagem antes dela aparecer.
 */
function _tratarNaoAutenticado(response: Response): void {
  if (response.status === 401 && obterToken()) {
    limparToken();
    window.location.href = "/login";
  }
}

export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, { headers: _headersAutenticados() });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    throw new ApiError(response.status, `Falha ao buscar ${path}`);
  }
  return response.json() as Promise<T>;
}

/** Baixa o corpo da resposta como Blob (PDFs/ZIPs) - usado quando o
 * arquivo precisa do header de autenticacao, o que um <a href> ou o
 * fetch interno do pdfjs (via `url`) nao conseguem enviar sozinhos. */
export async function apiGetBlob(path: string): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${path}`, { headers: _headersAutenticados() });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    throw new ApiError(response.status, `Falha ao buscar ${path}`);
  }
  return response.blob();
}

/** POST com corpo JSON, retornando um Blob (ex: PDF de previa, gerado sob demanda). */
export async function apiPostJsonBlob(path: string, corpo: unknown): Promise<Blob> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: _headersAutenticados({ "Content-Type": "application/json" }),
    body: JSON.stringify(corpo),
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    throw new ApiError(response.status, `Falha ao gerar previa de ${path}`);
  }
  return response.blob();
}

/**
 * Envia um FormData (upload de arquivo) via POST.
 * Centralizado aqui para tratar erro de forma consistente com apiGet -
 * componentes de upload nao devem montar o fetch/FormData sozinhos.
 */
export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: _headersAutenticados(),
    body: formData,
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    const corpo = await response.json().catch(() => null);
    throw new ApiError(response.status, corpo?.detail ?? `Falha ao enviar para ${path}`);
  }
  return response.json() as Promise<T>;
}

/** POST sem corpo (ex: disparar um processamento no backend). */
export async function apiPost<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: _headersAutenticados(),
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    const corpo = await response.json().catch(() => null);
    throw new ApiError(response.status, corpo?.detail ?? `Falha ao processar ${path}`);
  }
  return response.json() as Promise<T>;
}

/** POST com corpo JSON (ex: disparar uma acao que precisa de parametros, como o envio por e-mail). */
export async function apiPostJson<T>(path: string, corpo: unknown): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: _headersAutenticados({ "Content-Type": "application/json" }),
    body: JSON.stringify(corpo),
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    const erro = await response.json().catch(() => null);
    throw new ApiError(response.status, erro?.detail ?? `Falha ao processar ${path}`);
  }
  // 204 (ex: /desenhos/excluir-lote) nao tem corpo para ler.
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** PUT com corpo JSON (criar/atualizar um recurso, ex: o layout do carimbo). */
export async function apiPut<T>(path: string, corpo: unknown): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "PUT",
    headers: _headersAutenticados({ "Content-Type": "application/json" }),
    body: JSON.stringify(corpo),
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    const erro = await response.json().catch(() => null);
    throw new ApiError(response.status, erro?.detail ?? `Falha ao salvar ${path}`);
  }
  return response.json() as Promise<T>;
}

/** DELETE sem corpo de resposta (ex: apagar uma marcacao). */
export async function apiDelete(path: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "DELETE",
    headers: _headersAutenticados(),
  });
  if (!response.ok) {
    _tratarNaoAutenticado(response);
    const erro = await response.json().catch(() => null);
    throw new ApiError(response.status, erro?.detail ?? `Falha ao apagar ${path}`);
  }
}
