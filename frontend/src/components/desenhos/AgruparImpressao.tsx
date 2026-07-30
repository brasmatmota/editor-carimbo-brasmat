import { Link } from "react-router-dom";
import type { Desenho } from "@/types";

interface AgruparImpressaoProps {
  desenhos: Desenho[];
}

const ORDEM_CORES = ["AZUL", "ROSA", "VERDE", "AMARELO"] as const;

const CORES_IMPRESSAO: Record<string, { fundo: string; texto: string }> = {
  AZUL: { fundo: "#3b82f6", texto: "#fff" },
  ROSA: { fundo: "#ec4899", texto: "#fff" },
  VERDE: { fundo: "#22c55e", texto: "#fff" },
  AMARELO: { fundo: "#eab308", texto: "#1f2937" },
};

/**
 * Agrupa os desenhos ja carimbados por cor de impressao (regra do PCP,
 * ver backend/app/services/producao/cor_impressao.py) e oferece
 * imprimir ou baixar cada grupo de uma vez - uma vez carimbado, o
 * desenho nao precisa mais ficar preso ao pedido/cliente de origem.
 */
export function AgruparImpressao({ desenhos }: AgruparImpressaoProps) {
  const carimbados = desenhos.filter((desenho) => desenho.carimbado);
  if (carimbados.length === 0) {
    return null;
  }

  const contagemPorCor = new Map<string, number>();
  for (const desenho of carimbados) {
    if (!desenho.cor_impressao) continue;
    contagemPorCor.set(desenho.cor_impressao, (contagemPorCor.get(desenho.cor_impressao) ?? 0) + 1);
  }

  return (
    <div style={{ marginTop: 24 }}>
      <h2 style={{ fontSize: 16, marginBottom: 8 }}>Imprimir em lote</h2>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
        <GrupoCor rotulo="Todos" cor={null} quantidade={carimbados.length} />
        {ORDEM_CORES.filter((cor) => contagemPorCor.has(cor)).map((cor) => (
          <GrupoCor key={cor} rotulo={cor} cor={cor} quantidade={contagemPorCor.get(cor) ?? 0} />
        ))}
      </div>
    </div>
  );
}

function GrupoCor({
  rotulo,
  cor,
  quantidade,
}: {
  rotulo: string;
  cor: string | null;
  quantidade: number;
}) {
  const estilo = cor ? CORES_IMPRESSAO[cor] : { fundo: "#e5e7eb", texto: "#1f2937" };
  const parametro = cor ? `?cor=${encodeURIComponent(cor)}` : "";
  const rotaImprimir = `/imprimir/${cor ?? "todos"}`;

  return (
    <div
      style={{
        border: "1px solid #e2e4e8",
        borderRadius: 8,
        padding: 12,
        minWidth: 140,
      }}
    >
      <span
        style={{
          display: "inline-block",
          padding: "2px 10px",
          borderRadius: 999,
          fontSize: 12,
          fontWeight: 600,
          backgroundColor: estilo.fundo,
          color: estilo.texto,
          marginBottom: 8,
        }}
      >
        {rotulo}
      </span>
      <p style={{ fontSize: 13, color: "#6b7280", margin: "4px 0 8px" }}>
        {quantidade} desenho(s)
      </p>
      <div style={{ display: "flex", gap: 8, fontSize: 13 }}>
        <Link to={rotaImprimir}>Imprimir</Link>
        <a href={`/api/v1/desenhos/zip${parametro}`} download>
          Baixar ZIP
        </a>
      </div>
    </div>
  );
}
