import { Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { HomePage } from "@/pages/Home/HomePage";
import { ImprimirPage } from "@/pages/Imprimir/ImprimirPage";
import { ViewerPage } from "@/pages/Viewer/ViewerPage";

export function App() {
  return (
    <AppLayout>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/desenhos/:id" element={<ViewerPage />} />
        <Route path="/imprimir/:cor" element={<ImprimirPage />} />
      </Routes>
    </AppLayout>
  );
}
