import type { CaixaRelativa } from "@/components/common/EditableBox";
import type { PontoRelativo, Recorte } from "@/types";

/**
 * Quando o desenho gira `delta` graus (horário, múltiplo de 90), as
 * coordenadas relativas (0..1) já salvas — caixa do carimbo, pontos das
 * marcações, retângulos dos recortes — precisam ser transformadas para
 * continuarem "grudadas" no mesmo ponto do desenho.
 *
 * Deduzido dos cantos: com +90° horário, o canto superior-esquerdo do
 * desenho vai para o superior-direito da nova vista, etc.
 *   +90:  (x,y) -> (1-y, x)
 *   +180: (x,y) -> (1-x, 1-y)
 *   +270: (x,y) -> (y, 1-x)
 */
function normalizar(delta: number): 0 | 90 | 180 | 270 {
  return ((((delta % 360) + 360) % 360) as 0 | 90 | 180 | 270);
}

export function girarPonto(p: PontoRelativo, delta: number): PontoRelativo {
  switch (normalizar(delta)) {
    case 90:
      return { x: 1 - p.y, y: p.x };
    case 180:
      return { x: 1 - p.x, y: 1 - p.y };
    case 270:
      return { x: p.y, y: 1 - p.x };
    default:
      return { x: p.x, y: p.y };
  }
}

interface Retangulo {
  x: number;
  y: number;
  largura: number;
  altura: number;
}

/** Gira um retângulo: o canto muda e, em 90/270, largura e altura trocam. */
export function girarRetangulo(r: Retangulo, delta: number): Retangulo {
  switch (normalizar(delta)) {
    case 90:
      return { x: 1 - r.y - r.altura, y: r.x, largura: r.altura, altura: r.largura };
    case 180:
      return { x: 1 - r.x - r.largura, y: 1 - r.y - r.altura, largura: r.largura, altura: r.altura };
    case 270:
      return { x: r.y, y: 1 - r.x - r.largura, largura: r.altura, altura: r.largura };
    default:
      return { ...r };
  }
}

export function girarCaixa(c: CaixaRelativa, delta: number): CaixaRelativa {
  const { x, y, largura, altura } = girarRetangulo(c, delta);
  // `rotacao` da caixa é relativa à vista; girar a vista gira a caixa junto.
  return { x, y, largura, altura, rotacao: (c.rotacao + delta + 360) % 360 };
}

export function girarRecorte(r: Recorte, delta: number): Recorte {
  const origem = girarRetangulo(
    { x: r.origem_x, y: r.origem_y, largura: r.origem_largura, altura: r.origem_altura },
    delta,
  );
  // O destino é um retângulo do mesmo tamanho da origem, guardado só pelo
  // canto - transforma como retângulo e fica com o novo canto.
  const destino = girarRetangulo(
    { x: r.destino_x, y: r.destino_y, largura: r.origem_largura, altura: r.origem_altura },
    delta,
  );
  return {
    ...r,
    origem_x: origem.x,
    origem_y: origem.y,
    origem_largura: origem.largura,
    origem_altura: origem.altura,
    destino_x: destino.x,
    destino_y: destino.y,
  };
}

/**
 * Rotação com que a página deve aparecer na tela para bater com o PDF
 * gravado. No pdf.js, `getViewport({ rotation })` SUBSTITUI a rotação
 * interna da página (/Rotate) em vez de somar; o backend (girar_paginas)
 * soma. Sem somar aqui também, um desenho deitado salvo em retrato com
 * /Rotate 90 aparecia em pé na tela e o carimbo era gravado em outro
 * lugar (desenho 12011782 V da FEY, 2026-11-19).
 */
export function rotacaoNaTela(rotacaoDaPagina: number, rotacaoDoDesenho: number): 0 | 90 | 180 | 270 {
  return normalizar(rotacaoDaPagina + rotacaoDoDesenho);
}
