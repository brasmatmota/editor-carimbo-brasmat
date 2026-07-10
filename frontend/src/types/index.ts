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
