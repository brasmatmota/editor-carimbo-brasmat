import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BotaoAtivo } from "@/components/common/BotaoAtivo";
import { AgruparImpressao } from "@/components/desenhos/AgruparImpressao";
import { DesenhosList } from "@/components/desenhos/DesenhosList";
import { PedidosCliente } from "@/components/pedidos/PedidosCliente";
import { HistoricoDesenhos } from "@/components/desenhos/HistoricoDesenhos";
import { BuscaNaPasta } from "@/components/upload/BuscaNaPasta";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiGet, apiPostJson, apiUpload, ApiError } from "@/services/api/client";
import type { Desenho, RegistroExcel } from "@/types";

type Estado = "ocioso" | "enviando" | "erro";

/**
 * Importação (planilha + PDFs) e fila de desenhos - antiga HomePage,
 * movida para /desenhos quando o Painel (Dashboard) virou a tela
 * inicial. Mesmo comportamento: enviar qualquer um dos dois dispara o
 * matching automaticamente (POST /desenhos/processar), sem botão extra.
 */
export function DesenhosPage() {
  const [estadoExcel, setEstadoExcel] = useState<Estado>("ocioso");
  const [registros, setRegistros] = useState<RegistroExcel[] | null>(null);
  const [erroExcel, setErroExcel] = useState<string | null>(null);

  const [estadoPdfs, setEstadoPdfs] = useState<Estado>("ocioso");
  const [arquivosSalvos, setArquivosSalvos] = useState<string[] | null>(null);
  const [erroPdfs, setErroPdfs] = useState<string | null>(null);

  const [processando, setProcessando] = useState(false);
  const [desenhos, setDesenhos] = useState<Desenho[] | null>(null);
  const [erroProcessamento, setErroProcessamento] = useState<string | null>(null);
  const [aba, setAba] = useState<"pendentes" | "aguardando" | "impressos">("pendentes");

  // "Desfazer importação": ids que já existiam quando a planilha foi
  // enviada - o que aparecer depois do /processar foi criado por ela.
  // null enquanto a fila não carregou (sem isso não há como saber o que
  // é novo, então o botão não aparece).
  const idsConhecidos = useRef<Set<number> | null>(null);
  const idsAntesDaPlanilha = useRef<Set<number> | null>(null);
  const [idsDaImportacao, setIdsDaImportacao] = useState<number[]>([]);
  const [desfazendo, setDesfazendo] = useState(false);
  const [faltandoVenda, setFaltandoVenda] = useState(0);

  useEffect(() => {
    if (desenhos) idsConhecidos.current = new Set(desenhos.map((desenho) => desenho.id));
  }, [desenhos]);

  // Itens da fila ainda sem desenho - é o que a busca na pasta procura,
  // tanto logo após a planilha quanto ao voltar para a tela. A chave em
  // texto mantém a mesma lista enquanto o conteúdo não muda.
  const codigosSemDesenho = (desenhos ?? [])
    .filter((desenho) => desenho.tipo !== "bucha" && !desenho.encontrado && !desenho.carimbado)
    .map((desenho) => desenho.codigo_interno);
  const chaveSemDesenho = codigosSemDesenho.join("|");
  const codigosParaBuscar = useMemo(() => codigosSemDesenho, [chaveSemDesenho]);

  useEffect(() => {
    apiGet<Desenho[]>("/desenhos")
      .then((resultado) => {
        idsConhecidos.current = new Set(resultado.map((desenho) => desenho.id));
        if (resultado.length > 0) {
          setDesenhos(resultado);
        }
      })
      .catch(() => {
        // Silencioso: se o backend estiver fora do ar, os cards de upload
        // ja vao reportar isso quando o usuario tentar enviar algo.
      });
  }, []);

  async function enviarExcel(files: FileList) {
    setEstadoExcel("enviando");
    setErroExcel(null);
    try {
      const formData = new FormData();
      formData.append("arquivo", files[0]);
      const resultado = await apiUpload<RegistroExcel[]>("/uploads/excel", formData);
      idsAntesDaPlanilha.current = idsConhecidos.current && new Set(idsConhecidos.current);
      setIdsDaImportacao([]);
      setRegistros(resultado);
      setEstadoExcel("ocioso");
    } catch (erro) {
      setErroExcel(erro instanceof ApiError ? erro.message : "Falha ao enviar a planilha.");
      setEstadoExcel("erro");
    }
  }

  async function enviarPdfs(files: File[]) {
    setEstadoPdfs("enviando");
    setErroPdfs(null);
    try {
      const formData = new FormData();
      files.forEach((arquivo) => formData.append("arquivos", arquivo));
      const resultado = await apiUpload<string[]>("/uploads/drawings", formData);
      setArquivosSalvos((anteriores) => [...(anteriores ?? []), ...resultado]);
      setEstadoPdfs("ocioso");
    } catch (erro) {
      setErroPdfs(erro instanceof ApiError ? erro.message : "Falha ao enviar os PDFs.");
      setEstadoPdfs("erro");
      throw erro;
    }
  }

  useEffect(() => {
    const houveEnvio = registros !== null || (arquivosSalvos?.length ?? 0) > 0;
    if (!houveEnvio) {
      return;
    }

    setProcessando(true);
    setErroProcessamento(null);
    // So casa com os PDFs enviados NESTA sessao - um item novo da
    // planilha nao pega mais um PDF que ja estava no bucket de antes
    // (risco de imprimir desenho desatualizado). Se nenhum PDF foi
    // enviado ainda nesta visita, manda [] e nada casa ate o usuario
    // subir o desenho atual.
    apiPostJson<Desenho[]>("/desenhos/processar", { nomes_pdfs: arquivosSalvos ?? [] })
      .then((fila) => {
        const antes = idsAntesDaPlanilha.current;
        if (antes) {
          setIdsDaImportacao(fila.filter((desenho) => !antes.has(desenho.id)).map((desenho) => desenho.id));
          idsAntesDaPlanilha.current = null;
        }
        setDesenhos(fila);
      })
      .catch((erro) => {
        setErroProcessamento(
          erro instanceof ApiError ? erro.message : "Falha ao processar os desenhos."
        );
      })
      .finally(() => setProcessando(false));
  }, [registros, arquivosSalvos]);

  function removerDaFila(ids: number[]) {
    const removidos = new Set(ids);
    setDesenhos((atuais) => atuais?.filter((desenho) => !removidos.has(desenho.id)) ?? null);
  }

  // Nunca desfaz trabalho: o que já foi carimbado ou impresso fica.
  const desfaziveis = (desenhos ?? []).filter(
    (desenho) => idsDaImportacao.includes(desenho.id) && !desenho.carimbado && !desenho.impresso
  );

  async function desfazerImportacao() {
    const confirmado = window.confirm(
      `Apagar os ${desfaziveis.length} item(ns) criados por esta planilha?\n\nItens já carimbados ou impressos não são apagados.`
    );
    if (!confirmado) return;
    setDesfazendo(true);
    try {
      const ids = desfaziveis.map((desenho) => desenho.id);
      await apiPostJson<void>("/desenhos/excluir-lote", { ids });
      removerDaFila(ids);
      setIdsDaImportacao([]);
      setRegistros(null);
    } catch (erro) {
      alert(erro instanceof ApiError ? erro.message : "Falha ao desfazer a importação.");
    } finally {
      setDesfazendo(false);
    }
  }

  // Porta de entrada do modo em sequência: o Viewer avança sozinho daqui.
  const primeiroParaCarimbar = (desenhos ?? []).find((desenho) => desenho.encontrado && !desenho.carimbado);
  const quantidadeParaCarimbar = (desenhos ?? []).filter((desenho) => desenho.encontrado && !desenho.carimbado).length;

  return (
    <div>
      <h1 style={{ marginBottom: 4 }}>Desenhos</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 24 }}>
        Envie a planilha do ERP: os desenhos são buscados na pasta e casados automaticamente.
      </p>
      {faltandoVenda > 0 && (
        <a
          href="#pedidos-cliente"
          className="card"
          style={{ display: "block", padding: "12px 16px", marginBottom: 20, color: "var(--cor-alerta)", background: "var(--cor-alerta-fraco)", fontWeight: 600, textDecoration: "none" }}
        >
          ⚠ {faltandoVenda} item(ns) de venda estão no pedido do cliente e não vieram no relatório — ver conferência
        </a>
      )}

      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <UploadCard
          title="Planilha Excel"
          description="Arquivo .xlsx exportado do ERP, com a coluna de código interno."
          accept=".xlsx,.xlsm"
          disabled={estadoExcel === "enviando"}
          onFilesSelected={(files) => void enviarExcel(files)}
        >
          {erroExcel && <p style={{ color: "var(--cor-alerta)", fontSize: 13 }}>{erroExcel}</p>}
          {registros && (
            <p style={{ fontSize: 13, display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              ✅ {registros.length} linha(s) encontrada(s).
              {desfaziveis.length > 0 && (
                <button disabled={desfazendo} onClick={() => void desfazerImportacao()} style={{ fontSize: 13 }}>
                  {desfazendo ? "Desfazendo…" : "Desfazer importação"}
                </button>
              )}
            </p>
          )}
        </UploadCard>

        <UploadCard
          title="Desenhos (PDF ou TIF)"
          description="Para o que não estiver na pasta: arquivos nomeados com o código interno."
          accept=".pdf,.tif,.tiff"
          multiple
          disabled={estadoPdfs === "enviando"}
          onFilesSelected={(files) => void enviarPdfs(Array.from(files)).catch(() => {})}
        >
          {erroPdfs && <p style={{ color: "var(--cor-alerta)", fontSize: 13 }}>{erroPdfs}</p>}
          {arquivosSalvos && arquivosSalvos.length > 0 && (
            <p style={{ fontSize: 13 }}>
              ✅ {arquivosSalvos.length} arquivo(s) enviado(s): {arquivosSalvos.join(", ")}
            </p>
          )}
        </UploadCard>
      </div>

      <BuscaNaPasta
        codigos={codigosParaBuscar}
        onEnviar={enviarPdfs}
      />

      <PedidosCliente versaoDaFila={desenhos} onFaltandoVenda={setFaltandoVenda} />

      <div style={{ marginTop: 24 }}>
        {processando && <p style={{ fontSize: 13, color: "var(--cor-texto-fraco)" }}>Processando…</p>}
        {erroProcessamento && (
          <p style={{ color: "var(--cor-alerta)", fontSize: 13 }}>{erroProcessamento}</p>
        )}
        {desenhos && (
          <>
            <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
              <BotaoAtivo ativo={aba === "pendentes"} onClick={() => setAba("pendentes")}>
                Pendentes ({desenhos.filter((desenho) => !desenho.carimbado).length})
              </BotaoAtivo>
              <BotaoAtivo ativo={aba === "aguardando"} onClick={() => setAba("aguardando")}>
                Aguardando impressão (
                {desenhos.filter((desenho) => desenho.carimbado && !desenho.impresso).length})
              </BotaoAtivo>
              <BotaoAtivo ativo={aba === "impressos"} onClick={() => setAba("impressos")}>
                Impressos
              </BotaoAtivo>
              {primeiroParaCarimbar && (
                <>
                  <Link
                    to="/desenhos/revisar"
                    className="botao-primario"
                    style={{ marginLeft: "auto", textDecoration: "none", padding: "8px 16px", borderRadius: "var(--raio-controle)", fontSize: 14, fontWeight: 500 }}
                  >
                    Revisar em grade ({quantidadeParaCarimbar})
                  </Link>
                  <Link
                    to={`/desenhos/${primeiroParaCarimbar.id}`}
                    style={{ alignSelf: "center", padding: "8px 8px", fontSize: 14 }}
                  >
                    Carimbar um por um
                  </Link>
                </>
              )}
            </div>

            {aba === "pendentes" && (
              <DesenhosList
                desenhos={desenhos.filter((desenho) => !desenho.carimbado)}
                onExcluidos={removerDaFila}
              />
            )}
            {aba === "aguardando" && (
              <HistoricoDesenhos
                desenhos={desenhos}
                dataEm={(desenho) => (desenho.carimbado && !desenho.impresso ? desenho.carimbado_em : null)}
                colunaData="Carimbado em"
                textoVazio="Nenhum desenho aguardando impressão."
                textoVazioRecentes="Nenhum desenho carimbado nos últimos 7 dias."
              />
            )}
            {aba === "impressos" && (
              <HistoricoDesenhos
                desenhos={desenhos}
                dataEm={(desenho) => (desenho.impresso ? desenho.impresso_em : null)}
                colunaData="Impresso em"
                textoVazio="Nenhum desenho impresso ainda."
                textoVazioRecentes="Nenhum desenho impresso nos últimos 7 dias."
              />
            )}

            <AgruparImpressao desenhos={desenhos} />
          </>
        )}
      </div>
    </div>
  );
}
