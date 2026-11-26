/**
 * Tipos de dominio compartilhados entre paginas/componentes.
 * Devem espelhar os schemas Pydantic do backend (app/schemas e app/stamp)
 * para manter o contrato de API consistente nas duas pontas.
 */

export interface CampoCarimbo {
  chave: string;
  rotulo: string;
  tipo: "texto" | "numero" | "data";
  x: number;
  y: number;
  largura: number;
  altura: number;
  tamanhoFonteRelativo: number;
}

export interface TemplateCarimbo {
  nome: string;
  larguraBaseMm: number;
  alturaBaseMm: number;
  campos: CampoCarimbo[];
}

/** Espelha RegistroExcel (backend/app/services/excel/excel_reader.py). */
export interface RegistroExcel {
  codigo_interno: string;
  pedido: string | null;
  item: string | null;
  os: string | null;
  quantidade: number | null;
  cliente: string | null;
  entrega: string | null;
}

/** Espelha DesenhoRead (backend/app/schemas/desenho.py). */
export interface Desenho {
  id: number;
  codigo_interno: string;
  /** "desenho" = matriz com PDF do cliente; "bucha" = bucha/blank com
   * ficha de produção gerada pelo sistema (Etapa 11). */
  tipo: "desenho" | "bucha";
  pedido: string | null;
  item: string | null;
  os: string | null;
  quantidade: number | null;
  cliente: string | null;
  entrega: string | null;
  nome_arquivo_pdf: string | null;
  encontrado: boolean;
  carimbado: boolean;
  carimbado_em: string | null;
  impresso: boolean;
  impresso_em: string | null;
  marcacoes_gravadas: boolean;
  marcacoes_gravadas_em: string | null;
  cor_impressao: "AZUL" | "ROSA" | "VERDE" | "AMARELO" | null;
  /** Dado do carimbo que mudou depois de carimbado (ex: "entrega: 03/12/26 → 13/12/26"). */
  motivo_recarimbo: string | null;
}

export type Alinhamento = "esquerda" | "centro" | "direita";
export type PosicaoRodape =
  | "automatico"
  | "esquerda_dentro"
  | "esquerda_fora"
  | "direita_dentro"
  | "direita_fora"
  | "cima_esquerda_dentro"
  | "cima_esquerda_fora"
  | "cima_direita_dentro"
  | "cima_direita_fora"
  | "baixo_esquerda_dentro"
  | "baixo_esquerda_fora"
  | "baixo_direita_dentro"
  | "baixo_direita_fora";

/** Espelha LayoutRead (backend/app/schemas/layout.py). */
export interface Layout {
  id: number;
  desenho_id: number;
  pagina: number;
  x: number;
  y: number;
  largura: number;
  altura: number;
  /** Graus, sentido horario, em torno do centro da caixa. */
  rotacao: number;
  /** Rotacao do DESENHO inteiro (0/90/180/270, horario) - "Girar" estilo
   * Editor de Fotos do Windows. Aplicada antes de tudo. */
  rotacao_desenho: 0 | 90 | 180 | 270;
  /** Alinhamento horizontal do conteudo do carimbo dentro da caixa. */
  alinhamento: Alinhamento;
  /** Se true, pinta o interior da caixa de branco solido (cobre o
   * desenho original ali embaixo) antes de escrever os campos. */
  fundo_branco: boolean;
  /** Lado da legenda "Impresso em" - "automatico" deixa o backend
   * escolher a parede oposta ao alinhamento do conteudo. */
  posicao_rodape: PosicaoRodape;
}

/** Espelha SugestaoPosicao (backend/app/schemas/layout.py) - devolvida
 * por GET /desenhos/{id}/sugestao-posicao quando o desenho ainda nao
 * tem layout salvo. Nunca e persistida sozinha. */
export interface SugestaoPosicao {
  pagina: number;
  x: number;
  y: number;
  largura: number;
  altura: number;
  rotacao: number;
  rotacao_desenho: 0 | 90 | 180 | 270;
  alinhamento: Alinhamento;
  fundo_branco: boolean;
  posicao_rodape: PosicaoRodape;
  /** "parecido" = reaproveitado de outro desenho com o mesmo codigo;
   * "historico" = posicao com que o codigo foi carimbado no site antigo;
   * "visao" = maior area livre encontrada via visao computacional. */
  origem: "parecido" | "historico" | "visao";
}

export type AcabamentoBucha = "bruto" | "blank";
export type MedidasBaseBucha = "acabada" | "com_sobremetal";

/** Espelha ItemPedidoBucha (backend/app/services/ficha/descricao_parser.py) -
 * uma linha lida do PDF de pedido, antes de o usuário confirmar. */
export interface ItemPedidoBucha {
  descricao: string;
  item: string;
  grade: string;
  externo: number;
  interno: number;
  comprimento: number;
  quantidade: number | null;
  entrega: string | null;
  codigo_cliente: string | null;
}

/** Espelha InterpretacaoPedido (backend/app/schemas/bucha.py). */
export interface InterpretacaoPedido {
  pedido_pdf_nome: string;
  paginas: number;
  tem_texto: boolean;
  pedido: string | null;
  cliente: string | null;
  itens: ItemPedidoBucha[];
}

/** Espelha EspecificacaoBuchaRead (backend/app/schemas/bucha.py). */
export interface EspecificacaoBucha {
  id: number;
  desenho_id: number;
  descricao_cliente: string;
  grade: string;
  acabamento: AcabamentoBucha;
  medidas_base: MedidasBaseBucha;
  diametro_externo: number;
  diametro_interno: number;
  comprimento: number;
  pedido_pdf_nome: string | null;
  observacoes: string | null;
}

/** Corpo de POST /buchas e PUT /buchas/{id} (EspecificacaoBuchaEntrada).
 * Identifica o desenho por `desenho_id` (vínculo com a fila) OU por
 * `codigo_interno` (+ `pedido`) para criar direto, sem planilha. */
export interface EspecificacaoBuchaEntrada {
  desenho_id?: number | null;
  codigo_interno?: string | null;
  pedido?: string | null;
  item?: string | null;
  os?: string | null;
  quantidade?: number | null;
  cliente?: string | null;
  entrega?: string | null;
  descricao_cliente: string;
  grade: string;
  acabamento: AcabamentoBucha;
  medidas_base: MedidasBaseBucha;
  diametro_externo: number;
  diametro_interno: number;
  comprimento: number;
  pedido_pdf_nome?: string | null;
  observacoes?: string | null;
}

export interface PontoRelativo {
  x: number;
  y: number;
}

export type TipoMarcacao = "grifo" | "rabisco";

/** Espelha MarcacaoRead (backend/app/schemas/marcacao.py). */
export interface Marcacao {
  id: number;
  desenho_id: number;
  pagina: number;
  tipo: TipoMarcacao;
  /** Relativos a pagina (0.0-1.0), mesma convencao do Layout. */
  pontos: PontoRelativo[];
  /** Pontos PDF (unidade fisica, igual fitz) - nao escala com o tamanho da pagina. */
  espessura: number;
}

/** Espelha RecorteRead (backend/app/schemas/recorte.py). Guarda so as
 * coordenadas - a imagem em si nunca e persistida/transmitida, e
 * "fotografada" de novo a cada renderizacao (ver RecortesLayer) e so
 * gravada de verdade no PDF pelo backend. */
export interface Recorte {
  id: number;
  desenho_id: number;
  pagina: number;
  /** Retangulo de origem, relativo a pagina (0.0-1.0). */
  origem_x: number;
  origem_y: number;
  origem_largura: number;
  origem_altura: number;
  /** So o canto superior esquerdo do destino - mesmo tamanho da origem. */
  destino_x: number;
  destino_y: number;
  /** true = "Recortar" (apaga a origem depois de colar); false = "Copiar". */
  apagar_origem: boolean;
}
