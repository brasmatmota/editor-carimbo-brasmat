/**
 * Acesso à pasta de desenhos do servidor (\\Desktop-servbra\...\06_DESENHOS)
 * direto do navegador, via File System Access API (Chrome/Edge/Opera).
 *
 * O usuário autoriza a pasta UMA vez; o "handle" fica guardado no
 * IndexedDB e nas próximas visitas o navegador só pede para confirmar.
 * Os arquivos nunca saem do PC inteiros - só os nomes vão para o backend
 * (ver /desenhos/candidatos), e depois só os desenhos escolhidos sobem.
 */

// A API ainda não está nos tipos padrão do TypeScript.
interface DirectoryHandleComPermissao extends FileSystemDirectoryHandle {
  queryPermission(opcoes: { mode: "read" }): Promise<PermissionState>;
  requestPermission(opcoes: { mode: "read" }): Promise<PermissionState>;
  values(): AsyncIterable<FileSystemDirectoryHandle | FileSystemFileHandle>;
}

declare global {
  interface Window {
    showDirectoryPicker?: (opcoes?: { id?: string; mode?: "read" }) => Promise<DirectoryHandleComPermissao>;
  }
}

export interface ArquivoNaPasta {
  /** Caminho relativo à pasta escolhida, com "/" (ex: "CISER DESENHOS/NOVOS/2026/219219.pdf"). */
  caminho: string;
  handle: FileSystemFileHandle;
}

const EXTENSOES_DESENHO = [".pdf", ".tif", ".tiff"];

// Carimbo é só para venda: pastas de industrialização (FAP) ficam de fora,
// senão o mesmo código aparece duas vezes e vira pergunta à toa.
const PASTA_IGNORADA = /industrializ/i;

const BANCO = "editor-carimbo";
const TABELA_PASTA = "pasta-desenhos";
// Código normalizado -> caminho do arquivo que o usuário escolheu.
const TABELA_ESCOLHAS = "escolhas";
const CHAVE = "handle";

export function navegadorSuportaPasta(): boolean {
  return typeof window.showDirectoryPicker === "function";
}

function abrirBanco(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const pedido = indexedDB.open(BANCO, 2);
    pedido.onupgradeneeded = () => {
      for (const tabela of [TABELA_PASTA, TABELA_ESCOLHAS]) {
        if (!pedido.result.objectStoreNames.contains(tabela)) pedido.result.createObjectStore(tabela);
      }
    };
    pedido.onsuccess = () => resolve(pedido.result);
    pedido.onerror = () => reject(pedido.error);
  });
}

async function operar<T>(
  nomeTabela: string,
  modo: IDBTransactionMode,
  acao: (tabela: IDBObjectStore) => IDBRequest<T>
): Promise<T> {
  const banco = await abrirBanco();
  try {
    return await new Promise<T>((resolve, reject) => {
      const pedido = acao(banco.transaction(nomeTabela, modo).objectStore(nomeTabela));
      pedido.onsuccess = () => resolve(pedido.result);
      pedido.onerror = () => reject(pedido.error);
    });
  } finally {
    banco.close();
  }
}

/** A pasta autorizada antes, se houver (sem pedir permissão ainda). */
export async function pastaSalva(): Promise<DirectoryHandleComPermissao | null> {
  try {
    return (await operar(TABELA_PASTA, "readonly", (tabela) => tabela.get(CHAVE))) ?? null;
  } catch {
    return null;
  }
}

/** Abre o seletor de pasta do Windows e guarda a escolha. */
export async function escolherPasta(): Promise<DirectoryHandleComPermissao> {
  if (!window.showDirectoryPicker) {
    throw new Error("Este navegador não permite acessar pastas. Use Chrome, Edge ou Opera.");
  }
  const pasta = await window.showDirectoryPicker({ id: "pasta-desenhos", mode: "read" });
  try {
    await operar(TABELA_PASTA, "readwrite", (tabela) => tabela.put(pasta, CHAVE));
  } catch {
    // Sem lembrar a pasta (ex: janela anônima) a busca ainda funciona -
    // só pede a pasta de novo na próxima visita.
  }
  return pasta;
}

/** Garante permissão de leitura. Precisa vir de um clique do usuário
 * quando o navegador ainda não confirmou nesta visita. */
export async function garantirPermissao(pasta: DirectoryHandleComPermissao): Promise<boolean> {
  if ((await pasta.queryPermission({ mode: "read" })) === "granted") return true;
  return (await pasta.requestPermission({ mode: "read" })) === "granted";
}

function ehDesenho(nome: string): boolean {
  const minusculo = nome.toLowerCase();
  return EXTENSOES_DESENHO.some((extensao) => minusculo.endsWith(extensao));
}

/** Lista todos os PDF/TIF da pasta, em todas as subpastas. Só lê nomes
 * (rápido mesmo na rede); data e conteúdo só dos arquivos escolhidos. */
export async function listarDesenhos(pasta: DirectoryHandleComPermissao): Promise<ArquivoNaPasta[]> {
  const encontrados: ArquivoNaPasta[] = [];

  async function varrer(diretorio: DirectoryHandleComPermissao, prefixo: string): Promise<void> {
    const subpastas: Promise<void>[] = [];
    for await (const item of diretorio.values()) {
      if (item.kind === "directory") {
        if (!PASTA_IGNORADA.test(item.name)) {
          // Subpasta que some ou fica inacessível durante a varredura (alguém
          // movendo arquivos no servidor) não derruba a busca inteira.
          subpastas.push(
            varrer(item as DirectoryHandleComPermissao, `${prefixo}${item.name}/`).catch((falha) => {
              console.warn(`Pasta ignorada na busca: ${prefixo}${item.name}`, falha);
            })
          );
        }
      } else if (ehDesenho(item.name)) {
        encontrados.push({ caminho: `${prefixo}${item.name}`, handle: item as FileSystemFileHandle });
      }
    }
    await Promise.all(subpastas);
  }

  await varrer(pasta, "");
  return encontrados;
}

/** Arquivo ou pasta que não está mais onde estava (movido, renomeado,
 * apagado) ou servidor fora do ar - o navegador avisa com NotFoundError. */
export function arquivoSumiu(falha: unknown): boolean {
  return falha instanceof DOMException && falha.name === "NotFoundError";
}

/** Arquivo escolhido antes para o código, se houver. */
export async function escolhaLembrada(codigoNormalizado: string): Promise<string | null> {
  try {
    return (await operar<string | undefined>(TABELA_ESCOLHAS, "readonly", (tabela) => tabela.get(codigoNormalizado))) ?? null;
  } catch {
    return null;
  }
}

export async function lembrarEscolha(codigoNormalizado: string, caminho: string): Promise<void> {
  try {
    await operar(TABELA_ESCOLHAS, "readwrite", (tabela) => tabela.put(caminho, codigoNormalizado));
  } catch {
    // Só uma conveniência: sem ela o site volta a perguntar, nada se perde.
  }
}
