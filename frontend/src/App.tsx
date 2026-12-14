import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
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
        {SECTIONS.filter((s) => s.stage > 1).map((s) => (
          <Route key={s.path} path={s.path.slice(1)} element={<Planned section={s} />} />
        ))}
        <Route path="*" element={<Overview />} />
      </Route>
    </Routes>
  );
}
