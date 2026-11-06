/**
 * Limita quantas tarefas assíncronas rodam ao mesmo tempo - a revisão em
 * grade dispara uma por desenho, e o backend (plano gratuito) e a memória
 * do navegador não aguentam dezenas de PDFs de uma vez.
 */
export function criarFilaLimitada(maximo: number) {
  let rodando = 0;
  const esperando: (() => void)[] = [];

  return async function executar<T>(tarefa: () => Promise<T>): Promise<T> {
    if (rodando >= maximo) {
      await new Promise<void>((liberar) => esperando.push(liberar));
    }
    rodando += 1;
    try {
      return await tarefa();
    } finally {
      rodando -= 1;
      esperando.shift()?.();
    }
  };
}
