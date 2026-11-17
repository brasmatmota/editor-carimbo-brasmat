import { useEffect, useRef, useState } from "react";
import {
  buscarDesenhos,
  type Candidato,
  prepararEnvio,
  type ResultadoBusca,
} from "@/services/pastaDesenhos/buscaAutomatica";
import {
  arquivoSumiu,
  type ArquivoNaPasta,
  escolherPasta,
  garantirPermissao,
  lembrarEscolha,
  listarDesenhos,
  navegadorSuportaPasta,
  pastaSalva,
} from "@/services/pastaDesenhos/pastaDesenhos";

type Pasta = Awaited<ReturnType<typeof escolherPasta>>;
type Etapa = "sem-pasta" | "sem-permissao" | "pronta" | "buscando" | "enviando";

interface BuscaNaPastaProps {
  /** Códigos da fila que ainda estão sem desenho. A busca roda para os
   * que ainda não foram procurados nesta visita à tela. */
  codigos: string[];
  onEnviar: (arquivos: File[]) => Promise<void>;
}

// A listagem da pasta leva alguns segundos na rede; dentro desse prazo a
// mesma lista serve para as buscas seguintes (ex: planilha enviada logo
// depois de abrir a tela).
const VALIDADE_DA_LISTAGEM_MS = 2 * 60 * 1000;

const formatoData = new Intl.DateTimeFormat("pt-BR");

/**
 * Card "Pasta de desenhos": conecta a pasta do servidor uma vez e acha
 * sozinho o desenho de cada item da fila que está sem PDF - ao enviar uma
 * planilha e também ao voltar para a tela. Só o que precisa de decisão
 * (vários arquivos, nome diferente, desenho antigo) fica na tela.
 */
export function BuscaNaPasta({ codigos, onEnviar }: BuscaNaPastaProps) {
  const [pasta, setPasta] = useState<Pasta | null>(null);
  const [etapa, setEtapa] = useState<Etapa>("sem-pasta");
  const [erro, setErro] = useState<string | null>(null);
  // Aviso de arquivo que mudou de lugar: fica até a próxima ação manual,
  // mesmo com a busca automática que roda logo em seguida.
  const [aviso, setAviso] = useState<string | null>(null);
  const [quantidadeAutomaticos, setQuantidadeAutomaticos] = useState(0);
  const [naoEncontrados, setNaoEncontrados] = useState<string[]>([]);
  const [pendentes, setPendentes] = useState<ResultadoBusca[]>([]);
  const [escolhas, setEscolhas] = useState<Record<string, string>>({});
  const jaProcurados = useRef(new Set<string>());
  const listagem = useRef<{ arquivos: ArquivoNaPasta[]; em: number } | null>(null);
  // Incrementado por "Procurar de novo" para o efeito rodar mesmo sem
  // mudança na fila.
  const [rodada, setRodada] = useState(0);

  useEffect(() => {
    void pastaSalva().then(async (salva) => {
      if (!salva) return;
      setPasta(salva);
      const liberada = (await salva.queryPermission({ mode: "read" })) === "granted";
      setEtapa(liberada ? "pronta" : "sem-permissao");
    });
  }, []);

  useEffect(() => {
    if (!pasta || etapa !== "pronta") return;
    const novos = codigos.filter((codigo) => !jaProcurados.current.has(codigo));
    if (novos.length > 0) void buscar(pasta, novos);
  }, [codigos, pasta, etapa, rodada]);

  async function conectar() {
    setErro(null);
    try {
      const escolhida = await escolherPasta();
      procurarDeNovo();
      setPasta(escolhida);
      setEtapa("pronta");
    } catch (falha) {
      if ((falha as DOMException).name !== "AbortError") setErro(mensagemDeFalha(falha, "Falha ao conectar a pasta."));
    }
  }

  async function liberar() {
    if (pasta && (await garantirPermissao(pasta))) setEtapa("pronta");
  }

  /** Esquece o que já foi procurado - o efeito acima busca tudo de novo. */
  function procurarDeNovo() {
    setAviso(null);
    jaProcurados.current.clear();
    listagem.current = null;
    setPendentes([]);
    setNaoEncontrados([]);
    setRodada((atual) => atual + 1);
  }

  /** Arquivo mudou de lugar desde a busca: refaz a busca só desses códigos,
   * com a pasta lida de novo, para oferecer onde ele está agora. */
  function procurarDeNovoOsCodigos(codigosAfetados: string[]) {
    codigosAfetados.forEach((codigo) => jaProcurados.current.delete(codigo));
    listagem.current = null;
    const afetados = new Set(codigosAfetados);
    setPendentes((atuais) => atuais.filter((item) => !afetados.has(item.codigoInterno)));
    setRodada((atual) => atual + 1);
  }

  /** Lê os arquivos escolhidos; os que sumiram da pasta voltam para a busca
   * em vez de impedir o envio dos outros. */
  async function lerParaEnvio(escolhidos: { item: ResultadoBusca; candidato: Candidato }[]) {
    const leituras = await Promise.allSettled(
      escolhidos.map(({ item, candidato }) => prepararEnvio(item.codigoNormalizado, candidato))
    );
    const arquivos: File[] = [];
    const lidos: typeof escolhidos = [];
    const sumidos: string[] = [];
    leituras.forEach((leitura, indice) => {
      if (leitura.status === "fulfilled") {
        arquivos.push(leitura.value);
        lidos.push(escolhidos[indice]);
      } else if (arquivoSumiu(leitura.reason)) {
        sumidos.push(escolhidos[indice].item.codigoInterno);
      } else {
        throw leitura.reason;
      }
    });
    if (sumidos.length > 0) {
      setAviso(
        `${sumidos.join(", ")}: o arquivo não está mais no lugar onde estava (foi movido, renomeado ou apagado). Já procurei de novo na pasta.`
      );
      procurarDeNovoOsCodigos(sumidos);
    }
    return { arquivos, lidos };
  }

  function mensagemDeFalha(falha: unknown, padrao: string): string {
    if (arquivoSumiu(falha)) {
      return `Não consegui abrir a pasta “${pasta?.name ?? "de desenhos"}”. Confira se o servidor está ligado (abra a pasta no Windows Explorer) e clique em Procurar de novo.`;
    }
    return falha instanceof Error ? falha.message : padrao;
  }

  async function arquivosDaPasta(origem: Pasta): Promise<ArquivoNaPasta[]> {
    if (!listagem.current || Date.now() - listagem.current.em > VALIDADE_DA_LISTAGEM_MS) {
      listagem.current = { arquivos: await listarDesenhos(origem), em: Date.now() };
    }
    return listagem.current.arquivos;
  }

  async function buscar(origem: Pasta, lista: string[]) {
    lista.forEach((codigo) => jaProcurados.current.add(codigo));
    setEtapa("buscando");
    setErro(null);
    try {
      const resultados = await buscarDesenhos([...new Set(lista)], await arquivosDaPasta(origem));
      const automaticos = resultados.filter((item) => item.candidatos.length > 0 && item.motivos.length === 0);
      setNaoEncontrados((atuais) => [
        ...atuais,
        ...resultados.filter((item) => item.candidatos.length === 0).map((item) => item.codigoInterno),
      ]);
      setPendentes((atuais) => [
        ...atuais,
        ...resultados.filter((item) => item.candidatos.length > 0 && item.motivos.length > 0),
      ]);
      setEscolhas((atuais) => ({
        ...atuais,
        ...Object.fromEntries(resultados.map((item) => [item.codigoInterno, item.sugerido])),
      }));
      if (automaticos.length > 0) {
        setEtapa("enviando");
        const { arquivos } = await lerParaEnvio(
          automaticos.map((item) => ({ item, candidato: candidatoSugerido(item) }))
        );
        if (arquivos.length > 0) {
          await onEnviar(arquivos);
          setQuantidadeAutomaticos((atual) => atual + arquivos.length);
        }
      }
    } catch (falha) {
      // Os códigos continuam marcados como procurados de propósito: tentar
      // de novo sozinho viraria um loop enquanto o servidor estiver fora.
      // Quem refaz é o "Procurar de novo", que a mensagem indica.
      setErro(mensagemDeFalha(falha, "Falha ao buscar na pasta."));
    } finally {
      setEtapa("pronta");
    }
  }

  async function usar(itens: ResultadoBusca[]) {
    setEtapa("enviando");
    try {
      const escolhidos = itens.map((item) => ({
        item,
        candidato: item.candidatos.find((candidato) => candidato.caminho === escolhas[item.codigoInterno])!,
      }));
      const { arquivos, lidos } = await lerParaEnvio(escolhidos);
      if (arquivos.length > 0) await onEnviar(arquivos);
      await Promise.all(lidos.map(({ item, candidato }) => lembrarEscolha(item.codigoNormalizado, candidato.caminho)));
      remover(lidos.map(({ item }) => item));
    } catch (falha) {
      setErro(mensagemDeFalha(falha, "Falha ao enviar."));
    } finally {
      setEtapa("pronta");
    }
  }

  function remover(itens: ResultadoBusca[]) {
    const codigosRemovidos = new Set(itens.map((item) => item.codigoInterno));
    setPendentes((atuais) => atuais.filter((item) => !codigosRemovidos.has(item.codigoInterno)));
  }

  // Só mostra o que continua sem desenho na fila: item resolvido por
  // outro caminho (upload manual, exclusão) some da lista sozinho.
  const naFila = new Set(codigos);
  const pendentesVisiveis = pendentes.filter((item) => naFila.has(item.codigoInterno));
  const naoEncontradosVisiveis = naoEncontrados.filter((codigo) => naFila.has(codigo));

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
          <>
            <button onClick={procurarDeNovo} style={{ fontSize: 13 }}>
              Procurar de novo
            </button>
            <button onClick={() => void conectar()} style={{ fontSize: 13 }}>
              Trocar pasta
            </button>
          </>
        )}
        {ocupado && (
          <span style={{ fontSize: 13, color: "var(--cor-texto-fraco)" }}>
            {etapa === "buscando" ? "Procurando na pasta…" : "Enviando desenhos…"}
          </span>
        )}
      </div>

      {erro && <p className="texto-alerta" style={{ fontSize: 13, marginTop: 12 }}>{erro}</p>}
      {aviso && <p style={{ fontSize: 13, marginTop: 12, color: "var(--cor-aviso)" }}>{aviso}</p>}
      {quantidadeAutomaticos > 0 && (
        <p className="texto-sucesso" style={{ fontSize: 13, marginTop: 12 }}>
          ✓ {quantidadeAutomaticos} desenho(s) encontrado(s) e enviado(s) sozinhos.
        </p>
      )}
      {naoEncontradosVisiveis.length > 0 && (
        <p style={{ fontSize: 13, marginTop: 8, color: "var(--cor-aviso)" }}>
          Não encontrados na pasta: {naoEncontradosVisiveis.join(", ")} — envie manualmente no card acima.
        </p>
      )}

      {pendentesVisiveis.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
            <strong style={{ fontSize: 14, flex: 1 }}>Precisam da sua decisão ({pendentesVisiveis.length})</strong>
            <button className="botao-primario" disabled={ocupado} onClick={() => void usar(pendentesVisiveis)}>
              Usar todos os selecionados
            </button>
          </div>
          {pendentesVisiveis.map((item) => (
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

function candidatoSugerido(item: ResultadoBusca): Candidato {
  return item.candidatos.find((candidato) => candidato.caminho === item.sugerido) ?? item.candidatos[0];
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
