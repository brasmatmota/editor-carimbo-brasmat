import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Desenho } from "@/types";
import { apiGet, apiGetBlob, apiPostJson, ApiError } from "@/services/api/client";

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
  const [destinatarioPadrao, setDestinatarioPadrao] = useState("");

  useEffect(() => {
    apiGet<{ destinatario_padrao: string }>("/desenhos/destinatario-padrao")
      .then((resposta) => setDestinatarioPadrao(resposta.destinatario_padrao))
      .catch(() => {
        // Sem destinatario padrao configurado - o campo fica vazio, o usuario preenche na hora.
      });
  }, []);

  // So entra na fila de acao quem ainda nao foi impresso - uma vez
  // concluida a impressao do grupo, ele sai daqui (ver botao "Concluir
  // impressao" em ImprimirPage e a aba "Impressos" da HomePage).
  const carimbados = desenhos.filter((desenho) => desenho.carimbado && !desenho.impresso);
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
        <GrupoCor
          rotulo="Todos"
          cor={null}
          quantidade={carimbados.length}
          destinatarioPadrao={destinatarioPadrao}
        />
        {ORDEM_CORES.filter((cor) => contagemPorCor.has(cor)).map((cor) => (
          <GrupoCor
            key={cor}
            rotulo={cor}
            cor={cor}
            quantidade={contagemPorCor.get(cor) ?? 0}
            destinatarioPadrao={destinatarioPadrao}
          />
        ))}
      </div>
    </div>
  );
}

function GrupoCor({
  rotulo,
  cor,
  quantidade,
  destinatarioPadrao,
}: {
  rotulo: string;
  cor: string | null;
  quantidade: number;
  destinatarioPadrao: string;
}) {
  const estilo = cor ? CORES_IMPRESSAO[cor] : { fundo: "#e5e7eb", texto: "#1f2937" };
  const parametro = cor ? `?cor=${encodeURIComponent(cor)}` : "";
  const rotaImprimir = `/imprimir/${cor ?? "todos"}`;

  const [destinatario, setDestinatario] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [mensagem, setMensagem] = useState<{ texto: string; erro: boolean } | null>(null);

  useEffect(() => {
    if (!destinatario) setDestinatario(destinatarioPadrao);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [destinatarioPadrao]);

  async function baixarZip() {
    // Blob + link temporario (nao <a href> direto) porque a rota exige
    // o header Authorization.
    const blob = await apiGetBlob(`/desenhos/zip${parametro}`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `desenhos_carimbados_${(cor ?? "todos").toLowerCase()}.zip`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function enviarEmail() {
    setEnviando(true);
    setMensagem(null);
    try {
      await apiPostJson(`/desenhos/enviar-email${parametro}`, {
        destinatario: destinatario || null,
      });
      setMensagem({ texto: "E-mail enviado.", erro: false });
    } catch (erro) {
      const texto = erro instanceof ApiError ? erro.message : "Falha ao enviar e-mail.";
      setMensagem({ texto, erro: true });
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div
      style={{
        border: "1px solid var(--cor-borda)",
        borderRadius: 8,
        padding: 12,
        minWidth: 220,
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
      <p style={{ fontSize: 13, color: "var(--cor-texto-fraco)", margin: "4px 0 8px" }}>
        {quantidade} desenho(s)
      </p>
      <div style={{ display: "flex", gap: 8, fontSize: 13, marginBottom: 8 }}>
        <Link to={rotaImprimir}>Imprimir</Link>
        <button type="button" onClick={() => void baixarZip()} style={{ fontSize: 13 }}>
          Baixar ZIP
        </button>
      </div>
      <div style={{ display: "flex", gap: 6 }}>
        <input
          type="email"
          value={destinatario}
          onChange={(evento) => setDestinatario(evento.target.value)}
          placeholder="destinatario@empresa.com"
          style={{ flex: 1, fontSize: 12, padding: "4px 6px", minWidth: 0 }}
        />
        <button
          type="button"
          onClick={enviarEmail}
          disabled={enviando || !destinatario}
          style={{ fontSize: 12, whiteSpace: "nowrap" }}
        >
          {enviando ? "Enviando…" : "Enviar por e-mail"}
        </button>
      </div>
      {mensagem && (
        <p style={{ fontSize: 12, marginTop: 6, color: mensagem.erro ? "var(--cor-alerta)" : "var(--cor-sucesso)" }}>
          {mensagem.texto}
        </p>
      )}
    </div>
  );
}
