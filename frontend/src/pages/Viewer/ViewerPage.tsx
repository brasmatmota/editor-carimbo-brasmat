import * as pdfjsLib from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { BotaoAtivo } from "@/components/common/BotaoAtivo";
import { type CaixaRelativa, EditableBox } from "@/components/common/EditableBox";
import { type ModoMarcacao, MarcacoesLayer } from "@/components/common/MarcacoesLayer";
import { type ModoRecorte, RecortesLayer } from "@/components/common/RecortesLayer";
import { apiDelete, apiGet, apiGetBlob, apiPost, apiPostJson, apiPut, ApiError } from "@/services/api/client";
import {
  calcularLayoutCarimbo,
  camposDoDesenho,
  POSICOES_RODAPE,
  ROTULO_POSICAO_RODAPE,
  TAMANHO_FONTE_RODAPE,
} from "@/services/stamp/layoutPreview";
import type { Alinhamento, Desenho, Layout, Marcacao, PosicaoRodape, Recorte, SugestaoPosicao, TipoMarcacao } from "@/types";

// Espessura padrao (px de tela) para o proximo grifo/rabisco desenhado -
// grifo comeca mais grosso (marca-texto), rabisco mais fino (caneta).
const ESPESSURA_PADRAO: Record<TipoMarcacao, number> = { grifo: 10, rabisco: 3 };

// Uniao de todas as ferramentas do visualizador - so uma ativa por vez.
// "mover" (caixa do carimbo) e o modo neutro/padrao; os demais desligam
// a interacao da caixa e ligam a camada correspondente (ver
// MarcacoesLayer/RecortesLayer mais abaixo).
type ModoFerramenta = "mover" | Exclude<ModoMarcacao, null> | ModoRecorte;

// Escala fixa usada pra renderizar a pagina no canvas (ver useEffect de
// render mais abaixo) - reaproveitada tambem pra converter espessura de
// pixels de tela pra pontos PDF (unidade que o backend usa), ja que
// viewport.width = larguraDaPaginaEmPontos * ESCALA_RENDER.
const ESCALA_RENDER = 1.5;

// Delay do debounce ao ajustar a espessura de uma marcacao ja selecionada
// pelo slider - o evento de "range" dispara a cada pixel arrastado; sem
// isso, cada tick viraria uma chamada PUT separada.
const DEBOUNCE_ESPESSURA_MS = 400;

// Precisa apontar para o worker explicitamente - sem isso, o pdf.js
// tenta resolver via CDN por padrao, o que falha em ambiente offline.
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

// Posicao/tamanho padrao antes de existir uma IA de sugestao (Etapa 8) ou
// um layout salvo: so um ponto de partida razoavel para o usuario ajustar.
const CAIXA_PADRAO: CaixaRelativa = { x: 0.65, y: 0.05, largura: 0.3, altura: 0.15, rotacao: 0 };
const ALINHAMENTO_PADRAO: Alinhamento = "esquerda";
const POSICAO_RODAPE_PADRAO: PosicaoRodape = "automatico";

// Espelha _ALINHAMENTO_TEXTO em backend/app/services/pdf/pdf_writer.py -
// alinha cada LINHA dentro da propria celula (nao so desloca o bloco
// inteiro), pra bater com o carimbo final de verdade.
const ALINHAMENTO_TEXTO_CSS: Record<Alinhamento, "left" | "center" | "right"> = {
  esquerda: "left",
  centro: "center",
  direita: "right",
};

/**
 * Visualizador de um desenho: renderiza o PDF via PDF.js (canvas) e
 * sobrepoe a caixa editavel do carimbo. Enquanto nao houver layout
 * salvo, a caixa acompanha a pagina atual; depois de salva, fica presa
 * a pagina em que foi salva (tecnicamente ela poderia estar em uma
 * pagina so, ou repetir - assumimos uma so por enquanto).
 */
export function ViewerPage() {
  const { id } = useParams<{ id: string }>();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const documentoRef = useRef<PDFDocumentProxy | null>(null);

  const [desenho, setDesenho] = useState<Desenho | null>(null);
  const [numPaginas, setNumPaginas] = useState(0);
  const [paginaAtual, setPaginaAtual] = useState(1);
  const [erro, setErro] = useState<string | null>(null);

  const [layoutSalvo, setLayoutSalvo] = useState<Layout | null>(null);
  const [caixa, setCaixa] = useState<CaixaRelativa>(CAIXA_PADRAO);
  // Alinhamento do CONTEUDO do carimbo dentro da caixa (esquerda/centro/
  // direita, igual Word) - separado de `caixa` de proposito: EditableBox
  // e um primitivo generico de geometria (posicao/tamanho/rotacao), nao
  // sabe nada sobre "alinhar texto". Persistido junto no mesmo Layout.
  const [alinhamento, setAlinhamento] = useState<Alinhamento>(ALINHAMENTO_PADRAO);
  // Se true, a caixa e gravada com fundo branco solido (cobre o desenho
  // original ali embaixo) em vez de transparente - mesma logica de
  // separacao de `caixa` que o alinhamento.
  const [fundoBranco, setFundoBranco] = useState(false);
  // Lado onde a legenda "Impresso em" e desenhada - "automatico" deixa
  // o backend escolher a parede oposta ao alinhamento do conteudo (ver
  // _lado_rodape em pdf_writer.py); "esquerda"/"direita" fixam um lado,
  // pro usuario poder tirar a legenda de cima de uma parte do desenho
  // onde a escolha automatica calhou de cair mal.
  const [posicaoRodape, setPosicaoRodape] = useState<PosicaoRodape>(POSICAO_RODAPE_PADRAO);
  // Guarda o ponto de partida da caixa quando ele veio de uma sugestao
  // automatica (ver useEffect de carregar layout mais abaixo) - "Cancelar"
  // deve voltar pra essa sugestao, nao pro canto padrao fixo, senao
  // "cancelar" perderia a sugestao em vez de so descartar o ajuste manual.
  const [sugestaoInicial, setSugestaoInicial] = useState<{
    caixa: CaixaRelativa;
    alinhamento: Alinhamento;
    fundoBranco: boolean;
    posicaoRodape: PosicaoRodape;
  } | null>(null);
  const [mensagemSugestao, setMensagemSugestao] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);
  const [mensagemSalvar, setMensagemSalvar] = useState<string | null>(null);

  const [gravando, setGravando] = useState(false);
  const [mensagemGravar, setMensagemGravar] = useState<string | null>(null);
  const [verGerado, setVerGerado] = useState(false);
  const [concluindoImpressao, setConcluindoImpressao] = useState(false);
  const [mensagemConcluirImpressao, setMensagemConcluirImpressao] = useState<string | null>(null);

  // "mover" e o modo padrao/atual (caixa do carimbo); os outros desligam
  // a interacao da caixa e ligam a camada correspondente (grifo/rabisco/
  // selecionar -> MarcacoesLayer; copiar/recortar/selecionar-recorte ->
  // RecortesLayer). `marcacoes` guarda sempre a espessura em pontos PDF
  // (mesma unidade da API/banco) - a conversao pra pixels de tela (unidade
  // que o SVG entende) acontece so na hora de renderizar, via
  // `marcacoesParaExibir` mais abaixo.
  const [modoFerramenta, setModoFerramenta] = useState<ModoFerramenta>("mover");
  const modoParaMarcacoes: ModoMarcacao =
    modoFerramenta === "grifo" || modoFerramenta === "rabisco" || modoFerramenta === "selecionar"
      ? modoFerramenta
      : null;
  const modoParaRecortes: ModoRecorte | null =
    modoFerramenta === "copiar" || modoFerramenta === "recortar" || modoFerramenta === "selecionar-recorte"
      ? modoFerramenta
      : null;
  const [marcacoes, setMarcacoes] = useState<Marcacao[]>([]);
  const [marcacaoSelecionadaId, setMarcacaoSelecionadaId] = useState<number | null>(null);
  const [espessuraPorTipo, setEspessuraPorTipo] = useState<Record<TipoMarcacao, number>>(ESPESSURA_PADRAO);
  // So tem efeito desenhando um rabisco novo (ver MarcacoesLayer) - o
  // grifo ja e sempre reto. Pedido do Natan: nem todo rabisco deve ser
  // um traco livre/abstrato, as vezes precisa ficar reto.
  const [rabiscoLinhaReta, setRabiscoLinhaReta] = useState(false);
  const [mensagemMarcacao, setMensagemMarcacao] = useState<string | null>(null);
  const [gravandoMarcacoes, setGravandoMarcacoes] = useState(false);
  const [mensagemGravarMarcacoes, setMensagemGravarMarcacoes] = useState<string | null>(null);
  const proximoIdLocalRef = useRef(-1);

  // Recortar/copiar (ver RecortesLayer): mesmo padrao de persistencia
  // imediata das marcacoes - cada recorte e salvo assim que o usuario
  // clica pra colar, sem precisar de um "Salvar" a parte. `canvasVersao`
  // incrementa a cada re-render do canvas (troca de pagina/resize) pra
  // avisar o RecortesLayer que pode "fotografar" os recortes ja salvos
  // de novo (a miniatura nunca e persistida, so as coordenadas).
  const [recortes, setRecortes] = useState<Recorte[]>([]);
  const [recorteSelecionadoId, setRecorteSelecionadoId] = useState<number | null>(null);
  const [mensagemRecorte, setMensagemRecorte] = useState<string | null>(null);
  const [canvasVersao, setCanvasVersao] = useState(0);
  const proximoIdRecorteLocalRef = useRef(-1);
  const debounceEspessuraRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const espessuraPendenteRef = useRef<{ marcacaoId: number; corpo: Omit<Marcacao, "id" | "desenho_id"> } | null>(
    null
  );

  // Tamanho real (em pixels) do container onde o PDF e renderizado -
  // necessario para a previa instantanea do carimbo calcular o mesmo
  // tamanho de fonte que o backend calcularia (que trabalha em pontos
  // da pagina, nao em fracoes 0-1). Atualiza via ResizeObserver porque
  // o tamanho so muda quando a pagina troca ou a janela redimensiona,
  // nao a cada movimento da caixa.
  const [tamanhoContainer, setTamanhoContainer] = useState({ largura: 0, altura: 0 });
  // Tamanho da pagina atual em pontos PDF (nao pixels) - junto com
  // tamanhoContainer, da o fator de conversao px<->pt da espessura das
  // marcacoes. Atualiza junto com o render do canvas (mesmo viewport).
  const [paginaPontos, setPaginaPontos] = useState({ largura: 0, altura: 0 });

  useEffect(() => {
    // Reseta o estado de marcacoes ao trocar de desenho - sem isso, os
    // grifos/rabiscos de um desenho vazariam pro proximo (o componente da
    // pagina continua montado quando so o :id da rota muda), ate a busca
    // abaixo devolver as marcacoes salvas de verdade desse desenho.
    setMarcacoes([]);
    setMarcacaoSelecionadaId(null);
    setRecortes([]);
    setRecorteSelecionadoId(null);
    setModoFerramenta("mover");
    setMensagemMarcacao(null);
    setMensagemRecorte(null);
    setCaixa(CAIXA_PADRAO);
    setAlinhamento(ALINHAMENTO_PADRAO);
    setFundoBranco(false);
    setPosicaoRodape(POSICAO_RODAPE_PADRAO);
    setSugestaoInicial(null);
    setMensagemSugestao(null);

    apiGet<Desenho[]>("/desenhos")
      .then((lista) => {
        const encontrado = lista.find((item) => String(item.id) === id) ?? null;
        setDesenho(encontrado);
        // Se ja foi carimbado e/ou tem marcacoes gravadas, mostra direto o
        // resultado gravado - assim o usuario ve de cara "ja foi feito, foi
        // aqui" em vez de cair na pagina original arriscando gravar de novo
        // por engano.
        if (encontrado?.carimbado || encontrado?.marcacoes_gravadas) {
          setVerGerado(true);
        }
      })
      .catch(() => {
        // Nao critico: o cabecalho so perde codigo/cliente, o PDF carrega
        // independentemente disso.
      });

    apiGet<Marcacao[]>(`/desenhos/${id}/marcacoes`)
      .then(setMarcacoes)
      .catch(() => {
        // Sem marcacoes salvas ainda ou backend indisponivel: fica vazio.
      });

    apiGet<Recorte[]>(`/desenhos/${id}/recortes`)
      .then(setRecortes)
      .catch(() => {
        // Sem recortes salvos ainda ou backend indisponivel: fica vazio.
      });

    apiGet<Layout | null>(`/desenhos/${id}/layout`)
      .then((layout) => {
        setLayoutSalvo(layout);
        if (layout) {
          setCaixa({
            x: layout.x,
            y: layout.y,
            largura: layout.largura,
            altura: layout.altura,
            rotacao: layout.rotacao,
          });
          setAlinhamento(layout.alinhamento);
          setFundoBranco(layout.fundo_branco);
          setPosicaoRodape(layout.posicao_rodape);
          return;
        }

        // Sem layout salvo ainda: busca uma sugestao inicial (reaproveita
        // de um desenho igual ja ajustado, ou acha a maior area livre via
        // visao computacional) em vez de a caixa sempre nascer no mesmo
        // canto padrao - so preenche o ponto de partida, nunca salva
        // nada sozinha.
        apiGet<SugestaoPosicao | null>(`/desenhos/${id}/sugestao-posicao`)
          .then((sugestao) => {
            if (!sugestao) return;
            const caixaSugerida: CaixaRelativa = {
              x: sugestao.x,
              y: sugestao.y,
              largura: sugestao.largura,
              altura: sugestao.altura,
              rotacao: sugestao.rotacao,
            };
            setCaixa(caixaSugerida);
            setAlinhamento(sugestao.alinhamento);
            setFundoBranco(sugestao.fundo_branco);
            setPosicaoRodape(sugestao.posicao_rodape);
            setSugestaoInicial({
              caixa: caixaSugerida,
              alinhamento: sugestao.alinhamento,
              fundoBranco: sugestao.fundo_branco,
              posicaoRodape: sugestao.posicao_rodape,
            });
            setMensagemSugestao(
              sugestao.origem === "parecido"
                ? "Posição sugerida com base num desenho igual já ajustado."
                : "Posição sugerida automaticamente (maior área livre do desenho)."
            );
          })
          .catch(() => {
            // Sem sugestao disponivel (backend indisponivel, PDF ausente,
            // desenho sem area livre suficiente): fica no padrao mesmo.
          });
      })
      .catch(() => {
        // Sem layout salvo ainda ou backend indisponivel: fica no padrao.
      });
  }, [id]);

  useEffect(() => {
    let cancelado = false;
    setErro(null);
    setNumPaginas(0);

    const caminho = verGerado ? "pdf-gerado" : "pdf";
    // Busca via apiGetBlob (nao pdfjsLib.getDocument({url})) porque essa
    // rota exige o header Authorization - um fetch feito internamente
    // pelo pdfjs, fora do nosso client.ts, nao levaria o token.
    apiGetBlob(`/desenhos/${id}/${caminho}`)
      .then((blob) => blob.arrayBuffer())
      .then((buffer) => pdfjsLib.getDocument({ data: buffer }).promise)
      .then((documento) => {
        if (cancelado) return;
        documentoRef.current = documento;
        setNumPaginas(documento.numPages);
        setPaginaAtual(1);
      })
      .catch(() => {
        if (!cancelado) setErro("Não foi possível carregar o PDF deste desenho.");
      });

    return () => {
      cancelado = true;
    };
  }, [id, verGerado]);

  useEffect(() => {
    const documento = documentoRef.current;
    const canvas = canvasRef.current;
    if (!documento || !canvas || numPaginas === 0) {
      return;
    }

    let cancelado = false;
    documento.getPage(paginaAtual).then(async (pagina) => {
      if (cancelado) return;
      const viewport = pagina.getViewport({ scale: ESCALA_RENDER });
      const contexto = canvas.getContext("2d");
      if (!contexto) return;

      canvas.width = viewport.width;
      canvas.height = viewport.height;
      setPaginaPontos({ largura: viewport.width / ESCALA_RENDER, altura: viewport.height / ESCALA_RENDER });
      await pagina.render({ canvasContext: contexto, viewport, canvas }).promise;
      if (!cancelado) setCanvasVersao((atual) => atual + 1);
    });

    return () => {
      cancelado = true;
    };
  }, [paginaAtual, numPaginas]);

  const paginaDoCarimbo = layoutSalvo?.pagina ?? paginaAtual;
  const mostrarCaixa = !verGerado && numPaginas > 0 && paginaAtual === paginaDoCarimbo;
  // Marcacoes (grifo/rabisco) podem ir em qualquer pagina, nao so na do
  // carimbo - por isso essa condicao e mais ampla que mostrarCaixa.
  const mostrarFerramentasAnotacao = !verGerado && numPaginas > 0;
  // Existe um PDF gerado pra ver/baixar se o carimbo e/ou as marcacoes ja
  // foram gravados pelo menos uma vez - independentes um do outro.
  const temPdfGerado = Boolean(desenho?.carimbado || desenho?.marcacoes_gravadas);

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !mostrarFerramentasAnotacao) return;

    const atualizarTamanho = () => {
      const rect = container.getBoundingClientRect();
      setTamanhoContainer({ largura: rect.width, altura: rect.height });
    };

    atualizarTamanho();
    const observer = new ResizeObserver(atualizarTamanho);
    observer.observe(container);
    return () => observer.disconnect();
  }, [mostrarFerramentasAnotacao, numPaginas, paginaAtual]);

  // Previa instantanea do carimbo: mesmo algoritmo de encaixe de
  // colunas/fonte de backend/app/services/pdf/pdf_writer.py, portado
  // pra rodar no navegador (ver services/stamp/layoutPreview.ts) -
  // atualiza a cada pixel arrastado, sem chamar o backend. Troca
  // deliberada de precisao por velocidade (a metrica de fonte do
  // navegador nao e identica a do PDF final).
  const caixaLarguraPx = tamanhoContainer.largura * caixa.largura;
  const caixaAlturaPx = tamanhoContainer.altura * caixa.altura;
  const layoutPrevia = useMemo(() => {
    if (!desenho || caixaLarguraPx <= 0 || caixaAlturaPx <= 0) return null;
    return calcularLayoutCarimbo(camposDoDesenho(desenho), caixaLarguraPx, caixaAlturaPx, alinhamento, posicaoRodape);
  }, [desenho, caixaLarguraPx, caixaAlturaPx, alinhamento, posicaoRodape]);

  // Fator de conversao entre pixels de tela (unidade que o SVG de
  // marcacoes desenha) e pontos PDF (unidade que a API/banco guardam,
  // igual `fitz` usa) - depende do tamanho exibido da pagina atual, por
  // isso so e valido enquanto os dois estados abaixo ja tiverem sido
  // medidos (ver useEffect do ResizeObserver e o render do canvas).
  const pxPorPonto = paginaPontos.largura > 0 ? tamanhoContainer.largura / paginaPontos.largura : 0;
  const pxParaPontos = (px: number) => (pxPorPonto > 0 ? px / pxPorPonto : px);
  const pontosParaPx = (pt: number) => (pxPorPonto > 0 ? pt * pxPorPonto : pt);

  // `marcacoes` guarda espessura em pontos PDF (o mesmo que a API
  // devolve/espera) - so aqui, na hora de desenhar, ela vira pixels de
  // tela pro MarcacoesLayer entender.
  const marcacoesParaExibir = useMemo(
    () => marcacoes.map((marcacao) => ({ ...marcacao, espessura: pontosParaPx(marcacao.espessura) })),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [marcacoes, pxPorPonto]
  );

  async function salvarPosicao() {
    setSalvando(true);
    setMensagemSalvar(null);
    try {
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, {
        pagina: paginaAtual,
        ...caixa,
        alinhamento,
        fundo_branco: fundoBranco,
        posicao_rodape: posicaoRodape,
      });
      setLayoutSalvo(layout);
      setMensagemSugestao(null);
      setMensagemSalvar("Posição salva.");
    } catch (erro) {
      setMensagemSalvar(erro instanceof ApiError ? erro.message : "Falha ao salvar a posição.");
    } finally {
      setSalvando(false);
    }
  }

  // Navega pela lista fixa POSICOES_RODAPE (automatico + as 4 paredes x
  // dentro/fora) em vez de um botao por posicao - "Anterior"/"Proximo"
  // ciclam (volta pro inicio depois do fim e vice-versa) ate o usuario
  // achar o lugar certo, vendo o resultado na previa a cada clique.
  function mudarPosicaoRodape(direcao: 1 | -1) {
    const indiceAtual = POSICOES_RODAPE.indexOf(posicaoRodape);
    const proximoIndice = (indiceAtual + direcao + POSICOES_RODAPE.length) % POSICOES_RODAPE.length;
    setPosicaoRodape(POSICOES_RODAPE[proximoIndice]);
  }

  function cancelarEdicao() {
    // Volta pro layout salvo se existir; senao, pra sugestao automatica
    // que preencheu a caixa ao abrir (se houve uma); senao, pro padrao
    // fixo. "Cancelar" descarta so o ajuste manual, nunca a sugestao.
    if (layoutSalvo) {
      setCaixa({ ...layoutSalvo });
      setAlinhamento(layoutSalvo.alinhamento);
      setFundoBranco(layoutSalvo.fundo_branco);
      setPosicaoRodape(layoutSalvo.posicao_rodape);
    } else if (sugestaoInicial) {
      setCaixa(sugestaoInicial.caixa);
      setAlinhamento(sugestaoInicial.alinhamento);
      setFundoBranco(sugestaoInicial.fundoBranco);
      setPosicaoRodape(sugestaoInicial.posicaoRodape);
    } else {
      setCaixa(CAIXA_PADRAO);
      setAlinhamento(ALINHAMENTO_PADRAO);
      setFundoBranco(false);
      setPosicaoRodape(POSICAO_RODAPE_PADRAO);
    }
    setMensagemSalvar(null);
  }

  function criarMarcacao(nova: Omit<Marcacao, "id" | "desenho_id">) {
    // Mostra o traco na hora (id negativo/local, provisorio) enquanto o
    // POST esta em voo - sem isso, o traco desenhado sumiria por um
    // instante entre soltar o mouse e a API responder. `nova.espessura`
    // chega em pixels (unidade do MarcacoesLayer); guardamos em pontos
    // PDF, igual tudo mais em `marcacoes`.
    const espessuraPt = pxParaPontos(nova.espessura);
    const idProvisorio = proximoIdLocalRef.current--;
    const provisoria: Marcacao = { ...nova, espessura: espessuraPt, id: idProvisorio, desenho_id: Number(id) };
    setMarcacoes((atual) => [...atual, provisoria]);
    setMensagemMarcacao(null);

    apiPostJson<Marcacao>(`/desenhos/${id}/marcacoes`, { ...nova, espessura: espessuraPt })
      .then((criada) => {
        setMarcacoes((atual) => atual.map((marcacao) => (marcacao.id === idProvisorio ? criada : marcacao)));
      })
      .catch((erro) => {
        setMarcacoes((atual) => atual.filter((marcacao) => marcacao.id !== idProvisorio));
        setMensagemMarcacao(erro instanceof ApiError ? erro.message : "Falha ao salvar a marcação.");
      });
  }

  async function apagarMarcacaoSelecionada() {
    if (marcacaoSelecionadaId == null) return;
    const idParaApagar = marcacaoSelecionadaId;
    setMensagemMarcacao(null);
    try {
      await apiDelete(`/desenhos/${id}/marcacoes/${idParaApagar}`);
      setMarcacoes((atual) => atual.filter((marcacao) => marcacao.id !== idParaApagar));
      setMarcacaoSelecionadaId(null);
    } catch (erro) {
      setMensagemMarcacao(erro instanceof ApiError ? erro.message : "Falha ao apagar a marcação.");
    }
  }

  function criarRecorte(novo: Omit<Recorte, "id" | "desenho_id">) {
    // Mesmo padrao otimista de criarMarcacao: mostra na hora (id
    // provisorio) enquanto o POST esta em voo.
    const idProvisorio = proximoIdRecorteLocalRef.current--;
    const provisorio: Recorte = { ...novo, id: idProvisorio, desenho_id: Number(id) };
    setRecortes((atual) => [...atual, provisorio]);
    setMensagemRecorte(null);

    apiPostJson<Recorte>(`/desenhos/${id}/recortes`, novo)
      .then((criado) => {
        setRecortes((atual) => atual.map((recorte) => (recorte.id === idProvisorio ? criado : recorte)));
      })
      .catch((erro) => {
        setRecortes((atual) => atual.filter((recorte) => recorte.id !== idProvisorio));
        setMensagemRecorte(erro instanceof ApiError ? erro.message : "Falha ao salvar o recorte.");
      });
  }

  async function apagarRecorteSelecionado() {
    if (recorteSelecionadoId == null) return;
    const idParaApagar = recorteSelecionadoId;
    setMensagemRecorte(null);
    try {
      await apiDelete(`/desenhos/${id}/recortes/${idParaApagar}`);
      setRecortes((atual) => atual.filter((recorte) => recorte.id !== idParaApagar));
      setRecorteSelecionadoId(null);
    } catch (erro) {
      setMensagemRecorte(erro instanceof ApiError ? erro.message : "Falha ao apagar o recorte.");
    }
  }

  function mudarEspessura(valorPx: number) {
    if (modoFerramenta === "selecionar" && marcacaoSelecionadaId != null) {
      const valorPt = pxParaPontos(valorPx);
      const marcacaoAtual = marcacoes.find((marcacao) => marcacao.id === marcacaoSelecionadaId);
      if (!marcacaoAtual) return;

      setMarcacoes((atual) =>
        atual.map((marcacao) =>
          marcacao.id === marcacaoSelecionadaId ? { ...marcacao, espessura: valorPt } : marcacao
        )
      );

      // Debounce: o input "range" dispara a cada pixel arrastado - so
      // manda pra API quando o usuario parar de mexer no slider. Guarda
      // o pendente numa ref (nao so no timer) pra poder "flushar" na
      // hora se o usuario trocar de marcacao selecionada antes dos
      // 400ms passarem (ver useEffect abaixo) - sem isso, o ultimo ajuste
      // de espessura da marcacao anterior seria descartado em silencio.
      if (debounceEspessuraRef.current) clearTimeout(debounceEspessuraRef.current);
      const corpo = { pagina: marcacaoAtual.pagina, tipo: marcacaoAtual.tipo, pontos: marcacaoAtual.pontos, espessura: valorPt };
      espessuraPendenteRef.current = { marcacaoId: marcacaoSelecionadaId, corpo };
      debounceEspessuraRef.current = setTimeout(() => {
        espessuraPendenteRef.current = null;
        apiPut<Marcacao>(`/desenhos/${id}/marcacoes/${marcacaoSelecionadaId}`, corpo).catch((erro) => {
          setMensagemMarcacao(erro instanceof ApiError ? erro.message : "Falha ao salvar a espessura.");
        });
      }, DEBOUNCE_ESPESSURA_MS);
      return;
    }
    if (modoFerramenta === "grifo" || modoFerramenta === "rabisco") {
      setEspessuraPorTipo((atual) => ({ ...atual, [modoFerramenta]: valorPx }));
    }
  }

  async function gravarMarcacoesNoPdf() {
    setGravandoMarcacoes(true);
    setMensagemGravarMarcacoes(null);
    try {
      const atualizado = await apiPost<Desenho>(`/desenhos/${id}/gravar-marcacoes`);
      setDesenho(atualizado);
      setMensagemGravarMarcacoes("Marcações gravadas.");
      setVerGerado(true);
    } catch (erro) {
      setMensagemGravarMarcacoes(erro instanceof ApiError ? erro.message : "Falha ao gravar as marcações.");
    } finally {
      setGravandoMarcacoes(false);
    }
  }

  // Apaga a marcacao selecionada com Delete/Backspace - so registra o
  // listener enquanto ha algo selecionado, pra nao capturar essas teclas
  // globalmente o tempo todo (nao ha nenhum campo de texto na pagina hoje,
  // mas e um habito seguro de qualquer forma).
  useEffect(() => {
    if (modoFerramenta !== "selecionar" || marcacaoSelecionadaId == null) return;
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Delete" || evento.key === "Backspace") {
        void apagarMarcacaoSelecionada();
      }
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modoFerramenta, marcacaoSelecionadaId]);

  // Mesma logica acima, pro recorte selecionado.
  useEffect(() => {
    if (modoFerramenta !== "selecionar-recorte" || recorteSelecionadoId == null) return;
    function aoTeclar(evento: KeyboardEvent) {
      if (evento.key === "Delete" || evento.key === "Backspace") {
        void apagarRecorteSelecionado();
      }
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [modoFerramenta, recorteSelecionadoId]);

  // Flush do debounce de espessura ao trocar a marcacao selecionada (ou
  // sair da pagina) - roda como cleanup, ou seja, ANTES da proxima
  // selecao ja estar em vigor, entao ainda pega o pendente da marcacao
  // que estava selecionada antes da troca.
  useEffect(() => {
    return () => {
      const pendente = espessuraPendenteRef.current;
      if (!pendente || !debounceEspessuraRef.current) return;
      clearTimeout(debounceEspessuraRef.current);
      espessuraPendenteRef.current = null;
      apiPut(`/desenhos/${id}/marcacoes/${pendente.marcacaoId}`, pendente.corpo).catch(() => {
        setMensagemMarcacao("Falha ao salvar a espessura.");
      });
    };
  }, [id, marcacaoSelecionadaId]);

  async function baixarPdfGerado() {
    // Blob + link temporario (nao <a href> direto) porque a rota exige
    // o header Authorization - ver comentario no useEffect de carregar o PDF.
    const blob = await apiGetBlob(`/desenhos/${id}/pdf-gerado`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = desenho?.nome_arquivo_pdf ?? "desenho.pdf";
    link.click();
    URL.revokeObjectURL(url);
  }

  async function gravarCarimbo() {
    setGravando(true);
    setMensagemGravar(null);
    try {
      // Sempre salva a posicao atual antes de gravar - sem isso, mover a
      // caixa e gravar direto (sem clicar em "Salvar posição" primeiro)
      // desenhava o carimbo no ultimo layout salvo, nao no que estava
      // sendo mostrado na tela.
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, {
        pagina: paginaAtual,
        ...caixa,
        alinhamento,
        fundo_branco: fundoBranco,
        posicao_rodape: posicaoRodape,
      });
      setLayoutSalvo(layout);
      setMensagemSugestao(null);

      const atualizado = await apiPost<Desenho>(`/desenhos/${id}/gravar`);
      setDesenho(atualizado);
      setMensagemGravar("Carimbo gravado.");
      setVerGerado(true);
    } catch (erro) {
      setMensagemGravar(erro instanceof ApiError ? erro.message : "Falha ao gravar o carimbo.");
    } finally {
      setGravando(false);
    }
  }

  async function concluirImpressaoIndividual() {
    setConcluindoImpressao(true);
    setMensagemConcluirImpressao(null);
    try {
      const atualizado = await apiPost<Desenho>(`/desenhos/${id}/concluir-impressao`);
      setDesenho(atualizado);
      setMensagemConcluirImpressao("Impressão concluída.");
    } catch (erro) {
      setMensagemConcluirImpressao(erro instanceof ApiError ? erro.message : "Falha ao concluir a impressão.");
    } finally {
      setConcluindoImpressao(false);
    }
  }

  return (
    <div>
      <p className="sem-impressao" style={{ marginBottom: 16 }}>
        <Link to="/">← Voltar para a lista</Link>
      </p>

      <h1 className="sem-impressao" style={{ marginBottom: 4 }}>
        {desenho?.codigo_interno ?? `Desenho #${id}`}
      </h1>
      {desenho?.cliente && (
        <p className="sem-impressao" style={{ color: "#6b7280", marginBottom: 16 }}>
          {desenho.cliente}
        </p>
      )}
      {verGerado && (
        <p className="sem-impressao" style={{ color: "#15803d", fontSize: 13, marginBottom: 12 }}>
          Mostrando o PDF gerado (com carimbo e/ou marcações já gravados).
        </p>
      )}

      {erro && <p className="sem-impressao" style={{ color: "#b91c1c" }}>{erro}</p>}

      {!erro && numPaginas === 0 && (
        <p className="sem-impressao" style={{ color: "#6b7280" }}>
          Carregando PDF…
        </p>
      )}

      {/* Toda a barra de acoes fica reunida aqui, ACIMA do PDF - antes
          ficava espalhada (alinhamento/fundo/salvar abaixo do PDF,
          gravar/imprimir mais abaixo ainda), obrigando a rolar a tela
          pra frente e pra tras entre ajustar a caixa e clicar em salvar. */}
      <div className="sem-impressao">
        {numPaginas > 1 && (
          <div style={{ marginBottom: 12, display: "flex", gap: 12, alignItems: "center" }}>
            <button
              type="button"
              disabled={paginaAtual <= 1}
              onClick={() => setPaginaAtual((atual) => atual - 1)}
            >
              ← Anterior
            </button>
            <span style={{ fontSize: 14 }}>
              Página {paginaAtual} de {numPaginas}
            </span>
            <button
              type="button"
              disabled={paginaAtual >= numPaginas}
              onClick={() => setPaginaAtual((atual) => atual + 1)}
            >
              Próxima →
            </button>
          </div>
        )}

        {mostrarCaixa && mensagemSugestao && (
          <p style={{ fontSize: 13, color: "#1d4ed8", marginBottom: 12 }}>💡 {mensagemSugestao}</p>
        )}

        {mostrarFerramentasAnotacao && (
          <div style={{ marginBottom: 12, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <BotaoAtivo ativo={modoFerramenta === "mover"} onClick={() => setModoFerramenta("mover")}>
              Mover carimbo
            </BotaoAtivo>
            <BotaoAtivo ativo={modoFerramenta === "grifo"} onClick={() => setModoFerramenta("grifo")}>
              Grifar
            </BotaoAtivo>
            <BotaoAtivo ativo={modoFerramenta === "rabisco"} onClick={() => setModoFerramenta("rabisco")}>
              Rabiscar
            </BotaoAtivo>
            <BotaoAtivo ativo={modoFerramenta === "selecionar"} onClick={() => setModoFerramenta("selecionar")}>
              Selecionar marcação
            </BotaoAtivo>

            {(modoFerramenta === "grifo" || modoFerramenta === "rabisco") && (
              <label style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center" }}>
                Espessura
                <input
                  type="range"
                  min={1}
                  max={24}
                  value={espessuraPorTipo[modoFerramenta]}
                  onChange={(evento) => mudarEspessura(Number(evento.target.value))}
                />
              </label>
            )}

            {modoFerramenta === "rabisco" && (
              <BotaoAtivo ativo={rabiscoLinhaReta} onClick={() => setRabiscoLinhaReta((atual) => !atual)}>
                Linha reta
              </BotaoAtivo>
            )}

            {modoFerramenta === "selecionar" && marcacaoSelecionadaId != null && (
              <>
                <label style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center" }}>
                  Espessura
                  <input
                    type="range"
                    min={1}
                    max={24}
                    value={marcacoesParaExibir.find((marcacao) => marcacao.id === marcacaoSelecionadaId)?.espessura ?? 1}
                    onChange={(evento) => mudarEspessura(Number(evento.target.value))}
                  />
                </label>
                <button type="button" onClick={() => void apagarMarcacaoSelecionada()} style={{ fontSize: 13 }}>
                  Apagar marcação
                </button>
              </>
            )}
            {mensagemMarcacao && <span style={{ fontSize: 13, color: "#b91c1c" }}>{mensagemMarcacao}</span>}
          </div>
        )}

        {mostrarFerramentasAnotacao && (
          <div style={{ marginBottom: 12, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <BotaoAtivo ativo={modoFerramenta === "copiar"} onClick={() => setModoFerramenta("copiar")}>
              Copiar área
            </BotaoAtivo>
            <BotaoAtivo ativo={modoFerramenta === "recortar"} onClick={() => setModoFerramenta("recortar")}>
              Recortar área
            </BotaoAtivo>
            <BotaoAtivo
              ativo={modoFerramenta === "selecionar-recorte"}
              onClick={() => setModoFerramenta("selecionar-recorte")}
            >
              Selecionar recorte
            </BotaoAtivo>

            {(modoFerramenta === "copiar" || modoFerramenta === "recortar") && (
              <span style={{ fontSize: 13, color: "#6b7280" }}>
                Arraste sobre a área que quer {modoFerramenta === "copiar" ? "copiar" : "recortar"}.
              </span>
            )}

            {modoFerramenta === "selecionar-recorte" && recorteSelecionadoId != null && (
              <button type="button" onClick={() => void apagarRecorteSelecionado()} style={{ fontSize: 13 }}>
                Apagar recorte
              </button>
            )}
            {mensagemRecorte && <span style={{ fontSize: 13, color: "#b91c1c" }}>{mensagemRecorte}</span>}
          </div>
        )}

        {mostrarCaixa && (
          <div style={{ marginBottom: 8, display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ fontSize: 13, color: "#6b7280" }}>Alinhamento do conteúdo:</span>
            <BotaoAtivo ativo={alinhamento === "esquerda"} onClick={() => setAlinhamento("esquerda")}>
              Alinhar à esquerda
            </BotaoAtivo>
            <BotaoAtivo ativo={alinhamento === "centro"} onClick={() => setAlinhamento("centro")}>
              Centralizar
            </BotaoAtivo>
            <BotaoAtivo ativo={alinhamento === "direita"} onClick={() => setAlinhamento("direita")}>
              Alinhar à direita
            </BotaoAtivo>
            <span style={{ fontSize: 13, color: "#6b7280", marginLeft: 8 }}>Fundo:</span>
            <BotaoAtivo ativo={!fundoBranco} onClick={() => setFundoBranco(false)}>
              Transparente
            </BotaoAtivo>
            <BotaoAtivo ativo={fundoBranco} onClick={() => setFundoBranco(true)}>
              Branco
            </BotaoAtivo>
            <span style={{ fontSize: 13, color: "#6b7280", marginLeft: 8 }}>Legenda "Impresso em":</span>
            <button type="button" onClick={() => mudarPosicaoRodape(-1)} style={{ fontSize: 13 }}>
              ← Anterior
            </button>
            <span style={{ fontSize: 13, minWidth: 110, textAlign: "center" }}>
              {ROTULO_POSICAO_RODAPE[posicaoRodape]}
            </span>
            <button type="button" onClick={() => mudarPosicaoRodape(1)} style={{ fontSize: 13 }}>
              Próximo →
            </button>
          </div>
        )}

        {mostrarCaixa && (
          <div style={{ marginBottom: 8, display: "flex", gap: 12, alignItems: "center" }}>
            <button type="button" onClick={() => void salvarPosicao()} disabled={salvando}>
              {salvando ? "Salvando…" : "Salvar posição"}
            </button>
            <button type="button" onClick={cancelarEdicao} disabled={salvando}>
              Cancelar
            </button>
            {mensagemSalvar && <span style={{ fontSize: 13 }}>{mensagemSalvar}</span>}
          </div>
        )}

        {mostrarFerramentasAnotacao && marcacoes.length > 0 && (
          <div style={{ marginBottom: 8, display: "flex", gap: 12, alignItems: "center" }}>
            <button type="button" onClick={() => void gravarMarcacoesNoPdf()} disabled={gravandoMarcacoes}>
              {gravandoMarcacoes ? "Gravando…" : "Gravar marcações"}
            </button>
            {mensagemGravarMarcacoes && <span style={{ fontSize: 13 }}>{mensagemGravarMarcacoes}</span>}
          </div>
        )}

        {layoutSalvo && (
          <div style={{ marginBottom: 8, display: "flex", gap: 12, alignItems: "center" }}>
            <button type="button" onClick={() => void gravarCarimbo()} disabled={gravando}>
              {gravando ? "Gravando…" : "Gravar carimbo"}
            </button>
            {mensagemGravar && <span style={{ fontSize: 13 }}>{mensagemGravar}</span>}
          </div>
        )}

        {temPdfGerado && (
          <div style={{ marginBottom: 12, display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <button type="button" onClick={() => setVerGerado((atual) => !atual)}>
              {verGerado ? "Ver original" : "Ver PDF gerado"}
            </button>
            {verGerado && (
              <button type="button" onClick={() => window.print()}>
                Imprimir
              </button>
            )}
            {/* Baixa via blob (nao <a href> direto) porque a rota exige o
                header Authorization. O download em si (nao target="_blank")
                continua evitando que o navegador tente renderizar o PDF no
                visualizador nativo dele - isso ja causou tela preta com
                PyMuPDF em producao (ver 8fad30f). Forcando o download, o
                usuario abre com o app de PDF padrao do sistema, que
                imprime o arquivo de verdade. */}
            <button type="button" onClick={() => void baixarPdfGerado()} style={{ fontSize: 13 }}>
              Baixar PDF (para imprimir)
            </button>
            {desenho?.impresso ? (
              <span style={{ fontSize: 13, color: "#15803d" }}>✓ Impresso</span>
            ) : (
              <button type="button" onClick={() => void concluirImpressaoIndividual()} disabled={concluindoImpressao} style={{ fontSize: 13 }}>
                {concluindoImpressao ? "Concluindo…" : "Concluir impressão"}
              </button>
            )}
            {mensagemConcluirImpressao && <span style={{ fontSize: 13 }}>{mensagemConcluirImpressao}</span>}
          </div>
        )}
      </div>

      <div ref={containerRef} style={{ position: "relative", display: "inline-block" }}>
        <canvas ref={canvasRef} className="pagina-impressao" style={{ border: "1px solid #e2e4e8", maxWidth: "100%" }} />
        {mostrarCaixa && (
          <div style={{ position: "absolute", inset: 0, pointerEvents: modoFerramenta === "mover" ? "auto" : "none" }}>
            <EditableBox
              value={caixa}
              onChange={setCaixa}
              containerRef={containerRef}
            />
          </div>
        )}
        {mostrarFerramentasAnotacao && (
          <MarcacoesLayer
            marcacoes={marcacoesParaExibir}
            pagina={paginaAtual}
            tamanhoContainer={tamanhoContainer}
            modo={modoParaMarcacoes}
            espessura={modoFerramenta === "grifo" || modoFerramenta === "rabisco" ? espessuraPorTipo[modoFerramenta] : 1}
            rabiscoLinhaReta={rabiscoLinhaReta}
            selecionadaId={marcacaoSelecionadaId}
            onCriar={criarMarcacao}
            onSelecionar={setMarcacaoSelecionadaId}
          />
        )}
        {mostrarFerramentasAnotacao && (
          <RecortesLayer
            recortes={recortes}
            pagina={paginaAtual}
            canvasRef={canvasRef}
            canvasVersao={canvasVersao}
            modo={modoParaRecortes}
            selecionadoId={recorteSelecionadoId}
            onCriar={criarRecorte}
            onSelecionar={setRecorteSelecionadoId}
          />
        )}
        {mostrarCaixa && layoutPrevia && (
          <>
            {/* pointerEvents: none para os cliques/arrastos continuarem
                indo para o EditableBox por baixo, nao para o texto da previa. */}
            <div
              style={{
                position: "absolute",
                left: `${caixa.x * 100}%`,
                top: `${caixa.y * 100}%`,
                width: `${caixa.largura * 100}%`,
                height: `${caixa.altura * 100}%`,
                overflow: "hidden",
                pointerEvents: "none",
                transform: `rotate(${caixa.rotacao}deg)`,
                // So um indicativo visual (o PDF final e que manda) - mostra
                // que o fundo vai cobrir o que tiver do desenho ali embaixo.
                backgroundColor: fundoBranco ? "#fff" : undefined,
              }}
            >
              {layoutPrevia.campos.map((campo, indice) => (
                <div
                  key={indice}
                  style={{
                    position: "absolute",
                    left: `${(campo.x / caixaLarguraPx) * 100}%`,
                    top: `${(campo.y / caixaAlturaPx) * 100}%`,
                    width: `${(campo.largura / caixaLarguraPx) * 100}%`,
                    height: `${(campo.altura / caixaAlturaPx) * 100}%`,
                    lineHeight: `${campo.tamanhoFonte * 1.75}px`,
                    fontFamily: "Helvetica, Arial, sans-serif",
                    color: "#000",
                    textAlign: ALINHAMENTO_TEXTO_CSS[alinhamento],
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    padding: "0 1.5px",
                    boxSizing: "border-box",
                  }}
                >
                  {/* Rotulo (ex: "CÓD") menor que o valor (ex: "CF058254 V",
                      a informacao que realmente importa) - dois <span> em
                      vez de um so texto, alinhados pela linha de base por
                      padrao do CSS (vertical-align: baseline), sem precisar
                      calcular isso na mao feito o backend (ver
                      _desenhar_rotulo_e_valor em pdf_writer.py). */}
                  {campo.valor ? (
                    <>
                      <span style={{ fontSize: campo.tamanhoFonteRotulo }}>{campo.rotulo}: </span>
                      <span style={{ fontSize: campo.tamanhoFonte }}>{campo.valor}</span>
                    </>
                  ) : (
                    <span style={{ fontSize: campo.tamanhoFonte }}>{campo.rotulo}</span>
                  )}
                </div>
              ))}
            </div>
            {/* Preview do rodape "Impresso em" - fora do container acima
                (que corta com overflow:hidden) porque o rodape de verdade
                pode cair FORA da borda tracejada quando nao sobra espaco
                por dentro (ver calcularRodape/_desenhar_rodape_data_gravacao).
                Mesmo transform de rotacao, pra girar junto com a caixa. */}
            <div
              style={{
                position: "absolute",
                left: `${caixa.x * 100}%`,
                top: `${caixa.y * 100}%`,
                width: `${caixa.largura * 100}%`,
                height: `${caixa.altura * 100}%`,
                pointerEvents: "none",
                transform: `rotate(${caixa.rotacao}deg)`,
              }}
            >
              <div
                style={{
                  position: "absolute",
                  left: `${(layoutPrevia.rodape.x / caixaLarguraPx) * 100}%`,
                  top: `${(layoutPrevia.rodape.y / caixaAlturaPx) * 100}%`,
                  width: `${(layoutPrevia.rodape.largura / caixaLarguraPx) * 100}%`,
                  height: `${(layoutPrevia.rodape.altura / caixaAlturaPx) * 100}%`,
                  fontSize: TAMANHO_FONTE_RODAPE,
                  fontFamily: "Helvetica, Arial, sans-serif",
                  color: "#000",
                  whiteSpace: "nowrap",
                  overflow: "hidden",
                  textAlign: layoutPrevia.rodape.alinhamentoTexto,
                  // vertical (esquerda/direita): texto de baixo pra cima,
                  // igual "Girar Texto para Cima" do Excel. horizontal
                  // (cantos): texto normal, igual o resto do carimbo -
                  // alinhado a esquerda ou direita conforme o canto.
                  ...(layoutPrevia.rodape.vertical
                    ? { writingMode: "vertical-rl" as const, transform: "rotate(180deg)" }
                    : {}),
                }}
              >
                {layoutPrevia.rodape.texto}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
