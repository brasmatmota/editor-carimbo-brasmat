import { useState } from "react";
import { Link } from "react-router-dom";
import { apiDelete, apiPostJson, ApiError } from "@/services/api/client";
import { AvisoRecarimbo } from "@/components/desenhos/AvisoRecarimbo";
import { BadgeEntrega } from "@/components/desenhos/BadgeEntrega";
import type { Desenho } from "@/types";

interface DesenhosListProps {
  desenhos: Desenho[];
  onExcluidos?: (ids: number[]) => void;
}

// Mesmas cores do quadro fisico do PCP (folha de impressao por data de
// entrega) - ver app/services/producao/cor_impressao.py no backend.
const CORES_IMPRESSAO: Record<string, { fundo: string; texto: string }> = {
  AZUL: { fundo: "#3b82f6", texto: "#fff" },
  ROSA: { fundo: "#ec4899", texto: "#fff" },
  VERDE: { fundo: "#22c55e", texto: "#fff" },
  AMARELO: { fundo: "#eab308", texto: "#1f2937" },
};

function BadgeBucha() {
  return (
    <span
      style={{
        marginLeft: 6,
        padding: "1px 6px",
        borderRadius: 4,
        fontSize: 10,
        fontWeight: 700,
        letterSpacing: 0.4,
        background: "var(--cor-destaque-fraco)",
        color: "var(--cor-destaque)",
      }}
    >
      BUCHA
    </span>
  );
}

function BadgeCorImpressao({ cor }: { cor: Desenho["cor_impressao"] }) {
  if (!cor) {
    return <span style={{ color: "var(--cor-texto-sutil)" }}>—</span>;
  }
  const estilo = CORES_IMPRESSAO[cor];
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        backgroundColor: estilo.fundo,
        color: estilo.texto,
      }}
    >
      {cor}
    </span>
  );
}

/**
 * Tabela dos desenhos ja processados (resultado do matching Excel x PDF).
 * Extraido da HomePage porque a Etapa 4 (visualizador de PDF) vai
 * reaproveitar esta mesma lista como ponto de entrada para abrir um
 * desenho.
 */
export function DesenhosList({ desenhos, onExcluidos }: DesenhosListProps) {
  const [excluindoId, setExcluindoId] = useState<number | null>(null);
  const [selecionados, setSelecionados] = useState<Set<number>>(new Set());
  const [excluindoLote, setExcluindoLote] = useState(false);

  if (desenhos.length === 0) {
    return null;
  }

  // Seleção só vale para o que está na lista agora (itens excluídos ou
  // carimbados em outra tela saem dela).
  const idsVisiveis = new Set(desenhos.map((desenho) => desenho.id));
  const marcados = [...selecionados].filter((id) => idsVisiveis.has(id));
  const todosMarcados = marcados.length === desenhos.length;

  function alternar(id: number) {
    setSelecionados((atuais) => {
      const novos = new Set(atuais);
      if (novos.has(id)) novos.delete(id);
      else novos.add(id);
      return novos;
    });
  }

  async function excluirSelecionados() {
    if (!window.confirm(`Excluir ${marcados.length} item(ns) selecionado(s)?\n\nEssa ação não pode ser desfeita.`)) return;
    setExcluindoLote(true);
    try {
      await apiPostJson<void>("/desenhos/excluir-lote", { ids: marcados });
      onExcluidos?.(marcados);
      setSelecionados(new Set());
    } catch (erro) {
      alert(erro instanceof ApiError ? erro.message : "Falha ao excluir os itens.");
    } finally {
      setExcluindoLote(false);
    }
  }

  async function excluir(desenho: Desenho) {
    const confirmado = window.confirm(
      `Excluir o item "${desenho.codigo_interno}" (pedido ${desenho.pedido ?? "—"}, ${desenho.cliente ?? "cliente não informado"})?\n\nEssa ação não pode ser desfeita.`
    );
    if (!confirmado) return;

    setExcluindoId(desenho.id);
    try {
      await apiDelete(`/desenhos/${desenho.id}`);
      onExcluidos?.([desenho.id]);
    } catch (erro) {
      alert(erro instanceof ApiError ? erro.message : "Falha ao excluir o item.");
    } finally {
      setExcluindoId(null);
    }
  }

  return (
    <>
      {marcados.length > 0 && (
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8, fontSize: 13 }}>
          <span>{marcados.length} selecionado(s)</span>
          <button className="botao-perigo" disabled={excluindoLote} onClick={() => void excluirSelecionados()}>
            {excluindoLote ? "Excluindo…" : "Excluir selecionados"}
          </button>
          <button onClick={() => setSelecionados(new Set())}>Limpar seleção</button>
        </div>
      )}
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
        <thead>
          <tr style={{ textAlign: "left", borderBottom: "1px solid var(--cor-borda)" }}>
            <th style={{ padding: "8px 4px", width: 28 }}>
              <input
                type="checkbox"
                aria-label="Selecionar todos"
                checked={todosMarcados}
                onChange={() => setSelecionados(todosMarcados ? new Set() : new Set(idsVisiveis))}
              />
            </th>
            <th style={{ padding: "8px 4px" }}>Código</th>
            <th style={{ padding: "8px 4px" }}>Cliente</th>
            <th style={{ padding: "8px 4px" }}>Pedido</th>
            <th style={{ padding: "8px 4px" }}>Entrega</th>
            <th style={{ padding: "8px 4px" }}>Cor</th>
            <th style={{ padding: "8px 4px" }}>Status</th>
            <th style={{ padding: "8px 4px" }} />
          </tr>
        </thead>
        <tbody>
          {desenhos.map((desenho) => (
            <tr key={desenho.id} style={{ borderBottom: "1px solid var(--cor-borda)" }}>
              <td style={{ padding: "8px 4px" }}>
                <input
                  type="checkbox"
                  aria-label={`Selecionar ${desenho.codigo_interno}`}
                  checked={selecionados.has(desenho.id)}
                  onChange={() => alternar(desenho.id)}
                />
              </td>
              <td style={{ padding: "8px 4px" }}>
                {desenho.codigo_interno}
                {desenho.tipo === "bucha" && <BadgeBucha />}
              </td>
              <td style={{ padding: "8px 4px" }}>{desenho.cliente ?? "—"}</td>
              <td style={{ padding: "8px 4px" }}>{desenho.pedido ?? "—"}</td>
              <td style={{ padding: "8px 4px" }}>
                <BadgeEntrega entrega={desenho.entrega} />
              </td>
              <td style={{ padding: "8px 4px" }}>
                <BadgeCorImpressao cor={desenho.cor_impressao} />
              </td>
              <td style={{ padding: "8px 4px" }}>
                {desenho.encontrado ? (
                  <span style={{ color: "var(--cor-sucesso)" }}>✅ PDF encontrado</span>
                ) : (
                  <span style={{ color: "var(--cor-alerta)" }}>⚠️ PDF não encontrado</span>
                )}
                <div>
                  <AvisoRecarimbo motivo={desenho.motivo_recarimbo} />
                </div>
              </td>
              <td style={{ padding: "8px 4px" }}>
                {desenho.encontrado && (
                  <Link to={`/desenhos/${desenho.id}`}>Abrir</Link>
                )}
                {desenho.tipo === "bucha" && (
                  <>
                    {" "}
                    <Link to={`/buchas/${desenho.id}`}>Especificação</Link>
                  </>
                )}
                {" "}
                <button
                  type="button"
                  onClick={() => void excluir(desenho)}
                  disabled={excluindoId === desenho.id}
                  style={{
                    border: "none",
                    background: "none",
                    color: "var(--cor-alerta)",
                    cursor: "pointer",
                    padding: 0,
                    fontSize: 14,
                    textDecoration: "underline",
                  }}
                >
                  {excluindoId === desenho.id ? "Excluindo…" : "Excluir"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
