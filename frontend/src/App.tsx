import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Calculators from "./pages/Calculators";
import Overview from "./pages/Overview";
import Planned from "./pages/Planned";
import System from "./pages/System";
import { SECTIONS } from "./sections";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="system" element={<System />} />
        <Route path="calculators" element={<Calculators />} />
        {SECTIONS.filter((s) => !s.done).map((s) => (
          <Route key={s.path} path={s.path.slice(1)} element={<Planned section={s} />} />
        ))}
        <Route path="*" element={<Overview />} />
      </Route>
    </Routes>
  );
}
