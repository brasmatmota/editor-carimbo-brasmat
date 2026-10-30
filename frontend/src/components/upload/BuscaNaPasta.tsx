import { useEffect, useState } from "react";
import {
  buscarDesenhos,
  type Candidato,
  prepararEnvio,
  type ResultadoBusca,
} from "@/services/pastaDesenhos/buscaAutomatica";
import {
  escolherPasta,
  garantirPermissao,
  listarDesenhos,
  navegadorSuportaPasta,
  pastaSalva,
} from "@/services/pastaDesenhos/pastaDesenhos";

type Pasta = Awaited<ReturnType<typeof escolherPasta>>;
type Etapa = "sem-pasta" | "sem-permissao" | "pronta" | "buscando" | "enviando";

interface BuscaNaPastaProps {
  /** Códigos da planilha recém-enviada; cada nova lista dispara a busca. */
  codigos: string[] | null;
  onEnviar: (arquivos: File[]) => Promise<void>;
}

const formatoData = new Intl.DateTimeFormat("pt-BR");

/**
 * Card "Pasta de desenhos": conecta a pasta do servidor uma vez e, a cada
 * planilha enviada, acha e envia sozinho os desenhos sem dúvida. Só o que
 * precisa de decisão (vários arquivos, nome diferente, desenho antigo)
 * fica na tela, já com o mais recente pré-selecionado.
 */
export function BuscaNaPasta({ codigos, onEnviar }: BuscaNaPastaProps) {
  const [pasta, setPasta] = useState<Pasta | null>(null);
  const [etapa, setEtapa] = useState<Etapa>("sem-pasta");
  const [erro, setErro] = useState<string | null>(null);
  const [enviadosSozinhos, setEnviadosSozinhos] = useState<string[]>([]);
  const [naoEncontrados, setNaoEncontrados] = useState<string[]>([]);
  const [pendentes, setPendentes] = useState<ResultadoBusca[]>([]);
  const [escolhas, setEscolhas] = useState<Record<string, string>>({});

  useEffect(() => {
    void pastaSalva().then(async (salva) => {
      if (!salva) return;
      setPasta(salva);
      const liberada = (await salva.queryPermission({ mode: "read" })) === "granted";
      setEtapa(liberada ? "pronta" : "sem-permissao");
    });
  }, []);

  useEffect(() => {
    if (codigos && codigos.length > 0 && pasta && etapa === "pronta") {
      void buscar(pasta, codigos);
    }
    // Só uma planilha nova deve disparar a busca, não a mudança de etapa.
  }, [codigos]);

  async function conectar() {
    setErro(null);
    try {
      const escolhida = await escolherPasta();
      setPasta(escolhida);
      setEtapa("pronta");
      if (codigos?.length) await buscar(escolhida, codigos);
    } catch (falha) {
      if ((falha as DOMException).name !== "AbortError") setErro((falha as Error).message);
    }
  }

  async function liberar() {
    if (!pasta) return;
    if (await garantirPermissao(pasta)) {
      setEtapa("pronta");
      if (codigos?.length) await buscar(pasta, codigos);
    }
  }

  async function buscar(origem: Pasta, lista: string[]) {
    setEtapa("buscando");
    setErro(null);
    try {
      const resultados = await buscarDesenhos([...new Set(lista)], await listarDesenhos(origem));
      const automaticos = resultados.filter((item) => item.candidatos.length > 0 && item.motivos.length === 0);
      setNaoEncontrados(resultados.filter((item) => item.candidatos.length === 0).map((item) => item.codigoInterno));
      setPendentes(resultados.filter((item) => item.candidatos.length > 0 && item.motivos.length > 0));
      setEscolhas(
        Object.fromEntries(resultados.map((item) => [item.codigoInterno, item.candidatos[0]?.caminho ?? ""]))
      );
      setEtapa("enviando");
      await onEnviar(
        await Promise.all(automaticos.map((item) => prepararEnvio(item.codigoNormalizado, item.candidatos[0])))
      );
      setEnviadosSozinhos(automaticos.map((item) => item.codigoInterno));
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : "Falha ao buscar na pasta.");
    } finally {
      setEtapa("pronta");
    }
  }

  async function usar(itens: ResultadoBusca[]) {
    setEtapa("enviando");
    try {
      const arquivos = await Promise.all(
        itens.map((item) =>
          prepararEnvio(
            item.codigoNormalizado,
            item.candidatos.find((candidato) => candidato.caminho === escolhas[item.codigoInterno])!
          )
        )
      );
      await onEnviar(arquivos);
      remover(itens);
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : "Falha ao enviar.");
    } finally {
      setEtapa("pronta");
    }
  }

  function remover(itens: ResultadoBusca[]) {
    const codigosRemovidos = new Set(itens.map((item) => item.codigoInterno));
    setPendentes((atuais) => atuais.filter((item) => !codigosRemovidos.has(item.codigoInterno)));
  }

  const ocupado = etapa === "buscando" || etapa === "enviando";

  return (
    <div className="card" style={{ padding: 24, marginTop: 16 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          <h2 style={{ fontSize: 16, marginBottom: 4 }}>Pasta de desenhos</h2>
          <p style={{ fontSize: 13, color: "var(--cor-texto-fraco)" }}>
            {!navegadorSuportaPasta()
              ? "Este navegador não acessa pastas. Use Chrome, Edge ou Opera."
              : pasta
                ? `Ao enviar a planilha, os desenhos são buscados em “${pasta.name}”.`
                : "Conecte a pasta do servidor uma vez e os desenhos passam a ser buscados sozinhos."}
          </p>
        </div>
        {navegadorSuportaPasta() && etapa === "sem-pasta" && (
          <button className="botao-primario" onClick={() => void conectar()}>
            Conectar pasta
          </button>
        )}
        {etapa === "sem-permissao" && (
          <button className="botao-primario" onClick={() => void liberar()}>
            Liberar acesso
          </button>
        )}
        {pasta && !ocupado && etapa !== "sem-permissao" && (
          <button onClick={() => void conectar()} style={{ fontSize: 13 }}>
            Trocar pasta
          </button>
        )}
        {ocupado && (
          <span style={{ fontSize: 13, color: "var(--cor-texto-fraco)" }}>
            {etapa === "buscando" ? "Procurando na pasta…" : "Enviando desenhos…"}
          </span>
        )}
      </div>

      {erro && <p className="texto-alerta" style={{ fontSize: 13, marginTop: 12 }}>{erro}</p>}
      {enviadosSozinhos.length > 0 && (
        <p className="texto-sucesso" style={{ fontSize: 13, marginTop: 12 }}>
          ✓ {enviadosSozinhos.length} desenho(s) encontrado(s) e enviado(s) sozinhos.
        </p>
      )}
      {naoEncontrados.length > 0 && (
        <p style={{ fontSize: 13, marginTop: 8, color: "var(--cor-aviso)" }}>
          Não encontrados na pasta: {naoEncontrados.join(", ")} — envie manualmente abaixo.
        </p>
      )}

      {pendentes.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
            <strong style={{ fontSize: 14, flex: 1 }}>Precisam da sua decisão ({pendentes.length})</strong>
            <button className="botao-primario" disabled={ocupado} onClick={() => void usar(pendentes)}>
              Usar todos os selecionados
            </button>
          </div>
          {pendentes.map((item) => (
            <ItemPendente
              key={item.codigoInterno}
              item={item}
              escolhido={escolhas[item.codigoInterno]}
              ocupado={ocupado}
              onEscolher={(caminho) => setEscolhas((atuais) => ({ ...atuais, [item.codigoInterno]: caminho }))}
              onUsar={() => void usar([item])}
              onIgnorar={() => remover([item])}
            />
          ))}
        </div>
      )}
    </div>
  );
}

interface ItemPendenteProps {
  item: ResultadoBusca;
  escolhido: string;
  ocupado: boolean;
  onEscolher: (caminho: string) => void;
  onUsar: () => void;
  onIgnorar: () => void;
}

function ItemPendente({ item, escolhido, ocupado, onEscolher, onUsar, onIgnorar }: ItemPendenteProps) {
  return (
    <div style={{ borderTop: "1px solid var(--cor-borda)", padding: "12px 0" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
        <strong style={{ fontSize: 14 }}>{item.codigoInterno}</strong>
        {item.motivos.map((motivo) => (
          <span
            key={motivo}
            style={{
              fontSize: 11,
              padding: "2px 8px",
              borderRadius: 999,
              background: "var(--cor-aviso-fraco)",
              color: "var(--cor-aviso)",
            }}
          >
            {motivo}
          </span>
        ))}
        <span style={{ flex: 1 }} />
        <button className="botao-primario" disabled={ocupado} onClick={onUsar} style={{ fontSize: 13 }}>
          Usar
        </button>
        <button disabled={ocupado} onClick={onIgnorar} style={{ fontSize: 13 }}>
          Ignorar
        </button>
      </div>
      {item.candidatos.map((candidato) => (
        <LinhaCandidato
          key={candidato.caminho}
          candidato={candidato}
          grupo={item.codigoInterno}
          marcado={candidato.caminho === escolhido}
          onEscolher={() => onEscolher(candidato.caminho)}
        />
      ))}
    </div>
  );
}

function LinhaCandidato({
  candidato,
  grupo,
  marcado,
  onEscolher,
}: {
  candidato: Candidato;
  grupo: string;
  marcado: boolean;
  onEscolher: () => void;
}) {
  return (
    <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, padding: "3px 0", cursor: "pointer" }}>
      <input type="radio" name={grupo} checked={marcado} onChange={onEscolher} />
      <span style={{ flex: 1, wordBreak: "break-all" }}>{candidato.caminho}</span>
      <span className={candidato.antigo ? "texto-alerta" : "texto-fraco"} style={{ whiteSpace: "nowrap" }}>
        {formatoData.format(candidato.modificadoEm)}
        {candidato.antigo && " · antigo"}
      </span>
    </label>
  );
}
