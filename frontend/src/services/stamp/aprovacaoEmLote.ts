import { apiGet, apiPost, apiPut } from "@/services/api/client";
import type { Desenho, Layout, SugestaoPosicao } from "@/types";

/** Onde o carimbo vai cair: o layout já salvo do desenho ou a sugestão. */
export type PosicaoCarimbo = Omit<SugestaoPosicao, "origem"> & {
  origem: SugestaoPosicao["origem"] | "salvo";
};

/** Layout salvo tem prioridade: a sugestão nunca passa por cima de um
 * ajuste manual (mesma ordem da tela de edição, ViewerPage). */
export async function buscarPosicao(desenhoId: number): Promise<PosicaoCarimbo | null> {
  const layout = await apiGet<Layout | null>(`/desenhos/${desenhoId}/layout`);
  if (layout) return { ...layout, origem: "salvo" };
  return apiGet<SugestaoPosicao | null>(`/desenhos/${desenhoId}/sugestao-posicao`);
}

/** Grava o carimbo na posição que o usuário aprovou na revisão. A sugestão
 * só vira layout aqui, depois da aprovação - nunca antes. */
export async function aprovarCarimbo(desenhoId: number, posicao: PosicaoCarimbo): Promise<Desenho> {
  if (posicao.origem !== "salvo") {
    await apiPut<Layout>(`/desenhos/${desenhoId}/layout`, {
      pagina: posicao.pagina,
      x: posicao.x,
      y: posicao.y,
      largura: posicao.largura,
      altura: posicao.altura,
      rotacao: posicao.rotacao,
      rotacao_desenho: posicao.rotacao_desenho,
      alinhamento: posicao.alinhamento,
      fundo_branco: posicao.fundo_branco,
      posicao_rodape: posicao.posicao_rodape,
    });
  }
  return apiPost<Desenho>(`/desenhos/${desenhoId}/gravar`);
}
