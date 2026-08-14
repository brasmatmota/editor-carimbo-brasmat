import { useEffect, useState } from "react";

export interface CaixaRelativa {
  x: number;
  y: number;
  largura: number;
  altura: number;
  /** Graus, sentido horario (igual Excel/PowerPoint), em torno do
   * centro da caixa. 0 = sem rotacao. */
  rotacao: number;
}

interface EditableBoxProps {
  value: CaixaRelativa;
  onChange: (valor: CaixaRelativa) => void;
  /** Chamado quando o usuario solta o mouse apos mover/redimensionar/girar. */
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
    }
  | { tipo: "girar"; clienteXInicial: number; clienteYInicial: number; valorInicial: CaixaRelativa };

const TAMANHO_MINIMO = 0.03;
const TENTATIVAS_BUSCA_REDIMENSIONAR = 30;

const ALCAS = ["nw", "n", "ne", "e", "se", "s", "sw", "w"] as const;

function limitar(valor: number, minimo: number, maximo: number): number {
  return Math.min(Math.max(valor, minimo), Math.max(minimo, maximo));
}

function normalizarAngulo(graus: number): number {
  const resultado = graus % 360;
  return resultado < 0 ? resultado + 360 : resultado;
}

/** Meia-largura/meia-altura da caixa ENVOLVENTE (axis-aligned) do
 * retangulo largura x altura girado `rotacao` graus em torno do proprio
 * centro - formula classica de AABB de retangulo rotacionado. Girada,
 * a caixa ocupa mais espaco na tela do que largura x altura sozinhas
 * (exceto em 0/90/180/270 exatos) - usada pra limitar arrastar/
 * redimensionar pelo espaco que a caixa REALMENTE ocupa, nao pelas
 * dimensoes cruas (pre-rotacao) guardadas em `value`.
 */
function envolvente(largura: number, altura: number, rotacao: number): { meiaLargura: number; meiaAltura: number } {
  const anguloRad = (rotacao * Math.PI) / 180;
  const cosA = Math.abs(Math.cos(anguloRad));
  const sinA = Math.abs(Math.sin(anguloRad));
  return {
    meiaLargura: (largura * cosA + altura * sinA) / 2,
    meiaAltura: (largura * sinA + altura * cosA) / 2,
  };
}

// Folga pra tolerar erro de ponto flutuante na busca binaria de
// `redimensionar` - sem isso, um resultado "cabe exatamente" podia
// oscilar entre cabe/nao-cabe entre chamadas por causa de arredondamento.
const FOLGA_ENVOLVENTE = 1e-6;

function dentroDaPagina(caixa: CaixaRelativa): boolean {
  const { meiaLargura, meiaAltura } = envolvente(caixa.largura, caixa.altura, caixa.rotacao);
  const centroX = caixa.x + caixa.largura / 2;
  const centroY = caixa.y + caixa.altura / 2;
  return (
    centroX - meiaLargura >= -FOLGA_ENVOLVENTE &&
    centroX + meiaLargura <= 1 + FOLGA_ENVOLVENTE &&
    centroY - meiaAltura >= -FOLGA_ENVOLVENTE &&
    centroY + meiaAltura <= 1 + FOLGA_ENVOLVENTE
  );
}

/**
 * Caixa arrastavel, redimensionavel e giravel (estilo PowerPoint/Canva),
 * com posicao/tamanho em fracoes (0.0-1.0) do container - nao em pixels.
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
      const dxPixels = evento.clientX - arraste.clienteXInicial;
      const dyPixels = evento.clientY - arraste.clienteYInicial;

      if (arraste.tipo === "mover") {
        const dx = dxPixels / rect.width;
        const dy = dyPixels / rect.height;
        const { x, y, largura, altura, rotacao } = arraste.valorInicial;
        // Limita pelo CENTRO da caixa + meia-largura/meia-altura da
        // envolvente rotacionada (nao mais x/largura crus) - senao, uma
        // caixa girada travava bem antes da borda real da pagina, com
        // largura/altura originais (pre-rotacao) sobrando como uma
        // margem "fantasma" que nao corresponde ao que aparece na tela.
        const { meiaLargura, meiaAltura } = envolvente(largura, altura, rotacao);
        const centroX = limitar(x + largura / 2 + dx, meiaLargura, 1 - meiaLargura);
        const centroY = limitar(y + altura / 2 + dy, meiaAltura, 1 - meiaAltura);
        onChange({
          x: centroX - largura / 2,
          y: centroY - altura / 2,
          largura,
          altura,
          rotacao,
        });
        return;
      }

      if (arraste.tipo === "girar") {
        const { x, y, largura, altura } = arraste.valorInicial;
        const centroX = rect.left + (x + largura / 2) * rect.width;
        const centroY = rect.top + (y + altura / 2) * rect.height;
        const anguloInicial = Math.atan2(
          arraste.clienteYInicial - centroY,
          arraste.clienteXInicial - centroX
        );
        const anguloAtual = Math.atan2(evento.clientY - centroY, evento.clientX - centroX);
        const deltaGraus = ((anguloAtual - anguloInicial) * 180) / Math.PI;
        onChange({
          ...arraste.valorInicial,
          rotacao: normalizarAngulo(arraste.valorInicial.rotacao + deltaGraus),
        });
        return;
      }

      // Redimensionar: o mouse se move no eixo da TELA, mas os lados da
      // caixa estao no eixo DELA - se a caixa estiver girada, esses dois
      // eixos nao coincidem mais. Sem essa correcao, arrastar uma alca
      // de uma caixa girada puxava na direcao errada (a da tela, nao a
      // da caixa).
      const anguloRad = (arraste.valorInicial.rotacao * Math.PI) / 180;
      const dxLocalPixels = dxPixels * Math.cos(anguloRad) + dyPixels * Math.sin(anguloRad);
      const dyLocalPixels = -dxPixels * Math.sin(anguloRad) + dyPixels * Math.cos(anguloRad);
      const dx = dxLocalPixels / rect.width;
      const dy = dyLocalPixels / rect.height;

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
        transform: `rotate(${value.rotacao}deg)`,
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

      {/* Alca de rotacao: um circulo acima da caixa, ligado por uma
          linha fina - arrasta-la em torno do centro da caixa gira ela
          livremente (0-360°), estilo PowerPoint/Excel. */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: -ALTURA_HASTE_ROTACAO,
          width: 1,
          height: ALTURA_HASTE_ROTACAO,
          backgroundColor: "#15803d",
          transform: "translateX(-50%)",
        }}
      />
      <div
        onPointerDown={(evento) => {
          evento.stopPropagation();
          setArraste({
            tipo: "girar",
            clienteXInicial: evento.clientX,
            clienteYInicial: evento.clientY,
            valorInicial: value,
          });
        }}
        style={{
          position: "absolute",
          left: "50%",
          top: -ALTURA_HASTE_ROTACAO,
          width: ESPESSURA_ALCA,
          height: ESPESSURA_ALCA,
          backgroundColor: "#15803d",
          borderRadius: "50%",
          transform: "translate(-50%, -50%)",
          cursor: "grab",
        }}
      />
    </div>
  );
}

/** Aplica a variacao de arrasto (dx/dy, ja no eixo LOCAL da caixa - ver
 * aoMover) a alca escolhida, sem se preocupar com limite de pagina - so
 * o minimo de tamanho. `redimensionar` usa isso pra testar candidatos
 * na busca binaria abaixo. */
function calcularNovoTamanho(inicial: CaixaRelativa, alca: string, dx: number, dy: number): CaixaRelativa {
  let { x, y, largura, altura } = inicial;

  if (alca.includes("e")) {
    largura = Math.max(inicial.largura + dx, TAMANHO_MINIMO);
  }
  if (alca.includes("w")) {
    const novaLargura = Math.max(inicial.largura - dx, TAMANHO_MINIMO);
    x = inicial.x + inicial.largura - novaLargura;
    largura = novaLargura;
  }
  if (alca.includes("s")) {
    altura = Math.max(inicial.altura + dy, TAMANHO_MINIMO);
  }
  if (alca.includes("n")) {
    const novaAltura = Math.max(inicial.altura - dy, TAMANHO_MINIMO);
    y = inicial.y + inicial.altura - novaAltura;
    altura = novaAltura;
  }

  return { x, y, largura, altura, rotacao: inicial.rotacao };
}

function redimensionar(
  inicial: CaixaRelativa,
  alca: string,
  dx: number,
  dy: number
): CaixaRelativa {
  const bruto = calcularNovoTamanho(inicial, alca, dx, dy);
  if (dentroDaPagina(bruto)) return bruto;

  // Girada, crescer pode fazer a caixa (ja rotacionada) ultrapassar a
  // borda da pagina numa combinacao alca+angulo dificil de resolver com
  // uma formula fechada (8 alcas x qualquer angulo de 0-360) - busca
  // binaria pelo maior fator do arrasto que ainda cabe, mesma tecnica
  // usada pra achar o tamanho de fonte do carimbo no backend (ver
  // _organizar_em_colunas em pdf_writer.py). Comeca de fator 0 (= caixa
  // inicial, que ja cabia antes do arrasto comecar).
  let baixo = 0;
  let alto = 1;
  for (let tentativa = 0; tentativa < TENTATIVAS_BUSCA_REDIMENSIONAR; tentativa++) {
    const meio = (baixo + alto) / 2;
    if (dentroDaPagina(calcularNovoTamanho(inicial, alca, dx * meio, dy * meio))) {
      baixo = meio;
    } else {
      alto = meio;
    }
  }
  return calcularNovoTamanho(inicial, alca, dx * baixo, dy * baixo);
}

const ESPESSURA_ALCA = 10;
const ALTURA_HASTE_ROTACAO = 24;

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
