import type { ChangeEvent, ReactNode } from "react";

interface UploadCardProps {
  title: string;
  description: string;
  accept: string;
  multiple?: boolean;
  disabled?: boolean;
  onFilesSelected: (files: FileList) => void;
  children?: ReactNode;
}

/**
 * Cartao de upload reutilizavel: cuida so da selecao de arquivo(s).
 * O resultado do upload (o que fazer com os arquivos, como exibir a
 * resposta do backend) fica por conta de quem usa o componente -
 * Excel e PDFs tem formatos de resultado bem diferentes para isso
 * virar responsabilidade do card.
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
  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files && event.target.files.length > 0) {
      onFilesSelected(event.target.files);
    }
    event.target.value = "";
  }

  return (
    <div
      style={{
        border: "1px solid #e2e4e8",
        borderRadius: 8,
        padding: 20,
        flex: 1,
        minWidth: 280,
      }}
    >
      <h2 style={{ fontSize: 16, marginBottom: 4 }}>{title}</h2>
      <p style={{ fontSize: 13, color: "#6b7280", marginBottom: 12 }}>{description}</p>
      <label
        style={{
          display: "inline-block",
          padding: "8px 16px",
          borderRadius: 6,
          backgroundColor: disabled ? "#d1d5db" : "#111827",
          color: "#fff",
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
      <div style={{ marginTop: 16 }}>{children}</div>
    </div>
  );
}
