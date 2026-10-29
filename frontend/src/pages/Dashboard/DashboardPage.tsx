import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet, ApiError } from "@/services/api/client";
import type { Desenho } from "@/types";
import { dentroDeDias, formatarDataHora } from "@/utils/datas";

const CORES: Record<string, string> = {
  AZUL: "#3b82f6",
  ROSA: "#ec4899",
  VERDE: "#22c55e",
  AMARELO: "#eab308",
};
const ORDEM_CORES = ["AZUL", "ROSA", "VERDE", "AMARELO"];
const DIAS_RECENTES = 7;

/**
 * Tela inicial: painel com o que precisa de atenção agora, não só um
 * ponto de upload. Tudo calculado em cima de GET /desenhos (sem rota
 * nova no backend) - contagens por etapa, fila de impressão por cor e
 * duas filas de exceção que já existiam nos dados mas não tinham lugar
 * de destaque: desenho sem PDF casado e bucha cadastrada sem OS.
 */
export function DashboardPage() {
  const [desenhos, setDesenhos] = useState<Desenho[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Desenho[]>("/desenhos")
      .then(setDesenhos)
      .catch((e) => setErro(e instanceof ApiError ? e.message : "Falha ao carregar os desenhos."));
  }, []);

  const dados = useMemo(() => {
    const todos = desenhos ?? [];
    const pendentesCarimbar = todos.filter((d) => !d.carimbado);
    const aguardandoImpressao = todos.filter((d) => d.carimbado && !d.impresso);
    const semPdf = todos.filter((d) => d.tipo !== "bucha" && !d.carimbado && !d.encontrado);
    const buchasSemOs = todos.filter((d) => d.tipo === "bucha" && !d.os);

    const porCor = new Map<string, number>();
    for (const d of aguardandoImpressao) {
      if (!d.cor_impressao) continue;
      porCor.set(d.cor_impressao, (porCor.get(d.cor_impressao) ?? 0) + 1);
    }

    const recentes = todos
      .map((d) => ({ desenho: d, data: d.impresso_em ?? d.carimbado_em }))
      .filter((x): x is { desenho: Desenho; data: string } => x.data != null && dentroDeDias(x.data, DIAS_RECENTES))
      .sort((a, b) => (a.data < b.data ? 1 : -1))
      .slice(0, 8);

    return { pendentesCarimbar, aguardandoImpressao, semPdf, buchasSemOs, porCor, recentes };
  }, [desenhos]);

  return (
    <div>
      <h1 style={{ marginBottom: 4 }}>Painel</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 24 }}>
        O que precisa de atenção agora.
      </p>

      {erro && <p style={{ color: "var(--cor-alerta)", fontSize: 13, marginBottom: 16 }}>{erro}</p>}

      {desenhos && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 16, marginBottom: 20 }}>
            <Kpi rotulo="Pendentes de carimbar" valor={dados.pendentesCarimbar.length} rota="/desenhos" />
            <Kpi rotulo="Aguardando impressão" valor={dados.aguardandoImpressao.length} rota="/desenhos" />
            <Kpi
              rotulo="Sem PDF encontrado"
              valor={dados.semPdf.length}
              rota="/desenhos"
              destaque={dados.semPdf.length > 0}
            />
            <Kpi
              rotulo="Buchas sem OS"
              valor={dados.buchasSemOs.length}
              rota="/desenhos"
              destaque={dados.buchasSemOs.length > 0}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1.1fr 1fr", gap: 16, marginBottom: 20, alignItems: "start" }}>
            <div className="card" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, marginTop: 0, marginBottom: 12 }}>Fila de impressão por cor</h2>
              {dados.aguardandoImpressao.length === 0 ? (
                <p style={{ color: "var(--cor-texto-fraco)", fontSize: 13 }}>Nada aguardando impressão.</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {ORDEM_CORES.filter((cor) => dados.porCor.has(cor)).map((cor) => (
                    <Link
                      key={cor}
                      to={`/imprimir/${cor}`}
                      style={{ display: "flex", alignItems: "center", gap: 10, textDecoration: "none", color: "inherit", fontSize: 14 }}
                    >
                      <span style={{ width: 10, height: 10, borderRadius: "50%", background: CORES[cor], flexShrink: 0 }} />
                      <span style={{ flex: 1 }}>{cor}</span>
                      <strong>{dados.porCor.get(cor)}</strong>
                    </Link>
                  ))}
                </div>
              )}
            </div>

            <div className="card" style={{ padding: 18 }}>
              <h2 style={{ fontSize: 15, marginTop: 0, marginBottom: 12 }}>Ações rápidas</h2>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, fontSize: 14 }}>
                <Link to="/desenhos">Importar planilha e PDFs</Link>
                <Link to="/cadastro-manual">Cadastrar um item manualmente</Link>
                <Link to="/cadastro-buchas">Gerar fichas de bucha/blank</Link>
              </div>
            </div>
          </div>

          {(dados.semPdf.length > 0 || dados.buchasSemOs.length > 0) && (
            <div className="card" style={{ padding: 18, marginBottom: 20, borderColor: "var(--cor-alerta-fraco)" }}>
              <h2 style={{ fontSize: 15, marginTop: 0, marginBottom: 12 }}>Precisa de atenção</h2>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {dados.semPdf.map((d) => (
                  <div key={`pdf-${d.id}`} style={{ fontSize: 14 }}>
                    ⚠️ <strong>{d.codigo_interno}</strong> (pedido {d.pedido ?? "—"}) sem PDF encontrado —{" "}
                    <Link to="/desenhos">ver na fila</Link>
                  </div>
                ))}
                {dados.buchasSemOs.map((d) => (
                  <div key={`os-${d.id}`} style={{ fontSize: 14 }}>
                    ⚠️ Bucha <strong>{d.codigo_interno}</strong> (pedido {d.pedido ?? "—"}) sem OS —{" "}
                    <Link to={`/buchas/${d.id}`}>completar</Link>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="card" style={{ padding: 18 }}>
            <h2 style={{ fontSize: 15, marginTop: 0, marginBottom: 12 }}>
              Atividade recente (últimos {DIAS_RECENTES} dias)
            </h2>
            {dados.recentes.length === 0 ? (
              <p style={{ color: "var(--cor-texto-fraco)", fontSize: 13 }}>Nada por aqui ainda.</p>
            ) : (
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
                <tbody>
                  {dados.recentes.map(({ desenho, data }) => (
                    <tr key={desenho.id} style={{ borderTop: "1px solid var(--cor-borda)" }}>
                      <td style={{ padding: "8px 4px" }}>{desenho.codigo_interno}</td>
                      <td style={{ padding: "8px 4px", color: "var(--cor-texto-fraco)" }}>{desenho.cliente ?? "—"}</td>
                      <td style={{ padding: "8px 4px", color: "var(--cor-texto-fraco)" }}>
                        {desenho.impresso ? "Impresso" : "Carimbado"} em {formatarDataHora(data)}
                      </td>
                      <td style={{ padding: "8px 4px", textAlign: "right" }}>
                        <Link to={`/desenhos/${desenho.id}`}>Abrir</Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function Kpi({ rotulo, valor, rota, destaque }: { rotulo: string; valor: number; rota: string; destaque?: boolean }) {
  return (
    <Link
      to={rota}
      className="card"
      style={{
        padding: 16,
        textDecoration: "none",
        color: "inherit",
        borderColor: destaque ? "var(--cor-alerta-fraco)" : undefined,
        background: destaque ? "var(--cor-alerta-fraco)" : undefined,
      }}
    >
      <div style={{ fontSize: 28, fontWeight: 700, color: destaque ? "var(--cor-alerta)" : "var(--cor-texto)" }}>
        {valor}
      </div>
      <div style={{ fontSize: 13, color: "var(--cor-texto-fraco)" }}>{rotulo}</div>
    </Link>
  );
}
