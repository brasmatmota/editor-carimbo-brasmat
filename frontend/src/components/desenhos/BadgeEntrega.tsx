// Até quantos dias antes da entrega o item já aparece como urgente.
const DIAS_URGENTE = 7;
const UM_DIA_MS = 24 * 60 * 60 * 1000;

type Situacao = "atrasado" | "urgente" | "normal";

/** Dias da data de hoje até a entrega (negativo = atrasado). `entrega`
 * vem como AAAA-MM-DD, igual o backend guarda. */
function diasAteEntrega(entrega: string, hoje: Date): number | null {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(entrega);
  if (!partes) return null;
  const dataEntrega = Date.UTC(Number(partes[1]), Number(partes[2]) - 1, Number(partes[3]));
  const dataHoje = Date.UTC(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
  return Math.round((dataEntrega - dataHoje) / UM_DIA_MS);
}

function descrever(dias: number): { texto: string; situacao: Situacao } {
  if (dias < 0) return { texto: `atrasado ${-dias} dia${dias === -1 ? "" : "s"}`, situacao: "atrasado" };
  if (dias === 0) return { texto: "entrega hoje", situacao: "urgente" };
  if (dias <= DIAS_URGENTE) return { texto: `em ${dias} dia${dias === 1 ? "" : "s"}`, situacao: "urgente" };
  return { texto: "", situacao: "normal" };
}

const CORES: Record<Situacao, { fundo: string; texto: string }> = {
  atrasado: { fundo: "var(--cor-alerta-fraco)", texto: "var(--cor-alerta)" },
  urgente: { fundo: "var(--cor-aviso-fraco)", texto: "var(--cor-aviso)" },
  normal: { fundo: "transparent", texto: "var(--cor-texto-fraco)" },
};

/** Data de entrega do pedido, com destaque para o que está atrasado ou perto
 * de vencer - a fila já vem nessa ordem (ver _fila_por_entrega no backend). */
export function BadgeEntrega({ entrega }: { entrega: string | null }) {
  if (!entrega) return <span style={{ color: "var(--cor-texto-sutil)" }}>—</span>;
  const dias = diasAteEntrega(entrega, new Date());
  if (dias === null) return <span>{entrega}</span>;

  const [ano, mes, dia] = entrega.slice(0, 10).split("-");
  const { texto, situacao } = descrever(dias);
  const cores = CORES[situacao];
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 6, whiteSpace: "nowrap" }}>
      <span>{`${dia}/${mes}/${ano.slice(2)}`}</span>
      {texto && (
        <span
          style={{
            fontSize: 11,
            fontWeight: 600,
            padding: "1px 8px",
            borderRadius: 999,
            background: cores.fundo,
            color: cores.texto,
          }}
        >
          {texto}
        </span>
      )}
    </span>
  );
}
