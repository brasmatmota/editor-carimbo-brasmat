import { Link } from "react-router-dom";
import type { Desenho } from "@/types";

interface DesenhosListProps {
  desenhos: Desenho[];
}

/**
 * Tabela dos desenhos ja processados (resultado do matching Excel x PDF).
 * Extraido da HomePage porque a Etapa 4 (visualizador de PDF) vai
 * reaproveitar esta mesma lista como ponto de entrada para abrir um
 * desenho.
 */
export function DesenhosList({ desenhos }: DesenhosListProps) {
  if (desenhos.length === 0) {
    return null;
  }

  return (
    <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
      <thead>
        <tr style={{ textAlign: "left", borderBottom: "1px solid #e2e4e8" }}>
          <th style={{ padding: "8px 4px" }}>Código</th>
          <th style={{ padding: "8px 4px" }}>Cliente</th>
          <th style={{ padding: "8px 4px" }}>Pedido</th>
          <th style={{ padding: "8px 4px" }}>Status</th>
          <th style={{ padding: "8px 4px" }} />
        </tr>
      </thead>
      <tbody>
        {desenhos.map((desenho) => (
          <tr key={desenho.id} style={{ borderBottom: "1px solid #f1f2f4" }}>
            <td style={{ padding: "8px 4px" }}>{desenho.codigo_interno}</td>
            <td style={{ padding: "8px 4px" }}>{desenho.cliente ?? "—"}</td>
            <td style={{ padding: "8px 4px" }}>{desenho.pedido ?? "—"}</td>
            <td style={{ padding: "8px 4px" }}>
              {desenho.encontrado ? (
                <span style={{ color: "#15803d" }}>✅ PDF encontrado</span>
              ) : (
                <span style={{ color: "#b91c1c" }}>⚠️ PDF não encontrado</span>
              )}
            </td>
            <td style={{ padding: "8px 4px" }}>
              {desenho.encontrado && (
                <Link to={`/desenhos/${desenho.id}`}>Abrir</Link>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
