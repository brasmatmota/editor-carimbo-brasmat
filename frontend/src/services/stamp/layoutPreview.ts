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
 *
 * Uma divergencia do backend que o navegador NAO tem: get_text_length
 * do PyMuPDF pode subestimar bastante a largura de texto acentuado (ex:
 * "CÓD" - confirmado empiricamente, ver pdf_writer.py), entao o backend
 * usa uma busca real (insert_textbox como "juiz") pra medir esses casos.
 * `canvas.measureText` do navegador nao tem essa divergencia (mede
 * certo pra texto acentuado), entao a estimativa simples com folga
 * percentual basta aqui.
 *
 * Ver ViewerPage.tsx.
 */
import type { Alinhamento, Desenho, PosicaoRodape } from "@/types";

const MARGEM_INTERNA_PX = 1.5;
const TAMANHO_FONTE_MINIMO = 4.0;
const ESPACAMENTO_ENTRE_LINHAS = 1.75;
const TENTATIVAS_BUSCA_FONTE = 30;
// Exportado: ViewerPage usa o mesmo valor pra estilizar o preview do
// rodape "Impresso em" (texto vertical), sem duplicar o numero magico.
// Espelha _TAMANHO_FONTE_RODAPE em backend/app/services/pdf/pdf_writer.py.
export const TAMANHO_FONTE_RODAPE = 7.0;
const ESPACO_RODAPE_BORDA = 1.5;
const ALTURA_RODAPE = TAMANHO_FONTE_RODAPE * ESPACAMENTO_ENTRE_LINHAS;
const FOLGA_MINIMA_RODAPE = 2.0;
// Espelha _ESPACO_ENTRE_COLUNAS_PONTOS em backend/app/services/pdf/pdf_writer.py.
const ESPACO_ENTRE_COLUNAS = 3.0;
// Espelha _FRACAO_FONTE_ROTULO - o rotulo (ex: "CÓD") e desenhado menor
// que o valor (ex: "CF058254 V", a informacao que realmente importa).
const FRACAO_FONTE_ROTULO = 0.72;
// Espelha _MARGEM_SEGURANCA_TEXTO.
const MARGEM_SEGURANCA_TEXTO = 0.95;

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
  { chave: "entrega", rotulo: "ENTREGA" },
];

const DIAS_ANTECIPACAO_ENTREGA = 7;

function anoAbreviado(ano: number): string {
  return String(ano).slice(-2).padStart(2, "0");
}

/** Espelha _formatar_pedido/_formatar_quantidade/_formatar_entrega em
 * backend/app/api/v1/endpoints/desenhos.py - mesmos valores que vao
 * pro carimbo de verdade. Ano abreviado (DD/MM/AA) - mesma regra vale
 * pra qualquer ano, nao so o atual. */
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
      entrega = `${dd}/${mm}/${anoAbreviado(data.getUTCFullYear())}`;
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

export interface ParteCampo {
  rotulo: string;
  valor: string;
}

function partesDoCampo(campo: CampoTemplate, valores: Record<string, string>): ParteCampo {
  return { rotulo: campo.rotulo, valor: valores[campo.chave] ?? "" };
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

function medirTexto(texto: string, tamanhoFonte: number): number {
  const ctx = obterContextoMedicao();
  ctx.font = `${tamanhoFonte}px Helvetica, Arial, sans-serif`;
  return ctx.measureText(texto).width;
}

/** Espelha _largura_necessaria em backend/app/services/pdf/pdf_writer.py -
 * rotulo (fonte menor, FRACAO_FONTE_ROTULO) + valor (fonte cheia)
 * medidos separadamente e somados, com a folga de seguranca de 5%. */
function larguraNecessaria(parte: ParteCampo, tamanhoFonte: number): number {
  let larguraTexto: number;
  if (parte.valor) {
    const tamanhoRotulo = tamanhoFonte * FRACAO_FONTE_ROTULO;
    const larguraRotulo = medirTexto(`${parte.rotulo}: `, tamanhoRotulo);
    const larguraValor = medirTexto(parte.valor, tamanhoFonte);
    larguraTexto = (larguraRotulo + larguraValor) / MARGEM_SEGURANCA_TEXTO;
  } else {
    larguraTexto = medirTexto(parte.rotulo, tamanhoFonte) / MARGEM_SEGURANCA_TEXTO;
  }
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

/** Soma das larguras das colunas + o espaco extra ENTRE elas - n
 * colunas tem (n-1) "gaps" entre si. Espelha _largura_total_colunas. */
function larguraTotalColunas(larguras: number[]): number {
  return larguras.reduce((total, largura) => total + largura, 0) + ESPACO_ENTRE_COLUNAS * Math.max(0, larguras.length - 1);
}

/** Espelha _testar_encaixe em backend/app/services/pdf/pdf_writer.py:
 * pra um tamanho de fonte candidato, quantas linhas cabem por coluna
 * (altura), como os campos se agrupam dado isso, a largura que cada
 * coluna precisa - e se a soma (+ o espaco entre colunas) cabe na
 * largura da caixa. */
function testarEncaixe(
  partes: ParteCampo[],
  caixaLargura: number,
  caixaAltura: number,
  tamanhoFonte: number
): ResultadoEncaixe {
  const alturaLinha = tamanhoFonte * ESPACAMENTO_ENTRE_LINHAS;
  const linhasPorColuna = Math.max(1, Math.floor(caixaAltura / alturaLinha));
  const colunas = agruparEmColunas(partes.length, linhasPorColuna);
  const larguras = colunas.map((coluna) => Math.max(...coluna.map((indice) => larguraNecessaria(partes[indice], tamanhoFonte))));
  const cabe = larguraTotalColunas(larguras) <= caixaLargura;
  return { colunas, larguras, cabe };
}

export interface CampoPosicionado {
  rotulo: string;
  valor: string;
  x: number;
  y: number;
  largura: number;
  altura: number;
  tamanhoFonte: number;
  tamanhoFonteRotulo: number;
}

export interface RodapePosicionado {
  texto: string;
  x: number;
  y: number;
  largura: number;
  altura: number;
  /** true = texto vertical (baixo pra cima, paredes esquerda/direita);
   * false = horizontal (cantos), igual o resto do carimbo. */
  vertical: boolean;
  /** Alinhamento do texto DENTRO do retangulo reservado (so importa
   * quando vertical=false) - "right" gruda o texto no canto direito da
   * faixa horizontal em vez do esquerdo (padrao). */
  alinhamentoTexto: "left" | "right";
}

// Espelha POSICOES_RODAPE em backend/app/services/pdf/pdf_writer.py -
// mesma ordem que os botoes "Anterior"/"Proximo" do ViewerPage navegam.
// "automatico" + esquerda/direita (parede inteira) + os 4 CANTOS, cada
// um x dentro/fora.
export const POSICOES_RODAPE: PosicaoRodape[] = [
  "automatico",
  "esquerda_dentro", "esquerda_fora",
  "direita_dentro", "direita_fora",
  "cima_esquerda_dentro", "cima_esquerda_fora",
  "cima_direita_dentro", "cima_direita_fora",
  "baixo_esquerda_dentro", "baixo_esquerda_fora",
  "baixo_direita_dentro", "baixo_direita_fora",
];

export const ROTULO_POSICAO_RODAPE: Record<PosicaoRodape, string> = {
  automatico: "Automático",
  esquerda_dentro: "Esquerda (dentro)",
  esquerda_fora: "Esquerda (fora)",
  direita_dentro: "Direita (dentro)",
  direita_fora: "Direita (fora)",
  cima_esquerda_dentro: "Canto superior esquerdo (dentro)",
  cima_esquerda_fora: "Canto superior esquerdo (fora)",
  cima_direita_dentro: "Canto superior direito (dentro)",
  cima_direita_fora: "Canto superior direito (fora)",
  baixo_esquerda_dentro: "Canto inferior esquerdo (dentro)",
  baixo_esquerda_fora: "Canto inferior esquerdo (fora)",
  baixo_direita_dentro: "Canto inferior direito (dentro)",
  baixo_direita_fora: "Canto inferior direito (fora)",
};

export interface ResultadoLayout {
  tamanhoFonte: number;
  campos: CampoPosicionado[];
  rodape: RodapePosicionado;
}

export type LadoRodape = "esquerda" | "direita" | "cima_esquerda" | "cima_direita" | "baixo_esquerda" | "baixo_direita";

// Todos os 6 lados possiveis (cada um com variante dentro/fora, ver
// retanguloRodape) - exportado pra quem precisar enumerar as 12
// posicoes concretas (ex: RodapePosicaoPicker, que mostra uma zona
// clicavel pra cada uma em vez do antigo "Anterior"/"Proximo").
export const LADOS_RODAPE: LadoRodape[] = [
  "esquerda",
  "direita",
  "cima_esquerda",
  "cima_direita",
  "baixo_esquerda",
  "baixo_direita",
];

/** Separa "posicaoRodape" (ex: "cima_direita_fora") em lado (ex:
 * "cima_direita") e dentro/fora - so a ULTIMA palavra decide dentro/fora,
 * o resto e o lado (que pode ter 1 ou 2 palavras). Espelha _lado_e_dentro
 * em backend/app/services/pdf/pdf_writer.py. */
function ladoEDentro(posicaoRodape: Exclude<PosicaoRodape, "automatico">): { lado: LadoRodape; dentro: boolean } {
  const ultimoTraco = posicaoRodape.lastIndexOf("_");
  return {
    lado: posicaoRodape.slice(0, ultimoTraco) as LadoRodape,
    dentro: posicaoRodape.slice(ultimoTraco + 1) === "dentro",
  };
}

/** Espelha _retangulo_rodape em backend/app/services/pdf/pdf_writer.py -
 * esquerda/direita reservam uma faixa fina que percorre toda a ALTURA da
 * caixa (texto vertical). Os 4 cantos reservam uma faixa fina que
 * percorre toda a LARGURA (texto horizontal, igual esquerda/direita so
 * que no eixo horizontal), alinhando o texto pra esquerda ou direita
 * dentro dela pra ele ficar colado num canto especifico. */
export function retanguloRodape(
  caixaLargura: number,
  caixaAltura: number,
  lado: LadoRodape,
  dentro: boolean
): { x: number; y: number; largura: number; altura: number; vertical: boolean; alinhamentoTexto: "left" | "right" } {
  if (lado === "esquerda") {
    const x = dentro ? ESPACO_RODAPE_BORDA : -ESPACO_RODAPE_BORDA - ALTURA_RODAPE;
    return { x, y: 0, largura: ALTURA_RODAPE, altura: caixaAltura, vertical: true, alinhamentoTexto: "left" };
  }
  if (lado === "direita") {
    const x = dentro ? caixaLargura - ALTURA_RODAPE - ESPACO_RODAPE_BORDA : caixaLargura + ESPACO_RODAPE_BORDA;
    return { x, y: 0, largura: ALTURA_RODAPE, altura: caixaAltura, vertical: true, alinhamentoTexto: "left" };
  }

  const noTopo = lado.startsWith("cima");
  const alinhamentoTexto: "left" | "right" = lado.endsWith("direita") ? "right" : "left";
  const y = noTopo
    ? dentro
      ? ESPACO_RODAPE_BORDA
      : -ESPACO_RODAPE_BORDA - ALTURA_RODAPE
    : dentro
      ? caixaAltura - ALTURA_RODAPE - ESPACO_RODAPE_BORDA
      : caixaAltura + ESPACO_RODAPE_BORDA;
  return { x: 0, y, largura: caixaLargura, altura: ALTURA_RODAPE, vertical: false, alinhamentoTexto };
}

function horarioAtualFormatado(): string {
  const agora = new Date();
  const dd = String(agora.getDate()).padStart(2, "0");
  const mm = String(agora.getMonth() + 1).padStart(2, "0");
  const hh = String(agora.getHours()).padStart(2, "0");
  const min = String(agora.getMinutes()).padStart(2, "0");
  return `${dd}/${mm}/${anoAbreviado(agora.getFullYear())} ${hh}:${min}`;
}

/** Espelha _desenhar_rodape_data_gravacao em
 * backend/app/services/pdf/pdf_writer.py - mesma legenda "Impresso em"
 * que sai gravada de verdade, ja pra dar um preview fiel dela tambem
 * (antes so o conteudo do carimbo aparecia na previa instantanea). O
 * horario mostrado aqui e o horario atual do navegador - uma
 * aproximacao, ja que o horario real so e fixado no momento em que
 * "Gravar carimbo" e clicado no backend.
 *
 * "automatico" mantem o comportamento historico (parede oposta ao
 * alinhamento do conteudo, por dentro se couber senao por fora).
 * Qualquer outra posicao (ex: "cima_direita_fora") e desenhada
 * exatamente ali, sem checar espaco - o usuario navega com "Anterior"/
 * "Proximo" e ve o resultado na propria previa. */
function calcularRodape(
  caixaLargura: number,
  caixaAltura: number,
  alinhamento: Alinhamento,
  espacoEsquerda: number,
  espacoDireita: number,
  posicaoRodape: PosicaoRodape
): RodapePosicionado {
  const texto = `Impresso em ${horarioAtualFormatado()}`;

  let lado: LadoRodape;
  let dentro: boolean;
  if (posicaoRodape !== "automatico") {
    ({ lado, dentro } = ladoEDentro(posicaoRodape));
  } else {
    lado = alinhamento === "direita" ? "esquerda" : "direita";
    const espacoDisponivel = lado === "esquerda" ? espacoEsquerda : espacoDireita;
    dentro = espacoDisponivel >= ALTURA_RODAPE + FOLGA_MINIMA_RODAPE;
  }

  const { x, y, largura, altura, vertical, alinhamentoTexto } = retanguloRodape(caixaLargura, caixaAltura, lado, dentro);
  return { texto, x, y, largura, altura, vertical, alinhamentoTexto };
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
  partes: ParteCampo[],
  caixaLargura: number,
  caixaAltura: number,
  alinhamento: Alinhamento = "esquerda",
  posicaoRodape: PosicaoRodape = "automatico"
): ResultadoLayout {
  let tamanhoFonte = TAMANHO_FONTE_MINIMO;
  let { colunas: colunasDeIndices, larguras: largurasColunas } = testarEncaixe(
    partes,
    caixaLargura,
    caixaAltura,
    tamanhoFonte
  );

  let baixo = TAMANHO_FONTE_MINIMO;
  let alto = Math.max(caixaAltura, TAMANHO_FONTE_MINIMO);
  for (let tentativa = 0; tentativa < TENTATIVAS_BUSCA_FONTE; tentativa++) {
    const meio = (baixo + alto) / 2;
    const resultado = testarEncaixe(partes, caixaLargura, caixaAltura, meio);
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
  const larguraUsada = larguraTotalColunas(largurasColunas);
  const offsetX = offsetAlinhamento(alinhamento, caixaLargura, larguraUsada);

  const campos: CampoPosicionado[] = new Array(partes.length);
  let x = offsetX;
  colunasDeIndices.forEach((coluna, indiceColuna) => {
    const largura = largurasColunas[indiceColuna];
    coluna.forEach((indice, linha) => {
      campos[indice] = {
        rotulo: partes[indice].rotulo,
        valor: partes[indice].valor,
        x,
        y: linha * alturaLinha,
        largura,
        altura: alturaLinha,
        tamanhoFonte,
        tamanhoFonteRotulo: tamanhoFonte * FRACAO_FONTE_ROTULO,
      };
    });
    x += largura + ESPACO_ENTRE_COLUNAS;
  });

  const espacoEsquerda = offsetX;
  const espacoDireita = Math.max(0, caixaLargura - offsetX - larguraUsada);
  const rodape = calcularRodape(caixaLargura, caixaAltura, alinhamento, espacoEsquerda, espacoDireita, posicaoRodape);

  return { tamanhoFonte, campos, rodape };
}

export function camposDoDesenho(desenho: Desenho): ParteCampo[] {
  const valores = valoresDoDesenho(desenho);
  return CAMPOS_TEMPLATE.map((campo) => partesDoCampo(campo, valores));
}
