import type { CSSProperties } from "react";

/**
 * Dados de pedido / rastreabilidade de UMA bucha (o que normalmente
 * viria da planilha do ERP). Pré-preenchidos a partir do PDF do pedido
 * quando dá; o usuário completa o que faltar - tipicamente só a OS.
 */
export interface DadosPedidoEdicao {
  codigo_interno: string;
  pedido: string;
  item: string;
  os: string;
  quantidade: string;
  cliente: string;
  entrega: string; // "AAAA-MM-DD" (input type=date)
}

export function dadosPedidoVazio(): DadosPedidoEdicao {
  return { codigo_interno: "", pedido: "", item: "", os: "", quantidade: "", cliente: "", entrega: "" };
}

const rotulo: CSSProperties = { display: "block", marginBottom: 4, fontSize: 12, color: "var(--cor-texto)" };
const campo: CSSProperties = { width: "100%", padding: 7, boxSizing: "border-box" };

interface Props {
  valor: DadosPedidoEdicao;
  onChange: (proximo: DadosPedidoEdicao) => void;
  /** Quando vinculado a um item da fila, código/pedido vêm de lá. */
  identidadeBloqueada?: boolean;
}

export function DadosPedidoCampos({ valor, onChange, identidadeBloqueada }: Props) {
  function set<K extends keyof DadosPedidoEdicao>(chave: K, v: DadosPedidoEdicao[K]) {
    onChange({ ...valor, [chave]: v });
  }

  return (
    <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
      <div style={{ flex: "1 1 140px" }}>
        <label style={rotulo}>Código interno *</label>
        <input
          value={valor.codigo_interno}
          onChange={(e) => set("codigo_interno", e.target.value)}
          style={campo}
          disabled={identidadeBloqueada}
          placeholder="cód. do ERP (ou do cliente)"
        />
      </div>
      <div style={{ flex: "1 1 100px" }}>
        <label style={rotulo}>Nº do pedido</label>
        <input value={valor.pedido} onChange={(e) => set("pedido", e.target.value)} style={campo} disabled={identidadeBloqueada} />
      </div>
      <div style={{ flex: "0 1 70px" }}>
        <label style={rotulo}>Linha</label>
        <input value={valor.item} onChange={(e) => set("item", e.target.value)} style={campo} />
      </div>
      <div style={{ flex: "1 1 90px" }}>
        <label style={rotulo}>OS</label>
        <input value={valor.os} onChange={(e) => set("os", e.target.value)} style={campo} />
      </div>
      <div style={{ flex: "0 1 80px" }}>
        <label style={rotulo}>Quantidade</label>
        <input value={valor.quantidade} onChange={(e) => set("quantidade", e.target.value)} style={campo} inputMode="decimal" />
      </div>
      <div style={{ flex: "1 1 160px" }}>
        <label style={rotulo}>Cliente</label>
        <input value={valor.cliente} onChange={(e) => set("cliente", e.target.value)} style={campo} />
      </div>
      <div style={{ flex: "0 1 150px" }}>
        <label style={rotulo}>Data de entrega</label>
        <input type="date" value={valor.entrega} onChange={(e) => set("entrega", e.target.value)} style={campo} />
      </div>
    </div>
  );
}
