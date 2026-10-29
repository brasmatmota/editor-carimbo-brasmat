import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  DadosPedidoCampos,
  type DadosPedidoEdicao,
  dadosPedidoVazio,
} from "@/components/buchas/DadosPedidoCampos";
import {
  LinhaBuchaCampos,
  type LinhaBuchaEdicao,
  linhaValida,
  linhaVazia,
  paraNumero,
} from "@/components/buchas/LinhaBuchaCampos";
import { apiGet, apiPut, ApiError } from "@/services/api/client";
import type { Desenho, EspecificacaoBucha } from "@/types";

/**
 * Edição de uma bucha já cadastrada: a especificação de engenharia e os
 * dados de pedido (útil, por exemplo, para lançar a OS depois). Ao
 * salvar, o backend regera a ficha e regrava o carimbo (PUT /buchas/{id}).
 */
export function EspecificacaoBuchaPage() {
  const { id } = useParams<{ id: string }>();
  const desenhoId = Number(id);
  const navigate = useNavigate();

  const [linha, setLinha] = useState<LinhaBuchaEdicao | null>(null);
  const [dados, setDados] = useState<DadosPedidoEdicao>(dadosPedidoVazio());
  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<EspecificacaoBucha>(`/buchas/${desenhoId}`),
      apiGet<Desenho[]>("/desenhos"),
    ])
      .then(([spec, desenhos]) => {
        const nb = (n: number) => String(n).replace(".", ",");
        setLinha({
          ...linhaVazia(),
          descricao_cliente: spec.descricao_cliente,
          grade: spec.grade,
          acabamento: spec.acabamento,
          medidas_base: spec.medidas_base,
          diametro_externo: nb(spec.diametro_externo),
          diametro_interno: nb(spec.diametro_interno),
          comprimento: nb(spec.comprimento),
          observacoes: spec.observacoes ?? "",
        });
        const d = desenhos.find((x) => x.id === desenhoId);
        if (d) {
          setDados({
            codigo_interno: d.codigo_interno,
            pedido: d.pedido ?? "",
            item: d.item ?? "",
            os: d.os ?? "",
            quantidade: d.quantidade != null ? String(d.quantidade) : "",
            cliente: d.cliente ?? "",
            entrega: d.entrega ?? "",
          });
        }
      })
      .catch((e) => setErro(e instanceof ApiError ? e.message : "Falha ao carregar a especificação."));
  }, [desenhoId]);

  async function salvar() {
    if (!linha) return;
    setSalvando(true);
    setErro(null);
    try {
      const t = (s: string) => s.trim() || null;
      await apiPut<Desenho>(`/buchas/${desenhoId}`, {
        desenho_id: desenhoId,
        item: t(dados.item),
        os: t(dados.os),
        quantidade: dados.quantidade.trim() ? paraNumero(dados.quantidade) : null,
        cliente: t(dados.cliente),
        entrega: dados.entrega || null,
        descricao_cliente: linha.descricao_cliente.trim(),
        grade: linha.grade.trim(),
        acabamento: linha.acabamento,
        medidas_base: linha.medidas_base,
        diametro_externo: paraNumero(linha.diametro_externo),
        diametro_interno: paraNumero(linha.diametro_interno),
        comprimento: paraNumero(linha.comprimento),
        observacoes: t(linha.observacoes),
      });
      navigate(`/desenhos/${desenhoId}`);
    } catch (e) {
      setErro(e instanceof ApiError ? e.message : "Falha ao salvar.");
      setSalvando(false);
    }
  }

  return (
    <div style={{ maxWidth: 820 }}>
      <p style={{ marginBottom: 16 }}>
        <Link to="/desenhos">← Voltar para a lista</Link>
      </p>
      <h1 style={{ marginBottom: 4 }}>Editar bucha</h1>
      <p style={{ color: "var(--cor-texto-fraco)", marginBottom: 20 }}>
        {dados.codigo_interno || `Desenho #${desenhoId}`} — salvar regera a ficha e o carimbo.
      </p>

      {erro && <p style={{ color: "var(--cor-alerta)", fontSize: 13, marginBottom: 12 }}>{erro}</p>}

      {linha && (
        <>
          <DadosPedidoCampos valor={dados} onChange={setDados} identidadeBloqueada />
          <div style={{ height: 16 }} />
          <LinhaBuchaCampos valor={linha} onChange={setLinha} />
          <div style={{ marginTop: 20 }}>
            <button type="button" onClick={() => void salvar()} disabled={salvando || !linhaValida(linha)}>
              {salvando ? "Salvando…" : "Salvar e regerar a ficha"}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
