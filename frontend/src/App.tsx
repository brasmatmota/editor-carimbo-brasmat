import { AppLayout } from "@/components/layout/AppLayout";
import { HomePage } from "@/pages/Home/HomePage";

/**
 * Componente raiz. O roteamento (react-router-dom) sera expandido
 * na etapa do Visualizador de PDF, quando existir mais de uma tela
 * (lista de desenhos + editor de carimbo).
 */
export function App() {
  return (
    <AppLayout>
      <HomePage />
    </AppLayout>
  );
}
