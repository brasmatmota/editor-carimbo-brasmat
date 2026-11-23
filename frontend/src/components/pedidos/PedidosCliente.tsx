import { useEffect, useState } from "react";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiDelete, apiGet, apiUpload, ApiError } from "@/services/api/client";

/** Espelha ConferenciaRead (backend/app/schemas/pedido_cliente.py). */
interface ItemConferido {
  item: string;
  codigo: string;
  quantidade: number;
  tipo: "venda" | "industrializacao";
  situacao: "ok" | "faltando";
  divergencias: string[];
}

interface Conferencia {
  id: number;
  numero: string;
  cliente: string;
  nome_arquivo: string;
  enviado_em: string;
  total_itens: number;
  faltando_venda: number;
  faltando_industrializacao: number;
  com_divergencia: number;
  sobrando: string[];
  itens: ItemConferido[];
}

interface ResultadoAnexos {
  conferencias: Conferencia[];
  erros: { arquivo: string; mensagem: string }[];
}

interface PedidosClienteProps {
  /** Muda a cada atualização da fila: a conferência é refeita, e o alerta
   * some sozinho quando o relatório com o item que faltava chega. */
  versaoDaFila: unknown;
  /** Quantos itens de VENDA estão no pedido do cliente e não no relatório -
   * a tela mostra no topo (é o que deixa um desenho fora da produção). */
  onFaltandoVenda?: (quantidade: number) => void;
}

const tipoRotulo = (tipo: ItemConferido["tipo"]) => (tipo === "venda" ? "venda" : "industrialização");

function temProblema(conferencia: Conferencia): boolean {
  return (
    conferencia.faltando_venda + conferencia.faltando_industrializacao + conferencia.com_divergencia > 0 ||
    conferencia.sobrando.length > 0
  );
}

/**
 * Pedido de compra do cliente anexado e conferido item a item com o
 * relatório do ERP - pega o item que o relatório deixou de fora (caso real:
 * pedido com venda 1 a 6 e relatório só com 1 a 5). Hoje lê o da Metalac.
 */
export function PedidosCliente({ versaoDaFila, onFaltandoVenda }: PedidosClienteProps) {
  const [conferencias, setConferencias] = useState<Conferencia[]>([]);
  const [enviando, setEnviando] = useState(false);
  const [erros, setErros] = useState<string[]>([]);

  function recarregar() {
    apiGet<Conferencia[]>("/pedidos-cliente/conferencia")
      .then(setConferencias)
      .catch(() => {
        // Silencioso: sem backend, o card de envio já avisa ao usar.
      });
  }

  useEffect(recarregar, [versaoDaFila]);

  useEffect(() => {
    onFaltandoVenda?.(conferencias.reduce((total, conferencia) => total + conferencia.faltando_venda, 0));
  }, [conferencias, onFaltandoVenda]);

  async function anexar(arquivos: FileList) {
    setEnviando(true);
    setErros([]);
    try {
      const formData = new FormData();
      Array.from(arquivos).forEach((arquivo) => formData.append("arquivos", arquivo));
      const resultado = await apiUpload<ResultadoAnexos>("/pedidos-cliente", formData);
      setErros(resultado.erros.map((erro) => `${erro.arquivo}: ${erro.mensagem}`));
      recarregar();
    } catch (erro) {
      setErros([erro instanceof ApiError ? erro.message : "Falha ao anexar o pedido."]);
    } finally {
      setEnviando(false);
    }
  }

  async function remover(conferencia: Conferencia) {
    if (!window.confirm(`Remover o pedido do cliente ${conferencia.numero} da conferência?`)) return;
    try {
      await apiDelete(`/pedidos-cliente/${conferencia.id}`);
      setConferencias((atuais) => atuais.filter((atual) => atual.id !== conferencia.id));
    } catch (erro) {
      alert(erro instanceof ApiError ? erro.message : "Falha ao remover.");
    }
  }

  return (
    <div id="pedidos-cliente" style={{ marginTop: 16 }}>
      <UploadCard
        title="Pedidos do cliente"
        description="Anexe o PDF do pedido de compra para conferir se todos os itens vieram no relatório. Por enquanto: Metalac."
        accept=".pdf"
        multiple
        disabled={enviando}
        onFilesSelected={(arquivos) => void anexar(arquivos)}
      >
        {erros.map((erro) => (
          <p key={erro} className="texto-alerta" style={{ fontSize: 13, margin: "0 0 6px" }}>
            {erro}
          </p>
        ))}
        {conferencias.map((conferencia) => (
          <LinhaConferencia key={conferencia.id} conferencia={conferencia} onRemover={() => void remover(conferencia)} />
        ))}
      </UploadCard>
    </div>
  );
}

function LinhaConferencia({ conferencia, onRemover }: { conferencia: Conferencia; onRemover: () => void }) {
  const problemas = conferencia.itens.filter((item) => item.situacao === "faltando" || item.divergencias.length > 0);
  const resumo: { texto: string; cor: string }[] = [];
  if (conferencia.faltando_venda > 0) {
    resumo.push({ texto: `${conferencia.faltando_venda} de venda não veio no relatório`, cor: "var(--cor-alerta)" });
  }
  if (conferencia.faltando_industrializacao > 0) {
    resumo.push({ texto: `${conferencia.faltando_industrializacao} de industrialização não veio`, cor: "var(--cor-aviso)" });
  }
  if (conferencia.com_divergencia > 0) {
    resumo.push({ texto: `${conferencia.com_divergencia} com divergência`, cor: "var(--cor-aviso)" });
  }
  if (conferencia.sobrando.length > 0) {
    resumo.push({ texto: `item ${conferencia.sobrando.join(", ")} no relatório e não no pedido`, cor: "var(--cor-aviso)" });
  }

  return (
    <details open={conferencia.faltando_venda > 0} style={{ borderTop: "1px solid var(--cor-borda)", padding: "10px 0", fontSize: 13 }}>
      <summary style={{ cursor: "pointer", display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <strong>Pedido {conferencia.numero}</strong>
        <span className="texto-fraco">
          {conferencia.cliente} · {conferencia.total_itens} itens
        </span>
        {temProblema(conferencia) ? (
          resumir(resumo)
        ) : (
          <span className="texto-sucesso">✓ todos os itens vieram no relatório</span>
        )}
        <span style={{ flex: 1 }} />
        <button
          onClick={(evento) => {
            evento.preventDefault();
            onRemover();
          }}
          style={{ fontSize: 12 }}
        >
          Remover
        </button>
      </summary>
      {problemas.length > 0 && (
        <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
          {problemas.map((item) => (
            <li key={item.item} style={{ margin: "3px 0" }}>
              Item {item.item} · {item.codigo} · qtd {item.quantidade} ({tipoRotulo(item.tipo)}) —{" "}
              {item.situacao === "faltando" ? (
                <span style={{ color: item.tipo === "venda" ? "var(--cor-alerta)" : "var(--cor-aviso)" }}>
                  não veio no relatório
                </span>
              ) : (
                <span style={{ color: "var(--cor-aviso)" }}>{item.divergencias.join("; ")}</span>
              )}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

function resumir(partes: { texto: string; cor: string }[]) {
  return partes.map((parte) => (
    <span key={parte.texto} style={{ color: parte.cor, fontWeight: 600 }}>
      {parte.texto}
    </span>
  ));
}
