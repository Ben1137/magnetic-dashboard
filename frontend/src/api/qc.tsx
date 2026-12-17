// Global QC parameters (outlier filter), shared by every page via context.
import { createContext, useContext, useState, type ReactNode } from "react";
import type { QC } from "./client";

export const DEFAULT_QC: QC = { method: "mad", k: 3.5, window_days: 120, daily_delta: 0.025, kp_max: 0 };

const Ctx = createContext<{ qc: QC; setQc: (q: QC) => void }>({ qc: DEFAULT_QC, setQc: () => {} });

export function QCProvider({ children }: { children: ReactNode }) {
  const [qc, setQc] = useState<QC>(DEFAULT_QC);
  return <Ctx.Provider value={{ qc, setQc }}>{children}</Ctx.Provider>;
}

export const useQC = () => useContext(Ctx);
