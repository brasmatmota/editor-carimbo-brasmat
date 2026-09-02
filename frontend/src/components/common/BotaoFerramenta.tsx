import type { ReactNode } from "react";
import { Icone, type NomeIcone } from "@/components/common/Icone";

interface Props {
  icone: NomeIcone;
  rotulo: string;
  ativo?: boolean;
  disabled?: boolean;
  onClick: () => void;
  /** "tile" = ícone em cima do rótulo (grade de ferramentas);
   *  "linha" = ícone ao lado (ações). */
  variante?: "tile" | "linha";
}

/**
 * Botão de ferramenta/ação do visualizador: ícone + rótulo curto, com
 * estado ativo destacado. Substitui os <button> de texto puro por algo
 * reconhecível de relance (estilo Paint).
 */
export function BotaoFerramenta({ icone, rotulo, ativo, disabled, onClick, variante = "tile" }: Props) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={rotulo}
      className={`botao-ferramenta${variante === "linha" ? " largo" : ""}${ativo ? " ativo" : ""}`}
    >
      <Icone nome={icone} tamanho={variante === "linha" ? 16 : 20} />
      <span>{rotulo}</span>
    </button>
  );
}

interface BotaoAcaoProps {
  icone: NomeIcone;
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
  primario?: boolean;
}

/** Ação de largura total no painel (Salvar, Gravar, Imprimir…). */
export function BotaoAcao({ icone, children, onClick, disabled, primario }: BotaoAcaoProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`botao-acao${primario ? " primario" : ""}`}
    >
      <Icone nome={icone} tamanho={16} />
      <span>{children}</span>
    </button>
  );
}
