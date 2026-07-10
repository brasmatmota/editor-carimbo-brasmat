import { useState } from "react";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiUpload, ApiError } from "@/services/api/client";
import type { RegistroExcel } from "@/types";

type Estado = "ocioso" | "enviando" | "erro";

/**
 * Tela inicial: upload do Excel e dos PDFs.
 * Etapas seguintes (persistencia + matching) vao consumir o que for
 * enviado aqui; por ora cada card so mostra o resultado imediato do
 * envio (linhas lidas / arquivos salvos).
 */
export function HomePage() {
  const [estadoExcel, setEstadoExcel] = useState<Estado>("ocioso");
  const [registros, setRegistros] = useState<RegistroExcel[] | null>(null);
  const [erroExcel, setErroExcel] = useState<string | null>(null);

  const [estadoPdfs, setEstadoPdfs] = useState<Estado>("ocioso");
  const [arquivosSalvos, setArquivosSalvos] = useState<string[] | null>(null);
  const [erroPdfs, setErroPdfs] = useState<string | null>(null);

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

  return (
    <div>
      <h1 style={{ marginBottom: 4 }}>Bem-vindo</h1>
      <p style={{ color: "#6b7280", marginBottom: 24 }}>
        Envie a planilha do ERP e os desenhos em PDF para começar.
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
    </div>
  );
}
