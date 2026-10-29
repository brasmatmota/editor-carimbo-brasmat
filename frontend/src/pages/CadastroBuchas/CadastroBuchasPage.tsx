import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  DadosPedidoCampos,
  type DadosPedidoEdicao,
  dadosPedidoVazio,
} from "@/components/buchas/DadosPedidoCampos";
import {
  LinhaBuchaCampos,
  type LinhaBuchaEdicao,
  linhaValida,
  linhaVazia,
  paraNumero,
} from "@/components/buchas/LinhaBuchaCampos";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiGet, apiPostJson, ApiError, apiUpload } from "@/services/api/client";
import type { Desenho, EspecificacaoBuchaEntrada, InterpretacaoPedido, ItemPedidoBucha } from "@/types";

/**
 * Cadastro de buchas/blanks a partir do PDF de pedido do cliente
 * (Etapa 11). O sistema lê o que dá do PDF (dimensões, grade, nº do
 * pedido, cliente, e por item quantidade/entrega/código); o usuário
 * completa o que faltar — em geral só a OS — e confirma bruto/blank.
 * "Gerar fichas" gera a ficha de cada uma e já grava o carimbo.
 *
 * Não depende da planilha do ERP: cria o desenho direto por (código
 * interno, pedido). Se o item já estiver na fila, dá pra vinculá-lo.
 */
interface LinhaCadastro {
  dados: DadosPedidoEdicao;
  edicao: LinhaBuchaEdicao;
  desenhoId: number | "";
}

function linhaDoItem(item: ItemPedidoBucha, cabecalho: InterpretacaoPedido): LinhaCadastro {
  const nb = (n: number | null) => (n == null ? "" : String(n).replace(".", ","));
  return {
    dados: {
      ...dadosPedidoVazio(),
      codigo_interno: item.codigo_cliente ?? "",
      pedido: cabecalho.pedido ?? "",
      item: item.item,
      quantidade: nb(item.quantidade),
      cliente: cabecalho.cliente ?? "",
      entrega: item.entrega ?? "",
    },
    edicao: {
      ...linhaVazia(),
      descricao_cliente: item.descricao,
      grade: item.grade,
      diametro_externo: nb(item.externo),
      diametro_interno: nb(item.interno),
      comprimento: nb(item.comprimento),
    },
    desenhoId: "",
  };
}

function linhaEmBranco(): LinhaCadastro {
  return { dados: dadosPedidoVazio(), edicao: linhaVazia(), desenhoId: "" };
}

export function CadastroBuchasPage() {
  const navigate = useNavigate();

  const [pdfNome, setPdfNome] = useState<string | null>(null);
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [temTexto, setTemTexto] = useState(true);
  const [pendentes, setPendentes] = useState<Desenho[]>([]);
  const [linhas, setLinhas] = useState<LinhaCadastro[]>([]);

  const [interpretando, setInterpretando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => () => { if (pdfUrl) URL.revokeObjectURL(pdfUrl); }, [pdfUrl]);

  async function interpretarPedido(files: FileList) {
    const arquivo = files[0];
    if (!arquivo) return;
    setInterpretando(true);
    setErro(null);
    try {
      const formData = new FormData();
      formData.append("arquivo_pdf", arquivo);
      const [resultado, fila] = await Promise.all([
        apiUpload<InterpretacaoPedido>("/buchas/interpretar-pedido", formData),
        apiGet<Desenho[]>("/buchas/pendentes").catch(() => [] as Desenho[]),
      ]);

      setPdfNome(resultado.pedido_pdf_nome);
      setPdfUrl((antigo) => { if (antigo) URL.revokeObjectURL(antigo); return URL.createObjectURL(arquivo); });
      setTemTexto(resultado.tem_texto);
      setPendentes(fila);
      setLinhas(
        resultado.itens.length > 0
          ? resultado.itens.map((item) => linhaDoItem(item, resultado))
          : [linhaEmBranco()],
      );
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : "Falha ao ler o PDF do pedido.");
    } finally {
      setInterpretando(false);
    }
  }

  function atualizarLinha(indice: number, patch: Partial<LinhaCadastro>) {
    setLinhas((atuais) => atuais.map((l, i) => (i === indice ? { ...l, ...patch } : l)));
  }

  function vincular(indice: number, desenhoId: number | "") {
    const alvo = pendentes.find((d) => d.id === desenhoId);
    atualizarLinha(indice, {
      desenhoId,
      ...(alvo
        ? {
            dados: {
              ...linhas[indice].dados,
              codigo_interno: alvo.codigo_interno,
              pedido: alvo.pedido ?? "",
              item: alvo.item ?? linhas[indice].dados.item,
              cliente: alvo.cliente ?? linhas[indice].dados.cliente,
              quantidade: alvo.quantidade != null ? String(alvo.quantidade) : linhas[indice].dados.quantidade,
              entrega: alvo.entrega ?? linhas[indice].dados.entrega,
            },
          }
        : {}),
    });
  }

  const linhaCadastroValida = (l: LinhaCadastro) =>
    linhaValida(l.edicao) && (l.desenhoId !== "" || l.dados.codigo_interno.trim() !== "");

  const podeEnviar = useMemo(
    () => linhas.length > 0 && linhas.every(linhaCadastroValida) && !enviando,
    [linhas, enviando],
  );

  async function gerarFichas() {
    setEnviando(true);
    setErro(null);
    try {
      const itens: EspecificacaoBuchaEntrada[] = linhas.map((l) => {
        const vinculado = l.desenhoId !== "";
        const t = (s: string) => s.trim() || null;
        return {
          desenho_id: vinculado ? Number(l.desenhoId) : null,
          codigo_interno: vinculado ? null : l.dados.codigo_interno.trim(),
          pedido: t(l.dados.pedido),
          item: t(l.dados.item),
          os: t(l.dados.os),
          quantidade: l.dados.quantidade.trim() ? paraNumero(l.dados.quantidade) : null,
          cliente: t(l.dados.cliente),
          entrega: l.dados.entrega || null,
          descricao_cliente: l.edicao.descricao_cliente.trim(),
          grade: l.edicao.grade.trim(),
          acabamento: l.edicao.acabamento,
          medidas_base: l.edicao.medidas_base,
          diametro_externo: paraNumero(l.edicao.diametro_externo),
          diametro_interno: paraNumero(l.edicao.diametro_interno),
          comprimento: paraNumero(l.edicao.comprimento),
          pedido_pdf_nome: pdfNome,
          observacoes: t(l.edicao.observacoes),
        };
      });
      await apiPostJson<Desenho[]>("/buchas", { itens });
      navigate("/desenhos");
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : "Falha ao gerar as fichas.");
      setEnviando(false);
    }
  }

  const mostrarPdf = pdfUrl && (!temTexto || linhas.length === 0);

  return (
    <div style={{ maxWidth: mostrarPdf ? 1180 : 820 }}>
      <p style={{ marginBottom: 16 }}>
        <Link to="/desenhos">← Voltar para a lista</Link>
      </p>
      <h1 style={{ marginBottom: 4 }}>Pedido de buchas / blanks</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 20 }}>
        Envie o PDF do pedido do cliente. O sistema lê o que consegue (medidas, nº do pedido,
        cliente, quantidade, entrega) e você completa o resto — normalmente só a OS. Ao gerar,
        a ficha de cada item já sai carimbada e vai para a fila de impressão.
      </p>

      {!pdfNome && (
        <UploadCard
          title="PDF do pedido"
          description="Um arquivo PDF do cliente, com um ou vários itens de bucha."
          accept=".pdf"
          disabled={interpretando}
          onFilesSelected={(files) => void interpretarPedido(files)}
        >
          {interpretando && <p style={{ fontSize: 13 }}>Lendo o pedido…</p>}
        </UploadCard>
      )}

      {erro && <p style={{ color: "var(--cor-alerta)", fontSize: 13, marginTop: 12 }}>{erro}</p>}

      {pdfNome && (
        <div style={{ display: "flex", gap: 24, alignItems: "flex-start" }}>
          {mostrarPdf && (
            <iframe
              title="Pedido do cliente"
              src={pdfUrl}
              style={{ width: 440, height: 640, border: "1px solid var(--cor-borda-forte)", flexShrink: 0, position: "sticky", top: 16 }}
            />
          )}

          <div style={{ flex: 1, minWidth: 0 }}>
            {!temTexto && (
              <p style={{ background: "var(--cor-aviso-fraco)", padding: 10, fontSize: 13, borderRadius: 4 }}>
                Este PDF não tem texto para ler automaticamente. Preencha os itens olhando a
                pré-visualização ao lado.
              </p>
            )}

            {linhas.map((linha, indice) => (
              <div
                key={indice}
                style={{ border: "1px solid var(--cor-borda)", borderRadius: 6, padding: 16, marginBottom: 16 }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                  <strong style={{ fontSize: 13 }}>Item {indice + 1}</strong>
                  {linhas.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setLinhas((a) => a.filter((_, i) => i !== indice))}
                      style={{ border: "none", background: "none", color: "var(--cor-alerta)", cursor: "pointer", fontSize: 13 }}
                    >
                      remover
                    </button>
                  )}
                </div>

                {pendentes.length > 0 && (
                  <div style={{ marginBottom: 12 }}>
                    <label style={{ display: "block", marginBottom: 4, fontSize: 12, color: "var(--cor-texto)" }}>
                      Já está na fila? Vincular (opcional)
                    </label>
                    <select
                      value={linha.desenhoId}
                      onChange={(e) => vincular(indice, e.target.value === "" ? "" : Number(e.target.value))}
                      style={{ width: "100%", padding: 7 }}
                    >
                      <option value="">— não, criar novo —</option>
                      {pendentes.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.codigo_interno}
                          {d.pedido ? ` · ped ${d.pedido}` : ""}
                          {d.cliente ? ` · ${d.cliente}` : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <DadosPedidoCampos
                  valor={linha.dados}
                  onChange={(dados) => atualizarLinha(indice, { dados })}
                  identidadeBloqueada={linha.desenhoId !== ""}
                />
                <div style={{ height: 12 }} />
                <LinhaBuchaCampos
                  valor={linha.edicao}
                  onChange={(edicao) => atualizarLinha(indice, { edicao })}
                />
              </div>
            ))}

            <button
              type="button"
              onClick={() => setLinhas((a) => [...a, linhaEmBranco()])}
              style={{ marginBottom: 16 }}
            >
              + adicionar item
            </button>

            <div>
              <button type="button" onClick={() => void gerarFichas()} disabled={!podeEnviar}>
                {enviando ? "Gerando fichas…" : `Gerar ${linhas.length} ficha(s) e carimbar`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
