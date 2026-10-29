import type { ReactNode } from "react";

interface BotaoAtivoProps {
  ativo: boolean;
  onClick: () => void;
  children: ReactNode;
}

/**
 * Botao de alternancia (aba, ferramenta, filtro) que destaca visualmente
 * qual opcao esta selecionada no momento (fundo azul) - de proposito
 * SEM usar o atributo `disabled` do HTML pra marcar "selecionado", que
 * deixa a opcao ativa com aparencia acinzentada/desabilitada (o oposto
 * do que qualquer pessoa espera de uma aba ativa, e o que causou a
 * confusao de "Aguardando impressão"/"Impressos" parecerem invertidas).
 */
export function BotaoAtivo({ ativo, onClick, children }: BotaoAtivoProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      style={{
        fontSize: 13,
        backgroundColor: ativo ? "var(--cor-destaque)" : undefined,
        color: ativo ? "var(--cor-sobre-destaque)" : undefined,
        borderColor: ativo ? "var(--cor-destaque)" : undefined,
      }}
    >
      {children}
    </button>
  );
}
