import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BotaoAtivo } from "@/components/common/BotaoAtivo";
import { AgruparImpressao } from "@/components/desenhos/AgruparImpressao";
import { DesenhosList } from "@/components/desenhos/DesenhosList";
import { HistoricoDesenhos } from "@/components/desenhos/HistoricoDesenhos";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiGet, apiPost, apiUpload, ApiError } from "@/services/api/client";
import type { Desenho, RegistroExcel } from "@/types";

type Estado = "ocioso" | "enviando" | "erro";

/**
 * Tela inicial: upload do Excel e dos PDFs.
 * Assim que houver planilha lida e ao menos um PDF enviado, o matching
 * e disparado automaticamente (POST /desenhos/processar) e o resultado
 * persistido e exibido - sem precisar de um botao extra. Ao carregar a
 * pagina, tambem busca o que ja foi processado em uma sessao anterior -
 * sem isso, o resultado persistido ficaria invisivel apos um reload.
 */
export function HomePage() {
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

  async function enviarPdfs(files: FileList) {
    setEstadoPdfs("enviando");
    setErroPdfs(null);
    try {
      const formData = new FormData();
      Array.from(files).forEach((arquivo) => formData.append("arquivos", arquivo));
      const resultado = await apiUpload<string[]>("/uploads/drawings", formData);
      setArquivosSalvos((anteriores) => [...(anteriores ?? []), ...resultado]);
      setEstadoPdfs("ocioso");
    } catch (erro) {
      setErroPdfs(erro instanceof ApiError ? erro.message : "Falha ao enviar os PDFs.");
      setEstadoPdfs("erro");
    }
  }

  useEffect(() => {
    // Dispara ao enviar QUALQUER um dos dois (planilha ou PDFs), nao so
    // quando os dois acontecem na mesma visita a pagina - o backend ja
    // usa a planilha mais recente salva em disco, entao enviar so um
    // PDF novo (com a planilha de uma sessao anterior) tem que
    // reprocessar do mesmo jeito. Sem isso, adicionar um PDF depois de
    // recarregar a pagina nao atualizava a tabela de desenhos.
    const houveEnvio = registros !== null || (arquivosSalvos?.length ?? 0) > 0;
    if (!houveEnvio) {
      return;
    }

    setProcessando(true);
    setErroProcessamento(null);
    apiPost<Desenho[]>("/desenhos/processar")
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
      <h1 style={{ marginBottom: 4 }}>Bem-vindo</h1>
      <p style={{ color: "#6b7280", marginBottom: 8 }}>
        Envie a planilha do ERP e os desenhos em PDF para começar.
      </p>
      <p style={{ marginBottom: 8, fontSize: 14 }}>
        Só um item? <Link to="/cadastro-manual">Cadastre manualmente</Link> em vez de montar uma planilha.
      </p>
      <p style={{ marginBottom: 24, fontSize: 14 }}>
        Pedido de buchas ou blanks? <Link to="/cadastro-buchas">Gere as fichas de produção</Link>.
      </p>

      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
        <UploadCard
          title="Planilha Excel"
          description="Arquivo .xlsx exportado do ERP, com a coluna de código interno."
          accept=".xlsx,.xlsm"
          disabled={estadoExcel === "enviando"}
          onFilesSelected={(files) => void enviarExcel(files)}
        >
          {erroExcel && <p style={{ color: "#b91c1c", fontSize: 13 }}>{erroExcel}</p>}
          {registros && (
            <p style={{ fontSize: 13 }}>
              ✅ {registros.length} linha(s) encontrada(s).
            </p>
          )}
        </UploadCard>

        <UploadCard
          title="Desenhos (PDF)"
          description="Um ou mais arquivos PDF, nomeados com o código interno."
          accept=".pdf"
          multiple
          disabled={estadoPdfs === "enviando"}
          onFilesSelected={(files) => void enviarPdfs(files)}
        >
          {erroPdfs && <p style={{ color: "#b91c1c", fontSize: 13 }}>{erroPdfs}</p>}
          {arquivosSalvos && arquivosSalvos.length > 0 && (
            <p style={{ fontSize: 13 }}>
              ✅ {arquivosSalvos.length} arquivo(s) enviado(s): {arquivosSalvos.join(", ")}
            </p>
          )}
        </UploadCard>
      </div>

      <div style={{ marginTop: 24 }}>
        {processando && <p style={{ fontSize: 13, color: "#6b7280" }}>Processando…</p>}
        {erroProcessamento && (
          <p style={{ color: "#b91c1c", fontSize: 13 }}>{erroProcessamento}</p>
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
