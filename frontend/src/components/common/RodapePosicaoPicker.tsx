import { useState } from "react";
import { LADOS_RODAPE, retanguloRodape } from "@/services/stamp/layoutPreview";
import type { PosicaoRodape } from "@/types";

type PosicaoConcreta = Exclude<PosicaoRodape, "automatico">;

interface RodapePosicaoPickerProps {
  /** Tamanho da caixa do carimbo em pixels de tela - mesma unidade que
   * layoutPreview.ts usa pra calcular a posicao de cada campo. */
  caixaLarguraPx: number;
  caixaAlturaPx: number;
  posicaoAtual: PosicaoRodape;
  onEscolher: (posicao: PosicaoConcreta) => void;
}

/**
 * Substitui o antigo "Anterior"/"Proximo": passa o mouse pelas bordas
 * da caixa do carimbo (dentro ou fora dela) e cada uma das 12 posicoes
 * concretas onde a legenda "Impresso em" pode ir vira uma zona
 * destacavel - clicar escolhe aquela posicao na hora (so atualiza o
 * estado local, igual o "Anterior"/"Proximo" fazia; "Salvar posição"/
 * "Gravar carimbo" continuam sendo os botoes que persistem de verdade).
 *
 * As zonas usam a MESMA geometria de retanguloRodape que decide onde a
 * legenda de verdade fica desenhada no PDF (ver
 * services/stamp/layoutPreview.ts, que espelha
 * backend/app/services/pdf/pdf_writer.py) - nunca reimplementada aqui,
 * pra nao arriscar as duas divergirem.
 */
export function RodapePosicaoPicker({
  caixaLarguraPx,
  caixaAlturaPx,
  posicaoAtual,
  onEscolher,
}: RodapePosicaoPickerProps) {
  const [zonaComHover, setZonaComHover] = useState<PosicaoConcreta | null>(null);

  if (caixaLarguraPx <= 0 || caixaAlturaPx <= 0) return null;

  return (
    <>
      {LADOS_RODAPE.flatMap((lado) =>
        ([true, false] as const).map((dentro) => {
          const posicao = `${lado}_${dentro ? "dentro" : "fora"}` as PosicaoConcreta;
          const rect = retanguloRodape(caixaLarguraPx, caixaAlturaPx, lado, dentro);
          const emHover = zonaComHover === posicao;
          const selecionada = posicaoAtual === posicao;

          // cima_esquerda/cima_direita (e o par baixo_*) ocupam a MESMA
          // faixa fisica no retangulo real (so o alinhamento do texto
          // dentro dela muda - ver retanguloRodape) - sem dividir a zona
          // clicavel ao meio aqui, a segunda ficaria sempre encoberta
          // pela primeira e nunca receberia hover/clique.
          const meiaFaixa = lado.includes("_");
          const ladoDireito = lado.endsWith("direita");
          const larguraZona = meiaFaixa ? rect.largura / 2 : rect.largura;
          const xZona = meiaFaixa && ladoDireito ? rect.x + rect.largura / 2 : rect.x;

          return (
            <div
              key={posicao}
              onPointerEnter={() => setZonaComHover(posicao)}
              onPointerLeave={() => setZonaComHover((atual) => (atual === posicao ? null : atual))}
              onClick={() => onEscolher(posicao)}
              style={{
                position: "absolute",
                left: `${(xZona / caixaLarguraPx) * 100}%`,
                top: `${(rect.y / caixaAlturaPx) * 100}%`,
                width: `${(larguraZona / caixaLarguraPx) * 100}%`,
                height: `${(rect.altura / caixaAlturaPx) * 100}%`,
                backgroundColor: emHover
                  ? "rgba(29, 78, 216, 0.35)"
                  : selecionada
                    ? "rgba(29, 78, 216, 0.18)"
                    : "rgba(29, 78, 216, 0.06)",
                border: emHover || selecionada ? "1px solid var(--cor-destaque)" : "1px dashed rgba(29, 78, 216, 0.35)",
                boxSizing: "border-box",
                cursor: "pointer",
                pointerEvents: "auto",
              }}
            />
          );
        })
      )}
    </>
  );
}
