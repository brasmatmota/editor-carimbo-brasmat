import type { ResultadoLayout } from "@/services/stamp/layoutPreview";
import type { Alinhamento } from "@/types";

const ALINHAMENTO_TEXTO_CSS: Record<Alinhamento, "left" | "center" | "right"> = {
  esquerda: "left",
  centro: "center",
  direita: "right",
};

interface CamposCarimboProps {
  campos: ResultadoLayout["campos"];
  /** Tamanho da caixa na mesma unidade em que os campos foram calculados. */
  larguraCaixa: number;
  alturaCaixa: number;
  alinhamento: Alinhamento;
}

/** Texto do carimbo dentro da caixa - prévia usada na edição e na revisão em grade. */
export function CamposCarimbo({ campos, larguraCaixa, alturaCaixa, alinhamento }: CamposCarimboProps) {
  return (
    <>
      {campos.map((campo, indice) => (
        <div
          key={indice}
          style={{
            position: "absolute",
            left: `${(campo.x / larguraCaixa) * 100}%`,
            top: `${(campo.y / alturaCaixa) * 100}%`,
            width: `${(campo.largura / larguraCaixa) * 100}%`,
            height: `${(campo.altura / alturaCaixa) * 100}%`,
            lineHeight: `${campo.tamanhoFonte * 1.75}px`,
            fontFamily: "Helvetica, Arial, sans-serif",
            color: "#000",
            textAlign: ALINHAMENTO_TEXTO_CSS[alinhamento],
            whiteSpace: "nowrap",
            overflow: "hidden",
            padding: "0 1.5px",
            boxSizing: "border-box",
          }}
        >
          {/* Rotulo (ex: "CÓD") menor que o valor (ex: "CF058254 V",
              a informacao que realmente importa) - dois <span> em
              vez de um so texto, alinhados pela linha de base por
              padrao do CSS (vertical-align: baseline), sem precisar
              calcular isso na mao feito o backend (ver
              _desenhar_rotulo_e_valor em pdf_writer.py). */}
          {campo.valor ? (
            <>
              <span style={{ fontSize: campo.tamanhoFonteRotulo }}>{campo.rotulo}: </span>
              <span style={{ fontSize: campo.tamanhoFonte }}>{campo.valor}</span>
            </>
          ) : (
            <span style={{ fontSize: campo.tamanhoFonte }}>{campo.rotulo}</span>
          )}
        </div>
      ))}
    </>
  );
}
