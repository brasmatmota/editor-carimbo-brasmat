import { useEffect, useMemo, useState } from "react";
import { BotaoAtivo } from "@/components/common/BotaoAtivo";
import { AgruparImpressao } from "@/components/desenhos/AgruparImpressao";
import { DesenhosList } from "@/components/desenhos/DesenhosList";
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

  // Memorizado: a busca na pasta dispara a cada lista NOVA de códigos.
  const codigosPlanilha = useMemo(
    () => registros?.map((registro) => registro.codigo_interno) ?? null,
    [registros]
  );

  useEffect(() => {
    apiGet<Desenho[]>("/desenhos")
      .then((resultado) => {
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
      .then(setDesenhos)
      .catch((erro) => {
        setErroProcessamento(
          erro instanceof ApiError ? erro.message : "Falha ao processar os desenhos."
        );
      })
      .finally(() => setProcessando(false));
  }, [registros, arquivosSalvos]);

  return (
    <div>
      <h1 style={{ marginBottom: 4 }}>Desenhos</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 24 }}>
        Envie a planilha do ERP: os desenhos são buscados na pasta e casados automaticamente.
      </p>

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
            <p style={{ fontSize: 13 }}>
              ✅ {registros.length} linha(s) encontrada(s).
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
        codigos={codigosPlanilha}
        onEnviar={enviarPdfs}
      />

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
            </div>

            {aba === "pendentes" && (
              <DesenhosList
                desenhos={desenhos.filter((desenho) => !desenho.carimbado)}
                onExcluido={(id) =>
                  setDesenhos((atuais) => atuais?.filter((desenho) => desenho.id !== id) ?? null)
                }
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
