import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { CadastroBuchasPage } from "@/pages/CadastroBuchas/CadastroBuchasPage";
import { CadastroManualPage } from "@/pages/CadastroManual/CadastroManualPage";
import { DashboardPage } from "@/pages/Dashboard/DashboardPage";
import { DesenhosPage } from "@/pages/Desenhos/DesenhosPage";
import { EspecificacaoBuchaPage } from "@/pages/EspecificacaoBucha/EspecificacaoBuchaPage";
import { ImprimirPage } from "@/pages/Imprimir/ImprimirPage";
import { LoginPage } from "@/pages/Login/LoginPage";
import { RevisarPage } from "@/pages/Desenhos/RevisarPage";
import { ViewerPage } from "@/pages/Viewer/ViewerPage";
import { obterToken } from "@/services/auth/token";

/** Sem token, manda pro login em vez de renderizar a rota pedida -
 * unico portao de autenticacao do app (ver services/auth/token.ts). */
function RotaProtegida({ children }: { children: ReactNode }) {
  if (!obterToken()) {
    return <Navigate to="/login" replace />;
  }
  return <AppLayout>{children}</AppLayout>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<RotaProtegida><DashboardPage /></RotaProtegida>} />
      <Route path="/desenhos" element={<RotaProtegida><DesenhosPage /></RotaProtegida>} />
      <Route path="/desenhos/revisar" element={<RotaProtegida><RevisarPage /></RotaProtegida>} />
      <Route path="/cadastro-manual" element={<RotaProtegida><CadastroManualPage /></RotaProtegida>} />
      <Route path="/cadastro-buchas" element={<RotaProtegida><CadastroBuchasPage /></RotaProtegida>} />
      <Route path="/buchas/:id" element={<RotaProtegida><EspecificacaoBuchaPage /></RotaProtegida>} />
      <Route path="/desenhos/:id" element={<RotaProtegida><ViewerPage /></RotaProtegida>} />
      <Route path="/imprimir/:cor" element={<RotaProtegida><ImprimirPage /></RotaProtegida>} />
    </Routes>
  );
}
