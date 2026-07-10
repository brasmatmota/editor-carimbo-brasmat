import { useEffect, useState } from "react";

export interface CaixaRelativa {
  x: number;
  y: number;
  largura: number;
  altura: number;
}

interface EditableBoxProps {
  value: CaixaRelativa;
  onChange: (valor: CaixaRelativa) => void;
  /** Chamado quando o usuario solta o mouse apos mover/redimensionar. */
  onCommit?: () => void;
  containerRef: React.RefObject<HTMLElement>;
}

type Arraste =
  | { tipo: "mover"; clienteXInicial: number; clienteYInicial: number; valorInicial: CaixaRelativa }
  | {
      tipo: "redimensionar";
      alca: string;
      clienteXInicial: number;
      clienteYInicial: number;
      valorInicial: CaixaRelativa;
    };

const TAMANHO_MINIMO = 0.03;

const ALCAS = ["nw", "n", "ne", "e", "se", "s", "sw", "w"] as const;

function limitar(valor: number, minimo: number, maximo: number): number {
  return Math.min(Math.max(valor, minimo), Math.max(minimo, maximo));
}

/**
 * Caixa arrastavel e redimensionavel (estilo PowerPoint/Canva), com
 * posicao/tamanho em fracoes (0.0-1.0) do container - nao em pixels.
 * Isso deixa o componente agnostico do zoom/tamanho do PDF renderizado:
 * quem usa (ViewerPage) so precisa passar um container do tamanho certo.
 *
 * Nao sabe nada sobre "carimbo" - e um primitivo de UI generico.
 */
export function EditableBox({ value, onChange, onCommit, containerRef }: EditableBoxProps) {
  const [arraste, setArraste] = useState<Arraste | null>(null);

  useEffect(() => {
    if (!arraste) return;

    function aoMover(evento: PointerEvent) {
      const container = containerRef.current;
      if (!container || !arraste) return;

      const rect = container.getBoundingClientRect();
      const dx = (evento.clientX - arraste.clienteXInicial) / rect.width;
      const dy = (evento.clientY - arraste.clienteYInicial) / rect.height;

      if (arraste.tipo === "mover") {
        const { x, y, largura, altura } = arraste.valorInicial;
        onChange({
          x: limitar(x + dx, 0, 1 - largura),
          y: limitar(y + dy, 0, 1 - altura),
          largura,
          altura,
        });
        return;
      }

      onChange(redimensionar(arraste.valorInicial, arraste.alca, dx, dy));
    }

    function aoSoltar() {
      setArraste(null);
      onCommit?.();
    }

    window.addEventListener("pointermove", aoMover);
    window.addEventListener("pointerup", aoSoltar);
    return () => {
      window.removeEventListener("pointermove", aoMover);
      window.removeEventListener("pointerup", aoSoltar);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [arraste]);

  return (
    <div
      onPointerDown={(evento) => {
        evento.stopPropagation();
        setArraste({
          tipo: "mover",
          clienteXInicial: evento.clientX,
          clienteYInicial: evento.clientY,
          valorInicial: value,
        });
      }}
      style={{
        position: "absolute",
        left: `${value.x * 100}%`,
        top: `${value.y * 100}%`,
        width: `${value.largura * 100}%`,
        height: `${value.altura * 100}%`,
        backgroundColor: "rgba(34, 197, 94, 0.25)",
        border: "2px solid rgba(21, 128, 61, 0.9)",
        cursor: "move",
        boxSizing: "border-box",
      }}
    >
      {ALCAS.map((alca) => (
        <div
          key={alca}
          onPointerDown={(evento) => {
            evento.stopPropagation();
            setArraste({
              tipo: "redimensionar",
              alca,
              clienteXInicial: evento.clientX,
              clienteYInicial: evento.clientY,
              valorInicial: value,
            });
          }}
          style={posicaoDaAlca(alca)}
        />
      ))}
    </div>
  );
}

function redimensionar(
  inicial: CaixaRelativa,
  alca: string,
  dx: number,
  dy: number
): CaixaRelativa {
  let { x, y, largura, altura } = inicial;

  if (alca.includes("e")) {
    largura = limitar(inicial.largura + dx, TAMANHO_MINIMO, 1 - inicial.x);
  }
  if (alca.includes("w")) {
    const novaLargura = limitar(inicial.largura - dx, TAMANHO_MINIMO, inicial.x + inicial.largura);
    x = inicial.x + inicial.largura - novaLargura;
    largura = novaLargura;
  }
  if (alca.includes("s")) {
    altura = limitar(inicial.altura + dy, TAMANHO_MINIMO, 1 - inicial.y);
  }
  if (alca.includes("n")) {
    const novaAltura = limitar(inicial.altura - dy, TAMANHO_MINIMO, inicial.y + inicial.altura);
    y = inicial.y + inicial.altura - novaAltura;
    altura = novaAltura;
  }

  return { x, y, largura, altura };
}

const ESPESSURA_ALCA = 10;

function posicaoDaAlca(alca: string): React.CSSProperties {
  const base: React.CSSProperties = {
    position: "absolute",
    width: ESPESSURA_ALCA,
    height: ESPESSURA_ALCA,
    backgroundColor: "#15803d",
    borderRadius: "50%",
    transform: "translate(-50%, -50%)",
  };

  const posicaoX = alca.includes("w") ? "0%" : alca.includes("e") ? "100%" : "50%";
  const posicaoY = alca.includes("n") ? "0%" : alca.includes("s") ? "100%" : "50%";
  const cursor = `${alca}-resize`;

  return { ...base, left: posicaoX, top: posicaoY, cursor };
}
