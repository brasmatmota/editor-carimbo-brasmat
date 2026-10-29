import { type ChangeEvent, type DragEvent, type ReactNode, useState } from "react";

interface UploadCardProps {
  title: string;
  description: string;
  accept: string;
  multiple?: boolean;
  disabled?: boolean;
  onFilesSelected: (files: FileList) => void;
  children?: ReactNode;
}

/** Extensoes aceitas (ex: ".xlsx,.xlsm" -> [".xlsx", ".xlsm"]). O <input
 * type="file" accept> so filtra dentro do seletor nativo - um arrasto
 * vindo do Explorer ignora isso, entao filtramos de novo aqui. */
function extensoesAceitas(accept: string): string[] {
  return accept
    .split(",")
    .map((extensao) => extensao.trim().toLowerCase())
    .filter(Boolean);
}

/** Monta uma FileList "de verdade" (via DataTransfer) so com os arquivos
 * que batem com `accept` - onFilesSelected espera FileList, igual o
 * evento nativo do <input>, entao nao da pra so passar um array. */
function filtrarPorExtensao(arquivos: FileList, accept: string): FileList {
  const extensoes = extensoesAceitas(accept);
  const dataTransfer = new DataTransfer();
  Array.from(arquivos).forEach((arquivo) => {
    if (extensoes.length === 0 || extensoes.some((extensao) => arquivo.name.toLowerCase().endsWith(extensao))) {
      dataTransfer.items.add(arquivo);
    }
  });
  return dataTransfer.files;
}

/**
 * Cartao de upload reutilizavel: cuida so da selecao de arquivo(s), seja
 * por clique (abre o seletor nativo do SO - que ja suporta Ctrl/Shift+
 * clique pra multiplos arquivos quando `multiple` esta ligado) ou por
 * arrastar-e-soltar. O resultado do upload (o que fazer com os arquivos,
 * como exibir a resposta do backend) fica por conta de quem usa o
 * componente - Excel e PDFs tem formatos de resultado bem diferentes
 * para isso virar responsabilidade do card.
 */
export function UploadCard({
  title,
  description,
  accept,
  multiple,
  disabled,
  onFilesSelected,
  children,
}: UploadCardProps) {
  const [arrastandoSobre, setArrastandoSobre] = useState(false);

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files && event.target.files.length > 0) {
      onFilesSelected(event.target.files);
    }
    event.target.value = "";
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (disabled) return;
    setArrastandoSobre(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setArrastandoSobre(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setArrastandoSobre(false);
    if (disabled) return;

    const arquivos = event.dataTransfer.files;
    if (!arquivos || arquivos.length === 0) return;

    const filtrados = filtrarPorExtensao(arquivos, accept);
    if (filtrados.length === 0) return;

    onFilesSelected(filtrados);
  }

  return (
    <div
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      style={{
        border: arrastandoSobre ? "2px dashed var(--cor-destaque)" : "1px solid var(--cor-borda)",
        borderRadius: "var(--raio-card)",
        padding: 24,
        flex: 1,
        minWidth: 280,
        backgroundColor: arrastandoSobre ? "var(--cor-destaque-fraco)" : "var(--cor-superficie)",
        boxShadow: "var(--sombra-card)",
        transition: "background-color 0.1s, border-color 0.1s",
      }}
    >
      <h2 style={{ fontSize: 16, marginBottom: 4 }}>{title}</h2>
      <p style={{ fontSize: 13, color: "var(--cor-texto-fraco)", marginBottom: 12 }}>{description}</p>
      <label
        style={{
          display: "inline-block",
          padding: "8px 16px",
          borderRadius: "var(--raio-controle)",
          fontWeight: 500,
          backgroundColor: disabled ? "var(--cor-controle)" : "var(--cor-destaque)",
          color: "var(--cor-sobre-destaque)",
          fontSize: 14,
          cursor: disabled ? "not-allowed" : "pointer",
        }}
      >
        {disabled ? "Enviando..." : "Selecionar arquivo(s)"}
        <input
          type="file"
          accept={accept}
          multiple={multiple}
          disabled={disabled}
          onChange={handleChange}
          style={{ display: "none" }}
        />
      </label>
      <span style={{ marginLeft: 10, fontSize: 12, color: "var(--cor-texto-sutil)" }}>ou arraste os arquivos aqui</span>
      <div style={{ marginTop: 16 }}>{children}</div>
    </div>
  );
}
