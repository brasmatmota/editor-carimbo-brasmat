import { apiPostJson } from "@/services/api/client";
import type { ArquivoNaPasta } from "./pastaDesenhos";

/**
 * Regras da busca automática de desenhos (Vinicius, 2026-10-30):
 * - um único arquivo, com o nome igual ao código e recente → vai sozinho;
 * - mais de um arquivo, nome diferente do código ou arquivo com mais de
 *   4 meses (pela data de modificação) → pergunta antes de usar.
 * Novas regras entram aqui, em motivosDeAtencao().
 */

const MESES_PARA_ALERTA = 4;

export interface Candidato {
  caminho: string;
  nome: string;
  modificadoEm: Date;
  antigo: boolean;
  handle: FileSystemFileHandle;
}

export interface ResultadoBusca {
  codigoInterno: string;
  codigoNormalizado: string;
  /** Do mais recente para o mais antigo - o primeiro é a sugestão. */
  candidatos: Candidato[];
  motivos: string[];
}

interface CandidatosApi {
  codigo_interno: string;
  codigo_normalizado: string;
  arquivos: string[];
}

function limiteDeIdade(hoje: Date): Date {
  const limite = new Date(hoje);
  limite.setMonth(limite.getMonth() - MESES_PARA_ALERTA);
  return limite;
}

function nomeSemExtensao(nome: string): string {
  return nome.replace(/\.[^.]+$/, "");
}

function motivosDeAtencao(codigoNormalizado: string, candidatos: Candidato[]): string[] {
  const motivos: string[] = [];
  if (candidatos.length > 1) motivos.push(`${candidatos.length} arquivos possíveis`);
  if (candidatos.some((candidato) => nomeSemExtensao(candidato.nome).toUpperCase() !== codigoNormalizado)) {
    motivos.push("nome diferente do código");
  }
  if (candidatos[0]?.antigo) motivos.push(`mais de ${MESES_PARA_ALERTA} meses`);
  return motivos;
}

/** Cruza os códigos da planilha com os arquivos da pasta. As regras de
 * nome ficam no backend (mesmas do casamento final); aqui só entra o que
 * depende do arquivo em si, como a data. */
export async function buscarDesenhos(codigos: string[], arquivos: ArquivoNaPasta[]): Promise<ResultadoBusca[]> {
  const handlePorCaminho = new Map(arquivos.map((arquivo) => [arquivo.caminho, arquivo.handle]));
  const resposta = await apiPostJson<CandidatosApi[]>("/desenhos/candidatos", {
    codigos,
    caminhos: arquivos.map((arquivo) => arquivo.caminho),
  });
  const limite = limiteDeIdade(new Date());

  return Promise.all(
    resposta.map(async (item) => {
      const candidatos = await Promise.all(
        item.arquivos.map(async (caminho) => {
          const handle = handlePorCaminho.get(caminho)!;
          const arquivo = await handle.getFile();
          const modificadoEm = new Date(arquivo.lastModified);
          return { caminho, nome: arquivo.name, modificadoEm, antigo: modificadoEm < limite, handle };
        })
      );
      candidatos.sort((a, b) => b.modificadoEm.getTime() - a.modificadoEm.getTime());
      return {
        codigoInterno: item.codigo_interno,
        codigoNormalizado: item.codigo_normalizado,
        candidatos,
        motivos: motivosDeAtencao(item.codigo_normalizado, candidatos),
      };
    })
  );
}

/** Lê o arquivo escolhido e dá a ele o nome do código, para o casamento
 * no backend ser exato (ex: "CFA02618 OF2609425.pdf" → "CFA02618.pdf"). */
export async function prepararEnvio(codigoNormalizado: string, candidato: Candidato): Promise<File> {
  const arquivo = await candidato.handle.getFile();
  const extensao = candidato.nome.match(/\.[^.]+$/)?.[0].toLowerCase() ?? ".pdf";
  return new File([arquivo], `${codigoNormalizado}${extensao}`, { type: arquivo.type });
}
