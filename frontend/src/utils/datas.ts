/**
 * O backend grava datas em UTC sem sufixo de fuso - marcar explicitamente
 * como UTC antes de comparar/formatar, senao o navegador interpretaria
 * como hora local e qualquer janela de dias (ex: "ultimos 7 dias") ficaria
 * errada pelo deslocamento do fuso (Brasil = UTC-3).
 */
export function paraDataUtc(iso: string): Date {
  return new Date(iso.endsWith("Z") ? iso : `${iso}Z`);
}

export function formatarDataHora(iso: string): string {
  return paraDataUtc(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

export function dentroDeDias(iso: string, dias: number): boolean {
  const diffMs = Date.now() - paraDataUtc(iso).getTime();
  return diffMs <= dias * 24 * 60 * 60 * 1000;
}
