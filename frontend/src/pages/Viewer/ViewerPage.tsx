import * as pdfjsLib from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiGet } from "@/services/api/client";
import type { Desenho } from "@/types";

// Precisa apontar para o worker explicitamente - sem isso, o pdf.js
// tenta resolver via CDN por padrao, o que falha em ambiente offline.
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

/**
 * Visualizador de um desenho: renderiza o PDF direto no navegador via
 * PDF.js (canvas), sem nenhuma camada do backend envolvida na
 * renderizacao - o backend so serve os bytes do arquivo.
 */
export function ViewerPage() {
  const { id } = useParams<{ id: string }>();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const documentoRef = useRef<PDFDocumentProxy | null>(null);

  const [desenho, setDesenho] = useState<Desenho | null>(null);
  const [numPaginas, setNumPaginas] = useState(0);
  const [paginaAtual, setPaginaAtual] = useState(1);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Desenho[]>("/desenhos")
      .then((lista) => setDesenho(lista.find((item) => String(item.id) === id) ?? null))
      .catch(() => {
        // Nao critico: o cabecalho so perde codigo/cliente, o PDF carrega
        // independentemente disso.
      });
  }, [id]);

  useEffect(() => {
    let cancelado = false;
    setErro(null);

    pdfjsLib
      .getDocument({ url: `/api/v1/desenhos/${id}/pdf` })
      .promise.then((documento) => {
        if (cancelado) return;
        documentoRef.current = documento;
        setNumPaginas(documento.numPages);
        setPaginaAtual(1);
      })
      .catch(() => {
        if (!cancelado) setErro("Não foi possível carregar o PDF deste desenho.");
      });

    return () => {
      cancelado = true;
    };
  }, [id]);

  useEffect(() => {
    const documento = documentoRef.current;
    const canvas = canvasRef.current;
    if (!documento || !canvas || numPaginas === 0) {
      return;
    }

    let cancelado = false;
    documento.getPage(paginaAtual).then(async (pagina) => {
      if (cancelado) return;
      const viewport = pagina.getViewport({ scale: 1.5 });
      const contexto = canvas.getContext("2d");
      if (!contexto) return;

      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await pagina.render({ canvasContext: contexto, viewport, canvas }).promise;
    });

    return () => {
      cancelado = true;
    };
  }, [paginaAtual, numPaginas]);

  return (
    <div>
      <p style={{ marginBottom: 16 }}>
        <Link to="/">← Voltar para a lista</Link>
      </p>

      <h1 style={{ marginBottom: 4 }}>{desenho?.codigo_interno ?? `Desenho #${id}`}</h1>
      {desenho?.cliente && (
        <p style={{ color: "#6b7280", marginBottom: 16 }}>{desenho.cliente}</p>
      )}

      {erro && <p style={{ color: "#b91c1c" }}>{erro}</p>}

      {!erro && numPaginas === 0 && <p style={{ color: "#6b7280" }}>Carregando PDF…</p>}

      {numPaginas > 1 && (
        <div style={{ marginBottom: 12, display: "flex", gap: 12, alignItems: "center" }}>
          <button
            type="button"
            disabled={paginaAtual <= 1}
            onClick={() => setPaginaAtual((atual) => atual - 1)}
          >
            ← Anterior
          </button>
          <span style={{ fontSize: 14 }}>
            Página {paginaAtual} de {numPaginas}
          </span>
          <button
            type="button"
            disabled={paginaAtual >= numPaginas}
            onClick={() => setPaginaAtual((atual) => atual + 1)}
          >
            Próxima →
          </button>
        </div>
      )}

      <canvas
        ref={canvasRef}
        style={{ border: "1px solid #e2e4e8", maxWidth: "100%" }}
      />
    </div>
  );
}
