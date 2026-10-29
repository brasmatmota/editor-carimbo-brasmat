interface Props {
  nome: NomeIcone;
  tamanho?: number;
}

export type NomeIcone =
  | "mover"
  | "grifar"
  | "rabiscar"
  | "selecionar"
  | "copiar"
  | "recortar"
  | "girar-esquerda"
  | "girar-direita"
  | "girar-180"
  | "alinhar-esquerda"
  | "alinhar-centro"
  | "alinhar-direita"
  | "salvar"
  | "carimbo"
  | "imprimir"
  | "baixar"
  | "olho"
  | "lixeira"
  | "check"
  | "proximo"
  | "inicio"
  | "documentos"
  | "adicionar"
  | "engrenagem"
  | "menu"
  | "sair";

/**
 * Ícones de linha (estilo Feather), monocromáticos, herdam a cor do
 * texto (currentColor). Um SVG inline por nome - sem dependência de
 * biblioteca de ícones.
 */
export function Icone({ nome, tamanho = 18 }: Props) {
  const comum = {
    width: tamanho,
    height: tamanho,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 2,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };

  switch (nome) {
    case "mover":
      return (
        <svg {...comum}>
          <path d="M12 2v20M2 12h20M12 2 8 6M12 2l4 4M12 22l-4-4M12 22l4-4M2 12l4-4M2 12l4 4M22 12l-4-4M22 12l-4 4" />
        </svg>
      );
    case "grifar":
      return (
        <svg {...comum}>
          <path d="m9 11-6 6v3h3l6-6" />
          <path d="m17 5 3 3-9 9-3-3z" />
          <path d="M4 20h16" strokeWidth={3} />
        </svg>
      );
    case "rabiscar":
      return (
        <svg {...comum}>
          <path d="M12 19l7-7 3 3-7 7-3-3z" />
          <path d="M18 13l-1.5-7.5L2 2l3.5 14.5L13 18l5-5z" />
          <path d="M2 2l7.5 7.5" />
        </svg>
      );
    case "selecionar":
      return (
        <svg {...comum}>
          <path d="M3 3l7.5 18 2.5-7.5L21 11z" />
        </svg>
      );
    case "copiar":
      return (
        <svg {...comum}>
          <rect x="9" y="9" width="12" height="12" rx="2" />
          <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
        </svg>
      );
    case "recortar":
      return (
        <svg {...comum}>
          <circle cx="6" cy="6" r="3" />
          <circle cx="6" cy="18" r="3" />
          <path d="M20 4 8.12 15.88M14.47 14.48 20 20M8.12 8.12 12 12" />
        </svg>
      );
    case "girar-esquerda":
      return (
        <svg {...comum}>
          <path d="M2 12a10 10 0 1 0 3-7.1" />
          <path d="M2 4v6h6" />
        </svg>
      );
    case "girar-direita":
      return (
        <svg {...comum}>
          <path d="M22 12A10 10 0 1 1 19 4.9" />
          <path d="M22 4v6h-6" />
        </svg>
      );
    case "girar-180":
      return (
        <svg {...comum}>
          <path d="M2 12a10 10 0 1 0 3-7.1" />
          <path d="M2 4v6h6" />
          <path d="M22 12a10 10 0 0 1-3 7.1" />
          <path d="M22 20v-6h-6" />
        </svg>
      );
    case "alinhar-esquerda":
      return (
        <svg {...comum}>
          <path d="M3 6h18M3 12h12M3 18h15" />
        </svg>
      );
    case "alinhar-centro":
      return (
        <svg {...comum}>
          <path d="M3 6h18M6 12h12M4 18h16" />
        </svg>
      );
    case "alinhar-direita":
      return (
        <svg {...comum}>
          <path d="M3 6h18M9 12h12M6 18h15" />
        </svg>
      );
    case "salvar":
      return (
        <svg {...comum}>
          <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z" />
          <path d="M17 21v-8H7v8M7 3v5h8" />
        </svg>
      );
    case "carimbo":
      return (
        <svg {...comum}>
          <path d="M6 21h12M9 9a3 3 0 1 1 6 0c0 2-2 3-2 5h-2c0-2-2-3-2-5z" />
          <path d="M5 21v-2a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v2" />
        </svg>
      );
    case "imprimir":
      return (
        <svg {...comum}>
          <path d="M6 9V2h12v7M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2" />
          <rect x="6" y="14" width="12" height="8" />
        </svg>
      );
    case "baixar":
      return (
        <svg {...comum}>
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" />
        </svg>
      );
    case "olho":
      return (
        <svg {...comum}>
          <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z" />
          <circle cx="12" cy="12" r="3" />
        </svg>
      );
    case "lixeira":
      return (
        <svg {...comum}>
          <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
        </svg>
      );
    case "check":
      return (
        <svg {...comum}>
          <path d="M20 6 9 17l-5-5" />
        </svg>
      );
    case "proximo":
      return (
        <svg {...comum}>
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      );
    case "inicio":
      return (
        <svg {...comum}>
          <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />
        </svg>
      );
    case "documentos":
      return (
        <svg {...comum}>
          <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
          <path d="M14 3v5h5M9 13h6M9 17h6" />
        </svg>
      );
    case "adicionar":
      return (
        <svg {...comum}>
          <circle cx="12" cy="12" r="9" />
          <path d="M12 8v8M8 12h8" />
        </svg>
      );
    case "engrenagem":
      return (
        <svg {...comum}>
          <circle cx="12" cy="12" r="3" />
          <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" />
        </svg>
      );
    case "menu":
      return (
        <svg {...comum}>
          <path d="M4 6h16M4 12h16M4 18h16" />
        </svg>
      );
    case "sair":
      return (
        <svg {...comum}>
          <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9" />
        </svg>
      );
  }
}
