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
  cor_impressao: "AZUL" | "ROSA" | "VERDE" | "AMARELO" | null;
}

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
}
