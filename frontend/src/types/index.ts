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
}

export type Alinhamento = "esquerda" | "centro" | "direita";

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
  /** Alinhamento horizontal do conteudo do carimbo dentro da caixa. */
  alinhamento: Alinhamento;
  /** Se true, pinta o interior da caixa de branco solido (cobre o
   * desenho original ali embaixo) antes de escrever os campos. */
  fundo_branco: boolean;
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
  alinhamento: Alinhamento;
  fundo_branco: boolean;
  /** "parecido" = reaproveitado de outro desenho com o mesmo codigo;
   * "visao" = maior area livre encontrada via visao computacional. */
  origem: "parecido" | "visao";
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
