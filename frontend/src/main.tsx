import "@mantine/core/styles.css";
import "./styles.css";
import { DirectionProvider, MantineProvider, createTheme } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { QCProvider } from "./api/qc";
import { LangProvider, initialDirection } from "./i18n";

const theme = createTheme({
  primaryColor: "blue",
  fontFamily: "'Segoe UI', 'Arial Hebrew', Arial, sans-serif",
  defaultRadius: "md",
});

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000, retry: 1, refetchOnWindowFocus: false } } });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <DirectionProvider initialDirection={initialDirection()}>
      <MantineProvider theme={theme}>
        <LangProvider>
        <QueryClientProvider client={queryClient}>
          <QCProvider>
            <BrowserRouter>
              <App />
            </BrowserRouter>
          </QCProvider>
        </QueryClientProvider>
        </LangProvider>
      </MantineProvider>
    </DirectionProvider>
  </StrictMode>,
);
