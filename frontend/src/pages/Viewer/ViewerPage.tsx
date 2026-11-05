import * as pdfjsLib from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { BotaoAcao, BotaoFerramenta } from "@/components/common/BotaoFerramenta";
import { Icone } from "@/components/common/Icone";
import { type CaixaRelativa, EditableBox } from "@/components/common/EditableBox";
import { type ModoMarcacao, MarcacoesLayer } from "@/components/common/MarcacoesLayer";
import { type ModoRecorte, RecortesLayer } from "@/components/common/RecortesLayer";
import { RodapePosicaoPicker } from "@/components/common/RodapePosicaoPicker";
import { apiDelete, apiGet, apiGetBlob, apiPost, apiPostJson, apiPut, ApiError } from "@/services/api/client";
import { girarCaixa, girarPonto, girarRecorte } from "@/utils/rotacao";
import {
  calcularLayoutCarimbo,
  camposDoDesenho,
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
type ModoFerramenta = "mover" | Exclude<ModoMarcacao, null> | ModoRecorte | "posicionar-rodape";

// Escala fixa usada pra renderizar a pagina no canvas (ver useEffect de
// render mais abaixo) - reaproveitada tambem pra converter espessura de
// pixels de tela pra pontos PDF (unidade que o backend usa), ja que
// viewport.width = larguraDaPaginaEmPontos * ESCALA_RENDER.
const ESCALA_RENDER = 2;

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
  const navigate = useNavigate();
  // Desenho que acabou de ser carimbado no modo em sequência - mostrado
  // como confirmação na tela do próximo.
  const acabouDeCarimbar = (useLocation().state as { carimbado?: { id: number; codigo: string } } | null)?.carimbado;
  // Só libera a gravação quando o carimbo está na posição definitiva e o
  // desenho já está na tela: Enter rápido demais gravaria na posição
  // padrão, antes de a sugestão chegar, num desenho que nem foi visto.
  const [posicaoPronta, setPosicaoPronta] = useState(false);
  const [desenhoVisivel, setDesenhoVisivel] = useState(false);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const documentoRef = useRef<PDFDocumentProxy | null>(null);
  const tarefaRenderRef = useRef<{ promise: Promise<void>; cancel: () => void } | null>(null);

  const [desenho, setDesenho] = useState<Desenho | null>(null);
  // Fila inteira (mesma resposta de GET /desenhos usada pro cabecalho) -
  // guardada pra "Próximo desenho pendente" pular direto sem passar pela
  // lista.
  const [filaDesenhos, setFilaDesenhos] = useState<Desenho[]>([]);
  const [numPaginas, setNumPaginas] = useState(0);
  const [paginaAtual, setPaginaAtual] = useState(1);
  const [erro, setErro] = useState<string | null>(null);

  const [layoutSalvo, setLayoutSalvo] = useState<Layout | null>(null);
  const [caixa, setCaixa] = useState<CaixaRelativa>(CAIXA_PADRAO);
  // Rotacao do DESENHO inteiro (0/90/180/270, horario) - "Girar" estilo
  // Editor de Fotos do Windows. Aplicada na view (PDF.js `rotation`) e,
  // na gravacao, antes de tudo (ver backend). Persistida junto no Layout.
  const [rotacaoDesenho, setRotacaoDesenho] = useState<0 | 90 | 180 | 270>(0);
  const [mensagemGirar, setMensagemGirar] = useState<string | null>(null);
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
  // grifo ja e sempre reto. Pedido do Vinicius: nem todo rabisco deve ser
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
    setRotacaoDesenho(0);
    setMensagemGirar(null);
    setAlinhamento(ALINHAMENTO_PADRAO);
    setFundoBranco(false);
    setPosicaoRodape(POSICAO_RODAPE_PADRAO);
    setSugestaoInicial(null);
    setMensagemSugestao(null);
    // Sem isso, avançar para o próximo herdava a tela "PDF gerado" do
    // anterior (404: o próximo ainda não tem PDF gerado) e o layout dele.
    setVerGerado(false);
    setLayoutSalvo(null);
    setMensagemGravar(null);
    setMensagemGravarMarcacoes(null);
    setPosicaoPronta(false);

    // Respostas atrasadas do desenho anterior não podem mexer na caixa
    // deste: o carimbo seria gravado na posição do desenho errado.
    let cancelado = false;

    apiGet<Desenho[]>("/desenhos")
      .then((lista) => {
        if (cancelado) return;
        setFilaDesenhos(lista);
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
        if (cancelado) return;
        setLayoutSalvo(layout);
        if (layout) {
          setCaixa({
            x: layout.x,
            y: layout.y,
            largura: layout.largura,
            altura: layout.altura,
            rotacao: layout.rotacao,
          });
          setRotacaoDesenho(layout.rotacao_desenho ?? 0);
          setAlinhamento(layout.alinhamento);
          setFundoBranco(layout.fundo_branco);
          setPosicaoRodape(layout.posicao_rodape);
          setPosicaoPronta(true);
          return;
        }

        // Sem layout salvo ainda: busca uma sugestao inicial (reaproveita
        // de um desenho igual ja ajustado, ou acha a maior area livre via
        // visao computacional) em vez de a caixa sempre nascer no mesmo
        // canto padrao - so preenche o ponto de partida, nunca salva
        // nada sozinha.
        apiGet<SugestaoPosicao | null>(`/desenhos/${id}/sugestao-posicao`)
          .then((sugestao) => {
            if (cancelado || !sugestao) return;
            const caixaSugerida: CaixaRelativa = {
              x: sugestao.x,
              y: sugestao.y,
              largura: sugestao.largura,
              altura: sugestao.altura,
              rotacao: sugestao.rotacao,
            };
            setCaixa(caixaSugerida);
            setRotacaoDesenho(sugestao.rotacao_desenho ?? 0);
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
                : "Posição sugerida automaticamente (cabe numa dobra da folha; ajuste se precisar)."
            );
          })
          .catch(() => {
            // Sem sugestao disponivel (backend indisponivel, PDF ausente,
            // desenho sem area livre suficiente): fica no padrao mesmo.
          })
          .finally(() => {
            if (!cancelado) setPosicaoPronta(true);
          });
      })
      .catch(() => {
        // Sem layout salvo ainda ou backend indisponivel: fica no padrao.
        if (!cancelado) setPosicaoPronta(true);
      });

    return () => {
      cancelado = true;
    };
  }, [id]);

  useEffect(() => {
    let cancelado = false;
    setErro(null);
    setNumPaginas(0);
    setDesenhoVisivel(false);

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
    (async () => {
      // Aborta E ESPERA o render anterior sair antes de mexer no canvas -
      // so `cancel()` nao basta (o PDF.js so larga o canvas de forma
      // assincrona), e trocar canvas.width/height ou chamar render() com
      // uma tarefa anterior ainda "presa" ao canvas dispara
      // "Cannot use the same canvas during multiple render() operations".
      const anterior = tarefaRenderRef.current;
      if (anterior) {
        anterior.cancel();
        try {
          await anterior.promise;
        } catch {
          /* RenderingCancelledException - esperado */
        }
      }
      if (cancelado) return;

      const pagina = await documento.getPage(paginaAtual);
      if (cancelado) return;

      // `rotation` gira a pagina na exibicao (0/90/180/270, horario) -
      // some com o /Rotate que o PDF ja tenha. viewport.width/height ja
      // vem trocado; todos os overlays sao em % do container, entao
      // acompanham sozinhos.
      const viewport = pagina.getViewport({ scale: ESCALA_RENDER, rotation: rotacaoDesenho });
      const contexto = canvas.getContext("2d");
      if (!contexto) return;

      canvas.width = viewport.width;
      canvas.height = viewport.height;
      setPaginaPontos({ largura: viewport.width / ESCALA_RENDER, altura: viewport.height / ESCALA_RENDER });

      const tarefa = pagina.render({ canvasContext: contexto, viewport, canvas });
      tarefaRenderRef.current = tarefa;
      try {
        await tarefa.promise;
      } catch (falha) {
        // Cancelamento é normal (veio outro render); falha real precisa
        // aparecer, senão o botão de gravar fica travado sem explicação.
        if ((falha as Error).name !== "RenderingCancelledException" && !cancelado) {
          setErro("Não foi possível exibir este desenho.");
        }
        return;
      }
      if (tarefaRenderRef.current === tarefa) tarefaRenderRef.current = null;
      if (!cancelado) {
        setCanvasVersao((atual) => atual + 1);
        setDesenhoVisivel(true);
      }
    })();

    return () => {
      cancelado = true;
    };
  }, [paginaAtual, numPaginas, rotacaoDesenho]);

  const paginaDoCarimbo = layoutSalvo?.pagina ?? paginaAtual;
  const mostrarCaixa = !verGerado && numPaginas > 0 && paginaAtual === paginaDoCarimbo;
  // Marcacoes (grifo/rabisco) podem ir em qualquer pagina, nao so na do
  // carimbo - por isso essa condicao e mais ampla que mostrarCaixa.
  const mostrarFerramentasAnotacao = !verGerado && numPaginas > 0;
  // Existe um PDF gerado pra ver/baixar se o carimbo e/ou as marcacoes ja
  // foram gravados pelo menos uma vez - independentes um do outro.
  const temPdfGerado = Boolean(desenho?.carimbado || desenho?.marcacoes_gravadas);

  // Proximo desenho da fila que ainda precisa de carimbo (tem PDF e nao
  // foi carimbado) - buscado A PARTIR da posicao do atual, ordem da lista
  // (que o backend devolve por codigo_interno); se nao houver nenhum
  // depois, pega o primeiro pendente antes. `desenho` recem-carimbado ja
  // esta com carimbado=true no estado local, entao ele mesmo sai da conta.
  const proximoPendente = useMemo(() => {
    const idAtual = Number(id);
    const pendente = (d: Desenho) => d.id !== idAtual && d.encontrado && !d.carimbado;
    const restantes = filaDesenhos.filter(pendente);
    if (restantes.length === 0) return null;
    const indiceAtual = filaDesenhos.findIndex((d) => d.id === idAtual);
    const alvo = filaDesenhos.slice(indiceAtual + 1).find(pendente) ?? restantes[0];
    return { alvo, quantidade: restantes.length };
  }, [filaDesenhos, id]);

  const podeGravar = posicaoPronta && desenhoVisivel && !gravando && !erro;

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

  // Corpo do PUT /layout - montado num lugar so (salvar, gravar e girar
  // usam o mesmo). `caixaOverride`/`rotacaoOverride` deixam o "girar"
  // persistir os valores JA transformados sem esperar o setState.
  const corpoLayout = (caixaOverride?: CaixaRelativa, rotacaoOverride?: 0 | 90 | 180 | 270) => ({
    pagina: paginaAtual,
    ...(caixaOverride ?? caixa),
    rotacao_desenho: rotacaoOverride ?? rotacaoDesenho,
    alinhamento,
    fundo_branco: fundoBranco,
    posicao_rodape: posicaoRodape,
  });

  async function salvarPosicao() {
    setSalvando(true);
    setMensagemSalvar(null);
    try {
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, corpoLayout());
      setLayoutSalvo(layout);
      setMensagemSugestao(null);
      setMensagemSalvar("Posição salva.");
    } catch (erro) {
      setMensagemSalvar(erro instanceof ApiError ? erro.message : "Falha ao salvar a posição.");
    } finally {
      setSalvando(false);
    }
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
    setRotacaoDesenho(layoutSalvo?.rotacao_desenho ?? 0);
    setMensagemSalvar(null);
  }

  // "Girar" (estilo Editor de Fotos do Windows): gira o desenho `delta`
  // graus e transforma o que ja estava posicionado (caixa do carimbo,
  // marcacoes, recortes) pra continuar grudado no mesmo ponto do
  // desenho. Persiste na hora - girar e uma edicao de verdade.
  async function girarDesenho(delta: 90 | -90) {
    const nova = (((rotacaoDesenho + delta) % 360) + 360) % 360 as 0 | 90 | 180 | 270;
    const caixaGirada = girarCaixa(caixa, delta);
    const marcacoesGiradas = marcacoes.map((m) => ({ ...m, pontos: m.pontos.map((p) => girarPonto(p, delta)) }));
    const recortesGirados = recortes.map((r) => girarRecorte(r, delta));

    setRotacaoDesenho(nova);
    setCaixa(caixaGirada);
    setMarcacoes(marcacoesGiradas);
    setRecortes(recortesGirados);
    setMarcacaoSelecionadaId(null);
    setRecorteSelecionadoId(null);
    setMensagemGirar(null);

    try {
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, corpoLayout(caixaGirada, nova));
      setLayoutSalvo(layout);
      setMensagemSugestao(null);
      await Promise.all([
        ...marcacoesGiradas
          .filter((m) => m.id > 0)
          .map((m) =>
            apiPut(`/desenhos/${id}/marcacoes/${m.id}`, {
              pagina: m.pagina,
              tipo: m.tipo,
              pontos: m.pontos,
              espessura: m.espessura,
            }),
          ),
        ...recortesGirados
          .filter((r) => r.id > 0)
          .map((r) =>
            apiPut(`/desenhos/${id}/recortes/${r.id}`, {
              pagina: r.pagina,
              origem_x: r.origem_x,
              origem_y: r.origem_y,
              origem_largura: r.origem_largura,
              origem_altura: r.origem_altura,
              destino_x: r.destino_x,
              destino_y: r.destino_y,
              apagar_origem: r.apagar_origem,
            }),
          ),
      ]);
    } catch (erro) {
      setMensagemGirar(erro instanceof ApiError ? erro.message : "Falha ao salvar a rotação.");
    }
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

  // Enter faz o gesto principal da tela: grava o carimbo e, com o desenho
  // já carimbado, vai para o próximo. Sem lista de dependências porque
  // precisa sempre do estado mais recente da tela.
  useEffect(() => {
    function aoTeclar(evento: KeyboardEvent) {
      // repeat: segurar Enter carimbaria vários desenhos sem conferir.
      if (evento.key !== "Enter" || evento.repeat) return;
      const alvo = evento.target as HTMLElement;
      if (alvo.tagName === "TEXTAREA" || alvo.tagName === "SELECT") return;
      // Sem isso, o Enter também "clicaria" o último botão usado.
      evento.preventDefault();
      if (!verGerado) {
        if (podeGravar) void gravarCarimbo();
      } else if (proximoPendente) {
        navigate(`/desenhos/${proximoPendente.alvo.id}`);
      }
    }
    window.addEventListener("keydown", aoTeclar);
    return () => window.removeEventListener("keydown", aoTeclar);
  });

  async function gravarCarimbo() {
    setGravando(true);
    setMensagemGravar(null);
    try {
      // Sempre salva a posicao atual antes de gravar - sem isso, mover a
      // caixa e gravar direto (sem clicar em "Salvar posição" primeiro)
      // desenhava o carimbo no ultimo layout salvo, nao no que estava
      // sendo mostrado na tela.
      const layout = await apiPut<Layout>(`/desenhos/${id}/layout`, corpoLayout());
      setLayoutSalvo(layout);
      setMensagemSugestao(null);

      const eraPendente = !desenho?.carimbado;
      const atualizado = await apiPost<Desenho>(`/desenhos/${id}/gravar`);
      // Corrigir um desenho já carimbado fica na tela, para conferir; na
      // fila de pendentes, segue direto para o próximo.
      if (eraPendente && proximoPendente) {
        navigate(`/desenhos/${proximoPendente.alvo.id}`, {
          state: { carimbado: { id: atualizado.id, codigo: atualizado.codigo_interno } },
        });
        return;
      }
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

  const espessuraSelecionada =
    marcacoesParaExibir.find((marcacao) => marcacao.id === marcacaoSelecionadaId)?.espessura ?? 1;

  return (
    <div className="viewer-shell">
      <aside className="viewer-painel sem-impressao">
        <div>
          <p style={{ marginBottom: 8 }}>
            <Link to="/desenhos">← Voltar para a lista</Link>
          </p>
          <h1 style={{ margin: "0 0 2px", fontSize: 20 }}>{desenho?.codigo_interno ?? `Desenho #${id}`}</h1>
          {desenho?.cliente && (
            <p style={{ color: "var(--cor-texto-fraco)", margin: 0, fontSize: 13 }}>{desenho.cliente}</p>
          )}
          {acabouDeCarimbar && (
            <p className="texto-sucesso" style={{ fontSize: 12, margin: "6px 0 0" }}>
              ✓ {acabouDeCarimbar.codigo} carimbado · <Link to={`/desenhos/${acabouDeCarimbar.id}`}>ver</Link>
            </p>
          )}
          {desenho && !desenho.carimbado && proximoPendente && (
            <p style={{ color: "var(--cor-texto-fraco)", fontSize: 12, margin: "6px 0 0" }}>
              Faltam {proximoPendente.quantidade + 1} desenhos para carimbar
            </p>
          )}
          {verGerado && (
            <p style={{ color: "var(--cor-sucesso)", fontSize: 12, margin: "6px 0 0" }}>
              Mostrando o PDF gerado (carimbo e/ou marcações já gravados).
            </p>
          )}
          {erro && <p style={{ color: "var(--cor-alerta)", fontSize: 13 }}>{erro}</p>}
          {!erro && numPaginas === 0 && (
            <p style={{ color: "var(--cor-texto-fraco)", fontSize: 13 }}>Carregando PDF…</p>
          )}
        </div>

        {mostrarFerramentasAnotacao && (
          <div className="grupo-ferramentas">
            <h3>Ferramenta</h3>
            <div className="grade-ferramentas">
              <BotaoFerramenta icone="mover" rotulo="Mover carimbo" ativo={modoFerramenta === "mover"} onClick={() => setModoFerramenta("mover")} />
              <BotaoFerramenta icone="grifar" rotulo="Grifar" ativo={modoFerramenta === "grifo"} onClick={() => setModoFerramenta("grifo")} />
              <BotaoFerramenta icone="rabiscar" rotulo="Rabiscar" ativo={modoFerramenta === "rabisco"} onClick={() => setModoFerramenta("rabisco")} />
              <BotaoFerramenta icone="selecionar" rotulo="Selec. marcação" ativo={modoFerramenta === "selecionar"} onClick={() => setModoFerramenta("selecionar")} />
              <BotaoFerramenta icone="copiar" rotulo="Copiar área" ativo={modoFerramenta === "copiar"} onClick={() => setModoFerramenta("copiar")} />
              <BotaoFerramenta icone="recortar" rotulo="Recortar área" ativo={modoFerramenta === "recortar"} onClick={() => setModoFerramenta("recortar")} />
              <BotaoFerramenta icone="selecionar" rotulo="Selec. recorte" ativo={modoFerramenta === "selecionar-recorte"} onClick={() => setModoFerramenta("selecionar-recorte")} />
            </div>

            {(modoFerramenta === "grifo" || modoFerramenta === "rabisco") && (
              <div style={{ marginTop: 10 }}>
                <label style={{ fontSize: 12, display: "block", marginBottom: 4 }}>Espessura</label>
                <input
                  type="range"
                  min={1}
                  max={24}
                  value={espessuraPorTipo[modoFerramenta]}
                  onChange={(evento) => mudarEspessura(Number(evento.target.value))}
                  style={{ width: "100%" }}
                />
                {modoFerramenta === "rabisco" && (
                  <label style={{ fontSize: 13, display: "flex", gap: 6, alignItems: "center", marginTop: 6 }}>
                    <input type="checkbox" checked={rabiscoLinhaReta} onChange={() => setRabiscoLinhaReta((a) => !a)} />
                    Linha reta
                  </label>
                )}
              </div>
            )}

            {modoFerramenta === "copiar" || modoFerramenta === "recortar" ? (
              <p style={{ fontSize: 12, color: "var(--cor-texto-fraco)", margin: "8px 0 0" }}>
                Arraste sobre a área que quer {modoFerramenta === "copiar" ? "copiar" : "recortar"} e clique para colar.
              </p>
            ) : null}

            {modoFerramenta === "selecionar" && marcacaoSelecionadaId != null && (
              <div style={{ marginTop: 10 }}>
                <label style={{ fontSize: 12, display: "block", marginBottom: 4 }}>Espessura da marcação</label>
                <input
                  type="range"
                  min={1}
                  max={24}
                  value={espessuraSelecionada}
                  onChange={(evento) => mudarEspessura(Number(evento.target.value))}
                  style={{ width: "100%" }}
                />
                <button type="button" className="botao-acao" style={{ marginTop: 8 }} onClick={() => void apagarMarcacaoSelecionada()}>
                  <Icone nome="lixeira" tamanho={16} /> Apagar marcação
                </button>
              </div>
            )}

            {modoFerramenta === "selecionar-recorte" && recorteSelecionadoId != null && (
              <button type="button" className="botao-acao" style={{ marginTop: 10 }} onClick={() => void apagarRecorteSelecionado()}>
                <Icone nome="lixeira" tamanho={16} /> Apagar recorte
              </button>
            )}

            {mensagemMarcacao && <p style={{ fontSize: 12, color: "var(--cor-alerta)", margin: "8px 0 0" }}>{mensagemMarcacao}</p>}
            {mensagemRecorte && <p style={{ fontSize: 12, color: "var(--cor-alerta)", margin: "8px 0 0" }}>{mensagemRecorte}</p>}
          </div>
        )}

        {mostrarFerramentasAnotacao && (
          <div className="grupo-ferramentas">
            <h3>Girar desenho</h3>
            <div className="grade-ferramentas">
              <BotaoFerramenta icone="girar-esquerda" rotulo="90° ↺" onClick={() => void girarDesenho(-90)} />
              <BotaoFerramenta icone="girar-direita" rotulo="90° ↻" onClick={() => void girarDesenho(90)} />
            </div>
            <p style={{ fontSize: 12, color: "var(--cor-texto-fraco)", margin: "8px 0 0" }}>
              {rotacaoDesenho === 0
                ? "Retrato ↔ paisagem, como no Editor de Fotos do Windows."
                : `Girado ${rotacaoDesenho}° — carimbo e marcações acompanham.`}
            </p>
            {mensagemGirar && <p style={{ fontSize: 12, color: "var(--cor-alerta)", margin: "6px 0 0" }}>{mensagemGirar}</p>}
          </div>
        )}

        {mostrarCaixa && (
          <div className="grupo-ferramentas">
            <h3>Carimbo</h3>
            {mensagemSugestao && (
              <p style={{ fontSize: 12, color: "var(--cor-destaque)", margin: "0 0 8px" }}>💡 {mensagemSugestao}</p>
            )}

            <label style={{ fontSize: 12, display: "block", marginBottom: 4 }}>Alinhamento do conteúdo</label>
            <div className="grade-ferramentas" style={{ gridTemplateColumns: "1fr 1fr 1fr" }}>
              <BotaoFerramenta icone="alinhar-esquerda" rotulo="Esq." ativo={alinhamento === "esquerda"} onClick={() => setAlinhamento("esquerda")} />
              <BotaoFerramenta icone="alinhar-centro" rotulo="Centro" ativo={alinhamento === "centro"} onClick={() => setAlinhamento("centro")} />
              <BotaoFerramenta icone="alinhar-direita" rotulo="Dir." ativo={alinhamento === "direita"} onClick={() => setAlinhamento("direita")} />
            </div>

            <label style={{ fontSize: 12, display: "block", margin: "10px 0 4px" }}>Fundo da caixa</label>
            <div className="grade-ferramentas">
              <button type="button" className={`botao-ferramenta largo${!fundoBranco ? " ativo" : ""}`} onClick={() => setFundoBranco(false)}>Transparente</button>
              <button type="button" className={`botao-ferramenta largo${fundoBranco ? " ativo" : ""}`} onClick={() => setFundoBranco(true)}>Branco</button>
            </div>

            <label style={{ fontSize: 12, display: "block", margin: "10px 0 4px" }}>
              Legenda "Impresso em": {ROTULO_POSICAO_RODAPE[posicaoRodape]}
            </label>
            <div className="grade-ferramentas">
              <button
                type="button"
                className={`botao-ferramenta largo${modoFerramenta === "posicionar-rodape" ? " ativo" : ""}`}
                onClick={() => setModoFerramenta("posicionar-rodape")}
              >
                Posicionar
              </button>
              <button type="button" className="botao-ferramenta largo" onClick={() => setPosicaoRodape("automatico")}>
                Automático
              </button>
            </div>
            {modoFerramenta === "posicionar-rodape" && (
              <p style={{ fontSize: 12, color: "var(--cor-texto-fraco)", margin: "6px 0 0" }}>
                Passe o mouse nas bordas da caixa (no desenho) e clique.
              </p>
            )}

            <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
              <button type="button" className="botao-acao primario" onClick={() => void salvarPosicao()} disabled={salvando}>
                <Icone nome="salvar" tamanho={16} /> {salvando ? "Salvando…" : "Salvar posição"}
              </button>
              <button type="button" className="botao-acao" onClick={cancelarEdicao} disabled={salvando}>
                Cancelar
              </button>
            </div>
            {mensagemSalvar && <p style={{ fontSize: 12, margin: "8px 0 0" }}>{mensagemSalvar}</p>}
          </div>
        )}

        {(mostrarFerramentasAnotacao || layoutSalvo || temPdfGerado) && (
          <div className="grupo-ferramentas">
            <h3>Gravar / imprimir</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {(layoutSalvo || mostrarFerramentasAnotacao) && (
                <BotaoAcao icone="carimbo" primario onClick={() => void gravarCarimbo()} disabled={!podeGravar}>
                  {gravando ? "Gravando…" : !posicaoPronta ? "Posicionando carimbo…" : verGerado ? "Gravar carimbo" : "Gravar carimbo (Enter)"}
                </BotaoAcao>
              )}
              {desenho && !desenho.carimbado && proximoPendente && (
                <BotaoAcao icone="proximo" onClick={() => navigate(`/desenhos/${proximoPendente.alvo.id}`)}>
                  Pular este desenho
                </BotaoAcao>
              )}
              {mostrarFerramentasAnotacao && marcacoes.length > 0 && (
                <BotaoAcao icone="check" onClick={() => void gravarMarcacoesNoPdf()} disabled={gravandoMarcacoes}>
                  {gravandoMarcacoes ? "Gravando…" : "Gravar marcações"}
                </BotaoAcao>
              )}
              {temPdfGerado && (
                <>
                  <BotaoAcao icone="olho" onClick={() => setVerGerado((atual) => !atual)}>
                    {verGerado ? "Ver original" : "Ver PDF gerado"}
                  </BotaoAcao>
                  {verGerado && (
                    <BotaoAcao icone="imprimir" onClick={() => window.print()}>
                      Imprimir
                    </BotaoAcao>
                  )}
                  <BotaoAcao icone="baixar" onClick={() => void baixarPdfGerado()}>
                    Baixar PDF (para imprimir)
                  </BotaoAcao>
                  {desenho?.impresso ? (
                    <p style={{ fontSize: 13, color: "var(--cor-sucesso)", margin: "2px 0 0" }}>✓ Impresso</p>
                  ) : (
                    <BotaoAcao icone="check" onClick={() => void concluirImpressaoIndividual()} disabled={concluindoImpressao}>
                      {concluindoImpressao ? "Concluindo…" : "Concluir impressão"}
                    </BotaoAcao>
                  )}
                </>
              )}
            </div>
            {mensagemGravar && <p style={{ fontSize: 12, margin: "8px 0 0" }}>{mensagemGravar}</p>}
            {mensagemGravarMarcacoes && <p style={{ fontSize: 12, margin: "6px 0 0" }}>{mensagemGravarMarcacoes}</p>}
            {mensagemConcluirImpressao && <p style={{ fontSize: 12, margin: "6px 0 0" }}>{mensagemConcluirImpressao}</p>}

            {desenho?.carimbado && proximoPendente && (
              <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--cor-borda)" }}>
                <BotaoAcao
                  icone="proximo"
                  primario
                  onClick={() => navigate(`/desenhos/${proximoPendente.alvo.id}`)}
                >
                  Próximo desenho - Enter ({proximoPendente.quantidade} pendente{proximoPendente.quantidade > 1 ? "s" : ""})
                </BotaoAcao>
                <p style={{ fontSize: 12, color: "var(--cor-texto-fraco)", margin: "6px 0 0" }}>
                  {proximoPendente.alvo.codigo_interno}
                  {proximoPendente.alvo.cliente ? ` · ${proximoPendente.alvo.cliente}` : ""}
                </p>
              </div>
            )}
            {desenho?.carimbado && !proximoPendente && (
              <p style={{ fontSize: 12, color: "var(--cor-sucesso)", marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--cor-borda)" }}>
                ✓ Nenhum desenho pendente na fila.
              </p>
            )}
          </div>
        )}
      </aside>

      <div className="viewer-area">
        {numPaginas > 1 && (
          <div className="sem-impressao" style={{ display: "flex", gap: 12, alignItems: "center", fontSize: 14 }}>
            <button type="button" disabled={paginaAtual <= 1} onClick={() => setPaginaAtual((a) => a - 1)}>
              ‹ Anterior
            </button>
            <span>Página {paginaAtual} de {numPaginas}</span>
            <button type="button" disabled={paginaAtual >= numPaginas} onClick={() => setPaginaAtual((a) => a + 1)}>
              Próxima ›
            </button>
          </div>
        )}

        {/* O PDF cabe inteiro na tela (sem rolar): ocupa a maior area
            possivel limitado pela altura da janela. Desenhos em paisagem
            preenchem a largura; os em retrato ficam altos e sobra espaco
            nas laterais - e pra esses que serve o "Girar" (Etapa 2). O
            painel de ferramentas fica fixo (sticky) ao lado. */}
        <div ref={containerRef} style={{ position: "relative", display: "inline-block", maxWidth: "100%", lineHeight: 0 }}>
        <canvas
          ref={canvasRef}
          className="pagina-impressao"
          style={{ border: "1px solid var(--cor-borda)", display: "block", maxWidth: "100%", maxHeight: "calc(100vh - 120px)" }}
        />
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
              {modoFerramenta === "posicionar-rodape" && (
                <RodapePosicaoPicker
                  caixaLarguraPx={caixaLarguraPx}
                  caixaAlturaPx={caixaAlturaPx}
                  posicaoAtual={posicaoRodape}
                  onEscolher={setPosicaoRodape}
                />
              )}
            </div>
          </>
        )}
        </div>
      </div>
    </div>
  );
}
