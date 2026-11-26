/** Desenho já carimbado cujo dado do carimbo mudou numa planilha nova
 * (ex: entrega) - precisa ser carimbado e impresso de novo. */
export function AvisoRecarimbo({ motivo }: { motivo: string | null }) {
  if (!motivo) return null;
  return (
    <span
      title="Um dado do carimbo mudou depois de carimbado: o PDF e o papel impresso estão com o valor antigo."
      style={{
        display: "inline-block",
        marginTop: 4,
        padding: "2px 8px",
        borderRadius: 999,
        fontSize: 11,
        fontWeight: 600,
        background: "var(--cor-aviso-fraco)",
        color: "var(--cor-aviso)",
      }}
    >
      Recarimbar · {motivo}
    </span>
  );
}
