import { type RefObject, useEffect, useState } from "react";
import type { Recorte } from "@/types";

/** "copiar"/"recortar" = arrastando pra selecionar a origem (ou colando
 * uma ja selecionada); "selecionar-recorte" = clicar num recorte ja
 * colado pra poder apaga-lo; null = ferramenta desligada (outro modo
 * ativo, ex: mover o carimbo). */
export type ModoRecorte = "copiar" | "recortar" | "selecionar-recorte";

interface RetanguloRelativo {
  x: number;
  y: number;
  largura: number;
  altura: number;
}

interface PontoRelativo {
  x: number;
  y: number;
}

interface RecortesLayerProps {
  recortes: Recorte[];
  pagina: number;
  /** Canvas onde o PDF original esta renderizado - e dali que a "foto" de
   * cada recorte (novo ou ja salvo) e tirada, nunca de um arquivo a parte. */
  canvasRef: RefObject<HTMLCanvasElement | null>;
  /** Incrementado pelo ViewerPage sempre que o canvas termina de
   * re-renderizar (troca de pagina, resize) - dispara a recaptura das
   * miniaturas dos recortes ja salvos, que dependem do que esta desenhado
   * no canvas AGORA, nao de um dado guardado. */
  canvasVersao: number;
  modo: ModoRecorte | null;
  selecionadoId: number | null;
  onCriar: (recorte: Omit<Recorte, "id" | "desenho_id">) => void;
  onSelecionar: (id: number | null) => void;
}

// Abaixo desse tamanho (fracao da pagina), um "clique" acidental sem
// arrastar de verdade nao vira uma selecao de origem - evita recortes
// de tamanho zero/minusculo por engano.
const TAMANHO_MINIMO_SELECAO = 0.015;

function limitar01(valor: number): number {
  return Math.min(1, Math.max(0, valor));
}

function normalizar(inicio: PontoRelativo, fim: PontoRelativo): RetanguloRelativo {
  return {
    x: Math.min(inicio.x, fim.x),
    y: Math.min(inicio.y, fim.y),
    largura: Math.abs(fim.x - inicio.x),
    altura: Math.abs(fim.y - inicio.y),
  };
}

/** Recorta a area do canvas (coordenadas relativas 0.0-1.0) numa imagem
 * separada, pra poder exibir a miniatura flutuante/colada sem alterar o
 * canvas original. */
function capturarImagem(canvas: HTMLCanvasElement, area: RetanguloRelativo): string {
  const sx = area.x * canvas.width;
  const sy = area.y * canvas.height;
  const sw = area.largura * canvas.width;
  const sh = area.altura * canvas.height;

  const buffer = document.createElement("canvas");
  buffer.width = Math.max(1, Math.round(sw));
  buffer.height = Math.max(1, Math.round(sh));
  const contexto = buffer.getContext("2d");
  if (!contexto) return "";
  contexto.drawImage(canvas, sx, sy, sw, sh, 0, 0, buffer.width, buffer.height);
  return buffer.toDataURL();
}

/**
 * Camada de "recortar/copiar e colar" sobre a pagina atual do PDF -
 * inspirada na selecao retangular do Paint. Fluxo em duas fases:
 *
 * 1. Arrasta um retangulo sobre a area de origem (igual grifo, ver
 *    MarcacoesLayer) - ao soltar, a area vira uma miniatura flutuante
 *    que passa a seguir o mouse.
 * 2. Clique em qualquer lugar da pagina confirma onde colar - dispara
 *    onCriar (que persiste na API, ver ViewerPage) e volta pra fase 1,
 *    pronta pra outro recorte.
 *
 * A miniatura em si NUNCA e persistida - so as coordenadas (ver
 * app/schemas/recorte.py). Por isso os recortes ja salvos (prop
 * `recortes`) sao "re-fotografados" do canvas a cada render (useEffect
 * abaixo) em vez de vir prontos do backend.
 */
export function RecortesLayer({
  recortes,
  pagina,
  canvasRef,
  canvasVersao,
  modo,
  selecionadoId,
  onCriar,
  onSelecionar,
}: RecortesLayerProps) {
  const [origemEmDesenho, setOrigemEmDesenho] = useState<{ inicio: PontoRelativo; atual: PontoRelativo } | null>(
    null
  );
  const [flutuante, setFlutuante] = useState<{
    origem: RetanguloRelativo;
    imagemUrl: string;
    posicaoAtual: PontoRelativo | null;
  } | null>(null);
  const [miniaturas, setMiniaturas] = useState<Record<number, string>>({});

  const selecionandoOrigem = modo === "copiar" || modo === "recortar";
  const ativo = selecionandoOrigem || modo === "selecionar-recorte" || flutuante !== null;

  // Recaptura as miniaturas dos recortes JA SALVOS desta pagina sempre
  // que o canvas terminar de renderizar de novo ou a lista mudar - ver
  // comentario da prop canvasVersao.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || canvas.width === 0) {
      setMiniaturas({});
      return;
    }

    const novasMiniaturas: Record<number, string> = {};
    for (const recorte of recortes) {
      if (recorte.pagina !== pagina) continue;
      novasMiniaturas[recorte.id] = capturarImagem(canvas, {
        x: recorte.origem_x,
        y: recorte.origem_y,
        largura: recorte.origem_largura,
        altura: recorte.origem_altura,
      });
    }
    setMiniaturas(novasMiniaturas);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recortes, pagina, canvasVersao]);

  // Troca de ferramenta no meio do fluxo (ex: clicou em "Mover carimbo"
  // com uma selecao flutuante pendente) cancela o que estava em
  // andamento, em vez de deixar um estado "preso" sem jeito de sair.
  useEffect(() => {
    setOrigemEmDesenho(null);
    setFlutuante(null);
  }, [modo]);

  useEffect(() => {
    if (!flutuante && !origemEmDesenho) return;
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Escape") {
        setOrigemEmDesenho(null);
        setFlutuante(null);
      }
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  }, [flutuante, origemEmDesenho]);

  function paraRelativo(evento: React.PointerEvent<HTMLDivElement>): PontoRelativo | null {
    const rect = evento.currentTarget.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return null;
    return {
      x: limitar01((evento.clientX - rect.left) / rect.width),
      y: limitar01((evento.clientY - rect.top) / rect.height),
    };
  }

  function aoPressionar(evento: React.PointerEvent<HTMLDivElement>) {
    const ponto = paraRelativo(evento);
    if (!ponto) return;

    // Fase 2: ja existe uma selecao flutuante - este clique confirma
    // onde colar (o retangulo fica centralizado no ponteiro).
    if (flutuante) {
      onCriar({
        pagina,
        origem_x: flutuante.origem.x,
        origem_y: flutuante.origem.y,
        origem_largura: flutuante.origem.largura,
        origem_altura: flutuante.origem.altura,
        destino_x: limitar01(ponto.x - flutuante.origem.largura / 2),
        destino_y: limitar01(ponto.y - flutuante.origem.altura / 2),
        apagar_origem: modo === "recortar",
      });
      setFlutuante(null);
      return;
    }

    if (selecionandoOrigem) {
      evento.currentTarget.setPointerCapture(evento.pointerId);
      setOrigemEmDesenho({ inicio: ponto, atual: ponto });
      return;
    }

    if (modo === "selecionar-recorte") {
      onSelecionar(null); // clique fora de qualquer miniatura desmarca
    }
  }

  function aoMover(evento: React.PointerEvent<HTMLDivElement>) {
    const ponto = paraRelativo(evento);
    if (!ponto) return;

    if (origemEmDesenho) {
      setOrigemEmDesenho({ ...origemEmDesenho, atual: ponto });
      return;
    }
    if (flutuante) {
      setFlutuante({ ...flutuante, posicaoAtual: ponto });
    }
  }

  function aoSoltar(evento: React.PointerEvent<HTMLDivElement>) {
    if (!origemEmDesenho) return;
    evento.currentTarget.releasePointerCapture(evento.pointerId);

    const area = normalizar(origemEmDesenho.inicio, origemEmDesenho.atual);
    setOrigemEmDesenho(null);
    if (area.largura < TAMANHO_MINIMO_SELECAO || area.altura < TAMANHO_MINIMO_SELECAO) {
      return; // clique sem arrastar de verdade - ignora
    }

    const canvas = canvasRef.current;
    if (!canvas) return;
    setFlutuante({ origem: area, imagemUrl: capturarImagem(canvas, area), posicaoAtual: null });
  }

  const recortesDaPagina = recortes.filter((recorte) => recorte.pagina === pagina);
  const retanguloEmDesenho = origemEmDesenho ? normalizar(origemEmDesenho.inicio, origemEmDesenho.atual) : null;

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        pointerEvents: ativo ? "auto" : "none",
        cursor: flutuante ? "copy" : selecionandoOrigem ? "crosshair" : "default",
      }}
      onPointerDown={aoPressionar}
      onPointerMove={aoMover}
      onPointerUp={aoSoltar}
      onPointerCancel={() => setOrigemEmDesenho(null)}
    >
      {recortesDaPagina.map((recorte) => (
        <div key={recorte.id}>
          {recorte.apagar_origem && (
            <div
              style={{
                position: "absolute",
                left: `${recorte.origem_x * 100}%`,
                top: `${recorte.origem_y * 100}%`,
                width: `${recorte.origem_largura * 100}%`,
                height: `${recorte.origem_altura * 100}%`,
                backgroundColor: "#fff",
                pointerEvents: "none",
              }}
            />
          )}
          {miniaturas[recorte.id] && (
            // eslint-disable-next-line jsx-a11y/alt-text
            <img
              src={miniaturas[recorte.id]}
              style={{
                position: "absolute",
                left: `${recorte.destino_x * 100}%`,
                top: `${recorte.destino_y * 100}%`,
                width: `${recorte.origem_largura * 100}%`,
                height: `${recorte.origem_altura * 100}%`,
                outline: recorte.id === selecionadoId ? "2px solid #2563eb" : undefined,
                pointerEvents: modo === "selecionar-recorte" ? "auto" : "none",
                cursor: modo === "selecionar-recorte" ? "pointer" : "default",
              }}
              onPointerDown={(evento) => {
                if (modo !== "selecionar-recorte") return;
                evento.stopPropagation();
                onSelecionar(recorte.id);
              }}
            />
          )}
        </div>
      ))}

      {retanguloEmDesenho && (
        <div
          style={{
            position: "absolute",
            left: `${retanguloEmDesenho.x * 100}%`,
            top: `${retanguloEmDesenho.y * 100}%`,
            width: `${retanguloEmDesenho.largura * 100}%`,
            height: `${retanguloEmDesenho.altura * 100}%`,
            border: "1px dashed #2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.1)",
            pointerEvents: "none",
          }}
        />
      )}

      {flutuante && (
        <>
          {flutuante.posicaoAtual && (
            // eslint-disable-next-line jsx-a11y/alt-text
            <img
              src={flutuante.imagemUrl}
              style={{
                position: "absolute",
                left: `${(flutuante.posicaoAtual.x - flutuante.origem.largura / 2) * 100}%`,
                top: `${(flutuante.posicaoAtual.y - flutuante.origem.altura / 2) * 100}%`,
                width: `${flutuante.origem.largura * 100}%`,
                height: `${flutuante.origem.altura * 100}%`,
                opacity: 0.85,
                outline: "1px dashed #2563eb",
                pointerEvents: "none",
              }}
            />
          )}
          <div
            style={{
              position: "absolute",
              left: 8,
              top: 8,
              fontSize: 12,
              color: "#1d4ed8",
              backgroundColor: "#fff",
              padding: "2px 8px",
              borderRadius: 4,
              pointerEvents: "none",
            }}
          >
            Clique onde quer colar (Esc cancela)
          </div>
        </>
      )}
    </div>
  );
}
