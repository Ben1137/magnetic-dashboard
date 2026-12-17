import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Annual from "./pages/Annual";
import Calculators from "./pages/Calculators";
import Compare from "./pages/Compare";
import FieldFiles from "./pages/FieldFiles";
import Overview from "./pages/Overview";
import GemPage from "./pages/GemPage";
import MapPage from "./pages/MapPage";
import Planned from "./pages/Planned";
import Report from "./pages/Report";
import SpaceWeather from "./pages/SpaceWeather";
import System from "./pages/System";
import { SECTIONS } from "./sections";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Overview />} />
        <Route path="system" element={<System />} />
        <Route path="calculators" element={<Calculators />} />
        <Route path="field-files" element={<FieldFiles />} />
        <Route path="annual" element={<Annual />} />
        <Route path="report" element={<Report />} />
        <Route path="compare" element={<Compare />} />
        <Route path="map" element={<MapPage />} />
        <Route path="gem" element={<GemPage />} />
        <Route path="space-weather" element={<SpaceWeather />} />
        {SECTIONS.filter((s) => !s.done).map((s) => (
          <Route key={s.path} path={s.path.slice(1)} element={<Planned section={s} />} />
        ))}
        <Route path="*" element={<Overview />} />
      </Route>
    </Routes>
  );
}
