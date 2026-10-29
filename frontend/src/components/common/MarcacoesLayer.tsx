import { useState } from "react";
import type { Marcacao, PontoRelativo, TipoMarcacao } from "@/types";

export type ModoMarcacao = "grifo" | "rabisco" | "selecionar" | null;

interface MarcacoesLayerProps {
  marcacoes: Marcacao[];
  pagina: number;
  tamanhoContainer: { largura: number; altura: number };
  /** null = nao esta desenhando nem selecionando (ex: movendo a caixa do carimbo) - a camada fica so visual, sem capturar clique/arrasto. */
  modo: ModoMarcacao;
  /** Espessura usada para a proxima marcacao desenhada (grifo/rabisco). */
  espessura: number;
  /** So tem efeito com modo="rabisco": forca uma reta (inicio + posicao
   * atual, igual grifo) em vez do traco livre ponto-a-ponto. Pedido do
   * Vinicius (2026-08-28) - as vezes o risco precisa ficar reto, nao
   * abstrato, mas ainda com a cor/estilo solido do rabisco (nao do
   * grifo, que e translucido/marca-texto). */
  rabiscoLinhaReta: boolean;
  selecionadaId: number | null;
  onCriar: (marcacao: Omit<Marcacao, "id" | "desenho_id">) => void;
  onSelecionar: (id: number | null) => void;
}

const ESTILO_POR_TIPO: Record<TipoMarcacao, { cor: string; opacidade: number }> = {
  grifo: { cor: "#6b7280", opacidade: 0.4 },
  rabisco: { cor: "#dc2626", opacidade: 1 },
};

const COR_SELECAO = "#2563eb";
// Distancia minima entre pontos consecutivos do rabisco (px na tela) -
// sem isso, um traço lento gera centenas de pontos quase identicos.
const DISTANCIA_MINIMA_PONTO_PX = 3;

function limitar01(valor: number): number {
  return Math.min(1, Math.max(0, valor));
}

function pontosParaAtributo(pontos: PontoRelativo[], tamanho: { largura: number; altura: number }): string {
  return pontos.map((ponto) => `${ponto.x * tamanho.largura},${ponto.y * tamanho.altura}`).join(" ");
}

/**
 * Camada de desenho/visualizacao de grifos e rabiscos sobre a pagina
 * atual do PDF. Componente "burro" (estilo EditableBox): nao persiste
 * nada sozinho, so relata pontos criados via onCriar - quem guarda o
 * estado (local por enquanto; via API na Etapa C) e o ViewerPage.
 *
 * Espessura fica em pixels de tela aqui (nao pontos PDF) - a conversao
 * pra unidade fisica do PDF acontece so na hora de persistir/gravar
 * (Etapa C), do mesmo jeito que a previa do carimbo tambem trabalha em
 * pixels e so vira pontos PDF no backend.
 */
export function MarcacoesLayer({
  marcacoes,
  pagina,
  tamanhoContainer,
  modo,
  espessura,
  rabiscoLinhaReta,
  selecionadaId,
  onCriar,
  onSelecionar,
}: MarcacoesLayerProps) {
  const [pontosEmDesenho, setPontosEmDesenho] = useState<PontoRelativo[] | null>(null);

  const desenhando = modo === "grifo" || modo === "rabisco";

  function paraRelativo(evento: React.PointerEvent<SVGSVGElement>): PontoRelativo | null {
    const rect = evento.currentTarget.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return null;
    return {
      x: limitar01((evento.clientX - rect.left) / rect.width),
      y: limitar01((evento.clientY - rect.top) / rect.height),
    };
  }

  function aoIniciarDesenho(evento: React.PointerEvent<SVGSVGElement>) {
    if (!desenhando) return;
    const ponto = paraRelativo(evento);
    if (!ponto) return;
    evento.currentTarget.setPointerCapture(evento.pointerId);
    setPontosEmDesenho([ponto]);
  }

  function aoMoverDesenho(evento: React.PointerEvent<SVGSVGElement>) {
    if (!desenhando || !pontosEmDesenho) return;
    const ponto = paraRelativo(evento);
    if (!ponto) return;

    if (modo === "grifo" || (modo === "rabisco" && rabiscoLinhaReta)) {
      // Reta: so guarda inicio e posicao atual (grifo sempre e assim;
      // rabisco so quando "Linha reta" estiver ativado - ver rabiscoLinhaReta).
      setPontosEmDesenho([pontosEmDesenho[0], ponto]);
      return;
    }

    const ultimo = pontosEmDesenho[pontosEmDesenho.length - 1];
    const distanciaPx = Math.hypot(
      (ponto.x - ultimo.x) * tamanhoContainer.largura,
      (ponto.y - ultimo.y) * tamanhoContainer.altura
    );
    if (distanciaPx < DISTANCIA_MINIMA_PONTO_PX) return;
    setPontosEmDesenho([...pontosEmDesenho, ponto]);
  }

  function aoTerminarDesenho() {
    if (!desenhando || !pontosEmDesenho) return;
    if (pontosEmDesenho.length >= 2 && modo) {
      onCriar({ pagina, tipo: modo, pontos: pontosEmDesenho, espessura });
    }
    setPontosEmDesenho(null);
  }

  const marcacoesDaPagina = marcacoes.filter((marcacao) => marcacao.pagina === pagina);

  return (
    <svg
      width={tamanhoContainer.largura}
      height={tamanhoContainer.altura}
      style={{
        position: "absolute",
        inset: 0,
        // So captura ponteiro no modo certo: desenhando (grifo/rabisco)
        // ou selecionando - no modo "mover" (ou nenhum), os cliques tem
        // que atravessar pra caixa do carimbo por baixo.
        pointerEvents: desenhando ? "auto" : "none",
        cursor: desenhando ? "crosshair" : "default",
      }}
      onPointerDown={aoIniciarDesenho}
      onPointerMove={aoMoverDesenho}
      onPointerUp={aoTerminarDesenho}
      onPointerCancel={aoTerminarDesenho}
    >
      {/* Modo selecionar: clique fora de qualquer traco desmarca. Fica
          ANTES dos tracos no DOM (embaixo no empilhamento) de proposito -
          senao, cobrindo a area toda, ela intercepta o clique antes dele
          chegar num <polyline> por cima. */}
      {modo === "selecionar" && (
        <rect
          x={0}
          y={0}
          width={tamanhoContainer.largura}
          height={tamanhoContainer.altura}
          fill="transparent"
          style={{ pointerEvents: "fill" }}
          onPointerDown={() => onSelecionar(null)}
        />
      )}

      {marcacoesDaPagina.map((marcacao) => {
        const selecionada = marcacao.id === selecionadaId;
        const estilo = ESTILO_POR_TIPO[marcacao.tipo];
        return (
          <polyline
            key={marcacao.id}
            points={pontosParaAtributo(marcacao.pontos, tamanhoContainer)}
            fill="none"
            stroke={selecionada ? COR_SELECAO : estilo.cor}
            strokeOpacity={selecionada ? 0.85 : estilo.opacidade}
            strokeWidth={marcacao.espessura}
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{
              pointerEvents: modo === "selecionar" ? "stroke" : "none",
              cursor: modo === "selecionar" ? "pointer" : "default",
            }}
            onPointerDown={(evento) => {
              if (modo !== "selecionar") return;
              evento.stopPropagation();
              onSelecionar(marcacao.id);
            }}
          />
        );
      })}

      {pontosEmDesenho && (modo === "grifo" || modo === "rabisco") && (
        <polyline
          points={pontosParaAtributo(pontosEmDesenho, tamanhoContainer)}
          fill="none"
          stroke={ESTILO_POR_TIPO[modo].cor}
          strokeOpacity={ESTILO_POR_TIPO[modo].opacidade}
          strokeWidth={espessura}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}
    </svg>
  );
}
