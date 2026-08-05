/**
 * Aproximacao instantanea (no navegador, sem chamar o backend) do
 * mesmo algoritmo de encaixe de colunas/tamanho de fonte usado de
 * verdade em backend/app/services/pdf/pdf_writer.py e
 * backend/app/stamp/layout.py.
 *
 * Deliberadamente NAO e pixel-perfeito ao PDF final - a metrica de
 * fonte do navegador (canvas.measureText) nao e identica a do PyMuPDF
 * (fonte "helv"). Essa e a troca escolhida: instantaneo enquanto o
 * usuario arrasta a caixa, em vez de fiel-mas-lento (que exigiria
 * gerar o PDF de verdade a cada ajuste). Ver ViewerPage.tsx.
 */
import type { Alinhamento, Desenho } from "@/types";

const MARGEM_INTERNA_PX = 1.5;
const TAMANHO_FONTE_MINIMO = 4.0;
const ESPACAMENTO_ENTRE_LINHAS = 1.75;
const FATOR_ENCOLHER_FONTE = 0.92;
const MAX_TENTATIVAS_ENCAIXE = 60;
// Mesmo valor padrao de CampoCarimbo.tamanho_fonte_relativo (nenhum
// campo do template_padrao() sobrescreve isso hoje).
const FRACAO_FONTE = 0.55;

interface CampoTemplate {
  chave: string;
  rotulo: string;
}

// Espelha template_padrao() em backend/app/stamp/schema.py.
export const CAMPOS_TEMPLATE: CampoTemplate[] = [
  { chave: "os", rotulo: "OS" },
  { chave: "codigo", rotulo: "CÓD" },
  { chave: "pedido", rotulo: "PED" },
  { chave: "quantidade", rotulo: "QTD" },
  { chave: "cliente", rotulo: "CLIENTE" },
  { chave: "entrega", rotulo: "DATA ENTREGA" },
];

const DIAS_ANTECIPACAO_ENTREGA = 7;

/** Espelha _formatar_pedido/_formatar_quantidade/_formatar_entrega em
 * backend/app/api/v1/endpoints/desenhos.py - mesmos valores que vao
 * pro carimbo de verdade. */
export function valoresDoDesenho(desenho: Desenho): Record<string, string> {
  const pedido = desenho.pedido
    ? desenho.item
      ? `${desenho.pedido}/${desenho.item}`
      : desenho.pedido
    : "";

  let quantidade = "";
  if (desenho.quantidade !== null) {
    quantidade = Number.isInteger(desenho.quantidade)
      ? String(desenho.quantidade)
      : String(desenho.quantidade);
  }

  let entrega = desenho.entrega ?? "";
  if (desenho.entrega) {
    const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(desenho.entrega);
    if (partes) {
      const data = new Date(Date.UTC(Number(partes[1]), Number(partes[2]) - 1, Number(partes[3])));
      data.setUTCDate(data.getUTCDate() - DIAS_ANTECIPACAO_ENTREGA);
      const dd = String(data.getUTCDate()).padStart(2, "0");
      const mm = String(data.getUTCMonth() + 1).padStart(2, "0");
      entrega = `${dd}/${mm}/${data.getUTCFullYear()}`;
    }
  }

  return {
    codigo: desenho.codigo_interno,
    pedido,
    os: desenho.os ?? "",
    quantidade,
    cliente: desenho.cliente ?? "",
    entrega,
  };
}

function textoDoCampo(campo: CampoTemplate, valores: Record<string, string>): string {
  const valor = valores[campo.chave] ?? "";
  return valor ? `${campo.rotulo}: ${valor}` : campo.rotulo;
}

// Contexto 2D fora da tela, so para medir texto (canvas nunca anexado
// ao DOM) - evitar criar um novo a cada chamada.
let contextoMedicao: CanvasRenderingContext2D | null = null;
function obterContextoMedicao(): CanvasRenderingContext2D {
  if (!contextoMedicao) {
    contextoMedicao = document.createElement("canvas").getContext("2d");
  }
  return contextoMedicao!;
}

function larguraNecessaria(texto: string, tamanhoFonte: number): number {
  const ctx = obterContextoMedicao();
  ctx.font = `${tamanhoFonte}px Helvetica, Arial, sans-serif`;
  const larguraTexto = ctx.measureText(texto).width / 0.9;
  return larguraTexto + MARGEM_INTERNA_PX * 2;
}

function estimarLinhas(quantidadeCampos: number, larguraCaixa: number, alturaCaixa: number): number {
  if (quantidadeCampos <= 0) return 1;
  const aspecto = alturaCaixa > 0 ? larguraCaixa / alturaCaixa : 1.0;
  const colunas = Math.max(1, Math.min(quantidadeCampos, Math.round(Math.sqrt(quantidadeCampos * aspecto))));
  return Math.ceil(quantidadeCampos / colunas);
}

/** Espelha _offset_alinhamento em backend/app/services/pdf/pdf_writer.py. */
function offsetAlinhamento(alinhamento: Alinhamento, caixaLargura: number, larguraUsada: number): number {
  const espacoSobrando = Math.max(0, caixaLargura - larguraUsada);
  if (alinhamento === "direita") return espacoSobrando;
  if (alinhamento === "centro") return espacoSobrando / 2;
  return 0;
}

function agruparEmColunas(quantidadeCampos: number, linhasPorColuna: number): number[][] {
  const colunas: number[][] = [];
  for (let inicio = 0; inicio < quantidadeCampos; inicio += linhasPorColuna) {
    const fim = Math.min(inicio + linhasPorColuna, quantidadeCampos);
    colunas.push(Array.from({ length: fim - inicio }, (_, indice) => inicio + indice));
  }
  return colunas;
}

export interface CampoPosicionado {
  texto: string;
  x: number;
  y: number;
  largura: number;
  altura: number;
}

export interface ResultadoLayout {
  tamanhoFonte: number;
  campos: CampoPosicionado[];
}

/** `caixaLargura`/`caixaAltura` em pixels (o tamanho real da caixa
 * verde na tela) - retorna a posicao/tamanho de cada campo nessa
 * mesma unidade, prontos pra virar `left/top/width/height` em %. */
export function calcularLayoutCarimbo(
  textos: string[],
  caixaLargura: number,
  caixaAltura: number,
  alinhamento: Alinhamento = "esquerda"
): ResultadoLayout {
  let tamanhoFonte = Math.max(
    (caixaAltura / Math.max(1, estimarLinhas(textos.length, caixaLargura, caixaAltura))) * FRACAO_FONTE,
    TAMANHO_FONTE_MINIMO
  );

  let colunasDeIndices: number[][] = [];
  let largurasColunas: number[] = [];
  let alturaLinha = tamanhoFonte * ESPACAMENTO_ENTRE_LINHAS;

  for (let tentativa = 0; tentativa < MAX_TENTATIVAS_ENCAIXE; tentativa++) {
    alturaLinha = tamanhoFonte * ESPACAMENTO_ENTRE_LINHAS;
    const linhasPorColuna = Math.max(1, Math.floor(caixaAltura / alturaLinha));

    colunasDeIndices = agruparEmColunas(textos.length, linhasPorColuna);
    largurasColunas = colunasDeIndices.map((coluna) =>
      Math.max(...coluna.map((indice) => larguraNecessaria(textos[indice], tamanhoFonte)))
    );

    const somaLarguras = largurasColunas.reduce((total, largura) => total + largura, 0);
    if (somaLarguras <= caixaLargura || tamanhoFonte <= TAMANHO_FONTE_MINIMO) {
      break;
    }
    tamanhoFonte = Math.max(tamanhoFonte * FATOR_ENCOLHER_FONTE, TAMANHO_FONTE_MINIMO);
  }

  const larguraUsada = largurasColunas.reduce((total, largura) => total + largura, 0);
  const campos: CampoPosicionado[] = new Array(textos.length);
  let x = offsetAlinhamento(alinhamento, caixaLargura, larguraUsada);
  colunasDeIndices.forEach((coluna, indiceColuna) => {
    const largura = largurasColunas[indiceColuna];
    coluna.forEach((indice, linha) => {
      campos[indice] = { texto: textos[indice], x, y: linha * alturaLinha, largura, altura: alturaLinha };
    });
    x += largura;
  });

  return { tamanhoFonte, campos };
}

export function camposDoDesenho(desenho: Desenho): string[] {
  const valores = valoresDoDesenho(desenho);
  return CAMPOS_TEMPLATE.map((campo) => textoDoCampo(campo, valores));
}
