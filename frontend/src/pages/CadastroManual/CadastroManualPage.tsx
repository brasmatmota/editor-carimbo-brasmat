import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UploadCard } from "@/components/upload/UploadCard";
import { apiUpload, ApiError } from "@/services/api/client";
import type { Desenho } from "@/types";

/**
 * Alternativa a enviar planilha + PDFs (HomePage) pra quando so UM item
 * precisa ser cadastrado - nao compensa montar uma planilha inteira so
 * pra isso. Mesmos campos que uma linha da planilha preencheria, mais o
 * PDF anexado na mesma acao (ver POST /desenhos/manual). Ao salvar, cai
 * direto no visualizador do desenho recem-criado pra posicionar o
 * carimbo - continuidade do fluxo, sem passar pela lista.
 */
export function CadastroManualPage() {
  const navigate = useNavigate();

  const [codigoInterno, setCodigoInterno] = useState("");
  const [pedido, setPedido] = useState("");
  const [item, setItem] = useState("");
  const [os, setOs] = useState("");
  const [quantidade, setQuantidade] = useState("");
  const [cliente, setCliente] = useState("");
  const [entrega, setEntrega] = useState("");
  const [arquivoPdf, setArquivoPdf] = useState<File | null>(null);

  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const podeEnviar = codigoInterno.trim() !== "" && arquivoPdf !== null && !enviando;

  async function cadastrar(evento: FormEvent) {
    evento.preventDefault();
    if (!podeEnviar || !arquivoPdf) return;

    setEnviando(true);
    setErro(null);
    try {
      const formData = new FormData();
      formData.append("codigo_interno", codigoInterno.trim());
      if (pedido.trim()) formData.append("pedido", pedido.trim());
      if (item.trim()) formData.append("item", item.trim());
      if (os.trim()) formData.append("os", os.trim());
      if (quantidade.trim()) formData.append("quantidade", quantidade.trim());
      if (cliente.trim()) formData.append("cliente", cliente.trim());
      if (entrega) formData.append("entrega", entrega);
      formData.append("arquivo_pdf", arquivoPdf);

      const desenho = await apiUpload<Desenho>("/desenhos/manual", formData);
      navigate(`/desenhos/${desenho.id}`);
    } catch (erro) {
      setErro(erro instanceof ApiError ? erro.message : "Falha ao cadastrar o desenho.");
      setEnviando(false);
    }
  }

  return (
    <div style={{ maxWidth: 520 }}>
      <p style={{ marginBottom: 16 }}>
        <Link to="/desenhos">← Voltar para a lista</Link>
      </p>

      <h1 style={{ marginBottom: 4 }}>Cadastrar item manualmente</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 24 }}>
        Pra quando é só um item e não compensa montar uma planilha inteira - preencha os
        campos abaixo e anexe o PDF do desenho.
      </p>

      <form onSubmit={(evento) => void cadastrar(evento)}>
        <div style={{ marginBottom: 12 }}>
          <label htmlFor="codigo" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
            Código interno *
          </label>
          <input
            id="codigo"
            type="text"
            value={codigoInterno}
            onChange={(evento) => setCodigoInterno(evento.target.value)}
            style={{ width: "100%", padding: 8 }}
            autoFocus
          />
        </div>

        <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
          <div style={{ flex: 1 }}>
            <label htmlFor="pedido" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
              Pedido
            </label>
            <input
              id="pedido"
              type="text"
              value={pedido}
              onChange={(evento) => setPedido(evento.target.value)}
              style={{ width: "100%", padding: 8 }}
            />
          </div>
          <div style={{ flex: 1 }}>
            <label htmlFor="item" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
              Item
            </label>
            <input
              id="item"
              type="text"
              value={item}
              onChange={(evento) => setItem(evento.target.value)}
              style={{ width: "100%", padding: 8 }}
            />
          </div>
        </div>

        <div style={{ display: "flex", gap: 12, marginBottom: 12 }}>
          <div style={{ flex: 1 }}>
            <label htmlFor="os" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
              OS
            </label>
            <input
              id="os"
              type="text"
              value={os}
              onChange={(evento) => setOs(evento.target.value)}
              style={{ width: "100%", padding: 8 }}
            />
          </div>
          <div style={{ flex: 1 }}>
            <label htmlFor="quantidade" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
              Quantidade
            </label>
            <input
              id="quantidade"
              type="number"
              step="any"
              value={quantidade}
              onChange={(evento) => setQuantidade(evento.target.value)}
              style={{ width: "100%", padding: 8 }}
            />
          </div>
        </div>

        <div style={{ marginBottom: 12 }}>
          <label htmlFor="cliente" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
            Cliente
          </label>
          <input
            id="cliente"
            type="text"
            value={cliente}
            onChange={(evento) => setCliente(evento.target.value)}
            style={{ width: "100%", padding: 8 }}
          />
        </div>

        <div style={{ marginBottom: 20 }}>
          <label htmlFor="entrega" style={{ display: "block", marginBottom: 4, fontSize: 13 }}>
            Data de entrega
          </label>
          <input
            id="entrega"
            type="date"
            value={entrega}
            onChange={(evento) => setEntrega(evento.target.value)}
            style={{ padding: 8 }}
          />
        </div>

        <div style={{ marginBottom: 20 }}>
          <UploadCard
            title="Desenho (PDF) *"
            description="O PDF desse item - vira o desenho que vai receber o carimbo."
            accept=".pdf"
            onFilesSelected={(files) => setArquivoPdf(files[0])}
          >
            {arquivoPdf && <p style={{ fontSize: 13 }}>✅ {arquivoPdf.name}</p>}
          </UploadCard>
        </div>

        {erro && <p style={{ color: "var(--cor-alerta)", fontSize: 13, marginBottom: 12 }}>{erro}</p>}

        <button type="submit" disabled={!podeEnviar}>
          {enviando ? "Cadastrando…" : "Cadastrar e abrir carimbo"}
        </button>
      </form>
    </div>
  );
}
