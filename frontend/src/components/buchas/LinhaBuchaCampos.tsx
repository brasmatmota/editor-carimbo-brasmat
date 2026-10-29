import type { CSSProperties } from "react";
import type { AcabamentoBucha, MedidasBaseBucha } from "@/types";

/**
 * Campos de UMA bucha/blank - reaproveitados na tela de cadastro em lote
 * (CadastroBuchasPage) e na de edicao (EspecificacaoBuchaPage). Os
 * numeros ficam como string enquanto o usuario digita; a conversao para
 * number acontece so no envio (ver `paraNumero`).
 */
export interface LinhaBuchaEdicao {
  descricao_cliente: string;
  grade: string;
  acabamento: AcabamentoBucha;
  medidas_base: MedidasBaseBucha;
  diametro_externo: string;
  diametro_interno: string;
  comprimento: string;
  observacoes: string;
}

export function linhaVazia(): LinhaBuchaEdicao {
  return {
    descricao_cliente: "",
    grade: "",
    acabamento: "bruto",
    medidas_base: "acabada",
    diametro_externo: "",
    diametro_interno: "",
    comprimento: "",
    observacoes: "",
  };
}

/** "20,5" ou "20.5" -> 20.5 ; vazio/invalido -> NaN. */
export function paraNumero(texto: string): number {
  return Number(texto.trim().replace(",", "."));
}

export function linhaValida(linha: LinhaBuchaEdicao): boolean {
  return (
    linha.descricao_cliente.trim() !== "" &&
    paraNumero(linha.diametro_externo) > 0 &&
    paraNumero(linha.diametro_interno) >= 0 &&
    paraNumero(linha.comprimento) > 0
  );
}

const rotulo: CSSProperties = { display: "block", marginBottom: 4, fontSize: 12, color: "var(--cor-texto)" };
const campo: CSSProperties = { width: "100%", padding: 7, boxSizing: "border-box" };

interface Props {
  valor: LinhaBuchaEdicao;
  onChange: (proximo: LinhaBuchaEdicao) => void;
}

export function LinhaBuchaCampos({ valor, onChange }: Props) {
  function set<K extends keyof LinhaBuchaEdicao>(chave: K, v: LinhaBuchaEdicao[K]) {
    onChange({ ...valor, [chave]: v });
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div>
        <label style={rotulo}>Descrição do cliente (vai impressa na ficha, sem alteração)</label>
        <textarea
          value={valor.descricao_cliente}
          onChange={(e) => set("descricao_cliente", e.target.value)}
          rows={2}
          style={campo}
        />
      </div>

      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 90px" }}>
          <label style={rotulo}>Ø externo (mm)</label>
          <input value={valor.diametro_externo} onChange={(e) => set("diametro_externo", e.target.value)} style={campo} inputMode="decimal" />
        </div>
        <div style={{ flex: "1 1 90px" }}>
          <label style={rotulo}>Ø furo (mm) — 0 se maciça</label>
          <input value={valor.diametro_interno} onChange={(e) => set("diametro_interno", e.target.value)} style={campo} inputMode="decimal" />
        </div>
        <div style={{ flex: "1 1 90px" }}>
          <label style={rotulo}>Comprimento (mm)</label>
          <input value={valor.comprimento} onChange={(e) => set("comprimento", e.target.value)} style={campo} inputMode="decimal" />
        </div>
        <div style={{ flex: "1 1 90px" }}>
          <label style={rotulo}>Grade</label>
          <input value={valor.grade} onChange={(e) => set("grade", e.target.value)} style={campo} placeholder="G50" />
        </div>
      </div>

      <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
        <div>
          <span style={rotulo}>Fornecimento</span>
          <label style={{ marginRight: 12, fontSize: 14 }}>
            <input
              type="radio"
              checked={valor.acabamento === "bruto"}
              onChange={() => set("acabamento", "bruto")}
            />{" "}
            Em bruto
          </label>
          <label style={{ fontSize: 14 }}>
            <input
              type="radio"
              checked={valor.acabamento === "blank"}
              onChange={() => onChange({ ...valor, acabamento: "blank", medidas_base: "acabada" })}
            />{" "}
            Blank (retificado)
          </label>
        </div>

        {valor.acabamento === "bruto" && (
          <div>
            <span style={rotulo}>Medidas informadas pelo cliente</span>
            <label style={{ marginRight: 12, fontSize: 14 }}>
              <input
                type="radio"
                checked={valor.medidas_base === "acabada"}
                onChange={() => set("medidas_base", "acabada")}
              />{" "}
              Medida final
            </label>
            <label style={{ fontSize: 14 }}>
              <input
                type="radio"
                checked={valor.medidas_base === "com_sobremetal"}
                onChange={() => set("medidas_base", "com_sobremetal")}
              />{" "}
              Já com sobremetal
            </label>
          </div>
        )}
      </div>

      <div>
        <label style={rotulo}>Observações (opcional)</label>
        <input value={valor.observacoes} onChange={(e) => set("observacoes", e.target.value)} style={campo} />
      </div>
    </div>
  );
}
