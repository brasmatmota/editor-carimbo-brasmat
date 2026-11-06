import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CartaoRevisao } from "@/components/desenhos/CartaoRevisao";
import { apiGet, ApiError } from "@/services/api/client";
import { aprovarCarimbo, buscarPosicao, type PosicaoCarimbo } from "@/services/stamp/aprovacaoEmLote";
import type { Desenho } from "@/types";
import { criarFilaLimitada } from "@/utils/filaLimitada";

const buscarPosicaoNaFila = criarFilaLimitada(3);
const gravarNaFila = criarFilaLimitada(3);

function porClienteECodigo(a: Desenho, b: Desenho): number {
  return (a.cliente ?? "").localeCompare(b.cliente ?? "") || a.codigo_interno.localeCompare(b.codigo_interno);
}

/**
 * Revisão em grade: todos os desenhos pendentes de uma vez, com o carimbo
 * já na posição sugerida. O usuário confere com os olhos e aprova; só o
 * que estiver torto precisa abrir. A posição sugerida só é gravada depois
 * dessa aprovação (regra do produto: a IA sugere, quem decide é o usuário).
 */
export function RevisarPage() {
  const [desenhos, setDesenhos] = useState<Desenho[] | null>(null);
  const [erroFila, setErroFila] = useState<string | null>(null);
  const [posicoes, setPosicoes] = useState<Record<number, PosicaoCarimbo | null>>({});
  const [desmarcados, setDesmarcados] = useState<Set<number>>(new Set());
  const [miniaturasProntas, setMiniaturasProntas] = useState<Set<number>>(new Set());
  const [erros, setErros] = useState<Record<number, string>>({});
  const [gravandoIds, setGravandoIds] = useState<Set<number>>(new Set());
  const [progresso, setProgresso] = useState<{ feitos: number; total: number } | null>(null);
  const [gravados, setGravados] = useState(0);

  useEffect(() => {
    let cancelado = false;
    apiGet<Desenho[]>("/desenhos")
      .then((fila) => {
        if (cancelado) return;
        const pendentes = fila.filter((desenho) => desenho.encontrado && !desenho.carimbado).sort(porClienteECodigo);
        setDesenhos(pendentes);
        pendentes.forEach((desenho) => {
          void buscarPosicaoNaFila(() => (cancelado ? Promise.resolve(null) : buscarPosicao(desenho.id)))
            .catch(() => null)
            .then((posicao) => {
              if (!cancelado) setPosicoes((atuais) => ({ ...atuais, [desenho.id]: posicao }));
            });
        });
      })
      .catch(() => {
        if (!cancelado) setErroFila("Não foi possível carregar a fila de desenhos.");
      });
    return () => {
      cancelado = true;
    };
  }, []);

  // Só entra na aprovação o que o usuário já pode ver: aprovar é conferir.
  const aprovaveis = (desenhos ?? []).filter(
    (desenho) => posicoes[desenho.id] && miniaturasProntas.has(desenho.id) && !desmarcados.has(desenho.id)
  );
  const aindaBuscando = (desenhos ?? []).some((desenho) => posicoes[desenho.id] === undefined);
  const ocupado = progresso !== null;

  function alternar(id: number) {
    setDesmarcados((atuais) => {
      const novos = new Set(atuais);
      if (novos.has(id)) novos.delete(id);
      else novos.add(id);
      return novos;
    });
  }

  async function aprovar(id: number) {
    setGravandoIds((atuais) => new Set(atuais).add(id));
    try {
      await aprovarCarimbo(id, posicoes[id]!);
      setDesenhos((atuais) => atuais?.filter((desenho) => desenho.id !== id) ?? null);
      setGravados((atual) => atual + 1);
    } catch (erro) {
      const mensagem = erro instanceof ApiError ? erro.message : "Falha ao gravar o carimbo.";
      setErros((atuais) => ({ ...atuais, [id]: mensagem }));
    } finally {
      setGravandoIds((atuais) => {
        const novos = new Set(atuais);
        novos.delete(id);
        return novos;
      });
      setProgresso((atual) => atual && { ...atual, feitos: atual.feitos + 1 });
    }
  }

  async function aprovarSelecionados() {
    setErros({});
    setGravados(0);
    setProgresso({ feitos: 0, total: aprovaveis.length });
    // Uma falha não interrompe as outras: aprovar() registra o erro no
    // cartão daquele desenho e os demais seguem.
    await Promise.all(aprovaveis.map((desenho) => gravarNaFila(() => aprovar(desenho.id))));
    setProgresso(null);
  }

  const quantidadeErros = Object.keys(erros).length;

  return (
    <div>
      <p style={{ marginBottom: 8 }}>
        <Link to="/desenhos">← Voltar para a lista</Link>
      </p>
      <div style={{ display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap", marginBottom: 20 }}>
        <div style={{ flex: 1, minWidth: 240 }}>
          <h1 style={{ marginBottom: 4 }}>Revisar carimbos</h1>
          <p style={{ color: "var(--cor-texto-fraco)" }}>
            Confira cada carimbo. Tire a marcação do que estiver errado e aprove o resto de uma vez.
          </p>
        </div>
        {desenhos && desenhos.length > 0 && (
          <button
            className="botao-primario"
            disabled={ocupado || aprovaveis.length === 0}
            onClick={() => void aprovarSelecionados()}
          >
            {progresso ? `Gravando ${progresso.feitos} de ${progresso.total}…` : `Aprovar todos (${aprovaveis.length})`}
          </button>
        )}
      </div>

      {erroFila && <p className="texto-alerta">{erroFila}</p>}
      {!erroFila && !desenhos && <p className="texto-fraco">Carregando…</p>}
      {aindaBuscando && <p className="texto-fraco" style={{ fontSize: 13, marginBottom: 12 }}>Buscando a posição dos carimbos…</p>}
      {!ocupado && gravados > 0 && (
        <p className="texto-sucesso" style={{ fontSize: 14, marginBottom: 12 }}>
          ✓ {gravados} desenho(s) carimbado(s).
          {quantidadeErros > 0 && <span className="texto-alerta"> {quantidadeErros} com erro, marcados abaixo.</span>}
        </p>
      )}
      {desenhos && desenhos.length === 0 && (
        <p style={{ fontSize: 14 }}>
          Nenhum desenho pendente. <Link to="/desenhos">Voltar para a lista e imprimir</Link>
        </p>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: 16, alignItems: "start" }}>
        {desenhos?.map((desenho) => (
          <CartaoRevisao
            key={desenho.id}
            desenho={desenho}
            posicao={posicoes[desenho.id]}
            marcado={!desmarcados.has(desenho.id)}
            erro={erros[desenho.id]}
            gravando={gravandoIds.has(desenho.id)}
            onAlternar={() => alternar(desenho.id)}
            onMiniaturaPronta={() => setMiniaturasProntas((atuais) => new Set(atuais).add(desenho.id))}
          />
        ))}
      </div>
    </div>
  );
}
