/**
 * Aproximacao instantanea (no navegador, sem chamar o backend) do
 * mesmo algoritmo de encaixe de colunas/tamanho de fonte usado de
 * verdade em backend/app/services/pdf/pdf_writer.py.
 *
 * Deliberadamente NAO e pixel-perfeito ao PDF final - a metrica de
 * fonte do navegador (canvas.measureText) nao e identica a do PyMuPDF
 * (fonte "helv"), e as constantes abaixo (pensadas em pontos PDF no
 * backend) sao reaproveitadas aqui como pixels de tela. Essa e a troca
 * escolhida: instantaneo enquanto o usuario arrasta a caixa, em vez de
 * fiel-mas-lento (que exigiria gerar o PDF de verdade a cada ajuste).
 * Ver ViewerPage.tsx.
 */
import type { Alinhamento, Desenho } from "@/types";

const MARGEM_INTERNA_PX = 1.5;
const TAMANHO_FONTE_MINIMO = 4.0;
const ESPACAMENTO_ENTRE_LINHAS = 1.75;
const TENTATIVAS_BUSCA_FONTE = 30;
// Exportado: ViewerPage usa o mesmo valor pra estilizar o preview do
// rodape "Impresso em" (texto vertical), sem duplicar o numero magico.
export const TAMANHO_FONTE_RODAPE = 5.0;
const ESPACO_RODAPE_BORDA = 1.5;
const ALTURA_RODAPE = TAMANHO_FONTE_RODAPE * ESPACAMENTO_ENTRE_LINHAS;
const FOLGA_MINIMA_RODAPE = 2.0;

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

interface ResultadoEncaixe {
  colunas: number[][];
  larguras: number[];
  cabe: boolean;
}

/** Espelha _testar_encaixe em backend/app/services/pdf/pdf_writer.py:
 * pra um tamanho de fonte candidato, quantas linhas cabem por coluna
 * (altura), como os campos se agrupam dado isso, a largura que cada
 * coluna precisa - e se a soma cabe na largura da caixa. */
function testarEncaixe(
  textos: string[],
  caixaLargura: number,
  caixaAltura: number,
  tamanhoFonte: number
): ResultadoEncaixe {
  const alturaLinha = tamanhoFonte * ESPACAMENTO_ENTRE_LINHAS;
  const linhasPorColuna = Math.max(1, Math.floor(caixaAltura / alturaLinha));
  const colunas = agruparEmColunas(textos.length, linhasPorColuna);
  const larguras = colunas.map((coluna) => Math.max(...coluna.map((indice) => larguraNecessaria(textos[indice], tamanhoFonte))));
  const cabe = larguras.reduce((total, largura) => total + largura, 0) <= caixaLargura;
  return { colunas, larguras, cabe };
}

export interface CampoPosicionado {
  texto: string;
  x: number;
  y: number;
  largura: number;
  altura: number;
}

export interface RodapePosicionado {
  texto: string;
  x: number;
  y: number;
  largura: number;
  altura: number;
}

export interface ResultadoLayout {
  tamanhoFonte: number;
  campos: CampoPosicionado[];
  rodape: RodapePosicionado;
}

/** Espelha _lado_rodape em backend/app/services/pdf/pdf_writer.py. */
function ladoRodape(alinhamento: Alinhamento): "esquerda" | "direita" {
  return alinhamento === "direita" ? "esquerda" : "direita";
}

function horarioAtualFormatado(): string {
  const agora = new Date();
  const dd = String(agora.getDate()).padStart(2, "0");
  const mm = String(agora.getMonth() + 1).padStart(2, "0");
  const hh = String(agora.getHours()).padStart(2, "0");
  const min = String(agora.getMinutes()).padStart(2, "0");
  return `${dd}/${mm}/${agora.getFullYear()} ${hh}:${min}`;
}

/** Espelha _desenhar_rodape_data_gravacao em
 * backend/app/services/pdf/pdf_writer.py - mesma legenda "Impresso em"
 * que sai gravada de verdade, ja pra dar um preview fiel dela tambem
 * (antes so o conteudo do carimbo aparecia na previa instantanea). O
 * horario mostrado aqui e o horario atual do navegador - uma
 * aproximacao, ja que o horario real so e fixado no momento em que
 * "Gravar carimbo" e clicado no backend. */
function calcularRodape(
  caixaLargura: number,
  caixaAltura: number,
  alinhamento: Alinhamento,
  espacoEsquerda: number,
  espacoDireita: number
): RodapePosicionado {
  const texto = `Impresso em ${horarioAtualFormatado()}`;
  const lado = ladoRodape(alinhamento);
  const espacoDisponivel = lado === "esquerda" ? espacoEsquerda : espacoDireita;
  const espacoNecessario = ALTURA_RODAPE + FOLGA_MINIMA_RODAPE;

  let x: number;
  if (espacoDisponivel >= espacoNecessario) {
    x = lado === "esquerda" ? ESPACO_RODAPE_BORDA : caixaLargura - ALTURA_RODAPE - ESPACO_RODAPE_BORDA;
  } else {
    x = lado === "esquerda" ? -ESPACO_RODAPE_BORDA - ALTURA_RODAPE : caixaLargura + ESPACO_RODAPE_BORDA;
  }

  return { texto, x, y: 0, largura: ALTURA_RODAPE, altura: caixaAltura };
}

/** `caixaLargura`/`caixaAltura` em pixels (o tamanho real da caixa
 * verde na tela) - retorna a posicao/tamanho de cada campo (e do
 * rodape "Impresso em") nessa mesma unidade, prontos pra virar
 * `left/top/width/height` em %.
 *
 * O tamanho de fonte e o MAIOR que ainda cabe (largura E altura),
 * achado por busca binaria em cima de `testarEncaixe` - espelha
 * exatamente o mesmo algoritmo do backend (ver _organizar_em_colunas em
 * pdf_writer.py): nao e mais um "chute" geometrico que so encolhia
 * (ficava menor do que realmente cabia, sobrando espaco vazio na caixa
 * quando o usuario a diminuia). */
export function calcularLayoutCarimbo(
  textos: string[],
  caixaLargura: number,
  caixaAltura: number,
  alinhamento: Alinhamento = "esquerda"
): ResultadoLayout {
  let tamanhoFonte = TAMANHO_FONTE_MINIMO;
  let { colunas: colunasDeIndices, larguras: largurasColunas } = testarEncaixe(
    textos,
    caixaLargura,
    caixaAltura,
    tamanhoFonte
  );

  let baixo = TAMANHO_FONTE_MINIMO;
  let alto = Math.max(caixaAltura, TAMANHO_FONTE_MINIMO);
  for (let tentativa = 0; tentativa < TENTATIVAS_BUSCA_FONTE; tentativa++) {
    const meio = (baixo + alto) / 2;
    const resultado = testarEncaixe(textos, caixaLargura, caixaAltura, meio);
    if (resultado.cabe) {
      tamanhoFonte = meio;
      colunasDeIndices = resultado.colunas;
      largurasColunas = resultado.larguras;
      baixo = meio;
    } else {
      alto = meio;
    }
  }

  const alturaLinha = tamanhoFonte * ESPACAMENTO_ENTRE_LINHAS;
  const larguraUsada = largurasColunas.reduce((total, largura) => total + largura, 0);
  const offsetX = offsetAlinhamento(alinhamento, caixaLargura, larguraUsada);

  const campos: CampoPosicionado[] = new Array(textos.length);
  let x = offsetX;
  colunasDeIndices.forEach((coluna, indiceColuna) => {
    const largura = largurasColunas[indiceColuna];
    coluna.forEach((indice, linha) => {
      campos[indice] = { texto: textos[indice], x, y: linha * alturaLinha, largura, altura: alturaLinha };
    });
    x += largura;
  });

  const espacoEsquerda = offsetX;
  const espacoDireita = Math.max(0, caixaLargura - offsetX - larguraUsada);
  const rodape = calcularRodape(caixaLargura, caixaAltura, alinhamento, espacoEsquerda, espacoDireita);

  return { tamanhoFonte, campos, rodape };
}

export function camposDoDesenho(desenho: Desenho): string[] {
  const valores = valoresDoDesenho(desenho);
  return CAMPOS_TEMPLATE.map((campo) => textoDoCampo(campo, valores));
}
