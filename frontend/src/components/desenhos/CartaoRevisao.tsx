import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CamposCarimbo } from "@/components/common/CamposCarimbo";
import { AvisoRecarimbo } from "@/components/desenhos/AvisoRecarimbo";
import { BadgeEntrega } from "@/components/desenhos/BadgeEntrega";
import { apiGetBlob } from "@/services/api/client";
import type { PosicaoCarimbo } from "@/services/stamp/aprovacaoEmLote";
import { calcularLayoutCarimbo, camposDoDesenho } from "@/services/stamp/layoutPreview";
import type { Desenho } from "@/types";
import { criarFilaLimitada } from "@/utils/filaLimitada";
import { rotacaoNaTela } from "@/utils/rotacao";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

// Largura da miniatura em pixels reais: nítida o bastante para conferir o
// carimbo sem pesar como a página inteira.
const LARGURA_MINIATURA_PX = 640;
const carregarMiniatura = criarFilaLimitada(3);

const ROTULO_ORIGEM: Record<PosicaoCarimbo["origem"], string> = {
  salvo: "Posição salva",
  parecido: "Igual a desenho anterior",
  historico: "Igual ao site antigo - confira",
  visao: "Posição automática - confira",
};

interface CartaoRevisaoProps {
  desenho: Desenho;
  /** undefined = ainda buscando; null = o sistema não achou uma posição. */
  posicao: PosicaoCarimbo | null | undefined;
  marcado: boolean;
  erro?: string;
  gravando: boolean;
  onAlternar: () => void;
  /** Avisado quando o desenho está na tela: só o que foi visto pode ser aprovado. */
  onMiniaturaPronta: () => void;
}

/** Um desenho da revisão em grade: miniatura com o carimbo por cima, do
 * jeito que vai ser gravado, e a opção de tirar da aprovação ou ajustar. */
export function CartaoRevisao({ desenho, posicao, marcado, erro, gravando, onAlternar, onMiniaturaPronta }: CartaoRevisaoProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const areaRef = useRef<HTMLDivElement>(null);
  const [pagina, setPagina] = useState<{ largura: number; altura: number } | null>(null);
  const [falhaMiniatura, setFalhaMiniatura] = useState(false);
  const [larguraExibida, setLarguraExibida] = useState(0);

  const numeroPagina = posicao?.pagina ?? 1;
  const rotacao = posicao?.rotacao_desenho ?? 0;
  const posicaoDefinida = posicao !== undefined;

  useEffect(() => {
    if (!posicaoDefinida) return;
    let cancelado = false;
    setFalhaMiniatura(false);

    void carregarMiniatura(async () => {
      if (cancelado) return;
      const blob = await apiGetBlob(`/desenhos/${desenho.id}/pdf`);
      const tarefaDocumento = pdfjsLib.getDocument({ data: await blob.arrayBuffer() });
      try {
        const documento = await tarefaDocumento.promise;
        const paginaPdf = await documento.getPage(numeroPagina);
        // Mesma rotação do editor e do PDF gravado (ver rotacaoNaTela).
        const rotacaoExibida = rotacaoNaTela(paginaPdf.rotate, rotacao);
        const base = paginaPdf.getViewport({ scale: 1, rotation: rotacaoExibida });
        const viewport = paginaPdf.getViewport({ scale: LARGURA_MINIATURA_PX / base.width, rotation: rotacaoExibida });
        const canvas = canvasRef.current;
        const contexto = canvas?.getContext("2d");
        if (cancelado || !canvas || !contexto) return;
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        await paginaPdf.render({ canvasContext: contexto, viewport, canvas }).promise;
        if (!cancelado) {
          setPagina({ largura: base.width, altura: base.height });
          onMiniaturaPronta();
        }
      } finally {
        // Sem isso, dezenas de PDFs abertos estouram a memória da aba.
        void tarefaDocumento.destroy();
      }
    }).catch(() => {
      if (!cancelado) setFalhaMiniatura(true);
    });

    return () => {
      cancelado = true;
    };
  }, [desenho.id, numeroPagina, rotacao, posicaoDefinida]);

  useEffect(() => {
    const area = areaRef.current;
    if (!area) return;
    const observador = new ResizeObserver(() => setLarguraExibida(area.getBoundingClientRect().width));
    observador.observe(area);
    return () => observador.disconnect();
  }, []);

  const podeAprovar = Boolean(posicao) && pagina !== null && !falhaMiniatura;

  return (
    <div
      className="card"
      style={{
        padding: 12,
        display: "flex",
        flexDirection: "column",
        gap: 8,
        outline: erro ? "2px solid var(--cor-alerta)" : marcado && podeAprovar ? "2px solid var(--cor-destaque)" : "none",
        opacity: gravando ? 0.6 : 1,
      }}
    >
      <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 14, cursor: podeAprovar ? "pointer" : "default" }}>
        <input type="checkbox" checked={marcado && podeAprovar} disabled={!podeAprovar || gravando} onChange={onAlternar} />
        <strong style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {desenho.codigo_interno}
        </strong>
      </label>
      <p style={{ margin: 0, fontSize: 12, color: "var(--cor-texto-fraco)", display: "flex", gap: 8, flexWrap: "wrap" }}>
        <span>{desenho.cliente ?? "Cliente não informado"}</span>
        <span>· Entrega <BadgeEntrega entrega={desenho.entrega} /></span>
      </p>
      <AvisoRecarimbo motivo={desenho.motivo_recarimbo} />

      {/* Fundo sempre branco: a miniatura mostra a folha, também no tema escuro. */}
      <div ref={areaRef} style={{ position: "relative", background: "#fff", border: "1px solid var(--cor-borda)", borderRadius: 8, overflow: "hidden", minHeight: 160 }}>
        <canvas ref={canvasRef} style={{ display: "block", width: "100%", height: "auto" }} />
        {pagina && posicao && larguraExibida > 0 && (
          <PreviaNaMiniatura desenho={desenho} posicao={posicao} pagina={pagina} fator={larguraExibida / pagina.largura} />
        )}
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, minHeight: 28 }}>
        <span style={{ flex: 1, color: posicao?.origem === "visao" || posicao?.origem === "historico" || posicao === null ? "var(--cor-aviso)" : "var(--cor-texto-fraco)" }}>
          {posicao === undefined ? "Buscando posição…" : posicao ? ROTULO_ORIGEM[posicao.origem] : "Sem posição - abra para posicionar"}
        </span>
        <Link to={`/desenhos/${desenho.id}`} state={{ deRevisao: true }}>
          Ajustar
        </Link>
      </div>
      {falhaMiniatura && <p className="texto-alerta" style={{ margin: 0, fontSize: 12 }}>Não foi possível abrir este desenho.</p>}
      {erro && <p className="texto-alerta" style={{ margin: 0, fontSize: 12 }}>{erro}</p>}
    </div>
  );
}

interface PreviaNaMiniaturaProps {
  desenho: Desenho;
  posicao: PosicaoCarimbo;
  pagina: { largura: number; altura: number };
  /** Pixels de tela por ponto PDF. */
  fator: number;
}

/** Calcula o texto em pontos PDF (a unidade do carimbo de verdade) e só
 * reduz na tela: calcular no tamanho da miniatura escolheria outra fonte
 * e outras colunas, e a prévia deixaria de mostrar o carimbo real. */
function PreviaNaMiniatura({ desenho, posicao, pagina, fator }: PreviaNaMiniaturaProps) {
  const largura = pagina.largura * posicao.largura;
  const altura = pagina.altura * posicao.altura;
  const { campos } = calcularLayoutCarimbo(camposDoDesenho(desenho), largura, altura, posicao.alinhamento, posicao.posicao_rodape);

  return (
    <div
      style={{
        position: "absolute",
        left: `${posicao.x * 100}%`,
        top: `${posicao.y * 100}%`,
        width: largura,
        height: altura,
        transformOrigin: "top left",
        transform: `scale(${fator}) rotate(${posicao.rotacao}deg)`,
        outline: `${1.5 / fator}px solid #16a34a`,
        backgroundColor: posicao.fundo_branco ? "#fff" : "rgba(22, 163, 74, 0.08)",
        overflow: "hidden",
        pointerEvents: "none",
      }}
    >
      <CamposCarimbo campos={campos} larguraCaixa={largura} alturaCaixa={altura} alinhamento={posicao.alinhamento} />
    </div>
  );
}
