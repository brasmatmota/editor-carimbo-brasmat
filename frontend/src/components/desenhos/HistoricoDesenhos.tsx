import { useState } from "react";
import { Link } from "react-router-dom";
import type { Desenho } from "@/types";
import { dentroDeDias, formatarDataHora } from "@/utils/datas";

interface HistoricoDesenhosProps {
  desenhos: Desenho[];
  /** Extrai a data relevante (ISO) do desenho, ou null se nao pertence a este historico. */
  dataEm: (desenho: Desenho) => string | null;
  colunaData: string;
  textoVazio: string;
  textoVazioRecentes: string;
}

const DIAS_RECENTES = 7;

/**
 * Tabela generica de "desenhos que ja passaram por uma etapa" (carimbado
 * ou impresso), com a mesma regra em ambos os casos: mostra so os
 * ultimos 7 dias por padrao (o que importa no dia a dia), com opcao de
 * expandir pro historico completo - nada e apagado do banco, so
 * escondido por padrao (ver [[project-editor-carimbo-business-rules]]).
 */
export function HistoricoDesenhos({
  desenhos,
  dataEm,
  colunaData,
  textoVazio,
  textoVazioRecentes,
}: HistoricoDesenhosProps) {
  const [mostrarTudo, setMostrarTudo] = useState(false);

  const itens = desenhos
    .map((desenho) => ({ desenho, data: dataEm(desenho) }))
    .filter((item): item is { desenho: Desenho; data: string } => item.data !== null)
    .sort((a, b) => (a.data < b.data ? 1 : -1));

  const visiveis = mostrarTudo ? itens : itens.filter((item) => dentroDeDias(item.data, DIAS_RECENTES));

  if (itens.length === 0) {
    return <p style={{ color: "var(--cor-texto-fraco)", fontSize: 14 }}>{textoVazio}</p>;
  }

  return (
    <div>
      <div style={{ marginBottom: 8 }}>
        <button type="button" onClick={() => setMostrarTudo((atual) => !atual)}>
          {mostrarTudo
            ? `Mostrar só os últimos ${DIAS_RECENTES} dias`
            : `Mostrar histórico completo (${itens.length})`}
        </button>
      </div>

      {visiveis.length === 0 ? (
        <p style={{ color: "var(--cor-texto-fraco)", fontSize: 14 }}>{textoVazioRecentes}</p>
      ) : (
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
          <thead>
            <tr style={{ textAlign: "left", borderBottom: "1px solid var(--cor-borda)" }}>
              <th style={{ padding: "8px 4px" }}>Código</th>
              <th style={{ padding: "8px 4px" }}>Cliente</th>
              <th style={{ padding: "8px 4px" }}>Pedido</th>
              <th style={{ padding: "8px 4px" }}>{colunaData}</th>
              <th style={{ padding: "8px 4px" }} />
            </tr>
          </thead>
          <tbody>
            {visiveis.map(({ desenho, data }) => (
              <tr key={desenho.id} style={{ borderBottom: "1px solid var(--cor-borda)" }}>
                <td style={{ padding: "8px 4px" }}>
                  {desenho.codigo_interno}
                  {desenho.tipo === "bucha" && (
                    <span
                      style={{
                        marginLeft: 6, padding: "1px 6px", borderRadius: 4, fontSize: 10,
                        fontWeight: 700, letterSpacing: 0.4, background: "var(--cor-destaque-fraco)", color: "var(--cor-destaque)",
                      }}
                    >
                      BUCHA
                    </span>
                  )}
                </td>
                <td style={{ padding: "8px 4px" }}>{desenho.cliente ?? "—"}</td>
                <td style={{ padding: "8px 4px" }}>{desenho.pedido ?? "—"}</td>
                <td style={{ padding: "8px 4px", color: "var(--cor-sucesso)" }}>✅ {formatarDataHora(data)}</td>
                <td style={{ padding: "8px 4px" }}>
                  <Link to={`/desenhos/${desenho.id}`}>Abrir</Link>
                  {desenho.tipo === "bucha" && (
                    <>
                      {" · "}
                      <Link to={`/buchas/${desenho.id}`}>Especificação</Link>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
