import * as pdfjsLib from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiGetBlob, apiPost, ApiError } from "@/services/api/client";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

/**
 * Impressao em lote: mescla todos os desenhos ja carimbados de uma cor
 * (ou todos, se `cor` for "todos") num unico PDF multi-pagina no
 * backend, e renderiza cada pagina aqui via PDF.js - a mesma lib ja
 * usada no ViewerPage, para evitar o bug de tela preta do visualizador
 * nativo do navegador com PDFs re-salvos pelo PyMuPDF (ver
 * ViewerPage.tsx e o commit 8fad30f). O botao "Imprimir" chama o
 * dialogo nativo do navegador (window.print), que manda todas as
 * paginas renderizadas pra impressora numa unica acao.
 */
export function ImprimirPage() {
  const { cor } = useParams<{ cor: string }>();
  const navigate = useNavigate();
  const containerRef = useRef<HTMLDivElement>(null);
  const documentoRef = useRef<PDFDocumentProxy | null>(null);

  const [numPaginas, setNumPaginas] = useState(0);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [concluindo, setConcluindo] = useState(false);
  const [erroConcluir, setErroConcluir] = useState<string | null>(null);

  useEffect(() => {
    let cancelado = false;
    setErro(null);
    setCarregando(true);
    setNumPaginas(0);

    const parametro = cor && cor !== "todos" ? `?cor=${encodeURIComponent(cor)}` : "";
    // apiGetBlob (nao pdfjsLib.getDocument({url})) porque essa rota
    // exige o header Authorization - ver mesmo comentario no ViewerPage.
    apiGetBlob(`/desenhos/imprimir${parametro}`)
      .then((blob) => blob.arrayBuffer())
      .then((buffer) => pdfjsLib.getDocument({ data: buffer }).promise)
      .then((documento) => {
        if (cancelado) return;
        documentoRef.current = documento;
        setNumPaginas(documento.numPages);
      })
      .catch(() => {
        if (!cancelado) {
          setErro(
            cor && cor !== "todos"
              ? `Nenhum desenho carimbado encontrado para a cor ${cor}.`
              : "Nenhum desenho carimbado encontrado."
          );
        }
      })
      .finally(() => {
        if (!cancelado) setCarregando(false);
      });

    return () => {
      cancelado = true;
    };
  }, [cor]);

  useEffect(() => {
    const documento = documentoRef.current;
    const container = containerRef.current;
    if (!documento || !container || numPaginas === 0) {
      return;
    }

    let cancelado = false;
    container.innerHTML = "";

    (async () => {
      for (let numero = 1; numero <= documento.numPages; numero++) {
        if (cancelado) return;
        const pagina = await documento.getPage(numero);
        const viewport = pagina.getViewport({ scale: 2 });

        const canvas = document.createElement("canvas");
        canvas.className = "pagina-impressao";
        canvas.style.display = "block";
        canvas.style.width = "100%";
        canvas.style.maxWidth = "900px";
        canvas.style.marginBottom = "16px";
        canvas.style.border = "1px solid var(--cor-borda)";
        canvas.width = viewport.width;
        canvas.height = viewport.height;

        const contexto = canvas.getContext("2d");
        if (!contexto) continue;
        await pagina.render({ canvasContext: contexto, viewport, canvas }).promise;
        if (!cancelado) container.appendChild(canvas);
      }
    })();

    return () => {
      cancelado = true;
    };
  }, [numPaginas]);

  async function concluirImpressao() {
    setConcluindo(true);
    setErroConcluir(null);
    try {
      const parametro = cor && cor !== "todos" ? `?cor=${encodeURIComponent(cor)}` : "";
      await apiPost(`/desenhos/concluir-impressao${parametro}`);
      // Sai desta tela para a lista - o grupo concluido nao aparece mais
      // aqui, evitando reimprimir por engano (ver aba "Impressos").
      navigate("/desenhos");
    } catch (erro) {
      setErroConcluir(erro instanceof ApiError ? erro.message : "Falha ao concluir a impressão.");
      setConcluindo(false);
    }
  }

  return (
    <div>
      <p className="sem-impressao" style={{ marginBottom: 16 }}>
        <Link to="/desenhos">← Voltar para a lista</Link>
      </p>

      <h1 className="sem-impressao" style={{ marginBottom: 4 }}>
        Imprimir {cor && cor !== "todos" ? `— ${cor}` : "— todos"}
      </h1>

      {carregando && (
        <p className="sem-impressao" style={{ color: "var(--cor-texto-fraco)" }}>
          Carregando…
        </p>
      )}
      {erro && (
        <p className="sem-impressao" style={{ color: "var(--cor-alerta)" }}>
          {erro}
        </p>
      )}

      {numPaginas > 0 && (
        <>
          <div
            className="sem-impressao"
            style={{ marginBottom: 16, display: "flex", gap: 12, alignItems: "center" }}
          >
            <button type="button" onClick={() => window.print()}>
              Imprimir {numPaginas} desenho(s)
            </button>
            <button type="button" onClick={() => void concluirImpressao()} disabled={concluindo}>
              {concluindo ? "Concluindo…" : "Concluir impressão"}
            </button>
            {erroConcluir && <span style={{ fontSize: 13, color: "var(--cor-alerta)" }}>{erroConcluir}</span>}
          </div>
          <div ref={containerRef} />
        </>
      )}
    </div>
  );
}
