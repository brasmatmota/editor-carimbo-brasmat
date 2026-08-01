import * as pdfjsLib from "pdfjs-dist";
import type { PDFDocumentProxy, RenderTask } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { type CaixaRelativa, EditableBox } from "@/components/common/EditableBox";
import { apiGet, apiGetBlob, apiPost, apiPostJsonBlob, apiPut, ApiError } from "@/services/api/client";
import type { Desenho, Layout } from "@/types";

// Precisa apontar para o worker explicitamente - sem isso, o pdf.js
// tenta resolver via CDN por padrao, o que falha em ambiente offline.
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

// Posicao/tamanho padrao antes de existir uma IA de sugestao (Etapa 8) ou
// um layout salvo: so um ponto de partida razoavel para o usuario ajustar.
const CAIXA_PADRAO: CaixaRelativa = { x: 0.65, y: 0.05, largura: 0.3, altura: 0.15 };

/**
 * Visualizador de um desenho: renderiza o PDF via PDF.js (canvas) e
 * sobrepoe a caixa editavel do carimbo. Enquanto nao houver layout
 * salvo, a caixa acompanha a pagina atual; depois de salva, fica presa
 * a pagina em que foi salva (tecnicamente ela poderia estar em uma
 * pagina so, ou repetir - assumimos uma so por enquanto).
 */
export function ViewerPage() {
  const { id } = useParams<{ id: string }>();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const documentoRef = useRef<PDFDocumentProxy | null>(null);
  const previaCanvasRef = useRef<HTMLCanvasElement>(null);
  // pdf.js so aceita um render() por vez por pagina - sem cancelar o
  // anterior explicitamente antes de iniciar outro, os dois travam para
  // sempre (nunca resolvem nem rejeitam). Guarda a task em andamento
  // para poder cancelar quando um novo ciclo de previa comeca.
  const previaRenderTaskRef = useRef<RenderTask | null>(null);

  const [desenho, setDesenho] = useState<Desenho | null>(null);
  const [numPaginas, setNumPaginas] = useState(0);
  const [paginaAtual, setPaginaAtual] = useState(1);
  const [erro, setErro] = useState<string | null>(null);

  const [layoutSalvo, setLayoutSalvo] = useState<Layout | null>(null);
  const [caixa, setCaixa] = useState<CaixaRelativa>(CAIXA_PADRAO);
  const [salvando, setSalvando] = useState(false);
  const [mensagemSalvar, setMensagemSalvar] = useState<string | null>(null);

  const [gravando, setGravando] = useState(false);
  const [mensagemGravar, setMensagemGravar] = useState<string | null>(null);
  const [verGerado, setVerGerado] = useState(false);

  const [gerandoPrevia, setGerandoPrevia] = useState(false);
  const [erroPrevia, setErroPrevia] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Desenho[]>("/desenhos")
      .then((lista) => {
        const encontrado = lista.find((item) => String(item.id) === id) ?? null;
        setDesenho(encontrado);
        // Se ja foi carimbado, mostra direto o resultado gravado - assim
        // o usuario ve de cara "ja foi feito, foi aqui" em vez de cair na
        // pagina original com a caixa, arriscando gravar de novo em
        // outro lugar por engano.
        if (encontrado?.carimbado) {
          setVerGerado(true);
        }
      })
      .catch(() => {
        // Nao critico: o cabecalho so perde codigo/cliente, o PDF carrega
        // independentemente disso.
      });

    apiGet<Layout | null>(`/desenhos/${id}/layout`)
      .then((layout) => {
        setLayoutSalvo(layout);
        if (layout) {
          setCaixa({ x: layout.x, y: layout.y, largura: layout.largura, altura: layout.altura });
        }
      })
      .catch(() => {
        // Sem layout salvo ainda ou backend indisponivel: fica no padrao.
      });
  }, [id]);

  useEffect(() => {
    let cancelado = false;
    setErro(null);
    setNumPaginas(0);

    const caminho = verGerado ? "pdf-gerado" : "pdf";
    // Busca via apiGetBlob (nao pdfjsLib.getDocument({url})) porque essa
    // rota exige o header Authorization - um fetch feito internamente
    // pelo pdfjs, fora do nosso client.ts, nao levaria o token.
    apiGetBlob(`/desenhos/${id}/${caminho}`)
      .then((blob) => blob.arrayBuffer())
      .then((buffer) => pdfjsLib.getDocument({ data: buffer }).promise)
      .then((documento) => {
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
  }, [id, verGerado]);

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

  const paginaDoCarimbo = layoutSalvo?.pagina ?? paginaAtual;
  const mostrarCaixa = !verGerado && numPaginas > 0 && paginaAtual === paginaDoCarimbo;

  // Previa ao vivo: gera o carimbo de verdade (mesmo services/pdf do
  // backend) na posicao atual da caixa, sem gravar nada - so pra o
  // usuario ver como vai ficar antes de se comprometer com "Gravar
  // carimbo". Com debounce (600ms) porque cada chamada refaz o PDF de
  // verdade no backend - nao da pra rodar a cada pixel arrastado.
  useEffect(() => {
    if (!mostrarCaixa) {
      return;
    }

    let cancelado = false;
    setGerandoPrevia(true);
    setErroPrevia(null);

    const temporizador = setTimeout(() => {
      apiPostJsonBlob(`/desenhos/${id}/preview`, { pagina: paginaAtual, ...caixa })
        .then((blob) => blob.arrayBuffer())
        .then((buffer) => pdfjsLib.getDocument({ data: buffer }).promise)
        .then((documento) => documento.getPage(paginaAtual))
        .then((pagina) => {
          if (cancelado) return;
          const canvas = previaCanvasRef.current;
          const contexto = canvas?.getContext("2d");
          if (!canvas || !contexto) return;

          // Cancela a renderizacao anterior (se ainda estiver rolando)
          // antes de iniciar outra - o pdf.js nao aceita dois render()
          // simultaneos na mesma pagina.
          previaRenderTaskRef.current?.cancel();

          const viewport = pagina.getViewport({ scale: 1.2 });
          canvas.width = viewport.width;
          canvas.height = viewport.height;
          const task = pagina.render({ canvasContext: contexto, viewport, canvas });
          previaRenderTaskRef.current = task;
          return task.promise;
        })
        .catch((erro) => {
          // RenderingCancelledException e esperado quando cancelamos de
          // proposito acima - nao e uma falha real, ignora silenciosamente.
          if (cancelado || erro?.name === "RenderingCancelledException") return;
          setErroPrevia("Não foi possível gerar a prévia.");
        })
        .finally(() => {
          if (!cancelado) setGerandoPrevia(false);
        });
    }, 600);

    return () => {
      cancelado = true;
      clearTimeout(temporizador);
    };
  }, [id, caixa, paginaAtual, mostrarCaixa]);

  async function salvarPosicao() {
    setSalvando(true);
    setMensagemSalvar(null);
    try {
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, {
        pagina: paginaAtual,
        ...caixa,
      });
      setLayoutSalvo(layout);
      setMensagemSalvar("Posição salva.");
    } catch (erro) {
      setMensagemSalvar(erro instanceof ApiError ? erro.message : "Falha ao salvar a posição.");
    } finally {
      setSalvando(false);
    }
  }

  function cancelarEdicao() {
    setCaixa(layoutSalvo ? { ...layoutSalvo } : CAIXA_PADRAO);
    setMensagemSalvar(null);
  }

  async function baixarPdfGerado() {
    // Blob + link temporario (nao <a href> direto) porque a rota exige
    // o header Authorization - ver comentario no useEffect de carregar o PDF.
    const blob = await apiGetBlob(`/desenhos/${id}/pdf-gerado`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = desenho?.nome_arquivo_pdf ?? "desenho.pdf";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function gravarCarimbo() {
    setGravando(true);
    setMensagemGravar(null);
    try {
      // Sempre salva a posicao atual antes de gravar - sem isso, mover a
      // caixa e gravar direto (sem clicar em "Salvar posição" primeiro)
      // desenhava o carimbo no ultimo layout salvo, nao no que estava
      // sendo mostrado na tela.
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, {
        pagina: paginaAtual,
        ...caixa,
      });
      setLayoutSalvo(layout);

      const atualizado = await apiPost<Desenho>(`/desenhos/${id}/gravar`);
      setDesenho(atualizado);
      setMensagemGravar("Carimbo gravado.");
      setVerGerado(true);
    } catch (erro) {
      setMensagemGravar(erro instanceof ApiError ? erro.message : "Falha ao gravar o carimbo.");
    } finally {
      setGravando(false);
    }
  }

  return (
    <div>
      <p style={{ marginBottom: 16 }}>
        <Link to="/">← Voltar para a lista</Link>
      </p>

      <h1 style={{ marginBottom: 4 }}>{desenho?.codigo_interno ?? `Desenho #${id}`}</h1>
      {desenho?.cliente && (
        <p style={{ color: "#6b7280", marginBottom: 16 }}>{desenho.cliente}</p>
      )}
      {verGerado && (
        <p style={{ color: "#15803d", fontSize: 13, marginBottom: 12 }}>
          Mostrando o PDF já carimbado.
        </p>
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

      <div style={{ display: "flex", gap: 24, flexWrap: "wrap", alignItems: "flex-start" }}>
        <div ref={containerRef} style={{ position: "relative", display: "inline-block" }}>
          <canvas ref={canvasRef} style={{ border: "1px solid #e2e4e8", maxWidth: "100%" }} />
          {mostrarCaixa && (
            <EditableBox
              value={caixa}
              onChange={setCaixa}
              containerRef={containerRef}
            />
          )}
        </div>

        {mostrarCaixa && (
          <div style={{ minWidth: 200 }}>
            <p style={{ fontSize: 13, color: "#6b7280", marginBottom: 8 }}>
              Prévia do carimbo {gerandoPrevia && "(atualizando…)"}
            </p>
            {erroPrevia ? (
              <p style={{ fontSize: 13, color: "#b91c1c" }}>{erroPrevia}</p>
            ) : (
              <canvas
                ref={previaCanvasRef}
                style={{
                  border: "1px solid #e2e4e8",
                  maxWidth: "100%",
                  opacity: gerandoPrevia ? 0.5 : 1,
                }}
              />
            )}
          </div>
        )}
      </div>

      {mostrarCaixa && (
        <div style={{ marginTop: 16, display: "flex", gap: 12, alignItems: "center" }}>
          <button type="button" onClick={() => void salvarPosicao()} disabled={salvando}>
            {salvando ? "Salvando…" : "Salvar posição"}
          </button>
          <button type="button" onClick={cancelarEdicao} disabled={salvando}>
            Cancelar
          </button>
          {mensagemSalvar && <span style={{ fontSize: 13 }}>{mensagemSalvar}</span>}
        </div>
      )}

      {layoutSalvo && (
        <div style={{ marginTop: 12, display: "flex", gap: 12, alignItems: "center" }}>
          <button type="button" onClick={() => void gravarCarimbo()} disabled={gravando}>
            {gravando ? "Gravando…" : "Gravar carimbo"}
          </button>
          {mensagemGravar && <span style={{ fontSize: 13 }}>{mensagemGravar}</span>}
          {desenho?.carimbado && (
            <button type="button" onClick={() => setVerGerado((atual) => !atual)}>
              {verGerado ? "Ver original" : "Ver PDF carimbado"}
            </button>
          )}
          {desenho?.carimbado && (
            // Baixa via blob (nao <a href> direto) porque a rota exige o
            // header Authorization. O download em si (nao target="_blank")
            // continua evitando que o navegador tente renderizar o PDF no
            // visualizador nativo dele - isso ja causou tela preta com
            // PyMuPDF em producao (ver 8fad30f). Forcando o download, o
            // usuario abre com o app de PDF padrao do sistema, que
            // imprime o arquivo de verdade.
            <button type="button" onClick={() => void baixarPdfGerado()} style={{ fontSize: 13 }}>
              Baixar PDF (para imprimir)
            </button>
          )}
        </div>
      )}
    </div>
  );
}
